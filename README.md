# Cryptic Crossword Explainer

A simple web app for **learning** how to solve cryptic crosswords. It collects
published cryptic clues together with the setters' own written explanations,
and shows you, step by step, how each answer is built from the clue.

The design goal is learning, not lookup: the answer is hidden until you ask for
it, the clue is colour-coded so you can see which part is the definition and
which part is wordplay, and each clue links to a plain-English lesson on the
device it uses.

## Getting started

```bash
git clone https://github.com/jwilkinson87/cryptic-crossword-solver.git
cd cryptic-crossword-solver/web
npm ci
npm run build
npm run start        # http://localhost:3000
```

That is the whole thing. The clue database and the generated indexes are
committed to the repository via [Git LFS](https://git-lfs.com), so a clone
comes with 10,289 ready-to-read clues already in place. No scraping, no
Python environment, no build step for the data.

> **Git LFS**: cloning pulls about 34 MB of LFS objects. If you would rather
> skip that, clone with `GIT_LFS_SKIP_SMUDGE=1` and build the data yourself
> using the pipeline below.

Prefer Docker? See [Running with Docker](#running-with-docker).

## What it does

| Page | What it's for |
| --- | --- |
| `/` | Browse and search the clue corpus. Filter by wordplay device or source. |
| `/clue/[id]` | A single clue with the answer, the setter's explanation, the pieces of wordplay, and a lesson on the device used. Where the setter has flagged their own definition as a cryptic one, the page explains why it can read oddly. |
| `/learn` | Quiz mode: guess the wordplay device before revealing the answer. |
| `/practice` | Practice mode: type the answer yourself, then check it. A **Hint** button gives help a step at a time — it points at the indicator word if the setter wrote one in the clue, then names the device, then highlights the wordplay, then the definition. Any step with nothing to point at is skipped, so the hints are only ever as long as the clue deserves. |
| `/reference` | Reference cards for every wordplay device, with examples. |
| `/solve` | Clue analyser: type a clue and its length and it pulls it apart — answers sharing a definition, anagrams, hidden strings, candidate fodder for each part of the answer, and the abbreviations a setter could use for each word. |

The site follows your operating system's light or dark preference, and the
toggle in the top right pins it to whichever you prefer. Your choice is
remembered on your own device.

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
```

**The commands below are only needed if you want to rebuild or extend the
data.** A clone already contains `data/clues.db` and the four generated JSON
indexes — they are committed via Git LFS, so the app works straight away.
Rebuild them only if you change the scrapers or the analysis rules:

```bash
# Scrape one or more sources into data/clues.db
python -m pipeline.scrape --source times_xwd_times,fifteensquared,1across --delay 0.3

# Rebuild the aggregate statistics tables
python -m pipeline.scrape --stats-only

# Recompute the wordplay analysis for every clue (after changing the rules)
python -m pipeline.reanalyse

# Rebuild the word list used by the /solve analyser
python -m pipeline.wordlist

# Rebuild the crossword-answer thesaurus used by the /solve analyser
python -m pipeline.synonyms

# Rebuild the indicator vocabulary used by the /solve analyser
python -m pipeline.indicators

# Rebuild the abbreviation list used by the /solve analyser
python -m pipeline.abbreviations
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
| `pipeline/wordlist.py` | Builds `data/wordlist.json`, the word list the `/solve` analyser uses. |
| `pipeline/synonyms.py` | Builds `data/synonyms.json`, the crossword-answer thesaurus the `/solve` analyser uses. |
| `pipeline/indicators.py` | Builds `data/indicators.json`, the indicator vocabulary the `/solve` analyser uses. |
| `pipeline/abbreviations.py` | Builds `data/abbreviations.json`, the abbreviation list the `/solve` analyser uses. |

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

If you cloned the repository, the database and the generated indexes are
already there (they travel via Git LFS). You only need `git lfs install` once
per machine; otherwise clone with `GIT_LFS_SKIP_SMUDGE=1` and build the data
yourself.

The app finds the database by looking for `data/clues.db` relative to the
project root, so keep the `data/` directory next to the `web/` directory.

## Running with Docker

The image builds the Next.js app and serves it with `next start`. The clue
database is **not** baked into the image — it is mounted from `./data`, so you
can re-scrape and restart without rebuilding.

```bash
# Build the image
docker compose build

# Run it on http://localhost:3000
docker compose up -d

# Follow the logs
docker compose logs -f

# Stop it
docker compose down
```
Without Compose:

```bash
docker build -t cryptic-crossword-explainer .
docker run --rm -p 3000:3000 -v "$PWD/data:/app/data" cryptic-crossword-explainer
```

The container runs as an unprivileged user and has a healthcheck that polls
`/`. `docker compose ps` should show the service as `healthy` a few seconds
after it starts.

Because `data/` is mounted rather than baked in, the container reads whatever
is on your disk — which after a clone is the committed database, and after a
re-scrape is your fresh one. The same mount works for the JSON indexes.

### Building the database

**You do not have to.** The database and the four generated JSON indexes are
committed to this repository via [Git LFS](https://git-lfs.com), so a fresh
clone comes with everything the app needs:

```bash
git clone git@github.com:jwilkinson87/cryptic-crossword-solver.git
cd cryptic-crossword-solver
cd web && npm ci && npm run build && npm run start   # http://localhost:3000
```

Cloning pulls about 33 MB of LFS objects. If you would rather not fetch them
(or have no `git lfs` installed), clone with `GIT_LFS_SKIP_SMUDGE=1` and build
the data yourself with the pipeline described above.

The files that travel with the repository are:

| File | What it is |
| --- | --- |
| `data/clues.db` | The SQLite database: 10,289 clues with answers, definitions and the setters' own explanations. |
| `data/synonyms.json` | The crossword-answer thesaurus behind "Synonyms for each word" and "Answers sharing a definition". |
| `data/wordlist.json` | The dictionary the `/solve` analyser searches. |
| `data/indicators.json` | The indicator vocabulary behind "Potential indicators". |
| `data/abbreviations.json` | The abbreviation list behind "Abbreviations". |

The raw scrape cache under `data/raw/` is **not** committed — it is large and
easily regenerated.

Everything below describes how those files are built, in case you want to
rebuild them or extend the corpus.

The database is generated by the Python pipeline described above, which needs to
run on the host before the app has anything to show. Once `data/clues.db`
exists, start the app and it will pick it up.

`data/wordlist.json` is generated the same way by `pipeline/wordlist.py`, and is
what the `/solve` analyser searches. It merges every answer in the corpus with
the system dictionary, scoring each word by how often it turns up as a crossword
answer — so common crossword vocabulary ranks above obscure dictionary entries.

`data/synonyms.json` is generated by `pipeline/synonyms.py` and is the
crossword-answer thesaurus behind the "Synonyms for each word" and "Answers
sharing a definition" sections.
It is built from the [jeggers/crosswords](https://huggingface.co/datasets/jeggers/crosswords)
dataset (ODbL-1.0), which is the same upstream corpus this project already
scrape — but published as a CSV that includes the definition column, which the
live API drops. Download it once before building the thesaurus:

```bash
mkdir -p data/raw
curl -L -o data/raw/jeggers_crosswords.csv \
  https://huggingface.co/datasets/jeggers/crosswords/resolve/main/crosswords.csv
python -m pipeline.synonyms
```

The builder also drops definitions that are only a determiner, pronoun or
adverb ("another", "this", "Many", "hurriedly"), because those are fragments
of the wordplay rather than definitions.

`data/indicators.json` is generated by `pipeline/indicators.py` and holds the
indicator vocabulary behind the "Potential indicators" section. It is derived
from the corpus alone — the setters' own notes name the device, and the words
that appear far more often alongside a device than in general are ranked
statistically — so it needs nothing beyond `data/clues.db`.

`data/abbreviations.json` is generated by `pipeline/abbreviations.py` and holds
the list behind the "Abbreviations" section. Its source is **Ross Beresford's
abbreviation list**, compiled in 1992 for `rec.puzzles.crosswords` and since
maintained in the
[mhl/cryptic-crossword-indicators-and-abbreviations](https://github.com/mhl/cryptic-crossword-indicators-and-abbreviations)
repository. It is by far the most thorough list in circulation — 1,063
abbreviations covering 3,077 senses, from the two-letter standards to the
very obscure.

The list is published as abbreviation→meanings and is inverted here, because a
solver needs to go from a clue word to the abbreviations available for it.
Two things happen on the way:

* **Proper nouns are dropped.** The list includes abbreviations that stand for
  a *specific* named thing — COLE for Old King Cole, REINE for the French
  queen, TOM for the cat in the nursery rhyme. Those are not valid for the
  generic clue word, so a solver looking for "king" would be sent chasing a
  word that cannot exist. The builder identifies them by capitalisation, by a
  curated list of names, and by the glossary itself.
* **Abbreviations that are ordinary words are indexed under their own
  spelling.** "Cat" is a jazz fan and "Tor" is a hill, so a clue containing
  either is using the abbreviation — but the glossary says "jazz fan" and
  "hill", never "cat" and "tor". Those are keyed by their own spelling too.

The source list is downloaded once and cached at `data/abbreviations.yml`, so
the build works offline afterwards. To refresh it:

```bash
python -m pipeline.abbreviations
```

All five files live under `data/`, so they reach the container through the same
volume mount. They are committed via Git LFS, so a clone already has them.

## The clue analyser (`/solve`)

Type a clue and the length of its answer, and the page tries to pull the clue
apart:

- **Whole answers in the clue** — words that are themselves crossword answers,
  which are often the definition or a fodder piece in disguise.
- **Synonyms for each word** — for every word in your clue, the published
  crossword answers whose own definition matches that word, grouped by letter
  count. Each word is a collapsed card, and the lengths matching your
  enumeration are listed first. This is the closest thing to a thesaurus for
  crosswords, and it is where you will usually find the definition.

  The source dataset's "definition" is really the setter's *underlined* span in
  the clue, which is often wordplay rather than a description — in "Alfred
  leaves one country for **another**" the underlined word is the fodder, not
  the meaning. Two tests keep that noise out. First, the word has to *carry*
  the definition: it must be the whole definition or head the phrase, so
  "citizen of **another** country" does not make "another" look like a
  synonym of ISRAELI, and "one often finishing **second**" files BRIDESMAID
  under "second" rather than under "finishing". Second, the gloss has to be
  convincing: a definition shared by several answers ("girl" → 246 names) is
  a real category gloss and is always trusted, while a single-answer gloss is
  only trusted when it is short enough that the word cannot be incidental.
  Each card also lists the definitions its answers came from, so you can see
  why they are there.
- **Answers sharing a definition** — published crossword answers whose own
  definition matches the wording of your clue, grouped by definition and
  labelled with the parts of the enumeration they fit. This is usually where
  the definition sits, and each group comes with a few real clues that used
  it, so you can see how the definition is normally applied.
- **Significant anagrams** — runs of clue words that anagram into a real word.
  Reversals and single-letter swaps are filtered out, so "OUT" doesn't get
  reported as an anagram of "TOU".
- **Hidden in the clue** — strings inside the clue that spell a word of the
  right length. Candidates have to start and end on a word boundary, which
  keeps fragments like "ANCIEN" out of the results.
- **Possible wordplay elements** — for each part of the enumeration, words of
  the right length that could supply it.
- **Potential indicators** (collapsed) — the words setters use to signal which
  device to use. Any match in your own clue is listed first, then the whole
  vocabulary per device, so you can learn the indicator words rather than just
  being told the answer.

  The vocabulary is built from the corpus itself: the setters' own notes name
  the device ("anagram", "inside", "without", "sounds like"), and the words that
  appear far more often in clues using a device than in clues generally are
  ranked statistically. It is worth knowing that **the indicator is usually not
  in the clue** — in only about 7% of cases does the setter's phrase actually
  appear there, because they name the device in their notes instead. "Doctor
  cared about learner giving shelter" is an anagram with no anagram indicator
  written anywhere in the clue. So this section is a teaching reference for the
  vocabulary, not a solver, and it is deliberately tucked away in an accordion.
  Charade and double definition have no indicator at all — that is rather the
  point of them.
- **Abbreviations** — the recognised abbreviations a setter could use for each
  word in your clue. A setter cannot abbreviate a word to its initial letter
  at will: the abbreviation has to be one the crossword recognises. "Sailor"
  can be AB (able seaman), RN (Royal Navy) or OS (old salt); "doctor" can be
  DR, MB, MD or MO. Knowing which of those the crossword would accept is what
  turns a plausible guess into a real answer.

  The list is inverted for this purpose: it is published as
  abbreviation→meanings, but a solver works from the clue, so it is indexed by
  clue word instead. Each entry shows what the abbreviation stands for, and
  flags the two kinds the source marks: the ones only used in advanced cryptic
  puzzles, and the ones some setters regard as unsound.

The enumeration accepts the usual crossword shorthand: `3-4,7` is a three-letter
word, a four-letter word and a seven-letter word.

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
