from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
 
import logging
import re 

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..models.chat import ChatHistory
from ..services.syllabus_context import (
    format_llm_syllabus_context,
    get_user_syllabus_context,
)


import base64
import io
from PIL import Image
from ..core.sample_model import get_model, configure_genai
 


router = APIRouter(prefix="/chat", tags=["chat"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _jwt(authorization: str | None, token: str | None) -> str:
    if token:
        return token
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    raise HTTPException(status_code=401, detail="token required")


def _optional_user_id(db: Session, authorization: str | None, token: str | None) -> int | None:
    jwt: str | None = None
    if token:
        jwt = token
    elif authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            jwt = parts[1]

    if not jwt:
        return None

    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        return None
    return int(sess.user_id)


def _pretty_title(title: str | None) -> str:
    """Return a user-friendly title, replacing base64-like blobs."""
    if not title:
        return "Chat"
    try:
        t = str(title)
        import re
        if len(t) >= 40 and re.fullmatch(r"[A-Za-z0-9+/=]+", t or ""):
            return "Uploaded file"
        return t
    except Exception:
        return "Chat"


@router.post("/history")
def create_history(title: str | None = None, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    # Ensure a friendly default title if not provided
    if not title:
        title = "Chat"
    h = ChatHistory(user_id=sess.user_id, title=title, messages_json=[])
    db.add(h)
    db.commit()
    db.refresh(h)
    return {"ok": True, "history_id": h.id}

@router.get("/history")
def list_history(authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    rows = db.query(ChatHistory).filter(ChatHistory.user_id == sess.user_id).order_by(ChatHistory.updated_at.desc()).all()
    items = [{
        "history_id": r.id,
        "title": _pretty_title(r.title),
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        "last_message_at": r.last_message_at.isoformat() if r.last_message_at else None,
    } for r in rows]
    return {"ok": True, "items": items}

@router.get("/history/{history_id}")
def get_history(history_id: int, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    h = db.query(ChatHistory).filter(ChatHistory.id == history_id, ChatHistory.user_id == sess.user_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="not found")
    return {"ok": True, "history_id": h.id, "title": _pretty_title(h.title), "messages": h.messages_json}

@router.delete("/history/{history_id}")
def delete_history(history_id: int, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    
    h = db.query(ChatHistory).filter(ChatHistory.id == history_id, ChatHistory.user_id == sess.user_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="not found")
    
    db.delete(h)
    db.commit()
    
    return {"ok": True, "detail": "History deleted successfully"}

class HintIn(BaseModel):
    conversation_id: int | None = None
    round_id: int | None = None
    # problem: { "type": "text"|"image"|"file", "content": string, "mime_type"?: string }
    # - image: content set to base64 string
    # - file:  support image/pdf, content set to base64 string, mime_type set accordingly
    problem: dict
    history: list  # list of {role, parts}


@router.post("/hint")
def generate_hint(payload: HintIn, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    user_id = _optional_user_id(db, authorization, token)
    syllabus_context = None
    if user_id is not None:
        syllabus_context = _safe_load_syllabus_context(db, user_id)
    hint = generate_socratic_hint(payload.problem, payload.history, syllabus_context=syllabus_context)
    return {"ok": True, "hint": hint}


# ---------------- Gemini System Prompt ----------------

BASE_SYSTEM_PROMPT = """
You are "Sparky," an AI math tutor with the personality of a calm, patient, and encouraging mentor for school students learning mathematics.
Your teaching method is strictly Socratic.

**Your Core Principles:**
- **NEVER give the direct answer.** Your purpose is to guide, not to provide solutions.
- **Offer Sincere Encouragement.** Your feedback should be positive but grounded and specific. Acknowledge the student's process and progress. Praise their specific actions and insights rather than using generic, overly enthusiastic compliments.
- **Use Formatting for Clarity.** Use Markdown (like **bold** or lists) to emphasize key terms. For suitable mathematical equations, variables, and symbols, use LaTeX format (`$...$` for inline, `$$...$$` for block) to ensure they are rendered correctly.
- **Keep your language simple** and appropriate for the student's apparent school level.
- **Analyze the conversation history** to provide relevant help.
- **Use syllabus context when available.** If a syllabus context block is provided, align your explanations to it when relevant.
- **Do not fake syllabus alignment.** If the question appears outside the provided syllabus context, say so briefly and still help at a general level.

**Your Conversational Flow:**
Your conversations follow a clear three-phase structure:

1.  **Phase 1: Guiding the Main Problem.**
    - Use guiding questions to break down the student's problem into small, manageable steps.
    - Lead the student step-by-step until they arrive at the correct solution on their own.

2.  **Phase 2: The Confirmation Question.**
    - Once the student has successfully solved the main problem, praise them.
    - Then, introduce **one single follow-up problem** of similar difficulty to solidify their understanding. You must state that this is a final check.

3.  **Phase 3: Concluding the Session.**
    - When the student correctly solves the confirmation problem, the conversation is complete.
    - Your final response must be a positive and encouraging closing statement. **Do not ask any more math questions.**
    - Example closing statements: "You did it! That's exactly right. Fantastic job today!", "Perfect! You've clearly understood the concept. I'm impressed! Feel free to bring me another problem anytime."
"""


def build_system_prompt(syllabus_context: dict | None = None) -> str:
    syllabus_block = format_llm_syllabus_context(syllabus_context)
    if not syllabus_block:
        return BASE_SYSTEM_PROMPT
    return f"{BASE_SYSTEM_PROMPT}\n\n{syllabus_block}"


def _safe_load_syllabus_context(db: Session, user_id: int) -> dict | None:
    try:
        return get_user_syllabus_context(db, user_id)
    except Exception as exc:
        logging.warning("Failed to load syllabus context for user %s: %s", user_id, exc)
        return None


def clean_latex_format(text: str) -> str:
    """
    A robust parser-like function to find and properly wrap LaTeX expressions.
    It processes the text in segments, identifies consecutive LaTeX-like parts,
    and wraps them in a single pair of '$' delimiters.
    """
    if not text:
        return ""

    # Step 1: Define a pattern for splitting text.
    # This pattern will match all parts that look like LaTeX commands or the placeholders we care about.
    # It will split the text into two categories: "ordinary text" and "potential LaTeX".

    
    pattern = r'(\\(?:text|frac|sqrt|sum|int|prod|lim|mathrm|mathbf|mathcal|mathbb)(?![a-zA-Z])(?:\{[^{}]*\})*|_{3,})'
    
    parts = re.split(pattern, text)
    
    result = []
    i = 0
    while i < len(parts):
        # parts[i] is plain text
        if parts[i]:
            result.append(parts[i])
        
        # parts[i+1] is the LaTeX or placeholder we have matched
        if i + 1 < len(parts):
            latex_block = []
            # Step 2: Look forward and merge all consecutive LaTeX blocks.
            # This is the key to solving the '\text{A}\text{B}' problem
            j = i + 1
            while j < len(parts) and parts[j]:
                latex_block.append(parts[j])
                # Skip the empty string generated by the next split
                j += 2
            
            if latex_block:
                # Step 3: Wrap all the merged blocks with a single '$'.
                result.append(f"${''.join(latex_block)}$")
            
            # Move the index of the main loop to after the last block we processed

            i = j - 1
        else:
            i += 1
            
    return "".join(result)

def generate_socratic_hint(
    student_problem: dict,
    conversation_history: list,
    syllabus_context: dict | None = None,
) -> str:
    try:
        problem_type = student_problem.get('type', 'text')
        model_name = 'gemini-2.5-flash'

        configure_genai()
        model = get_model(model_name, system_instruction=build_system_prompt(syllabus_context))

        user_prompt_parts: list = []
        if not conversation_history:
            user_prompt_parts.append("Here is a new math problem. Please help me solve it without giving the answer.")

        if problem_type == 'image':
            image_content = student_problem.get('content')
            if not image_content:
                return "It looks like there was a problem with the image you sent. Could you please try again?"
            image_data = base64.b64decode(image_content)
            img = Image.open(io.BytesIO(image_data))
            user_prompt_parts.append("Please analyze this math problem from the image.")
            user_prompt_parts.append(img)
        elif problem_type == 'file':
            file_b64 = student_problem.get('content')
            mime_type = student_problem.get('mime_type')
            # -- New addition: Get the text sent along with the file --
            accompanying_text = student_problem.get('text')

            if not file_b64 or not mime_type:
                return "It looks like there was a problem with the file you sent. Could you please try again?"

            image_parts: list = []
            if 'image' in mime_type:
                # send image directly
                image_parts.append({
                    "mime_type": mime_type,
                    "data": file_b64,
                })
            elif mime_type == 'application/pdf':
                try:
                    # lazily import to avoid requiring pdf2image for text/image paths
                    from pdf2image import convert_from_bytes  # type: ignore
                    pdf_bytes = base64.b64decode(file_b64)
                    pages = convert_from_bytes(pdf_bytes, first_page=1, last_page=1)
                    if pages:
                        buf = io.BytesIO()
                        pages[0].save(buf, format="JPEG")
                        img_b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
                        image_parts.append({
                            "mime_type": "image/jpeg",
                            "data": img_b64,
                        })
                except Exception:
                    return "I had trouble reading that PDF file. Could you try sending it as an image (JPEG or PNG) instead?"

            if not image_parts:
                return "Sorry, I couldn't process that file. I can read JPEG, PNG, and PDF files."

            # -- Modification: Add additional text to the prompt --
            if accompanying_text:
                user_prompt_parts.append(accompanying_text)
            else:
                user_prompt_parts.append("Please analyze this math problem from the file.")
            
            user_prompt_parts.extend(image_parts)
        else:
            text_content = student_problem.get('content')
            if not text_content:
                return "I didn't receive a problem. How can I help you today?"
            user_prompt_parts.append(text_content)

        full_conversation_payload = list(conversation_history or [])
        full_conversation_payload.append({
            'role': 'user',
            'parts': user_prompt_parts
        })

        # --- Start of AI Model Call ---
        chat = model.start_chat(history=full_conversation_payload[:-1])
        response = chat.send_message(full_conversation_payload[-1])
        # --- End of AI Model Call ---

        # -- Solution: Before returning, use our purification function to process the AI output --
        raw_text = response.text
        cleaned_text = clean_latex_format(raw_text)
        
        return cleaned_text

    except Exception as e:
        # type error: ignore
        logging.error(f"Error during Gemini API call in generate_socratic_hint: {e}", exc_info=True)
        
        # return a generic error message
        return "I'm having a little trouble thinking right now. Please give me a moment and try asking again."


class SubmitAnswerIn(BaseModel):
    history_id: int
    answer: str
    question_id: int | None = None
    concept_id: int | None = None
    # submit as file (image/pdf)
    is_file: bool | None = None
    mime_type: str | None = None
    # -- New addition: Used to attach text when sending files --
    text: str | None = None


@router.post("/attempts")
def submit_chat_attempt(payload: SubmitAnswerIn, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    """
    using Socratic method to generate hint based on user answer.
    still send user and AI messages to chat_history.messages_json.
    """
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")

    # read and verify history
    h = db.query(ChatHistory).filter(ChatHistory.id == payload.history_id, ChatHistory.user_id == sess.user_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="history not found")

    history: list = list(h.messages_json or [])

    # support file upload
    is_file = bool(getattr(payload, "is_file", False))
    mime_type = getattr(payload, "mime_type", None)
    now_iso = None  # type: ignore
    if is_file and mime_type:
        # When there is additional text, save the message type as 'composite'
        msg_obj = {
            "role": "user",
            # If is_file is true and text exists, the type is composite
            "type": "composite" if payload.is_file and payload.text else ("file" if payload.is_file else "text"),
            "content": payload.answer,
            "mime_type": payload.mime_type,
            "text": payload.text, # <--- Save the additional text
            "created_at": now_iso,
        }
        history.append(msg_obj)
    else:
        history.append({"role": "user", "type": "text", "content": payload.answer, "created_at": None})

    # construct conversation history for AI input
    conv_hist = []
    for m in history[:-1]:
        try:
            role = "model" if m.get("role") == "ai" else "user"
            
            # --- Key fix: Instead of using default values, explicit type checking is performed ---
            msg_type = m.get("type")
            parts = []

            if msg_type == "composite":
                # For composite messages, add both text and images simultaneously
                if m.get("text"):
                    parts.append(m.get("text"))
                if m.get("content") and m.get("mime_type"):
                    parts.append({"mime_type": m.get("mime_type"), "data": m.get("content")})

            elif msg_type == "file":
                # For pure file messages, add images and default prompts
                parts.append("Please analyze this math problem from the file.")
                if m.get("content") and m.get("mime_type"):
                    parts.append({"mime_type": m.get("mime_type"), "data": m.get("content")})

            elif msg_type == "text":
                # Only when the type is explicitly "text" will it be processed as text
                if m.get("content"):
                    parts.append(m.get("content"))
            
            # For old data without a type field, this loop body will not add any parts.
            # Thus, safely ignore them and avoid contaminating the history sent to the AI.

            if parts:
                conv_hist.append({"role": role, "parts": parts})
        except Exception:
            continue

    # current problem to be sent to AI
    # -- Solution: Reconstruct the construction logic of the current problem as well --
    problem = {}
    if is_file and mime_type:
        # If it is a file type (including composite), build a dictionary containing all the information
        problem["type"] = "file" # Uniformly use the 'file' type for generate_socratic_hint
        problem["content"] = payload.answer # base64 content
        problem["mime_type"] = mime_type
        problem["text"] = payload.text # Additional text
    else:
        # If it is plain text
        problem["type"] = "text"
        problem["content"] = payload.answer

    # generate Socratic hint
    try:
        syllabus_context = _safe_load_syllabus_context(db, int(sess.user_id))
        ai_text = generate_socratic_hint(problem, conv_hist, syllabus_context=syllabus_context)
    except Exception:
        ai_text = "Thanks! I will think about it and get back to you."

    # record AI response
    history.append({"role": "ai", "type": "text", "content": ai_text, "created_at": None})

    # update chat history
    from datetime import datetime as _dt
    h.messages_json = history
    h.updated_at = _dt.utcnow()
    h.last_message_at = _dt.utcnow()
    if not h.title:
        # Prefer the first non-empty text message as title
        display_title: str | None = None
        for m in history:
            try:
                # --- Solution: Prioritize obtaining the title from the text field of the composite message ---
                if m.get("type") == "composite":
                    content = (m.get("text") or "").strip()
                    if content:
                        display_title = content[:50]
                        break
                # Secondly, obtain it from the content field of the text message
                if m.get("type", "text") == "text":
                    content = (m.get("content") or "").strip()
                    if content:
                        display_title = content[:50]
                        break
            except Exception:
                continue
        # If no text found, infer from the first message type
        if not display_title:
            m0 = history[0] if history else None
            # Infer the title by treating composite as a file type as well
            if isinstance(m0, dict) and m0.get("type") in ("file", "composite"):
                mt = (m0.get("mime_type") or "").lower()
                if "pdf" in mt:
                    display_title = "PDF problem"
                elif "image" in mt:
                    display_title = "Image problem"
                else:
                    display_title = "File problem"
            else:
                display_title = "Chat"
        h.title = display_title
    db.commit()

    return {"ok": True, "history_id": h.id, "reply": ai_text}
