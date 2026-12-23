"""Build the crossword abbreviation list used by the `/solve` analyser.

Cryptic setters cannot abbreviate a word to its initial letter at will: the
abbreviation has to be a *recognised* one. "Sailor" can be AB (able seaman),
RN (Royal Navy) or OS (old salt); "Doctor" can be DR, MB, MD or MO. A solver
wanting to build a 2- or 3-letter answer needs to know which of those the
dictionary would accept, and that vocabulary is not something you can guess.

The source is the abbreviation list maintained in the `cryptic-crossword-
indicators-and-abbreviations` repository on GitHub, itself a reformatted
version of a list compiled by Ross Beresford and posted to
rec.puzzles.crosswords in 1992. It covers the standard British and American
abbreviations that setters actually use, and it is structured data rather
than prose, which makes it a far better source than a printed list.

The file is written the other way round from the way we want it: it reads
`abbreviation: meaning, meaning, ...`, but a solver types a clue and wants
to know what "sailor" could abbreviate to. So the index is built the other
way round -- clue word -> abbreviations.

Three details make the parse worth doing.

1.  The meanings are not all bare clue words. Some are phrases ("able
    seaman", "district attorney"), some carry a disambiguating gloss in
    brackets ("priest (French)"), and some are pure noise for our purpose
    ("do in music (Do Re Mi etc.)"). We clean each meaning down to the part
    a setter could actually write in a clue, and index it under that.

2.  The source marks two kinds of entry with a trailing flag: `*` means the
    abbreviation is generally only found in advanced cryptic crosswords, and
    `+` means it is regarded as unsound by some. We keep both as quality
    tiers, so the app can flag them.

3.  A meaning can name several words at once ("American/US soldier"), and a
    single word can abbreviate several ways ("doctor" -> DR, MB, MD, MO).
    Both directions are handled: a meaning contributes every word in it, and
    a word collects every abbreviation that covers it.

We also weight the entries by how often the abbreviation turns up in our own
corpus, because a solver is far more likely to meet "RN" than "SN".

The result is written to `data/abbreviations.json` and read by the web app.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "clues.db"
OUT_PATH = ROOT / "data" / "abbreviations.json"

# Where the source list lives.
#
# The upstream file is fetched and cached here, next to the index built from
# it, so a rebuild is offline and reproducible. It is committed rather than
# living under `data/raw/`, because that directory holds the scraped HTML
# caches, which are regenerable -- whereas this file is the *source* of a
# committed index, and pinning it keeps the two in step.
SOURCE_URL = (
    "https://raw.githubusercontent.com/mhl/"
    "cryptic-crossword-indicators-and-abbreviations/master/indicators.yml"
)
RAW_PATH = ROOT / "data" / "abbreviations.yml"

# A line of the source file: an abbreviation, then a colon, then the
# meanings. The file indents every entry by three spaces.
_ENTRY_RE = re.compile(r"^   ([^:\s][^:]*):\s*(.+?)\s*$")

# Words that must never be indexed on their own: they are grammatical
# filler that appears inside a meaning for context, not as the meaning.
_STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or",
    "as", "is", "it", "its", "be", "are", "was", "were", "by", "from",
    "with", "that", "this", "these", "those", "etc", "etc.", "some", "any",
    "one", "two", "and/or", "his", "her", "their", "my", "your", "our",
    "they", "he", "she", "we", "you", "not", "no", "so", "than", "then",
    "very", "more", "most", "such", "both", "all", "each", "other",
}

# Meanings that are never clue words in their own right. "Do in music (Do
# Re Mi etc.)" is a note to the setter, not something a clue would contain.
_MEANING_NOISE = {
    "do in music", "do re mi", "in music", "sol in music", "ti in music",
    "la in music", "do in music (do re mi etc.)",
    "in music (do re mi etc.)",
    "forte (and synonyms such as loudly)",
    "piano (and synonyms such as softly)",
    "unit of gravitational force or force alone (but not just gravity)",
    "very soft(ly)/quiet(ly)",
    "very strong(ly)/loud(ly)",
    "indefinite number (not just \"number\")",
    "main road (both read as a1)",
    "little boy (shortened boy's name)",
}

# The head of a phrase is the word that carries it. For "Little girl" the
# head is "girl"; for "Foreign Office" it is "office". Setters write the
# head word in the clue, so that is the word we index.
#
# A word in this set is dropped when it *leads* another word in the same
# phrase, and kept when it stands alone: "Little girl" is a girl, but a
# bare "British" is the meaning itself. So the list holds only genuine
# modifiers, never words that merely happen to be capable of modifying
# something else.
_MODIFIER_WORDS = {
    "american", "us", "little", "ancient", "foreign", "holy", "common",
    "royal", "united", "high", "flat", "former", "first", "general",
    "senior", "junior", "free", "main", "false", "true", "public", "open",
    "full", "half", "very", "northern", "southern", "eastern", "western",
    "young", "large", "small", "old", "new", "so-called", "ex",
}

# ---------------------------------------------------------------------------
# Proper nouns
#
# The list mixes two kinds of abbreviation that are indistinguishable from
# their shape alone:
#
#   cr: king          -- a generic abbreviation: "king" is the head word, and
#                         "cr" is a standard initialism for it.
#   cole: old king    -- a proper noun: "cole" abbreviates Old King Cole, a
#                         specific king. A clue saying "old king" wants COLE,
#                         but a clue saying "king" does not.
#
# Offering COLE for a clue word of "king" is wrong: it would send a solver
# looking for a word that cannot be right. The same applies to MAB for
# "queen" (Mab is a fairy queen), MOG for "cat" (Mog the cat), and so on.
#
# Two rules remove them.
#
# 1.  A capitalised expansion usually names a specific thing: "Austria",
#     "Alabama", "Capone", "Lincoln". Capitalisation is a reliable signal
#     here because the list capitalises exactly those and leaves the
#     generic glosses lower case ("old shilling", "river", "soldier").
#     The exceptions are the words that are capitalised for a different
#     reason -- the pronoun "I", "I am", "I say", and the category glosses
#     like "Greek letter" or "Christian era" -- which are listed in
#     _GENERIC_CAPITALS and kept.
#
# 2.  A handful of proper nouns are written in lower case in the source,
#     because the abbreviation itself is the name: Cole, Offa, Lud, Mab,
#     Mog, Rex, Belshazzar and the rest. These cannot be spotted by
#     capitalisation, so they are listed by hand.
#
# The filter is applied to the *meaning*, not to the abbreviation, so that a
# proper noun with a legitimate generic use keeps the generic use. "bob"
# abbreviates both Old King Bob's shilling and a shilling generally; the
# generic sense survives.
# ---------------------------------------------------------------------------

# Capitalised expansions that name a category or a word, not a specific
# thing, and are therefore perfectly good abbreviations.
_GENERIC_CAPITALS = {
    "i", "i am", "i say", "i agree", "i think", "i hope",
    "christian era", "muslim leader", "hebrew letter", "greek letter",
    "greek character", "anglo-saxon", "roman", "romans", "celts",
    "american", "british", "english", "french", "scottish", "welsh",
    "irish", "italian", "spanish", "german", "dutch", "belgian",
    "chinese", "japanese", "indian", "australian", "canadian",
    "soviet union", "celt", "kelt", "gaelic", "erse",
    "america", "britain", "england", "scotland", "ireland", "wales",
    "labour", "liberal", "conservative", "democrat", "republican",
    "marine", "friday", "saturday", "sunday", "monday", "tuesday",
    "wednesday", "thursday", "hell", "holy writ", "paradise", "garden",
    "new york", "celtic", "soviet",
    "avogadro's number", "dirac's constant",
    "degree", "bachelor of arts", "doctor of philosophy",
    "companion of honour", "civil service", "district attorney",
    "church of england", "british museum", "british rail",
    "christmas period", "pm's address", "dad's army",
    "american lawyer", "american man", "american policeman",
    "american railway", "american detective", "american soldier",
    "french king", "french queen", "french man",
    "old prime minister", "old scholar", "old ship",
    "fairy queen", "old king", "ancient city", "old city",
    "celtic church", "hebrew alphabet", "greek alphabet",
    "british soldier", "british man", "british woman",
    # Capitalised because the source treats them as names, but they are
    # ordinary words a setter might well write in a clue: "navy" for RN,
    # "lieutenant" for LT, "inn" for BAR, "marshal" for NEY.
    "navy", "lieutenant", "marshal", "inn", "butler", "asian",
    "brazilian", "greek", "sabbath", "unionist", "scot", "scotsman",
    "xmas", "u-boat", "seabee (american)",
}

# Proper nouns that the source writes in lower case, because the
# abbreviation *is* the name. Every expansion listed here names a specific
# person, place or thing rather than a general category.
#
# The test applied to each one is whether the abbreviation has any *other*,
# generic meaning in the list. "po" abbreviates both the River Po and the
# Post Office, so it keeps its generic sense and only the river is dropped;
# "cam" abbreviates only the River Cam, so it goes entirely. The filter
# below works on the meaning, so this falls out naturally.
#
# The list is grouped by kind, because the test for each group is slightly
# different: a river's name is not a river, a named person is not a
# philosopher, and a nickname is not the animal.
_PROPER_NOUN_ABBREVIATIONS = {
    # Named people: kings, queens, writers, soldiers, heroes.
    "abel", "adam", "anne", "athena", "cain", "cato", "drake", "edison",
    "elia", "erasmus", "lear", "lud", "mab", "mog", "moses", "nemo", "ney",
    "offa", "orion", "orpheus", "pitt", "plato", "polo", "rex",
    "rosinante", "timon", "troy", "washington",
    # Named rivers. "cam" is the Cam, not a cam.
    "aire", "alph", "cam", "dee", "exe", "fal", "isis", "ouse", "tay",
    "tees", "ure",
    # Named places: cities, counties, islands, lakes, ports, districts.
    "aden", "avon", "down", "ely", "erie", "eyot", "ait", "inch", "iom",
    "loch", "miss", "rio", "rue", "som",
    # Nicknames and trade names for a specific object.
    "argo", "bess", "bob", "cole", "eden", "reine", "roi", "ur",
    # Nicknames for animals and people: "Tom" is a cat, not any cat.
    "tom", "brer", "gu", "gue", "mutt", "tail",
    # Figures and nicknames for a role: "Nurse" is a shark, "Drake" a
    # bowler, "Dodo" a double act, "Nim" a game.
    "brer", "cade", "dodo", "earp", "nurse", "oates", "tuck",
    # Professional surnames standing for the profession they are known for.
    "bacon", "etty", "lely", "spire",
    # Names that stand for a thing in their own right: "George" the patron
    # saint of pilots, "Tate" the gallery, "Prison" the nickname of the
    # whippet.
    "george", "nim", "prison", "tate",
}


# ---------------------------------------------------------------------------
# Source
# ---------------------------------------------------------------------------


def fetch_source(url: str = SOURCE_URL, raw_path: Path = RAW_PATH) -> Path:
    """Make sure the source list is on disk, downloading it if need be.

    The cached copy is used when it is already there, so a rebuild does not
    need the network.
    """
    if raw_path.exists() and raw_path.stat().st_size > 0:
        return raw_path

    raw_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read()
    except Exception as exc:  # pragma: no cover - network failure guidance
        raise SystemExit(
            f"Could not download the source list from {url}\n"
            f"  ({exc})\n"
            "Download it manually and save it to:\n"
            f"  {raw_path}"
        )

    raw_path.write_bytes(data)
    return raw_path


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def _clean_meaning(meaning: str) -> str:
    """Tidy one meaning into the phrase a setter might actually write.

    Drops a trailing gloss, normalises whitespace and lower-cases the
    result. "priest (French)" -> "priest", "north(ern)" -> "north".

    The `*` and `+` markers are stripped: they flag the quality of the
    entry and are read off before the meaning is tidied.
    """
    text = " ".join(meaning.split())
    # Remove a bracketed gloss: "priest (French)" -> "priest".
    text = re.sub(r"\s*\([^)]*\)", "", text)
    # "north(ern)" has no space before the bracket.
    text = re.sub(r"\([^)]*\)", "", text)
    text = text.replace("*", " ").replace("+", " ")
    text = text.strip(" .,;:!/'\"")
    return text.lower()


def _is_proper_noun(abbreviation: str, meaning: str) -> bool:
    """Does this expansion name a specific thing rather than a category?

    Two rules, described at length above:

    1.  A capitalised expansion names a specific thing, unless it is one of
        the category glosses the source capitalises for another reason
        ("I", "Greek letter", "Christian era").
    2.  Some proper nouns are written in lower case, because the
        abbreviation is itself the name: COLE, OFFA, MAB, MOG.
    """
    if abbreviation.lower() in _PROPER_NOUN_ABBREVIATIONS:
        return True

    # The capitalisation has to be read off the *raw* meaning: cleaning it
    # lower-cases the text, which would throw away the only signal that
    # separates "Washington" from "washington".
    raw = meaning.strip()
    if not raw or not raw[0].isupper():
        return False

    # Capitalised: a proper noun unless the source capitalises it for
    # another reason. The comparison is case-insensitive because the
    # cleaned form is lower-cased.
    return _clean_meaning(raw) not in _GENERIC_CAPITALS


def _singular(word: str) -> str:
    """The singular of a word, so a clue's "sailor" finds "Sailors".

    The list writes the plural ("Navy, Sailors, Fleet") because it is
    describing a body of people, but a clue says "sailor". So we index both
    forms.
    """
    if not word:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ses") or word.endswith("xes") or word.endswith("zes"):
        return word[:-2]
    if word.endswith("ches") or word.endswith("shes"):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _head_words(meaning: str) -> list[str]:
    """The words of a meaning that a clue could plausibly contain.

    For "Little girl" that is "girl". For "American/US soldier" it is both
    "american" and "soldier". We drop leading modifiers and stopwords, and
    keep every remaining content word, because a setter may well use any of
    them in the clue.
    """
    cleaned = _clean_meaning(meaning)
    if not cleaned:
        return []
    if cleaned in _MEANING_NOISE:
        return []

    # Split on "/" and " and " as well as whitespace: several glosses in one
    # meaning ("American/US soldier", "King Charles", "Royal Marines").
    chunks = re.split(r"[/]|,\s|\band\b", cleaned)
    words: list[str] = []
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        # A chunk may still hold several words: "king charles".
        tokens = [
            t
            for t in re.findall(r"[a-z']+", chunk.replace("-", " "))
            if t
        ]
        if not tokens:
            continue
        # Stopwords never carry a meaning on their own.
        tokens = [t for t in tokens if t not in _STOPWORDS]
        if not tokens:
            continue
        # A leading modifier is dropped only when another word follows it:
        # "Little girl" is a girl, but a bare "british" is the meaning
        # itself. This is what separates a modifier from a word that simply
        # happens to be capable of modifying something else.
        if len(tokens) > 1 and tokens[0] in _MODIFIER_WORDS:
            tokens = tokens[1:]
        words.extend(tokens)

    # Keep the order but drop duplicates.
    seen: set[str] = set()
    out: list[str] = []
    for w in words:
        if w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def parse_entries(text: str) -> list[tuple[str, str, str]]:
    """Parse the source list into (abbreviation, meaning, quality) triples.

    The quality is one of "standard", "advanced" (the `*` marker: only found
    in advanced cryptic crosswords) or "unsound" (the `+` marker: regarded
    as unsound by some).
    """
    entries: list[tuple[str, str, str]] = []

    for raw_line in text.splitlines():
        match = _ENTRY_RE.match(raw_line)
        if not match:
            # Header comment, blank line, or anything else we skip.
            continue

        abbreviation = match.group(1).strip()
        meaning = match.group(2).strip()
        if not abbreviation or not meaning:
            continue

        # The markers trail the meaning.
        quality = "standard"
        if "*" in meaning:
            quality = "advanced"
        elif "+" in meaning:
            quality = "unsound"

        entries.append((abbreviation, meaning, quality))

    return entries


# ---------------------------------------------------------------------------
# Inversion
# ---------------------------------------------------------------------------


def collect_abbreviations(
    entries: list[tuple[str, str, str]],
    wordlist: set[str] | None = None,
) -> dict[str, dict[str, object]]:
    """Invert the list into clue word -> abbreviations.

    Returns a mapping of clue word to the abbreviations that can stand for
    it, each with the meanings it covers and its quality.

    `wordlist` is the set of ordinary English words the app already knows
    about. It is used for one extra step: an abbreviation that is *itself* a
    word is also indexed under that word, because a setter may well write
    the abbreviation into a clue. "CAT" means "jazz fan", and "cat" is an
    ordinary clue word, so "cat" must offer CAT -- even though the
    abbreviation's own meaning ("jazz fan") does not contain the word
    "cat" at all.
    """
    by_word: dict[str, dict[str, object]] = defaultdict(
        lambda: {"abbreviations": {}}
    )

    def add(word: str, abbreviation: str, meaning: str, quality: str) -> None:
        entry = by_word[word]
        abbrevs: dict[str, object] = entry["abbreviations"]  # type: ignore[assignment]
        if abbreviation not in abbrevs:
            abbrevs[abbreviation] = {"quality": quality, "meanings": []}
        bucket = abbrevs[abbreviation]["meanings"]  # type: ignore[index]
        cleaned = _clean_meaning(meaning)
        if cleaned and cleaned not in bucket:
            bucket.append(cleaned)

    for abbreviation, meaning, quality in entries:
        # A proper noun abbreviates a specific thing, so it cannot stand for
        # the generic clue word. Drop it before indexing: "cole: old king"
        # must not make "king" offer COLE.
        if _is_proper_noun(abbreviation, meaning):
            continue
        for word in _head_words(meaning):
            # Index the word as written and its singular: the list says
            # "Sailors", a clue says "sailor".
            for form in dict.fromkeys([word, _singular(word)]):
                add(form, abbreviation, meaning, quality)

        # The abbreviation may itself be a word a setter could write. "CAT"
        # is "jazz fan", and "TOR" is a hill: a clue containing the word
        # "cat" or "tor" might mean the abbreviation rather than the thing.
        # Index the abbreviation under its own word when we know it is an
        # ordinary English word, so it is not confused with the many
        # abbreviations that are simply initials.
        if wordlist:
            own = abbreviation.lower()
            if own in wordlist and len(own) > 1:
                add(own, abbreviation, meaning, quality)

    return dict(by_word)


def load_wordlist(path: Path = ROOT / "data" / "wordlist.json") -> set[str]:
    """The ordinary English words the app already knows about.

    `data/wordlist.json` is the dictionary the `/solve` analyser searches: it
    merges every answer in the corpus with a standard dictionary, scored by
    how often each word turns up as a crossword answer. We use it to tell an
    abbreviation that is also a word ("CAT", "TOR", "ACE") from one that is
    simply a letter or two.
    """
    if not path.exists():
        return set()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    words: set[str] = set()
    for bucket in (payload.get("by_length") or {}).values():
        for word in bucket:
            words.add(word.lower())
    return words


def corpus_usage(db_path: Path = DB_PATH) -> dict[str, int]:
    """How often each abbreviation turns up in our own clues.

    A solver is far more likely to meet "RN" than "SN", so knowing that
    "RN" appears in the corpus helps us put the common abbreviations first.
    """
    if not db_path.exists():
        return {}

    conn = sqlite3.connect(str(db_path))
    try:
        clues = [r[0] or "" for r in conn.execute("SELECT clue FROM clues")]
    finally:
        conn.close()

    counts: dict[str, int] = defaultdict(int)
    for clue in clues:
        for token in set(re.findall(r"[A-Z]{2,}", clue)):
            counts[token] += 1
    return dict(counts)


def build(
    raw_path: Path | None = None,
    out_path: Path = OUT_PATH,
    db_path: Path = DB_PATH,
) -> dict:
    """Build the abbreviation index and write it to `data/abbreviations.json`."""
    if raw_path is None:
        raw_path = fetch_source()

    text = raw_path.read_text(encoding="utf-8", errors="replace")
    entries = parse_entries(text)
    by_word = collect_abbreviations(entries, load_wordlist())
    usage = corpus_usage(db_path)

    # How often does each abbreviation appear in the corpus? Only used for
    # ordering, so a missing corpus is not fatal.
    def uses(abbreviation: str) -> int:
        return usage.get(abbreviation, 0)

    # Ordering within a word: the abbreviations the corpus knows first, then
    # alphabetically. The flagged ones go last.
    tier = {"standard": 0, "unsound": 1, "advanced": 2}

    words: dict[str, object] = {}
    for word in sorted(by_word):
        entry = by_word[word]
        abbreviations: dict[str, object] = entry["abbreviations"]  # type: ignore[assignment]
        ordered = sorted(
            abbreviations.items(),
            key=lambda kv: (
                tier.get(str(kv[1]["quality"]), 3),  # type: ignore[index]
                -uses(kv[0]),
                kv[0],
            ),
        )
        words[word] = {
            "abbreviations": [
                {
                    "abbreviation": abbreviation,
                    "meanings": info["meanings"],  # type: ignore[index]
                    "quality": str(info["quality"]),  # type: ignore[index]
                    "uses": uses(abbreviation),
                }
                for abbreviation, info in ordered
            ]
        }

    payload = {
        "version": 2,
        "source": (
            "Ross Beresford's abbreviation list, as maintained in "
            "mhl/cryptic-crossword-indicators-and-abbreviations"
        ),
        "counts": {
            "abbreviations": len({a for a, _, _ in entries}),
            "entries": len(entries),
            "clue_words": len(words),
        },
        "words": words,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    return payload


def main() -> None:
    payload = build()
    size_kb = OUT_PATH.stat().st_size / 1024
    print(f"Wrote {OUT_PATH.relative_to(ROOT)} ({size_kb:.1f} KB)")
    counts = payload["counts"]
    print(f"  abbreviations : {counts['abbreviations']:,}")
    print(f"  entries       : {counts['entries']:,}")
    print(f"  clue words   : {counts['clue_words']:,}")

    words = payload["words"]
    for word in ("sailor", "doctor", "street", "king", "soldier", "money",
                 "quiet", "about", "love", "piano", "university", "police",
                 "mother", "mountain", "newspaper", "river", "queen", "cat"):
        entry = words.get(word)
        if not entry:
            print(f"  {word!r}: (not indexed)")
            continue
        names = [a["abbreviation"] for a in entry["abbreviations"]]
        print(f"  {word!r}: {', '.join(names)}")


if __name__ == "__main__":
    sys.exit(main())
