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


# Prose definitions that setters append to their explanation, e.g.
#   "... an endorphin is an opiate protein with pain-relieving qualities"
#   "... hence "personal number""
#   "... heats are rounds in a competition"
#   "... a panga is a broad, heavy African knife"
#
# The most reliable signal is a trailing clause that names the answer in
# lower case and then defines it. Setter style varies, so we try several
# shapes and score them.

# "X is/are ..." where X is the answer (case-insensitive) or a generic noun.
# Anchored to the start of a clause so we don't match wordplay fragments
# like 'side in cricket)" means letters "on" are dropped'.
_SUBJECT_IS = re.compile(
    r"^\s*(?:(?P<art>an?|the)\s+)?"
    r"(?P<head>[A-Za-z][A-Za-z'’-]{0,28})\s+(?:is|are)\s+(?P<def>.+)$",
    re.IGNORECASE,
)

# "hence "definition"" / 'so "definition"'
_HENCE_QUOTED = re.compile(
    r"\b(?:hence|so|thus|therefore)\s+[\"“”'](?P<def>[^\"“”']{3,90}?)[\"“”']",
    re.IGNORECASE,
)

# "definition, i.e. ..." / "definition, meaning ..."
_I_E = re.compile(r"\bi\.?e\.?\s+(?P<def>[^.;,]{3,90})", re.IGNORECASE)

# ... but "i.e." inside a gloss like "(=on, i.e. side in cricket)" is not a
# definition, so only trust it when it appears near the end of the text and
# is not inside brackets.
_I_E_CONTEXT = re.compile(r"i\.?e\.?", re.IGNORECASE)

# Words that suggest the clause is wordplay commentary, not a definition.
_NOT_A_DEF = re.compile(
    r"\b(?:indicator|anagram|hidden|revers|crypsin|cryptic|abbrev|"
    r"anagramm|wordplay|fodder|container|inclusion|deletion|insertion|"
    r"homophone|synonym|double def|cross[- ]?definition)\b",
    re.IGNORECASE,
)

# The subject of the "X is ..." clause is often the answer in lower case.
_ANSWER_SUBJECT = re.compile(r"^(?P<subj>.+?)\s+(?:is|are)\s+", re.IGNORECASE)


def _split_clauses(text: str) -> list[str]:
    """Split prose into clauses on ; and . but ignoring brackets and quotes."""
    out: list[str] = []
    depth = 0
    in_quote = False
    buf: list[str] = []
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch in "\"'“”":
            in_quote = not in_quote
        if ch in ";" and depth == 0:
            out.append("".join(buf))
            buf = []
            continue
        if ch == "." and depth == 0 and not in_quote:
            # Keep decimals/abbreviations together.
            out.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    if buf:
        out.append("".join(buf))
    return [c for c in out if c.strip()]


def _looks_like_definition(text: str) -> bool:
    """Cheap sanity filter on a candidate definition phrase."""
    t = text.strip()
    if len(t) < 4 or len(t) > 120:
        return False
    if _NOT_A_DEF.search(t):
        return False
    # Definitions are prose; reject fragments that are mostly wordplay marks.
    if t.count("(") + t.count(")") + t.count("*") + t.count("[") > 2:
        return False
    # A definition should be a noun phrase, not a sentence with a predicate.
    if ";" in t:
        return False
    return True


def extract_prose_definition(annotation: str, answer: str | None = None) -> str | None:
    """Pull a definition out of the setter's prose explanation.

    Many setters end their explanation with the definition in plain English
    rather than underlining it in the clue. This looks for the common shapes
    and returns None when nothing convincing turns up.
    """
    if not annotation:
        return None
    text = clean_text(annotation)
    if not text:
        return None

    answer_key = clean_text(answer).rstrip(".").upper() if answer else None

    # "hence "definition"" is the most explicit signal, so try it first.
    for m in _HENCE_QUOTED.finditer(text):
        cand = clean_text(m.group("def")).strip(" .;:,-")
        if _looks_like_definition(cand):
            return cand[0].upper() + cand[1:]

    # Otherwise look at the trailing clause: "...; an endorphin is an opiate
    # protein" / "... heats are rounds in a competition".
    # Prefer the LAST such clause, which is where setters put the definition.
    clauses = _split_clauses(text)
    best: str | None = None
    for clause in clauses:
        m = _SUBJECT_IS.match(clause)
        if not m:
            continue
        head = clean_text(m.group("head")).strip(" .;:,")
        definition = clean_text(m.group("def")).strip(" .;:,")
        if not _looks_like_definition(definition):
            continue
        # Score: naming the answer exactly is strong evidence.
        score = 0
        if answer_key and head.upper() == answer_key:
            score += 10
        elif answer_key and answer_key in head.upper():
            score += 5
        elif head.lower() in ("a", "an", "the", "it", "this"):
            score += 1
        if score == 0:
            continue
        if score >= 5:
            return definition[0].upper() + definition[1:]
        if best is None:
            best = definition[0].upper() + definition[1:]
    if best:
        return best

    # Last resort: "..., i.e. <definition>". Only when "i.e." is outside any
    # bracket or quote and close to the end, otherwise it is a gloss inside
    # the wordplay (e.g. "(=on, i.e. side in cricket)").
    for m in _I_E.finditer(text):
        prefix = text[: m.start()]
        if prefix.count("(") > prefix.count(")"):
            continue
        if prefix.count('"') % 2 or prefix.count("“") % 2:
            continue
        if len(text) - m.end() > 40:
            continue
        cand = clean_text(m.group("def")).strip(" .;:,-")
        # A bare single word is usually a gloss, not a definition.
        if " " not in cand:
            continue
        # If the setter goes on to talk about indicators, this was a gloss.
        tail = text[m.end() : m.end() + 60]
        if re.search(
            r"\b(?:is|are)\s+(?:an?\s+)?(?:indicator|anagram|hidden|reversal|"
            r"deletion|insertion|container|homophone)\b",
            tail,
            re.IGNORECASE,
        ):
            continue
        if _looks_like_definition(cand):
            return cand[0].upper() + cand[1:]

    return None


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


