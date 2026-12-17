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
    word_answers: dict[str, set[str]] = defaultdict(set)
    for definition, answers in groups.items():
        for word in _index_words(definition):
            word_answers[word].update(answers)

    # Index by the words inside each definition.
    by_word: dict[str, list[str]] = defaultdict(list)
    for definition in multi:
        for word in _index_words(definition):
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

    payload = {
        "version": 1,
        "source": "jeggers/crosswords (ODbL-1.0)",
        "counts": {
            "rows_read": rows,
            "definitions": len(multi),
            "definitions_multi_answer": len(multi),
            "answers": len({a for answers in multi.values() for a in answers}),
            "index_words": len(word_index),
            "word_answer_index": len(by_word_answers),
        },
        # definition -> answers
        "definitions": multi,
        # word -> definitions, best first
        "byWord": word_index,
        # word -> letter count -> every published answer clued with a
        # definition mentioning that word. This includes the short answers
        # that only ever appeared against a longer phrase.
        "byWordAnswers": by_word_answers,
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
    payload = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    for word in ("girl", "city", "woman", "fast", "small", "party"):
        defs = payload["byWord"].get(word, [])
        total = sum(len(payload["definitions"][d]) for d in defs[:20])
        lengths = payload["byWordAnswers"].get(word, {})
        counts = {k: len(v) for k, v in lengths.items()}
        print(f"  '{word}': {len(defs)} definitions, {total} answers")
        print(f"      by length: {counts}")


if __name__ == "__main__":
    sys.exit(main())
