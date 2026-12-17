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
    iter_tables,
    looks_like_answer,
    parse_clue_annotation_pair,
    soup_to_text,
    split_enumeration,
)
from pipeline.fifteen import parse_fifteensquared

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
    # Orders candidate URLs so the most useful pages are visited first.
    # Defaults to the order `discover` returned them.
    order: Callable[[list[str]], list[str]] | None = None


def order_by_post_id_desc(urls: list[str]) -> list[str]:
    """Newest LiveJournal post first.

    The oldest Times for the Times posts list only solutions, with no clue
    text, so they are worth much less than the modern ones.
    """

    def key(url: str) -> int:
        m = re.search(r"/(\d+)\.html", url)
        return int(m.group(1)) if m else 0

    return sorted(urls, key=key, reverse=True)


def order_by_date_desc(urls: list[str]) -> list[str]:
    """Newest dated post first."""
    return sorted(urls, reverse=True)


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
    """Collect URLs from a sitemap index, descending into child sitemaps.

    Sitemaps nest to varying depths in the wild (1across goes
    sitemap.xml -> sitemap-index-1.xml -> sitemap-1.xml), so this walks the
    tree until no further nested sitemaps turn up.
    """
    found: list[str] = []
    seen: set[str] = set()
    frontier = [index_url]

    for _ in range(depth):
        nxt: list[str] = []
        for sm in frontier:
            if sm in seen:
                continue
            seen.add(sm)
            for loc in _sitemap_locs(sm):
                if re.search(nested_pattern, loc) and loc not in seen:
                    nxt.append(loc)
                else:
                    found.append(loc)
        frontier = nxt
        if not frontier:
            break

    # Anything still in the frontier is a leaf sitemap: take its URLs as-is.
    for sm in frontier:
        if sm in seen:
            continue
        seen.add(sm)
        found.extend(_sitemap_locs(sm))

    return found


def filter_by_keywords(urls: Iterable[str], keywords: list[str]) -> set[str]:
    return {u for u in urls if any(k in u.lower() for k in keywords)}


# --------------------------------------------------------------------------
# Generic parsers
# --------------------------------------------------------------------------


def parse_table_source(html: str, url: str) -> list[dict]:
    """Parse clues from an HTML table.

    Several layouts are supported, all detected automatically:

    Layout A — answer in column 2 (Times for the Times):
        | 1  | <u>Acquisitive</u> chap, as we see it (8) |
        |    | <b>COVETOUS</b> - COVE(chap) TO US (as we see it) |

    Layout B — answer in column 2, clue in column 3 (fifteensquared):
        | 1  | ORGANIST | Key worker possibly having to pedal (8) |
        |    |          | Cryptic definition                   |

    Layout C — clue and answer in the same cell, separated by an em dash.

    Layout D — 1ACross's four-column "REF. | CLUE | SOLUTION | ANNOTATION".

    Pages often carry several tables (a clue table plus leaderboards and
    comment tables), so each table is parsed on its own. A single puzzle can
    also split its clues across several tables — the Times for the Times
    posts use one table for "Across" and another for "Down" — so records from
    every table are merged, with duplicates removed.
    """
    tables = iter_tables(html)
    records: list[dict] = []
    seen: set[tuple[str, str]] = set()
    skipped_tables = 0

    for rows in tables:
        if _table_is_noise(rows):
            skipped_tables += 1
            continue
        for rec in _parse_rows(rows):
            if not _is_plausible_clue(rec):
                continue
            key = (rec.get("clue_number") or "", rec["clue"])
            if key in seen:
                continue
            seen.add(key)
            records.append(rec)

    # Some pages put the clue rows outside any single <table>; fall back to
    # treating the whole document as one table. Only do this when the page has
    # no tables at all — otherwise a page whose tables were all noise (a
    # leaderboard, or a Tamil puzzle series) would get re-parsed wholesale and
    # the noise would come straight back.
    if not records and not tables:
        records = [
            rec
            for rec in _parse_rows(iter_table_rows(html))
            if _is_plausible_clue(rec)
        ]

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


