"""Scrape NSW Mathematics syllabus content into the local dataAuto tree."""

from __future__ import annotations

import argparse
import copy
import shutil
import sys
from collections import defaultdict

from curriculum_autoscrape_utils import (
    AUTO_DATA_ROOT,
    BASE_URL,
    CATALOG_STATE_PATH,
    catalog_state_payload,
    determine_sync_status,
    edition_lookup_key,
    discover_latest_supported_syllabuses,
    fetch_page_data,
    load_latest_local_meta_by_family,
    load_local_meta_by_slug,
    syllabus_meta_path,
    syllabus_version_path,
    syllabus_version_content_root,
    utc_now_iso,
    write_json,
)
from curriculum_scrape_common import (
    build_course_lookup,
    focus_matches_scope,
    is_mainstream_focus_area,
    modular_values,
    normalize_title,
    numbered_slug,
    slugify,
    stream_folder_from_course_code,
    strip_path_suffix,
    write_focus_area_content,
)
from curriculum_scrape_k10 import build_k10_focus_lookup, build_k10_scope_plan
from curriculum_scrape_senior import build_senior_scope_plan


def next_version_name(existing_meta: dict | None) -> str:
    """Return the next syllabus version label such as v1, v2, or v3."""
    if not existing_meta:
        return "v1"

    versions = existing_meta.get("versions", [])
    if versions:
        return f"v{len(versions) + 1}"

    current_version = existing_meta.get("current_version")
    if current_version and str(current_version).startswith("v"):
        return f"v{int(str(current_version)[1:]) + 1}"

    return "v1"


def current_version_name(existing_meta: dict | None) -> str:
    """Return the active version label recorded in existing metadata, defaulting to v1."""
    if not existing_meta:
        return "v1"

    current_version = existing_meta.get("current_version")
    if current_version:
        return str(current_version)

    versions = existing_meta.get("versions", [])
    if versions:
        return str(versions[-1]["version"])

    return "v1"


def prepare_version_root(entry: dict, version: str) -> None:
    """Create a clean version directory before writing one edition snapshot."""
    version_root = syllabus_version_path(entry["family_key"], entry["slug"], version)
    if version_root.exists():
        shutil.rmtree(version_root)
    syllabus_version_content_root(entry["family_key"], entry["slug"], version).mkdir(
        parents=True,
        exist_ok=True,
    )


def build_version_record(
    entry: dict,
    version: str,
    summaries: list[dict[str, int | str]],
    scraped_at: str,
) -> dict:
    """Build the metadata record for one stored syllabus version snapshot."""
    return {
        "version": version,
        "edition_slug": entry["slug"],
        "syllabus_codename": entry["syllabus_codename"],
        "display_name": entry["display_name"],
        "remote_last_modified": entry["remote_last_modified"],
        "scraped_at": scraped_at,
        "source_url": entry["source_url"],
        "content_url": entry["content_url"],
        "focus_area_count": sum(int(summary["focus_areas"]) for summary in summaries),
        "content_point_file_count": sum(
            int(summary["written_markdown_files"]) for summary in summaries
        ),
        "snapshot_path": str(
            syllabus_version_path(
                entry["family_key"],
                entry["slug"],
                version,
            ).relative_to(AUTO_DATA_ROOT)
        ),
    }


def write_version_snapshot_meta(entry: dict, version_record: dict) -> None:
    """Write a small metadata file inside one stored syllabus version snapshot."""
    write_json(
        syllabus_version_path(
            entry["family_key"],
            entry["slug"],
            version_record["version"],
        )
        / "_version_meta.json",
        version_record,
    )


def determine_senior_stream_folder(focus_area: dict, course_lookup: dict[str, str]) -> str | None:
    """Resolve the local senior stream folder for one official focus area."""
    course_values = modular_values(focus_area, "course")
    for course_code in course_values:
        stream_folder = stream_folder_from_course_code(course_code, course_lookup)
        if stream_folder:
            return stream_folder
    return None


