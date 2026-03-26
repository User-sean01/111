from sqlalchemy import inspect as sa_inspect, text
from sqlalchemy.orm import Session


# Legacy adapter for Y4-Y6 data that still lives in modules tables.
LEGACY_CURRICULA = {
    -1001: {"code": "AC", "name": "Australian Curriculum (Legacy Y4-Y6)"},
    -1002: {"code": "NC", "name": "NC Curriculum (Legacy Y4-Y6)"},
}
LEGACY_CODE_TO_ID = {v["code"]: k for k, v in LEGACY_CURRICULA.items()}
LEGACY_YEAR_MIN = 4
LEGACY_YEAR_MAX = 6


def _table_exists(db: Session, table_name: str) -> bool:
    try:
        return bool(sa_inspect(db.get_bind()).has_table(table_name))
    except Exception:
        return False


def _display_label(year_name: str | None, stream_name: str | None) -> str:
    y = (year_name or "").strip()
    s = (stream_name or "").strip()
    if y and s:
        return f"{y} — {s}"
    return y or s or "Syllabus"


def _is_legacy_curriculum_id(curriculum_id: int) -> bool:
    return curriculum_id in LEGACY_CURRICULA


def _legacy_meta_for_curriculum_id(curriculum_id: int) -> dict | None:
    return LEGACY_CURRICULA.get(curriculum_id)


def _legacy_meta_for_code(code: str | None) -> dict | None:
    if not code:
        return None
    for info in LEGACY_CURRICULA.values():
        if info["code"] == code:
            return info
    return None


def _legacy_stream_id(curriculum_id: int, year_level_id: int) -> int:
    # Legacy selections have no real stream row, so we encode a synthetic negative id.
    return -((abs(curriculum_id) * 100) + int(year_level_id))


