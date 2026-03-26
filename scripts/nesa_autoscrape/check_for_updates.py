"""Discover supported syllabuses and optionally compare them with local metadata."""

from __future__ import annotations

import argparse
import json

from curriculum_autoscrape_utils import (
    catalog_state_payload,
    determine_edition_status,
    determine_sync_status,
    edition_lookup_key,
    discover_latest_supported_syllabuses,
    load_latest_local_meta_by_family,
    load_local_meta_by_slug,
    utc_now_iso,
)


def build_update_rows() -> list[dict]:
    """Build the combined discovery and update-check rows for all supported families."""
    remote_entries = discover_latest_supported_syllabuses()
    local_meta_by_family = load_latest_local_meta_by_family()
    local_meta_by_slug = load_local_meta_by_slug()
    rows: list[dict] = []

    for entry in remote_entries:
        edition_meta = local_meta_by_slug.get(
            edition_lookup_key(entry["family_key"], entry["slug"])
        )
        family_meta = local_meta_by_family.get(entry["family_key"])
        rows.append(
            {
                "family_key": entry["family_key"],
                "edition_slug": entry["slug"],
                "status": determine_sync_status(entry, edition_meta, family_meta),
                "edition_status": determine_edition_status(entry, edition_meta),
                "remote_display_name": entry["display_name"],
                "remote_last_modified": entry["remote_last_modified"],
                "local_display_name": "-" if not edition_meta else edition_meta.get("display_name", "-"),
                "local_last_modified": "-" if not edition_meta else edition_meta.get("remote_last_modified", "-"),
                "latest_local_family_display_name": "-" if not family_meta else family_meta.get("display_name", "-"),
                "source_url": entry["source_url"],
            }
        )

    return rows


def update_status_payload() -> dict:
    """Build a JSON-friendly update status payload for frontend or automation use."""
    rows = build_update_rows()
    return {
        "generated_at": utc_now_iso(),
        "has_updates": any(row["status"] != "up_to_date" for row in rows),
        "syllabuses": rows,
    }


def print_status_report() -> None:
    """Print the human-readable update report for each supported family."""
    for row in build_update_rows():
        print(f"family_key={row['family_key']}")
        print(f"edition_slug={row['edition_slug']}")
        print(f"status={row['status']}")
        print(f"edition_status={row['edition_status']}")
        print(f"remote_display_name={row['remote_display_name']}")
        print(f"remote_last_modified={row['remote_last_modified']}")
        print(f"local_display_name={row['local_display_name']}")
        print(f"local_last_modified={row['local_last_modified']}")
        print(f"latest_local_family_display_name={row['latest_local_family_display_name']}")
        print(f"source_url={row['source_url']}")
        print()


def print_catalog_json() -> None:
    """Print the raw discovery payload for the latest supported syllabuses."""
    payload = catalog_state_payload(discover_latest_supported_syllabuses())
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))


def print_status_json() -> None:
    """Print the structured update status payload for frontend consumption."""
    print(json.dumps(update_status_payload(), indent=2, ensure_ascii=False, sort_keys=True))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line flags for the combined discovery and update-check script."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the raw discovery payload instead of the update status report.",
    )
    parser.add_argument(
        "--json-status",
        action="store_true",
        help="Print structured update-status JSON for automation or frontend use.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """Run either discovery-only JSON output or the default update status report."""
    args = parse_args(argv)
    if args.json_status:
        print_status_json()
        return
    if args.json:
        print_catalog_json()
        return
    print_status_report()


if __name__ == "__main__":
    main()