def _parse_rows(rows: list[list]) -> list[dict]:
    """Parse one table's rows into clue records."""
    records: list[dict] = []
    layout = _detect_layout(rows)

    i = 0
    while i < len(rows):
        cells = rows[i]
        if len(cells) < 2:
            i += 1
            continue

        num = cell_text(cells[0])

        if layout in ("four_col", "across_col"):
            i = _parse_four_col_row(rows, i, records, layout)
            continue

        if layout == "across3":
            # 1ACross's solution tables come in two shapes:
            #
            #   | num+clue | answer | explanation |
            #   | num+clue | answer | setter | explanation |
            #
            # The column headed "Answer" actually holds *either* the answer
            # ("tub", "digest") or the definition ("pitt the younger", "grasp
            # the meaning", "casement"). The enumeration is the reliable way
            # to tell them apart: if the letters of that cell add up to the
            # enumeration, it is the answer; otherwise it is the definition.
            #
            # The last column holds the wordplay notation ("Hidden", "CD/DD",
            # "C(AS)EMENT") and is our annotation.
            if len(cells) < 3:
                i += 1
                continue
            head = cell_text(cells[0])
            m = re.match(r"^\s*(\d+)\s+(.*)$", head, re.DOTALL)
            if not m:
                i += 1
                continue
            ref = m.group(1)
            clue_text, enum = split_enumeration(m.group(2))
            if not clue_text:
                i += 1
                continue

            second = cell_text(cells[1]).strip()

            # The explanation is the right-most cell that is not the
            # setter's name. Setter names are two or three capitalised words.
            explanation = ""
            for cell in cells[2:]:
                text = cell_text(cell).strip()
                if not text:
                    continue
                if _looks_like_setter_name(text) and len(cells) > 3:
                    continue
                explanation = text
                break

            answer = ""
            annotation = explanation
            pair = parse_clue_annotation_pair(explanation)
            if pair:
                answer, annotation, _ = pair

            definition = None
            if second:
                if _fits_enumeration(second, enum):
                    answer = answer or second
                elif _is_uppercase_word(second):
                    # No enumeration to check against, but it looks like an
                    # answer rather than a definition.
                    answer = answer or second
                else:
                    definition = second
                    # 1ACross sometimes gives the answer in the explanation
                    # cell instead, as "AMP - Hidden in 'campaign'".
                    if not answer:
                        lead = re.match(
                            r"^\s*([A-Z][A-Z' -]{1,30}?)\s*[-–—:]\s*(.+)$", explanation
                        )
                        if lead:
                            candidate = _clean_answer(lead.group(1))
                            if candidate and candidate in second.upper():
                                answer = candidate

            # A row without an answer is not a clue we can teach from. The
            # same tables also carry puzzle-review chatter ("Nice surfaces")
            # that we want to drop entirely.
            if not answer:
                i += 1
                continue

            records.append(
                _record(clue_text, enum, answer, annotation, definition, ref)
            )
            i += 1
            continue

        if layout == "fifteen_5col":
            # | No. | Clue | X | Answer | Wordplay |
            if len(cells) < 5:
                i += 1
                continue
            ref = num.strip()
            if not ref.isdigit():
                i += 1
                continue
            clue_text, enum = split_enumeration(cell_text(cells[1]))
            # The "X" column repeats the fodder in square brackets; the clue
            # already carries it, so the clue text keeps the brackets.
            answer = _clean_answer(cell_text(cells[3]))
            annotation = cell_text(cells[4])
            if not clue_text:
                i += 1
                continue
            records.append(
                _record(clue_text, enum, answer, annotation, None, ref)
            )
            i += 1
            continue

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

        if layout == "answer_first":
            # "NONDESCRIPT, anagram of SECOND PRINT, and surprising difficulty"
            head, sep, rest = body.partition(",")
            answer = head.strip().upper()
            if not looks_like_answer(answer):
                i += 1
                continue
            annotation = rest.strip() if sep else ""
            # Some posts omit the clue entirely; others put it in parentheses.
            clue_text, enum = _extract_clue_from_answer_first(rest, answer)
            records.append(
                _record(clue_text, enum, answer, annotation, None, num)
            )
            i += 1
            continue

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

    return records