def iter_tables(html: str) -> list[list[list[bs4.Tag]]]:
    """Return each table in the document as a list of rows of cells."""
    soup = soup_to_text(html)
    tables: list[list[list[bs4.Tag]]] = []
    for table in soup.find_all("table"):
        rows: list[list[bs4.Tag]] = []
        for tr in table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if cells:
                rows.append(cells)
        if rows:
            tables.append(rows)
    return tables


def cell_text(cell: bs4.Tag) -> str:
    text = clean_text(cell.get_text(" "))
    # Some publishers typo a closing tag into their table cells as escaped
    # markup, e.g. "pitt the younger&lt;/td". Strip the stray tag.
    text = re.sub(r"</(?:td|tr|th|table|p|div|br)\b\s*/?>?", "", text, flags=re.I)
    return clean_text(text)


def cell_is_underlined(cell: bs4.Tag) -> str | None:
    """Return the underlined (definition) text inside a cell, if any."""
    parts = [clean_text(u.get_text(" ")) for u in cell.find_all("u")]
    parts = [p for p in parts if p]
    return " ".join(parts) if parts else None


def cell_has_bold(cell: bs4.Tag) -> bool:
    return cell.find("b") is not None or cell.find("strong") is not None


# --- Page metadata -------------------------------------------------------

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}

# "30 April 2022", "7 May 2022", "Saturday, 7 May 2022"
_DATE_RE = re.compile(
    r"\b(\d{1,2})\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})\b", re.IGNORECASE
)


def parse_date(text: str) -> str | None:
    """Find a '30 April 2022'-style date and return it as YYYY-MM-DD."""
    m = _DATE_RE.search(text)
    if not m:
        return None
    day, month, year = m.groups()
    return f"{year}-{_MONTHS[month.lower()]:02d}-{int(day):02d}"


# "August 8 2019, 02:02" — the format LiveJournal uses for post timestamps.
_LJ_DATE_RE = re.compile(
    r"\b([A-Z][a-z]+)\s+(\d{1,2})\s+(\d{4})\b"
)


def parse_lj_date(text: str) -> str | None:
    """Parse a LiveJournal timestamp like 'August 8 2019, 02:02'."""
    m = _LJ_DATE_RE.search(text)
    if not m:
        return parse_date(text)
    month, day, year = m.groups()
    num = _MONTHS.get(month.lower())
    if not num:
        return parse_date(text)
    return f"{year}-{num:02d}-{int(day):02d}"


def livejournal_page_meta(html: str) -> tuple[str | None, str | None]:
    """Pull the puzzle name and date out of a LiveJournal post.

    The post title lives in the page's <h1>, e.g.

        "Times 27424: I'd rather have a 21 than a 10"
        "Times Cryptic No 28284 - Saturday, 7 May 2022"

    and the post timestamp in `.aentry-head__date`, e.g.
    "August 8 2019, 02:02".

    Titles are usually in the form "<puzzle name> - <date or extra info>",
    so we split on the first dash to recover the puzzle name.
    """
    soup = bs4.BeautifulSoup(html, "html.parser")

    title = None
    h1 = soup.find("h1")
    if h1:
        title = clean_text(h1.get_text(" "))
    if not title:
        og = soup.find("meta", attrs={"property": "og:title"})
        if og and og.get("content"):
            title = clean_text(og["content"])

    date = None
    date_el = soup.select_one(".aentry-head__date")
    if date_el:
        date = parse_lj_date(date_el.get_text(" "))
    if not date:
        date = parse_date(title) if title else None

    name = None
    if title:
        # Drop a trailing " - <something>" if it looks like extra detail.
        head = re.split(r"\s+[-–—]\s+", title, maxsplit=1)[0].strip()
        head = head.rstrip(" -–—,").strip()
        name = head or None
        # A title of just a number is not a useful name.
        if name and re.fullmatch(r"[\d\W]+", name):
            name = None

    return name, date
