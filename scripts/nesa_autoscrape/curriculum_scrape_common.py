"""Shared helper functions for curriculum scraping."""

from __future__ import annotations

import html
import re
import sys
import unicodedata
from pathlib import Path

from curriculum_autoscrape_utils import fetch_page_data


TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")

COURSE_CODE_FALLBACKS = {
    "n326_mathematics_7_10": "mathematics",
}


def normalize_title(value: str) -> str:
    """Normalize a title so different punctuation and casing compare consistently."""
    value = re.sub(r"\(\s*path\s*\)", " ", value, flags=re.I)
    value = value.replace("(", " ").replace(")", " ")
    value = value.casefold()
    value = value.replace("&", " and ")
    value = value.replace("’", "").replace("'", "")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return SPACE_RE.sub(" ", value).strip()


def slugify(value: str) -> str:
    """Convert a source title into a filesystem-safe folder slug."""
    value = html.unescape(value)
    value = re.sub(r"\(\s*path\s*\)", " ", value, flags=re.I)
    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "ignore").decode("ascii")
    value = value.casefold()
    value = value.replace("&", " and ")
    value = value.replace("/", " ")
    value = re.sub(r"[^a-z0-9]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value or "untitled"


def numbered_slug(index: int, title: str) -> str:
    """Prefix a slugified title with a two-digit order value."""
    return f"{index:02d}_{slugify(title)}"


def strip_path_suffix(value: str) -> str:
    """Remove the NSW '(Path)' suffix so titles compare cleanly."""
    return re.sub(r"\s*\(\s*path\s*\)\s*", "", value, flags=re.I).strip()


def clean_html_text(value: str) -> str:
    """Collapse small HTML fragments into readable single-line text."""
    text = value.replace("<br>", " ").replace("<br/>", " ").replace("<br />", " ")
    text = re.sub(r"</p\s*>", " ", text)
    text = re.sub(r"</li\s*>", " ", text)
    text = TAG_RE.sub("", text)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    text = SPACE_RE.sub(" ", text).strip()
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"([(\[{])\s+", r"\1", text)
    text = re.sub(r"\s+([)\]}])", r"\1", text)
    return text


def split_html_items(value: str) -> list[str]:
    """Split a small HTML cell into a list of clean text rows."""
    text = value
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p\s*>", "\n", text, flags=re.I)
    text = re.sub(r"</li\s*>", "\n", text, flags=re.I)
    text = TAG_RE.sub("", text)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    lines = [SPACE_RE.sub(" ", line).strip() for line in text.splitlines()]
    return [line for line in lines if line]


def extract_text_from_element(
    element: dict,
    linked_items: dict,
    seen: set[str] | None = None,
) -> str:
    """Resolve a content item title, following linked components when necessary."""
    value = element.get("value", "")
    text = clean_html_text(value)
    if text:
        return text

    seen = seen or set()
    for codename in element.get("linkedItemCodenames", []):
        if codename in seen:
            continue
        seen.add(codename)
        linked_item = linked_items.get(codename)
        if not linked_item:
            continue
        for field_name in ("content", "title"):
            nested = linked_item.get("elements", {}).get(field_name)
            if not nested:
                continue
            nested_text = extract_text_from_element(nested, linked_items, seen)
            if nested_text:
                return nested_text

    return ""


def taxonomy_codenames(item: dict, element_name: str) -> set[str]:
    """Return taxonomy codenames for a given element on a CMS item."""
    values = item["elements"].get(element_name, {}).get("value", [])
    return {entry["codename"] for entry in values}


def modular_values(item: dict, element_name: str) -> list[str]:
    """Return linked modular content values for a CMS element."""
    return list(item["elements"].get(element_name, {}).get("value", []))


def is_mainstream_focus_area(focus_area: dict) -> bool:
    """Filter out non-mainstream NSW focus areas."""
    return "mainstream" in taxonomy_codenames(focus_area, "syllabus_type__items")


def focus_matches_scope(focus_area: dict, scope_key: str) -> bool:
    """Check whether a focus area belongs to the current stage or year scope."""
    if scope_key.startswith("stage_"):
        return scope_key in taxonomy_codenames(focus_area, "stages__stages")
    return scope_key in taxonomy_codenames(focus_area, "stages__stage_years")


