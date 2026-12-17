"""
SQLite schema and helpers.

The app ships a single SQLite file with full-text search. Keeping it in one
file means no database server to run, which suits a personal learning tool.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "clues.db"

SCHEMA = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS clues (
    id            INTEGER PRIMARY KEY,
    clue          TEXT NOT NULL,
    answer        TEXT,
    enumeration   TEXT,
    definition    TEXT,
    annotation    TEXT,
    clue_number   TEXT,
    puzzle_name   TEXT,
    puzzle_date   TEXT,
    source        TEXT NOT NULL,
    source_url    TEXT,
    wordplay      TEXT,            -- comma-separated device ids
    indicator     TEXT,
    cryptic_def   INTEGER DEFAULT 0,  -- definition is a pun on the whole answer
    confidence    REAL DEFAULT 0,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS clues_source_idx ON clues (source);
CREATE INDEX IF NOT EXISTS clues_date_idx   ON clues (puzzle_date);
CREATE INDEX IF NOT EXISTS clues_wordplay_idx ON clues (wordplay);

CREATE VIRTUAL TABLE IF NOT EXISTS clues_fts USING fts5 (
    clue, answer, definition, annotation,
    content = 'clues',
    content_rowid = 'id',
    tokenize = 'porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS clues_fts_ai AFTER INSERT ON clues BEGIN
    INSERT INTO clues_fts (rowid, clue, answer, definition, annotation)
    VALUES (new.id, new.clue, new.answer, new.definition, new.annotation);
END;

CREATE TRIGGER IF NOT EXISTS clues_fts_ad AFTER DELETE ON clues BEGIN
    INSERT INTO clues_fts (clues_fts, rowid, clue, answer, definition, annotation)
    VALUES ('delete', old.id, old.clue, old.answer, old.definition, old.annotation);
END;

CREATE TRIGGER IF NOT EXISTS clues_fts_au AFTER UPDATE ON clues BEGIN
    INSERT INTO clues_fts (clues_fts, rowid, clue, answer, definition, annotation)
    VALUES ('delete', old.id, old.clue, old.answer, old.definition, old.annotation);
    INSERT INTO clues_fts (rowid, clue, answer, definition, annotation)
    VALUES (new.id, new.clue, new.answer, new.definition, new.annotation);
END;

-- Per-clue fodder pieces, for the breakdown view.
CREATE TABLE IF NOT EXISTS pieces (
    clue_id  INTEGER NOT NULL REFERENCES clues(id) ON DELETE CASCADE,
    idx      INTEGER NOT NULL,
    text     TEXT,
    letters  TEXT,
    gloss    TEXT,
    PRIMARY KEY (clue_id, idx)
);

-- One row per detected wordplay device.
CREATE TABLE IF NOT EXISTS devices (
    clue_id   INTEGER NOT NULL REFERENCES clues(id) ON DELETE CASCADE,
    idx       INTEGER NOT NULL,
    kind      TEXT NOT NULL,
    indicator TEXT,
    note      TEXT,
    PRIMARY KEY (clue_id, idx)
);

-- Highlighted spans within the clue text.
CREATE TABLE IF NOT EXISTS highlights (
    clue_id INTEGER NOT NULL REFERENCES clues(id) ON DELETE CASCADE,
    idx     INTEGER NOT NULL,
    start   INTEGER NOT NULL,
    end     INTEGER NOT NULL,
    text    TEXT,
    kind    TEXT,
    gloss   TEXT,
    PRIMARY KEY (clue_id, idx)
);

-- Cached aggregate counts for the reference section.
CREATE TABLE IF NOT EXISTS device_stats (
    kind       TEXT PRIMARY KEY,
    clue_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS source_stats (
    source     TEXT PRIMARY KEY,
    clue_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS build_meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def connect(db_path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# Columns added after the first release. A database built by an older version
# will not have them, and CREATE TABLE IF NOT EXISTS will not add them either,
# so they are applied separately.
_ADDED_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("clues", "cryptic_def", "INTEGER DEFAULT 0"),
)


def _apply_additions(conn: sqlite3.Connection) -> None:
    """Add any columns that have been introduced since the table was created."""
    for table, column, decl in _ADDED_COLUMNS:
        existing = {
            row["name"] for row in conn.execute(f"PRAGMA table_info({table})")
        }
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def init_db(db_path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = connect(db_path)
    conn.executescript(SCHEMA)
    _apply_additions(conn)
    conn.commit()
    return conn


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO build_meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute(
        "SELECT value FROM build_meta WHERE key = ?", (key,)
    ).fetchone()
    return row["value"] if row else None


def purge_source(conn: sqlite3.Connection, source: str) -> int:
    """Delete every clue from one source, along with its child rows.

    The child tables have ON DELETE CASCADE foreign keys, so deleting the
    clues is enough — but only when the foreign_keys pragma is on, which
    ``connect`` guarantees.
    """
    cur = conn.execute("DELETE FROM clues WHERE source = ?", (source,))
    conn.commit()
    return cur.rowcount


def purge_orphans(conn: sqlite3.Connection) -> dict[str, int]:
    """Remove child rows whose parent clue no longer exists.

    A database written by an older build (or edited by hand without the
    foreign_keys pragma) can be left with dangling pieces/devices/
    highlights. Those rows keep old clue ids alive, and SQLite will hand
    those same ids to new clues — which then trips the UNIQUE constraint
    on pieces(clue_id, idx).
    """
    removed: dict[str, int] = {}
    for table in ("pieces", "devices", "highlights"):
        cur = conn.execute(
            f"DELETE FROM {table} "
            f"WHERE clue_id NOT IN (SELECT id FROM clues)"
        )
        removed[table] = cur.rowcount
    conn.commit()
    return removed


def rebuild_stats(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM device_stats")
    conn.execute(
        """
        INSERT INTO device_stats (kind, clue_count)
        SELECT d.kind, COUNT(DISTINCT d.clue_id)
        FROM devices d
        JOIN clues c ON c.id = d.clue_id
        GROUP BY d.kind
        """
    )
    conn.execute("DELETE FROM source_stats")
    conn.execute(
        """
        INSERT INTO source_stats (source, clue_count)
        SELECT source, COUNT(*) FROM clues GROUP BY source
        """
    )
    conn.commit()