def _decode_legacy_stream_id(stream_id: int) -> tuple[int, int] | None:
    if stream_id >= 0:
        return None
    abs_id = abs(stream_id)
    year_level_id = abs_id % 100
    curriculum_id = -(abs_id // 100)
    if not _is_legacy_curriculum_id(curriculum_id):
        return None
    if year_level_id < LEGACY_YEAR_MIN or year_level_id > LEGACY_YEAR_MAX:
        return None
    return curriculum_id, year_level_id


def _legacy_year_levels(db: Session, curriculum_code: str) -> list[int]:
    if not _table_exists(db, "modules"):
        return []
    rows = db.execute(
        text(
            """
            SELECT DISTINCT year_level
            FROM modules
            WHERE curriculum_code = :code
              AND year_level BETWEEN :ymin AND :ymax
            ORDER BY year_level
            """
        ),
        {"code": curriculum_code, "ymin": LEGACY_YEAR_MIN, "ymax": LEGACY_YEAR_MAX},
    ).mappings().all()
    return [int(r["year_level"]) for r in rows]


def _legacy_curricula_available(db: Session) -> list[dict]:
    # Only expose legacy curricula that actually have Y4-Y6 rows in modules.
    if not _table_exists(db, "modules"):
        return []
    rows = db.execute(
        text(
            """
            SELECT DISTINCT curriculum_code
            FROM modules
            WHERE year_level BETWEEN :ymin AND :ymax
            """
        ),
        {"ymin": LEGACY_YEAR_MIN, "ymax": LEGACY_YEAR_MAX},
    ).mappings().all()
    available_codes = {str(r["curriculum_code"]) for r in rows}

    items = []
    for curriculum_id, info in LEGACY_CURRICULA.items():
        if info["code"] in available_codes:
            items.append({"id": curriculum_id, "code": info["code"], "name": info["name"]})
    return items


def _legacy_curriculum_for_year(db: Session, year_level_id: int) -> int:
    # Prefer AC when both AC/NC exist for the same legacy year.
    if not _table_exists(db, "modules"):
        return LEGACY_CODE_TO_ID["AC"]

    rows = db.execute(
        text(
            """
            SELECT DISTINCT curriculum_code
            FROM modules
            WHERE year_level = :year
              AND curriculum_code IN ('AC', 'NC')
            """
        ),
        {"year": year_level_id},
    ).mappings().all()
    codes = [str(r["curriculum_code"]) for r in rows]
    if "AC" in codes:
        return LEGACY_CODE_TO_ID["AC"]
    if "NC" in codes:
        return LEGACY_CODE_TO_ID["NC"]
    return LEGACY_CODE_TO_ID["AC"]


def _legacy_settings_from_ids(
    curriculum_id: int,
    year_level_id: int,
    subject_code: str | None,
    syllabus_version: str | None,
    source: str,
) -> dict | None:
    meta = _legacy_meta_for_curriculum_id(curriculum_id)
    if not meta:
        return None
    if year_level_id < LEGACY_YEAR_MIN or year_level_id > LEGACY_YEAR_MAX:
        return None
    year_name = f"Year {year_level_id}"
    stream_name = "General"
    return {
        "curriculum_id": int(curriculum_id),
        "curriculum_code": meta["code"],
        "curriculum_name": meta["name"],
        "year_level_id": int(year_level_id),
        "year_level_name": year_name,
        "stream_id": _legacy_stream_id(curriculum_id, year_level_id),
        "stream_name": stream_name,
        "subject_code": subject_code,
        "syllabus_version": syllabus_version,
        "display_label": _display_label(year_name, stream_name),
        "source": source,
        "selection_kind": "legacy",
    }


def _build_legacy_stream_tree(
    db: Session, curriculum_code: str, year_level_id: int, context: dict | None, user_id: int
) -> dict:
    # Keep output shape aligned with hierarchy mode: topics -> subtopics -> content_points.
    if not _table_exists(db, "modules"):
        return {"ok": True, "context": None, "topics": []}

    rows = db.execute(
        text(
            """
            SELECT m.id AS module_id,
                   m.module_name,
                   c.id AS concept_id,
                   c.concept_code,
                   c.topic,
                   c.learning_objective,
                   COALESCE(u.mastery, 0) AS mastery
            FROM modules m
            LEFT JOIN concepts c ON c.module_id = m.id
            LEFT JOIN user_concept_mastery u
              ON u.concept_id = c.id
             AND u.user_id = :uid
            WHERE m.curriculum_code = :cur
              AND m.year_level = :yr
            ORDER BY m.module_name, c.concept_code
            """
        ),
        {"cur": curriculum_code, "yr": year_level_id, "uid": user_id},
    ).mappings().all()

    # Group by module, then by concept.topic (legacy equivalent of subtopic).
    modules_map: dict[int, dict] = {}
    module_order: list[int] = []
    for r in rows:
        mid = int(r["module_id"])
        if mid not in modules_map:
            modules_map[mid] = {
                "module_name": str(r["module_name"]),
                "topic_groups": {},
            }
            module_order.append(mid)

        topic = (r["topic"] or "").strip()
        objective = (r["learning_objective"] or "").strip()
        if topic:
            modules_map[mid]["topic_groups"].setdefault(
                topic,
                {
                    "points": [],
                    "sum_mastery": 0.0,
                    "count_mastery": 0,
                },
            )
            mastery = float(r["mastery"]) if r["mastery"] is not None else 0.0
            # Legacy mastery may contain out-of-range values; clamp to [0, 1].
            if mastery < 0:
                mastery = 0.0
            if mastery > 1:
                mastery = 1.0
            label = objective or (r["concept_code"] or "N/A")
            modules_map[mid]["topic_groups"][topic]["points"].append(
                {"label": label, "mastery": mastery}
            )
            modules_map[mid]["topic_groups"][topic]["sum_mastery"] += mastery
            modules_map[mid]["topic_groups"][topic]["count_mastery"] += 1

    subtopic_id = 1
    topics = []
    for mid in module_order:
        module_name = modules_map[mid]["module_name"]
        topic_groups = modules_map[mid]["topic_groups"]
        subtopics = []
        subtopic_mastery_values: list[float] = []

        if topic_groups:
            for topic_name, info in topic_groups.items():
                points = [p for p in info["points"] if p.get("label")]
                if not points:
                    points = [{"label": "N/A", "mastery": 0.0}]
                subtopic_mastery = (
                    info["sum_mastery"] / info["count_mastery"]
                    if info["count_mastery"] > 0
                    else 0.0
                )
                subtopic_mastery_values.append(subtopic_mastery)
                subtopics.append(
                    {
                        "id": subtopic_id,
                        "name": topic_name,
                        "mastery": subtopic_mastery,
                        "content_points": points,
                    }
                )
                subtopic_id += 1
        else:
            subtopics.append(
                {
                    "id": subtopic_id,
                    "name": "Overview",
                    "mastery": 0.0,
                    "content_points": [{"label": "N/A", "mastery": 0.0}],
                }
            )
            subtopic_id += 1
            subtopic_mastery_values.append(0.0)

        topic_mastery = (
            sum(subtopic_mastery_values) / len(subtopic_mastery_values)
            if subtopic_mastery_values
            else 0.0
        )

        topics.append(
            {
                "id": mid,
                "name": module_name,
                "mastery": topic_mastery,
                "subtopics": subtopics,
            }
        )

    if not context:
        meta = _legacy_meta_for_code(curriculum_code)
        year_name = f"Year {year_level_id}"
        stream_name = "General"
        context = {
            "selection_kind": "legacy",
            "curriculum_code": curriculum_code,
            "curriculum_name": (meta["name"] if meta else curriculum_code),
            "year_level_id": year_level_id,
            "year_level_name": year_name,
            "stream_name": stream_name,
            "display_label": _display_label(year_name, stream_name),
        }
    return {"ok": True, "context": context, "topics": topics}
