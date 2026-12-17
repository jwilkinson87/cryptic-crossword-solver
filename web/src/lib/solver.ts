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
  } | null;
};

const MAX_SUGGESTIONS = 25;
const MAX_SYNONYM_GROUPS = 12;
const MAX_SYNONYM_ANSWERS = 60;

/** Words that never make a useful definition key on their own. */
const SYNONYM_STOPWORDS = new Set([
  "a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or",
  "by", "with", "from", "as", "is", "it", "its", "some", "any", "one",
  "two", "he", "she", "they", "we", "you", "his", "her", "their", "who",
  "what", "which", "that", "this", "these", "those", "be", "been", "being",
  "very", "more", "most", "such", "not", "no", "so", "than", "then", "there",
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

    // Which of the enumeration groups do these answers fit?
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

    results.push({
      definition,
      answers: ordered.slice(0, MAX_SYNONYM_ANSWERS),
      matching,
      fits,
      examples,
    });
    if (results.length >= MAX_SYNONYM_GROUPS) break;
  }

  // Best first: most answers that fit, then most answers overall.
  results.sort((a, b) => b.matching - a.matching || b.answers.length - a.answers.length);
  return results;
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
  };
}
