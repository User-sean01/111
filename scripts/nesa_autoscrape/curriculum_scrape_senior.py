"""Senior syllabus structure parsing helpers."""

from __future__ import annotations

import re
from collections import defaultdict

from curriculum_autoscrape_utils import fetch_page_data
from curriculum_scrape_common import (
    clean_html_text,
    normalize_title,
    split_html_items,
    strip_path_suffix,
    slugify,
)


HEADING_TABLE_RE = re.compile(r"<h5>(.*?)</h5>\s*<table><tbody>(.*?)</tbody></table>", re.I | re.S)
ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.I | re.S)
CELL_RE = re.compile(r"<td>(.*?)</td>", re.I | re.S)


def parse_course_structure_tables(course_content_html: str) -> dict[str, list[tuple[str, list[str]]]]:
    """Parse the official senior overview tables into topic and focus-title rows."""
    tables: dict[str, list[tuple[str, list[str]]]] = {}
    for heading_html, table_html in HEADING_TABLE_RE.findall(course_content_html):
        heading = clean_html_text(heading_html)
        rows: list[tuple[str, list[str]]] = []
        for row_html in ROW_RE.findall(table_html):
            cells = CELL_RE.findall(row_html)
            if len(cells) != 2:
                continue
            left = clean_html_text(cells[0])
            if normalize_title(left) == "area of study":
                continue
            right = split_html_items(cells[1])
            if left and right:
                rows.append((left, right))
        if rows:
            tables[heading] = rows
    return tables


def senior_heading_target(family_key: str, heading: str) -> tuple[str, str] | None:
    """Map a senior overview heading to the target local scope and stream folder."""
    normalized = normalize_title(heading)

    if family_key == "mathematics_standard_11_12":
        if "year 11" in normalized:
            return ("n11", "mathematics_standard")
        if "year 12 standard 1" in normalized:
            return ("n12", "mathematics_standard1")
        if "year 12 standard 2" in normalized:
            return ("n12", "mathematics_standard2")
        return None

    if "year 11" in normalized:
        if family_key == "mathematics_advanced_11_12":
            return ("n11", "mathematics_advanced")
        if family_key == "mathematics_extension_1_11_12":
            return ("n11", "mathematics_extension1")
        return None

    if "year 12" in normalized:
        if family_key == "mathematics_advanced_11_12":
            return ("n12", "mathematics_advanced")
        if family_key == "mathematics_extension_1_11_12":
            return ("n12", "mathematics_extension1")
        if family_key == "mathematics_extension_2_11_12":
            return ("n12", "mathematics_extension2")
    return None


def build_senior_scope_plan(entry: dict) -> dict[str, dict[str, list[dict]]]:
    """Build the senior directory plan directly from the syllabus overview tables."""
    overview_url = f"{entry['source_url']}/overview"
    overview_data = fetch_page_data(overview_url)
    course_content_html = (
        overview_data["syllabus"]["item"]["elements"]
        .get("course_content", {})
        .get("value", "")
    )
    tables = parse_course_structure_tables(course_content_html)
    scope_plan: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))

    for heading, rows in tables.items():
        target = senior_heading_target(entry["family_key"], heading)
        if not target:
            continue
        scope_key, stream_folder = target
        for topic_title, focus_titles in rows:
            scope_plan[scope_key][stream_folder].append(
                {
                    "title": topic_title,
                    "folder": slugify(topic_title),
                    "focuses": [
                        {
                            "title": strip_path_suffix(title),
                        }
                        for title in focus_titles
                    ],
                }
            )

    return {scope_key: dict(streams) for scope_key, streams in scope_plan.items()}