def build_senior_focus_lookup(scope_data: dict, scope_key: str) -> dict[str, dict[str, dict]]:
    """Index senior focus areas by stream folder and normalized title."""
    course_lookup = build_course_lookup(scope_data.get("syllabusCourses", []))
    focus_lookup_by_stream: dict[str, dict[str, dict]] = defaultdict(dict)

    for focus_area in scope_data.get("stageFocusAreas", []):
        if not is_mainstream_focus_area(focus_area):
            continue
        if not focus_matches_scope(focus_area, scope_key):
            continue

        stream_folder = determine_senior_stream_folder(focus_area, course_lookup)
        if not stream_folder:
            print(
                (
                    "UNMAPPED_STREAM: "
                    f"{scope_key} :: {focus_area['elements']['title']['value']} :: "
                    f"{modular_values(focus_area, 'course')}"
                ),
                file=sys.stderr,
            )
            continue

        focus_title = strip_path_suffix(focus_area["elements"]["title"]["value"].strip())
        focus_lookup_by_stream[stream_folder][normalize_title(focus_title)] = focus_area

    return dict(focus_lookup_by_stream)


def senior_focus_folder_name(entry: dict, focuses: list[dict], index: int, title: str) -> str:
    """Choose the local focus-area folder name for one senior plan item."""
    if entry["family_key"] == "mathematics_advanced_11_12" and len(focuses) == 1:
        return slugify(title)
    return numbered_slug(index, title)


def render_k10_scope(
    version_content_root,
    scope_folder: str,
    scope_base_path: str,
    scope_plan: dict[str, list[dict]],
    focus_lookup: dict[str, dict],
) -> tuple[int, int]:
    """Write all K-10 focus areas for one stage using the manual taxonomy plan."""
    written = 0
    missing_points = 0
    used_codenames: set[str] = set()

    for stream_folder, topics in scope_plan.items():
        for topic in topics:
            topic_root = version_content_root / scope_folder / stream_folder / topic["folder"]
            for group in topic["groups"]:
                group_root = topic_root / group["folder"]
                for focus in group["focuses"]:
                    focus_area = focus_lookup.get(focus["codename"])
                    if not focus_area:
                        print(
                            (
                                "MISSING_PLANNED_FOCUS: "
                                f"{scope_folder} :: {stream_folder} :: {focus['codename']} :: "
                                f"{focus['title']}"
                            ),
                            file=sys.stderr,
                        )
                        continue

                    focus_url = f"{BASE_URL}{scope_base_path}/{focus['codename']}"
                    focus_root = group_root / focus["folder"]
                    focus_written, focus_missing = write_focus_area_content(
                        scope_folder=scope_folder,
                        focus_title=focus["title"],
                        focus_url=focus_url,
                        output_root=focus_root,
                    )
                    written += focus_written
                    missing_points += focus_missing
                    used_codenames.add(focus["codename"])

    for codename, focus_area in sorted(focus_lookup.items()):
        if codename in used_codenames:
            continue
        print(
            (
                "UNPLANNED_FOCUS: "
                f"{scope_folder} :: {focus_area['elements']['title']['value']} :: {codename}"
            ),
            file=sys.stderr,
        )

    return written, missing_points


