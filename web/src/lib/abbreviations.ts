/**
 * Loader for the crossword abbreviation list built by
 * `pipeline/abbreviations.py`.
 *
 * The list records which recognised abbreviations a setter can use for a
 * word: "sailor" can be AB (able seaman), RN (Royal Navy) or OS (old salt),
 * and "doctor" can be DR, MB, MD or MO. A solver building a short answer
 * needs to know which of those the crossword would accept, and that is not
 * something you can guess from the clue.
 *
 * It is deliberately loaded lazily and failures are non-fatal: the clue
 * analyser is still useful without it.
 */

import fs from "node:fs";
import path from "node:path";

export type AbbreviationQuality =
  /** Used in ordinary cryptic crosswords. */
  | "standard"
  /** Generally only found in advanced cryptic crosswords. */
  | "advanced"
  /** Regarded as unsound by some setters. */
  | "unsound";

export interface AbbreviationEntry {
  /** The abbreviation itself, e.g. "AB". */
  abbreviation: string;
  /** The meanings it covers, e.g. ["seaman", "tar", "salt", "jack"]. */
  meanings: string[];
  /** How the crossword community regards this abbreviation. */
  quality: AbbreviationQuality;
  /** How often the abbreviation appears in our own corpus of clues. */
  uses: number;
}

export interface AbbreviationIndex {
  version: number;
  source: string;
  counts: {
    abbreviations: number;
    entries: number;
    clue_words: number;
  };
  /**
   * Clue word -> the abbreviations that can stand for it.
   *
   * The published list runs the other way round (abbreviation -> meanings),
   * because that is how a dictionary of abbreviations reads. A solver works
   * from the clue, so this index is inverted.
   */
  words: Record<string, { abbreviations: AbbreviationEntry[] }>;
}

/**
 * Find the directory holding our generated data files. The candidates cover
 * running from the repo root, from `web/`, and inside the container where
 * the data directory is mounted alongside the app.
 */
function dataDir(): string | null {
  const candidates = [
    path.resolve(/* turbopackIgnore: true */ path.join(process.cwd(), "..", "data")),
    path.resolve(/* turbopackIgnore: true */ path.join(process.cwd(), "data")),
    path.resolve(/* turbopackIgnore: true */ path.join(process.cwd(), "..", "..", "data")),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(path.join(candidate, "abbreviations.json"))) return candidate;
  }
  return null;
}

let cached: AbbreviationIndex | null = null;

export function getAbbreviationIndex(): AbbreviationIndex | null {
  if (cached) return cached;

  const dir = dataDir();
  if (!dir) return null;

  try {
    const raw = fs.readFileSync(path.join(dir, "abbreviations.json"), "utf8");
    const parsed = JSON.parse(raw) as AbbreviationIndex;
    if (!parsed?.words || !parsed?.counts) return null;
    cached = parsed;
    return cached;
  } catch {
    return null;
  }
}