def stream_folder_from_course_name(course_name: str) -> str | None:
    """Map an official course name to the local stream folder convention."""
    normalized = normalize_title(course_name)

    if "mathematics standard 1" in normalized:
        return "mathematics_standard1"
    if "mathematics standard 2" in normalized:
        return "mathematics_standard2"
    if "mathematics standard year 11" in normalized:
        return "mathematics_standard"
    if "mathematics advanced" in normalized:
        return "mathematics_advanced"
    if "mathematics extension 1" in normalized:
        return "mathematics_extension1"
    if "mathematics extension 2" in normalized:
        return "mathematics_extension2"
    if "mathematics 7 10" in normalized:
        return "mathematics"

    return None


def stream_folder_from_course_code(
    course_code: str,
    course_lookup: dict[str, str],
) -> str | None:
    """Map an official course codename to the local stream folder convention."""
    if course_code in course_lookup:
        return course_lookup[course_code]
    if course_code in COURSE_CODE_FALLBACKS:
        return COURSE_CODE_FALLBACKS[course_code]

    normalized = normalize_title(course_code)
    if "standard" in normalized and "year 11" in normalized:
        return "mathematics_standard"
    if "standard" in normalized and "12" in normalized and normalized.endswith("1"):
        return "mathematics_standard1"
    if "standard" in normalized and "12" in normalized and normalized.endswith("2"):
        return "mathematics_standard2"
    if "advanced" in normalized:
        return "mathematics_advanced"
    if "extension 1" in normalized:
        return "mathematics_extension1"
    if "extension 2" in normalized:
        return "mathematics_extension2"
    if "mathematics 7 10" in normalized:
        return "mathematics"

    return None


def build_course_lookup(syllabus_courses: list[dict]) -> dict[str, str]:
    """Build a course-codename to stream-folder lookup from syllabus metadata."""
    lookup: dict[str, str] = {}
    for course in syllabus_courses:
        course_name = course["elements"].get("name", {}).get("value", "").strip()
        if not course_name:
            continue
        stream_folder = stream_folder_from_course_name(course_name)
        if not stream_folder:
            continue
        lookup[course["system"]["codename"]] = stream_folder
    return lookup


def write_markdown(path: Path, title: str, points: list[str], source_url: str) -> None:
    """Write a content group to the target markdown file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# {title}",
        "",
        "<!-- Auto-scraped from NSW Curriculum -->",
        f"<!-- Source: {source_url} -->",
        "",
    ]
    lines.extend(f"{i}. {point}" for i, point in enumerate(points, start=1))
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_focus_area_content(
    scope_folder: str,
    focus_title: str,
    focus_url: str,
    output_root: Path,
) -> tuple[int, int]:
    """Write every content group under one focus area to markdown files."""
    focus_page_data = fetch_page_data(focus_url)
    focus_data = focus_page_data["focusArea"]
    focus_item = focus_data["item"]
    linked_items = focus_data["linkedItems"]
    content_group_ids = focus_item["elements"]["contentgroups"]["value"]

    written = 0
    missing_points = 0

    for group_index, content_group_id in enumerate(content_group_ids, start=1):
        content_group = linked_items[content_group_id]
        content_group_title = content_group["elements"]["title"]["value"].strip()
        if not content_group_title:
            if len(content_group_ids) == 1:
                content_group_title = focus_title
            else:
                content_group_title = f"Content group {group_index}"
        points: list[str] = []

        for content_item_id in content_group["elements"]["content_items"]["value"]:
            content_item = linked_items.get(content_item_id)
            if not content_item:
                continue
            point = extract_text_from_element(
                content_item["elements"]["title"],
                linked_items,
            )
            if point:
                points.append(point)

        if not points:
            missing_points += 1
            print(
                f"MISSING_POINTS: {scope_folder} :: {focus_title} :: {content_group_title}",
                file=sys.stderr,
            )
            continue

        output_path = output_root / numbered_slug(group_index, content_group_title) / "content_points.md"
        write_markdown(output_path, content_group_title, points, focus_url)
        written += 1

    return written, missing_points
