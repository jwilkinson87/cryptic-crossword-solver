"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ClueDetail, Highlight } from "@/lib/db";
import { HighlightedClue } from "@/components/HighlightedClue";
import { deviceLabel } from "@/components/DeviceChip";

/** Normalise an answer so 'tarn' matches 'TARN' and 'tarn!' matches 'tarn'. */
function normalise(s: string): string {
  return s
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "")
    .trim();
}

/**
 * How many hints the user has asked for. Each click of the hint button
 * advances one step:
 *
 *   0 -> nothing shown
 *   1 -> the indicator word is pointed at (if the setter wrote it in the
 *        clue), without saying what kind of device it is
 *   2 -> the device is named
 *   3 -> the wordplay material is highlighted
 *   4 -> the definition is highlighted as well
 */
type HintLevel = 0 | 1 | 2 | 3 | 4;

/** What the hint button says at each stage. */
const HINT_LABEL: Record<HintLevel, string> = {
  0: "Hint",
  1: "What kind of wordplay?",
  2: "Show the wordplay",
  3: "Show the definition",
  4: "All hints shown",
};

/**
 * Find the setter's indicator word inside the clue text.
 *
 * Most setters do not write the indicator in the clue at all — they only
 * name it in their notes — so this usually returns null. When it does find
 * one, we can point straight at it.
 */
