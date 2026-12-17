import fs from "node:fs";
import path from "node:path";

/**
 * The crossword-answer thesaurus.
 *
 * Answers in the corpus are grouped by the definition they share, so
 * typing "girl" offers every published answer whose gloss was "girl"
 * (ABIGAIL, ADA, ADELE ...).  Multi-word answers use an underscore, as
 * they do in the crossword itself.
 */
export interface SynonymGroup {
  /** The definition the answers share, lower case. */
  definition: string;
  /** The answers, upper case, `_` between words. */
  answers: string[];
}

export interface SynonymIndex {
  version: number;
  source: string;
  counts: {
    rows_read: number;
    definitions: number;
    answers: number;
    index_words: number;
  };
  /** Definition -> the answers that share it. */
  definitions: Record<string, string[]>;
  /** Word inside a definition -> the definitions that contain it. */
  byWord: Record<string, string[]>;
  /**
   * Word -> letter count -> every published answer clued with a definition
   * mentioning that word. Unlike `byWord` this keeps the answers that only
   * ever appeared against a longer phrase, so the short ones show up too.
   */
  byWordAnswers?: Record<string, Record<string, string[]>>;
  /**
   * Word -> definition -> how well that definition expresses the word.
   *
   * The dataset's "definition" is really the setter's underlined span in the
   * clue, so it is often a piece of wordplay rather than a description. The
   * quality score separates the two:
   *
   *   3  the definition *is* the word            ("girl")
   *   2  the word heads the phrase               ("another city", "a girl")
   *   1  the word merely appears in the phrase   ("citizen of another country")
   *   0  the word does not appear at all
   */
  quality?: Record<string, Record<string, number>>;
  /** A couple of real clues per definition, to show what it looks like. */
  examples: Record<string, [string, string][]>;
}

let cached: SynonymIndex | null = null;

function dataDir(): string {
  const candidates = [
    path.resolve(/* turbopackIgnore: true */ path.join(process.cwd(), "..", "data")),
    path.resolve(/* turbopackIgnore: true */ path.join(process.cwd(), "data")),
    path.resolve(/* turbopackIgnore: true */ path.join(process.cwd(), "..", "..", "data")),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(path.join(candidate, "synonyms.json"))) return candidate;
  }
  return candidates[0];
}

export function getSynonymIndex(): SynonymIndex | null {
  if (cached) return cached;
  try {
    const file = path.join(dataDir(), "synonyms.json");
    const raw = fs.readFileSync(file, "utf8");
    const parsed = JSON.parse(raw) as SynonymIndex;
    if (!parsed || !parsed.byWord || !parsed.counts) return null;
    cached = parsed;
    return cached;
  } catch {
    return null;
  }
}
