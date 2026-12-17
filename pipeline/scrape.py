"""
Scrape source blogs and store the results in SQLite.

Usage:
    python -m pipeline.scrape --source times_xwd_times --limit 20
    python -m pipeline.scrape --source all --limit 50
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from pipeline.analyze import analyse
from pipeline.db import (
    DEFAULT_DB,
    init_db,
    purge_orphans,
    purge_source,
    rebuild_stats,
    set_meta,
)
from pipeline.htmlparse import extract_prose_definition, livejournal_page_meta
from pipeline.sources import SOURCES, fetch

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

# Sources whose pages embed a JSON blob with the real puzzle title and date.
LIVEJOURNAL_SOURCES = {"times_xwd_times"}

# A puzzle page should yield at least a handful of clues to be worth keeping.
MIN_CLUES_PER_PAGE = 4


def _cache_path(url: str) -> Path:
    digest = hashlib.sha256(url.encode()).hexdigest()[:24]
    return RAW_DIR / f"{digest}.html"


def fetch_cached(url: str, refresh: bool = False) -> str | None:
    """Fetch a URL, caching the raw HTML on disk.

    Caching matters: the blogs change, and re-parsing a stable copy keeps
    the build reproducible.
    """
    path = _cache_path(url)
    if path.exists() and not refresh:
        return path.read_text(encoding="utf-8", errors="replace")
    html = fetch(url)
    if html is None:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return html


# Page-title boilerplate that publishers append to every slug. It says
# nothing about the puzzle itself.
_SLUG_BOILERPLATE = re.compile(
    r"\b(?:solutions?|annotations?|results?|answers?|clues?|explanations?|"
    r"discuss(?:ion)?|comments?|write\s+ups?|writeups?)\b",
    re.IGNORECASE,
)


def puzzle_name_from_url(url: str) -> str:
    """Derive a human-readable puzzle name from the URL."""
    slug = url.rstrip("/").split("/")[-1]
    slug = re.sub(r"\.html?$", "", slug)
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", slug)
    slug = slug.replace("-", " ").replace("_", " ").strip()
    if not slug:
        return url
    # "Endless Solutions Annotations And Results" -> "Endless"
    trimmed = slug
    for _ in range(3):
        trimmed = _SLUG_BOILERPLATE.sub(" ", trimmed)
        # Drop the connectors that only joined the boilerplate words together.
        trimmed = re.sub(
            r"\s+\b(?:and|or|with|the|for)\b\s*$", " ", trimmed, flags=re.I
        )
        trimmed = re.sub(r"\s+", " ", trimmed).strip(" -–—&,")
    if trimmed or _SLUG_BOILERPLATE.search(slug):
        # An empty result means the slug was *all* boilerplate — fall back to
        # something readable rather than an empty name.
        slug = trimmed or "Puzzle"
    return slug.title() if slug else url


def puzzle_date_from_url(url: str) -> str | None:
    m = re.search(r"/(\d{4})/(\d{2})/(\d{2})/", url)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", url)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return None


def store_page(
    conn,
    source_name: str,
    url: str,
    records: list[dict],
    html: str | None = None,
) -> int:
    """Insert the clues parsed from one page. Returns rows inserted."""
    if len(records) < MIN_CLUES_PER_PAGE:
        return 0

    puzzle_name = puzzle_name_from_url(url)
    puzzle_date = puzzle_date_from_url(url)

    # Some sources carry a better puzzle name and date inside the page
    # itself than the URL does.
    if html and source_name in LIVEJOURNAL_SOURCES:
        lj_name, lj_date = livejournal_page_meta(html)
        if lj_name:
            puzzle_name = lj_name
        if lj_date:
            puzzle_date = lj_date

    inserted = 0
    for rec in records:
        clue = (rec.get("clue") or "").strip()
        answer = (rec.get("answer") or "").strip().upper()
        annotation = (rec.get("annotation") or "").strip()
        if not clue:
            continue
        # A clue with no answer cannot be taught from — the whole point of
        # this app is showing how the answer is built.
        if not answer:
            continue

        # Skip rows we already have for this page.
        existing = conn.execute(
            "SELECT id FROM clues WHERE source = ? AND source_url = ? AND clue = ? AND answer = ?",
            (source_name, url, clue, answer),
        ).fetchone()
        if existing:
            continue

        definition = (rec.get("definition") or "").strip()
        if not definition and annotation:
            # Some setters state the definition in prose at the end of their
            # explanation rather than underlining it in the clue.
            definition = extract_prose_definition(annotation, answer) or ""

        analysis = analyse(
            annotation,
            clue=clue,
            definition=definition or None,
            answer=answer,
        )
        wordplay = ",".join(analysis.device_kinds)
        indicator = next(
            (d.indicator for d in analysis.devices if d.indicator), None
        )

        cur = conn.execute(
            """
            INSERT INTO clues (
                clue, answer, enumeration, definition, annotation,
                clue_number, puzzle_name, puzzle_date, source, source_url,
                wordplay, indicator, confidence, cryptic_def
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clue,
                answer,
                rec.get("enumeration"),
                definition or None,
                annotation,
                rec.get("clue_number"),
                puzzle_name,
                puzzle_date,
                source_name,
                url,
                wordplay,
                indicator,
                analysis.confidence,
                1 if analysis.cryptic_definition else 0,
            ),
        )
        clue_id = cur.lastrowid

        for i, piece in enumerate(analysis.pieces):
            conn.execute(
                "INSERT INTO pieces (clue_id, idx, text, letters, gloss) VALUES (?, ?, ?, ?, ?)",
                (clue_id, i, piece.text, piece.letters, piece.gloss),
            )
        for i, dev in enumerate(analysis.devices):
            conn.execute(
                "INSERT INTO devices (clue_id, idx, kind, indicator, note) VALUES (?, ?, ?, ?, ?)",
                (clue_id, i, dev.kind, dev.indicator, dev.note),
            )
        for i, hl in enumerate(analysis.highlights):
            conn.execute(
                "INSERT INTO highlights (clue_id, idx, start, end, text, kind, gloss) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (clue_id, i, hl.start, hl.end, hl.text, hl.kind, hl.gloss),
            )

        inserted += 1

    return inserted


