/**
 * Clue analysis.
 *
 * Given a clue and the length of its answer, work out what could be going
 * on. This is the same idea as the Crossbar tool at eobar.org, but tied to
 * the corpus we already have: every suggestion can be checked against real
 * published clues.
 *
 * The solver never claims to have solved a clue. It lays out the pieces a
 * solver would look for and lets them decide.
 */

export type Group = {
  /** e.g. "3-4" */
  label: string;
  /** Individual word lengths, e.g. [3, 4] */
  lengths: number[];
  /** Total letters across the whole group. */
  total: number;
  /** True when the group is a single run of letters. */
  simple: boolean;
};

export type WordEntry = {
  word: string;
  score: number;
};

export type AnagramHit = {
  /** The clue fragment that produces the anagram. */
  source: string;
  /** The dictionary word it rearranges to. */
  word: string;
  /** The letters that were rearranged. */
  letters: string;
  /** How many times the word appears as an answer in the corpus. */
  corpusUses: number;
};

export type HiddenHit = {
  /** The letters found, as they appear in the clue. */
  text: string;
  /** Which group it could be. */
  group: string;
  /** True when the match reads backwards. */
  reversed: boolean;
};

export type GroupSuggestion = {
  group: Group;
  /** Fodder pieces that could fill each slot in the group. */
  slots: { length: number; candidates: WordEntry[] }[];
  /** True if the clue's own letters could be rearranged into the group. */
  anagramOfClue: boolean;
};

export type SynonymHit = {
  /** The definition the answers share. */
  definition: string;
  /** The answers, upper case, `_` between words. */
  answers: string[];
  /** How many of the answers match one of the enumeration groups. */
  matching: number;
  /** The enumeration groups the answers fit, e.g. ["5,5"]. */
  fits: string[];
  /** A couple of real clues that used this definition. */
  examples: { clue: string; answer: string }[];
};

/**
 * A word from the clue, and the published answers whose own definition
 * contains that word. This is the Crossbar "possible wordplay elements"
 * shape: one row per clue word, answers grouped by length.
 */
export type SynonymWord = {
  /** The clue word, as typed. */
  word: string;
  /** The definitions that contain this word. */
  definitions: SynonymHit[];
  /** Every answer for these definitions, grouped by letter count. */
  byLength: { length: number; answers: string[] }[];
  /**
   * The best match quality found for this word:
   * 3 = some definition *is* this word, 2 = the word heads a phrase,
   * 1 = the word only appears inside a phrase.
   */
  quality: number;
};

/**
 * A device that a word in the clue might be pointing at.
 */
export type IndicatorHint = {
  /** The device id, e.g. "anagram". */
  device: string;
  /** The device's display name, e.g. "Anagram". */
  label: string;
  /** How many corpus clues use this device. */
  clues: number;
  /**
   * The indicator phrase found in the clue, e.g. "around". Null when the
   * match came from a statistical word rather than a known phrase.
   */
  phrase: string | null;
  /** The clue word that triggered the hint. */
  word: string;
  /**
   * How sure we are:
   * - "phrase" - the word is a known indicator phrase for this device.
   * - "strong" - the word is a high-confidence statistical indicator.
   * - "weak"   - the word is a possible indicator; worth a glance only.
   */
  confidence: "phrase" | "strong" | "weak";
  /** How many corpus clues use this phrase or word. */
  uses: number;
};

/**
 * A word from the clue that can be abbreviated, and the recognised
 * abbreviations that could stand for it.
 */
export type AbbreviationHit = {
  /** The clue word, as typed. */
  word: string;
  /** The abbreviations for it, best first. */
  abbreviations: {
    /** The abbreviation itself, e.g. "AB". */
    abbreviation: string;
    /** The meanings it covers, e.g. ["seaman", "tar", "salt"]. */
    meanings: string[];
    /** How the crossword community regards this abbreviation. */
    quality: "standard" | "advanced" | "unsound";
    /** How often it appears in our own corpus of clues. */
    uses: number;
  }[];
};

