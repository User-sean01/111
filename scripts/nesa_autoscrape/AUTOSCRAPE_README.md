# NSW Curriculum Autoscrape

This document explains how the autoscrape system in `scripts/nesa_autoscrape/` works, what each file is responsible for, and what gets written into `dataAuto/`.


## Goal

The autoscrape system exists to:

- discover the latest supported NSW mathematics syllabuses from the official website
- check whether the locally scraped copy is outdated
- scrape the latest official content into `dataAuto/nsw_curriculum/...`
- preserve enough metadata to understand what was scraped and when
- keep older curriculum snapshots when the official syllabus content changes

The current supported syllabus families are:

- `Mathematics K–10`
- `Mathematics Standard 11–12`
- `Mathematics Advanced 11–12`
- `Mathematics Extension 1 11–12`
- `Mathematics Extension 2 11–12`

## High-Level Flow

The autoscrape flow is:

1. Discover the latest supported syllabus editions from the NSW Mathematics landing page.
2. Compare the discovered remote metadata against local `_edition_meta.json` files.
3. Skip scraping when the local copy is already current, unless `--force` is used.
4. Scrape the official syllabus content pages into `dataAuto/`.
5. When a syllabus edition is first seen or its official `remote_last_modified` changes, store a new version snapshot under `dataAuto/nsw_curriculum/families/.../editions/.../versions/`.
6. Write updated metadata back into `dataAuto/nsw_curriculum/_catalog_state.json` and `dataAuto/nsw_curriculum/families/.../editions/.../_edition_meta.json`.

## File Overview

### `scrape_curriculum_to_data_auto.py`

This is the main entrypoint for scraping.

Responsibilities:

- discovers latest syllabuses
- checks update status
- decides whether to skip or scrape
- clears stale output folders before re-scraping
- delegates K-10 and senior structure building to separate modules
- writes syllabus-level metadata after scraping

Usage:

```bash
python scripts/nesa_autoscrape/scrape_curriculum_to_data_auto.py
python scripts/nesa_autoscrape/scrape_curriculum_to_data_auto.py --force
```

### `curriculum_autoscrape_utils.py`

This file contains shared utilities for:

- fetching NSW Curriculum Next.js page data
- discovering the latest supported syllabuses
- loading and writing JSON metadata files
- comparing local and remote versions at the edition level
- defining supported syllabus families and their local scope folders

If the scraper needs to know:

- what syllabus families are supported
- where metadata should be stored
- whether a syllabus edition is `never_scraped`, `new_edition`, `updated`, or `up_to_date`

that logic lives here.

### `curriculum_scrape_common.py`

This file contains shared scraping helpers used by both K-10 and senior scraping.

Responsibilities:

- title normalization
- slug generation
- HTML cleanup
- extracting nested content item text
- course lookup helpers
- writing markdown output
- scraping content groups under a focus area

This is the low-level utility layer used by the actual structure builders.

### `curriculum_scrape_k10.py`

This file contains K-10-specific structure logic.

Responsibilities:

- filtering official focus areas for a given stage
- building a focus lookup by official focus area codename
- converting the manual K-10 broad-group layout into the plan used by the main scraper

Important design choice:

- K-10 does not rely on heuristic title matching anymore
- K-10 uses a manual broad-group mapping because the official payload does not clearly expose `focus area -> broad group` as a direct parent relation

### `k10_taxonomy_mapping.py`

This file contains the manual K-10 structure mapping.

It is intentionally limited to the part that needs manual control:

- which focus area codename belongs under which broad group

It does not try to manually redefine all content point structure.

Current structure in this file is:

- `scope_key`
- `stream`
- `top topic`
- `broad group`
- ordered list of `focus_codenames`

This is the file to edit when:

- a K-10 focus area should move to a different broad group
- the official Stage 4 or Stage 5 structure changes

### `curriculum_scrape_senior.py`

This file contains senior syllabus structure parsing.

Responsibilities:

- parsing official overview tables from the senior syllabus overview page
- mapping headings like `Year 11` or `Year 12 Standard 1` to the correct local scope and stream
- building the parent structure:

`year -> stream -> top topic -> focus area`

Important design choice:

- senior structure stays source-derived
- it does not use hand-maintained mapping the way K-10 does

### `check_for_updates.py`

This file is the combined discovery and update-check tool.

Default behavior:

- discovers the latest supported syllabuses
- compares them to the local `_edition_meta.json`
- prints a human-readable update report

Optional behavior:

