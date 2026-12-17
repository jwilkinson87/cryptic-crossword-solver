"""Dedicated parser for fifteensquared.net puzzle pages.

FifteenSquared publishes several different page shapes, and the shape changes
over time (newer templates added an "omissions" feature, some puzzles are
written up as plain paragraphs rather than tables, and different sites
carry different column orders).  Rather than trying to describe every
variation as a rigid layout, this module reads the *structure* of each
row:

    a row whose first cell is a clue number starts a new clue;
    a row whose first cell is empty continues the previous clue,
    either as the wordplay annotation or as extra detail.

That single rule covers every table shape we have seen:

    | 1  | ENDORPHIN | Dotty phoned in ringing right personal number |
    |    | R (=right) in *(PHONED IN); "dotty" is anagram...        |

    | 1a | EPEE | Weep seeing this weapon being clutched (4) | S  |
    |    | We EP [ S ] EE ing has the answer inside (beep)      |

    | 1  | KITCHEN | Urge in Livingstone to make room? (7) An envelope... |

and the paragraph layout:

    <p>1 <span ...>Nothing in America bad? Antifa in retreat (4)</span>
       <br /><strong>NADA</strong><br />Hidden reversal ... </p>
"""

import re

from pipeline.htmlparse import (
    clean_text,
    iter_tables,
    soup_to_text,
    split_enumeration,
)

# A clue number cell looks like "1", "12a", "10/23", "3d".
_NUM_RE = re.compile(r"^(\d+)([a-z]?)(?:\s*/\s*(\d+))?$", re.I)
_REF_RE = re.compile(r"^(\d+[a-z]?(?:\s*/\s*\d+)?)$", re.I)

# "ANSWER — wordplay" or "ANSWER - wordplay" (em dash or hyphen).
#
# A plain hyphen is ambiguous: "SECOND-RATE" is a single hyphenated answer,
# whereas "SECOND - instant" separates an answer from its wordplay. We only
# treat the hyphen as a separator when what follows looks like prose rather
# than more capitals; em and en dashes are always separators.
_ANSWER_ANN_RE = re.compile(
    r"^\s*([A-Z][A-Z0-9'’\- ]{1,30}?)\s*(?:—|–| - )\s*(.+)$", re.DOTALL
)
# A hyphen *inside* an all-capitals answer, e.g. "SECOND-RATE".
_HYPHENATED_ANSWER_RE = re.compile(r"^[A-Z][A-Z0-9'’]*(?:-[A-Z0-9'’]+)+$")

# Words that start an annotation rather than being part of it.
_ANNOTATION_LEAD = re.compile(
    r"^(?:an?|the)\b|^[A-Z][a-z]+\b|^\d|^[«“\"']"
)

# Cross-references to another clue ("See 32 across") carry no wordplay.
_CROSS_REF_RE = re.compile(r"^see\s+\d+\s*(?:across|down)\b", re.IGNORECASE)

# Headers/boilerplate that mark a table as "not clues".
_NON_CLUE_HEADERS = {
    "clue",
    "omission",
    "album / era",
    "letter",
    "thematic",
    "original clue amended clue after omiss",
    "grid entry",
    "base",
    "decimal value",
    "no",
    "detail",
    "n",
    "q",
    "answer",
    "across",
    "down",
    "week",
    "across (with clues in corrected locations)",
    "#",
    "s.no",
    "s.no.",
    "name",
    "score",
    "comments",
}


def _cells_text(rows: list[list]) -> list[list[str]]:
    """Flatten a table into a list of rows of plain strings."""
    from pipeline.htmlparse import cell_text

    return [[cell_text(c) for c in row] for row in rows]


def _is_number_cell(text: str) -> bool:
    return bool(_NUM_RE.match(text.strip()))


def _ref_of(text: str) -> str:
    return text.strip()


def _split_answer_annotation(text: str) -> tuple[str, str]:
    """Split "ANSWER — wordplay" into its two halves."""
    text = text.strip()
    # "SECOND-RATE" is one hyphenated answer, not an answer plus wordplay.
    if _HYPHENATED_ANSWER_RE.match(text):
        return "", text
    m = _ANSWER_ANN_RE.match(text)
    if not m:
        return "", text
    answer = m.group(1).strip()
    rest = m.group(2).strip()
    # The answer half must really look like an answer: mostly capitals.
    letters = [c for c in answer if c.isalpha()]
    if not letters or sum(1 for c in letters if c.isupper()) < len(letters) * 0.7:
        return "", text
    return answer, rest