export type Analysis = {
  clue: string;
  enumeration: string;
  groups: Group[];
  /** Every clue word, with its length. */
  clueWords: { word: string; length: number }[];
  anagrams: AnagramHit[];
  groupSuggestions: GroupSuggestion[];
  hidden: HiddenHit[];
  /** Words in the clue that are also complete answers of a usable length. */
  wholeAnswers: { word: string; length: number }[];
  /** Answer groups that share a definition with the clue's wording. */
  synonyms: SynonymHit[];
  /** Per-word synonyms: "party" -> every answer clued as some flavour of party. */
  synonymWords: SynonymWord[];
  /** Devices that words in the clue might be indicating. */
  indicatorHints: IndicatorHint[];
  /** Words in the clue that have recognised crossword abbreviations. */
  abbreviations: AbbreviationHit[];
};

/** Parse an enumeration such as "3-4,7" or "5,5" into groups. */
export function parseEnumeration(enumeration: string): Group[] {
  const groups: Group[] = [];
  for (const part of enumeration.split(",")) {
    const chunk = part.trim();
    if (!chunk) continue;
    const lengths = chunk
      .split("-")
      .map((n) => parseInt(n.trim(), 10))
      .filter((n) => Number.isFinite(n) && n > 0 && n < 40);
    if (!lengths.length) continue;
    groups.push({
      label: chunk,
      lengths,
      total: lengths.reduce((a, b) => a + b, 0),
      simple: lengths.length === 1,
    });
  }
  return groups;
}

/** Sorted letters of a string, for anagram comparison. */
export function signature(text: string): string {
  return text
    .replace(/[^a-z]/gi, "")
    .toUpperCase()
    .split("")
    .sort()
    .join("");
}

/** Strip the enumeration from the end of a clue, if present. */
export function stripEnumeration(clue: string): string {
  return clue.replace(/\s*\(\s*\d[\d,\s-]*\)\s*$/, "").trim();
}

/**
 * Is `candidate` a genuine rearrangement of `source`, or just a shuffle of the
 * letters that changes nothing useful?
 *
 * Cryptic setters rarely anagram three-letter fragments, and a "reversal"
 * dressed up as an anagram is noise. We reject:
 *   - the exact reverse of the source ("OUT" -> "TOU"),
 *   - a single adjacent transposition ("CAT" -> "ACT"),
 *   - anagrams of very short sources, which produce nothing but noise.
 */
function isRealAnagram(candidate: string, source: string): boolean {
  if (source.length < 4) return false;
  if (candidate === source.split("").reverse().join("")) return false;
  if (isAdjacentTransposition(candidate, source)) return false;
  return true;
}

/** Do the two words differ only by swapping one adjacent pair of letters? */
function isAdjacentTransposition(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let firstDiff = -1;
  let secondDiff = -1;
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) {
      if (firstDiff === -1) firstDiff = i;
      else if (secondDiff === -1) secondDiff = i;
      else return false;
    }
  }
  if (firstDiff === -1) return false;
  if (secondDiff === -1) return false;
  // The two swapped letters must be neighbours.
  return secondDiff === firstDiff + 1;
}

/** Does `needle` (a multiset of letters) fit inside `haystack`? */
function multisetContains(haystack: string, needle: string): boolean {
  const pool = haystack.split("");
  for (const ch of needle) {
    const i = pool.indexOf(ch);
    if (i === -1) return false;
    pool.splice(i, 1);
  }
  return true;
}

/**
 * Build an index from the word list: letter signature -> words.
 * Only words of eight letters or fewer are worth indexing; longer ones
 * make the index large and rarely produce useful anagrams.
 */
export function buildAnagramIndex(
  byLength: Record<string, string[]>,
  maxLength = 8
): Map<string, string[]> {
  const index = new Map<string, string[]>();
  for (const [length, words] of Object.entries(byLength)) {
    if (Number(length) > maxLength) continue;
    for (const word of words) {
      const sig = signature(word);
      if (sig.length !== word.length) continue;
      const bucket = index.get(sig);
      if (bucket) bucket.push(word);
      else index.set(sig, [word]);
    }
  }
  return index;
}

