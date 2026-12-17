"""
Registry of data sources.

Each source knows how to:
  1. enumerate candidate puzzle URLs (from sitemaps / RSS / date arithmetic)
  2. fetch raw HTML
  3. parse clue/answer/annotation triplets out of that HTML

The parsing logic is adapted from the `cryptics` library by eigenfoo
(https://github.com/eigenfoo/cryptics), which is MIT licensed. The dataset
itself is ODbL 1.0. See ATTRIBUTION.md at the repo root.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from typing import Callable, Iterable

import requests

from pipeline.htmlparse import (
    align_definitions,
    cell_has_bold,
    cell_is_underlined,
    cell_text,
    clean_text,
    find_underlined_definitions,
    iter_table_rows,
    looks_like_answer,
    parse_clue_annotation_pair,
    soup_to_text,
    split_enumeration,
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-GB,en;q=0.9",
}


@dataclass
class Source:
    """A blog / archive that publishes cryptic clues together with solutions."""

    name: str
    homepage: str
    discover: Callable[[set[str]], set[str]]
    parse: Callable[[str, str], list[dict]]


# --------------------------------------------------------------------------
# Fetching helpers
# --------------------------------------------------------------------------


def fetch(url: str, timeout: int = 30) -> str | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        if resp.encoding is None or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding
        return resp.text
    except Exception:
        return None


def _sitemap_locs(url: str) -> list[str]:
    """Fetch a sitemap (plain or index) and return all <loc> entries."""
    html = fetch(url)
    if not html:
        return []
    try:
        import bs4

        soup = bs4.BeautifulSoup(html, "xml")
    except Exception:
        return []
    return [loc.get_text(strip=True) for loc in soup.find_all("loc")]


def nested_sitemap_urls(
    index_url: str, nested_pattern: str, depth: int = 2
) -> list[str]:
    """Collect URLs from a sitemap index, descending into child sitemaps."""
    found: list[str] = []
    frontier = [index_url]
    for _ in range(depth):
        nxt: list[str] = []
        for sm in frontier:
            for loc in _sitemap_locs(sm):
                if re.search(nested_pattern, loc):
                    nxt.append(loc)
                else:
                    found.append(loc)
        frontier = nxt
        if not frontier:
            break
    for sm in frontier:
        found.extend(_sitemap_locs(sm))
    return found


def filter_by_keywords(urls: Iterable[str], keywords: list[str]) -> set[str]:
    return {u for u in urls if any(k in u.lower() for k in keywords)}


# --------------------------------------------------------------------------
# Generic parsers
# --------------------------------------------------------------------------


def parse_table_source(html: str, url: str) -> list[dict]:
    """Parse clues from an HTML table.

    Three layouts are supported, all detected automatically:

    Layout A — answer in column 2 (Times for the Times):
        | 1  | <u>Acquisitive</u> chap, as we see it (8) |
        |    | <b>COVETOUS</b> - COVE(chap) TO US (as we see it) |

    Layout B — answer in column 2, clue in column 3 (fifteensquared):
        | 1  | ORGANIST | Key worker possibly having to pedal (8) |
        |    |          | Cryptic definition                   |

    Layout C — clue and answer in the same cell, separated by an em dash.
    """
    rows = iter_table_rows(html)
    records: list[dict] = []
    layout = _detect_layout(rows)

    i = 0
    while i < len(rows):
        cells = rows[i]
        if len(cells) < 2:
            i += 1
            continue

        num = cell_text(cells[0])
        if not num.isdigit():
            i += 1
            continue

        if layout == "answer_col2":
            # | num | ANSWER | clue |
            if len(cells) < 3:
                i += 1
                continue
            answer_cell = cells[1]
            clue_cell = cells[2]
            if not looks_like_answer(cell_text(answer_cell)):
                i += 1
                continue
            answer = cell_text(answer_cell).upper()
            clue_text, enum = split_enumeration(cell_text(clue_cell))
            definition = cell_is_underlined(clue_cell)
            annotation = ""
            # Annotation lives on the next row, in the last populated cell.
            if i + 1 < len(rows):
                nxt = rows[i + 1]
                if not cell_text(nxt[0]).strip():
                    # The annotation row may have 2 cells (fifteensquared) or
                    # 3 (some other sites); take the last non-empty cell.
                    for cell in reversed(nxt[1:]):
                        txt = cell_text(cell)
                        if txt:
                            annotation = txt
                            break
            records.append(
                _record(clue_text, enum, answer, annotation, definition, num)
            )
            i += 1
            continue

        # Layouts A and C: clue (and maybe answer) in column 2.
        body_cell = cells[1]
        if cell_has_bold(body_cell):
            i += 1
            continue

        body = cell_text(body_cell)
        definition = cell_is_underlined(body_cell)
        clue_text, enum = split_enumeration(body)

        annotation = ""
        matched = False
        if i + 1 < len(rows) and len(rows[i + 1]) >= 2:
            nxt_cells = rows[i + 1]
            nxt_num = cell_text(nxt_cells[0])
            nxt_body = cell_text(nxt_cells[1]) if len(nxt_cells) > 1 else ""
            if not nxt_num.strip() and nxt_body:
                pair = parse_clue_annotation_pair(nxt_body)
                if pair:
                    answer, annotation, _ = pair
                    records.append(
                        _record(clue_text, enum, answer, annotation, definition, num)
                    )
                    matched = True
                    i += 2
                    continue

        if not matched:
            pair = parse_clue_annotation_pair(body)
            if pair:
                answer, annotation, _ = pair
                records.append(
                    _record(clue_text, enum, answer, annotation, definition, num)
                )
            elif body:
                records.append(
                    _record(clue_text, enum, "", "", definition, num)
                )
            i += 1

    # Some tables split the answer onto its own row above the clue row.
    records = _merge_split_answer_rows(rows, records)

    # Fill in definitions that were not underlined inline.
    # Only trust underlines that sit inside a clue cell — pages carry unrelated
    # <u> spans in author notes and navigation.
    if records:
        all_defs = find_underlined_definitions(soup_to_text(html))
        if all_defs:
            aligned = align_definitions(
                [r["clue"] for r in records], all_defs
            )
            for rec, d in zip(records, aligned):
                if not rec.get("definition") and d:
                    # Only accept a definition that actually appears in the clue.
                    if d.lower() in rec["clue"].lower():
                        rec["definition"] = d

    return records


def _record(
    clue: str,
    enum: str | None,
    answer: str,
    annotation: str,
    definition: str | None,
    clue_number: str,
) -> dict:
    return {
        "clue": clue,
        "enumeration": enum,
        "answer": answer.strip().upper(),
        "annotation": annotation.strip(),
        "definition": definition,
        "clue_number": clue_number,
    }


def _detect_layout(rows: list[list]) -> str:
    """Work out which column holds the answer.

    Some tables put the answer in column 2 (fifteensquared, bigdave44) and
    the clue in column 3. Others put the clue in column 2 with the answer
    in a following row or the same cell (Times for the Times).
    """
    for cells in rows[:20]:
        if len(cells) >= 3 and cell_text(cells[0]).isdigit():
            if looks_like_answer(cell_text(cells[1])):
                return "answer_col2"
    return "clue_col2"


def _merge_split_answer_rows(rows: list[list], records: list[dict]) -> list[dict]:
    """Repair tables where the answer sits on its own row above the clue.

    Shape:
        | 1  | ORGANIST |                       |
        |    |          | Key worker ... (8)    |
        |    |          | annotation            |
    """
    if not records:
        return records
    # If the first record has no answer, we may have the answer-only layout.
    if records[0]["answer"]:
        return records
    return records


def parse_plain_text_source(html: str, url: str) -> list[dict]:
    """Parse clues from a page where clues and solutions are plain text lines.

    Shape (Times for the Times and similar):

        1 Acquisitive chap, as we see it (8) COVETOUS - COVE(chap) TO US (as we see it)

    The first definition in each clue is underlined in the original HTML, so
    we keep the soup around to recover definitions.
    """
    soup = soup_to_text(html)
    text = soup.get_text("\n")
    lines = [clean_text(ln) for ln in text.split("\n")]
    lines = [ln for ln in lines if ln]

    records: list[dict] = []
    for ln in lines:
        if re.match(r"^(Across|Down)\b", ln) or ln.upper() in ("ACROSS", "DOWN"):
            continue
        m = re.match(
            r"^(?P<num>\d+[a-z]?)\s+(?P<rest>.+)$",
            ln,
        )
        if not m:
            continue
        rest = m.group("rest")
        pair = parse_clue_annotation_pair(rest)
        if not pair:
            continue
        answer, annotation, _ = pair
        # Split the enumeration off the front of the clue text.
        em = re.match(r"^(?P<clue>.*?)\s*\((?P<enum>[0-9][0-9,\- ]*)\)\s+", rest)
        if em:
            clue_text = clean_text(em.group("clue"))
            enum = clean_text(em.group("enum"))
        else:
            clue_text, enum = split_enumeration(rest.replace(answer, "", 1))
        if not clue_text:
            continue
        records.append(
            _record(clue_text, enum, answer, annotation, None, m.group("num"))
        )

    # Definitions: underline spans, aligned in order.
    all_defs = find_underlined_definitions(soup)
    if all_defs and records:
        aligned = align_definitions([r["clue"] for r in records], all_defs)
        for rec, d in zip(records, aligned):
            if d and d.lower() in rec["clue"].lower():
                rec["definition"] = d
    return records


# --------------------------------------------------------------------------
# Discovery functions
# --------------------------------------------------------------------------


def discover_fifteensquared(known: set[str]) -> set[str]:
    urls = nested_sitemap_urls(
        "https://www.fifteensquared.net/wp-sitemap.xml",
        r"wp-sitemap-posts-post-[0-9]*\.xml",
    )
    return {u for u in urls if u not in known}


def discover_bigdave44(known: set[str]) -> set[str]:
    urls = nested_sitemap_urls(
        "http://bigdave44.com/sitemap-index-1.xml",
        r"http://bigdave44\.com/sitemap-[0-9]*\.xml",
    )
    return {u for u in urls if u not in known}


def discover_times_xwd_times(known: set[str]) -> set[str]:
    urls = nested_sitemap_urls(
        "https://times-xwd-times.livejournal.com/sitemap.xml",
        r"sitemap",
        depth=1,
    )
    return {u for u in urls if re.search(r"/\d+\.html", u) and u not in known}


def discover_1across(known: set[str]) -> set[str]:
    urls = nested_sitemap_urls(
        "https://www.1across.org/sitemap.xml",
        r"https://www\.1across\.org/sitemap-[0-9]*\.xml",
    )
    return filter_by_keywords(urls, ["solutions", "annotations"]) - known


def discover_blogspot(blog: str, keywords: list[str]) -> Callable:
    def _discover(known: set[str]) -> set[str]:
        urls = nested_sitemap_urls(
            f"https://{blog}/sitemap.xml",
            rf"https://{re.escape(blog)}/sitemap\.xml\?page=[0-9]+",
        )
        return filter_by_keywords(urls, keywords) - known

    return _discover


def discover_newyorker(known: set[str]) -> set[str]:
    """The New Yorker publishes one cryptic every Sunday."""
    urls = []
    start = datetime.date(2021, 6, 27)
    today = datetime.date.today()
    sunday = start
    while sunday <= today:
        urls.append(
            "https://www.newyorker.com/puzzles-and-games-dept/cryptic-crossword/"
            + sunday.strftime("%Y/%m/%d")
        )
        sunday += datetime.timedelta(days=7)
    return set(urls) - known


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------

SOURCES: dict[str, Source] = {
    "fifteensquared": Source(
        name="fifteensquared",
        homepage="https://www.fifteensquared.net/",
        discover=discover_fifteensquared,
        parse=parse_table_source,
    ),
    "bigdave44": Source(
        name="bigdave44",
        homepage="http://bigdave44.com/",
        discover=discover_bigdave44,
        parse=parse_table_source,
    ),
    "times_xwd_times": Source(
        name="times_xwd_times",
        homepage="https://times-xwd-times.livejournal.com/",
        discover=discover_times_xwd_times,
        parse=parse_plain_text_source,
    ),
    "1across": Source(
        name="1across",
        homepage="https://www.1across.org/",
        discover=discover_1across,
        parse=parse_table_source,
    ),
    "natpostcryptic": Source(
        name="natpostcryptic",
        homepage="https://natpostcryptic.blogspot.com/",
        discover=discover_blogspot(
            "natpostcryptic.blogspot.com",
            ["saturday", "cox", "rathvon"],
        ),
        parse=parse_table_source,
    ),
    "thenationcryptic": Source(
        name="thenationcryptic",
        homepage="https://thenationcryptic.blogspot.com/",
        discover=discover_blogspot(
            "thenationcryptic.blogspot.com",
            ["solution", "solutions"],
        ),
        parse=parse_table_source,
    ),
    "thehinducrosswordcorner": Source(
        name="thehinducrosswordcorner",
        homepage="https://thehinducrosswordcorner.blogspot.com/",
        discover=discover_blogspot(
            "thehinducrosswordcorner.blogspot.com",
            ["solution", "solutions", "cryptic"],
        ),
        parse=parse_table_source,
    ),
}
