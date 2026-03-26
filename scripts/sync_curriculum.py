"""
Sync curriculum data from dataAuto/ into the curriculum_nodes table.

Walks dataAuto/nsw_curriculum/families/ to find auto-scraped content,
reads edition metadata to resolve the current version, and inserts
the curriculum tree into curriculum_nodes with version tracking.

Usage: python scripts/sync_curriculum.py
"""

import json
import os
import re
import sys
from pathlib import Path

import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATAAUTO_ROOT = PROJECT_ROOT / "dataAuto" / "nsw_curriculum"

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "ai_tutor"),
    "password": os.environ.get("DB_PASSWORD", "ai_tutor"),
    "database": os.environ.get("DB_NAME", "AI_Math_Tutor"),
    "charset": "utf8mb4",
}

NUMBERED_ITEM_RE = re.compile(r"^\d+\.\s+(.+)$")
NUMERIC_PREFIX_RE = re.compile(r"^\d+_")

# Node type mapping by depth inside the content/ directory.
# Depth 0 = scope (stage4, year11, etc.), depth 1 = stream, etc.
CONTENT_NODE_TYPES = {
    0: "year_level",
    1: "stream",
    2: "topic",
    3: "subtopic",
    4: "subsubtopic",
}

YEAR_LEVEL_NAMES = {
    "stage4": "Stage 4 (Year 7-8)",
    "stage5": "Stage 5 (Year 9-10)",
    "year7": "Year 7",
    "year8": "Year 8",
    "year9": "Year 9",
    "year10": "Year 10",
    "year11": "Year 11",
    "year12": "Year 12",
}

YEAR_LEVEL_SORT = {
    "stage4": 1,
    "stage5": 2,
    "year7": 3,
    "year8": 4,
    "year9": 5,
    "year10": 6,
    "year11": 7,
    "year12": 8,
}

STREAM_NAMES = {
    "mathematics": "Mathematics",
    "mathematics_core": "Mathematics Core",
    "mathematics_paths": "Mathematics Paths",
    "mathematics_advanced": "Mathematics Advanced",
    "mathematics_extension1": "Mathematics Extension 1",
    "mathematics_extension2": "Mathematics Extension 2",
    "mathematics_standard": "Mathematics Standard",
    "mathematics_standard1": "Mathematics Standard 1",
    "mathematics_standard2": "Mathematics Standard 2",
}


def dir_to_name(dirname: str, content_depth: int) -> str:
    """Convert a directory name to a human-readable display name."""
    if content_depth == 0 and dirname in YEAR_LEVEL_NAMES:
        return YEAR_LEVEL_NAMES[dirname]
    if content_depth == 1 and dirname in STREAM_NAMES:
        return STREAM_NAMES[dirname]
    name = NUMERIC_PREFIX_RE.sub("", dirname)
    name = name.replace("_", " ")
    return name[0].upper() + name[1:] if name else dirname


def dir_sort_order(dirname: str, content_depth: int = -1) -> int:
    if content_depth == 0 and dirname in YEAR_LEVEL_SORT:
        return YEAR_LEVEL_SORT[dirname]
    m = re.match(r"^(\d+)_", dirname)
    return int(m.group(1)) if m else 0


def node_type_for_content_depth(depth: int) -> str:
    return CONTENT_NODE_TYPES.get(depth, f"level_{depth}")


def parse_content_points(filepath: Path) -> list[str]:
    points: list[str] = []
    for line in filepath.read_text(encoding="utf-8").splitlines():
        m = NUMBERED_ITEM_RE.match(line.strip())
        if m:
            points.append(m.group(1).strip())
    return points


def find_content_dirs() -> list[dict]:
    """Find all content/ directories from dataAuto families, using edition metadata."""
    families_dir = DATAAUTO_ROOT / "families"
    if not families_dir.is_dir():
        return []

    results = []
    for family_dir in sorted(families_dir.iterdir()):
        if not family_dir.is_dir():
            continue
        editions_dir = family_dir / "editions"
        if not editions_dir.is_dir():
            continue
        for edition_dir in sorted(editions_dir.iterdir()):
            if not edition_dir.is_dir():
                continue
            meta_file = edition_dir / "_edition_meta.json"
            if not meta_file.is_file():
                continue
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            current_version = meta.get("current_version", "v1")
            content_dir = edition_dir / "versions" / current_version / "content"
            if not content_dir.is_dir():
                continue
            results.append({
                "family_key": meta.get("family_key", family_dir.name),
                "edition_slug": meta.get("edition_slug") or meta.get("slug") or edition_dir.name,
                "version_label": current_version,
                "display_name": meta.get("display_name"),
                "scraped_at": meta.get("scraped_at"),
                "content_dir": content_dir,
            })
    return results


