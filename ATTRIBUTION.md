# Attribution

## The clue data

The clues, answers, definitions and setters' explanations in `data/clues.db`
are derived from the **[eigenfoo/cryptics](https://github.com/eigenfoo/cryptics)**
dataset, created by [eigenfoo](https://github.com/eigenfoo).

The upstream project aggregates and publishes cryptic crossword clues from a
number of public sources, and its dataset is released under the
**Open Database License (ODbL) v1.0**.

The ODbl requires that the database be attributed. This project:

* credits the original dataset and its author,
* links to the upstream repository,
* keeps the same licence for the derived database, and
* does not imply that the original author endorses this application.

The database contents in this repository are therefore made available under
the **Open Database License (ODbL) v1.0**. The database is committed to the
repository via Git LFS, so it is redistributed as part of this project.

> You are free to share and adapt the database. If you do, you must attribute
> the original source and keep the same licence. See
> <https://opendatacommons.org/licenses/odbl/1-0/> for the full text.

## The underlying puzzle sources

The explanations were originally published by the crossword setters and
publications whose sites the upstream dataset reads. Where a source is
identifiable, the web app links back to the original puzzle page so you can
read the setter's own note in context.

Sources scraped by this project include:

* **Times for the Times** — `times-xwd-times.livejournal.com`
* **Fifteen Squared** — `fifteensquared.net`
* **1Across** — `1across.org`

All puzzle content, including the setters' explanations, remains the property
of its respective authors and publications. This project redistributes it
under the ODbl as permitted by the upstream dataset's licence.

## The crossword-answer thesaurus

`data/synonyms.json` — the thesaurus behind the "Answers sharing a definition"
section on the `/solve` page — is derived from the
**[jeggers/crosswords](https://huggingface.co/datasets/jeggers/crosswords)**
dataset, a redistribution of the same upstream corpus described above, published
as a CSV that retains the definition column. It is licensed under the
**Open Database License (ODbL) v1.0**, the same terms as the rest of the clue
data, and is attributed here for the same reasons.

## The abbreviation list

`data/abbreviations.json` — the list behind the "Abbreviations" section on the
`/solve` page — is derived from **Ross Beresford's abbreviation list**, a
compilation posted to `rec.puzzles.crosswords` in 1992 and since maintained as
`indicators.yml` in the
[mhl/cryptic-crossword-indicators-and-abbreviations](https://github.com/mhl/cryptic-crossword-indicators-and-abbreviations)
repository.

The upstream repository carries no explicit licence, so the list is used here
as the source of a private, locally-run project rather than as a redistributed
work.

The vocabulary is credited to Ross Beresford, who compiled the original list,
and to the maintainers of the repository that has kept it current since. The
list is reproduced here in a transformed form: the abbreviation→meaning pairs
are inverted into clue word→abbreviations, proper-noun abbreviations that
stand for a specific named thing are excluded, and abbreviations that are
themselves ordinary words are additionally keyed by their own spelling.

## The parser code

The HTML table-parsing logic in `pipeline/htmlparse.py` was adapted from the
`cryptics` library by eigenfoo (<https://github.com/eigenfoo/cryptics>), which
is MIT licensed. The original copyright notice is retained above that
function.

The rest of the pipeline (`pipeline/analyze.py`, `pipeline/lessons.py`,
`pipeline/scrape.py`, `pipeline/db.py`, `pipeline/abbreviations.py`) and the
entire web application are original work for this project and are MIT
licensed.

## Fonts and styling

The interface uses system fonts only. No third-party fonts, icons or
JavaScript libraries are bundled beyond the project's own dependencies.