- `--json` prints the raw discovery payload instead
- `--json-status` prints the structured update-status payload for frontend or cron use

Usage:

```bash
python scripts/nesa_autoscrape/check_for_updates.py
python scripts/nesa_autoscrape/check_for_updates.py --json
python scripts/nesa_autoscrape/check_for_updates.py --json-status
```

`--json-status` is the frontend-friendly interface when you want to run a daily check and decide whether to show `update available`.

It returns:

- `generated_at`
- `has_updates`
- `syllabuses`

Each syllabus row includes:

- `family_key`
- `status`
- `remote_display_name`
- `remote_last_modified`
- `local_display_name`
- `local_last_modified`
- `source_url`

### `discover_latest_syllabuses.py`

This file is now only a backward-compatible wrapper.

It simply calls:

```bash
python scripts/nesa_autoscrape/check_for_updates.py --json
```

You can keep using it if you want the old discovery-only command.

## Output Structure

Scraped content is written under:

```text
dataAuto/nsw_curriculum/
```

The canonical storage model is:

```text
dataAuto/nsw_curriculum/
  _catalog_state.json
  families/
    <family-key>/
      editions/
        <edition-slug>/
          _edition_meta.json
          versions/
            v1/
              _version_meta.json
              content/
                <scope>/
                  <stream>/
                    ...
            v2/
              _version_meta.json
              content/
                <scope>/
                  <stream>/
                    ...
```

The important path order is:

- `family`
- `edition`
- `version`
- `scope`
- `stream`

Where:

- `family` means the syllabus line such as `mathematics_k_10` or `mathematics_advanced_11_12`
- `edition` means the official syllabus edition, identified by its public slug such as `mathematics-k-10-2022`
- `version` means one local scrape snapshot for that edition such as `v1` or `v2`
- `scope` means `stage4`, `stage5`, `year11`, or `year12`
- `stream` means the local stream folder such as `mathematics`, `mathematics_advanced`, or `mathematics_extension1`

Examples:

- `dataAuto/nsw_curriculum/families/mathematics_k_10/editions/mathematics-k-10-2022/versions/v1/content/stage4/mathematics/...`
- `dataAuto/nsw_curriculum/families/mathematics_advanced_11_12/editions/mathematics-advanced-11-12-2024/versions/v2/content/year11/mathematics_advanced/...`

Each leaf content group becomes a markdown file:

```text
content_points.md
```

If NESA publishes a new edition, such as moving from a 2017 edition to a 2024 edition:

- the new edition is treated as a different syllabus because it has a different official slug
- the new edition gets its own `_edition_meta.json`
- the new edition starts its own version history at `v1`
- the older edition keeps its existing `versions/` history unchanged

### Versioning Examples

Example 1: one edition receives a small update

Initial scrape:

```text
dataAuto/nsw_curriculum/
  families/
    mathematics_advanced_11_12/
      editions/
        mathematics-advanced-11-12-2024/
          _edition_meta.json
          versions/
            v1/
              _version_meta.json
              content/
                year11/mathematics_advanced/...
                year12/mathematics_advanced/...
```

Later, NESA changes the same 2024 edition and `remote_last_modified` changes:

```text
dataAuto/nsw_curriculum/
  families/
    mathematics_advanced_11_12/
      editions/
        mathematics-advanced-11-12-2024/
          _edition_meta.json               <- current_version = v2
          versions/
            v1/
              content/...
            v2/
              content/...
```

This is an edition-level update. The edition slug stays the same, and only the stored version number increases.

Example 2: a new edition replaces an older edition

Assume an older edition already exists:

```text
dataAuto/nsw_curriculum/families/
  mathematics_standard_11_12/
    editions/
      mathematics-standard-stage-6-2017/
        _edition_meta.json
        versions/
          v1/
          v2/
          v3/
          v4/
```

Later, NESA publishes a new edition with a different official slug:

```text
dataAuto/nsw_curriculum/
  families/
    mathematics_standard_11_12/
      editions/
        mathematics-standard-stage-6-2017/
          _edition_meta.json
          versions/
            v1/
            v2/
            v3/
            v4/

        mathematics-standard-11-12-2024/
          _edition_meta.json
          versions/
            v1/
              content/
                year11/mathematics_standard/...
                year12/mathematics_standard1/...
                year12/mathematics_standard2/...
```

This is a new edition, not a continuation of the 2017 version history. The 2024 edition starts from `v1`, and the 2017 edition keeps its own history.

