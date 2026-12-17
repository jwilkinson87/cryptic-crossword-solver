import Database from "better-sqlite3";
import fs from "node:fs";
import path from "node:path";

/**
 * SQLite access for the clue database.
 *
 * The database file lives at `data/clues.db` at the repo root and is built
 * by the Python pipeline in `pipeline/`.
 */

const DATA_CANDIDATES = [
  path.join(process.cwd(), "..", "data", "clues.db"),
  path.join(process.cwd(), "data", "clues.db"),
  path.join(process.cwd(), "..", "..", "data", "clues.db"),
];

export function databasePath(): string | null {
  for (const candidate of DATA_CANDIDATES) {
    // turbopackIgnore keeps the build from tracing the entire filesystem.
    const resolved = path.resolve(/* turbopackIgnore: true */ candidate);
    if (fs.existsSync(resolved)) return resolved;
  }
  return null;
}

let _db: Database.Database | null = null;

export function getDb(): Database.Database | null {
  if (_db) return _db;
  const p = databasePath();
  if (!p) return null;
  try {
    const db = new Database(p, { readonly: true, fileMustExist: true });
    db.pragma("journal_mode = WAL");
    _db = db;
    return db;
  } catch (err) {
    console.error("Failed to open clue database:", err);
    return null;
  }
}

export type DeviceKind =
  | "anagram"
  | "reversal"
  | "hidden"
  | "container"
  | "insertion"
  | "deletion"
  | "homophone"
  | "alternation"
  | "charade"
  | "double_definition"
  | "crucible"
  | "appearance"
  | "before_after";

export interface ClueRow {
  id: number;
  clue: string;
  answer: string | null;
  enumeration: string | null;
  definition: string | null;
  annotation: string | null;
  clue_number: string | null;
  puzzle_name: string | null;
  puzzle_date: string | null;
  source: string;
  source_url: string | null;
  wordplay: string | null;
  indicator: string | null;
  confidence: number;
  /** True when the setter wrote a "cryptic definition" — a pun on the whole
   *  answer rather than a plain gloss of it. */
  cryptic_def: number;
}

export interface Highlight {
  start: number;
  end: number;
  text: string;
  kind: "definition" | "wordplay" | "fodder";
  gloss: string | null;
}

export interface Piece {
  text: string;
  letters: string | null;
  gloss: string | null;
}

export interface Device {
  kind: DeviceKind;
  indicator: string | null;
  note: string | null;
}

export interface ClueDetail extends ClueRow {
  highlights: Highlight[];
  pieces: Piece[];
  devices: Device[];
}

export interface SearchFilters {
  q?: string;
  wordplay?: string;
  source?: string;
  hasAnnotation?: boolean;
  limit?: number;
  offset?: number;
}

export interface SearchResult {
  total: number;
  rows: ClueRow[];
}

