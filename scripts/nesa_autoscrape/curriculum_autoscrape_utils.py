"""Shared discovery, metadata, and fetch utilities for curriculum autoscraping."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


# This script package lives under scripts/nesa_autoscrape, so go up three levels
# to reach the actual repository root before resolving dataAuto paths.
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AUTO_DATA_ROOT = PROJECT_ROOT / "dataAuto" / "nsw_curriculum"
FAMILIES_ROOT = AUTO_DATA_ROOT / "families"
CATALOG_STATE_PATH = AUTO_DATA_ROOT / "_catalog_state.json"
BASE_URL = "https://curriculum.nsw.edu.au"
MATHEMATICS_LANDING_URL = f"{BASE_URL}/learning-areas/mathematics"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>'
)
SPACE_RE = re.compile(r"\s+")

SUPPORTED_FAMILIES = {
    "mathematics_k_10": {
        "title_prefix": "Mathematics K–10",
        "scope_folders": {
            "stage_4": "stage4",
            "stage_5": "stage5",
        },
        "stream_folders_by_scope": {
            "stage4": ["mathematics"],
            "stage5": ["mathematics_core", "mathematics_paths"],
        },
    },
    "mathematics_standard_11_12": {
        "title_prefix": "Mathematics Standard 11–12",
        "scope_folders": {
            "n11": "year11",
            "n12": "year12",
        },
        "stream_folders_by_scope": {
            "year11": ["mathematics_standard"],
            "year12": ["mathematics_standard1", "mathematics_standard2"],
        },
    },
    "mathematics_advanced_11_12": {
        "title_prefix": "Mathematics Advanced 11–12",
        "scope_folders": {
            "n11": "year11",
            "n12": "year12",
        },
        "stream_folders_by_scope": {
            "year11": ["mathematics_advanced"],
            "year12": ["mathematics_advanced"],
        },
    },
    "mathematics_extension_1_11_12": {
        "title_prefix": "Mathematics Extension 1 11–12",
        "scope_folders": {
            "n11": "year11",
            "n12": "year12",
        },
        "stream_folders_by_scope": {
            "year11": ["mathematics_extension1"],
            "year12": ["mathematics_extension1"],
        },
    },
    "mathematics_extension_2_11_12": {
        "title_prefix": "Mathematics Extension 2 11–12",
        "scope_folders": {
            "n12": "year12",
        },
        "stream_folders_by_scope": {
            "year12": ["mathematics_extension2"],
        },
    },
}


def fetch_next_data(url: str) -> dict:
    """Fetch a NSW Curriculum page and return its embedded Next.js payload."""
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req) as resp:
        html_text = resp.read().decode("utf-8")

    match = NEXT_DATA_RE.search(html_text)
    if not match:
        raise RuntimeError(f"Could not find __NEXT_DATA__ payload for {url}")

    return json.loads(match.group(1))


def fetch_page_data(url: str) -> dict:
    """Fetch only the `props.pageProps.data` section from a NSW page."""
    return fetch_next_data(url)["props"]["pageProps"]["data"]


def normalize_text(value: str) -> str:
    """Normalize display text so titles compare consistently across metadata."""
    value = value.casefold().replace("’", "'").replace("–", "-")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return SPACE_RE.sub(" ", value).strip()


def utc_now_iso() -> str:
    """Return the current UTC timestamp in compact ISO-8601 form."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load_json_if_exists(path: Path) -> dict | None:
    """Load a JSON file when it exists, otherwise return None."""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict) -> None:
    """Write a JSON payload with stable formatting for easy diffs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def family_key_from_display_name(display_name: str) -> str | None:
    """Map an official syllabus display name to one supported family key."""
    normalized_name = normalize_text(display_name)
    for family_key, config in SUPPORTED_FAMILIES.items():
        if normalized_name.startswith(normalize_text(config["title_prefix"])):
            return family_key
    return None


def syllabus_slug_from_codename(codename: str) -> str:
    """Convert an official syllabus codename to the public URL slug."""
    return codename.replace("_", "-")


def _entry_sort_key(entry: dict) -> tuple[int, str]:
    """Build a sort key that prefers newer publication years and last-modified dates."""
    publication_year = int(entry.get("publication_year") or 0)
    last_modified = entry.get("remote_last_modified") or ""
    return publication_year, last_modified


def discover_latest_supported_syllabuses() -> list[dict]:
    """Discover the latest supported mathematics syllabus edition for each family."""
    page_data = fetch_page_data(MATHEMATICS_LANDING_URL)
    syllabus_tiles = page_data["syllabusTiles"]
    linked_items = syllabus_tiles.get("linkedItems", {})

    discovered_by_codename: dict[str, dict] = {}
    latest_by_family: dict[str, dict] = {}

    for tile in syllabus_tiles["items"]:
        elements = tile.get("elements", {})
        syllabus_codes = []
        syllabus_codes.extend(elements.get("syllabuses_left", {}).get("value", []))
        syllabus_codes.extend(elements.get("syllabuses_right", {}).get("value", []))

        for syllabus_code in syllabus_codes:
            syllabus_item = linked_items.get(syllabus_code)
            if not syllabus_item:
                continue
            if syllabus_code in discovered_by_codename:
                continue

            display_name = syllabus_item["system"]["name"]
            family_key = family_key_from_display_name(display_name)
            if not family_key:
                continue

            publication_year = syllabus_item["elements"].get("publication_year", {}).get("value")
            slug = syllabus_slug_from_codename(syllabus_code)
            entry = {
                "family_key": family_key,
                "syllabus_codename": syllabus_code,
                "display_name": display_name,
                "publication_year": publication_year,
                "remote_last_modified": syllabus_item["system"].get("lastModified"),
                "slug": slug,
                "source_url": f"{BASE_URL}/learning-areas/mathematics/{slug}",
                "content_url": f"{BASE_URL}/learning-areas/mathematics/{slug}/content",
                "scope_folders": SUPPORTED_FAMILIES[family_key]["scope_folders"],
                "stream_folders_by_scope": SUPPORTED_FAMILIES[family_key]["stream_folders_by_scope"],
            }
            discovered_by_codename[syllabus_code] = entry

            current = latest_by_family.get(family_key)
            if current is None or _entry_sort_key(entry) > _entry_sort_key(current):
                latest_by_family[family_key] = entry

    ordered = []
    for family_key in SUPPORTED_FAMILIES:
        entry = latest_by_family.get(family_key)
        if entry:
            ordered.append(entry)
    return ordered


def catalog_state_payload(entries: list[dict]) -> dict:
    """Build the persisted catalog snapshot payload for discovered syllabuses."""
    return {
        "generated_at": utc_now_iso(),
        "syllabuses": entries,
    }


def family_root_path(family_key: str) -> Path:
    """Return the root directory for one syllabus family."""
    return FAMILIES_ROOT / family_key


def editions_root_path(family_key: str) -> Path:
    """Return the editions directory for one syllabus family."""
    return family_root_path(family_key) / "editions"


def edition_lookup_key(family_key: str, slug: str) -> str:
    """Build a stable lookup key for one family-scoped edition slug."""
    return f"{family_key}::{slug}"


def syllabus_meta_path(family_key: str, slug: str) -> Path:
    """Return the metadata path for one scraped syllabus edition slug."""
    return editions_root_path(family_key) / slug / "_edition_meta.json"


def syllabus_versions_root(family_key: str, slug: str) -> Path:
    """Return the root directory that stores version snapshots for one syllabus edition slug."""
    return editions_root_path(family_key) / slug / "versions"


def syllabus_version_path(family_key: str, slug: str, version: str) -> Path:
    """Return the directory path for one stored syllabus version snapshot."""
    return syllabus_versions_root(family_key, slug) / version


def syllabus_version_content_root(family_key: str, slug: str, version: str) -> Path:
    """Return the content root for one stored syllabus edition version."""
    return syllabus_version_path(family_key, slug, version) / "content"


def iter_local_meta_payloads() -> list[dict]:
    """Load every local syllabus metadata payload stored under editions/."""
    payloads: list[dict] = []
    if not FAMILIES_ROOT.exists():
        return payloads

    for meta_path in FAMILIES_ROOT.glob("*/editions/*/_edition_meta.json"):
        payload = load_json_if_exists(meta_path)
        if not payload:
            continue
        payloads.append(payload)

    return payloads


def load_local_meta_by_slug() -> dict[str, dict]:
    """Index local syllabus metadata by family-scoped edition slug."""
    result: dict[str, dict] = {}
    for payload in iter_local_meta_payloads():
        family_key = payload.get("family_key")
        slug = payload.get("slug")
        if family_key and slug:
            result[edition_lookup_key(str(family_key), str(slug))] = payload
    return result


def load_latest_local_meta_by_family() -> dict[str, dict]:
    """Load the newest local scrape metadata for each supported syllabus family."""
    result: dict[str, dict] = {}
    for payload in iter_local_meta_payloads():
        family_key = payload.get("family_key")
        if not family_key:
            continue

        current = result.get(family_key)
        if current is None:
            result[family_key] = payload
            continue

        current_key = (
            int(current.get("publication_year") or 0),
            current.get("scraped_at") or "",
        )
        payload_key = (
            int(payload.get("publication_year") or 0),
            payload.get("scraped_at") or "",
        )
        if payload_key > current_key:
            result[family_key] = payload

    return result


def determine_edition_status(remote_entry: dict, local_meta: dict | None) -> str:
    """Classify whether one specific syllabus edition is new, updated, or current."""
    if not local_meta:
        return "never_scraped"

    if local_meta.get("remote_last_modified") != remote_entry.get("remote_last_modified"):
        return "updated"

    return "up_to_date"


def determine_sync_status(
    remote_entry: dict,
    edition_meta: dict | None,
    latest_family_meta: dict | None,
) -> str:
    """Classify whether the remote syllabus requires a first scrape, edition switch, or refresh."""
    edition_status = determine_edition_status(remote_entry, edition_meta)
    if edition_status != "never_scraped":
        return edition_status

    if not latest_family_meta:
        return "never_scraped"

    return "new_edition"