## Metadata Files

### `_catalog_state.json`

Path:

```text
dataAuto/nsw_curriculum/_catalog_state.json
```

Purpose:

- stores the latest syllabus catalog snapshot discovered from the NSW site

Main fields:

- `generated_at`
- `syllabuses`

Each syllabus entry includes:

- `family_key`
- `syllabus_codename`
- `display_name`
- `publication_year`
- `remote_last_modified`
- `source_url`
- `content_url`
- `scope_folders`
- `stream_folders_by_scope`

This file answers:

- what the scraper currently considers the latest official syllabus edition

### `_edition_meta.json`

Path pattern:

```text
dataAuto/nsw_curriculum/families/<family-key>/editions/<edition-slug>/_edition_meta.json
```

Purpose:

- stores the last successful local scrape record for one syllabus edition
- version history in this file is edition-specific, not family-wide

Main fields:

- `family_key`
- `edition_slug`
- `syllabus_codename`
- `display_name`
- `publication_year`
- `remote_last_modified`
- `scraped_at`
- `current_version`
- `source_url`
- `content_url`
- `focus_area_count`
- `content_point_file_count`
- `summaries`
- `versions`

This file answers:

- what was scraped locally
- when it was scraped
- what the official `lastModified` value was at that time
- how many focus areas and markdown files were written
- which stored snapshot version is the current live version
 - which stored snapshot version is the current version for this edition

### `versions/<vN>/`

Path pattern:

```text
dataAuto/nsw_curriculum/families/<family-key>/editions/<edition-slug>/versions/vN/
```

Purpose:

- stores one complete syllabus edition snapshot for each distinct version seen locally

Behavior:

- first time a syllabus is scraped, it becomes `v1`
- first time a new edition slug is scraped, that edition starts at `v1`
- a new version is created only when the official `remote_last_modified` changes
- forcing a re-scrape with the same `remote_last_modified` does not create `v2`

Contents:

- `content/...`
- `_version_meta.json`

`content/` contains the scope and stream tree for that specific edition version.

`_version_meta.json` contains the metadata for that specific version snapshot.

## K-10 vs Senior

The scraper intentionally treats K-10 and senior differently.

### K-10

K-10 uses:

- official focus area content from the NSW site
- manual broad-group mapping from `k10_taxonomy_mapping.py`

Reason:

- the official K-10 payload does not cleanly expose the parent relation from focus area to broad group

### Senior

Senior uses:

- official overview table parsing
- official focus area content pages

Reason:

- senior overview pages already expose a much clearer parent structure

## Common Commands

Check update status:

```bash
python scripts/nesa_autoscrape/check_for_updates.py
```

Print discovery JSON:

```bash
python scripts/nesa_autoscrape/check_for_updates.py --json
```

Print update-status JSON:

```bash
python scripts/nesa_autoscrape/check_for_updates.py --json-status
```

Scrape only when updates exist:

```bash
python scripts/nesa_autoscrape/scrape_curriculum_to_data_auto.py
```

Force a full re-scrape:

```bash
python scripts/nesa_autoscrape/scrape_curriculum_to_data_auto.py --force
```

## Product Flow

The current codebase can support this product flow:

1. Run `python scripts/nesa_autoscrape/check_for_updates.py --json-status` once per day.
2. Read `has_updates`.
3. If `has_updates` is `true`, show `update available` in the frontend.
4. When the user clicks update, run `python scripts/nesa_autoscrape/scrape_curriculum_to_data_auto.py`.
5. The scraper will only create a new stored syllabus version when the official `remote_last_modified` changed.

Notes:

- `--json` is for discovery/catalog inspection
- `--json-status` is the better integration interface for app logic
- the scraper still re-checks remote status itself, so a user click is safe even if the daily check ran earlier
- the edition root stores `current_version`, so the app can resolve the latest version for that edition
- stored historical versions remain under `families/<family-key>/editions/<slug>/versions/`

## What To Edit In Future

If you need to change K-10 grouping:

- edit `scripts/nesa_autoscrape/k10_taxonomy_mapping.py`

If you need to change senior overview parsing:

- edit `scripts/nesa_autoscrape/curriculum_scrape_senior.py`

If you need to change shared slug/text/file-writing behavior:

- edit `scripts/nesa_autoscrape/curriculum_scrape_common.py`

If you need to change supported syllabus families or metadata handling:

- edit `scripts/nesa_autoscrape/curriculum_autoscrape_utils.py`