export type SolverInput = {
  clue: string;
  enumeration: string;
  /** Words grouped by length, best-first. */
  byLength: Record<string, string[]>;
  /** Optional map of answer -> number of times it appears in the corpus. */
  corpusCounts?: Map<string, number>;
  /** Optional map of answer -> number of times it appears in the corpus. */
  anagramIndex?: Map<string, string[]>;
  /**
   * Optional crossword-answer thesaurus: word inside a definition -> the
   * definitions containing it, and definition -> the answers sharing it.
   */
  synonymIndex?: {
    byWord: Record<string, string[]>;
    definitions: Record<string, string[]>;
    examples?: Record<string, [string, string][]>;
    byWordAnswers?: Record<string, Record<string, string[]>>;
    /**
     * word -> definition -> how well the definition expresses the word.
     * 3 = the definition is the word, 2 = the word heads the phrase,
     * 1 = the word merely appears in the phrase, 0 = not at all.
     */
    quality?: Record<string, Record<string, number>>;
  } | null;
  /**
   * Optional indicator vocabulary: device -> the indicator phrases setters
   * use and the words that statistically point at the device.
   */
  indicatorIndex?: {
    devices: Record<
      string,
      {
        label: string;
        clues: number;
        phrases: { phrase: string; uses: number; inClues?: number }[];
        words: { word: string; count: number; lift: number; tier: "strong" | "weak" }[];
      }
    >;
  } | null;
  /**
   * Optional abbreviation list: clue word -> the recognised abbreviations
   * that can stand for it.
   */
  abbreviationIndex?: {
    words: Record<
      string,
      {
        abbreviations: {
          abbreviation: string;
          meanings: string[];
          quality: "standard" | "advanced" | "unsound";
          uses: number;
        }[];
      }
    >;
  } | null;
};

const MAX_SUGGESTIONS = 25;
const MAX_SYNONYM_GROUPS = 12;
const MAX_SYNONYM_ANSWERS = 60;
/** How many length buckets to show per clue word. */
const MAX_SYNONYM_LENGTHS = 8;
/** How many answers to show in each length bucket. */
export const MAX_SYNONYM_PER_LENGTH = 24;
/** How many clue words to show synonyms for. */
const MAX_SYNONYM_WORDS = 8;
/**
 * The weakest match we will show.
 *
 * 3 = the definition *is* the word ("girl")
 * 2 = the word heads the phrase ("another city", "a girl")
 * 1 = the word merely appears somewhere in the phrase
 *
 * The thesaurus builder already applies a stricter test of its own (the
 * word must carry the gloss, and the gloss must be shared by several
 * answers or short enough that the word cannot be incidental), so by the
 * time a definition reaches us it is trustworthy. This floor is a safety
 * net that keeps the ranking sensible if a looser index is ever supplied.
 */
const MIN_SYNONYM_QUALITY = 2;

/** Words that never make a useful definition key on their own. */
const SYNONYM_STOPWORDS = new Set([
  "a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or",
  "by", "with", "from", "as", "is", "it", "its", "some", "any", "one",
  "two", "he", "she", "they", "we", "you", "his", "her", "their", "who",
  "what", "which", "that", "this", "these", "those", "be", "been", "being",
  "very", "more", "most", "such", "not", "no", "so", "than", "then", "there",
]);

/**
 * Words that never make a useful abbreviation key on their own.
 *
 * The source list contains plenty of genuine two-letter abbreviations whose
 * expansion is also an ordinary English word — IN ("at home"), ON ("about"),
 * AS, IS, BE, BY, DO, NO, SO, UP, US. Those are real crossword vocabulary,
 * but the words themselves are grammatical filler: they turn up in nearly
 * every clue, so listing them would bury the entries that actually help
 * ("sailor" -> RN, "doctor" -> DR, MD). The synonyms section drops the same
 * kind of word for the same reason.
 */
