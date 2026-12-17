"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ClueDetail } from "@/lib/db";
import { HighlightedClue } from "@/components/HighlightedClue";

/** Normalise an answer so 'tarn' matches 'TARN' and 'tarn!' matches 'tarn'. */
function normalise(s: string): string {
  return s
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "")
    .trim();
}

/**
 * Practice mode: you get the clue and try to type the answer.
 *
 * The check is deliberately lenient about case, spaces and punctuation, but
 * strict about the letters themselves.
 */
export function PracticeCard({ clue }: { clue: ClueDetail }) {
  const router = useRouter();
  const [guess, setGuess] = useState("");
  const [submitted, setSubmitted] = useState(false);

  const correct = normalise(clue.answer ?? "");
  const attempt = normalise(guess);
  const isRight = correct.length > 0 && attempt === correct;
  const answered = submitted;

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitted(true);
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
          <HighlightedClue clue={clue.clue} highlights={[]} />
        </p>
        {clue.enumeration && (
          <p className="mt-2 font-mono text-sm text-ink-500">
            ({clue.enumeration})
          </p>
        )}

        <form onSubmit={onSubmit} className="mt-6 flex flex-wrap gap-2">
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
            setGuess("");
            setSubmitted(false);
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
