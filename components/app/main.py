from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import auth, profile, dashboard, question, attempt, chat, worksheet, practice_history, achievements, syllabus
from .core.db import init_db, engine
from .core.config import settings
from sqlalchemy import text
from sqlalchemy import inspect as sa_inspect


def create_app() -> FastAPI:
    app = FastAPI(title="AI Math Tutor Backend", version="0.1.0")
    # CORS: Allows cross-domain and pre-checking (OPTIONS) initiated by local static pages/different ports
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(dashboard.router)
    app.include_router(question.router)
    app.include_router(attempt.router)
    app.include_router(chat.router)
    app.include_router(worksheet.router)
    app.include_router(practice_history.router)
    app.include_router(achievements.router)
    app.include_router(syllabus.router)
    return app


app = create_app()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/health/db")
def health_db():
    try:
        # Basic Connection Test
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        # Table Existence Check
        insp = sa_inspect(engine)
        tables = sorted(insp.get_table_names())
        return {
            "ok": True,
            "database_url": settings.database_url,
            "connected": True,
            "has_users_table": ("users" in tables),
            "tables": tables,
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})

