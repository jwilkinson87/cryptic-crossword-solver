"use client";

import { useState } from "react";

/**
 * Holds back the answer, definition and explanation until the reader
 * chooses to see them. This is the whole point: you should try to solve
 * the clue before reading the solution.
 */
export function ClueReveal({
  answer,
  definition,
  annotation,
}: {
  answer: string | null;
  definition: string | null;
  annotation: string | null;
}) {
  const [stage, setStage] = useState<0 | 1 | 2>(0);

  const hasAnswer = Boolean(answer);
  const hasDetail = Boolean(annotation || definition);

  if (!hasAnswer && !hasDetail) {
    return (
      <p className="mt-5 border-t border-ink-100 pt-4 text-sm text-ink-500 dark:border-ink-800">
        No published explanation for this clue.
      </p>
    );
  }

  return (
    <div className="mt-6 border-t border-ink-100 pt-5 dark:border-ink-800">
      {stage === 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <button
            className="btn btn-primary"
            onClick={() => setStage(1)}
            autoFocus
          >
            Reveal the answer
          </button>
          <span className="text-sm text-ink-500">
            Try the clue first &mdash; that&rsquo;s the only way to learn.
          </span>
        </div>
      )}

      {stage >= 1 && hasAnswer && (
        <div className="space-y-4">
          <div>
            <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
              Answer
            </p>
            <p className="font-serif text-3xl font-semibold tracking-wide">
              {answer}
            </p>
          </div>

          {definition && (
            <div>
              <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
                Definition
              </p>
              <p className="text-lg italic">{definition}</p>
            </div>
          )}

          {stage === 1 && hasDetail && (
            <button className="btn" onClick={() => setStage(2)}>
              Show the explanation
            </button>
          )}
        </div>
      )}

      {stage >= 2 && annotation && (
        <div className="mt-4">
          <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
            Explanation
          </p>
          <p className="mt-1 leading-relaxed whitespace-pre-wrap">
            {annotation}
          </p>
        </div>
      )}
    </div>
  );
}
