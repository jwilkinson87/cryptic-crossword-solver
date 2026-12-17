"""
The wordplay taxonomy and lesson content.

Cryptic wordplay falls into a small number of standard devices. Each has a
name, a plain-English explanation, and a worked example drawn from the
dataset. The `indicators` table in the original dataset
(https://github.com/eigenfoo/cryptics) used the same eight device names.
"""

from __future__ import annotations

# --- Device identifiers ----------------------------------------------------

ANAGRAM = "anagram"
REVERSAL = "reversal"
HIDDEN = "hidden"
CONTAINER = "container"
INSERTION = "insertion"
DELETION = "deletion"
HOMOPHONE = "homophone"
ALTERNATION = "alternation"
CHARADE = "charade"
DOUBLE_DEFINITION = "double_definition"
CRUCIBLE = "crucible"
APPEARANCE = "appearance"
BEFORE_AFTER = "before_after"

# Device groups, used for grouping in the UI.
GROUPS: dict[str, str] = {
    ANAGRAM: "rearrangement",
    REVERSAL: "rearrangement",
    HIDDEN: "rearrangement",
    ALTERNATION: "rearrangement",
    CRUCIBLE: "rearrangement",
    CONTAINER: "containment",
    INSERTION: "containment",
    DELETION: "containment",
    CHARADE: "word-building",
    DOUBLE_DEFINITION: "word-building",
    APPEARANCE: "word-building",
    BEFORE_AFTER: "word-building",
    HOMOPHONE: "sound",
}

GROUP_LABELS = {
    "rearrangement": "Rearranging letters",
    "containment": "Fitting words together",
    "word-building": "Building the answer",
    "sound": "Sounds alike",
    "general": "General techniques",
}


# --- Lesson content --------------------------------------------------------
#
# `explain` is written for someone learning cryptic crosswords: plain English,
# no jargon assumed.

