/**
 * Loader for the indicator vocabulary built by `pipeline/indicators.py`.
 *
 * The file describes, for each wordplay device, the indicator phrases that
 * setters actually use ("around", "minus", "sounds like") and the words
 * that statistically point at that device ("terribly" for anagrams,
 * "flipping" for reversals).
 *
 * It is deliberately loaded lazily and failures are non-fatal: the clue
 * analyser is still useful without it.
 */

import fs from "node:fs";
import path from "node:path";

export interface IndicatorPhrase {
  phrase: string;
  uses: number;
}

export interface IndicatorWord {
  word: string;
  count: number;
  lift: number;
  tier: "strong" | "weak";
}

export interface IndicatorDevice {
  label: string;
  clues: number;
  phrases: IndicatorPhrase[];
  words: IndicatorWord[];
}

export interface IndicatorIndex {
  version: number;
  source: string;
  counts: {
    devices: number;
    phrases: number;
    words: number;
  };
  devices: Record<string, IndicatorDevice>;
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
    if (fs.existsSync(path.join(candidate, "indicators.json"))) return candidate;
  }
  return null;
}

let cached: IndicatorIndex | null = null;

export function getIndicatorIndex(): IndicatorIndex | null {
  if (cached) return cached;

  const dir = dataDir();
  if (!dir) return null;

  try {
    const raw = fs.readFileSync(path.join(dir, "indicators.json"), "utf8");
    const parsed = JSON.parse(raw) as IndicatorIndex;
    if (!parsed?.devices || !parsed?.counts) return null;
    cached = parsed;
    return cached;
  } catch {
    return null;
  }
}
