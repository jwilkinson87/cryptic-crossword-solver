"""
Shared HTML parsing helpers for extracting (clue, answer, annotation, definition).

Several source blogs publish clues in an HTML table where clue rows and
annotation rows alternate:

    | 1  | <u>Acquisitive</u> chap, as we see it (8) |
    |    | <b>COVETOUS</b> - COVE(chap) TO US (as we see it) |

The `<u>` (underline) tag marks the definition, which is how the original
dataset identified definitions too.

The parsing logic is adapted from the `cryptics` library by eigenfoo
(https://github.com/eigenfoo/cryptics), which is MIT licensed. The dataset
itself is ODbL 1.0. See ATTRIBUTION.md at the repo root.
"""

from __future__ import annotations

import html as html_mod
import re

import bs4

# A trailing enumeration, e.g. "(8)" or "(5,2,3,4)"
_ENUM_RE = re.compile(r"\s*\((?P<enum>[0-9][0-9,\- ]*)\)\s*$")

# Answer text: uppercase letters, spaces, digits, hyphens, apostrophes
_ANSWER_RE = re.compile(r"^[A-Z][A-Z0-9 '\-&/,.()]{1,60}$")

# A trailing enumeration, e.g. "(8)" or "(5,2,3,4)"
_ENUM_ANY_RE = re.compile(r"\((?P<enum>[0-9][0-9,\- ]*)\)\s*$")

# Separator between the answer and the annotation, in plain text
_ANSWER_ANN_SEP = re.compile(r"\s+[-–—]\s+")


def clean_text(s: str) -> str:
    """Collapse whitespace and strip."""
    s = html_mod.unescape(s)
    s = s.replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


def split_enumeration(clue: str) -> tuple[str, str | None]:
    """Split a trailing enumeration off a clue. Returns (clue, enumeration)."""
    m = _ENUM_RE.search(clue)
    if not m:
        return clean_text(clue), None
    return clean_text(clue[: m.start()]), clean_text(m.group("enum"))


def looks_like_answer(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 40:
        return False
    if not _ANSWER_RE.match(t):
        return False
    # Reject things that are clearly sentences.
    return t == t.upper()


def find_underlined_definitions(soup: bs4.BeautifulSoup) -> list[str]:
    """Collect text inside <u> tags — the blogs use these to mark definitions."""
    out = []
    for tag in soup.find_all("u"):
        txt = clean_text(tag.get_text(" "))
        if txt:
            out.append(txt)
    return out


def align_definitions(
    clues: list[str], raw_definitions: list[str]
) -> list[str | None]:
    """Map underline-marked definitions onto clues.

    A definition is only assigned when its text actually appears inside the
    clue — the blogs also underline things in author notes, and a positional
    guess would attach those to the wrong clue.
    """
    result: list[str | None] = []
    remaining = list(raw_definitions)
    for clue in clues:
        low_clue = clue.lower()
        found = None
        for d in remaining:
            if d.lower() in low_clue:
                found = d
                break
        if found is not None:
            remaining.remove(found)
        result.append(found)
    return result


def parse_clue_annotation_pair(text: str) -> tuple[str, str, str | None] | None:
    """Split "<ANSWER> - <annotation>" into (answer, annotation, definition).

    Returns None when the text does not look like an answer/annotation pair.
    """
    parts = _ANSWER_ANN_SEP.split(text, maxsplit=1)
    if len(parts) != 2:
        return None
    answer, annotation = parts[0].strip(), parts[1].strip()
    if not looks_like_answer(answer) or not annotation:
        return None
    # Drop trailing editorial notes like "Edit: ..." from the annotation.
    annotation = re.split(r"\s+Edit:", annotation)[0].strip()
    return answer, annotation, None


def soup_to_text(html: str) -> bs4.BeautifulSoup:
    soup = bs4.BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup


def iter_table_rows(html: str) -> list[list[bs4.Tag]]:
    """Return all table rows in the document, as lists of <td> cells."""
    soup = soup_to_text(html)
    rows: list[list[bs4.Tag]] = []
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if cells:
            rows.append(cells)
    return rows


def cell_text(cell: bs4.Tag) -> str:
    return clean_text(cell.get_text(" "))


def cell_is_underlined(cell: bs4.Tag) -> str | None:
    """Return the underlined (definition) text inside a cell, if any."""
    parts = [clean_text(u.get_text(" ")) for u in cell.find_all("u")]
    parts = [p for p in parts if p]
    return " ".join(parts) if parts else None


def cell_has_bold(cell: bs4.Tag) -> bool:
    return cell.find("b") is not None or cell.find("strong") is not None
