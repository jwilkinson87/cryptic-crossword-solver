# Cryptic Crossword Explainer

A simple web app for **learning** how to solve cryptic crosswords. It collects
published cryptic clues together with the setters' own written explanations,
and shows you, step by step, how each answer is built from the clue.

The design goal is learning, not lookup: the answer is hidden until you ask for
it, the clue is colour-coded so you can see which part is the definition and
which part is wordplay, and each clue links to a plain-English lesson on the
device it uses.

## What it does

| Page | What it's for |
| --- | --- |
| `/` | Browse and search the clue corpus. Filter by wordplay device or source. |
| `/clue/[id]` | A single clue with the answer, the setter's explanation, the pieces of wordplay, and a lesson on the device used. |
| `/learn` | Quiz mode: guess the wordplay device before revealing the answer. |
| `/practice` | Practice mode: type the answer yourself, then check it. |
| `/reference` | Reference cards for every wordplay device, with examples. |

## The corpus

The scrapers currently cover three blogs, which between them publish the
setters' own solutions for thousands of clues:

| Source | Clues | Site |
| --- | --- | --- |
| Fifteen Squared | ~6,500 | fifteensquared.net — Guardian, FT, Times, Independent, Telegraph, … |
| Times for the Times | ~3,300 | times-xwd-times.livejournal.com — The Times, Sunday Times, Mephisto |
| 1Across | ~480 | 1across.org — a mixed bag of constructors' puzzles |

Roughly 98% of clues come with a written explanation. The rest are stored with
their clue and answer only, and are hidden from the browse page.

## How it works

### 1. The pipeline (`pipeline/`)

Python scrapers fetch puzzle pages from crossword blogs, parse out the clue,
answer, enumeration, definition and the setter's explanation, run a lightweight
analysis over the explanation to work out which wordplay devices were used, and
write everything into a SQLite database.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Scrape one or more sources into data/clues.db
python -m pipeline.scrape --source times_xwd_times,fifteensquared,1across --delay 0.3

# Rebuild the aggregate statistics tables
python -m pipeline.scrape --stats-only

# Recompute the wordplay analysis for every clue (after changing the rules)
python -m pipeline.reanalyse
```

Raw HTML is cached under `data/raw/` keyed by a hash of the URL, so re-runs are
cheap and don't hammer the source sites.

> Run one source at a time. The scraper takes an exclusive lock on the
> database while it runs, so a second scrape will refuse to start rather than
> corrupt the file.

Modules:

| Module | Responsibility |
| --- | --- |
| `pipeline/sources.py` | The source registry: how to discover and parse each site. |
| `pipeline/htmlparse.py` | Shared HTML → (clue, answer, annotation, definition) helpers. |
| `pipeline/fifteen.py` | A dedicated parser for FifteenSquared, whose pages use many different layouts. |
| `pipeline/analyze.py` | Works out which wordplay devices a clue uses, and where in the clue they apply. |
| `pipeline/lessons.py` | The plain-English teaching content for each device. |
| `pipeline/db.py` | SQLite schema, FTS5 index, and statistics tables. |
| `pipeline/scrape.py` | The command-line entry point. |
| `pipeline/reanalyse.py` | Re-runs the analysis over every clue already in the database. |
| `pipeline/backfill_metadata.py` | Repairs puzzle names and dates on already-scraped rows. |

### 2. The web app (`web/`)

Next.js 16 (App Router), React 19, TypeScript, Tailwind v4 and
`better-sqlite3`. The database is read directly at request time — no API layer.

```bash
cd web
npm install
npm run dev      # http://localhost:3000
npm run build    # production build
npm run typecheck
```

The app finds the database by looking for `data/clues.db` relative to the
project root, so keep the `data/` directory next to the `web/` directory.

## Contributing a source

Each source in `pipeline/sources.py` is a `Source` describing how to find its
puzzle pages and how to parse them. The parser for table-based sites
(`parse_table_source`) auto-detects several common column layouts; if your
source uses a new one, add it to `_detect_layout` and the matching handler.

After adding a source, run it and check that the clue count and the
explanation rate are sensible:

```bash
python -m pipeline.scrape --source yoursource --limit 20
python -c "import sqlite3; c=sqlite3.connect('data/clues.db'); print(c.execute(\"SELECT count(*), sum(annotation IS NOT NULL) FROM clues WHERE source='yoursource'\").fetchone())"
```

To start a source over from scratch, purge its rows first:

```bash
python -m pipeline.scrape --source yoursource --purge-source yoursource --limit 20
```

## Licence

Code is MIT licensed — see [LICENSE](LICENSE).

The clue data is derived from the [eigenfoo/cryptics](https://github.com/eigenfoo/cryptics)
dataset and is licensed under the Open Database License (ODbL) 1.0. See
[ATTRIBUTION.md](ATTRIBUTION.md) for the full details.