def render_senior_scope(
    entry: dict,
    version_content_root,
    scope_folder: str,
    scope_base_path: str,
    scope_plan: dict[str, list[dict]],
    focus_lookup_by_stream: dict[str, dict[str, dict]],
) -> tuple[int, int]:
    """Write all senior focus areas for one year scope using the overview-derived plan."""
    written = 0
    missing_points = 0

    for stream_folder, topics in scope_plan.items():
        stream_lookup = focus_lookup_by_stream.get(stream_folder, {})
        for topic in topics:
            topic_root = version_content_root / scope_folder / stream_folder / topic["folder"]
            focuses = topic["focuses"]
            for focus_index, focus in enumerate(focuses, start=1):
                focus_title = focus["title"]
                focus_area = stream_lookup.pop(normalize_title(focus_title), None)
                if not focus_area:
                    print(
                        f"MISSING_PLANNED_FOCUS: {scope_folder} :: {stream_folder} :: {focus_title}",
                        file=sys.stderr,
                    )
                    continue

                focus_codename = focus_area["system"]["codename"]
                focus_url = f"{BASE_URL}{scope_base_path}/{focus_codename}"
                focus_root = topic_root / senior_focus_folder_name(
                    entry,
                    focuses,
                    focus_index,
                    focus_title,
                )
                focus_written, focus_missing = write_focus_area_content(
                    scope_folder=scope_folder,
                    focus_title=focus_title,
                    focus_url=focus_url,
                    output_root=focus_root,
                )
                written += focus_written
                missing_points += focus_missing

    for stream_folder, stream_lookup in sorted(focus_lookup_by_stream.items()):
        for focus_area in stream_lookup.values():
            print(
                (
                    "UNPLANNED_FOCUS: "
                    f"{scope_folder} :: {stream_folder} :: "
                    f"{focus_area['elements']['title']['value']}"
                ),
                file=sys.stderr,
            )

    return written, missing_points


def scrape_scope(
    entry: dict,
    version_content_root,
    content_url: str,
    scope_key: str,
    scope_folder: str,
    scope_url_path: str,
    senior_scope_plans: dict[str, dict[str, list[dict]]],
) -> dict[str, int | str]:
    """Scrape one stage or year scope into the local directory tree."""
    scope_entry_url = BASE_URL + scope_url_path
    scope_base_path = scope_url_path.rsplit("/", 1)[0]
    scope_data = fetch_page_data(scope_entry_url)

    if entry["family_key"] == "mathematics_k_10":
        focus_lookup = build_k10_focus_lookup(scope_data, scope_key)
        scope_plan = build_k10_scope_plan(scope_key, focus_lookup)
        written, missing_points = render_k10_scope(
            version_content_root=version_content_root,
            scope_folder=scope_folder,
            scope_base_path=scope_base_path,
            scope_plan=scope_plan,
            focus_lookup=focus_lookup,
        )
        focus_area_count = len(focus_lookup)
    else:
        scope_plan = senior_scope_plans.get(scope_key, {})
        focus_lookup = build_senior_focus_lookup(scope_data, scope_key)
        focus_area_count = sum(len(stream_focuses) for stream_focuses in focus_lookup.values())
        written, missing_points = render_senior_scope(
            entry=entry,
            version_content_root=version_content_root,
            scope_folder=scope_folder,
            scope_base_path=scope_base_path,
            scope_plan=scope_plan,
            focus_lookup_by_stream=focus_lookup,
        )

    return {
        "content_url": content_url,
        "scope_key": scope_key,
        "focus_areas": focus_area_count,
        "written_markdown_files": written,
        "missing_point_lists": missing_points,
    }


def scrape_syllabus_content(entry: dict, version_content_root) -> list[dict[str, int | str]]:
    """Scrape all configured scopes for one discovered syllabus entry."""
    content_url = entry["content_url"]
    root_data = fetch_page_data(content_url)
    default_focus_area_urls = root_data.get("defaultFocusAreaUrls", {})
    senior_scope_plans = (
        {}
        if entry["family_key"] == "mathematics_k_10"
        else build_senior_scope_plan(entry)
    )
    summaries: list[dict[str, int | str]] = []

    for scope_key, scope_folder in entry["scope_folders"].items():
        scope_url_path = default_focus_area_urls.get(scope_key)
        if not scope_url_path or scope_url_path == "/":
            print(
                f"WARNING: no usable default focus area URL for {content_url} :: {scope_key}",
                file=sys.stderr,
            )
            continue

        summaries.append(
            scrape_scope(
                entry=entry,
                version_content_root=version_content_root,
                content_url=content_url,
                scope_key=scope_key,
                scope_folder=scope_folder,
                scope_url_path=scope_url_path,
                senior_scope_plans=senior_scope_plans,
            )
        )

    return summaries