const ABBREVIATION_STOPWORDS = new Set([
  "a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or",
  "by", "with", "from", "as", "is", "it", "its", "be", "been", "being",
  "am", "are", "was", "were", "we", "us", "you", "he", "she", "they",
  "i", "me", "my", "him", "his", "her", "their", "them", "our", "your",
  "this", "that", "these", "those", "there", "here", "if", "so", "no",
  "not", "but", "out", "up", "down", "over", "into", "than", "then",
  "some", "any", "one", "two", "do", "does", "done", "has", "have",
  "had", "will", "would", "can", "could", "may", "might", "must",
]);

/**
 * Look for answer groups whose definition matches the clue's wording.
 *
 * The clue's definition is usually a phrase lifted straight from the
 * crossword, so we look up each significant word of the clue and collect
 * the definitions that contain it. Definitions that match more of the
 * clue's words are the likeliest, and we prefer the groups that fit the
 * enumeration we were given.
 */
export function findSynonyms(
  body: string,
  groups: Group[],
  index: SolverInput["synonymIndex"]
): SynonymHit[] {
  if (!index || !index.byWord) return [];

  const clueWords = body
    .split(/[^A-Za-z]+/)
    .filter(Boolean)
    .map((w) => w.toLowerCase());

  // How many times each index word appears in the clue.
  const hits = new Map<string, number>();
  for (const word of clueWords) {
    if (word.length < 3 || SYNONYM_STOPWORDS.has(word)) continue;
    const defs = index.byWord[word];
    if (!defs || !defs.length) continue;
    for (const def of defs) {
      hits.set(def, (hits.get(def) ?? 0) + 1);
    }
  }
  if (!hits.size) return [];

  // Rank: definitions that match more of the clue's words come first.
  const ranked = [...hits.entries()].sort(
    (a, b) => b[1] - a[1] || a[0].length - b[0].length
  );

  // The enumeration groups, as sets of letter counts.
  const results: SynonymHit[] = [];
  for (const [definition] of ranked) {
    const answers = index.definitions[definition];
    if (!answers || answers.length < 2) continue;

    // Skip definitions where the clue's wording merely passes through the
    // definition. "citizen of another country" does not make the clue's
    // "another" a synonym of anything: the word is buried in a phrase
    // about citizenship.
    const words = definition.split(/[^a-z]+/).filter(Boolean);
    const best = Math.max(
      0,
      ...words.map((w) => index.quality?.[w]?.[definition] ?? 0)
    );
    if (best < MIN_SYNONYM_QUALITY) continue;

    const hit = buildSynonymHit(definition, answers, groups, index);
    results.push(hit);
    if (results.length >= MAX_SYNONYM_GROUPS) break;
  }

  // Best first: most answers that fit, then most answers overall.
  results.sort((a, b) => b.matching - a.matching || b.answers.length - a.answers.length);
  return results;
}

/**
 * Group the answers of one definition by letter count, so the solver can
 * see at a glance which ones could fill each slot of the enumeration.
 */
/**
 * The Crossbar shape: one row per word of the clue, showing the published
 * answers whose own definition mentions that word, split by length.
 *
 * This is deliberately different from `findSynonyms`, which ranks whole
 * definitions. Here the solver is asking "what does 'party' mean?", and the
 * answer is every crossword answer that has been clued as some flavour of
 * party — including short ones that only appeared against a phrase such as
 * "a wild party".
 */
