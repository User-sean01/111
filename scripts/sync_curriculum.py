"""
Sync numbered content points from markdown files into the content_points table.

Reads subsubtopics.content_path to find markdown files, parses numbered list items,
and upserts them into the content_points table.

Usage: python scripts/sync_curriculum.py
"""

import os
import re
import sys
from pathlib import Path

import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "ai_tutor"),
    "password": os.environ.get("DB_PASSWORD", "ai_tutor"),
    "database": os.environ.get("DB_NAME", "AI_Math_Tutor"),
    "charset": "utf8mb4",
}

NUMBERED_ITEM_RE = re.compile(r"^\d+\.\s+(.+)$")


def parse_content_points(filepath: Path) -> list[str]:
    """Return ordered list of labels from numbered lines in a markdown file."""
    points: list[str] = []
    for line in filepath.read_text(encoding="utf-8").splitlines():
        m = NUMBERED_ITEM_RE.match(line.strip())
        if m:
            points.append(m.group(1).strip())
    return points


def sync(conn: pymysql.Connection) -> None:
    added = 0
    updated = 0
    deleted = 0
    unchanged = 0

    with conn.cursor() as cur:
        cur.execute("SELECT id, content_path FROM subsubtopics")
        subsubtopics = cur.fetchall()

    for subsubtopic_id, content_path in subsubtopics:
        if not content_path:
            print(f"  WARNING: subsubtopic {subsubtopic_id} has no content_path, skipping")
            continue

        filepath = PROJECT_ROOT / content_path
        if not filepath.is_file():
            print(f"  WARNING: {filepath} does not exist, skipping subsubtopic {subsubtopic_id}")
            continue

        points = parse_content_points(filepath)
        if not points:
            print(f"  WARNING: {filepath} has no numbered items, skipping subsubtopic {subsubtopic_id}")
            continue

        with conn.cursor() as cur:
            cur.execute(
                "SELECT sort_order, label FROM content_points WHERE subsubtopic_id = %s",
                (subsubtopic_id,),
            )
            existing = {row[0]: row[1] for row in cur.fetchall()}

        with conn.cursor() as cur:
            for sort_order, label in enumerate(points, start=1):
                if sort_order in existing:
                    if existing[sort_order] != label:
                        cur.execute(
                            "UPDATE content_points SET label = %s "
                            "WHERE subsubtopic_id = %s AND sort_order = %s",
                            (label, subsubtopic_id, sort_order),
                        )
                        updated += 1
                    else:
                        unchanged += 1
                else:
                    cur.execute(
                        "INSERT INTO content_points (subsubtopic_id, sort_order, label) "
                        "VALUES (%s, %s, %s)",
                        (subsubtopic_id, sort_order, label),
                    )
                    added += 1

            stale = [so for so in existing if so > len(points)]
            if stale:
                placeholders = ",".join(["%s"] * len(stale))
                cur.execute(
                    f"DELETE FROM content_points "
                    f"WHERE subsubtopic_id = %s AND sort_order IN ({placeholders})",
                    [subsubtopic_id, *stale],
                )
                deleted += len(stale)

        conn.commit()

    print(f"Done: added {added}, updated {updated}, deleted {deleted}, unchanged {unchanged}")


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
