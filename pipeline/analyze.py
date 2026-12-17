"""
Annotation analysis engine.

Given a human-written annotation (free text, wildly varying in style), work
out:

  * which wordplay devices are used,
  * the indicator phrase for each device,
  * the individual fodder pieces and the letters they contribute.

Annotations in the dataset look like:

    COVE(chap) TO US (as we see it)
    reversal of all of the wordplay - YD(yard) containing POOR(weak)
    AGIO(charge), containing TAT(knick-knacks) - musical term
    MEA (l) ("bite to eat", finally snaffled) with SLY ("cunning")
    first letter of Bear then one fruit is ANANAS

The analysis is deliberately conservative: when the structure is not
recognised we say so rather than guessing, because a confident wrong
explanation is worse for a learner than an honest "we couldn't parse this".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pipeline.lessons import (
    ALTERNATION,
    ANAGRAM,
    APPEARANCE,
    BEFORE_AFTER,
    CHARADE,
    CONTAINER,
    CRUCIBLE,
    DELETION,
    DOUBLE_DEFINITION,
    HIDDEN,
    HOMOPHONE,
    INSERTION,
    REVERSAL,
)

# --- Patterns --------------------------------------------------------------
#
# Each pattern finds an indicator phrase in the annotation. Order matters:
# more specific devices are tried first.

INDICATOR_PATTERNS: list[tuple[str, str]] = [
    # (device, regex)
    (HOMOPHONE, r"\b(?:sounds?\s+like|sound\s+of|homophone[ds]?|heard\s+as|by\s+ear|audibly)\b"),
    (HIDDEN, r"\b(?:hidden|concealed|tucked\s+away|out\s+of\s+sight|not\s+seen)\b"),
    (ALTERNATION, r"\b(?:alternat\w+|every\s+other|odd\s+letters?|even\s+letters?|at\s+intervals?|intermittently|regularly)\b"),
    (REVERSAL, r"\b(?:revers\w+|backwards?|back\s+up|retreat\w+|about\s+turn|turned\s+around|returning|in\s+reverse|going\s+back)\b"),
    (ANAGRAM, r"\b(?:anagram\w*|rearrang\w+|confused|mixed\s+up|scrambl\w+|shak\w+|tumbling|stirring|jumbled|out\s+of\s+order|new\s+order)\b"),
    (DELETION, r"\b(?:without|missing|lacking|remov(?:al|e|ed|ing)|delet(?:e|ed|ion|ing)|dropping|dropped|minus|loss\s+of)\b"),
    (CONTAINER, r"\b(?:contain\w+|holding|hold|carries|carrying|houses|housing|surround\w+|around|embrac\w+|packs?|enclos\w+|outside\s+of)\b"),
    (INSERTION, r"\b(?:insert\w+|put\s+in\w*|inside|within|entering|goes?\s+in|dropped\s+in\w*|push\w*\s+in\w*)\b"),
    (APPEARANCE, r"\b(?:appears?\s+(?:in|inside|within)|showing\s+up|seen\s+in\s+|cropped\s+in|glimps\w+\s+of)\b"),
    (BEFORE_AFTER, r"\b(?:before\s+(?:the\s+)?(?:first|last|end)|after\s+(?:the\s+)?(?:first|last|end)|preced\w+|following\s+the|followed\s+by)\b"),
    (CRUCIBLE, r"\b(?:in\s+place\s+of|instead\s+of|melts?)\b"),
    (DOUBLE_DEFINITION, r"\b(?:double\s+definition|double\s+def|two\s+definitions?|two\s+defs?|\bdd\b)\b"),
]

# Marker phrases that signal a container/insertion with no explicit indicator.
# "with" is deliberately excluded — it is far too common in prose.
CONTAINER_PHRASES = [
    r"\bcontaining\b",
    r"\bholds?\b",
    r"\bholding\b",
    r"\bsurround(?:ed|ing|s)?\b",
    r"\bembrac(?:es|ed|ing)\b",
    r"\boutside\s+of\b",
    r"\binside\s+of\b",
]

# "X (definition)" — a fodder piece with its gloss.
#
# The fodder is the run of words immediately before the opening bracket. We
# take the trailing fragment that looks like wordplay rather than prose, so
# "YD(yard) containing POOR(weak)" yields YD and POOR rather than
# "containing POOR".
FODDER_RE = re.compile(
    r"(?P<fodder>[A-Za-z][A-Za-z\-' ]{0,40}?)"
    r"\s*\(\s*(?P<gloss>[^()]{1,60}?)\s*\)"
)

# The Times writes wordplay as LEADING_CAPS(...) where the bracketed part is
# the *tail* of the fodder: MO(LIE)RE means MO + LIE + RE. The gloss form
# (LEADING(gloss)) means something different: the bracket explains the word
# in front of it. The tell is that text follows the closing bracket.
SQUARE_FODDER_RE = re.compile(
    r"(?P<fodder>[A-Za-z][A-Za-z\-' ]{0,40}?)"
    r"\s*\[\s*(?P<gloss>[^\[\]]{1,60}?)\s*\]"
    r"(?P<tail>[A-Za-z\-']{0,20})"
)

# Same idea with round brackets, but only when letters follow the closing
# bracket — otherwise it is a plain gloss and FODDER_RE already has it.
INFIX_FODDER_RE = re.compile(
    r"(?P<fodder>[A-Za-z][A-Za-z\-' ]{0,40}?)"
    r"\s*\(\s*(?P<gloss>[^()]{1,60}?)\s*\)"
    r"(?P<tail>[A-Za-z\-']{1,20})"
)

# Words that are part of an instruction rather than fodder.
INSTRUCTION_WORDS = {
    "reversal", "reverse", "reversed", "reversing", "anagram", "anagrammed",
    "anagramming", "contain", "contains", "containing", "contained", "holds",
    "holding", "inside", "within", "insert", "inserted", "inserting",
    "without", "removal", "remove", "removed", "removing", "delete",
    "deleted", "deletion", "then", "first", "last", "with", "and", "of",
    "all", "the", "wordplay", "letters", "letter", "word", "part", "half",
    "beginning", "end", "middle", "start", "initial", "final", "hidden",
    "hiddenly", "sound", "sounds", "like", "alternately", "alternating",
    "every", "other", "odd", "even", "around", "surrounding", "put", "in",
    "is", "it", "its", "a", "an", "one", "two", "three", "four", "five",
    "six", "seven", "eight", "nine", "ten", "so", "thus", "also", "here",
    "there", "this", "that", "from", "by", "as", "at", "on", "to", "up",
    "down", "out", "into", "onto", "over", "under", "before", "after",
}

# An indicator phrase immediately preceding a fodder piece. Strip these off.
_TRAILING_INSTRUCTION_RE = re.compile(
    r"(?:^|[\s,;-])((?:[A-Za-z]+[\s-]+){0,4}[A-Za-z]+)\s*$"
)


def _trim_instruction(text: str) -> str:
    """Strip trailing instruction words from a fodder candidate.

    "containing POOR" -> "POOR"
    "reversal of all of the wordplay - YD" -> "YD"

    Multi-word uppercase phrases are left intact — "TO US" is a charade
    piece, not an instruction, even though "TO" is a common linking word.
    """
    words = text.strip().split()
    if not words:
        return ""

    # Strip leading separators left over from " - " splits.
    words = [w.lstrip("-–—:;,") for w in words]
    words = [w for w in words if w]
    if not words:
        return ""

    # If the whole phrase is already uppercase, it is wordplay — leave it.
    if text.strip().replace(" ", "").isalpha() and text.strip().isupper():
        return " ".join(words)

    # Drop leading instruction words, keeping at least one word.
    while len(words) > 1 and words[0].lower() in INSTRUCTION_WORDS:
        words.pop(0)
    # Drop trailing instruction words, keeping at least one word.
    while len(words) > 1 and words[-1].lower() in INSTRUCTION_WORDS:
        words.pop()
    return " ".join(words)


# A bare uppercase answer fragment: COVE, TO US, AGIO
UPPER_PIECE_RE = re.compile(r"\b(?P<piece>[A-Z]{2,}(?:\s+[A-Z]{2,}){0,3})\b")

# "first letter of Bear", "one fruit"
FIRST_LETTER_RE = re.compile(
    r"\b(?:first|initial|last|final)\s+letters?\s+of\s+(?P<word>[A-Za-z]+)"
)
LETTERS_RE = re.compile(r"\bletters?\s+(?P<letters>[A-Za-z]+)")

# The setter has lifted a single letter out of a word and written it in
# capitals. Two shapes occur:
#
#   "the initial letter of (… ) A ngrams"   — letter then the leftovers
#   "B for the initial letter of 'blind'"     — the letter, then the word
#
# The surrounding words are what make this unambiguous; a bare "capital
# letter then lowercase word" appears all over ordinary prose.
_INITIAL_LETTER_WORD = r"[A-Za-z]+"
_LETTER_LEAD = (
    r"(?:initial|first|final|last)\s+letters?\s+of"
    r"(?:[^()]*?\(\s*[^()]*?\s*\))?"
    r"\s*(?P<lead_letter>[A-Z])\s+(?P<lead_word>[a-z]{2,})"
)
_LETTER_TRAIL = (
    r"\b(?P<trail_letter>[A-Z])\s+(?:for|from)\s+the\s+"
    r"(?:initial|first|final|last)\s+letters?\s+of\s+"
    r"[‘'\u2018\u2019\u201c\u201d\"]?(?P<trail_word>[A-Za-z]+)"
)
INITIAL_LETTER_PIECE_RE = re.compile(f"(?:{_LETTER_LEAD})|(?:{_LETTER_TRAIL})")

# Bare function words. When a fodder candidate trims down to one of
# these on its own, it is the leftover tail of a connective run the
# regex swallowed — "by the initial letter of" — rather than fodder.
_BARE_CONNECTIVES = {
    "of", "from", "by", "to", "in", "at", "on", "as", "into", "onto",
    "for", "with", "and", "or", "but", "is", "it", "its", "the", "a",
    "an", "that", "this", "these", "those", "then", "thus", "so",
    "up", "down", "out", "over", "under", "before", "after", "from",
    "from the", "by the", "of the",
}

# Definitions in the clue often appear at the start; the annotation often
# says things like "(as we see it)" to explain them.
GLOSS_PAREN_RE = re.compile(r"\(\s*([^()]{1,80}?)\s*\)")


@dataclass
class FodderPiece:
    """One piece of wordplay and the letters it contributes."""

    text: str
    gloss: str | None = None
    letters: str | None = None
    start: int = 0
    end: int = 0

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "gloss": self.gloss,
            "letters": self.letters,
            "start": self.start,
            "end": self.end,
        }


@dataclass
class Device:
    """A detected wordplay device."""

    kind: str
    indicator: str
    start: int = 0
    end: int = 0
    note: str | None = None

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "indicator": self.indicator,
            "start": self.start,
            "end": self.end,
            "note": self.note,
        }


@dataclass
class Step:
    """One line in the step-by-step derivation."""

    index: int
    text: str
    kind: str = "step"
    detail: str | None = None

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "text": self.text,
            "kind": self.kind,
            "detail": self.detail,
        }


@dataclass
class Analysis:
    """The full structured reading of an annotation."""

    devices: list[Device] = field(default_factory=list)
    pieces: list[FodderPiece] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    highlights: list[Highlight] = field(default_factory=list)
    confidence: float = 0.0
    notes: list[str] = field(default_factory=list)
    cryptic_definition: bool = False

    @property
    def device_kinds(self) -> list[str]:
        seen: list[str] = []
        for d in self.devices:
            if d.kind not in seen:
                seen.append(d.kind)
        return seen

    def to_dict(self) -> dict:
        return {
            "devices": [d.to_dict() for d in self.devices],
            "pieces": [p.to_dict() for p in self.pieces],
            "steps": [s.to_dict() for s in self.steps],
            "highlights": [h.to_dict() for h in self.highlights],
            "confidence": round(self.confidence, 2),
            "notes": self.notes,
        }


# --- Detection -------------------------------------------------------------


def detect_devices(annotation: str) -> list[Device]:
    """Find wordplay indicators in an annotation."""
    devices: list[Device] = []
    taken: list[tuple[int, int]] = []

    def overlaps(a: int, b: int) -> bool:
        return any(not (b <= s or a >= e) for s, e in taken)

    for kind, pattern in INDICATOR_PATTERNS:
        for m in re.finditer(pattern, annotation, flags=re.IGNORECASE):
            s, e = m.start(), m.end()
            if overlaps(s, e):
                continue
            devices.append(
                Device(kind=kind, indicator=m.group(0).strip(), start=s, end=e)
            )
            taken.append((s, e))

    devices.sort(key=lambda d: d.start)
    return devices


def extract_pieces(annotation: str) -> list[FodderPiece]:
    """Pull out fodder pieces — quoted or parenthesised fragments."""
    pieces: list[FodderPiece] = []

    for m in FODDER_RE.finditer(annotation):
        gloss = m.group("gloss").strip()
        candidate = m.group("fodder").strip()
        # "by the initial letter of (… at first)" is a connective run, not
        # fodder. If every word is an instruction word there is nothing left
        # to trim, so drop the match entirely rather than reducing it to a
        # stray "of".
        raw = _trim_instruction(candidate)
        if not raw or len(raw) > 40:
            continue
        # "by the initial letter of (… )" trims down to a bare function
        # word. That is the tail of a run the regex swallowed, not
        # fodder, so drop it. Indicator words such as "anagram",
        # "around" and "reversed" are also in INSTRUCTION_WORDS, but they
        # are the setter's own vocabulary and must be kept.
        if (
            len(raw.split()) == 1
            and raw.lower().strip("-–—:;,.") in _BARE_CONNECTIVES
            and not raw.isupper()
        ):
            continue
        letters = _letters_for(raw, gloss)
        pieces.append(
            FodderPiece(
                text=raw,
                gloss=gloss,
                letters=letters,
                start=m.start(),
                end=m.end(),
            )
        )

    # Bracketed fragments whose meaning is spelled out *inside* the brackets
    # rather than after them: MO(LIE)RE, S[ow], G(ARM)ENTS.
    covered = {(p.start, p.end, len(p.text)) for p in pieces}
    for regex in (SQUARE_FODDER_RE, INFIX_FODDER_RE):
        for m in regex.finditer(annotation):
            # A gloss already captured by FODDER_RE wins, unless this match
            # swallows extra letters (the infix case: MO(LIE)RE).
            if not m.group("tail"):
                if any(s <= m.start() < e for s, e, _ in covered):
                    continue
            else:
                infix_len = len(
                    m.group("fodder") + m.group("gloss") + m.group("tail")
                )
                if any(
                    s <= m.start() < e and plen >= infix_len
                    for s, e, plen in covered
                ):
                    continue
            inner = m.group("gloss").strip()
            tail = m.group("tail")
            before = m.group("fodder").strip()
            if not before:
                continue
            # A trailing word means the brackets sit *inside* the fodder, so
            # the whole thing (before + inner + tail) is the piece.
            if tail:
                whole = f"{before}{inner}{tail}"
                raw = _trim_instruction(whole)
                if not raw or len(raw) > 40:
                    continue
                # Drop the narrower gloss piece this supersedes.
                pieces = [
                    p
                    for p in pieces
                    if not (p.start <= m.start() and p.end <= m.end())
                ]
                piece = FodderPiece(
                    text=raw,
                    gloss=None,
                    letters=raw.replace(" ", ""),
                    start=m.start(),
                    end=m.end(),
                )
                pieces.append(piece)
                covered.add((piece.start, piece.end, len(piece.text)))
                continue
            # Otherwise the bracket is a gloss: keep only what precedes it,
            # and treat the bracket contents as the explanation.
            raw = _trim_instruction(before)
            if not raw or len(raw) > 40:
                continue
            pieces.append(
                FodderPiece(
                    text=raw,
                    gloss=inner or None,
                    letters=_letters_for(raw, inner),
                    start=m.start(),
                    end=m.end(),
                )
            )

    # Also pick up bare uppercase fragments that are clearly fodder:
    # "YD(yard) containing POOR(weak)" is handled above, but
    # "COVE TO US" with no glosses is common too. These can sit *alongside*
    # bracketed pieces — "S[ow] + HOTE" has one of each.
    for m in UPPER_PIECE_RE.finditer(annotation):
        piece = m.group("piece")
        if len(piece) < 2:
            continue
        # Skip common English words in caps that are clearly prose.
        if piece.lower() in {
            "the", "and", "with", "of", "a", "an", "in", "on", "to",
            "is", "it", "for", "then", "first", "last", "or", "all",
        }:
            continue
        # Skip anything already inside a piece we have found.
        if any(p.start <= m.start() and m.end() <= p.end for p in pieces):
            continue
        # A bare all-caps word right after a bracket is usually the tail of
        # that bracketed piece, not a separate one ("G(ARM)ENTS").
        if any(
            p.start <= m.start() < p.end and p.text.endswith(m.group("piece"))
            for p in pieces
        ):
            continue
        pieces.append(
            FodderPiece(
                text=piece,
                gloss=None,
                letters=piece.replace(" ", ""),
                start=m.start(),
                end=m.end(),
            )
        )

    # "the initial letter of (… ) A ngrams" — the setter has taken the first
    # letter of a word and shown it on its own. The word that follows the
    # capital is the original, so the piece is that one letter.
    for m in INITIAL_LETTER_PIECE_RE.finditer(annotation):
        groups = m.groupdict()
        letter = groups.get("lead_letter") or groups.get("trail_letter")
        word = groups.get("lead_word") or groups.get("trail_word")
        if not letter or not word:
            continue
        if any(p.start <= m.start() and m.end() <= p.end for p in pieces):
            continue
        pieces.append(
            FodderPiece(
                text=letter,
                gloss=f"from {word}",
                letters=letter,
                start=m.start(),
                end=m.end(),
            )
        )

    pieces.sort(key=lambda p: p.start)
    return pieces


def _letters_for(raw: str, gloss: str) -> str | None:
    """Work out which letters of a fodder phrase the answer takes."""
    words = raw.strip().split()
    if not words:
        return None

    # "first letter of Bear" style hints inside the gloss.
    m = FIRST_LETTER_RE.search(gloss)
    if m:
        word = m.group("word")
        if "last" in gloss.lower() or "final" in gloss.lower():
            idx = -1
        else:
            idx = 0
        try:
            return word[idx].upper()
        except IndexError:
            return None

    # "letters of X" -> the named letters.
    m = LETTERS_RE.search(gloss)
    if m:
        return m.group("letters").upper()

    # The fodder itself is usually the answer fragment in caps.
    compact = raw.replace(" ", "").replace("-", "").replace("'", "")
    if compact.isalpha() and compact.isupper():
        return compact
    return None


# --- Clue highlighting -----------------------------------------------------


@dataclass
class Highlight:
    """A span of the clue that corresponds to a piece of wordplay."""

    start: int
    end: int
    text: str
    kind: str
    device: str | None = None
    gloss: str | None = None

    def to_dict(self) -> dict:
        return {
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "kind": self.kind,
            "device": self.device,
            "gloss": self.gloss,
        }


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def highlight_clue(
    clue: str, pieces: list[FodderPiece], definition: str | None
) -> list[Highlight]:
    """Map fodder pieces back onto the clue text.

    The annotation names its fodder in caps ("COVE(chap)") but the clue
    usually contains the *definition* of that fodder ("chap"), not the
    fodder itself. So we look for the gloss inside the clue first, and
    fall back to the fodder text itself.

    Matching is done on a normalised copy of the clue so that we can map
    positions back to the original string.
    """
    highlights: list[Highlight] = []
    if not clue:
        return highlights

    # Build a normalised string plus an index map back to the original.
    norm_chars: list[str] = []
    orig_positions: list[int] = []
    for i, ch in enumerate(clue):
        if ch.isalnum():
            norm_chars.append(ch.lower())
            orig_positions.append(i)
        else:
            norm_chars.append(" ")
            orig_positions.append(i)
    norm = "".join(norm_chars)

    def find_span(needle: str) -> tuple[int, int] | None:
        n = _normalise(needle)
        if not n:
            return None
        idx = norm.find(n)
        if idx < 0:
            return None
        start = orig_positions[idx]
        end = orig_positions[min(idx + len(n) - 1, len(orig_positions) - 1)] + 1
        return (start, end)

    # The definition usually sits at the start of the clue.
    if definition:
        span = find_span(definition)
        if span:
            highlights.append(
                Highlight(
                    start=span[0],
                    end=span[1],
                    text=clue[span[0] : span[1]],
                    kind="definition",
                    gloss=definition,
                )
            )

    for piece in pieces:
        # Prefer the gloss — it is what actually appears in the clue.
        candidates = [piece.gloss, piece.text]
        placed = False
        for cand in candidates:
            if not cand:
                continue
            span = find_span(cand)
            if not span:
                continue
            # Skip spans already claimed (e.g. by the definition).
            if any(
                span[0] < h.end and h.start < span[1] for h in highlights
            ):
                continue
            highlights.append(
                Highlight(
                    start=span[0],
                    end=span[1],
                    text=clue[span[0] : span[1]],
                    kind="wordplay",
                    gloss=piece.gloss,
                )
            )
            placed = True
            break
        if not placed and piece.letters:
            # The fodder itself may appear in the clue (common in
            # double-definitions and hidden clues).
            span = find_span(piece.letters)
            if span and not any(
                span[0] < h.end and h.start < span[1] for h in highlights
            ):
                highlights.append(
                    Highlight(
                        start=span[0],
                        end=span[1],
                        text=clue[span[0] : span[1]],
                        kind="fodder",
                        gloss=piece.gloss,
                    )
                )

    highlights.sort(key=lambda h: h.start)
    return highlights


# Setters name this construction themselves when they use it, in a handful of
# ways. Looking for their words is far more reliable than guessing from the
# shape of the definition.
_CRYPTIC_DECL_RE = re.compile(
    r"(?<![a-z])cryptic\s+(?:def(?:inition)?s?\b|hint\b)", re.IGNORECASE
)

# ...but they sometimes say the opposite, and "noncryptic definition" means
# exactly what it sounds like.
_CRYPTIC_DECL_NEGATED_RE = re.compile(
    r"\b(?:non[\s-]?cryptic|not\s+a\s+cryptic|isn'?t\s+a\s+cryptic)\b",
    re.IGNORECASE,
)


def is_cryptic_definition(
    clue: str | None,
    definition: str | None,
    pieces: list[FodderPiece],
    annotation: str | None = None,
) -> bool:
    """True when the setter has said the definition is a cryptic one.

    Most setters give a plain gloss as the definition ("bore", "luxury
    vehicle"). Some instead give a phrase that only makes sense if you read
    the answer as a whole: "That's not down to solvers" for ACROSS, or
    "Military show inking on skin" for TATTOO.

    These read oddly on their own, which is why it is worth saying so
    explicitly — otherwise a learner sees a nonsensical gloss and assumes
    the site has mis-parsed the clue.

    Detecting this from the shape of the definition alone turned out to be
    unreliable: the same "negated gloss" pattern is used perfectly
    plainly for INCONTESTABLE ("not in doubt") and FEW ("Not many"). So we
    only flag it when the setter has used the term themselves, which is
    unambiguous when it is there.
    """
    if not annotation:
        return False

    match = _CRYPTIC_DECL_RE.search(annotation)
    if not match:
        return False

    # "noncryptic definition" and friends are the opposite of a declaration.
    prefix = annotation[max(0, match.start() - 30) : match.start()]
    if _CRYPTIC_DECL_NEGATED_RE.search(prefix):
        return False

    return True


def detect_charade(annotation: str, pieces: list[FodderPiece]) -> bool:
    """True when the annotation reads as a list of parts joined together.

    Two pieces on their own are not enough — "YD(yard) containing
    POOR(weak)" has two pieces but is a container. A charade needs an
    explicit joining signal: a "+", "then", "joined", and so on.
    """
    if len(pieces) < 2:
        return False
    # A bare "+" between two fragments is the classic charade sign, but it
    # is not a word character so it needs its own pattern.
    if re.search(r"[A-Za-z0-9)\]]\s*\+\s*[A-Za-z0-9(\[]", annotation):
        return True
    return bool(
        re.search(
            r"\b(?:then|followed\s+by|and\s+then|joining|joined|"
            r"concatenat\w+|and\s+so|plus)\b",
            annotation,
            flags=re.IGNORECASE,
        )
    )


def build_steps(
    annotation: str, devices: list[Device], pieces: list[FodderPiece]
) -> list[Step]:
    """Assemble a readable step-by-step derivation."""
    steps: list[Step] = []
    idx = 1

    for piece in pieces:
        if piece.letters and piece.gloss:
            steps.append(
                Step(
                    index=idx,
                    text=f"{piece.letters} = {piece.gloss}",
                    kind="piece",
                    detail=piece.text,
                )
            )
            idx += 1
        elif piece.text:
            steps.append(
                Step(index=idx, text=piece.text, kind="piece", detail=piece.gloss)
            )
            idx += 1

    for dev in devices:
        steps.append(
            Step(
                index=idx,
                text=f"Apply {dev.kind.replace('_', ' ')}: “{dev.indicator}”",
                kind="device",
                detail=dev.kind,
            )
        )
        idx += 1

    if not steps:
        steps.append(
            Step(index=1, text=annotation.strip(), kind="raw")
        )
    return steps


def analyse(
    annotation: str | None,
    clue: str | None = None,
    definition: str | None = None,
    answer: str | None = None,
) -> Analysis:
    """Analyse a free-text annotation."""
    result = Analysis()
    if not annotation or not annotation.strip():
        result.notes.append("No annotation available for this clue.")
        return result

    ann = annotation.strip()

    devices = detect_devices(ann)
    pieces = extract_pieces(ann)

    # Some setters give a definition that is a pun on the whole answer
    # ("That's not down to solvers" for ACROSS) rather than a plain gloss.
    # Worth flagging, because on its own it reads like nonsense.
    result.cryptic_definition = is_cryptic_definition(
        clue, definition, pieces, ann
    )
    if result.cryptic_definition:
        result.notes.append(
            "The definition is a cryptic one: it is a pun on the whole answer, "
            "not a plain description of it."
        )

    # A container/insertion is often signalled by the word "containing" or
    # "with" even without a classic indicator.
    if not any(d.kind in (CONTAINER, INSERTION) for d in devices):
        for pat in CONTAINER_PHRASES:
            m = re.search(pat, ann, flags=re.IGNORECASE)
            if m:
                devices.append(
                    Device(
                        kind=CONTAINER,
                        indicator=m.group(0).strip(),
                        start=m.start(),
                        end=m.end(),
                    )
                )
                break

    # Drop duplicate devices of the same kind (e.g. "containing" matched by
    # both the indicator pattern and the phrase list).
    seen_kinds: set[str] = set()
    deduped: list[Device] = []
    for d in sorted(devices, key=lambda x: x.start):
        if d.kind in seen_kinds:
            continue
        seen_kinds.add(d.kind)
        deduped.append(d)
    devices = deduped
    result.devices = devices
    result.pieces = pieces

    if not devices and len(pieces) >= 2:
        result.devices = [Device(kind=CHARADE, indicator="", start=0, end=len(ann))]
        result.notes.append(
            "Read as a charade: each piece clued separately and joined in order."
        )
    elif not devices and pieces:
        result.notes.append(
            "No explicit indicator found; the annotation may be a charade or a "
            "straight definition."
        )
    elif detect_charade(ann, pieces) and CHARADE not in seen_kinds:
        # A charade can sit alongside another device — "C (cold) + HORIZO[n]
        # minus n (noon)" is a charade with a deletion on one of its parts.
        result.devices.append(
            Device(kind=CHARADE, indicator="", start=0, end=len(ann))
        )

    result.steps = build_steps(ann, devices, pieces)

    # Map the wordplay back onto the clue text.
    if clue:
        result.highlights = highlight_clue(clue, pieces, definition)

    # Confidence heuristic.
    score = 0.0
    if devices:
        score += 0.4
    if pieces:
        score += 0.3
    if len(pieces) >= 2:
        score += 0.1
    explicit = sum(
        1 for d in devices if d.kind not in (CONTAINER, CHARADE)
    )
    if explicit:
        score += 0.2
    result.confidence = min(1.0, score)

    return result


# --- Answer verification ---------------------------------------------------


def verify(
    answer: str,
    pieces: list[FodderPiece],
    devices: list[Device],
    annotation: str | None = None,
) -> bool | None:
    """Check whether the pieces plausibly account for the answer.

    This is a *soft* signal, not a verdict. Annotations in the wild are
    loose prose ("containing the exterior letters of ColoneL"), so the
    pieces often spell only part of the answer. We return:

      True  — the pieces account for the whole answer
      False — the pieces conflict with the answer (useful signal)
      None  — we cannot judge

    The app treats this as supporting detail, never as the explanation
    itself; the human-written annotation remains authoritative.
    """
    if not answer or not pieces:
        return None

    kinds = {d.kind for d in devices}
    if kinds & {REVERSAL, ANAGRAM, ALTERNATION, DELETION, HIDDEN, HOMOPHONE}:
        return None

    letters = [p.letters for p in pieces if p.letters]
    if not letters:
        return None

    target = answer.replace(" ", "").upper()

    # Straight concatenation.
    joined = "".join(letters).upper()
    if joined == target:
        return True

    # Insertion / container: pieces should appear inside the answer, in
    # order. A partial match still counts — the outer letters are often
    # implied rather than written out.
    if kinds & {INSERTION, CONTAINER}:
        pos = 0
        for piece in letters:
            idx = target.find(piece.upper(), pos)
            if idx < 0:
                # Not present at all: a genuine conflict.
                return False
            pos = idx + len(piece)
        return True

    # Charade: pieces joined in order, possibly with linking words between.
    if kinds & {CHARADE}:
        pos = 0
        for piece in letters:
            idx = target.find(piece.upper(), pos)
            if idx < 0:
                return False
            pos = idx + len(piece)
        return True

    # No device recognised: only judge when the pieces cover the answer.
    if joined == target:
        return True
    return None
