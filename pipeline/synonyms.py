"""Build a crossword-answer thesaurus from the public crosswords dataset.

Crossbar's "Possible wordplay elements" panel is not a general English
thesaurus: it groups *published crossword answers* by the definition they
share.  Given "girl" it lists ABIGAIL, ADA, ADELE, AGATHA ... and given
"city" it lists ABADAN, ABERDEEN, ACCRA ...

We reproduce that by reading the public `jeggers/crosswords` dataset
(ODbL-1.0, 660k clues, 511k of them carrying a definition), grouping the
answers by definition, and indexing those groups by the individual words
inside the definition so that a solver who types a single word can find
the relevant groups.

The output is a compact JSON document written to `data/synonyms.json`
which the web app mounts alongside the clue database.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "raw" / "jeggers_crosswords.csv"
OUT_PATH = ROOT / "data" / "synonyms.json"

# A definition we are willing to index: short enough to be a real gloss,
# free of the punctuation that marks a full sentence.
_DEFINITION_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 ,'&/()\-]*$")
_MAX_DEFINITION_LEN = 48
# Words that carry no signal when used as an index key.
_STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or",
    "by", "with", "from", "as", "is", "it", "its", "s", "some", "any",
    "one", "two", "he", "she", "they", "we", "you", "his", "her", "their",
}
_WORD_RE = re.compile(r"[A-Za-z]+")

# ---------------------------------------------------------------------------
# Definition quality
#
# The `definition` column in this dataset is the setter's *underlined* part of
# the clue, not a clean semantic definition.  It is very often a piece of
# wordplay fodder or a grammatical filler rather than a description of the
# answer:
#
#   "Alfred leaves one country for another" (7) = AUSTRIA   def: "another"
#   "citizen of another country" (7)            = ISRAELI   def: "citizen of another country"
#   "Charge to pack knick-knacks hurriedly" (7) = AGITATO   def: "hurriedly"
#
# So "another" would otherwise be reported as a synonym of AUSTRIA, ISRAELI,
# BANANAS, CHICAGO and friends, when all that has happened is that the word
# appears somewhere in the underlined span.
#
# Two rules clean this up:
#
#   1.  A definition that is *only* a determiner, pronoun or adverb is not a
#       definition at all ("another", "this", "Many", "hurriedly").
#   2.  A definition that *contains* the word but where the word is not the
#       head of the phrase is a weak match -- "citizen of another country"
#       mentions "another" but is really about "country".
#
# The head of a phrase is its last significant word, so "another country" has
# the head "country" and "another" alone has the head "another".
# ---------------------------------------------------------------------------

# Determiners and pronouns that can stand alone as a definition only by
# accident.  These are dropped entirely.
_DETERMINERS = {
    "a", "an", "the", "this", "that", "these", "those", "one", "another",
    "other", "some", "any", "every", "each", "either", "neither", "much",
    "many", "more", "most", "such", "all", "both", "no", "of", "in", "on",
    "at", "to", "for", "and", "or", "by", "with", "from", "as", "is", "it",
    "its", "s", "he", "she", "they", "we", "you", "his", "her", "their",
}
# A bare adverb is a fragment of the wordplay ("roguishly", "hurriedly").
_ADVERB_RE = re.compile(r"^[a-z]+ly$")


def _tokens(definition: str) -> list[str]:
    """Lower-cased word tokens of a definition."""
    return [w.lower() for w in _WORD_RE.findall(definition)]


def _head_word(definition: str) -> str | None:
    """The head of the phrase: its last word that is not a determiner.

    "another country" -> "country"
    "citizen of another country" -> "country"
    "a girl" -> "girl"
    """
    words = [w for w in _tokens(definition) if w not in _DETERMINERS]
    return words[-1] if words else None


def _is_filler_definition(definition: str) -> bool:
    """True when the definition is a grammatical fragment, not a description.

    Only single-word definitions can be judged this way: a multi-word phrase
    such as "very fast" is a perfectly good definition even though every word
    in it might otherwise look like filler.
    """
    words = _tokens(definition)
    if len(words) != 1:
        return False
    word = words[0]
    if word in _DETERMINERS:
        return True
    return bool(_ADVERB_RE.match(word))


def _definition_quality(definition: str, word: str) -> int:
    """How well does `word` express `definition`?  Higher is better.

    3  the definition *is* the word            ("girl", "another")
    2  the word is the head of the phrase      ("another country", "a girl")
    1  the word is inside the phrase but not the head ("citizen of another country")
    0  the word does not appear at all
    """
    words = _tokens(definition)
    if not words:
        return 0
    if words == [word]:
        return 3
    head = _head_word(definition)
    if head == word:
        return 2
    if word in words:
        return 1
    return 0


def _content_words(definition: str) -> list[str]:
    """The meaningful words of a definition, with determiners stripped."""
    return [w for w in _tokens(definition) if w not in _DETERMINERS]


def _is_indexed_match(definition: str, word: str, answer_count: int) -> bool:
    """Should `word` be offered as a synonym for the answers of `definition`?

    Two things have to be true.

    First, the word must *carry* the definition -- it must be the whole
    definition or head the phrase.  A word that merely appears somewhere in
    the middle is not the meaning:

        "one often finishing second"   -> the head is "second", not "finishing"
        "finishing on the road"         -> the head is "road"

    Second, the gloss must be convincing.  A definition shared by several
    answers ("girl" -> 246 names, "city" -> 320 cities) is a real category
    gloss and is always trusted.  A definition with a single answer is only
    trusted when it is short, because a long gloss can easily be about
    something else entirely while merely mentioning the word:

        "stops before finishing"        -> about stopping, not finishing
        "competitor finishing in the lowest place" -> about the competitor

    Returns True when the pair should be indexed.
    """
    if _definition_quality(definition, word) < 2:
        return False
    if answer_count >= 2:
        return True
    return len(_content_words(definition)) <= 3


def _clean_definition(text: str) -> str:
    """Normalise a definition into a tidy lookup key.

    Definitions are folded to lower case so that "Girl", "girl" and
    "GIRL" all land in the same group -- setters are inconsistent about
    capitalisation and the split would otherwise double up the answers.
    """
    text = (text or "").strip().strip(".").strip()
    text = re.sub(r"\s+", " ", text)
    return text.lower()


def _answer_key(answer: str) -> str:
    """Answers are stored upper case; multi-word answers use an underscore."""
    return re.sub(r"\s+", "_", (answer or "").strip().upper())


def _index_words(definition: str) -> list[str]:
    """The individual words of a definition, used as lookup keys."""
    words = [w.lower() for w in _WORD_RE.findall(definition)]
    return [w for w in words if len(w) > 1 and w not in _STOPWORDS]


def build(csv_path: Path = CSV_PATH, out_path: Path = OUT_PATH) -> dict:
    csv.field_size_limit(10**7)

    if not csv_path.exists():
        raise SystemExit(
            f"Missing {csv_path}.\n"
            "Download it with:\n"
            "  curl -L -o data/raw/jeggers_crosswords.csv \\\n"
            "    https://huggingface.co/datasets/jeggers/crosswords/resolve/main/crosswords.csv"
        )

    # definition -> set of answers
    groups: dict[str, set[str]] = defaultdict(set)
    # definition -> list of clues that use it (kept as a couple of examples)
    examples: dict[str, list[tuple[str, str]]] = defaultdict(list)

    rows = 0
    filler = 0
    with csv_path.open(newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            rows += 1
            definition = _clean_definition(row.get("definition") or "")
            answer = _answer_key(row.get("answer") or "")
            if not definition or not answer:
                continue
            if len(definition) > _MAX_DEFINITION_LEN:
                continue
            if not _DEFINITION_RE.match(definition):
                continue
            # "another", "this", "hurriedly" and friends are fragments of
            # the wordplay, not definitions.  Indexing them turns every
            # answer into a "synonym" of every determiner.
            if _is_filler_definition(definition):
                filler += 1
                continue
            groups[definition].add(answer)
            clue = (row.get("clue") or "").strip()
            if clue and len(examples[definition]) < 3:
                examples[definition].append((clue, answer))

    # Only keep definitions with more than one answer: a definition with a
    # single answer tells the solver nothing they did not already have.
    multi = {d: sorted(a) for d, a in groups.items() if len(a) > 1}

    # But a single-answer definition is still worth indexing for the
    # per-word view. Crossbar shows "party (2) DO UN" -- two-letter answers
    # that only ever appeared against a phrase such as "a wild party". Those
    # live in one-answer definitions, so we keep a second index that holds
    # every answer for any definition mentioning the word, no matter how
    # many answers the definition itself has.
    #
    # We also record, for every (word, definition) pair, how well the word
    # expresses the definition, so the UI can put "girl" (the definition
    # *is* "girl") above "citizen of another country" (which merely mentions
    # "another").
    #
    # The per-word index is gated on _is_indexed_match().  Without the gate
    # an answer is filed under every word that happens to appear anywhere in
    # its definition, which produces nonsense:
    #
    #   "One often finishing second" (10) = BRIDESMAID
    #
    # The word "finishing" is buried in the middle of that phrase -- the head
    # is "second" -- so BRIDESMAID is a synonym of "second", not of
    # "finishing".  Likewise TARMAC ("finishing on the road"), SILVER
    # ("fictional horse/reward for finishing second") and LOGGING_OFF
    # ("finishing session on keyboard") all belong under their own heads.
    word_answers: dict[str, set[str]] = defaultdict(set)
    word_quality: dict[str, dict[str, int]] = defaultdict(dict)
    weak = 0
    for definition, answers in groups.items():
        for word in _index_words(definition):
            quality = _definition_quality(definition, word)
            if _is_indexed_match(definition, word, len(answers)):
                word_answers[word].update(answers)
            else:
                weak += 1
            if quality > word_quality[word].get(definition, 0):
                word_quality[word][definition] = quality

    # Index by the words inside each definition.  The same gate applies: a
    # definition is only reachable through a word that actually carries it.
    by_word: dict[str, list[str]] = defaultdict(list)
    for definition in multi:
        for word in _index_words(definition):
            if not _is_indexed_match(definition, word, len(multi[definition])):
                continue
            if definition not in by_word[word]:
                by_word[word].append(definition)

    # Definitions whose answers are all the same length are the most useful,
    # so rank them: more answers first, then a shorter definition first.
    def _rank(definition: str) -> tuple[int, int, str]:
        answers = multi[definition]
        lengths = {len(a.replace("_", "")) for a in answers}
        return (-len(answers), len(definition), definition)

    word_index = {
        word: sorted(defs, key=_rank)
        for word, defs in sorted(by_word.items())
    }

    # Every answer for every definition mentioning the word, grouped by
    # length. This is what the per-word "synonyms" view shows.
    by_word_answers: dict[str, dict[str, list[str]]] = {}
    for word, answers in word_answers.items():
        buckets: dict[int, list[str]] = defaultdict(list)
        for answer in answers:
            length = len(answer.replace("_", ""))
            if length:
                buckets[length].append(answer)
        by_word_answers[word] = {
            str(length): sorted(buckets[length]) for length in sorted(buckets)
        }

    # word -> definition -> how well that definition expresses the word.
    # 3 = the definition is the word, 2 = the word heads the phrase,
    # 1 = the word merely appears in the phrase.
    quality_index = {
        word: dict(sorted(defs.items()))
        for word, defs in sorted(word_quality.items())
    }

    payload = {
        "version": 3,
        "source": "jeggers/crosswords (ODbL-1.0)",
        "counts": {
            "rows_read": rows,
            "definitions": len(multi),
            "definitions_multi_answer": len(multi),
            "answers": len({a for answers in multi.values() for a in answers}),
            "index_words": len(word_index),
            "word_answer_index": len(by_word_answers),
            "filler_definitions_dropped": filler,
            "weak_word_pairs_dropped": weak,
        },
        # definition -> answers
        "definitions": multi,
        # word -> definitions, best first
        "byWord": word_index,
        # word -> letter count -> every published answer clued with a
        # definition that the word *heads*.  This includes the short answers
        # that only ever appeared against a longer phrase, but excludes
        # answers whose definition merely mentions the word somewhere in the
        # middle (see _MIN_INDEX_QUALITY).
        "byWordAnswers": by_word_answers,
        # word -> definition -> match quality, so the UI can rank a real
        # definition above one that merely mentions the word.
        "quality": quality_index,
        # a few clues per definition, to give the UI something to show
        "examples": {
            d: examples.get(d, [])[:3]
            for d in multi
            if examples.get(d)
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))

    return payload["counts"]


def main() -> None:
    counts = build()
    size_mb = OUT_PATH.stat().st_size / (1024 * 1024)
    print(f"Wrote {OUT_PATH.relative_to(ROOT)} ({size_mb:.1f} MB)")
    print(f"  rows read            : {counts['rows_read']:,}")
    print(f"  definitions          : {counts['definitions']:,}")
    print(f"  distinct answers     : {counts['answers']:,}")
    print(f"  indexed words        : {counts['index_words']:,}")
    print(f"  filler defs dropped  : {counts['filler_definitions_dropped']:,}")
    print(f"  weak word pairs      : {counts['weak_word_pairs_dropped']:,}")
    payload = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    for word in ("girl", "city", "woman", "fast", "small", "party", "finishing"):
        defs = payload["byWord"].get(word, [])
        total = sum(len(payload["definitions"][d]) for d in defs[:20])
        lengths = payload["byWordAnswers"].get(word, {})
        counts = {k: len(v) for k, v in lengths.items()}
        print(f"  '{word}': {len(defs)} definitions, {total} answers")
        print(f"      by length: {counts}")


if __name__ == "__main__":
    sys.exit(main())
