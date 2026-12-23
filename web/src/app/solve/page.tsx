import { getWordList } from "@/lib/wordlist";
import { getSynonymIndex } from "@/lib/synonyms";
import { getIndicatorIndex } from "@/lib/indicators";
import { getAbbreviationIndex } from "@/lib/abbreviations";
import { answerWordCounts } from "@/lib/db";
import { SolverPanel } from "@/components/SolverPanel";

export const dynamic = "force-dynamic";

export default async function SolvePage() {
  const wordList = getWordList();
  const corpusCounts = answerWordCounts();
  const synonyms = getSynonymIndex();
  const indicators = getIndicatorIndex();
  const abbreviations = getAbbreviationIndex();

  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h1 className="font-serif text-3xl font-semibold tracking-tight">
          Analyse a clue
        </h1>
        <p className="max-w-2xl text-ink-600 dark:text-ink-300">
          Type a clue and its length, and this will pull it apart: anagrams
          hiding in the wording, words that could supply each part of the
          answer, strings that might be hiding inside the clue, published
          answers whose own definition matches what you have typed, and
          words that setters often use to signal which device to use.
        </p>
      </section>

      <SolverPanel
        byLength={wordList?.by_length ?? {}}
        corpusCounts={Object.fromEntries(corpusCounts)}
        wordCount={wordList?.counts.total ?? 0}
        synonymIndex={
          synonyms
            ? {
                byWord: synonyms.byWord,
                definitions: synonyms.definitions,
                examples: synonyms.examples,
                byWordAnswers: synonyms.byWordAnswers,
                quality: synonyms.quality,
              }
            : null
        }
        synonymCount={synonyms?.counts.definitions ?? 0}
        indicatorIndex={indicators ? { devices: indicators.devices } : null}
        abbreviationIndex={
          abbreviations ? { words: abbreviations.words } : null
        }
      />
    </div>
  );
}