def _looks_like_annotation(text: str) -> bool:
    """Is this text wordplay rather than a clue or a bare answer?

    Clues usually contain spaces between ordinary words and end with an
    enumeration or a question mark; annotations are usually a run of
    capitals with bracketed glosses.  A bare answer is a single
    all-capitals token and is *not* an annotation.
    """
    text = text.strip()
    if not text:
        return False
    if re.search(r"\(\d+(?:,\d+)*\)\s*\??$", text):
        return False
    if _is_bare_answer(text):
        return False
    caps = [c for c in text if c.isalpha()]
    if caps and sum(1 for c in caps if c.isupper()) / len(caps) > 0.6:
        return True
    if re.search(r"[\[\(][^\]\)]+[\]\)]", text) and re.search(r"[A-Z]{2,}", text):
        return True
    return False


def _is_bare_answer(text: str) -> bool:
    """Is this just the answer, with no wordplay attached?

    Answers are sometimes two words ("IGGY POP"), sometimes hyphenated
    ("RED-CARD"), sometimes contain digits.
    """
    text = text.strip()
    if not text or len(text) > 30:
        return False
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 '\-\.]*", text):
        return False
    words = [w for w in re.split(r"[\s\-]+", text) if w]
    if not words or len(words) > 3:
        return False
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if c.isupper()) / len(letters) > 0.9


def _parse_fifteen_rows(rows: list[list]) -> list[dict]:
    """Parse a single table using the structural rules described above."""
    grid = _cells_text(rows)
    records: list[dict] = []
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if current and current.get("clue"):
            records.append(current)
        current = None

    for cells in grid:
        if not cells:
            continue
        first = cells[0].strip()
        rest = [c for c in cells[1:]]

        if not first:
            # Continuation row: "ANSWER — wordplay" or a bare annotation.
            if current is None:
                continue
            _absorb_continuation(current, rest)
            continue

        if not _is_number_cell(first):
            # Some layouts put the explanation in the first column of the
            # following row, so the row does not start with a number but
            # still continues the previous clue.
            if current is not None and _is_number_cell(first) is False:
                if _looks_like_annotation(first) or _split_answer_annotation(first)[0]:
                    _absorb_continuation(current, [first] + rest)
                    continue
            # A section header such as "Across" / "Down".
            continue

        flush()
        current = _row_to_record(first, rest)

    flush()
    return records


def _absorb_continuation(current: dict, values: list[str]) -> None:
    """Fold a continuation row into the clue record it belongs to."""
    for value in values:
        value = value.strip()
        if not value:
            continue
        cand_answer, cand_ann = _split_answer_annotation(value)
        if cand_answer:
            current["answer"] = current["answer"] or cand_answer
            current["annotation"] = current["annotation"] or cand_ann
            continue
        if not current["annotation"]:
            current["annotation"] = value
        elif current["annotation"] != value:
            current["annotation"] = current["annotation"] + " " + value