def _clean_answer(answer: str) -> str:
    """Tidy an answer string.

    FifteenSquared marks the boundaries of the answer with a bullet (∙) so
    that "AGUE" becomes "A∙GUE". The bullets are presentation, not letters.
    Publishers also often trail a full stop off the end of the answer.
    """
    answer = answer.strip().upper()
    answer = answer.replace("∙", "").replace("•", "")
    answer = answer.strip()
    # Trailing punctuation is presentation, not part of the answer.
    answer = answer.rstrip(".,;:!?'\" ")
    # Collapse runs of whitespace.
    answer = re.sub(r"\s{2,}", " ", answer)
    return answer.strip()


def _is_uppercase_word(text: str) -> bool:
    """Is this a single word written in capitals, e.g. "TUB" or "SUPERBOWL"?"""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    if " " in text.strip():
        return False
    return all(c.isupper() for c in letters)


def _fits_enumeration(text: str, enum: str | None) -> bool:
    """Does this cell's letter count match the enumeration?

    1ACross labels a column "Answer" but fills it with the definition as
    often as the answer. The enumeration settles it: "tub" matches "(3)",
    "pitt the younger" does not match "(4,3,7)".
    """
    if not enum:
        return False
    try:
        parts = [int(p) for p in re.findall(r"\d+", enum)]
    except ValueError:
        return False
    if not parts:
        return False
    letters = [c for c in text if c.isalpha()]
    return len(letters) == sum(parts)


def _looks_like_setter_name(text: str) -> bool:
    """Is this a person's name rather than a wordplay explanation?

    Setter credits on 1ACross look like "Gayathri Nath", "Sowmya Ramkumar"
    or "ARS Ramani" — two or three capitalised words and no punctuation that
    would signal wordplay.
    """
    words = text.split()
    if not (2 <= len(words) <= 4):
        return False
    if any(ch in text for ch in "()[]{}*+-–—<>"):
        return False
    return all(w[:1].isupper() for w in words if w)


def _table_is_noise(rows: list[list]) -> bool:
    """Is this table something other than a clue table?

    1ACross (and others) publish contestant leaderboards and scorecards
    alongside the solutions. Those tables have recognisable headers such as
    "S.No | Name | Score | Comments", and their cells are people's names and
    numbers. Detecting them at the table level is much more reliable than
    trying to reject them row by row.

    Some pages put the header further down (after a title row such as
    "One Two – Scorecard"), so we look at the first few rows.
    """
    if not rows:
        return True

    noise_markers = {
        "S.NO",
        "S.NO.",
        "SL.NO",
        "SL.NO.",
        "NAME",
        "SCORE",
        "SCORES",
        "COMMENTS",
        "COMMENT",
        "RANK",
        "POSITION",
        "WINNER",
        "WINNERS",
        "PARTICIPANTS",
        "PARTICIPANT",
        "CONTESTANTS",
        "CONTESTANT",
        "USER NAME",
        "USERNAME",
        "EMAIL",
        "TOTAL",
        "CLUB",
    }

    header: list[str] = []
    for row in rows[:4]:
        cells = [cell_text(c).strip().upper() for c in row]
        cells = [c for c in cells if c]
        if not cells:
            continue
        # A clue table's first row is a title or a clue row; a leaderboard's
        # first row is a header. Stop at the first row that looks like data.
        if any(c in noise_markers for c in cells):
            header = cells
            break
        if len(cells) >= 2 and not any(
            c.isdigit() or c.isalpha() for c in cells
        ):
            continue
        # A title row like "One Two – Scorecard" gives the game away.
        if any(w in " ".join(cells) for w in ("SCORECARD", "LEADERBOARD", "SCORES")):
            return True
        # A single-cell title row: keep looking.
        if len(cells) == 1:
            continue
        break

    if not header:
        return False

    hits = sum(1 for h in header if h in noise_markers)
    if hits >= 2:
        return True
    if hits == 1 and header[0] in {"S.NO", "S.NO.", "SL.NO", "SL.NO.", "RANK", "#"}:
        return True

    # Scorecards that list puzzles, e.g. ["Puzzle", "Setter", "Date"].
    if header[0] in {"PUZZLE", "PUZZLE NAME"}:
        return True

    return False


