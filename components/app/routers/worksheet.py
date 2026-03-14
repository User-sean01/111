from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import List, Dict, Any

from ..core.db import SessionLocal
from ..models.session import Session as UserSession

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

            query_str += " ORDER BY RAND() LIMIT 3"
            
            questions_query = text(query_str)

            rows = db.execute(questions_query, params).mappings().fetchall()

            for row in rows:
                question_data = dict(row)

                # Parse options_json into a Python structure
                import json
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
        """)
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
        """)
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
        """)
        rows = db.execute(
            questions_query, {"qids": tuple(worksheet_qids)}
        ).mappings().fetchall()
        
        worksheet_questions = []
        for row in rows:
            # Logic copied from generate_worksheet to keep response shape consistent
            question_data = dict(row)
            import json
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