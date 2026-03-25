"""Backward-compatible wrapper for discovery-only syllabus output."""

from __future__ import annotations

from check_for_updates import main as check_for_updates_main


def main() -> None:
    """Delegate to the combined update script in discovery-only JSON mode."""
    check_for_updates_main(["--json"])


if __name__ == "__main__":
    main()
