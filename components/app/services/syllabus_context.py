from __future__ import annotations

from sqlalchemy import inspect as sa_inspect, text
from sqlalchemy.orm import Session

from .syllabus_legacy_adapter import (
    _build_legacy_stream_tree,
    _decode_legacy_stream_id,
    _is_legacy_curriculum_id,
    _legacy_curricula_available,
    _legacy_meta_for_curriculum_id,
    _legacy_settings_from_ids,
    _legacy_stream_id,
    _legacy_year_levels,
)

HIERARCHY_TABLES = (
    "curricula",
    "year_levels",
    "streams",
    "topics",
    "subtopics",
    "subsubtopics",
    "content_points",
)

LLM_MAX_TOPICS = 8
LLM_MAX_SUBTOPICS_PER_TOPIC = 4
LLM_MAX_CONTENT_POINTS_PER_SUBTOPIC = 3


# ---------------------------------------------------------------------------
# Domain exceptions – routers translate these into HTTP responses
# ---------------------------------------------------------------------------

class SyllabusError(Exception):
    """Base exception for syllabus service errors."""

    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class SyllabusNotFound(SyllabusError):
    """Raised when a requested syllabus resource does not exist."""

    def __init__(self, message: str = "resource not found"):
        super().__init__(message, status_code=404)


class SyllabusNotConfigured(SyllabusError):
    """Raised when the syllabus hierarchy is not available or defaults are missing."""

    def __init__(self, message: str = "syllabus not configured"):
        super().__init__(message, status_code=400)


# ---------------------------------------------------------------------------
# Module-level caches to avoid repeated DB introspection within a process
# ---------------------------------------------------------------------------

_settings_table_created: bool = False
_hierarchy_ready_cache: bool | None = None

STAGE_4_ID = -4001
STAGE_5_ID = -5001
STAGE_GROUPS: dict[int, dict] = {
    STAGE_4_ID: {
        "id": STAGE_4_ID,
        "label": "Stage 4 (Year 7-8)",
        "year_names": ("Year 7", "Year 8"),
        "canonical_year_name": "Year 7",
        "sort_order": 1,
    },
    STAGE_5_ID: {
        "id": STAGE_5_ID,
        "label": "Stage 5 (Year 9-10)",
        "year_names": ("Year 9", "Year 10"),
        "canonical_year_name": "Year 9",
        "sort_order": 2,
    },
}

YEAR_TO_STAGE: dict[str, int] = {}
for _stage_id, _stage in STAGE_GROUPS.items():
    for _year_name in _stage["year_names"]:
        YEAR_TO_STAGE[_year_name] = _stage_id


def _reset_caches() -> None:
    """Reset module-level caches (useful in tests)."""
    global _settings_table_created, _hierarchy_ready_cache
    _settings_table_created = False
    _hierarchy_ready_cache = None


def table_exists(db: Session, table_name: str) -> bool:
    try:
        return bool(sa_inspect(db.get_bind()).has_table(table_name))
    except Exception:
        return False


def hierarchy_ready(db: Session) -> bool:
    global _hierarchy_ready_cache
    if _hierarchy_ready_cache is not None:
        return _hierarchy_ready_cache
    result = all(table_exists(db, table_name) for table_name in HIERARCHY_TABLES)
    if result:
        _hierarchy_ready_cache = True
    return result


def display_label(year_name: str | None, stream_name: str | None) -> str:
    year = (year_name or "").strip()
    stream = (stream_name or "").strip()
    if year and stream:
        return f"{year} — {stream}"
    return year or stream or "Syllabus"


def _is_stage_alias_year_level_id(year_level_id: int) -> bool:
    # Stage aliases are synthetic IDs exposed to the settings UI.
    return int(year_level_id) in STAGE_GROUPS


def _stage_for_year_name(year_name: str | None) -> dict | None:
    # Map a concrete year label (for example "Year 7") to its stage group.
    if not year_name:
        return None
    stage_id = YEAR_TO_STAGE.get(str(year_name))
    if stage_id is None:
        return None
    return STAGE_GROUPS.get(stage_id)


