"""Backfill puzzle_name / puzzle_date for clues already in the database.

The first scrape run used the URL to derive the puzzle name, which for
LiveJournal posts gave a post id instead of a real title. This walks the
cached HTML and repairs those rows.

Usage:
    python -m pipeline.backfill_metadata
"""

from __future__ import annotations

import sys
from pathlib import Path

from pipeline.db import DEFAULT_DB, connect, init_db
from pipeline.htmlparse import livejournal_page_meta
from pipeline.sources import SOURCES
from pipeline.scrape import RAW_DIR, _cache_path

LIVEJOURNAL_SOURCES = {"times_xwd_times"}


def main(db_path: Path = DEFAULT_DB) -> None:
    conn = init_db(db_path)
    updated = 0

    rows = conn.execute(
        """
        SELECT DISTINCT source, source_url FROM clues
        WHERE source IN ('times_xwd_times')
        """
    ).fetchall()

    for source, url in rows:
        path = _cache_path(url)
        if not path.exists():
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        name, date = livejournal_page_meta(html)
        if not name and not date:
            continue
        cur = conn.execute(
            """
            UPDATE clues SET puzzle_name = COALESCE(?, puzzle_name),
                              puzzle_date = COALESCE(?, puzzle_date)
            WHERE source = ? AND source_url = ?
            """,
            (name, date, source, url),
        )
        updated += cur.rowcount

    conn.commit()
    print(f"Updated {updated} rows across {len(rows)} pages")


if __name__ == "__main__":
    main()