/** Escape a user query for FTS5. */
function toFtsQuery(raw: string): string {
  const terms = raw
    .replace(/["*]/g, " ")
    .split(/\s+/)
    .map((t) => t.trim())
    .filter(Boolean);
  if (!terms.length) return "";
  return terms.map((t) => `"${t}"*`).join(" ");
}

export function searchClues(filters: SearchFilters): SearchResult {
  const db = getDb();
  if (!db) return { total: 0, rows: [] };

  const limit = Math.min(filters.limit ?? 24, 100);
  const offset = filters.offset ?? 0;

  const where: string[] = [];
  const params: Record<string, unknown> = {};

  if (filters.q) {
    const fts = toFtsQuery(filters.q);
    if (fts) {
      where.push("c.id IN (SELECT rowid FROM clues_fts WHERE clues_fts MATCH @fts)");
      params.fts = fts;
    }
  }

  if (filters.wordplay) {
    // wordplay is a comma-separated list; match any member.
    where.push("(',' || c.wordplay || ',') LIKE @wordplay");
    params.wordplay = `%,${filters.wordplay},%`;
  }

  if (filters.source) {
    where.push("c.source = @source");
    params.source = filters.source;
  }

  if (filters.hasAnnotation) {
    where.push("c.annotation IS NOT NULL AND c.annotation != ''");
  }

  const whereSql = where.length ? `WHERE ${where.join(" AND ")}` : "";

  const totalRow = db
    .prepare(`SELECT COUNT(*) AS n FROM clues c ${whereSql}`)
    .get(params) as { n: number };

  const rows = db
    .prepare(
      `SELECT c.* FROM clues c ${whereSql}
       ORDER BY c.id DESC
       LIMIT @limit OFFSET @offset`,
    )
    .all({ ...params, limit, offset }) as ClueRow[];

  return { total: totalRow?.n ?? 0, rows };
}

export function getClue(id: number): ClueDetail | null {
  const db = getDb();
  if (!db) return null;

  const row = db.prepare("SELECT * FROM clues WHERE id = ?").get(id) as
    | ClueRow
    | undefined;
  if (!row) return null;

  const highlights = db
    .prepare(
      "SELECT start, end, text, kind, gloss FROM highlights WHERE clue_id = ? ORDER BY idx",
    )
    .all(id) as Highlight[];

  const pieces = db
    .prepare(
      "SELECT text, letters, gloss FROM pieces WHERE clue_id = ? ORDER BY idx",
    )
    .all(id) as Piece[];

  const devices = db
    .prepare("SELECT kind, indicator, note FROM devices WHERE clue_id = ? ORDER BY idx")
    .all(id) as Device[];

  return { ...row, highlights, pieces, devices };
}

/**
 * Pick a clue.
 *
 * `seed` makes the choice deterministic so a given URL always shows the same
 * clue (which keeps quiz links shareable). `exclude` lets "next clue" avoid
 * repeating the clue that is already on screen.
 */
export function randomClue(
  filter?: {
    wordplay?: string;
    hasAnnotation?: boolean;
    /** Require at least one detected device (used by the quiz). */
    hasDevice?: boolean;
    /** Require exactly one detected device — the quiz question is only fair then. */
    singleDevice?: boolean;
    seed?: number;
    exclude?: number;
  },
): ClueDetail | null {
  const db = getDb();
  if (!db) return null;

  const where: string[] = [];
  const params: Record<string, unknown> = {};
  if (filter?.wordplay) {
    where.push("(',' || wordplay || ',') LIKE @wordplay");
    params.wordplay = `%,${filter.wordplay},%`;
  }
  if (filter?.hasAnnotation) {
    where.push("annotation IS NOT NULL AND annotation != ''");
  }
  if (filter?.hasDevice) {
    where.push("wordplay IS NOT NULL AND wordplay != ''");
  }
  if (filter?.singleDevice) {
    where.push("wordplay IS NOT NULL AND wordplay != '' AND wordplay NOT LIKE '%,%'");
  }
  if (filter?.exclude !== undefined) {
    where.push("id != @exclude");
    params.exclude = filter.exclude;
  }
  const whereSql = where.length ? `WHERE ${where.join(" AND ")}` : "";

  let row: { id: number } | undefined;

  if (filter?.seed !== undefined) {
    // Deterministic pick: order by a hash of the id mixed with the seed.
    // Everything stays inside SQLite's 63-bit signed integer range so the
    // modulo never goes negative.
    const s = Math.trunc(filter.seed) >>> 0;
    row = db
      .prepare(
        `SELECT id FROM clues ${whereSql}
         ORDER BY ((id * 2654435761) % 1000003 + (${s} * 40503) % 1000003)
           % 1000003
         LIMIT 1`,
      )
      .get(params) as { id: number } | undefined;
  } else {
    row = db
      .prepare(`SELECT id FROM clues ${whereSql} ORDER BY RANDOM() LIMIT 1`)
      .get(params) as { id: number } | undefined;
  }

  return row ? getClue(row.id) : null;
}

/**
 * How often each word appears as a crossword answer in the corpus.
 *
 * The solver uses this to rank its suggestions: a word that has been a
 * real crossword answer is far more likely to be the fodder than one that
 * only exists in a dictionary.
 */
export function answerWordCounts(): Map<string, number> {
  const db = getDb();
  const counts = new Map<string, number>();
  if (!db) return counts;
  try {
    const rows = db
      .prepare("SELECT answer FROM clues WHERE answer IS NOT NULL AND answer != ''")
      .all() as { answer: string }[];
    for (const { answer } of rows) {
      for (const part of answer.toUpperCase().split(/[\s\-/]+/)) {
        if (!/^[A-Z]{2,}$/.test(part)) continue;
        counts.set(part, (counts.get(part) ?? 0) + 1);
      }
    }
  } catch (err) {
    console.error("Failed to count answer words:", err);
  }
  return counts;
}

export function getStats(): {
  total: number;
  withAnnotation: number;
  withDefinition: number;
  sources: { source: string; count: number }[];
  devices: { kind: string; count: number }[];
  lastBuild: string | null;
} {
  const db = getDb();
  if (!db) {
    return {
      total: 0,
      withAnnotation: 0,
      withDefinition: 0,
      sources: [],
      devices: [],
      lastBuild: null,
    };
  }

  const total = (db.prepare("SELECT COUNT(*) AS n FROM clues").get() as { n: number }).n;
  const withAnnotation = (
    db
      .prepare("SELECT COUNT(*) AS n FROM clues WHERE annotation IS NOT NULL AND annotation != ''")
      .get() as { n: number }
  ).n;
  const withDefinition = (
    db
      .prepare("SELECT COUNT(*) AS n FROM clues WHERE definition IS NOT NULL AND definition != ''")
      .get() as { n: number }
  ).n;

  const sources = db
    .prepare("SELECT source, COUNT(*) AS count FROM clues GROUP BY source ORDER BY count DESC")
    .all() as { source: string; count: number }[];

  const devices = db
    .prepare(
      "SELECT kind, clue_count AS count FROM device_stats WHERE kind IS NOT NULL AND kind != '' ORDER BY clue_count DESC",
    )
    .all() as { kind: string; count: number }[];

  const buildRow = db
    .prepare("SELECT value FROM build_meta WHERE key = 'last_build'")
    .get() as { value: string } | undefined;

  return {
    total,
    withAnnotation,
    withDefinition,
    sources,
    devices,
    lastBuild: buildRow?.value ?? null,
  };
}

/** Clues that use a given device, for the reference section. */
export function cluesForDevice(kind: string, limit = 40): ClueRow[] {
  const db = getDb();
  if (!db) return [];
  return db
    .prepare(
      `SELECT c.* FROM clues c
       JOIN devices d ON d.clue_id = c.id
       WHERE d.kind = ?
       GROUP BY c.id
       ORDER BY c.confidence DESC, c.id DESC
       LIMIT ?`,
    )
    .all(kind, limit) as ClueRow[];
}