def _normalize_datetime(val: str | None) -> str | None:
    """Convert ISO 8601 datetime to MySQL-compatible format."""
    if not val:
        return None
    return val.replace("T", " ").replace("Z", "").split(".")[0]


def create_version(conn: pymysql.Connection, edition_slug: str, version_label: str,
                   display_name: str | None, scraped_at: str | None) -> int:
    """Create or get a syllabus_versions row, return its ID."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM syllabus_versions WHERE edition_slug = %s AND version_label = %s",
            (edition_slug, version_label),
        )
        row = cur.fetchone()
        if row:
            return row[0]
        cur.execute(
            "INSERT INTO syllabus_versions (edition_slug, version_label, display_name, scraped_at, is_latest) "
            "VALUES (%s, %s, %s, %s, TRUE)",
            (edition_slug, version_label, display_name, _normalize_datetime(scraped_at)),
        )
        return cur.lastrowid


def sync(conn: pymysql.Connection) -> None:
    content_entries = find_content_dirs()
    if not content_entries:
        print("ERROR: no content directories found in dataAuto/", file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(content_entries)} edition(s) to sync")

    # Mark all existing versions as not latest.
    with conn.cursor() as cur:
        cur.execute("UPDATE syllabus_versions SET is_latest = FALSE")
    conn.commit()

    # Create a single version row for this entire sync run.
    # Use the first edition as the representative slug.
    first = content_entries[0]
    primary_version_id = create_version(
        conn, "nsw-curriculum-sync", first["version_label"],
        "NSW Curriculum", first["scraped_at"],
    )
    conn.commit()
    print(f"  Sync version_id={primary_version_id}")

    edition_names = [e["edition_slug"] for e in content_entries]
    print(f"  Editions: {', '.join(edition_names)}")

    # Create or reuse the root "NSW Curriculum" node.
    root_id = upsert_node(conn, None, "curriculum", "NSW Curriculum", 1, 0, None, primary_version_id)

    inserted = 0
    content_points_added = 0
    live_ids: set[int] = {root_id}

    def walk(directory: Path, parent_id: int, content_depth: int, sort_hint: int, vid: int) -> None:
        nonlocal inserted, content_points_added

        dirname = directory.name
        name = dir_to_name(dirname, content_depth)
        ntype = node_type_for_content_depth(content_depth)
        sort_order = dir_sort_order(dirname, content_depth) or sort_hint
        # Overall depth = content_depth + 1 (for the root curriculum node).
        overall_depth = content_depth + 1

        cp_file = directory / "content_points.md"
        content_path: str | None = None
        if cp_file.is_file():
            content_path = str(cp_file.relative_to(PROJECT_ROOT))

        node_id = upsert_node(conn, parent_id, ntype, name, sort_order, overall_depth, content_path, vid)
        live_ids.add(node_id)
        inserted += 1

        if content_path:
            points = parse_content_points(cp_file)
            for i, label in enumerate(points, start=1):
                cp_id = upsert_content_point(conn, node_id, label, i, overall_depth + 1, vid)
                live_ids.add(cp_id)
                content_points_added += 1

        children = sorted(
            [d for d in directory.iterdir() if d.is_dir()],
            key=lambda d: (dir_sort_order(d.name), d.name),
        )
        for idx, child in enumerate(children, start=1):
            walk(child, node_id, content_depth + 1, idx, vid)

    # Walk each edition's content/ directory, all sharing primary_version_id.
    for entry in content_entries:
        content_dir = entry["content_dir"]
        # Each top-level dir inside content/ is a scope (stage4, year11, etc.).
        scopes = sorted(
            [d for d in content_dir.iterdir() if d.is_dir()],
            key=lambda d: d.name,
        )
        for idx, scope_dir in enumerate(scopes, start=1):
            walk(scope_dir, root_id, 0, idx, primary_version_id)

    conn.commit()

    # Compute materialized paths.
    compute_paths(conn)
    conn.commit()

    # Clean up orphan nodes from this version that weren't visited.
    if primary_version_id is not None:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM curriculum_nodes WHERE version_id = %s",
                (primary_version_id,),
            )
            versioned_ids = {row[0] for row in cur.fetchall()}
            cur.execute("SELECT id FROM curriculum_nodes WHERE parent_id IS NULL AND version_id = %s",
                        (primary_version_id,))
            versioned_ids.update(row[0] for row in cur.fetchall())
        orphans = versioned_ids - live_ids
        if orphans:
            with conn.cursor() as cur:
                placeholders = ",".join(["%s"] * len(orphans))
                cur.execute(
                    f"DELETE FROM curriculum_nodes WHERE id IN ({placeholders}) ORDER BY depth DESC",
                    list(orphans),
                )
            conn.commit()
            print(f"  Removed {len(orphans)} orphan nodes")

    print(f"Done: {inserted} nodes synced, {content_points_added} content points")


def upsert_node(
    conn: pymysql.Connection,
    parent_id: int | None,
    node_type: str,
    name: str,
    sort_order: int,
    depth: int,
    content_path: str | None,
    version_id: int | None,
) -> int:
    with conn.cursor() as cur:
        if parent_id is None:
            cur.execute(
                "SELECT id FROM curriculum_nodes "
                "WHERE parent_id IS NULL AND name = %s AND node_type = %s AND version_id <=> %s",
                (name, node_type, version_id),
            )
        else:
            cur.execute(
                "SELECT id FROM curriculum_nodes "
                "WHERE parent_id = %s AND name = %s AND node_type = %s AND version_id <=> %s",
                (parent_id, name, node_type, version_id),
            )
        row = cur.fetchone()
        if row:
            node_id = row[0]
            cur.execute(
                "UPDATE curriculum_nodes SET sort_order = %s, depth = %s, content_path = %s "
                "WHERE id = %s",
                (sort_order, depth, content_path, node_id),
            )
            return node_id
        else:
            cur.execute(
                "INSERT INTO curriculum_nodes "
                "(parent_id, node_type, name, sort_order, depth, content_path, version_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (parent_id, node_type, name, sort_order, depth, content_path, version_id),
            )
            return cur.lastrowid


def upsert_content_point(
    conn: pymysql.Connection,
    parent_id: int,
    label: str,
    sort_order: int,
    depth: int,
    version_id: int | None,
) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM curriculum_nodes "
            "WHERE parent_id = %s AND node_type = 'content_point' AND sort_order = %s AND version_id <=> %s",
            (parent_id, sort_order, version_id),
        )
        row = cur.fetchone()
        if row:
            node_id = row[0]
            cur.execute(
                "UPDATE curriculum_nodes SET label = %s, name = %s, depth = %s WHERE id = %s",
                (label, label, depth, node_id),
            )
            return node_id
        else:
            cur.execute(
                "INSERT INTO curriculum_nodes "
                "(parent_id, node_type, name, label, sort_order, depth, version_id) "
                "VALUES (%s, 'content_point', %s, %s, %s, %s, %s)",
                (parent_id, label, label, sort_order, depth, version_id),
            )
            return cur.lastrowid


def compute_paths(conn: pymysql.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM curriculum_nodes WHERE parent_id IS NULL")
        roots = [row[0] for row in cur.fetchall()]
        for root_id in roots:
            root_path = f"/{root_id}/"
            cur.execute(
                "UPDATE curriculum_nodes SET path = %s WHERE id = %s",
                (root_path, root_id),
            )

        queue = [(r, f"/{r}/") for r in roots]
        while queue:
            parent_id, parent_path = queue.pop(0)
            cur.execute(
                "SELECT id FROM curriculum_nodes WHERE parent_id = %s",
                (parent_id,),
            )
            children = cur.fetchall()
            for (child_id,) in children:
                child_path = f"{parent_path}{child_id}/"
                cur.execute(
                    "UPDATE curriculum_nodes SET path = %s WHERE id = %s",
                    (child_path, child_id),
                )
                queue.append((child_id, child_path))


def main() -> None:
    try:
        conn = pymysql.connect(**DB_CONFIG)
    except pymysql.Error as e:
        print(f"ERROR: cannot connect to database: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        sync(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