def write_syllabus_meta(
    entry: dict,
    summaries: list[dict[str, int | str]],
    scraped_at: str,
    current_version: str,
    local_meta: dict | None,
    version_created: bool,
) -> None:
    """Persist scrape metadata for one syllabus so future update checks can diff it."""
    versions = copy.deepcopy(local_meta.get("versions", [])) if local_meta else []
    if version_created:
        version_record = build_version_record(entry, current_version, summaries, scraped_at)
        versions.append(version_record)
        write_version_snapshot_meta(entry, version_record)

    meta_payload = {
        "family_key": entry["family_key"],
        "edition_slug": entry["slug"],
        "syllabus_codename": entry["syllabus_codename"],
        "display_name": entry["display_name"],
        "publication_year": entry["publication_year"],
        "slug": entry["slug"],
        "source_url": entry["source_url"],
        "content_url": entry["content_url"],
        "remote_last_modified": entry["remote_last_modified"],
        "scraped_at": scraped_at,
        "current_version": current_version,
        "scope_folders": entry["scope_folders"],
        "stream_folders_by_scope": entry["stream_folders_by_scope"],
        "summaries": summaries,
        "versions": versions,
        "focus_area_count": sum(int(summary["focus_areas"]) for summary in summaries),
        "content_point_file_count": sum(
            int(summary["written_markdown_files"]) for summary in summaries
        ),
    }
    write_json(syllabus_meta_path(entry["family_key"], entry["slug"]), meta_payload)


def parse_args() -> argparse.Namespace:
    """Parse command-line flags for the scraper entrypoint."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="Scrape all discovered latest syllabuses even when local metadata is current.",
    )
    return parser.parse_args()


def main() -> None:
    """Discover the latest supported syllabuses and scrape any that changed."""
    args = parse_args()
    AUTO_DATA_ROOT.mkdir(parents=True, exist_ok=True)

    discovered_entries = discover_latest_supported_syllabuses()
    write_json(CATALOG_STATE_PATH, catalog_state_payload(discovered_entries))
    local_meta_by_family = load_latest_local_meta_by_family()
    local_meta_by_slug = load_local_meta_by_slug()

    overall = {
        "focus_areas": 0,
        "written_markdown_files": 0,
        "missing_point_lists": 0,
    }

    for entry in discovered_entries:
        existing_meta = local_meta_by_slug.get(
            edition_lookup_key(entry["family_key"], entry["slug"])
        )
        family_meta = local_meta_by_family.get(entry["family_key"])
        status = determine_sync_status(
            remote_entry=entry,
            edition_meta=existing_meta,
            latest_family_meta=family_meta,
        )
        if status == "up_to_date" and not args.force:
            print(
                f"SKIP {entry['display_name']}: up_to_date "
                f"(remote_last_modified={entry['remote_last_modified']})"
            )
            continue

        version_created = (
            existing_meta is None
            or "current_version" not in (existing_meta or {})
            or status in {"updated", "new_edition", "never_scraped"}
        )
        current_version = (
            current_version_name(existing_meta)
            if existing_meta and not version_created
            else next_version_name(existing_meta)
        )
        prepare_version_root(entry, current_version)
        summaries = scrape_syllabus_content(
            entry,
            syllabus_version_content_root(
                entry["family_key"],
                entry["slug"],
                current_version,
            ),
        )
        scraped_at = utc_now_iso()
        write_syllabus_meta(
            entry=entry,
            summaries=summaries,
            scraped_at=scraped_at,
            current_version=current_version,
            local_meta=existing_meta,
            version_created=version_created,
        )
        for summary in summaries:
            overall["focus_areas"] += int(summary["focus_areas"])
            overall["written_markdown_files"] += int(summary["written_markdown_files"])
            overall["missing_point_lists"] += int(summary["missing_point_lists"])
            print(
                (
                    f"{status.upper()} :: {entry['display_name']} :: "
                    f"{summary['scope_key']} ({summary['content_url']}): "
                    f"focus_areas={summary['focus_areas']}, "
                    f"written_markdown_files={summary['written_markdown_files']}, "
                    f"missing_point_lists={summary['missing_point_lists']}"
                )
            )

    print(f"overall: {overall}")


if __name__ == "__main__":
    main()
