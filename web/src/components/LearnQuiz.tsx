"use client";

import { useState, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ClueDetail, DeviceKind } from "@/lib/db";
import lessons from "@/lib/lessons.json";
import { deviceClass, deviceLabel } from "@/components/DeviceChip";

const lessonMap = lessons.lessons as Record<
  string,
  { name: string; group: string; summary: string; explain: string; look_for: string[] }
>;

/**
 * Quiz mode: show a clue, ask which wordplay device is in play.
 *
 * Multiple choice, with the correct answer explained afterwards.
 */
export function LearnQuiz({ clue }: { clue: ClueDetail }) {
  const router = useRouter();
  const [picked, setPicked] = useState<string | null>(null);

  const correct = clue.devices[0]?.kind ?? null;

  // Four options: the right one plus three others, in a stable random order
  // derived from the clue id so it doesn't reshuffle on every render.
  const options = useMemo(() => {
    const all = Object.keys(lessonMap);
    const others = all.filter((k) => k !== correct);
    const seed = clue.id;
    const shuffled = [...others].sort(
      (a, b) => ((a.charCodeAt(0) * seed) % 97) - ((b.charCodeAt(0) * seed) % 97),
    );
    return [...(correct ? [correct] : []), ...shuffled.slice(0, 3)].sort();
  }, [clue.id, correct]);

  const answered = picked !== null;
  const isRight = picked === correct && correct !== null;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <header className="space-y-2">
        <h1 className="font-serif text-3xl font-semibold tracking-tight">
          Which kind of wordplay is this?
        </h1>
        <p className="text-ink-600 dark:text-ink-300">
          Read the clue, decide what the setter did to the letters, then pick
          the device below.
        </p>
      </header>

      <section className="card p-6 sm:p-8">
        <p className="clue-text text-xl">{clue.clue}</p>
        {clue.enumeration && (
          <p className="mt-2 font-mono text-sm text-ink-500">
            ({clue.enumeration})
          </p>
        )}
      </section>

      <ul className="grid gap-2 sm:grid-cols-2">
        {options.map((kind) => {
          const chosen = picked === kind;
          const isCorrectOption = kind === correct;
          let cls =
            "btn justify-start text-left hover:bg-ink-100 dark:hover:bg-ink-800";
          if (answered) {
            if (isCorrectOption) {
              cls =
                "btn justify-start border-green-600 bg-green-50 text-green-900 dark:bg-green-950 dark:text-green-100";
            } else if (chosen) {
              cls =
                "btn justify-start border-red-600 bg-red-50 text-red-900 dark:bg-red-950 dark:text-red-100";
            } else {
              cls = "btn justify-start opacity-50";
            }
          }
          return (
            <li key={kind}>
              <button
                className={`${cls} ${deviceClass(kind)} w-full`}
                onClick={() => setPicked(kind)}
                disabled={answered}
              >
                <span className="dev-dot size-2 rounded-full" aria-hidden />
                {lessonMap[kind]?.name ?? kind}
              </button>
            </li>
          );
        })}
      </ul>

      {answered && (
        <section className="card space-y-3 p-6">
          <p
            className={`font-medium ${
              isRight
                ? "text-green-700 dark:text-green-400"
                : "text-red-700 dark:text-red-400"
            }`}
          >
            {isRight
              ? "Correct."
              : correct
                ? `Not quite — this is ${lessonMap[correct]?.name ?? correct.toLowerCase()}.`
                : "We couldn't detect the device for this one."}
          </p>

          {correct && lessonMap[correct] && (
            <>
              <p className="leading-relaxed text-ink-600 dark:text-ink-300">
                {lessonMap[correct].summary}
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
              <div className="flex flex-wrap gap-2 pt-1">
                <Link href={`/clue/${clue.id}`} className="btn">
                  Full breakdown
                </Link>
                <Link href={`/reference/${correct}`} className="btn">
                  Learn this device
                </Link>
              </div>
            </>
          )}
        </section>
      )}

      <div className="flex justify-center">
        <button
          className="btn btn-primary"
          onClick={() => {
            setPicked(null);
            // A new seed makes the server pick a different clue. Using a
            // navigation (rather than refresh) keeps the URL shareable.
            const next = Date.now() % 100000;
            router.push(`/learn?seed=${next}`);
          }}
        >
          Next clue
        </button>
      </div>
    </div>
  );
}