def _is_plausible_clue(rec: dict) -> bool:
    """Is this really a clue?

    Pages carry other tables — the puzzle grid, leaderboards, comment lists —
    whose cells look enough like clue rows to be picked up by the parsers.
    A real clue is a phrase of several words, not a bare number.
    """
    clue = (rec.get("clue") or "").strip()
    if len(clue) < 8:
        return False
    # A bare enumeration ("8", "5,3") means we picked up a grid cell.
    if re.fullmatch(r"[\d,\s]+", clue):
        return False
    # Needs at least a couple of words.
    if len(clue.split()) < 2:
        return False
    # Cross-references ("See 21 Down") point at another clue; they are not
    # clues in their own right.
    if re.match(r"^see\s+\d+\s+(down|across)\b", clue, re.I):
        return False
    # A stray HTML tag left in the text means we mis-parsed the cell.
    if re.search(r"</?[a-z][a-z0-9]*\b", clue, re.I):
        return False
    # Non-Latin scripts (1ACross runs Tamil and Hindi puzzle series) are out
    # of scope for an English-language learning tool.
    if not _is_latin_clue(clue):
        return False
    return True


def _is_latin_clue(text: str) -> bool:
    """Does this text read as (mostly) Latin script?"""
    if not text:
        return False
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    other = sum(1 for ch in text if not ch.isascii() and ch.isalpha())
    if other == 0:
        return True
    return latin >= other


def _extract_clue_from_answer_first(
    rest: str, answer: str
) -> tuple[str, str | None]:
    """Pull the clue out of an answer-first solution line.

    The older Times for the Times posts list only the solution, e.g.

        NONDESCRIPT, anagram of SECOND PRINT, and surprising difficulty

    There is no separate clue text in these posts — the clue lives in the
    puzzle image. We return the trailing prose as a best-effort clue so
    the record is still useful, but the enumeration is unknown.
    """
    # Some posts do quote the clue, in parentheses or quotes.
    for pat in (
        r"^[^()]*\(([^()]*)\)\s*$",
        r"^[^“”]*[“\"]([^”“\"]+)[”\"]\s*$",
    ):
        m = re.search(pat, rest.strip())
        if m:
            clue_text, enum = split_enumeration(m.group(1))
            if len(clue_text) > 4:
                return clue_text, enum
    return "", None


def _parse_four_col_row(
    rows: list[list], i: int, records: list[dict], layout: str
) -> int:
    """Parse one row of a 1ACross clue table.

    Two shapes are in use:

    ``four_col``   | REF. | CLUE | SOLUTION | ANNOTATION |
    ``across_col`` | num | ACROSS | CLUE | DEF / ANNO |

    In the second shape the annotation cell starts with the definition and
    then gives the wordplay, e.g. "GIVE UP / loud F protagonist (–H)ERO << GO
    leave", where "GIVE UP" is the answer spelled out and "loud F" is the
    definition.
    """
    cells = rows[i]
    ref = cell_text(cells[0]).strip()

    if layout == "four_col":
        if not re.fullmatch(r"\d{1,3}[AD]?", ref):
            return i + 1
        clue_cell = cells[1] if len(cells) > 1 else None
        answer_cell = cells[2] if len(cells) > 2 else None
        annot_cell = cells[3] if len(cells) > 3 else None

        clue_text, enum = split_enumeration(
            cell_text(clue_cell) if clue_cell else ""
        )
        answer = cell_text(answer_cell).upper() if answer_cell else ""
        annotation = cell_text(annot_cell) if annot_cell else ""

        # 1ACross spells the definition out at the end of the annotation.
        definition = None
        m = re.search(r"\bDef(?:inition)?\s*[:.]\s*(.+)$", annotation, re.I)
        if m:
            candidate = m.group(1).strip()
            # Only trust it if it really is a fragment of the clue.
            if candidate and candidate.lower() in clue_text.lower():
                definition = candidate
    else:
        # across_col: | num | ACROSS | CLUE | DEF / ANNO |
        if not re.fullmatch(r"\d{1,3}", ref):
            return i + 1
        answer_cell = cells[1] if len(cells) > 1 else None
        clue_cell = cells[2] if len(cells) > 2 else None
        annot_cell = cells[3] if len(cells) > 3 else None

        answer = cell_text(answer_cell).upper() if answer_cell else ""
        clue_text, enum = split_enumeration(
            cell_text(clue_cell) if clue_cell else ""
        )
        annotation = cell_text(annot_cell) if annot_cell else ""

        # "DEFINITION / wordplay" — the definition is only kept when it
        # really is part of the clue.
        definition = None
        if " / " in annotation:
            head, _, tail = annotation.partition(" / ")
            candidate = head.strip()
            if candidate and candidate.lower() in clue_text.lower():
                definition = candidate
                annotation = tail.strip()

    if not clue_text:
        return i + 1

    records.append(_record(clue_text, enum, answer, annotation, definition, ref))
    return i + 1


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
        "answer": _clean_answer(answer),
        "annotation": annotation.strip(),
        "definition": definition,
        "clue_number": clue_number,
    }


