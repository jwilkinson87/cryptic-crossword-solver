"""
Build a curated "potential indicators" vocabulary.

The point of this file is to answer a question a solver actually has while
working on a clue: "which words in this clue might be telling me *how* to
build the answer?"

Two different kinds of evidence can tell us that.

1.  **The setter's own word for the device.** Every annotation in the corpus
    is written by a human setter, and when they say "anagram" or "around"
    they are naming the device they used. The `devices.indicator` column
    stores exactly that phrase, so it is a curated, high-precision list of
    indicator vocabulary: `anagram` (824 uses), `around` (392), `reversed`
    (319), `inside` (380), `minus` (199) and so on.

2.  **Words that statistically point at a device.** Setters use some words
    far more often than chance when a given device is in play. "Terribly",
    "somehow" and "badly" cluster around anagrams; "returning" and
    "flipping" around reversals. We find these by scoring each clue word
    by how much more often it appears with a device than in the corpus at
    large.

Both sources are noisy in different ways, so we keep them apart: the
setter's own words are shown as *phrases* (they are trustworthy), and the
statistical associations are shown as *single words* (they are suggestive).
Neither is presented as the answer.

The output is `data/indicators.json`, a small file that the web app reads.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "clues.db"
OUT_PATH = ROOT / "data" / "indicators.json"

# --- Tuning ----------------------------------------------------------------

# Minimum number of clues a phrase must appear in before we trust it as a
# genuine piece of indicator vocabulary.
MIN_PHRASE_USES = 3

# A statistical word association needs enough evidence to mean anything.
#
# We score a word by pointwise mutual information: how much more often it
# appears in this device's clues than in the corpus at large, damped by
# how much evidence there is. PMI alone rewards rare coincidences, so we
# also require a minimum number of occurrences and a minimum PMI.
MIN_WORD_COUNT = 4        # must co-occur with the device at least this often
MIN_WORD_DF = 8          # must appear in at least this many distinct clues

# We keep two tiers of statistical word. A word we are confident about is
# shown whether or not it appears in the clue, because it is a good clue
# to what the setter might be doing. A word we are less sure about is
# only shown when it actually appears in the clue, where the evidence is
# far stronger than the aggregate statistics.
#
# The thresholds were chosen by scoring both tiers against a hand-written
# list of known indicator vocabulary: a floor of 1.2 keeps almost every
# genuine indicator, while 1.6 keeps nearly all of the false positives
# out.
TIER_STRONG_PMI = 1.6
TIER_WEAK_PMI = 1.1

# Devices that are signalled by the *absence* of an indicator. A charade
# reads as two or more definitions side by side; a double definition is
# exactly that. Looking for indicator words for them is meaningless, and
# the statistics produce pure noise, so we skip them.
NO_INDICATOR_DEVICES = {"charade", "double_definition"}

# A handful of statistical hits are coincidences rather than indicator
# vocabulary: words whose over-representation comes from the puzzles they
# happen to appear in rather than from the device itself. We found these
# by reading the lists and checking the clues they came from.
_NOISE_WORDS = {
    "university", "green", "india", "republican", "land", "boy",
    "setter", "father", "religious", "singer", "course", "non", "lot",
    "piece", "popular", "trousers", "section", "element", "characters",
    "members", "kitchen", "houses", "part", "found", "some", "from",
    "ticket", "writer", "thought", "german", "working", "ignored",
    "reveal", "bits", "now", "every", "off", "went", "might", "who",
    "breakfast", "butter", "park", "attractive", "quickly", "plants",
    "paid", "fish", "water", "feature", "car", "board", "break", "find",
    "sweet", "friend", "class", "food", "book", "music", "ours",
}

# Cap on how many statistical words we keep per device.
MAX_WORDS_PER_DEVICE = 50

# Cap on how many phrases we keep per device.
MAX_PHRASES_PER_DEVICE = 25

# Spelling errors that turn up in the corpus annotations. These are noise;
# the corrected form is kept instead.
_TYPO_FIXES = {
    "reversaal": "reversal",
    "reversl": "reverse",
    "reversall": "reversal",
}

# Common English words that carry no signal as an indicator.
#
# A word like "about" or "one" can show a startlingly high lift for a
# device simply because it is everywhere in English — the lift filter
# alone does not remove them, because "about" really does appear more in
# container clues than chance would predict. A solver gains nothing from
# being told that "one" might signal a charade, so we drop the commonest
# words outright and rely on the statistical filter for the rest.
_STOPWORDS = {
    "a", "able", "about", "above", "across", "after", "again", "against",
    "all", "almost", "along", "already", "also", "always", "am", "among",
    "an", "and", "another", "any", "anyone", "anything", "are", "around",
    "as", "at", "away", "back", "be", "because", "been", "before", "being",
    "below", "beside", "besides", "between", "beyond", "both", "but", "by",
    "came", "can", "cannot", "could", "did", "do", "does", "doing", "done",
    "down", "during", "each", "either", "else", "enough", "even", "ever",
    "every", "everyone", "everything", "except", "far", "few", "first",
    "for", "found", "from", "further", "get", "gets", "give", "given",
    "go", "goes", "going", "gone", "good", "got", "had", "has", "have",
    "having", "he", "her", "here", "hers", "him", "his", "how", "however",
    "i", "if", "in", "inside", "into", "is", "it", "its", "just", "keep",
    "kind", "know", "last", "least", "less", "let", "like", "likely",
    "little", "long", "look", "made", "make", "many", "may", "maybe", "me",
    "might", "mine", "more", "most", "much", "must", "my", "near", "need",
    "never", "new", "next", "no", "none", "nor", "not", "now", "of", "off",
    "often", "on", "once", "one", "only", "onto", "or", "other", "others",
    "our", "out", "outside", "over", "own", "part", "parts", "perhaps",
    "place", "please", "point", "put", "quite", "rather", "right", "said",
    "same", "say", "says", "see", "seen", "sees", "several", "shall",
    "she", "should", "since", "so", "some", "someone", "something",
    "sometimes", "soon", "still", "such", "take", "taken", "than", "that",
    "the", "their", "them", "then", "there", "these", "they", "thing",
    "things", "think", "this", "those", "though", "three", "through",
    "thus", "time", "times", "to", "together", "too", "toward", "towards",
    "under", "until", "up", "upon", "us", "use", "used", "very", "want",
    "was", "way", "we", "well", "were", "what", "when", "where", "whether",
    "which", "while", "who", "whom", "whose", "why", "will", "with",
    "within", "without", "would", "yet", "you", "your",
}

# Words that are pure noise in a specific sense: they name the mechanism
# rather than indicating it, or they are bookkeeping terms the setters
# use in their annotations.
_JUNK_WORDS = {
    "part", "word", "words", "letter", "letters", "answer", "clue",
    "shakespeare", "shakespearean", "acrostic",
}

# Phrases are the setters' own words for the device, so we trust them even
# when they are ordinary English words. "without" is a deletion indicator;
# "inside" is an insertion indicator; "hold" is a container indicator. The
# only phrases we reject are those made entirely of bookkeeping terms.
_JUNK_PHRASE_WORDS = _JUNK_WORDS | {
    "the", "a", "an", "of", "and", "or", "in", "on", "at", "to", "for",
    "is", "it", "its", "be", "are", "was", "were", "with", "by", "from",
    "as", "that", "this", "these", "those", "some", "any", "one", "two",
}

_WORD_RE = re.compile(r"[A-Za-z]+")


# --- Helpers ----------------------------------------------------------------


def _clean_phrase(phrase: str) -> str:
    """Normalise an indicator phrase: fix typos, tidy whitespace."""
    text = " ".join(phrase.split()).strip(" .,;:!?'\"")
    if not text:
        return ""
    return _TYPO_FIXES.get(text.lower(), text)


def _is_junk_phrase(phrase: str) -> bool:
    """True if the phrase tells a solver nothing on its own.

    The setters' own words are trustworthy by construction, so we only
    reject phrases made entirely of grammatical filler.
    """
    tokens = [t.lower() for t in _WORD_RE.findall(phrase)]
    if not tokens:
        return True
    return all(t in _JUNK_PHRASE_WORDS for t in tokens)


def _device_self_words(kind: str) -> set[str]:
    """Words that merely name the device, so they tell a solver nothing."""
    base = {
        "anagram": {"anagram", "anagrams", "anagrammed", "anagramming"},
        "reversal": {"reversal", "reversed", "reverse", "reversing", "backwards"},
        "hidden": {"hidden", "concealed"},
        "container": {"container", "containering"},
        "insertion": {"insertion", "inserted", "inserting"},
        "deletion": {"deletion", "deleted", "deleting"},
        "homophone": {"homophone", "homophones"},
        "alternation": {"alternation", "alternate", "alternating", "alternately"},
        "charade": {"charade"},
        "double_definition": {"dd", "definition", "definitions"},
        "crucible": {"crucible"},
        "appearance": {"appearance", "appear", "appears"},
        "before_after": {},
    }
    return base.get(kind, set())


def _device_label(kind: str) -> str:
    """Human-readable name for a device id."""
    return {
        "anagram": "Anagram",
        "reversal": "Reversal",
        "hidden": "Hidden",
        "container": "Container",
        "insertion": "Insertion",
        "deletion": "Deletion",
        "homophone": "Homophone",
        "alternation": "Alternation",
        "charade": "Charade",
        "double_definition": "Double definition",
        "crucible": "Crucible",
        "appearance": "Appearance",
        "before_after": "Before / after",
    }.get(kind, kind.replace("_", " ").capitalize())


# --- Source 1: the setter's own indicator phrase ----------------------------


def collect_phrases(conn: sqlite3.Connection) -> dict[str, list[dict]]:
    """Pull indicator phrases from the `devices` table.

    These are the setter's own words for the device, so they are the most
    trustworthy thing we have. We group by device, merge case variants
    ("Hidden" and "hidden" are the same word), and drop anything that is
    obviously a spelling error or a generic word.

    We also count how often each phrase appears in an actual clue, because
    that tells us two different things apart:

    * "around", "without", "inside" appear in clues, so they are words a
      solver might meet in the wild.
    * "anagram", "dd", "deletion" almost never appear in clues — they are
      the setter naming the device in their notes. They are still useful
      vocabulary to learn, but they are not words to look for.
    """
    rows = conn.execute(
        "SELECT kind, indicator FROM devices WHERE indicator != '' AND indicator IS NOT NULL"
    ).fetchall()

    raw: dict[str, Counter] = defaultdict(Counter)
    for kind, indicator in rows:
        phrase = _clean_phrase(indicator)
        if not phrase or _is_junk_phrase(phrase):
            continue
        raw[kind][phrase.lower()] += 1

    # How often each candidate phrase turns up in a clue.
    clue_texts = [
        (r["clue"] or "").lower()
        for r in conn.execute("SELECT clue FROM clues").fetchall()
    ]

    def clue_uses(phrase: str) -> int:
        if " " in phrase:
            return sum(1 for c in clue_texts if phrase in c)
        pattern = re.compile(rf"\b{re.escape(phrase)}\b")
        return sum(1 for c in clue_texts if pattern.search(c))

    out: dict[str, list[dict]] = {}
    for kind, counter in raw.items():
        entries = []
        for phrase, count in counter.most_common(MAX_PHRASES_PER_DEVICE):
            if count < MIN_PHRASE_USES:
                continue
            entries.append(
                {
                    "phrase": phrase,
                    "uses": count,
                    "inClues": clue_uses(phrase),
                }
            )
        if entries:
            out[kind] = entries
    return out


# --- Source 2: statistical word associations ---------------------------------


def collect_words(conn: sqlite3.Connection) -> dict[str, list[dict]]:
    """Find clue words that point at a device more often than chance.

    For each device we count how many clues contain each word, then compare
    that with how often the word appears across all clues, and keep the
    words whose over-representation is strongest.
    """
    clue_text: dict[int, str] = {}
    for cid, clue in conn.execute("SELECT id, clue FROM clues").fetchall():
        clue_text[cid] = clue or ""

    # Distinct clues per device, and the words appearing in them.
    device_clue_ids: dict[str, set[int]] = defaultdict(set)
    for kind, clue_id in conn.execute("SELECT kind, clue_id FROM devices").fetchall():
        device_clue_ids[kind].add(clue_id)

    total_clues = max(1, len(clue_text))

    # word -> set of clue ids (whole corpus)
    word_ids: dict[str, set[int]] = defaultdict(set)
    for cid, text in clue_text.items():
        for w in {w.lower() for w in _WORD_RE.findall(text) if len(w) > 2}:
            word_ids[w].add(cid)

    out: dict[str, list[dict]] = {}
    for kind, ids in device_clue_ids.items():
        if kind in NO_INDICATOR_DEVICES:
            continue
        n_device = len(ids)
        if n_device < 20:
            # Too few clues to say anything sensible.
            continue

        # word -> number of those device clues containing it
        device_word_count: Counter = Counter()
        for cid in ids:
            text = clue_text.get(cid, "")
            for w in {w.lower() for w in _WORD_RE.findall(text) if len(w) > 2}:
                device_word_count[w] += 1

        scored: list[tuple[float, str, int, float]] = []
        for w, count in device_word_count.items():
            if w in _STOPWORDS:
                continue
            if count < MIN_WORD_COUNT:
                continue
            df = len(word_ids.get(w, ()))
            if df < MIN_WORD_DF:
                continue
            # How often the word appears in this device's clues, against
            # how often it appears across the whole corpus.
            p_in_device = count / n_device
            p_corpus = df / total_clues
            if p_corpus <= 0 or p_in_device <= p_corpus:
                continue
            pmi = math.log(p_in_device / p_corpus)
            if pmi < TIER_WEAK_PMI:
                continue
            # Damp by the evidence, so a strong ratio on 5 clues does not
            # beat a strong ratio on 30.
            score = pmi * math.log(1 + count)
            lift = p_in_device / p_corpus
            tier = "strong" if pmi >= TIER_STRONG_PMI else "weak"
            scored.append((score, w, count, lift, tier))

        scored.sort(reverse=True)
        entries = [
            {
                "word": w,
                "count": count,
                "lift": round(lift, 2),
                "tier": tier,
            }
            for _score, w, count, lift, tier in scored[:MAX_WORDS_PER_DEVICE]
            if w not in _device_self_words(kind) and w not in _NOISE_WORDS
        ]
        if entries:
            out[kind] = entries
    return out


# --- Build -------------------------------------------------------------------


def build(db_path: Path = DB_PATH, out_path: Path = OUT_PATH) -> dict:
    """Build the indicator vocabulary and write it to `data/indicators.json`."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    phrases = collect_phrases(conn)
    words = collect_words(conn)

    # How many clues use each device at all.
    device_counts = {
        row["kind"]: row["n"]
        for row in conn.execute(
            "SELECT kind, COUNT(DISTINCT clue_id) AS n FROM devices GROUP BY kind"
        )
    }

    conn.close()

    devices = {}
    for kind in sorted(set(phrases) | set(words)):
        devices[kind] = {
            "label": _device_label(kind),
            "clues": device_counts.get(kind, 0),
            "phrases": phrases.get(kind, []),
            "words": words.get(kind, []),
        }

    # Devices that are signalled by the absence of an indicator. A charade
    # reads as two or more definitions side by side; a double definition is
    # exactly that. We record them so the app can explain why they are
    # missing, but we look for no indicator words for them.
    for kind in sorted(NO_INDICATOR_DEVICES):
        devices.setdefault(
            kind,
            {
                "label": _device_label(kind),
                "clues": device_counts.get(kind, 0),
                "phrases": [],
                "words": [],
                "noIndicator": True,
            },
        )

    payload = {
        "version": 1,
        "source": "derived from the corpus annotations (ODbL-1.0)",
        "counts": {
            "devices": len(devices),
            "phrases": sum(len(d["phrases"]) for d in devices.values()),
            "words": sum(len(d["words"]) for d in devices.values()),
        },
        "devices": devices,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    return payload


def main() -> None:
    payload = build()
    c = payload["counts"]
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.1f} KB)")
    print(f"  devices : {c['devices']}")
    print(f"  phrases : {c['phrases']}")
    print(f"  words   : {c['words']}")
    for kind, d in payload["devices"].items():
        print(f"\n{d['label']} ({d['clues']} clues)")
        print("  phrases: " + ", ".join(p["phrase"] for p in d["phrases"][:10]))
        print("  words  : " + ", ".join(
            f"{w['word']}({w['lift']}x)" for w in d["words"][:12]))


if __name__ == "__main__":
    main()