def _row_to_record(ref: str, rest: list[str]) -> dict:
    """Turn one clue row into a record."""
    rec: dict = {
        "clue": "",
        "enumeration": None,
        "answer": "",
        "annotation": "",
        "definition": None,
        "clue_number": _ref_of(ref),
    }

    # Phase 1 — sort the cells into buckets. We cannot decide which cell
    # holds the answer until we know the enumeration, because some layouts
    # (e.g. "Enigmatic Variations") put an all-capitals *fodder* word in an
    # earlier cell than the real answer.
    answer_candidates: list[str] = []
    annotation_candidates: list[str] = []
    prose_cells: list[str] = []

    for value in rest:
        value = value.strip()
        if not value:
            continue
        # "ANSWER — wordplay" in a single cell.
        cand_answer, cand_ann = _split_answer_annotation(value)
        if cand_answer:
            answer_candidates.append(cand_answer)
            if cand_ann:
                annotation_candidates.append(cand_ann)
            continue
        # A bare all-capitals token could be the answer.
        if _is_bare_answer(value):
            answer_candidates.append(value)
            continue
        if _looks_like_annotation(value):
            annotation_candidates.append(value)
            continue
        prose_cells.append(value)

    # The clue is the cell carrying an enumeration, otherwise the longest
    # piece of prose.
    clue = ""
    for value in prose_cells:
        if re.search(r"\(\d+(?:\s*,\s*\d+)*\)", value):
            clue = value
            break
    if not clue and prose_cells:
        clue = max(prose_cells, key=len)

    if not clue:
        return rec

    # The clue cell sometimes ends with the enumeration *and* the answer:
    #   "Perhaps mischievous error in Harry Potter book? (8,7) SPELLING"
    # Peel the answer off the tail first, then split the enumeration.
    tail_answer = ""
    m = re.search(
        r"^(.*?\(\d+(?:,\d+)*\)\??)\s+([A-Z][A-Z0-9'\-]{1,30})\s*$",
        clue,
    )
    if m:
        clue = m.group(1)
        tail_answer = m.group(2)

    body, enum = split_enumeration(clue)
    rec["clue"] = body.strip()
    rec["enumeration"] = enum

    # Phase 2 — pick the answer. The enumeration tells us how many letters
    # the answer has, so when several cells look like answers we choose the
    # one that fits. This distinguishes the real answer from an all-capitals
    # fodder word that sits in an earlier column.
    answer = ""
    if enum:
        wanted = sum(int(n) for n in re.findall(r"\d+", enum))
        for candidate in answer_candidates:
            letters = [c for c in candidate if c.isalpha()]
            if len(letters) == wanted:
                answer = candidate
                break
    if not answer and answer_candidates:
        answer = answer_candidates[0]

    annotation = annotation_candidates[0] if annotation_candidates else ""

    # Some layouts append the answer to the end of the clue cell:
    #   "Dotty phoned in ringing right personal number ENDORPHIN"
    # and some put the answer in a trailing cell we did not classify.
    if not answer and tail_answer:
        answer = tail_answer
    if not answer:
        # Last resort: the clue cell may end with the answer itself.
        m = re.search(
            r"\s+([A-Z][A-Z0-9'\-]{1,30})$", rec["clue"].rstrip()
        )
        if m:
            answer = m.group(1)
            rec["clue"] = rec["clue"].rstrip()[: m.start()].strip()
            # Re-split: the enumeration may have followed the answer.
            body2, enum2 = split_enumeration(rec["clue"])
            if enum2:
                rec["clue"] = body2.strip()
                rec["enumeration"] = enum2

    rec["answer"] = answer.strip().upper()
    rec["annotation"] = annotation.strip()

    # Some annotations begin with the answer but run straight into the
    # wordplay without a dash:
    #   "YES WE HAVE NO BANANAS *(YES WE HAVE NO); ..."  -> YES WE HAVE NO BANANAS
    # The enumeration tells us how long the answer is, so we can peel it off.
    if not rec["answer"] and rec["annotation"]:
        peeled = _peel_leading_answer(rec["annotation"], rec["enumeration"])
        if peeled:
            rec["answer"], rec["annotation"] = peeled

    return rec


def _peel_leading_answer(
    annotation: str, enumeration: str | None
) -> tuple[str, str] | None:
    """Pull a leading all-capitals answer off an annotation.

    Returns (answer, remaining annotation) or None when the annotation does
    not start with something that looks like an answer.
    """
    if not enumeration:
        return None
    wanted = sum(int(n) for n in re.findall(r"\d+", enumeration))
    if wanted < 2:
        return None

    # Take the longest run of capitals (plus spaces and hyphens) at the very
    # start of the annotation, then try successively shorter prefixes of it
    # until the letter count matches the enumeration.
    m = re.match(r"^[A-Z0-9][A-Z0-9 ’'\-]{0,80}", annotation)
    if not m:
        return None
    run = m.group(0)

    words = run.split(" ")
    for count in range(len(words), 0, -1):
        candidate = " ".join(words[:count]).strip()
        letters = [c for c in candidate if c.isalpha()]
        if len(letters) != wanted:
            continue
        if not letters:
            continue
        if sum(1 for c in letters if c.isupper()) / len(letters) < 0.95:
            continue
        consumed = len(candidate)
        rest = annotation[consumed:].lstrip(" —–-:.,")
        return candidate.upper(), rest
    return None


def looks_like_answer(text: str) -> bool:
    """Is this token plausibly a grid answer?"""
    text = text.strip()
    if not text:
        return False
    if len(text) > 40:
        return False
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 '\-\.]*", text):
        return False
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    upper_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
    return upper_ratio > 0.7


def parse_fifteensquared(html: str, url: str = "") -> list[dict]:
    """Parse a fifteensquared.net page into clue records."""
    records: list[dict] = []
    seen: set[tuple[str, str]] = set()

    for rows in iter_tables(html):
        grid = _cells_text(rows)
        if not grid:
            continue
        if _is_noise_table(grid):
            continue
        for rec in _parse_fifteen_rows(rows):
            if not rec["clue"] or len(rec["clue"]) < 8:
                continue
            if not _is_latin(rec["clue"]):
                continue
            # Cross-references ("See 32 across") point elsewhere and carry no
            # wordplay of their own.
            if _CROSS_REF_RE.match(rec["clue"].strip()):
                continue
            # A clue we cannot pair with an answer cannot be taught from.
            if not rec["answer"]:
                continue
            key = (rec["clue_number"], rec["clue"])
            if key in seen:
                continue
            seen.add(key)
            records.append(rec)

    if not records:
        records = _parse_paragraphs(html)

    # Attach underlined definitions where we can find them.
    _attach_definitions(html, records)
    return records


