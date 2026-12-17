"""Build the word list used by the solver page.

Two sources, merged:

* Words taken from the corpus itself — every clue answer we have scraped.
  These are the words that actually turn up in crosswords, so they are the
  most useful ones to suggest as fodder.
* The system dictionary (``/usr/share/dict/words``), which is much larger
  and covers ordinary vocabulary, but also contains a lot of rare material
  that would never appear in a British crossword.

Words are scored so the solver can show the most promising candidates first.
The score is a blend of:

* how often the word appears as a crossword answer in our corpus,
* how often the word appears in a clue (so the solver knows the setter
  might have used it as fodder),
* and a flat penalty for words that are suspiciously obscure.

The result is written to ``data/wordlist.json`` and read by the web app.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "clues.db"
OUT_PATH = ROOT / "data" / "wordlist.json"

SYSTEM_DICTARIES = [
    Path("/usr/share/dict/words"),
    Path("/usr/share/dict/web2"),
]

# Words are A-Z only. A few crossword answers contain an apostrophe
# ("don't") but those are not useful fodder, so we drop them.
WORD_RE = re.compile(r"^[A-Z]{2,20}$")

# Words that are in the dictionary but would never be fair crossword
# fodder. The dictionary is full of them.
OBSCURE_MARKERS = re.compile(
    r"(?:"
    r"^zy|^xyl|^xen|^pho|^tho|^rhag|^sar|^saur|^staur"
    r"|ae$|ism$|ist$|itis$|iasis$|urgy$|ology$"
    r"|aceae$|idae$|inae$|aceae"
    r")",
    re.IGNORECASE,
)

# A handful of genuinely common words that the heuristics above would
# otherwise penalise.
FORCE_COMMON = {
    "A", "AN", "AS", "AT", "BE", "BY", "DO", "GO", "HE", "IF", "IN", "IS",
    "IT", "ME", "MY", "NO", "OF", "ON", "OR", "SO", "TO", "UP", "US", "WE",
}


def _load_dictionary() -> set[str]:
    """Every plausible word in the system dictionary."""
    words: set[str] = set()
    for path in SYSTEM_DICTARIES:
        try:
            raw = path.read_text(errors="ignore")
        except OSError:
            continue
        for line in raw.splitlines():
            w = line.strip().upper()
            if WORD_RE.match(w):
                words.add(w)
    return words


def _corpus_answers(conn: sqlite3.Connection) -> Counter[str]:
    """How often each word appears as a whole crossword answer."""
    counts: Counter[str] = Counter()
    for (answer,) in conn.execute("SELECT answer FROM clues"):
        if not answer:
            continue
        # Split on the separators crossword answers use.
        for part in re.split(r"[\s\-/]+", answer.upper()):
            if WORD_RE.match(part):
                counts[part] += 1
    return counts


def _corpus_clue_words(conn: sqlite3.Connection) -> Counter[str]:
    """How often each word appears in a clue."""
    counts: Counter[str] = Counter()
    for (clue,) in conn.execute("SELECT clue FROM clues WHERE clue IS NOT NULL"):
        for w in re.findall(r"[a-zA-Z]+", clue.upper()):
            if WORD_RE.match(w):
                counts[w] += 1
    return counts


def _score(
    word: str,
    answer_counts: Counter[str],
    clue_counts: Counter[str],
    max_answers: int,
    max_clues: int,
) -> float:
    """Rank a word. Higher is more likely to be real crossword vocabulary."""
    score = 0.0

    # Appearing as a crossword answer is the strongest signal by far.
    n = answer_counts.get(word, 0)
    if n:
        # Saturating: the difference between 1 and 10 appearances matters
        # more than the difference between 10 and 100.
        score += 40.0 * (n / (n + 8.0))
        if n >= 3:
            score += 10.0

    # Appearing in clues is weaker evidence but still meaningful.
    m = clue_counts.get(word, 0)
    if m:
        score += 18.0 * (m / (m + 20.0))

    if word in FORCE_COMMON:
        score += 25.0

    # Short words get a flat boost. Two- and three-letter words are the
    # bread and butter of cryptic fodder, and there are so few of them
    # that keeping them costs nothing.
    if len(word) == 2:
        score += 12.0
    elif len(word) == 3:
        score += 6.0

    # Obscure material is penalised rather than removed, so that a rare
    # word still shows up when the letter pattern is very specific.
    if OBSCURE_MARKERS.search(word):
        score -= 30.0

    # A tiny penalty for very long words: they are rarely useful as
    # fodder, and they make for unwieldy output.
    if len(word) > 12:
        score -= 5.0

    return round(score, 3)


def build(
    db_path: Path = DB_PATH, out_path: Path = OUT_PATH
) -> dict:
    """Build the word list and write it to ``out_path``."""
    conn = sqlite3.connect(str(db_path))
    answer_counts = _corpus_answers(conn)
    clue_counts = _corpus_clue_words(conn)
    conn.close()

    dictionary = _load_dictionary()

    candidates = set(dictionary) | set(answer_counts)

    max_answers = max(answer_counts.values(), default=1)
    max_clues = max(clue_counts.values(), default=1)

    scored: list[tuple[str, float]] = []
    for word in candidates:
        s = _score(word, answer_counts, clue_counts, max_answers, max_clues)
        # Short words are always kept: there are only a few thousand of
        # them, they are cheap to store, and they are exactly what a
        # solver needs when the enumeration is short.
        if s <= 0 and len(word) > 3:
            continue
        scored.append((word, s))

    # Keep only the words that are plausibly useful. The tail of a
    # 100k-word dictionary contributes noise, not value.
    scored.sort(key=lambda pair: (-pair[1], -len(pair[0]), pair[0]))
    scored = scored[:60000]

    by_length: dict[int, list[str]] = {}
    for word, _ in scored:
        by_length.setdefault(len(word), []).append(word)

    payload = {
        "version": 1,
        "counts": {
            "total": len(scored),
            "from_corpus": len(answer_counts),
            "from_dictionary": len(dictionary),
        },
        # Words grouped by length, each already ranked best-first.
        "by_length": {str(k): v for k, v in sorted(by_length.items())},
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":")))

    return {
        "total": len(scored),
        "by_length": {k: len(v) for k, v in sorted(by_length.items())},
        "path": str(out_path),
        "bytes": out_path.stat().st_size,
    }


def main() -> int:
    result = build()
    print(f"Wrote {result['total']:,} words to {result['path']}")
    print(f"  ({result['bytes'] / 1_000_000:.1f} MB)")
    print("  by length:")
    for length, count in result["by_length"].items():
        print(f"    {length:>2}: {count:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