def _is_nsw_curriculum(db: Session, curriculum_id: int) -> bool:
    # Stage 4/5 grouping only applies to NSW curriculum selections.
    row = db.execute(
        text("SELECT code FROM curricula WHERE id = :curriculum_id LIMIT 1"),
        {"curriculum_id": curriculum_id},
    ).mappings().first()
    return bool(row and str(row["code"] or "").strip().lower() == "nsw")


def ensure_user_settings_table(db: Session) -> None:
    global _settings_table_created
    if _settings_table_created:
        return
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
    _settings_table_created = True


def first_stream_for_year(db: Session, year_level_id: int) -> dict | None:
    row = db.execute(
        text(
            """
            SELECT id, name
            FROM streams
            WHERE year_level_id = :year_level_id
            ORDER BY sort_order, id
            LIMIT 1
            """
        ),
        {"year_level_id": year_level_id},
    ).mappings().first()
    return dict(row) if row else None


def upsert_user_settings(
    db: Session,
    user_id: int,
    curriculum_id: int,
    year_level_id: int,
    stream_id: int,
    subject_code: str | None,
    syllabus_version: str | None,
) -> None:
    ensure_user_settings_table(db)
    existing = db.execute(
        text("SELECT id FROM user_syllabus_settings WHERE user_id = :user_id LIMIT 1"),
        {"user_id": user_id},
    ).mappings().first()

    if existing:
        db.execute(
            text(
                """
                UPDATE user_syllabus_settings
                SET curriculum_id = :curriculum_id,
                    year_level_id = :year_level_id,
                    stream_id = :stream_id,
                    subject_code = :subject_code,
                    syllabus_version = :syllabus_version,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = :user_id
                """
            ),
            {
                "curriculum_id": curriculum_id,
                "year_level_id": year_level_id,
                "stream_id": stream_id,
                "subject_code": subject_code,
                "syllabus_version": syllabus_version,
                "user_id": user_id,
            },
        )
    else:
        db.execute(
            text(
                """
                INSERT INTO user_syllabus_settings
                    (user_id, curriculum_id, year_level_id, stream_id, subject_code, syllabus_version)
                VALUES
                    (:user_id, :curriculum_id, :year_level_id, :stream_id, :subject_code, :syllabus_version)
                """
            ),
            {
                "user_id": user_id,
                "curriculum_id": curriculum_id,
                "year_level_id": year_level_id,
                "stream_id": stream_id,
                "subject_code": subject_code,
                "syllabus_version": syllabus_version,
            },
        )
    db.commit()


