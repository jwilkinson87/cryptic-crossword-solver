"""Re-run the analysis over every clue in the database.

The analyser lives in the pipeline, not in the web app, so when the
detection rules change the stored ``wordplay``/``pieces``/``devices``/
``highlights`` rows go stale.  This script recomputes them in place.

    python -m pipeline.reanalyse
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline.analyze import analyse
from pipeline.db import DEFAULT_DB, connect, init_db, rebuild_stats


def reanalyse(db_path: Path = DEFAULT_DB, batch: int = 500) -> dict:
    conn = init_db(db_path)
    rows = conn.execute(
        "SELECT id, clue, answer, definition, annotation FROM clues"
    ).fetchall()

    updated = 0
    for start in range(0, len(rows), batch):
        chunk = rows[start : start + batch]
        for row in chunk:
            clue_id, clue, answer, definition, annotation = row
            analysis = analyse(
                annotation or "",
                clue=clue or "",
                definition=definition,
                answer=answer or "",
            )
            wordplay = ",".join(analysis.device_kinds)
            indicator = next(
                (d.indicator for d in analysis.devices if d.indicator), None
            )

            conn.execute(
                "DELETE FROM pieces WHERE clue_id = ?", (clue_id,)
            )
            conn.execute(
                "DELETE FROM devices WHERE clue_id = ?", (clue_id,)
            )
            conn.execute(
                "DELETE FROM highlights WHERE clue_id = ?", (clue_id,)
            )

            for i, piece in enumerate(analysis.pieces):
                conn.execute(
                    "INSERT INTO pieces (clue_id, idx, text, letters, gloss) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (clue_id, i, piece.text, piece.letters, piece.gloss),
                )
            for i, dev in enumerate(analysis.devices):
                conn.execute(
                    "INSERT INTO devices (clue_id, idx, kind, indicator, note) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (clue_id, i, dev.kind, dev.indicator, dev.note),
                )
            for i, hl in enumerate(analysis.highlights):
                conn.execute(
                    "INSERT INTO highlights "
                    "(clue_id, idx, start, end, text, kind, gloss) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (clue_id, i, hl.start, hl.end, hl.text, hl.kind, hl.gloss),
                )
            conn.execute(
                "UPDATE clues SET wordplay = ?, indicator = ?, confidence = ?, "
                "cryptic_def = ? WHERE id = ?",
                (
                    wordplay,
                    indicator,
                    analysis.confidence,
                    1 if analysis.cryptic_definition else 0,
                    clue_id,
                ),
            )
            updated += 1
        conn.commit()
        print(f"  {updated}/{len(rows)}", end="\r", flush=True)

    print(f"  {updated}/{len(rows)} clues re-analysed")
    rebuild_stats(conn)
    conn.close()
    return {"clues": updated}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(DEFAULT_DB), help="Path to the SQLite file")
    args = ap.parse_args()
    reanalyse(Path(args.db))


if __name__ == "__main__":
    main()
