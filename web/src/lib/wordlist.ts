import fs from "node:fs";
import path from "node:path";

/**
 * Access to the word list used by the solver page.
 *
 * `data/wordlist.json` is built by `python -m pipeline.wordlist` from the
 * clue corpus plus the system dictionary. It sits next to the database so
 * that both are mounted into the container in the same way.
 */

const DATA_CANDIDATES = [
  path.join(process.cwd(), "..", "data"),
  path.join(process.cwd(), "data"),
  path.join(process.cwd(), "..", "..", "data"),
];

export function dataDir(): string | null {
  for (const candidate of DATA_CANDIDATES) {
    const resolved = path.resolve(/* turbopackIgnore: true */ candidate);
    if (fs.existsSync(resolved)) return resolved;
  }
  return null;
}

export type WordList = {
  version: number;
  counts: { total: number; from_corpus: number; from_dictionary: number };
  by_length: Record<string, string[]>;
};

let _wordList: WordList | null = null;

export function getWordList(): WordList | null {
  if (_wordList) return _wordList;
  const dir = dataDir();
  if (!dir) return null;
  try {
    const raw = fs.readFileSync(path.join(dir, "wordlist.json"), "utf8");
    _wordList = JSON.parse(raw) as WordList;
    return _wordList;
  } catch (err) {
    console.error("Failed to load word list:", err);
    return null;
  }
}