def load_saved_settings(db: Session, user_id: int) -> dict | None:
    ensure_user_settings_table(db)
    raw = db.execute(
        text(
            """
            SELECT curriculum_id, year_level_id, stream_id, subject_code, syllabus_version
            FROM user_syllabus_settings
            WHERE user_id = :user_id
            LIMIT 1
            """
        ),
        {"user_id": user_id},
    ).mappings().first()
    if not raw:
        return None

    curriculum_id = int(raw["curriculum_id"])
    year_level_id = int(raw["year_level_id"])
    stream_id = int(raw["stream_id"])

    if _is_legacy_curriculum_id(curriculum_id):
        return _legacy_settings_from_ids(
            curriculum_id=curriculum_id,
            year_level_id=year_level_id,
            subject_code=raw["subject_code"],
            syllabus_version=raw["syllabus_version"],
            source="saved",
        )

    if not hierarchy_ready(db):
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
            WHERE s.user_id = :user_id
            LIMIT 1
            """
        ),
        {"user_id": user_id},
    ).mappings().first()
    if not row:
        return None

    year_name = row["year_level_name"]
    stream_name = row["stream_name"]
    normalized_year_level_id = int(row["year_level_id"])
    normalized_stream_id = int(row["stream_id"])

    if str(row["curriculum_code"] or "").strip().lower() == "nsw":
        stage = _stage_for_year_name(str(year_name or ""))
        if stage:
            normalized_year_level_id = int(stage["id"])
            year_name = stage["label"]
            canonical_stream = db.execute(
                text(
                    """
                    SELECT st.id
                    FROM streams st
                    JOIN year_levels y ON y.id = st.year_level_id
                    WHERE y.curriculum_id = :curriculum_id
                      AND y.name = :canonical_year_name
                      AND st.name = :stream_name
                    ORDER BY st.sort_order, st.id
                    LIMIT 1
                    """
                ),
                {
                    "curriculum_id": int(row["curriculum_id"]),
                    "canonical_year_name": stage["canonical_year_name"],
                    "stream_name": stream_name,
                },
            ).mappings().first()
            if canonical_stream:
                normalized_stream_id = int(canonical_stream["id"])

    return {
        "curriculum_id": int(row["curriculum_id"]),
        "curriculum_code": row["curriculum_code"],
        "curriculum_name": row["curriculum_name"],
        "year_level_id": normalized_year_level_id,
        "year_level_name": year_name,
        "stream_id": normalized_stream_id,
        "stream_name": stream_name,
        "subject_code": row["subject_code"],
        "syllabus_version": row["syllabus_version"],
        "display_label": display_label(year_name, stream_name),
        "source": "saved",
        "selection_kind": "hierarchy",
    }


def pick_default_hierarchy_ids(db: Session) -> tuple[int, int, int] | None:
    if not hierarchy_ready(db):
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


def ensure_default_settings(db: Session, user_id: int) -> dict:
    existing = load_saved_settings(db, user_id)
    if existing:
        return existing

    default_ids = pick_default_hierarchy_ids(db)
    if not default_ids:
        raise SyllabusNotConfigured("default syllabus not configured")

    curriculum_id, year_level_id, stream_id = default_ids
    upsert_user_settings(
        db=db,
        user_id=user_id,
        curriculum_id=curriculum_id,
        year_level_id=year_level_id,
        stream_id=stream_id,
        subject_code="MATH",
        syllabus_version=None,
    )

    saved = load_saved_settings(db, user_id)
    if not saved:
        raise SyllabusError("failed to initialize syllabus settings", status_code=500)
    saved["source"] = "auto_default"
    return saved


def get_syllabus_settings(db: Session, user_id: int) -> dict:
    saved = load_saved_settings(db, user_id)
    if saved:
        return {"ok": True, "has_saved": True, "settings": saved}
    defaulted = ensure_default_settings(db, user_id)
    return {"ok": True, "has_saved": True, "settings": defaulted}


def save_syllabus_settings(
    db: Session,
    user_id: int,
    curriculum_id: int,
    year_level_id: int,
    stream_id: int | None = None,
    subject_code: str | None = None,
    syllabus_version: str | None = None,
) -> dict:
    ensure_user_settings_table(db)

    if _is_legacy_curriculum_id(curriculum_id):
        meta = _legacy_meta_for_curriculum_id(curriculum_id)
        if not meta:
            raise SyllabusError("invalid legacy curriculum")

        allowed_years = _legacy_year_levels(db, meta["code"])
        if int(year_level_id) not in allowed_years:
            raise SyllabusError("invalid year_level for selected legacy curriculum")

        upsert_user_settings(
            db=db,
            user_id=user_id,
            curriculum_id=curriculum_id,
            year_level_id=int(year_level_id),
            stream_id=_legacy_stream_id(curriculum_id, int(year_level_id)),
            subject_code=subject_code,
            syllabus_version=syllabus_version,
        )
        saved = load_saved_settings(db, user_id)
        return {"ok": True, "has_saved": True, "settings": saved}

    if not hierarchy_ready(db):
        raise SyllabusNotConfigured("curriculum hierarchy tables not available")

    resolved_year_level_id = int(year_level_id)
    selected_stream_id = stream_id

    if _is_stage_alias_year_level_id(resolved_year_level_id):
        if not _is_nsw_curriculum(db, int(curriculum_id)):
            raise SyllabusError("stage selection is only available for NSW curriculum")

        stage = STAGE_GROUPS.get(resolved_year_level_id)
        if not stage:
            raise SyllabusError("invalid stage selection")

        canonical_year_row = db.execute(
            text(
                """
                SELECT id
                FROM year_levels
                WHERE curriculum_id = :curriculum_id
                  AND name = :canonical_year_name
                LIMIT 1
                """
            ),
            {
                "curriculum_id": curriculum_id,
                "canonical_year_name": stage["canonical_year_name"],
            },
        ).mappings().first()
        if not canonical_year_row:
            raise SyllabusError("stage is not configured in selected curriculum")
        resolved_year_level_id = int(canonical_year_row["id"])

        if selected_stream_id is None:
            first = first_stream_for_year(db, resolved_year_level_id)
            if not first:
                raise SyllabusError("no stream available for selected stage")
            selected_stream_id = int(first["id"])
        else:
            stream_any = db.execute(
                text(
                    """
                    SELECT st.id, st.name, y.name AS year_level_name
                    FROM streams st
                    JOIN year_levels y ON y.id = st.year_level_id
                    WHERE st.id = :stream_id
                      AND y.curriculum_id = :curriculum_id
                    LIMIT 1
                    """
                ),
                {"stream_id": selected_stream_id, "curriculum_id": curriculum_id},
            ).mappings().first()
            if not stream_any:
                raise SyllabusError("invalid stream_id")
            if str(stream_any["year_level_name"]) not in stage["year_names"]:
                raise SyllabusError("stream does not belong to selected stage")

            canonical_stream = db.execute(
                text(
                    """
                    SELECT st.id
                    FROM streams st
                    JOIN year_levels y ON y.id = st.year_level_id
                    WHERE y.curriculum_id = :curriculum_id
                      AND y.name = :canonical_year_name
                      AND st.name = :stream_name
                    ORDER BY st.sort_order, st.id
                    LIMIT 1
                    """
                ),
                {
                    "curriculum_id": curriculum_id,
                    "canonical_year_name": stage["canonical_year_name"],
                    "stream_name": stream_any["name"],
                },
            ).mappings().first()
            selected_stream_id = int(canonical_stream["id"]) if canonical_stream else int(selected_stream_id)

    else:
        year_row = db.execute(
            text(
                """
                SELECT y.id, y.curriculum_id
                FROM year_levels y
                WHERE y.id = :year_level_id
                LIMIT 1
                """
            ),
            {"year_level_id": resolved_year_level_id},
        ).mappings().first()
        if not year_row:
            raise SyllabusError("invalid year_level_id")
        if int(year_row["curriculum_id"]) != int(curriculum_id):
            raise SyllabusError("year_level does not belong to curriculum")

        if selected_stream_id is None:
            first = first_stream_for_year(db, resolved_year_level_id)
            if not first:
                raise SyllabusError("no stream available for selected year level")
            selected_stream_id = int(first["id"])

        stream_row = db.execute(
            text(
                """
                SELECT id
                FROM streams
                WHERE id = :stream_id AND year_level_id = :year_level_id
                LIMIT 1
                """
            ),
            {"stream_id": selected_stream_id, "year_level_id": resolved_year_level_id},
        ).mappings().first()
        if not stream_row:
            raise SyllabusError("stream does not belong to year_level")

    upsert_user_settings(
        db=db,
        user_id=user_id,
        curriculum_id=curriculum_id,
        year_level_id=resolved_year_level_id,
        stream_id=int(selected_stream_id),
        subject_code=subject_code,
        syllabus_version=syllabus_version,
    )

    saved = load_saved_settings(db, user_id)
    return {"ok": True, "has_saved": True, "settings": saved}


def get_syllabus_options(
    db: Session,
    curriculum_id: int | None = None,
    year_level_id: int | None = None,
) -> dict:
    curricula: list[dict] = []
    if hierarchy_ready(db):
        rows = db.execute(text("SELECT id, code, name FROM curricula ORDER BY id")).mappings().all()
        curricula.extend([dict(row) for row in rows])
    curricula.extend(_legacy_curricula_available(db))

    year_levels: list[dict] = []
    if curriculum_id is not None:
        if _is_legacy_curriculum_id(curriculum_id):
            meta = _legacy_meta_for_curriculum_id(curriculum_id)
            if meta:
                years = _legacy_year_levels(db, meta["code"])
                year_levels = [{"id": year, "name": f"Year {year}", "sort_order": year} for year in years]
        elif hierarchy_ready(db):
            raw_year_levels = [
                dict(row)
                for row in db.execute(
                    text(
                        """
                        SELECT id, name, sort_order
                        FROM year_levels
                        WHERE curriculum_id = :curriculum_id
                        ORDER BY sort_order, id
                        """
                    ),
                    {"curriculum_id": curriculum_id},
                ).mappings().all()
            ]
            if _is_nsw_curriculum(db, int(curriculum_id)):
                present_year_names = {str(row["name"]) for row in raw_year_levels}
                year_levels = []
                for stage in STAGE_GROUPS.values():
                    if any(year_name in present_year_names for year_name in stage["year_names"]):
                        year_levels.append(
                            {
                                "id": int(stage["id"]),
                                "name": str(stage["label"]),
                                "sort_order": int(stage["sort_order"]),
                            }
                        )
                for row in raw_year_levels:
                    if str(row["name"]) in YEAR_TO_STAGE:
                        continue
                    year_levels.append(row)
            else:
                year_levels = raw_year_levels

    streams: list[dict] = []
    if year_level_id is not None:
        if curriculum_id is not None and _is_legacy_curriculum_id(curriculum_id):
            streams = [{"id": _legacy_stream_id(curriculum_id, int(year_level_id)), "name": "General", "sort_order": 1}]
        elif curriculum_id is not None and _is_stage_alias_year_level_id(int(year_level_id)):
            stage = STAGE_GROUPS.get(int(year_level_id))
            if stage and _is_nsw_curriculum(db, int(curriculum_id)):
                rows = db.execute(
                    text(
                        """
                        SELECT st.id, st.name, st.sort_order, y.name AS year_level_name
                        FROM streams st
                        JOIN year_levels y ON y.id = st.year_level_id
                        WHERE y.curriculum_id = :curriculum_id
                          AND (y.name = :year_name_a OR y.name = :year_name_b)
                        ORDER BY y.sort_order, st.sort_order, st.id
                        """
                    ),
                    {
                        "curriculum_id": curriculum_id,
                        "year_name_a": stage["year_names"][0],
                        "year_name_b": stage["year_names"][1],
                    },
                ).mappings().all()
                dedup_by_name: dict[str, dict] = {}
                for row in rows:
                    key = str(row["name"])
                    existing = dedup_by_name.get(key)
                    if not existing:
                        dedup_by_name[key] = dict(row)
                        continue
                    if str(row["year_level_name"]) == str(stage["canonical_year_name"]):
                        dedup_by_name[key] = dict(row)
                streams = [
                    {
                        "id": int(row["id"]),
                        "name": str(row["name"]),
                        "sort_order": int(row["sort_order"]),
                    }
                    for row in sorted(
                        dedup_by_name.values(),
                        key=lambda item: (int(item["sort_order"]), int(item["id"])),
                    )
                ]
        elif hierarchy_ready(db):
            streams = [
                dict(row)
                for row in db.execute(
                    text(
                        """
                        SELECT id, name, sort_order
                        FROM streams
                        WHERE year_level_id = :year_level_id
                        ORDER BY sort_order, id
                        """
                    ),
                    {"year_level_id": year_level_id},
                ).mappings().all()
            ]

    return {"ok": True, "curricula": curricula, "year_levels": year_levels, "streams": streams}


def _load_user_topic_mastery(db: Session, user_id: int, topic_ids: list[int]) -> dict[int, float]:
    """Load user mastery for topics from user_topic_mastery table."""
    if not topic_ids:
        return {}
    if not table_exists(db, "user_topic_mastery"):
        return {}

    placeholders = ",".join([":t" + str(i) for i in range(len(topic_ids))])
    params = {"uid": user_id}
    for i, tid in enumerate(topic_ids):
        params["t" + str(i)] = tid

    rows = db.execute(
        text(f"""
            SELECT topic_id, mastery
            FROM user_topic_mastery
            WHERE user_id = :uid AND topic_id IN ({placeholders})
        """),
        params,
    ).mappings().all()

    return {int(r["topic_id"]): float(r["mastery"]) for r in rows}


def _load_user_subtopic_mastery(db: Session, user_id: int, subtopic_ids: list[int]) -> dict[int, float]:
    """Load user mastery for subtopics from user_subtopic_mastery table."""
    if not subtopic_ids:
        return {}
    if not table_exists(db, "user_subtopic_mastery"):
        return {}

    placeholders = ",".join([":s" + str(i) for i in range(len(subtopic_ids))])
    params = {"uid": user_id}
    for i, sid in enumerate(subtopic_ids):
        params["s" + str(i)] = sid

    rows = db.execute(
        text(f"""
            SELECT subtopic_id, mastery
            FROM user_subtopic_mastery
            WHERE user_id = :uid AND subtopic_id IN ({placeholders})
        """),
        params,
    ).mappings().all()

    return {int(r["subtopic_id"]): float(r["mastery"]) for r in rows}


def _load_user_content_point_mastery(db: Session, user_id: int, content_point_ids: list[int]) -> dict[int, float]:
    """Load user mastery for content points from user_content_point_mastery table."""
    if not content_point_ids:
        return {}
    if not table_exists(db, "user_content_point_mastery"):
        return {}

    placeholders = ",".join([":c" + str(i) for i in range(len(content_point_ids))])
    params = {"uid": user_id}
    for i, cid in enumerate(content_point_ids):
        params["c" + str(i)] = cid

    rows = db.execute(
        text(f"""
            SELECT content_point_id, mastery
            FROM user_content_point_mastery
            WHERE user_id = :uid AND content_point_id IN ({placeholders})
        """),
        params,
    ).mappings().all()

    return {int(r["content_point_id"]): float(r["mastery"]) for r in rows}


def build_stream_tree(
    db: Session,
    user_id: int,
    stream_id: int | None = None,
) -> dict:
    if stream_id is not None:
        decoded = _decode_legacy_stream_id(int(stream_id))
        if decoded:
            curriculum_id, year_level_id = decoded
            meta = _legacy_meta_for_curriculum_id(curriculum_id)
            if not meta:
                raise SyllabusNotFound("legacy stream not found")
            context = {
                "selection_kind": "legacy",
                "curriculum_code": meta["code"],
                "curriculum_name": meta["name"],
                "year_level_id": year_level_id,
                "year_level_name": f"Year {year_level_id}",
                "stream_name": "General",
                "display_label": display_label(f"Year {year_level_id}", "General"),
            }
            return _build_legacy_stream_tree(db, meta["code"], year_level_id, context, user_id)

    selected = load_saved_settings(db, user_id)
    if not selected:
        selected = ensure_default_settings(db, user_id)

    if selected.get("selection_kind") == "legacy":
        curriculum_code = selected.get("curriculum_code")
        year_level_id = int(selected.get("year_level_id"))
        return _build_legacy_stream_tree(db, str(curriculum_code), year_level_id, selected, user_id)

    if not hierarchy_ready(db):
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
            WHERE st.id = :stream_id
            LIMIT 1
            """
        ),
        {"stream_id": chosen_stream_id},
    ).mappings().first()
    if not context:
        raise SyllabusNotFound("stream not found")

    topics_rows = db.execute(
        text(
            """
            SELECT id, name
            FROM topics
            WHERE stream_id = :stream_id
            ORDER BY sort_order, id
            """
        ),
        {"stream_id": chosen_stream_id},
    ).mappings().all()

    has_content_points = table_exists(db, "content_points")
    has_subsubtopics = table_exists(db, "subsubtopics")

    # First pass: collect all IDs for batch mastery lookup
    topic_ids = [int(t["id"]) for t in topics_rows]
    all_subtopic_ids: list[int] = []
    all_content_point_ids: list[int] = []

    # Collect subtopic IDs
    if topic_ids:
        sub_id_rows = db.execute(
            text("""
                SELECT id FROM subtopics
                WHERE topic_id IN :topic_ids
            """),
            {"topic_ids": tuple(topic_ids) if len(topic_ids) > 1 else (topic_ids[0],)},
        ).mappings().all()
        all_subtopic_ids = [int(r["id"]) for r in sub_id_rows]

    # Collect content point IDs
    if has_content_points and has_subsubtopics and all_subtopic_ids:
        cp_id_rows = db.execute(
            text("""
                SELECT cp.id
                FROM content_points cp
                JOIN subsubtopics sst ON sst.id = cp.subsubtopic_id
                WHERE sst.subtopic_id IN :subtopic_ids
            """),
            {"subtopic_ids": tuple(all_subtopic_ids) if len(all_subtopic_ids) > 1 else (all_subtopic_ids[0],)},
        ).mappings().all()
        all_content_point_ids = [int(r["id"]) for r in cp_id_rows]

    # Batch load mastery data
    topic_mastery_map = _load_user_topic_mastery(db, user_id, topic_ids)
    subtopic_mastery_map = _load_user_subtopic_mastery(db, user_id, all_subtopic_ids)
    content_point_mastery_map = _load_user_content_point_mastery(db, user_id, all_content_point_ids)

    topics: list[dict] = []
    for topic_row in topics_rows:
        sub_rows = db.execute(
            text(
                """
                SELECT id, name
                FROM subtopics
                WHERE topic_id = :topic_id
                ORDER BY sort_order, id
                """
            ),
            {"topic_id": topic_row["id"]},
        ).mappings().all()

        subtopics: list[dict] = []
        subtopic_mastery_values: list[float] = []
        for subtopic_row in sub_rows:
            points: list[dict] = []
            subsubtopics: list[dict] = []
            if has_subsubtopics and has_content_points:
                cp_rows = db.execute(
                    text(
                        """
                        SELECT sst.id AS subsubtopic_id,
                               sst.name AS subsubtopic_name,
                               cp.id AS content_point_id,
                               cp.label
                        FROM subsubtopics sst
                        LEFT JOIN content_points cp ON cp.subsubtopic_id = sst.id
                        WHERE sst.subtopic_id = :subtopic_id
                        ORDER BY sst.sort_order, sst.id, cp.sort_order, cp.id
                        """
                    ),
                    {"subtopic_id": subtopic_row["id"]},
                ).mappings().all()
                subsubtopic_map: dict[int, dict] = {}
                points = []
                for row in cp_rows:
                    subsubtopic_id = row["subsubtopic_id"]
                    if subsubtopic_id is None:
                        continue

                    subsubtopic_name = str(row["subsubtopic_name"] or "").strip() or "N/A"
                    node = subsubtopic_map.get(int(subsubtopic_id))
                    if not node:
                        node = {
                            "id": int(subsubtopic_id),
                            "name": subsubtopic_name,
                            "mastery": 0.0,
                            "content_points": [],
                        }
                        subsubtopic_map[int(subsubtopic_id)] = node

                    label = str(row["label"] or "").strip()
                    content_point_id = row["content_point_id"]
                    if label and content_point_id:
                        cp_mastery = content_point_mastery_map.get(int(content_point_id), 0.0)
                        point = {"label": label, "mastery": cp_mastery, "id": int(content_point_id)}
                        if subsubtopic_name:
                            point["subsubtopic_name"] = subsubtopic_name
                        points.append(point)
                        node["content_points"].append({"label": label, "mastery": cp_mastery, "id": int(content_point_id)})

                for node in subsubtopic_map.values():
                    node_points = list(node.get("content_points") or [])
                    if not node_points:
                        node_points = [{"label": "N/A", "mastery": 0.0}]
                    node_mastery = (
                        sum(float(point.get("mastery", 0.0)) for point in node_points) / len(node_points)
                        if node_points
                        else 0.0
                    )
                    node["content_points"] = node_points
                    node["mastery"] = node_mastery
                    subsubtopics.append(node)
            elif has_content_points:
                cp_rows = db.execute(
                    text(
                        """
                        SELECT id, label
                        FROM content_points
                        WHERE subtopic_id = :subtopic_id
                        ORDER BY sort_order, id
                        """
                    ),
                    {"subtopic_id": subtopic_row["id"]},
                ).mappings().all()
                points = []
                for row in cp_rows:
                    label = str(row["label"]).strip()
                    if label:
                        cp_id = int(row["id"])
                        cp_mastery = content_point_mastery_map.get(cp_id, 0.0)
                        points.append({"label": label, "mastery": cp_mastery, "id": cp_id})
            if not points:
                points = [{"label": "N/A", "mastery": 0.0}]

            # Use stored subtopic mastery if available, otherwise calculate from content points
            stored_subtopic_mastery = subtopic_mastery_map.get(int(subtopic_row["id"]))
            if stored_subtopic_mastery is not None:
                subtopic_mastery = stored_subtopic_mastery
            else:
                subtopic_mastery = (
                    sum(float(point.get("mastery", 0.0)) for point in points) / len(points)
                    if points
                    else 0.0
                )
            subtopic_mastery_values.append(subtopic_mastery)
            subtopics.append(
                {
                    "id": int(subtopic_row["id"]),
                    "name": subtopic_row["name"],
                    "mastery": subtopic_mastery,
                    "content_points": points,
                    "subsubtopics": subsubtopics,
                }
            )

        # Use stored topic mastery if available, otherwise calculate from subtopics
        stored_topic_mastery = topic_mastery_map.get(int(topic_row["id"]))
        if stored_topic_mastery is not None:
            topic_mastery = stored_topic_mastery
        else:
            topic_mastery = (
                sum(subtopic_mastery_values) / len(subtopic_mastery_values)
                if subtopic_mastery_values
                else 0.0
            )
        topics.append(
            {
                "id": int(topic_row["id"]),
                "name": topic_row["name"],
                "mastery": topic_mastery,
                "subtopics": subtopics,
            }
        )

    context_payload = dict(context)
    context_payload["selection_kind"] = "hierarchy"
    if str(context_payload.get("curriculum_code") or "").strip().lower() == "nsw":
        stage = _stage_for_year_name(str(context_payload.get("year_level_name") or ""))
        if stage:
            context_payload["year_level_name"] = stage["label"]
    context_payload["display_label"] = display_label(
        context_payload.get("year_level_name"),
        context_payload.get("stream_name"),
    )
    return {"ok": True, "context": context_payload, "topics": topics}


