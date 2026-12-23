"use client";

import { useMemo, useState } from "react";
import {
  analyse,
  buildAnagramIndex,
  MAX_SYNONYM_PER_LENGTH,
  parseEnumeration,
  setCorpusFrequencies,
  type Analysis,
} from "@/lib/solver";

interface Props {
  byLength: Record<string, string[]>;
  corpusCounts: Record<string, number>;
  wordCount: number;
  /** Crossword-answer thesaurus: word -> definitions, definition -> answers. */
  synonymIndex: {
    byWord: Record<string, string[]>;
    definitions: Record<string, string[]>;
    examples?: Record<string, [string, string][]>;
    byWordAnswers?: Record<string, Record<string, string[]>>;
    /**
     * Word -> definition -> how well the definition expresses the word.
     * 3 = the definition is the word, 2 = the word heads the phrase,
     * 1 = the word only appears somewhere inside the phrase.
     */
    quality?: Record<string, Record<string, number>>;
  } | null;
  /** How many distinct definitions the thesaurus knows about. */
  synonymCount: number;
  /** Indicator vocabulary: device -> the phrases and words that signal it. */
  indicatorIndex: {
    devices: Record<
      string,
      {
        label: string;
        clues: number;
        phrases: { phrase: string; uses: number; inClues?: number }[];
        words: {
          word: string;
          count: number;
          lift: number;
          tier: "strong" | "weak";
        }[];
      }
    >;
  } | null;
  /** Recognised abbreviations: clue word -> the abbreviations for it. */
  abbreviationIndex: {
    words: Record<
      string,
      {
        abbreviations: {
          abbreviation: string;
          meanings: string[];
          quality: "standard" | "advanced" | "unsound";
          uses: number;
        }[];
      }
    >;
  } | null;
}

const EXAMPLES = [
  { clue: "Frighten a bird out of trees (8)", enum: "8" },
  { clue: "Nut out, with fruit on top (3,4)", enum: "3,4" },
  { clue: "Grasp in storm, oddly (6)", enum: "6" },
];

