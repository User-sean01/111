"""K-10 syllabus structure helpers backed by a manual taxonomy mapping."""

from __future__ import annotations

from curriculum_scrape_common import (
    focus_matches_scope,
    is_mainstream_focus_area,
    numbered_slug,
    strip_path_suffix,
)
from k10_taxonomy_mapping import layout_for_scope


def build_k10_focus_lookup(scope_data: dict, scope_key: str) -> dict[str, dict]:
    """Index official K-10 focus areas by codename for one stage scope."""
    focus_lookup: dict[str, dict] = {}
    for focus_area in scope_data.get("stageFocusAreas", []):
        if not is_mainstream_focus_area(focus_area):
            continue
        if not focus_matches_scope(focus_area, scope_key):
            continue
        focus_lookup[focus_area["system"]["codename"]] = focus_area
    return focus_lookup


def build_k10_scope_plan(scope_key: str, focus_lookup: dict[str, dict]) -> dict[str, list[dict]]:
    """Build the Stage 4/5 directory plan from broad-group layouts plus live focus titles."""
    scope_layout = layout_for_scope(scope_key)
    scope_plan: dict[str, list[dict]] = {}

    for stream_folder, topics in scope_layout.items():
        planned_topics: list[dict] = []
        for topic in topics:
            planned_groups: list[dict] = []
            for group in topic["groups"]:
                planned_focuses: list[dict] = []
                for index, codename in enumerate(group["focus_codenames"], start=1):
                    focus_area = focus_lookup.get(codename)
                    if not focus_area:
                        continue
                    raw_title = focus_area["elements"]["title"]["value"].strip()
                    focus_title = strip_path_suffix(raw_title)
                    planned_focuses.append(
                        {
                            "codename": codename,
                            "title": focus_title,
                            "folder": numbered_slug(index, focus_title),
                        }
                    )

                planned_groups.append(
                    {
                        "title": group["title"],
                        "folder": group["folder"],
                        "focuses": planned_focuses,
                    }
                )

            planned_topics.append(
                {
                    "title": topic["title"],
                    "folder": topic["folder"],
                    "groups": planned_groups,
                }
            )
        scope_plan[stream_folder] = planned_topics

    return scope_plan