function findIndicatorSpan(
  clue: string,
  indicator: string | null,
): { start: number; end: number; text: string } | null {
  if (!indicator) return null;
  const words = indicator.match(/[A-Za-z]+/g) ?? [];
  for (const word of words) {
    if (word.length < 3) continue;
    const re = new RegExp(`\\b${word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i");
    const m = re.exec(clue);
    if (m) {
      return { start: m.index, end: m.index + m[0].length, text: m[0] };
    }
  }
  return null;
}

/**
 * Practice mode: you get the clue and try to type the answer.
 *
 * The check is deliberately lenient about case, spaces and punctuation, but
 * strict about the letters themselves.
 *
 * The hint gives a little help at a time. The first hint names the wordplay
 * device and points at the words that make up the wordplay. The second points
 * at the definition. Neither one gives the answer away.
 */
export function PracticeCard({ clue }: { clue: ClueDetail }) {
  const router = useRouter();
  const [guess, setGuess] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [hint, setHint] = useState<HintLevel>(0);

  const correct = normalise(clue.answer ?? "");
  const attempt = normalise(guess);
  const isRight = correct.length > 0 && attempt === correct;
  const answered = submitted;

  // The device the pipeline detected. Practice picks single-device clues, so
  // there is normally exactly one.
  const device = clue.devices[0] ?? null;

  const definitionHighlights = clue.highlights.filter(
    (h) => h.kind === "definition",
  );
  const wordplayHighlights = clue.highlights.filter(
    (h) => h.kind !== "definition",
  );

  // Not every clue has both kinds of span marked up, so the hints adapt: if
  // we know where the definition is we show it, and otherwise we fall back to
  // naming it in words rather than pretending it is marked.
  const hasDefinition = definitionHighlights.length > 0;
  const definitionText = clue.definition?.trim() ?? "";

  // Where the indicator word sits in the clue, if the setter wrote it there.
  const indicatorSpan = device
    ? findIndicatorSpan(clue.clue, device.indicator)
    : null;

  // How many hint stages this clue can offer.
  //   1 -> the indicator word, if it is written in the clue
  //   2 -> the device
  //   3 -> the wordplay
  //   4 -> the definition
  //
  // Every clue gets all four stages; the later ones adapt their wording if
  // we have no span to point at.
  const maxHint: HintLevel = 4;

  // Which spans to paint, given how many hints have been asked for.
  const shown: Highlight[] = [];
  if (hint >= 1 && indicatorSpan) {
    shown.push({
      start: indicatorSpan.start,
      end: indicatorSpan.end,
      text: indicatorSpan.text,
      kind: "wordplay",
      gloss: `the setter's word for this: ${device?.indicator ?? ""}`.trim(),
    });
  }
  if (hint >= 3) {
    // The indicator highlight takes precedence, so drop any wordplay span
    // that overlaps it — otherwise it would swallow the indicator.
    shown.push(
      ...wordplayHighlights.filter(
        (h) =>
          !indicatorSpan ||
          h.end <= indicatorSpan.start ||
          h.start >= indicatorSpan.end,
      ),
    );
  }
  if (hint >= 4) shown.push(...definitionHighlights);

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitted(true);
  }

  function reset() {
    setGuess("");
    setSubmitted(false);
    setHint(0);
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <header className="space-y-2">
        <h1 className="font-serif text-3xl font-semibold tracking-tight">
          Practice
        </h1>
        <p className="text-ink-600 dark:text-ink-300">
          Solve the clue, then type the answer. If you get it wrong, you can
          read the explanation and try another.
        </p>
      </header>

      <section className="card p-6 sm:p-8">
        <p className="clue-text text-xl">
          <HighlightedClue clue={clue.clue} highlights={shown} />
        </p>
        {clue.enumeration && (
          <p className="mt-2 font-mono text-sm text-ink-500">
            ({clue.enumeration})
          </p>
        )}

        {hint >= 1 && device && (
          <div className="mt-4 rounded-lg border border-ink-200 bg-ink-50 p-4 dark:border-ink-700 dark:bg-ink-900">
            <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
              First hint
            </p>
            {indicatorSpan ? (
              <p className="mt-2 leading-relaxed">
                The highlighted word is the indicator &mdash; the word that
                tells you which device to use. What kind of device do you think
                it is?
              </p>
            ) : (
              <p className="mt-2 leading-relaxed">
                There is no indicator word written in this clue. Setters often
                leave it out and expect you to work it out from the wordplay
                &mdash; so think about what the wording is doing to the answer.
              </p>
            )}
          </div>
        )}

        {hint >= 2 && device && (
          <div className="mt-3 rounded-lg border border-ink-200 bg-ink-50 p-4 dark:border-ink-700 dark:bg-ink-900">
            <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
              Second hint
            </p>
            <p className="mt-2 leading-relaxed">
              It is <span className="font-semibold">{deviceLabelFor(device.kind)}</span>
              {device.indicator ? (
                <>
                  {" "}
                  &mdash; the setter called it{" "}
                  <span className="font-semibold italic">{device.indicator}</span>{" "}
                  in their notes
                </>
              ) : null}
              .
            </p>
          </div>
        )}

        {hint >= 3 && (
          <div className="mt-3 rounded-lg border border-ink-200 bg-ink-50 p-4 dark:border-ink-700 dark:bg-ink-900">
            <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
              Third hint
            </p>
            {wordplayHighlights.length > 0 ? (
              <p className="mt-2 leading-relaxed">
                The highlighted words are the pieces you need to work with
                &mdash; they are the fodder you rearrange, hide or chop up.
              </p>
            ) : (
              <p className="mt-2 leading-relaxed">
                The setter&rsquo;s explanation below spells out how it is built.
              </p>
            )}
          </div>
        )}

        {hint >= 4 && (
          <div className="mt-3 rounded-lg border border-ink-200 bg-ink-50 p-4 dark:border-ink-700 dark:bg-ink-900">
            <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
              Fourth hint
            </p>
            {hasDefinition ? (
              <p className="mt-2 leading-relaxed">
                The definition is the underlined part &mdash; it tells you what
                the answer actually <em>is</em>, rather than how it is built.
              </p>
            ) : definitionText ? (
              <p className="mt-2 leading-relaxed">
                The definition is{" "}
                <span className="font-semibold">{definitionText}</span> &mdash; it
                tells you what the answer actually <em>is</em>, rather than how
                it is built.
              </p>
            ) : (
              <p className="mt-2 leading-relaxed">
                The definition is the part of the clue that says what the answer{" "}
                <em>is</em>, rather than how it is built.
              </p>
            )}
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center gap-2">
          <form onSubmit={onSubmit} className="flex flex-1 flex-wrap gap-2">
            <input
              className="input flex-1"
              value={guess}
              onChange={(e) => {
                setGuess(e.target.value);
                if (submitted) setSubmitted(false);
              }}
              placeholder="Your answer…"
              aria-label="Your answer"
              autoComplete="off"
              spellCheck={false}
            />
            <button type="submit" className="btn btn-primary">
              Check
            </button>
          </form>

          {hint < maxHint ? (
            <button
              type="button"
              className="btn"
              onClick={() => setHint((h) => (h + 1) as HintLevel)}
            >
              {HINT_LABEL[hint]}
            </button>
          ) : (
            <span className="text-sm text-ink-500">All hints shown</span>
          )}
        </div>

        {answered && (
          <div className="mt-4 space-y-3">
            <p
              className={`font-medium ${
                isRight
                  ? "text-green-700 dark:text-green-400"
                  : "text-red-700 dark:text-red-400"
              }`}
            >
              {isRight
                ? "Correct!"
                : `Not quite — the answer is ${clue.answer}.`}
            </p>

            {clue.annotation && (
              <div className="border-l-2 border-ink-200 pl-3 dark:border-ink-700">
                <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
                  The setter&rsquo;s explanation
                </p>
                <p className="mt-1 leading-relaxed whitespace-pre-wrap">
                  {clue.annotation}
                </p>
              </div>
            )}

            <Link href={`/clue/${clue.id}`} className="btn inline-block">
              Full breakdown
            </Link>
          </div>
        )}
      </section>

      <div className="flex justify-center">
        <button
          className="btn"
          onClick={() => {
            reset();
            const next = Date.now() % 100000;
            router.push(`/practice?seed=${next}`);
          }}
        >
          Another clue
        </button>
      </div>
    </div>
  );
}

/**
 * The device name with its article, so it reads naturally in a sentence:
 * "an anagram", "a reversal", "a double definition".
 *
 * "Anagram" is the only device that starts with a vowel. The lesson names
 * are capitalised ("Anagram"), so the check has to be on the lowercased
 * form — otherwise "Anagram" would pass the vowel test twice over.
 */
function deviceLabelFor(kind: string): string {
  const label = deviceLabel(kind).toLowerCase();
  const article = /^[aeiou]/.test(label) ? "an" : "a";
  return `${article} ${label}`;
}