def _is_latin(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    ascii_alpha = sum(1 for c in letters if c.isascii())
    return ascii_alpha >= len(letters) / 2


def _is_noise_table(grid: list[list[str]]) -> bool:
    """Reject puzzle grids, leaderboards, omissions tables and similar."""
    if not grid:
        return True
    # Look at the first few rows for a header.
    for cells in grid[:4]:
        head = [c.strip().upper() for c in cells]
        if not head or not any(head):
            continue
        if len(head) >= 2 and all(h in _NON_CLUE_HEADERS for h in head if h):
            return True
        if len(head) >= 2 and head[0] in ("M", "T", "W", "F", "S"):
            return True
        if len(head) == 1 and head[0] in ("ACROSS", "DOWN", "THEMATIC"):
            # A lone section header is fine, but a lone *day letter* row is
            # part of the grid.
            if head[0] in ("M",):
                return True
        if len(head) >= 3 and head[0] == "" and head[1] in ("1", "2", "3"):
            return True
    return False


_PARA_RE = re.compile(
    r"<p[^>]*>\s*(\d+[a-z]?)\s*(.*?)</p>", re.IGNORECASE | re.DOTALL
)
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_STRONG_RE = re.compile(r"<strong[^>]*>(.*?)</strong>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def _parse_paragraphs(html: str) -> list[dict]:
    """Parse the paragraph layout used by some newer puzzles.

        <p>1<span style="color: #0000ff"> <span style="underline">Perhaps
           mischievous error</span> in Harry Potter book? (8,7)</span><br />
           <strong>SPELLING MISTAKE</strong><br />
           Cryptic definition, with a play on 'spelling' ...</p>

    The clue is the first segment, the answer the next, and everything
    after that is the wordplay.
    """
    records: list[dict] = []
    for m in _PARA_RE.finditer(html):
        ref = m.group(1)
        blob = m.group(2)

        # Split the paragraph into its <br />-separated segments first.
        raw_segments = _BR_RE.split(blob)
        segments = [
            clean_text(_TAG_RE.sub(" ", seg))
            for seg in raw_segments
        ]
        segments = [s for s in segments if s]

        if not segments:
            continue
        clue_part = segments[0]
        rest = segments[1:]

        # The answer is the first segment after the clue; setters mark it
        # up with <strong>, so use that when it is present.
        answer = ""
        annotation = ""
        if raw_segments:
            first_after = raw_segments[1] if len(raw_segments) > 1 else ""
            sm = _STRONG_RE.search(first_after)
            if sm:
                answer = clean_text(_TAG_RE.sub(" ", sm.group(1))).strip()

        for seg in rest:
            if answer and seg.strip() == answer:
                continue
            if not annotation:
                annotation = seg.strip()
            else:
                annotation = annotation + " " + seg.strip()

        if not answer:
            for seg in rest:
                if looks_like_answer(seg) and len(seg) <= 30:
                    answer = seg
                    break

        body, enum = split_enumeration(clue_part)
        if not body or len(body) < 8:
            continue
        if _CROSS_REF_RE.match(body.strip()):
            continue
        if not answer:
            continue
        records.append(
            {
                "clue": body.strip(),
                "enumeration": enum,
                "answer": answer.strip().upper(),
                "annotation": annotation.strip(),
                "definition": None,
                "clue_number": ref,
            }
        )
    return records


def _attach_definitions(html: str, records: list[dict]) -> None:
    """Attach definitions that the setter underlined inside the clue."""
    from pipeline.htmlparse import find_underlined_definitions

    try:
        all_defs = find_underlined_definitions(soup_to_text(html))
    except Exception:
        return
    if not all_defs:
        return
    # Match each definition to the clue that contains it.
    by_text = {d.lower(): d for d in all_defs if d}
    for rec in records:
        if rec.get("definition"):
            continue
        clue = rec["clue"]
        best = None
        for low, original in by_text.items():
            if low and low in clue.lower():
                if best is None or len(low) > len(best[0]):
                    best = (low, original)
        if best:
            rec["definition"] = best[1]