export function findSynonymWords(
  body: string,
  groups: Group[],
  index: SolverInput["synonymIndex"]
): SynonymWord[] {
  if (!index || !index.byWord) return [];

  const words = body
    .split(/[^A-Za-z]+/)
    .filter(Boolean)
    .map((w) => w.toLowerCase());

  // Keep the first occurrence of each word, in the order they appear.
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const word of words) {
    if (word.length < 3 || SYNONYM_STOPWORDS.has(word)) continue;
    if (seen.has(word)) continue;
    seen.add(word);
    ordered.push(word);
  }

  const out: SynonymWord[] = [];
  for (const word of ordered) {
    if (out.length >= MAX_SYNONYM_WORDS) break;
    const defs = index.byWord[word];
    if (!defs || !defs.length) continue;

    // How well does this word express the definitions it appears in?
    // The dataset's "definition" is really the setter's underlined span, so
    // "citizen of another country" mentions "another" without "another"
    // being what the answer means. The quality map tells the two apart.
    const quality = index.quality?.[word] ?? {};

    // The definition groups behind this word, best first.
    const hits: SynonymHit[] = [];
    for (const definition of defs) {
      const answers = index.definitions[definition];
      if (!answers || answers.length < 2) continue;
      hits.push(buildSynonymHit(definition, answers, groups, index));
    }
    hits.sort((a, b) => {
      // A definition that is exactly the word wins outright.
      const ax = a.definition === word ? 0 : 1;
      const bx = b.definition === word ? 0 : 1;
      if (ax !== bx) return ax - bx;
      // Then the best structural match, then a short definition, then the
      // number of answers it covers.
      const aq = quality[a.definition] ?? 0;
      const bq = quality[b.definition] ?? 0;
      if (aq !== bq) return bq - aq;
      return (
        a.definition.length - b.definition.length ||
        b.answers.length - a.answers.length
      );
    });

    const best = Math.max(0, ...hits.map((h) => quality[h.definition] ?? 0));
    // Only show the word when the definition genuinely expresses it. A word
    // that only ever appears buried inside someone else's definition is
    // not a synonym of anything.
    if (best < MIN_SYNONYM_QUALITY) continue;

    // Every answer for this word, by length. This index keeps the answers
    // that only ever appeared against a longer phrase, so two and three
    // letter answers survive.
    const byLength = buildByLength(word, index, groups, quality, best);

    out.push({ word, definitions: hits, byLength, quality: best });
  }

  return out;
}

/**
 * The answers for one word, grouped by letter count and ordered so the ones
 * that fit the enumeration come first.
 *
 * `quality` says how well each definition expresses the word. Answers that
 * only turned up because the word was buried in an unrelated definition are
 * pushed to the back, and with `minQuality` at 2 they are dropped entirely.
 */
function buildByLength(
  word: string,
  index: NonNullable<SolverInput["synonymIndex"]>,
  groups: Group[],
  quality: Record<string, number> = {},
  minQuality: number = MIN_SYNONYM_QUALITY
): { length: number; answers: string[] }[] {
  const table = index.byWordAnswers?.[word];

  // Fall back to the definition groups if the wider index is missing.
  const buckets = new Map<number, string[]>();
  if (table) {
    for (const [length, answers] of Object.entries(table)) {
      const n = parseInt(length, 10);
      if (!Number.isFinite(n) || !n) continue;
      buckets.set(n, [...answers]);
    }
  } else {
    for (const definition of index.byWord[word] ?? []) {
      for (const answer of index.definitions[definition] ?? []) {
        const n = answer.replace(/_/g, "").length;
        if (!n) continue;
        const list = buckets.get(n);
        if (list) list.push(answer);
        else buckets.set(n, [answer]);
      }
    }
  }

  // Which lengths could fill the enumeration we were given?
  const wanted = new Set<number>();
  for (const group of groups) {
    for (const length of group.lengths) wanted.add(length);
  }

  return [...buckets.entries()]
    .sort((a, b) => {
      // Lengths that fit the enumeration come first.
      const aw = wanted.has(a[0]) ? 0 : 1;
      const bw = wanted.has(b[0]) ? 0 : 1;
      if (aw !== bw) return aw - bw;
      // Then the shorter answers, which are far more likely to be the
      // fodder for a cryptic clue than a nineteen-letter answer.
      return a[0] - b[0];
    })
    .slice(0, MAX_SYNONYM_LENGTHS)
    .map(([length, answers]) => ({
      length,
      answers: [...answers].sort(
        (a, b) => corpusFrequency(b) - corpusFrequency(a) || a.length - b.length
      ),
    }));
}