LESSONS: dict[str, dict] = {
    ANAGRAM: {
        "name": "Anagram",
        "group": "rearrangement",
        "summary": "Rearrange the letters of the fodder to get the answer.",
        "explain": (
            "An anagram indicator tells you to rearrange the letters of a "
            "word or phrase (the 'fodder') to produce the answer. The fodder "
            "and the answer always contain exactly the same letters."
        ),
        "look_for": [
            "mixed, confused, wild, out (as in 'wildly rearranged')",
            "shaking, tumbling, stirring",
            "thrown together, jumbled",
            "'rearranged', 'in a new order', 'confused'",
        ],
        "example": "Example: 'Wild confusion in the orchestra pits (8)' → STRUCTURE.",
    },
    REVERSAL: {
        "name": "Reversal",
        "group": "rearrangement",
        "summary": "Read the fodder backwards.",
        "explain": (
            "A reversal indicator tells you to read the fodder from right to "
            "left. The answer is the reversed form of the fodder, letter for "
            "letter."
        ),
        "look_for": [
            "backwards, reversed, turned around",
            "'going back', 'retreating', 'in reverse'",
            "'returning', 'recalling'",
            "'confused', 'in a spin', 'about turn'",
        ],
        "example": (
            "Example: 'Back yard fencing weak and sagging (6)' → DROOPY. "
            "'YD' (yard, backwards) contains 'POOR' (weak)."
        ),
    },
    HIDDEN: {
        "name": "Hidden",
        "group": "rearrangement",
        "summary": "The answer is hidden in the clue, in consecutive letters.",
        "explain": (
            "The answer is spelled out by a run of consecutive letters inside "
            "the clue itself. There is no fodder to rearrange — the letters "
            "are simply sitting there."
        ),
        "look_for": [
            "hidden, concealed, tucked away",
            "'in part of the clue', 'inside'",
            "'not seen', 'out of sight'",
        ],
        "example": (
            "Example: 'SomeHIdeous crime' hides HIDEOUS — usually signalled "
            "by a word like 'hidden' or 'partly seen'."
        ),
    },
    CONTAINER: {
        "name": "Container",
        "group": "containment",
        "summary": "One word or phrase is put inside another.",
        "explain": (
            "A container indicator tells you to place one piece of wordplay "
            "inside another. The outer piece usually provides the first and "
            "last letters, the inner piece the middle."
        ),
        "look_for": [
            "holding, containing, carrying, housing",
            "around, surrounding, outside of",
            "'embraces', 'encloses', 'packs'",
        ],
        "example": (
            "Example: 'Charge to pack knick-knacks hurriedly (7)' → AGITATO. "
            "'AGIO' (charge) contains 'TAT' (knick-knacks)."
        ),
    },
    INSERTION: {
        "name": "Insertion",
        "group": "containment",
        "summary": "One word or phrase is put inside another.",
        "explain": (
            "Like a container, but the indicator makes the direction explicit: "
            "the inner piece is inserted into the outer one. Sometimes only "
            "the first or last letter of the outer word is used."
        ),
        "look_for": [
            "inserted in, put into, placed inside",
            "entering, going into, invading",
            "'dropped into', 'pushed into'",
        ],
        "example": (
            "Example: 'Foreign letter coming in is the French letter (7)' → "
            "EPISTLE. 'PI' (foreign letter) inserted into 'ESTLE'."
        ),
    },
    DELETION: {
        "name": "Deletion",
        "group": "containment",
        "summary": "Take some letters away from a word.",
        "explain": (
            "A deletion indicator tells you to remove part of the fodder to "
            "leave the answer. The missing letters are usually indicated "
            "somewhere in the clue."
        ),
        "look_for": [
            "without, missing, lacking",
            "removing, deleting, dropping",
            "'after', 'once gone', 'minus'",
            "'headless', 'endless', 'gutted'",
        ],
        "example": (
            "Example: 'Back yard fencing weak and sagging (6)' — 'YARD' "
            "with 'AR' (fencing = ironmongery) removed gives 'YD'."
        ),
    },
    HOMOPHONE: {
        "name": "Homophone",
        "group": "sound",
        "summary": "A word that sounds the same as the answer but is spelled differently.",
        "explain": (
            "The clue points at a word that merely sounds like the answer. "
            "The answer is a different word, spelled differently, but "
            "pronounced the same."
        ),
        "look_for": [
            "sounds like, in sound, by ear",
            "'heard as', 'audibly'",
        ],
        "example": (
            "Example: 'We hear the sound of gunfire (6)' → OUTFIRES."
        ),
    },
    ALTERNATION: {
        "name": "Alternation",
        "group": "rearrangement",
        "summary": "Take every other letter of the fodder.",
        "explain": (
            "An alternation indicator tells you to take alternate letters — "
            "usually every other one — from the fodder. Sometimes it applies "
            "to just one half of the fodder."
        ),
        "look_for": [
            "alternately, every other letter",
            "odd letters, even letters",
            "regularly, at intervals, intermittently",
        ],
        "example": (
            "Example: 'Regularly cut bread unevenly (7)' → BUTTERED, "
            "taking alternate letters of 'BREAD UNEVENLY'."
        ),
    },
    CHARADE: {
        "name": "Charade",
        "group": "word-building",
        "summary": "Build the answer from pieces, each clued separately.",
        "explain": (
            "A charade splits the answer into parts, each of which is clued "
            "in turn. The parts are concatenated in order to make the "
            "answer. Charades are the most common device in British "
            "crosswords."
        ),
        "look_for": [
            "no indicator at all — the clue simply reads as two or more definitions",
            "commas separating the parts",
        ],
        "example": (
            "Example: 'Put a stop to Rugby's foul school leader (5,2,3,4)' → "
            "KNOCK ON THE HEAD. 'KNOCK ON' is the Rugby foul, 'THE HEAD' the "
            "school leader."
        ),
    },
    DOUBLE_DEFINITION: {
        "name": "Double definition",
        "group": "word-building",
        "summary": "Two definitions of the same answer, with no wordplay.",
        "explain": (
            "Both halves of the clue define the answer independently. There is "
            "no fodder and no indicator — the clue is simply two definitions "
            "in one."
        ),
        "look_for": [
            "no indicator; often a comma or 'or' between two definitions",
        ],
        "example": (
            "Example: 'Foot of the mountain, and a pig's snout (4)' → TARN / "
            "with the other reading."
        ),
    },
    APPEARANCE: {
        "name": "Appearance",
        "group": "word-building",
        "summary": "The answer appears in the clue, but not in consecutive letters.",
        "explain": (
            "The answer's letters are scattered through the clue, not in one "
            "contiguous run. Sometimes the indicator is a word meaning "
            "'shows' or 'seen'."
        ),
        "look_for": [
            "seen, showing, displayed, glimpsed",
            "'cropped', 'displayed', 'in view'",
        ],
        "example": "Example: the answer's letters appear, in order, spread through the clue.",
    },
    BEFORE_AFTER: {
        "name": "Before / after",
        "group": "word-building",
        "summary": "Put one part of a word before or after another.",
        "explain": (
            "The answer is formed by placing one piece of wordplay before or "
            "after another, usually with a shared letter between them."
        ),
        "look_for": [
            "'before', 'after', 'preceding', 'following'",
            "'entering', 'exiting'",
        ],
        "example": "Example: 'Head of the class, then the end of term (8)'.",
    },
    CRUCIBLE: {
        "name": "Crucible",
        "group": "rearrangement",
        "summary": "Take letters out of one word and put them into another.",
        "explain": (
            "A 'crucible' takes letters out of one fodder word and adds them "
            "to another, in the same way a crucible melts one metal into "
            "another."
        ),
        "look_for": ["'in place of', 'instead of'"],
        "example": "Example: letters moved from one word into another.",
    },
}


def all_lesson_groups() -> list[tuple[str, list[str]]]:
    """Return [(group_key, [device ids])] in a stable display order."""
    order = ["rearrangement", "containment", "word-building", "sound"]
    out: list[tuple[str, list[str]]] = []
    for g in order:
        devices = [d for d, gg in GROUPS.items() if gg == g]
        if devices:
            out.append((g, devices))
    return out