export function SolverPanel({
  byLength,
  corpusCounts,
  wordCount,
  synonymIndex,
  synonymCount,
  indicatorIndex,
  abbreviationIndex,
}: Props) {
  const [clue, setClue] = useState("");
  const [enumeration, setEnumeration] = useState("");

  const counts = useMemo(() => {
    const m = new Map<string, number>();
    for (const [k, v] of Object.entries(corpusCounts)) m.set(k, v);
    setCorpusFrequencies(m);
    return m;
  }, [corpusCounts]);

  const anagramIndex = useMemo(
    () => buildAnagramIndex(byLength),
    [byLength],
  );

  const groups = useMemo(
    () => parseEnumeration(enumeration),
    [enumeration],
  );

  const analysis: Analysis | null = useMemo(() => {
    if (!clue.trim()) return null;
    return analyse({
      clue,
      enumeration,
      byLength,
      corpusCounts: counts,
      anagramIndex,
      synonymIndex,
      indicatorIndex,
      abbreviationIndex,
    });
  }, [
    clue,
    enumeration,
    byLength,
    counts,
    anagramIndex,
    synonymIndex,
    indicatorIndex,
    abbreviationIndex,
  ]);

  return (
    <div className="space-y-6">
      <form
        className="card space-y-4 p-4"
        onSubmit={(e) => e.preventDefault()}
      >
        <div>
          <label
            htmlFor="solve-clue"
            className="mb-1.5 block text-xs font-medium tracking-wide text-ink-500 uppercase"
          >
            Clue
          </label>
          <textarea
            id="solve-clue"
            value={clue}
            onChange={(e) => setClue(e.target.value)}
            rows={2}
            placeholder="Frighten a bird out of trees"
            className="input font-serif text-lg"
          />
        </div>

        <div className="flex flex-wrap items-end gap-3">
          <div className="w-40">
            <label
              htmlFor="solve-enum"
              className="mb-1.5 block text-xs font-medium tracking-wide text-ink-500 uppercase"
            >
              Answer length
            </label>
            <input
              id="solve-enum"
              value={enumeration}
              onChange={(e) => setEnumeration(e.target.value)}
              placeholder="3-4,7"
              className="input font-mono"
            />
          </div>
          <p className="flex-1 pb-2 text-xs text-ink-500">
            Use commas for separate words and hyphens within one word, e.g.{" "}
            <code className="font-mono">3-4,7</code> for a three-letter word, a
            four-letter word and a seven-letter word.
          </p>
        </div>

        {groups.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {groups.map((g) => (
              <span key={g.label} className="chip font-mono">
                {g.label}
                <span className="opacity-60">{g.total} letters</span>
              </span>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 border-t border-ink-200 pt-3 dark:border-ink-800">
          <span className="text-xs text-ink-500">Try:</span>
          {EXAMPLES.map((ex) => (
            <button
              key={ex.clue}
              type="button"
              onClick={() => {
                setClue(ex.clue);
                setEnumeration(ex.enum);
              }}
              className="chip cursor-pointer hover:bg-ink-100 dark:hover:bg-ink-800"
            >
              {ex.clue}
            </button>
          ))}
        </div>
      </form>

      {!analysis && (
        <div className="card px-6 py-12 text-center text-sm text-ink-500">
          Type a clue above and this page will start pulling it apart.
        </div>
      )}

      {analysis && (
        <Results
          analysis={analysis}
          wordCount={wordCount}
          synonymCount={synonymCount}
          indicatorIndex={indicatorIndex}
        />
      )}
    </div>
  );
}

function Results({
  analysis,
  wordCount,
  synonymCount,
  indicatorIndex,
}: {
  analysis: Analysis;
  wordCount: number;
  synonymCount: number;
  indicatorIndex: {
    devices: Record<
      string,
      {
        label: string;
        clues: number;
        phrases: { phrase: string; uses: number; inClues?: number }[];
        words: {
          word: string;
          count: number;
          lift: number;
          tier: "strong" | "weak";
        }[];
      }
    >;
  } | null;
}) {
  const {
    groups,
    clueWords,
    anagrams,
    hidden,
    groupSuggestions,
    wholeAnswers,
    synonyms,
    synonymWords,
    indicatorHints,
    abbreviations,
  } = analysis;

  const nothing =
    anagrams.length === 0 &&
    hidden.length === 0 &&
    groupSuggestions.length === 0 &&
    wholeAnswers.length === 0 &&
    synonyms.length === 0 &&
    synonymWords.length === 0 &&
    indicatorHints.length === 0 &&
    abbreviations.length === 0;

  return (
    <div className="space-y-5">
      {wholeAnswers.length > 0 && (
        <section className="card p-5">
          <SectionHeading
            title="Whole answers in the clue"
            hint="These words appear in the clue and are also crossword answers in their own right."
          />
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {wholeAnswers.map((w) => (
              <li key={w.word}>
                <span className="chip dev-chip dev-charade font-mono">
                  {w.word}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {(indicatorHints.length > 0 || indicatorIndex) && (
        <details className="card group p-5">
          <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
            <SectionHeading
              title="Potential indicators"
              hint="The words setters use to signal how an answer is built. Anything in your clue that matches is listed first."
            />
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="chip text-[11px]">
                {indicatorHints.length > 0
                  ? `${indicatorHints.length} in your clue`
                  : "reference"}
              </span>
              <span className="transition-transform group-open:rotate-90">&rsaquo;</span>
            </div>
          </summary>

          {indicatorHints.length > 0 && (
            <div className="mt-3">
              <p className="text-xs font-medium tracking-wide text-ink-500 uppercase">
                In your clue
              </p>
              <ul className="mt-1.5 space-y-1.5">
                {indicatorHints.map((h) => (
                  <li
                    key={`${h.device}:${h.word}:${h.confidence}`}
                    className="flex flex-wrap items-baseline gap-x-2 gap-y-1"
                  >
                    <span className={`chip dev-chip dev-${h.device} text-[11px]`}>
                      {h.label}
                    </span>
                    <span className="font-mono font-semibold">{h.word}</span>
                    <span className="text-sm text-ink-500">
                      {h.confidence === "phrase"
                        ? "a phrase setters use for this device"
                        : h.confidence === "strong"
                          ? "a common word in clues like this"
                          : "sometimes used in clues like this"}
                    </span>
                    <span className="chip text-[11px]">
                      {h.uses.toLocaleString()} clue{h.uses === 1 ? "" : "s"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {indicatorIndex && (
            <div className="mt-5">
              <p className="text-xs font-medium tracking-wide text-ink-500 uppercase">
                The vocabulary setters use
              </p>
              <p className="mt-1 text-sm text-ink-500">
                Most indicators never appear in the clue itself — the setter
                names the device in their notes instead. This is the full
                list, so you can learn to spot them yourself.
              </p>
              <div className="mt-3 space-y-2">
                {Object.entries(indicatorIndex.devices).map(([device, info]) => {
                  const realPhrases = info.phrases.filter(
                    (p) => (p.inClues ?? 0) > 0,
                  );
                  const labelPhrases = info.phrases.filter(
                    (p) => (p.inClues ?? 0) === 0,
                  );
                  const hasVocabulary =
                    realPhrases.length > 0 ||
                    labelPhrases.length > 0 ||
                    info.words.length > 0;
                  return (
                    <details key={device} className="group/dev rounded-lg border border-ink-100 dark:border-ink-800">
                      <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-2 p-3 [&::-webkit-details-marker]:hidden">
                        <span className={`chip dev-chip dev-${device} text-[11px]`}>
                          {info.label}
                        </span>
                        <span className="text-xs text-ink-500">
                          {info.clues.toLocaleString()} clue
                          {info.clues === 1 ? "" : "s"} in the corpus
                        </span>
                        {!hasVocabulary && (
                          <span className="text-xs text-ink-500">
                            — no indicator; the clue reads as two definitions
                            side by side
                          </span>
                        )}
                        {hasVocabulary && (
                          <span className="transition-transform group-open/dev:rotate-90">
                            &rsaquo;
                          </span>
                        )}
                      </summary>
                      {hasVocabulary && (
                        <div className="px-3 pb-3">
                          {realPhrases.length > 0 && (
                            <>
                              <p className="text-xs text-ink-500">
                                Words setters use:
                              </p>
                              <ul className="mt-1 flex flex-wrap gap-1.5">
                                {realPhrases.map((p) => (
                                  <li key={p.phrase}>
                                    <span
                                      className="chip font-mono text-[11px]"
                                      title={`used by ${p.uses} setters for this device`}
                                    >
                                      {p.phrase}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            </>
                          )}
                          {labelPhrases.length > 0 && (
                            <>
                              <p className="mt-2 text-xs text-ink-500">
                                Setter&apos;s words for it:
                              </p>
                              <ul className="mt-1 flex flex-wrap gap-1.5 opacity-60">
                                {labelPhrases.map((p) => (
                                  <li key={p.phrase}>
                                    <span
                                      className="chip font-mono text-[11px]"
                                      title={`how setters usually name this device in their notes`}
                                    >
                                      {p.phrase}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            </>
                          )}
                          {info.words.length > 0 && (
                            <>
                              <p className="mt-2 text-xs text-ink-500">
                                Words that often hint at this:
                              </p>
                              <ul className="mt-1 flex flex-wrap gap-1.5">
                                {info.words.slice(0, 18).map((w) => (
                                  <li key={w.word}>
                                    <span
                                      className="chip font-mono text-[11px]"
                                      title={`appears in ${w.count} clues using this device (${w.lift}x more often than chance)`}
                                    >
                                      {w.word}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            </>
                          )}
                        </div>
                      )}
                    </details>
                  );
                })}
              </div>
            </div>
          )}
        </details>
      )}

      {abbreviations.length > 0 && (
        <section className="card p-5">
          <SectionHeading
            title="Abbreviations"
            hint="The recognised abbreviations a setter could use for each word in your clue."
          />
          <ul className="mt-3 space-y-3">
            {abbreviations.map((a) => (
              <li key={a.word}>
                <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                  <h3 className="font-serif text-base font-semibold">
                    {a.word}
                  </h3>
                  <span className="text-xs text-ink-500">
                    {a.abbreviations.length} abbreviation
                    {a.abbreviations.length === 1 ? "" : "s"}
                  </span>
                </div>
                <ul className="mt-1.5 space-y-1">
                  {a.abbreviations.map((ab) => (
                    <li
                      key={`${ab.abbreviation}-meanings`}
                      className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5"
                    >
                      <span
                        className="chip font-mono"
                        title={ab.meanings.join(", ")}
                      >
                        {ab.abbreviation}
                      </span>
                      <span className="text-xs text-ink-500">
                        {ab.meanings.join(", ")}
                      </span>
                      {ab.quality !== "standard" && (
                        <span
                          className="chip text-[10px]"
                          title={
                            ab.quality === "advanced"
                              ? "generally only found in advanced cryptic crosswords"
                              : "regarded as unsound by some setters"
                          }
                        >
                          {ab.quality}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </section>
      )}

      {synonymWords.length > 0 && (
        <section className="space-y-3">
          <SectionHeading
            title="Synonyms for each word"
            hint="Published answers whose own definition matches that word of your clue, grouped by length. Only definitions where the word really carries the meaning are shown."
          />
          {synonymWords.map((s) => (
            <details key={s.word} className="card group p-5">
              <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
                <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                  <h3 className="font-serif text-lg font-semibold">{s.word}</h3>
                  <span className="text-xs text-ink-500">
                    {s.byLength.reduce((n, b) => n + b.answers.length, 0)} answers
                  </span>
                  <span className="transition-transform group-open:rotate-90">
                    &rsaquo;
                  </span>
                </div>
              </summary>
              <div className="mt-3 space-y-3">
                {s.definitions.length > 0 && (
                  <div>
                    <p className="text-xs font-medium tracking-wide text-ink-500 uppercase">
                      Clued as
                    </p>
                    <ul className="mt-1.5 flex flex-wrap gap-1.5">
                      {s.definitions.slice(0, 12).map((d) => (
                        <li key={d.definition}>
                          <span className="chip">{d.definition}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {s.byLength.map((bucket) => (
                  <div key={bucket.length}>
                    <p className="text-xs font-medium tracking-wide text-ink-500 uppercase">
                      {bucket.length} letter{bucket.length === 1 ? "" : "s"}
                    </p>
                    <ul className="mt-1.5 flex flex-wrap gap-1.5">
                      {bucket.answers.slice(0, MAX_SYNONYM_PER_LENGTH).map((a) => (
                        <li key={a}>
                          <span className="chip font-mono">{a}</span>
                        </li>
                      ))}
                    </ul>
                    {bucket.answers.length > MAX_SYNONYM_PER_LENGTH && (
                      <p className="mt-1 text-xs text-ink-400">
                        and {bucket.answers.length - MAX_SYNONYM_PER_LENGTH} more
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </details>
          ))}
        </section>
      )}

      {synonyms.length > 0 && (
        <details className="card group p-5">
          <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
            <SectionHeading
              title="Answers sharing a definition"
              hint="Published crossword answers whose own definition matches the wording of your clue. This is usually where the definition sits."
            />
            <p className="mt-2 flex items-center gap-1.5 text-xs text-ink-500">
              <span className="chip font-mono">
                {synonyms.length} definition{synonyms.length === 1 ? "" : "s"}
              </span>
              <span className="transition-transform group-open:rotate-90">
                &rsaquo;
              </span>
              <span className="group-open:hidden">Show</span>
              <span className="hidden group-open:inline">Hide</span>
            </p>
          </summary>
          <div className="mt-4 space-y-3">
            {synonyms.map((s) => (
            <div key={s.definition} className="card p-5">
              <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                <h3 className="font-serif text-lg font-semibold">
                  {s.definition}
                </h3>
                {s.fits.length > 0 && (
                  <span className="chip dev-chip dev-hidden">
                    fits {s.fits.join(", ")}
                  </span>
                )}
                <span className="text-xs text-ink-500">
                  {s.answers.length} answer{s.answers.length === 1 ? "" : "s"}
                </span>
              </div>
              <ul className="mt-3 flex flex-wrap gap-1.5">
                {s.answers.map((a) => (
                  <li key={a}>
                    <span className="chip font-mono">{a}</span>
                  </li>
                ))}
              </ul>
              {s.examples.length > 0 && (
                <div className="mt-3 border-t border-ink-100 pt-2 dark:border-ink-800">
                  <p className="text-xs font-medium tracking-wide text-ink-500 uppercase">
                    Seen in the wild
                  </p>
                  <ul className="mt-1.5 space-y-1">
                    {s.examples.map((ex) => (
                      <li key={ex.clue} className="text-sm">
                        <span className="font-serif">{ex.clue}</span>
                        <span className="text-ink-500"> — </span>
                        <span className="font-mono font-semibold">
                          {ex.answer}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
            ))}
          </div>
        </details>
      )}

      {anagrams.length > 0 && (
        <section className="card p-5">
          <SectionHeading
            title="Significant anagrams"
            hint="Sequences of clue words whose letters rearrange into another word."
          />
          <ul className="mt-3 space-y-2">
            {anagrams.map((a) => (
              <li
                key={`${a.source}-${a.word}`}
                className="flex flex-wrap items-baseline gap-x-2 gap-y-1 border-b border-ink-100 pb-2 last:border-0 dark:border-ink-800"
              >
                <span className="font-mono font-semibold">{a.word}</span>
                <span className="text-sm text-ink-500">
                  from{" "}
                  <span className="font-mono text-ink-700 dark:text-ink-200">
                    {a.source}
                  </span>
                </span>
                {a.corpusUses > 0 && (
                  <span className="chip text-[11px]">
                    answer {a.corpusUses}×
                  </span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {hidden.length > 0 && (
        <section className="card p-5">
          <SectionHeading
            title="Hidden in the clue"
            hint="Strings in the clue that spell a whole word — often the answer."
          />
          <ul className="mt-3 space-y-1.5">
            {hidden.map((h) => (
              <li key={`${h.text}-${h.group}`} className="text-sm">
                <span className="font-mono font-semibold">{h.text}</span>
                <span className="text-ink-500">
                  {" "}
                  — fits {h.group}
                  {h.reversed && " (reading backwards)"}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {groupSuggestions.length > 0 && (
        <section className="space-y-4">
          <SectionHeading
            title="Possible wordplay elements"
            hint="For each part of the answer, words of the right length that might supply it."
          />
          {groupSuggestions.map((s) => (
            <div key={s.group.label} className="card p-5">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-serif text-lg font-semibold">
                  {s.group.label}
                </h3>
                {s.anagramOfClue && (
                  <span className="chip dev-chip dev-anagram">
                    could be anagrammed from the clue
                  </span>
                )}
              </div>
              <div className="mt-3 space-y-3">
                {s.slots.map((slot, i) => (
                  <div key={i}>
                    <p className="text-xs font-medium tracking-wide text-ink-500 uppercase">
                      {slot.length} letters
                    </p>
                    {slot.candidates.length === 0 ? (
                      <p className="mt-1 text-sm text-ink-400">
                        no words of this length
                      </p>
                    ) : (
                      <ul className="mt-1.5 flex flex-wrap gap-1.5">
                        {slot.candidates.map((c) => (
                          <li key={c.word}>
                            <span className="chip font-mono">{c.word}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </section>
      )}

      {clueWords.length > 0 && (
        <section className="card p-5">
          <SectionHeading
            title="The clue, word by word"
            hint="Each word on its own."
          />
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {clueWords.map((w, i) => (
              <li key={`${w.word}-${i}`}>
                <span className="chip">
                  {w.word}
                  <span className="opacity-50">{w.length}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {nothing && (
        <div className="card px-6 py-10 text-center text-sm text-ink-500">
          Nothing obvious yet. Try adding the answer length — it narrows the
          search a lot.
        </div>
      )}

      <p className="text-xs text-ink-400">
        Suggestions come from a {wordCount.toLocaleString()}-word list built
        from crossword answers and a standard dictionary
        {synonymCount > 0 && (
          <>
            , and a thesaurus of{" "}
            {synonymCount.toLocaleString()} crossword definitions
          </>
        )}
        . They are starting points for your own reading, not answers.
      </p>
    </div>
  );
}

function SectionHeading({ title, hint }: { title: string; hint: string }) {
  return (
    <div>
      <h2 className="font-serif text-lg font-semibold">{title}</h2>
      <p className="mt-0.5 text-sm text-ink-500">{hint}</p>
    </div>
  );
}