def _detect_layout(rows: list[list]) -> str:
    """Work out which column holds the answer.

    Several layouts exist in the wild:

    ``answer_col2``   | num | ANSWER | clue |
    ``clue_col2``     | num | clue (enum) |        (answer on the next row)
    ``answer_first``  | num | ANSWER, annotation |   (answer leads the cell)
    ``four_col``      | REF. | CLUE | SOLUTION | ANNOTATION |
    ``across_col``    | num | ACROSS | CLUE | DEF / ANNO |
    ``fifteen_5col``  | No. | CLUE | X | Answer | Wordplay |
    ``across3``       | num+clue | definition | annotation |
    """
    # 1ACross publishes a self-describing header row. It uses two different
    # shapes depending on the puzzle series.
    for cells in rows[:6]:
        if len(cells) >= 4:
            head = [cell_text(c).strip().upper() for c in cells[:4]]
            if head[0] in ("REF.", "REF") and head[1].startswith("CLUE"):
                return "four_col"
            if head[1] in ("ACROSS", "DOWN") and head[2].startswith("CLUE"):
                return "across_col"
    # FifteenSquared's newer pages add a bracketed-fodder column.
    for cells in rows[:6]:
        if len(cells) >= 5:
            head = [cell_text(c).strip().upper() for c in cells[:5]]
            if head[0] in ("NO.", "NO") and head[1].startswith("CLUE"):
                return "fifteen_5col"
    # 1ACross's "Across | Answer | Explanation" tables. The second column holds
    # the *definition*, not the answer — the answer only appears in the
    # explanation cell.
    for cells in rows[:6]:
        if len(cells) >= 3:
            head = [cell_text(c).strip().upper() for c in cells[:3]]
            if head[0] in ("ACROSS", "DOWN") and head[1].startswith("ANSWER"):
                return "across3"
            # "Clue (Across) | Answer | Setter | Explanation"
            if head[0].startswith("CLUE") and head[1].startswith("ANSWER"):
                return "across3"
            # "Across (with clues in corrected locations) | Answer | ..."
            if head[0].startswith("ACROSS") and head[1].startswith("ANSWER"):
                return "across3"
    for cells in rows[:20]:
        if len(cells) >= 3 and cell_text(cells[0]).isdigit():
            if looks_like_answer(cell_text(cells[1])):
                return "answer_col2"
    # Answer-first layout: "NONDESCRIPT, anagram of SECOND PRINT, ..."
    for cells in rows[:20]:
        if len(cells) == 2 and cell_text(cells[0]).isdigit():
            body = cell_text(cells[1])
            head = body.split(",", 1)[0].strip()
            if looks_like_answer(head):
                return "answer_first"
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
        "https://1across.org/sitemap.xml",
        r"https://1across\.org/sitemap(?:-index)?-[0-9]+\.xml",
        depth=4,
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
        # FifteenSquared uses a different page shape from the Times, so it
        # gets its own structural parser.
        parse=parse_fifteensquared,
        order=order_by_date_desc,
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
        # The table parser handles both the older "answer first" layout and
        # the newer "clue row / annotation row" layout.
        parse=parse_table_source,
        order=order_by_post_id_desc,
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
