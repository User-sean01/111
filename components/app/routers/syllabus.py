from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import inspect as sa_inspect, text
from sqlalchemy.orm import Session

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..services.syllabus_legacy_adapter import (
    _build_legacy_stream_tree,
    _decode_legacy_stream_id,
    _is_legacy_curriculum_id,
    _legacy_curricula_available,
    _legacy_meta_for_curriculum_id,
    _legacy_settings_from_ids,
    _legacy_stream_id,
    _legacy_year_levels,
)

router = APIRouter(prefix="/syllabus", tags=["syllabus"])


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


def _get_user_id(db: Session, authorization: str | None, token: str | None) -> int:
    # All syllabus routes are user-scoped because settings and tree context are persisted per user.
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    return int(sess.user_id)


def _table_exists(db: Session, table_name: str) -> bool:
    try:
        return bool(sa_inspect(db.get_bind()).has_table(table_name))
    except Exception:
        return False


def _hierarchy_ready(db: Session) -> bool:
    # New curriculum path is usable only when all hierarchy tables are present.
    return all(
        _table_exists(db, t)
        for t in ("curricula", "year_levels", "streams", "topics", "subtopics", "content_points")
    )


def _ensure_user_settings_table(db: Session) -> None:
    # Keep user selection storage separate from syllabus structure tables.
    # This lets legacy and hierarchy modes coexist during rollout.
    dialect = (db.get_bind().dialect.name or "").lower()
    if dialect.startswith("sqlite"):
        sql = """
        CREATE TABLE IF NOT EXISTS user_syllabus_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            curriculum_id INTEGER NOT NULL,
            year_level_id INTEGER NOT NULL,
            stream_id INTEGER NOT NULL,
            subject_code TEXT NULL,
            syllabus_version TEXT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    else:
        sql = """
        CREATE TABLE IF NOT EXISTS user_syllabus_settings (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL UNIQUE,
            curriculum_id INT NOT NULL,
            year_level_id INT NOT NULL,
            stream_id INT NOT NULL,
            subject_code VARCHAR(32) NULL,
            syllabus_version VARCHAR(64) NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        )
        """
    db.execute(text(sql))
    db.commit()


def _display_label(year_name: str | None, stream_name: str | None) -> str:
    y = (year_name or "").strip()
    s = (stream_name or "").strip()
    if y and s:
        return f"{y} — {s}"
    return y or s or "Syllabus"


def _first_stream_for_year(db: Session, year_level_id: int) -> dict | None:
    row = db.execute(
        text(
            """
            SELECT id, name
            FROM streams
            WHERE year_level_id = :yid
            ORDER BY sort_order, id
            LIMIT 1
            """
        ),
        {"yid": year_level_id},
    ).mappings().first()
    return dict(row) if row else None


def _upsert_user_settings(
    db: Session,
    user_id: int,
    curriculum_id: int,
    year_level_id: int,
    stream_id: int,
    subject_code: str | None,
    syllabus_version: str | None,
) -> None:
    # Single upsert path used by manual save and auto-default initialization.
    existing = db.execute(
        text("SELECT id FROM user_syllabus_settings WHERE user_id = :uid LIMIT 1"),
        {"uid": user_id},
    ).mappings().first()

    if existing:
        db.execute(
            text(
                """
                UPDATE user_syllabus_settings
                SET curriculum_id = :cid,
                    year_level_id = :yid,
                    stream_id = :sid,
                    subject_code = :subject_code,
                    syllabus_version = :syllabus_version,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = :uid
                """
            ),
            {
                "cid": curriculum_id,
                "yid": year_level_id,
                "sid": stream_id,
                "subject_code": subject_code,
                "syllabus_version": syllabus_version,
                "uid": user_id,
            },
        )
    else:
        db.execute(
            text(
                """
                INSERT INTO user_syllabus_settings
                    (user_id, curriculum_id, year_level_id, stream_id, subject_code, syllabus_version)
                VALUES
                    (:uid, :cid, :yid, :sid, :subject_code, :syllabus_version)
                """
            ),
            {
                "uid": user_id,
                "cid": curriculum_id,
                "yid": year_level_id,
                "sid": stream_id,
                "subject_code": subject_code,
                "syllabus_version": syllabus_version,
            },
        )
    db.commit()


def _load_saved_settings(db: Session, user_id: int) -> dict | None:
    _ensure_user_settings_table(db)

    raw = db.execute(
        text(
            """
            SELECT curriculum_id, year_level_id, stream_id, subject_code, syllabus_version
            FROM user_syllabus_settings
            WHERE user_id = :uid
            LIMIT 1
            """
        ),
        {"uid": user_id},
    ).mappings().first()
    if not raw:
        return None

    curriculum_id = int(raw["curriculum_id"])
    year_level_id = int(raw["year_level_id"])
    stream_id = int(raw["stream_id"])

    if _is_legacy_curriculum_id(curriculum_id):
        # Decode legacy rows into the same response contract used by hierarchy mode.
        legacy = _legacy_settings_from_ids(
            curriculum_id=curriculum_id,
            year_level_id=year_level_id,
            subject_code=raw["subject_code"],
            syllabus_version=raw["syllabus_version"],
            source="saved",
        )
        if legacy:
            return legacy

    if not _hierarchy_ready(db):
        return {
            "curriculum_id": curriculum_id,
            "curriculum_code": None,
            "curriculum_name": None,
            "year_level_id": year_level_id,
            "year_level_name": None,
            "stream_id": stream_id,
            "stream_name": None,
            "subject_code": raw["subject_code"],
            "syllabus_version": raw["syllabus_version"],
            "display_label": "Syllabus",
            "source": "saved",
            "selection_kind": "hierarchy",
        }

    row = db.execute(
        text(
            """
            SELECT s.curriculum_id, s.year_level_id, s.stream_id,
                   s.subject_code, s.syllabus_version,
                   c.code AS curriculum_code, c.name AS curriculum_name,
                   y.name AS year_level_name,
                   st.name AS stream_name
            FROM user_syllabus_settings s
            LEFT JOIN curricula c ON c.id = s.curriculum_id
            LEFT JOIN year_levels y ON y.id = s.year_level_id
            LEFT JOIN streams st ON st.id = s.stream_id
            WHERE s.user_id = :uid
            LIMIT 1
            """
        ),
        {"uid": user_id},
    ).mappings().first()
    if not row:
        return None

    year_name = row["year_level_name"]
    stream_name = row["stream_name"]
    return {
        "curriculum_id": int(row["curriculum_id"]),
        "curriculum_code": row["curriculum_code"],
        "curriculum_name": row["curriculum_name"],
        "year_level_id": int(row["year_level_id"]),
        "year_level_name": year_name,
        "stream_id": int(row["stream_id"]),
        "stream_name": stream_name,
        "subject_code": row["subject_code"],
        "syllabus_version": row["syllabus_version"],
        "display_label": _display_label(year_name, stream_name),
        "source": "saved",
        "selection_kind": "hierarchy",
    }


def _pick_default_hierarchy_ids(db: Session) -> tuple[int, int, int] | None:
    # First choice for dev environment: NSW Year 7, first stream by sort_order.
    if not _hierarchy_ready(db):
        return None

    preferred = db.execute(
        text(
            """
            SELECT c.id AS curriculum_id, y.id AS year_level_id, st.id AS stream_id
            FROM curricula c
            JOIN year_levels y ON y.curriculum_id = c.id
            JOIN streams st ON st.year_level_id = y.id
            WHERE y.name = 'Year 7'
              AND (c.code = 'NSW' OR c.name LIKE '%NSW%')
            ORDER BY st.sort_order, st.id
            LIMIT 1
            """
        )
    ).mappings().first()
    if preferred:
        return (
            int(preferred["curriculum_id"]),
            int(preferred["year_level_id"]),
            int(preferred["stream_id"]),
        )

    # Fallback keeps startup deterministic even if NSW seed is absent.
    fallback = db.execute(
        text(
            """
            SELECT c.id AS curriculum_id, y.id AS year_level_id, st.id AS stream_id
            FROM curricula c
            JOIN year_levels y ON y.curriculum_id = c.id
            JOIN streams st ON st.year_level_id = y.id
            ORDER BY y.sort_order, y.id, st.sort_order, st.id
            LIMIT 1
            """
        )
    ).mappings().first()
    if fallback:
        return (
            int(fallback["curriculum_id"]),
            int(fallback["year_level_id"]),
            int(fallback["stream_id"]),
        )
    return None


def _ensure_default_settings(db: Session, user_id: int) -> dict:
    # Autocreate a first-time setting so Learning Overview has a stable source of truth.
    existing = _load_saved_settings(db, user_id)
    if existing:
        return existing

    default_ids = _pick_default_hierarchy_ids(db)
    if not default_ids:
        raise HTTPException(status_code=400, detail="default syllabus not configured")

    curriculum_id, year_level_id, stream_id = default_ids
    _upsert_user_settings(
        db=db,
        user_id=user_id,
        curriculum_id=curriculum_id,
        year_level_id=year_level_id,
        stream_id=stream_id,
        subject_code="MATH",
        syllabus_version=None,
    )

    saved = _load_saved_settings(db, user_id)
    if not saved:
        raise HTTPException(status_code=500, detail="failed to initialize syllabus settings")
    saved["source"] = "auto_default"
    return saved


class SyllabusSettingsIn(BaseModel):
    curriculum_id: int
    year_level_id: int
    stream_id: int | None = None
    subject_code: str | None = None
    syllabus_version: str | None = None


@router.get("/settings")
def get_settings(
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = _get_user_id(db, authorization, token)

    saved = _load_saved_settings(db, user_id)
    if saved:
        return {"ok": True, "has_saved": True, "settings": saved}

    defaulted = _ensure_default_settings(db, user_id)
    return {"ok": True, "has_saved": True, "settings": defaulted}


@router.put("/settings")
def save_settings(
    payload: SyllabusSettingsIn,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = _get_user_id(db, authorization, token)
    _ensure_user_settings_table(db)

    if _is_legacy_curriculum_id(payload.curriculum_id):
        # Legacy mode only supports Y4-Y6 by design; Y7+ should use hierarchy tables.
        meta = _legacy_meta_for_curriculum_id(payload.curriculum_id)
        if not meta:
            raise HTTPException(status_code=400, detail="invalid legacy curriculum")

        allowed_years = _legacy_year_levels(db, meta["code"])
        if int(payload.year_level_id) not in allowed_years:
            raise HTTPException(status_code=400, detail="invalid year_level for selected legacy curriculum")

        stream_id = _legacy_stream_id(payload.curriculum_id, int(payload.year_level_id))
        _upsert_user_settings(
            db=db,
            user_id=user_id,
            curriculum_id=payload.curriculum_id,
            year_level_id=int(payload.year_level_id),
            stream_id=stream_id,
            subject_code=payload.subject_code,
            syllabus_version=payload.syllabus_version,
        )
        saved = _load_saved_settings(db, user_id)
        return {"ok": True, "has_saved": True, "settings": saved}

    if not _hierarchy_ready(db):
        raise HTTPException(status_code=400, detail="curriculum hierarchy tables not available")

    year_row = db.execute(
        text(
            """
            SELECT y.id, y.name, y.curriculum_id
            FROM year_levels y
            WHERE y.id = :yid
            LIMIT 1
            """
        ),
        {"yid": payload.year_level_id},
    ).mappings().first()
    if not year_row:
        raise HTTPException(status_code=400, detail="invalid year_level_id")
    if int(year_row["curriculum_id"]) != int(payload.curriculum_id):
        raise HTTPException(status_code=400, detail="year_level does not belong to curriculum")

    stream_id = payload.stream_id
    if stream_id is None:
        first = _first_stream_for_year(db, int(payload.year_level_id))
        if not first:
            raise HTTPException(status_code=400, detail="no stream available for selected year level")
        stream_id = int(first["id"])

    stream_row = db.execute(
        text(
            """
            SELECT id, name
            FROM streams
            WHERE id = :sid AND year_level_id = :yid
            LIMIT 1
            """
        ),
        {"sid": stream_id, "yid": payload.year_level_id},
    ).mappings().first()
    if not stream_row:
        raise HTTPException(status_code=400, detail="stream does not belong to year_level")

    _upsert_user_settings(
        db=db,
        user_id=user_id,
        curriculum_id=payload.curriculum_id,
        year_level_id=payload.year_level_id,
        stream_id=int(stream_id),
        subject_code=payload.subject_code,
        syllabus_version=payload.syllabus_version,
    )

    saved = _load_saved_settings(db, user_id)
    return {"ok": True, "has_saved": True, "settings": saved}


@router.get("/options")
def get_options(
    curriculum_id: int | None = None,
    year_level_id: int | None = None,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    _get_user_id(db, authorization, token)

    curricula = []
    if _hierarchy_ready(db):
        rows = db.execute(
            text("SELECT id, code, name FROM curricula ORDER BY id")
        ).mappings().all()
        curricula.extend([dict(r) for r in rows])

    # Keep legacy curricula visible in selector for Y4-Y6 users.
    curricula.extend(_legacy_curricula_available(db))

    year_levels = []
    if curriculum_id is not None:
        if _is_legacy_curriculum_id(curriculum_id):
            meta = _legacy_meta_for_curriculum_id(curriculum_id)
            if meta:
                years = _legacy_year_levels(db, meta["code"])
                year_levels = [{"id": y, "name": f"Year {y}", "sort_order": y} for y in years]
        elif _hierarchy_ready(db):
            year_levels = [
                dict(r)
                for r in db.execute(
                    text(
                        """
                        SELECT id, name, sort_order
                        FROM year_levels
                        WHERE curriculum_id = :cid
                        ORDER BY sort_order, id
                        """
                    ),
                    {"cid": curriculum_id},
                ).mappings().all()
            ]

    streams = []
    if year_level_id is not None:
        if curriculum_id is not None and _is_legacy_curriculum_id(curriculum_id):
            streams = [
                {
                    "id": _legacy_stream_id(curriculum_id, int(year_level_id)),
                    "name": "General",
                    "sort_order": 1,
                }
            ]
        elif _hierarchy_ready(db):
            streams = [
                dict(r)
                for r in db.execute(
                    text(
                        """
                        SELECT id, name, sort_order
                        FROM streams
                        WHERE year_level_id = :yid
                        ORDER BY sort_order, id
                        """
                    ),
                    {"yid": year_level_id},
                ).mappings().all()
            ]

    return {
        "ok": True,
        "curricula": curricula,
        "year_levels": year_levels,
        "streams": streams,
    }


@router.get("/stream-tree")
def get_stream_tree(
    stream_id: int | None = None,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = _get_user_id(db, authorization, token)

    # Explicit stream_id is accepted for deep links and direct testing.
    if stream_id is not None:
        decoded = _decode_legacy_stream_id(int(stream_id))
        if decoded:
            curriculum_id, year_level_id = decoded
            meta = _legacy_meta_for_curriculum_id(curriculum_id)
            if not meta:
                raise HTTPException(status_code=404, detail="legacy stream not found")
            context = {
                "selection_kind": "legacy",
                "curriculum_code": meta["code"],
                "curriculum_name": meta["name"],
                "year_level_id": year_level_id,
                "year_level_name": f"Year {year_level_id}",
                "stream_name": "General",
                "display_label": _display_label(f"Year {year_level_id}", "General"),
            }
            return _build_legacy_stream_tree(db, meta["code"], year_level_id, context, user_id)

    # Main path: use saved selection; if missing, initialize default once.
    selected = _load_saved_settings(db, user_id)
    if not selected:
        selected = _ensure_default_settings(db, user_id)

    if selected.get("selection_kind") == "legacy":
        curriculum_code = selected.get("curriculum_code")
        year_level_id = int(selected.get("year_level_id"))
        return _build_legacy_stream_tree(db, str(curriculum_code), year_level_id, selected, user_id)

    # Hierarchy mode materializes stream -> topics -> subtopics -> content_points.
    if not _hierarchy_ready(db):
        return {"ok": True, "context": None, "topics": []}

    chosen_stream_id = int(stream_id) if stream_id is not None else int(selected["stream_id"])
    context = db.execute(
        text(
            """
            SELECT st.id AS stream_id, st.name AS stream_name,
                   y.id AS year_level_id, y.name AS year_level_name,
                   c.id AS curriculum_id, c.code AS curriculum_code, c.name AS curriculum_name
            FROM streams st
            JOIN year_levels y ON y.id = st.year_level_id
            JOIN curricula c ON c.id = y.curriculum_id
            WHERE st.id = :sid
            LIMIT 1
            """
        ),
        {"sid": chosen_stream_id},
    ).mappings().first()
    if not context:
        raise HTTPException(status_code=404, detail="stream not found")

    topics_rows = db.execute(
        text(
            """
            SELECT id, name
            FROM topics
            WHERE stream_id = :sid
            ORDER BY sort_order, id
            """
        ),
        {"sid": chosen_stream_id},
    ).mappings().all()

    has_content_points = _table_exists(db, "content_points")
    topics = []
    for t in topics_rows:
        sub_rows = db.execute(
            text(
                """
                SELECT id, name
                FROM subtopics
                WHERE topic_id = :tid
                ORDER BY sort_order, id
                """
            ),
            {"tid": t["id"]},
        ).mappings().all()

        subtopics = []
        subtopic_mastery_values: list[float] = []
        for s in sub_rows:
            points: list[dict] = []
            if has_content_points:
                cp_rows = db.execute(
                    text(
                        """
                        SELECT label
                        FROM content_points
                        WHERE subtopic_id = :sid
                        ORDER BY sort_order, id
                        """
                    ),
                    {"sid": s["id"]},
                ).mappings().all()
                points = [
                    {"label": str(r["label"]).strip(), "mastery": 0.0}
                    for r in cp_rows
                    if str(r["label"]).strip()
                ]
            if not points:
                points = [{"label": "N/A", "mastery": 0.0}]

            subtopic_mastery = (
                sum(float(p.get("mastery", 0.0)) for p in points) / len(points)
                if points
                else 0.0
            )
            subtopic_mastery_values.append(subtopic_mastery)

            subtopics.append(
                {
                    "id": int(s["id"]),
                    "name": s["name"],
                    "mastery": subtopic_mastery,
                    "content_points": points,
                }
            )

        topic_mastery = (
            sum(subtopic_mastery_values) / len(subtopic_mastery_values)
            if subtopic_mastery_values
            else 0.0
        )
        topics.append(
            {
                "id": int(t["id"]),
                "name": t["name"],
                "mastery": topic_mastery,
                "subtopics": subtopics,
            }
        )

    ctx = dict(context)
    ctx["selection_kind"] = "hierarchy"
    ctx["display_label"] = _display_label(ctx.get("year_level_name"), ctx.get("stream_name"))
    return {"ok": True, "context": ctx, "topics": topics}