def get_user_syllabus_context(db: Session, user_id: int) -> dict:
    settings_response = get_syllabus_settings(db, user_id)
    settings = settings_response.get("settings")
    stream_id = int(settings["stream_id"]) if settings and settings.get("stream_id") is not None else None
    tree = build_stream_tree(db, user_id, stream_id=stream_id)
    return {
        "settings": settings,
        "context": tree.get("context"),
        "topics": tree.get("topics", []),
    }


def format_llm_syllabus_context(context: dict | None) -> str:
    if not context:
        return ""

    metadata = context.get("context") or context.get("settings") or {}
    topics = list(context.get("topics") or [])
    if not metadata and not topics:
        return ""

    lines = [
        "Student syllabus context:",
        f"- Curriculum: {metadata.get('curriculum_name') or metadata.get('curriculum_code') or 'Unknown'}",
        f"- Year level: {metadata.get('year_level_name') or metadata.get('year_level_id') or 'Unknown'}",
        f"- Stream: {metadata.get('stream_name') or metadata.get('display_label') or 'Unknown'}",
        "- Use this as grounding only when relevant to the student's question.",
        "- If the question seems outside this syllabus context, say so briefly and still help at a general level.",
        "- Never invent syllabus coverage or claim a topic is in the stream unless it appears below.",
    ]

    if topics:
        lines.append("Selected stream hierarchy:")
        for topic in topics[:LLM_MAX_TOPICS]:
            lines.append(f"- Topic: {topic.get('name') or 'Unknown'}")
            for subtopic in list(topic.get("subtopics") or [])[:LLM_MAX_SUBTOPICS_PER_TOPIC]:
                lines.append(f"  - Subtopic: {subtopic.get('name') or 'Unknown'}")
                for point in list(subtopic.get("content_points") or [])[:LLM_MAX_CONTENT_POINTS_PER_SUBTOPIC]:
                    label = (point.get("label") if isinstance(point, dict) else point) or "N/A"
                    lines.append(f"    - Content point: {label}")
    return "\n".join(lines)