def run(
    source_names: list[str],
    limit: int | None = None,
    db_path: Path = DEFAULT_DB,
    refresh: bool = False,
    delay: float = 0.4,
) -> dict:
    # Two scrapes writing the same database file at once corrupt the
    # row ids (lastrowid is connection-scoped, so the second process
    # reuses ids from the first). Refuse to start rather than silently
    # produce a broken database.
    lock_path = Path(str(db_path) + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        print(
            f"Error: {lock_path} exists — another scrape may be running.\n"
            f"Remove it if you are sure nothing else is running.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    os.write(lock_fd, f"{os.getpid()}\n".encode())
    os.close(lock_fd)

    try:
        return _run_locked(source_names, limit, db_path, refresh, delay)
    finally:
        lock_path.unlink(missing_ok=True)


def _run_locked(
    source_names: list[str],
    limit: int | None,
    db_path: Path,
    refresh: bool,
    delay: float,
) -> dict:
    conn = init_db(db_path)
    summary: dict[str, dict] = {}

    # Clear out any dangling child rows left behind by an earlier build.
    orphans = purge_orphans(conn)
    if any(orphans.values()):
        print(f"Cleaned up orphaned rows: {orphans}")

    for source_name in source_names:
        source = SOURCES.get(source_name)
        if source is None:
            print(f"Unknown source: {source_name}", file=sys.stderr)
            continue

        print(f"\n=== {source_name}")
        print("Discovering URLs...")
        try:
            urls = list(source.discover(set()))
        except Exception as exc:  # noqa: BLE001
            print(f"  discovery failed: {exc}", file=sys.stderr)
            summary[source_name] = {"pages": 0, "clues": 0, "error": str(exc)}
            continue

        if source.order:
            urls = source.order(urls)
        else:
            urls = sorted(urls)

        if limit:
            urls = urls[:limit]
        print(f"  {len(urls)} candidate pages")
        pages_ok = 0
        clues_added = 0
        pages_failed = 0

        for i, url in enumerate(urls, 1):
            html = fetch_cached(url, refresh=refresh)
            if html is None:
                pages_failed += 1
                continue
            try:
                records = source.parse(html, url)
            except Exception as exc:  # noqa: BLE001
                print(f"  parse error {url}: {exc}", file=sys.stderr)
                pages_failed += 1
                continue

            added = store_page(conn, source_name, url, records, html=html)
            if added:
                pages_ok += 1
                clues_added += added
                print(
                    f"  [{i}/{len(urls)}] +{added:3d} clues  "
                    f"({len(records)} parsed)  {url[:78]}"
                )
            conn.commit()
            time.sleep(delay)

        summary[source_name] = {
            "pages": pages_ok,
            "clues": clues_added,
            "failed": pages_failed,
        }
        print(f"  -> {pages_ok} pages, {clues_added} clues")

    rebuild_stats(conn)
    set_meta(conn, "last_build", datetime.datetime.now().isoformat(timespec="seconds"))
    set_meta(conn, "summary", json.dumps(summary))
    conn.commit()
    conn.close()
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Scrape cryptic clue sources into SQLite")
    ap.add_argument(
        "--source",
        default="all",
        help="Source name, or 'all'. See pipeline.sources.SOURCES for the list.",
    )
    ap.add_argument("--limit", type=int, default=None, help="Max pages per source")
    ap.add_argument("--db", default=str(DEFAULT_DB), help="Path to the SQLite file")
    ap.add_argument(
        "--refresh", action="store_true", help="Re-fetch pages instead of using the cache"
    )
    ap.add_argument("--delay", type=float, default=0.4, help="Seconds between requests")
    ap.add_argument(
        "--purge-source",
        default=None,
        help="Delete all existing clues for this source before scraping",
    )
    args = ap.parse_args()

    if args.purge_source:
        conn = init_db(Path(args.db))
        removed = purge_source(conn, args.purge_source)
        conn.close()
        print(f"Removed {removed} existing '{args.purge_source}' clues")

    names = list(SOURCES) if args.source == "all" else args.source.split(",")
    run(
        names,
        limit=args.limit,
        db_path=Path(args.db),
        refresh=args.refresh,
        delay=args.delay,
    )


if __name__ == "__main__":
    main()