/** Build one definition group, working out which enumeration groups it fits. */
function buildSynonymHit(
  definition: string,
  answers: string[],
  groups: Group[],
  index: NonNullable<SolverInput["synonymIndex"]>
): SynonymHit {
  const fits: string[] = [];
  let matching = 0;
  for (const group of groups) {
    const count = answers.filter((a) =>
      group.lengths.includes(a.replace(/_/g, "").length)
    ).length;
    if (count > 0) {
      fits.push(group.label);
      matching += count;
    }
  }

  // Sort the answers so the ones that fit the enumeration come first,
  // then the ones that are most common in the corpus.
  const fittingLengths = new Set<number>();
  for (const group of groups) {
    if (fits.includes(group.label)) {
      for (const length of group.lengths) fittingLengths.add(length);
    }
  }
  const ordered = [...answers].sort((a, b) => {
    const la = a.replace(/_/g, "").length;
    const lb = b.replace(/_/g, "").length;
    const af = fittingLengths.has(la);
    const bf = fittingLengths.has(lb);
    if (af !== bf) return af ? -1 : 1;
    const ca = corpusFrequency(a);
    const cb = corpusFrequency(b);
    if (cb !== ca) return cb - ca;
    return a.length - b.length;
  });

  const examples = (index.examples?.[definition] ?? []).map(([clue, answer]) => ({
    clue,
    answer,
  }));

  return {
    definition,
    answers: ordered.slice(0, MAX_SYNONYM_ANSWERS),
    matching,
    fits,
    examples,
  };
}

/** A module-level cache so the corpus frequency lookup stays cheap. */
let corpusFrequencyMap: Map<string, number> | null = null;
export function setCorpusFrequencies(counts: Map<string, number>): void {
  corpusFrequencyMap = counts;
}
function corpusFrequency(answer: string): number {
  if (!corpusFrequencyMap) return 0;
  // Multi-word answers are stored with an underscore; look them up both ways.
  return (
    corpusFrequencyMap.get(answer) ??
    corpusFrequencyMap.get(answer.replace(/_/g, " ")) ??
    0
  );
}

/**
 * Find the devices that words in the clue might be indicating.
 *
 * We look for two things.
 *
 * A **known indicator phrase** is a phrase setters use to name a device
 * ("around" for a container, "minus" for a deletion). These come straight
 * from the corpus annotations, so they are the most trustworthy thing we
 * can show, and a multi-word phrase is matched as a unit.
 *
 * A **statistical indicator** is a word that appears far more often in
 * clues using a device than in the corpus at large ("terribly" for
 * anagrams). These are weaker, so we keep two tiers: the strong ones are
 * shown as a general nudge towards the device, and the weak ones are only
 * shown when the word is actually present in the clue, where the evidence
 * is far stronger than the aggregate.
 */
export function findIndicatorHints(
  body: string,
  index: NonNullable<SolverInput["indicatorIndex"]> | null,
): IndicatorHint[] {
  if (!index) return [];

  const hints: IndicatorHint[] = [];
  const lower = body.toLowerCase();
  const clueWords = lower.split(/[^a-z]+/).filter(Boolean);

  for (const [device, info] of Object.entries(index.devices)) {
    // 1. Known indicator phrases. Multi-word phrases must appear as a
    //    unit; single words just need to be one of the clue's words.
    for (const { phrase, uses } of info.phrases) {
      const needle = phrase.toLowerCase();
      let found = false;
      if (needle.includes(" ")) {
        found = new RegExp(`\\b${needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`).test(lower);
      } else {
        found = clueWords.includes(needle);
      }
      if (!found) continue;
      hints.push({
        device,
        label: info.label,
        clues: info.clues,
        phrase,
        word: needle,
        confidence: "phrase",
        uses,
      });
    }

    // 2. Statistical indicator words.
    for (const { word, count, tier } of info.words) {
      if (!clueWords.includes(word)) continue;
      hints.push({
        device,
        label: info.label,
        clues: info.clues,
        phrase: null,
        word,
        confidence: tier,
        uses: count,
      });
    }
  }

  // Strong indicators first, then known phrases, then weak ones.
  const rank: Record<IndicatorHint["confidence"], number> = {
    phrase: 0,
    strong: 1,
    weak: 2,
  };
  return hints.sort(
    (a, b) =>
      rank[a.confidence] - rank[b.confidence] ||
      b.uses - a.uses ||
      a.label.localeCompare(b.label),
  );
}

