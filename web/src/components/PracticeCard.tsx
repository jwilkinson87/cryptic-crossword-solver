"use client";

import { useMemo, useState } from "react";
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
 * How many hints the user has asked for. The button walks through the
 * stages below in order, one per click:
 *
 *   - the indicator word is pointed at, without saying what kind of device
 *     it is. This stage only appears when the setter actually wrote an
 *     indicator word in the clue, which is the minority of clues.
 *   - the device is named
 *   - the wordplay material is highlighted
 *   - the definition is highlighted as well
 */
type HintLevel = 0 | 1 | 2 | 3 | 4;

/** The kinds of help a hint can give, in the order they are revealed. */
type HintStageKind = "indicator" | "device" | "wordplay" | "definition";

type HintStage = { kind: HintStageKind };

/**
 * What the hint button should say, given the stage it is about to reveal.
 *
 * The label must describe what clicking it will actually do, so each
 * entry names its own stage rather than the one after it.
 */
const STAGE_LABEL: Record<HintStageKind, string> = {
  indicator: "Highlight the indicator",
  device: "What kind of wordplay?",
  wordplay: "Show the wordplay",
  definition: "Show the definition",
};

/** Ordinal names for the hint panels. */
const ORDINAL = ["First", "Second", "Third", "Fourth"];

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
 * The hint gives a little help at a time, one step per click, and never
 * gives the answer away.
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

  /**
   * The hints this clue can offer, in order.
   *
   * Each stage is included only when there is something for it to point at.
   * The indicator stage needs an indicator word actually written in the
   * clue — which is the minority of clues, because most setters name the
   * device only in their notes. The wordplay stage needs a marked-up span.
   * The definition stage needs a definition, and most setters do not give
   * one at all: they underline the definition only about 40% of the time.
   *
   * A stage with nothing to show is skipped rather than filled with a
   * message about its absence, so every hint the user sees actually helps.
   */
  const stages = useMemo(() => {
    const list: HintStage[] = [];
    if (indicatorSpan) {
      list.push({ kind: "indicator" });
    }
    list.push({ kind: "device" });
    if (wordplayHighlights.length > 0) {
      list.push({ kind: "wordplay" });
    }
    if (hasDefinition || definitionText) {
      list.push({ kind: "definition" });
    }
    return list;
  }, [indicatorSpan, wordplayHighlights.length, hasDefinition, definitionText]);

  const reached = stages.slice(0, hint);

  // Which spans to paint, given how many hints have been asked for.
  const shown: Highlight[] = [];
  if (reached.some((s) => s.kind === "indicator") && indicatorSpan) {
    shown.push({
      start: indicatorSpan.start,
      end: indicatorSpan.end,
      text: indicatorSpan.text,
      kind: "wordplay",
      gloss: `the setter's word for this: ${device?.indicator ?? ""}`.trim(),
    });
  }
  if (reached.some((s) => s.kind === "wordplay")) {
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
  if (reached.some((s) => s.kind === "definition")) {
    shown.push(...definitionHighlights);
  }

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

        {reached.map((stage, i) => (
          <div
            key={stage.kind}
            className={`${i === 0 ? "mt-4" : "mt-3"} rounded-lg border border-ink-200 bg-ink-50 p-4 dark:border-ink-700 dark:bg-ink-900`}
          >
            <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
              {ORDINAL[i]} hint
            </p>

            {stage.kind === "indicator" && (
              <p className="mt-2 leading-relaxed">
                The highlighted word is the indicator &mdash; the word that
                tells you which device to use. What kind of device do you think
                it is?
              </p>
            )}

            {stage.kind === "device" && device && (
              <p className="mt-2 leading-relaxed">
                It is{" "}
                <span className="font-semibold">{deviceLabelFor(device.kind)}</span>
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
            )}

            {stage.kind === "wordplay" && (
              <p className="mt-2 leading-relaxed">
                {wordplayHighlights.length > 0 ? (
                  <>
                    The highlighted words are the pieces you need to work with
                    &mdash; they are the fodder you rearrange, hide or chop up.
                  </>
                ) : (
                  <>
                    The setter&rsquo;s explanation below spells out how it is
                    built.
                  </>
                )}
              </p>
            )}

            {stage.kind === "definition" && (
              <p className="mt-2 leading-relaxed">
                {hasDefinition ? (
                  <>
                    The definition is the underlined part &mdash; it tells you
                    what the answer actually <em>is</em>, rather than how it is
                    built.
                  </>
                ) : definitionText ? (
                  <>
                    The definition is{" "}
                    <span className="font-semibold">{definitionText}</span>{" "}
                    &mdash; it tells you what the answer actually <em>is</em>,
                    rather than how it is built.
                  </>
                ) : (
                  <>
                    The definition is the part of the clue that says what the
                    answer <em>is</em>, rather than how it is built.
                  </>
                )}
              </p>
            )}
          </div>
        ))}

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

          {hint < stages.length ? (
            <button
              type="button"
              className="btn"
              onClick={() => setHint((h) => (h + 1) as HintLevel)}
            >
              {STAGE_LABEL[stages[hint].kind]}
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
