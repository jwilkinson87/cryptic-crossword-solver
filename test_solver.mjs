import fs from "node:fs";
import Database from "./web/node_modules/better-sqlite3/lib/index.js";
import {
  analyse,
  buildAnagramIndex,
  setCorpusFrequencies,
} from "./web/src/lib/solver.ts";

const wl = JSON.parse(fs.readFileSync("data/wordlist.json", "utf8"));
const idx = buildAnagramIndex(wl.by_length);

// The crossword-answer thesaurus, if it has been built.
let syn = null;
if (fs.existsSync("data/synonyms.json")) {
  const raw = JSON.parse(fs.readFileSync("data/synonyms.json", "utf8"));
  syn = {
    byWord: raw.byWord,
    definitions: raw.definitions,
    examples: raw.examples,
    byWordAnswers: raw.byWordAnswers,
    quality: raw.quality,
  };
}

// The indicator vocabulary, if it has been built.
let ind = null;
if (fs.existsSync("data/indicators.json")) {
  const raw = JSON.parse(fs.readFileSync("data/indicators.json", "utf8"));
  ind = { devices: raw.devices };
}

// The abbreviation list, if it has been built.
let abbr = null;
if (fs.existsSync("data/abbreviations.json")) {
  const raw = JSON.parse(fs.readFileSync("data/abbreviations.json", "utf8"));
  abbr = { words: raw.words };
}

// Mirror what the web app feeds the solver: how often each word is used as a
// published crossword answer.
const db = new Database("data/clues.db", { readonly: true });
const counts = new Map();
for (const row of db.prepare("SELECT answer FROM clues").all()) {
  for (const w of (row.answer || "").split(/[\s\-/]+/)) {
    if (/^[A-Z]{2,}$/.test(w)) counts.set(w, (counts.get(w) || 0) + 1);
  }
}
db.close();
setCorpusFrequencies(counts);

const tests = [
  { clue: "Frighten a bird out of trees (8)", enum: "8" },
  { clue: "Nut out, with fruit on top (3,4)", enum: "3,4" },
  { clue: "Stray cat, in the end, with teddy (8,3)", enum: "8,3" },
  { clue: "Aching feet after long walk (6)", enum: "6" },
  { clue: "Second city of the ancient world (6,3)", enum: "6,3" },
  { clue: "Old King Cole called for a fiddler (7)", enum: "7" },
  { clue: "Girl in a red dress (7)", enum: "7" },
  { clue: "Very fast runner (8)", enum: "8" },
  { clue: "another bag eventually contains cattle feed (7)", enum: "7" },
  { clue: "Doctor in the navy, briefly (3,4)", enum: "3,4" },
];

for (const t of tests) {
  const a = analyse({
    clue: t.clue,
    enumeration: t.enum,
    byLength: wl.by_length,
    corpusCounts: counts,
    anagramIndex: idx,
    synonymIndex: syn,
    indicatorIndex: ind,
    abbreviationIndex: abbr,
  });
  console.log("=".repeat(62));
  console.log(t.clue, "=>", t.enum);
  console.log("groups      :", a.groups.map((g) => g.label).join(", ") || "(none)");
  console.log("whole answer:", a.wholeAnswers.map((w) => w.word).join(", ") || "(none)");
  console.log(
    "anagrams    :",
    a.anagrams
      .slice(0, 6)
      .map((x) => `${x.source} -> ${x.word}${x.corpusUses ? ` (${x.corpusUses}x)` : ""}`)
      .join(" | ") || "(none)",
  );
  console.log(
    "hidden      :",
    a.hidden
      .slice(0, 6)
      .map((h) => `${h.text}${h.reversed ? "(rev)" : ""}`)
      .join(", ") || "(none)",
  );
  console.log(
    "group slots :",
    a.groupSuggestions
      .map(
        (s) =>
          s.group.label +
          ": " +
          s.slots
            .map(
              (x) =>
                `${x.length}[${x.candidates.slice(0, 5).map((c) => c.word).join("/")}]`,
            )
            .join(" + "),
      )
      .join("   ") || "(none)",
  );
  console.log(
    "synonyms    :",
    a.synonyms
      .slice(0, 3)
      .map(
        (s) =>
          `${s.definition} -> ${s.answers.slice(0, 8).join(", ")}${s.fits.length ? ` [fits ${s.fits.join("/")}]` : ""}`,
      )
      .join(" | ") || "(none)",
  );
  console.log(
    "indicators  :",
    a.indicatorHints
      .slice(0, 8)
      .map((h) => `${h.label} via "${h.word}" (${h.confidence}, ${h.uses} clues)`)
      .join(" | ") || "(none)",
  );
  console.log(
    "per word    :",
    a.synonymWords
      .slice(0, 3)
      .map(
        (w) =>
          `${w.word} (q${w.quality}): ` +
          w.byLength
            .slice(0, 4)
            .map((b) => `(${b.length}) ${b.answers.slice(0, 6).join(",")}`)
            .join(" "),
      )
      .join(" | ") || "(none)",
  );
  console.log(
    "abbrev      :",
    a.abbreviations
      .slice(0, 6)
      .map(
        (x) =>
          `${x.word} -> ${x.abbreviations
            .map((ab) =>
              ab.quality === "standard"
                ? ab.abbreviation
                : `${ab.abbreviation}(${ab.quality[0]})`,
            )
            .join(",")}`,
      )
      .join(" | ") || "(none)",
  );
}