/**
 * Find the words in the clue that have recognised crossword abbreviations.
 *
 * A setter cannot abbreviate a word to its initial letter at will: the
 * abbreviation has to be one the crossword recognises. "Sailor" can be AB
 * (able seaman), RN (Royal Navy) or OS (old salt); "Doctor" can be DR, MB,
 * MD or MO. Knowing which of those the dictionary would accept is what
 * turns a plausible guess into a real answer.
 *
 * We look up each clue word in the index, which is keyed by the clue word
 * rather than by the abbreviation, because that is the direction a solver
 * works in.
 *
 * Words that appear more than once in the clue are only reported once.
 */
export function findAbbreviations(
  body: string,
  index: SolverInput["abbreviationIndex"]
): AbbreviationHit[] {
  if (!index || !index.words) return [];

  const words = body
    .split(/[^A-Za-z]+/)
    .filter(Boolean)
    .map((w) => w.toLowerCase());

  // Keep the first occurrence of each word, in the order they appear.
  // Grammatical filler is dropped: it is nearly always in a clue, and the
  // abbreviations that happen to share its spelling are not what a solver
  // is looking for.
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const word of words) {
    if (seen.has(word)) continue;
    seen.add(word);
    if (ABBREVIATION_STOPWORDS.has(word)) continue;
    ordered.push(word);
  }

  const hits: AbbreviationHit[] = [];
  for (const word of ordered) {
    const entry = index.words[word];
    if (!entry?.abbreviations?.length) continue;
    hits.push({ word, abbreviations: entry.abbreviations });
  }

  return hits;
}

