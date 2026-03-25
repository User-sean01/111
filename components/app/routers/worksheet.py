from io import BytesIO
import json
from fastapi import APIRouter, Depends, HTTPException, Header, Response
from sqlalchemy.orm import Session
from sqlalchemy import text, bindparam
from typing import List, Dict, Any
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..services.syllabus_context import STAGE_GROUPS

router = APIRouter(prefix="/worksheet", tags=["worksheet"])


def get_db():
    """Provide a database session for each request and ensure it is closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _jwt(authorization: str | None, token: str | None) -> str:
    """
    Extract JWT token either from:
    - explicit `token` query parameter, or
    - `Authorization: Bearer <token>` header.
    """
    if token:
        return token
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    raise HTTPException(status_code=401, detail="token required")

# new helper functions for feature pdf
def _parse_options(options_json: Any) -> Dict[str, str] | None:
    """
    safely parse options from JSON/string
    If parsing fails or the data is invalid, 
    it returns None to prevent errors.
    """
    if not options_json:
        return None
    try:
        parsed = json.loads(options_json) if isinstance(options_json, str) else options_json
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items()}
    except Exception:
        return None
    return None


def _extract_question_text(q: Dict[str, Any], idx: int) -> tuple[str, List[str]]:
    """
    turn each questions into printable line
    """
    qtype = str(q.get("question_type") or "").lower()
    qtext = str(q.get("question_text") or "").strip() or f"Question {idx}"
    # parse option safely into a dictionary
    options = _parse_options(q.get("options_json"))
    lines = [f"{idx}. {qtext}"]

    # handle mutiple choice question
    if qtype in ("mcq", "multiple_choice"):
        if options and len(options) > 0:
            for key in sorted(options.keys()):
                lines.append(f"    {key}) {options[key]}")
        else:
            lines.append("    (Options unavailable)")
    # handle true or false question
    elif qtype == "true_false":
        lines.append("    A) True")
        lines.append("    B) False")

    return qtype, lines


def _build_topic_pdf_bytes(
    module_name: str,
    topic: str,
    questions: List[Dict[str, Any]],
    context_lines: List[str] | None = None,
) -> bytes:
    """
    Build printable A4 PDF bytes for one topic.
    - If questions exist: print questions
    - If no questions exist: print blank numbered line
    """
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    left = 48
    right = width - 48
    top = height - 48
    y = top
    line_h = 15
    max_w = right - left
    
    # check if enough space on page
    def ensure_space(lines: int = 1) -> None:
        nonlocal y
        if y - (lines * line_h) < 48:
            # create new page
            pdf.showPage()
            y = top
    # draw text with automatic line wrapping
    def draw_wrapped(text_value: str, font_name: str = "Helvetica", font_size: int = 11) -> None:
        nonlocal y
        pdf.setFont(font_name, font_size)
        # sentence in to words
        words = str(text_value).split()
        current = ""
        lines: List[str] = []
        # build line word by word
        for word in words:
            candidate = word if not current else f"{current} {word}"
            if pdfmetrics.stringWidth(candidate, font_name, font_size) <= max_w:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        if not lines:
            lines = [""]
        ensure_space(len(lines))
        for ln in lines:
            pdf.drawString(left, y, ln)
            y -= line_h

    draw_wrapped("Practice Worksheet", "Helvetica-Bold", 16)
    draw_wrapped(f"Module: {module_name}", "Helvetica", 11)
    draw_wrapped(f"Topic: {topic}", "Helvetica", 11)
    # Extra context for hierarchy flow (curriculum/year/stream).
    if context_lines:
        for line in context_lines:
            if str(line).strip():
                draw_wrapped(str(line).strip(), "Helvetica", 11)
    y -= 6

    # With question bank: render each question.
    if questions:
        # loop through questions
        for i, q in enumerate(questions, start=1):
            _, lines = _extract_question_text(q, i)
            # draw each line of the questions
            for ln in lines:
                draw_wrapped(ln, "Helvetica", 11)
            y -= 8
    # Without question bank: still return a usable printable sheet.
    else:
        draw_wrapped("Practice Questions", "Helvetica-Bold", 12)
        draw_wrapped("No question bank is linked to this topic yet.", "Helvetica", 11)
        y -= 4
        for i in range(1, 11):
            draw_wrapped(f"{i}.", "Helvetica", 11)
            y -= line_h
            y -= 6

    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()


@router.post("/generate")
def generate_worksheet(
    payload: dict,
    authorization: str | None = Header(default=None), 
    token: str | None = None,
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Generate a worksheet containing 12 questions
    - Difficulty levels 1-4, 3 questions for each level
    - Sorted by difficulty from low to high
    - Can be filtered by question_types (e.g., ["mcq", "true_false"])
    """
    try:
        # 3. Use the standard auth flow
        jwt = _jwt(authorization, token)
        session = db.query(UserSession).filter(UserSession.token == jwt).first()
        if not session:
            raise HTTPException(status_code=401, detail="Invalid token")
        user_id = session.user_id

        module_id = payload.get("module_id")
        if not module_id:
            raise HTTPException(status_code=400, detail="module_id is required")
        
        # New: allow filtering by question types
        question_types = payload.get("question_types")
        if question_types and not isinstance(question_types, list):
            raise HTTPException(status_code=400, detail="question_types must be a list")

        # 1. Fetch all concepts under this module
        concepts_query = text("""
            SELECT id FROM concepts 
            WHERE module_id = :module_id
        """)
        concept_rows = db.execute(concepts_query, {"module_id": module_id}).fetchall()

        if not concept_rows:
            raise HTTPException(status_code=404, detail="No concepts found for this module")

        concept_ids = [row[0] for row in concept_rows]

        # 2. For each difficulty level (1–4), randomly pick 3 questions
        # cross database compatilbility, where sqlite use RANDOM and mySQL uses RAND (SQLite is for tests)
        random_order_fn = "RANDOM()" if db.bind and db.bind.dialect.name == "sqlite" else "RAND()"
        worksheet_questions = []

        for difficulty in range(1, 5):  # difficulty levels 1, 2, 3, 4
            # Build the SQL query dynamically
            query_str = """
                SELECT 
                    q.id,
                    q.question_text,
                    q.question_type,
                    q.generate_diagram,
                    q.options_json,
                    q.difficulty,
                    q.explanation,
                    LENGTH(q.image_data) AS image_size,
                    c.concept_code,
                    c.topic
                FROM questions q
                JOIN concepts c ON q.concept_id = c.id
                WHERE q.concept_id IN :concept_ids
                  AND q.difficulty = :difficulty
            """
            params = {"concept_ids": tuple(concept_ids), "difficulty": difficulty}

            # If a question_types filter is provided, add it to the query
            if question_types:
                query_str += " AND q.question_type IN :question_types"
                params["question_types"] = tuple(question_types)

            query_str += f" ORDER BY {random_order_fn} LIMIT 3"
            # Use SQLAlchemy expanding parameters for IN (...) so this works on both SQLite and MySQL
            questions_query = text(query_str).bindparams(bindparam("concept_ids", expanding=True))
            if question_types:
                questions_query = questions_query.bindparams(bindparam("question_types", expanding=True))

            rows = db.execute(questions_query, params).mappings().fetchall()

            for row in rows:
                question_data = dict(row)

                # Parse options_json into a Python structure
                if question_data.get("options_json"):
                    try:
                        question_data["options"] = json.loads(question_data["options_json"])
                    except:  # fallback if JSON is malformed
                        question_data["options"] = None
                else:
                    # If it's a true/false question and no options are stored, auto-generate them
                    if question_data.get("question_type") == "true_false":
                        question_data["options"] = {"True": "True", "False": "False"}
                    else:
                        question_data["options"] = None

                # Remove the raw options_json; only expose parsed options
                question_data.pop("options_json", None)
                
                # Normalized image availability flag:
                # require generate_diagram = 1 and non-empty image_data
                try:
                    gd = int(question_data.get("generate_diagram") or 0)
                    sz = int(question_data.get("image_size") or 0)
                    question_data["has_image"] = (gd == 1 and sz > 0)
                except Exception:
                    question_data["has_image"] = False

                # Clean up internal-only fields
                question_data.pop("image_size", None)

                worksheet_questions.append(question_data)

        # 3. If there are less than 12 questions, log a warning but still return what we have
        if len(worksheet_questions) < 12:
            print(f"Warning: Only {len(worksheet_questions)} questions found, expected 12")

        return {
            "ok": True,
            "worksheet_id": f"{user_id}_{module_id}_{hash(str(worksheet_questions))}",
            "total_questions": len(worksheet_questions),
            "questions": worksheet_questions
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error generating worksheet: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate worksheet: {str(e)}")


@router.post("/generate_mixed")
def generate_mixed_worksheet(
    payload: dict,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Generate a smart review worksheet of 8 questions.
    - Up to 8 incorrectly answered questions (never answered correctly)
    - Remaining slots are filled with never-answered questions.
    """
    try:
        jwt = _jwt(authorization, token)
        session = db.query(UserSession).filter(UserSession.token == jwt).first()
        if not session:
            raise HTTPException(status_code=401, detail="Invalid token")
        user_id = session.user_id

        module_id = payload.get("module_id")
        if not module_id:
            raise HTTPException(status_code=400, detail="module_id is required")

        # Base query to get all question IDs for the module
        base_qids_query = text("""
            SELECT q.id FROM questions q
            JOIN concepts c ON q.concept_id = c.id
            WHERE c.module_id = :module_id
              AND q.question_type IN ('mcq', 'true_false')
        """)
        all_qids_in_module = {
            row[0]
            for row in db.execute(base_qids_query, {"module_id": module_id}).fetchall()
        }

        if not all_qids_in_module:
            raise HTTPException(status_code=404, detail="No questions found for this module")

        # 1. Get incorrectly answered questions (attempted but never correct)
        incorrect_qids_query = text("""
            SELECT question_id FROM attempts
            WHERE user_id = :user_id AND question_id IN :qids
            GROUP BY question_id
            HAVING MAX(correct) = 0
        """).bindparams(bindparam("qids", expanding=True))
        incorrect_qids = {
            row[0]
            for row in db.execute(
                incorrect_qids_query,
                {"user_id": user_id, "qids": tuple(all_qids_in_module)},
            ).fetchall()
        }

        # 2. Get correctly answered questions (at least one correct attempt)
        correct_qids_query = text("""
            SELECT DISTINCT question_id FROM attempts
            WHERE user_id = :user_id AND correct = 1 AND question_id IN :qids
        """).bindparams(bindparam("qids", expanding=True))
        correct_qids = {
            row[0]
            for row in db.execute(
                correct_qids_query,
                {"user_id": user_id, "qids": tuple(all_qids_in_module)},
            ).fetchall()
        }
        
        # Ensure incorrect and correct sets are disjoint
        correct_qids = correct_qids - incorrect_qids

        # 3. Get never-answered questions
        attempted_qids = incorrect_qids.union(correct_qids)
        unanswered_qids = all_qids_in_module - attempted_qids

        # 4. Select questions for the worksheet:
        #    - prioritize incorrect questions (up to 8)
        #    - then fill remaining slots with unanswered questions
        import random
        worksheet_qids = set()
        
        # --- Start of new selection logic ---

        # Select up to 8 incorrect questions
        selected_incorrect = random.sample(
            list(incorrect_qids),
            min(len(incorrect_qids), 8),
        )
        worksheet_qids.update(selected_incorrect)

        # If you want to re-enable including some correct questions, you can restore this part:
        # selected_correct = random.sample(list(correct_qids), min(len(correct_qids), 2))
        # worksheet_qids.update(selected_correct)
        
        # Calculate how many questions are still needed to reach the target of 8
        needed_count = 8 - len(worksheet_qids)

        # Fill the remaining slots with never-answered questions
        if needed_count > 0 and unanswered_qids:
            available_unanswered = list(unanswered_qids - worksheet_qids)
            fill_qids = random.sample(
                available_unanswered,
                min(len(available_unanswered), needed_count),
            )
            worksheet_qids.update(fill_qids)

        # --- End of new selection logic ---

        if not worksheet_qids:
            return {"ok": True, "questions": [], "total_questions": 0}

        # 5. Fetch full question data for the selected IDs
        questions_query = text("""
            SELECT 
                q.id, q.question_text, q.question_type, q.generate_diagram, q.options_json,
                q.difficulty, q.explanation, LENGTH(q.image_data) AS image_size,
                c.concept_code, c.topic
            FROM questions q
            JOIN concepts c ON q.concept_id = c.id
            WHERE q.id IN :qids
        """).bindparams(bindparam("qids", expanding=True))
        rows = db.execute(
            questions_query, {"qids": tuple(worksheet_qids)}
        ).mappings().fetchall()
        
        worksheet_questions = []
        for row in rows:
            # Logic copied from generate_worksheet to keep response shape consistent
            question_data = dict(row)
            if question_data.get("options_json"):
                try:
                    question_data["options"] = json.loads(question_data["options_json"])
                except:
                    question_data["options"] = None
            else:
                if question_data.get("question_type") == "true_false":
                    question_data["options"] = {"True": "True", "False": "False"}
                else:
                    question_data["options"] = None

            question_data.pop("options_json", None)

            try:
                gd = int(question_data.get("generate_diagram") or 0)
                sz = int(question_data.get("image_size") or 0)
                question_data["has_image"] = (gd == 1 and sz > 0)
            except Exception:
                question_data["has_image"] = False

            question_data.pop("image_size", None)

            worksheet_questions.append(question_data)
        
        # Randomize the order of the final question list
        random.shuffle(worksheet_questions)

        return {
            "ok": True,
            "worksheet_id": f"{user_id}_{module_id}_mixed_{hash(str(worksheet_questions))}",
            "total_questions": len(worksheet_questions),
            "questions": worksheet_questions
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error generating mixed worksheet: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate mixed worksheet: {str(e)}")

@router.post("/topic_pdf")
def generate_topic_pdf(
    payload: dict,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    """
    Create printable worksheet PDF.
    Supports both:
    - hierarchy IDs (curriculum/year-or-stage/stream/topic)
    - legacy module + topic
    """
    try:
        # autenticate user using jwt token
        jwt = _jwt(authorization, token)
        session = db.query(UserSession).filter(UserSession.token == jwt).first()
        if not session:
            raise HTTPException(status_code=401, detail="Invalid token")

        # New hierarchy inputs (curriculum -> year_level/stage -> stream -> topic).
        curriculum_id = payload.get("curriculum_id")
        year_level_id = payload.get("year_level_id")
        stream_id = payload.get("stream_id")
        topic_id = payload.get("topic_id")

        # Legacy inputs (module + topic) kept for backward compatibility.
        module_id = payload.get("module_id")
        topic = str(payload.get("topic") or "").strip()

        # Defaults used before we know which path we are in.
        module_name = "Topic Worksheet"
        context_lines: List[str] = []
        questions: List[Dict[str, Any]] = []

        # Branch 1: hierarchy payload (used by new selector flow).
        if topic_id is not None:
            # Get the selected topic plus its parent stream/year/curriculum in one query.
            topic_row = db.execute(
                text(
                    """
                    SELECT
                        t.id AS topic_id,
                        t.name AS topic_name,
                        st.id AS stream_id,
                        st.name AS stream_name,
                        y.id AS year_level_id,
                        y.name AS year_level_name,
                        c.id AS curriculum_id,
                        c.code AS curriculum_code,
                        c.name AS curriculum_name
                    FROM topics t
                    JOIN streams st ON st.id = t.stream_id
                    JOIN year_levels y ON y.id = st.year_level_id
                    JOIN curricula c ON c.id = y.curriculum_id
                    WHERE t.id = :topic_id
                    LIMIT 1
                    """
                ),
                {"topic_id": int(topic_id)},
            ).mappings().first()
            if not topic_row:
                raise HTTPException(status_code=404, detail="Topic not found")

            # Validate selected topic against chosen curriculum/year(or stage)/stream.
            if curriculum_id is not None and int(topic_row["curriculum_id"]) != int(curriculum_id):
                raise HTTPException(status_code=400, detail="topic does not belong to curriculum")
            if year_level_id is not None and int(topic_row["year_level_id"]) != int(year_level_id):
                # NSW stage selector can send a stage alias id (for example Stage 4),
                # so we allow it if the topic's real year belongs to that stage group.
                stage = STAGE_GROUPS.get(int(year_level_id))
                topic_year_name = str(topic_row["year_level_name"] or "").strip()
                curriculum_code = str(topic_row["curriculum_code"] or "").strip().lower()
                if not (stage and curriculum_code == "nsw" and topic_year_name in stage["year_names"]):
                    raise HTTPException(status_code=400, detail="topic does not belong to year_level")
            if stream_id is not None and int(topic_row["stream_id"]) != int(stream_id):
                raise HTTPException(status_code=400, detail="topic does not belong to stream")

            # Use topic/stream names for PDF title lines.
            topic = str(topic_row["topic_name"] or "").strip()
            module_name = str(topic_row["stream_name"] or "Stream")
            context_lines = [
                f"Curriculum: {topic_row['curriculum_name']}",
                f"Year Level: {topic_row['year_level_name']}",
                f"Stream: {topic_row['stream_name']}",
            ]
        else:
            # Branch 2: legacy module/topic payload (old question bank path).
            if not module_id:
                raise HTTPException(status_code=400, detail="topic_id or module_id is required")
            if not topic:
                raise HTTPException(status_code=400, detail="topic is required")

            # Legacy route with question bank (001 style schema).
            module_row = db.execute(
                text("SELECT module_name FROM modules WHERE id = :module_id"),
                {"module_id": module_id},
            ).mappings().first()
            if not module_row:
                raise HTTPException(status_code=404, detail="Module not found")

            module_name = str(module_row["module_name"] or "Module")
            # Get legacy question bank items for this module/topic.
            questions_rows = db.execute(
                text(
                    """
                    SELECT
                        q.id,
                        q.question_text,
                        q.question_type,
                        q.options_json,
                        q.difficulty
                    FROM questions q
                    JOIN concepts c ON q.concept_id = c.id
                    WHERE c.module_id = :module_id
                      AND c.topic = :topic
                      AND LOWER(q.question_type) IN ('mcq', 'multiple_choice', 'true_false', 'short_answer')
                    ORDER BY
                      CASE WHEN q.difficulty IS NULL THEN 999 ELSE q.difficulty END ASC,
                      q.id ASC
                    """
                ),
                {"module_id": module_id, "topic": topic},
            ).mappings().all()
            questions = [dict(r) for r in questions_rows]

        # Topic text is required for PDF heading and download filename.
        if not topic:
            raise HTTPException(status_code=400, detail="topic is required")

        # Build final PDF using resolved names + optional questions/context.
        pdf_bytes = _build_topic_pdf_bytes(
            module_name=module_name,
            topic=topic,
            questions=questions,
            context_lines=context_lines,
        )
        filename = f"{topic}.pdf"

        # return pdf as a downloadable file
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error generating topic pdf: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate topic pdf: {str(e)}")