/** Run the analysis. */
export function analyse(input: SolverInput): Analysis {
  const { clue, enumeration, byLength } = input;
  const corpusCounts = input.corpusCounts ?? new Map<string, number>();

  const groups = parseEnumeration(enumeration);
  const body = stripEnumeration(clue);
  const words = body
    .split(/[^A-Za-z]+/)
    .filter(Boolean)
    .map((w) => ({ word: w.toUpperCase(), length: w.length }));

  const clueLetters = signature(body);
  const clueFlat = body.toUpperCase().replace(/[^A-Z]/g, "");

  // A hidden answer must span whole words of the clue. We track, for every
  // letter of the flattened clue, whether it starts a word, so that a
  // candidate like "ANCIEN" (a prefix of "ancient") is not mistaken for a
  // real hidden word.
  const wordStarts = new Set<number>();
  {
    let pos = 0;
    for (const m of body.matchAll(/[A-Za-z]+/g)) {
      wordStarts.add(pos);
      pos += m[0].length;
    }
  }

  // --- Significant anagrams -------------------------------------------
  // Look for runs of clue words whose combined letters rearrange into a
  // dictionary word.
  const anagramIndex =
    input.anagramIndex ?? buildAnagramIndex(byLength);

  const anagrams: AnagramHit[] = [];
  const seenAnagram = new Set<string>();

  for (let start = 0; start < words.length; start++) {
    let joined = "";
    for (let end = start; end < words.length && end - start < 3; end++) {
      joined += (joined ? " " : "") + words[end].word;
      const sig = signature(joined);
      if (sig.length < 3 || sig.length > 8) continue;
      const hits = anagramIndex.get(sig);
      if (!hits) continue;
      const sourceLetters = joined.replace(/ /g, "");
      const best = hits
        .filter((w) => w !== sourceLetters && isRealAnagram(w, sourceLetters))
        .sort((a, b) => {
          const ca = corpusCounts.get(a) ?? 0;
          const cb = corpusCounts.get(b) ?? 0;
          if (cb !== ca) return cb - ca;
          return b.length - a.length;
        })[0];
      if (!best) continue;
      const key = `${sig}:${best}`;
      if (seenAnagram.has(key)) continue;
      seenAnagram.add(key);
      anagrams.push({
        source: joined,
        word: best,
        letters: sig,
        corpusUses: corpusCounts.get(best) ?? 0,
      });
    }
  }
  anagrams.sort(
    (a, b) => b.corpusUses - a.corpusUses || b.letters.length - a.letters.length
  );

  // --- Group suggestions ----------------------------------------------
  const groupSuggestions: GroupSuggestion[] = groups.map((group) => {
    const slots = group.lengths.map((length) => {
      const list = byLength[String(length)] ?? [];
      const candidates = list
        .slice(0, MAX_SUGGESTIONS * 2)
        .map((word) => ({ word, score: corpusCounts.get(word) ?? 0 }));
      candidates.sort((a, b) => b.score - a.score);
      return { length, candidates: candidates.slice(0, MAX_SUGGESTIONS) };
    });
    // Could this group be made by rearranging the clue's own letters?
    const needed = signature(group.lengths.join(""));
    return {
      group,
      slots,
      anagramOfClue: multisetContains(clueLetters, needed),
    };
  });

  // --- Hidden ----------------------------------------------------------
  // A hidden answer appears as a contiguous run of letters in the clue.
  // We work on the letter-only version but keep the original text so the
  // highlight lines up with what the solver sees.
  const hidden: HiddenHit[] = [];
  for (const group of groups) {
    const total = group.total;
    if (total < 4 || total > clueFlat.length) continue;
    for (let i = 0; i + total <= clueFlat.length; i++) {
      const slice = clueFlat.slice(i, i + total);
      // The hidden word must begin at the start of a clue word. A hidden
      // answer that begins mid-word is usually just a fragment.
      if (!wordStarts.has(i)) continue;
      // ...and it must end at the end of a clue word.
      if (!wordStarts.has(i + total) && i + total !== clueFlat.length) {
        continue;
      }
      const rev = slice.split("").reverse().join("");
      const candidates = rev === slice ? [slice] : [slice, rev];
      for (const candidate of candidates) {
        if (!(byLength[String(candidate.length)] ?? []).includes(candidate)) {
          continue;
        }
        hidden.push({
          text: candidate,
          group: group.label,
          reversed: candidate === rev && rev !== slice,
        });
      }
    }
  }
  const seenHidden = new Set<string>();
  const hiddenRanked = hidden
    .filter((h) => {
      const key = `${h.text}:${h.group}`;
      if (seenHidden.has(key)) return false;
      seenHidden.add(key);
      return true;
    })
    .sort(
      (a, b) =>
        // A word that really is a crossword answer is the interesting one.
        (corpusCounts.get(b.text) ?? 0) - (corpusCounts.get(a.text) ?? 0) ||
        Number(a.reversed) - Number(b.reversed) ||
        b.text.length - a.text.length
    );

  return {
    clue: body,
    enumeration,
    groups,
    clueWords: words,
    anagrams,
    groupSuggestions,
    hidden: hiddenRanked.slice(0, 20),
    // Only count a clue word as a "whole answer" if it really is one in the
    // corpus — otherwise this section would just repeat the clue.
    wholeAnswers: words
      .filter((w) => w.length >= 3 && (corpusCounts.get(w.word) ?? 0) > 0)
      .map((w) => ({ word: w.word, length: w.length })),
    synonyms: findSynonyms(body, groups, input.synonymIndex ?? null),
    synonymWords: findSynonymWords(body, groups, input.synonymIndex ?? null),
    indicatorHints: findIndicatorHints(body, input.indicatorIndex ?? null),
    abbreviations: findAbbreviations(body, input.abbreviationIndex ?? null),
  };
}
