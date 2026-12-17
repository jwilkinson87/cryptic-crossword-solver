import Link from "next/link";
import type { ClueRow } from "@/lib/db";
import { DeviceChip } from "@/components/DeviceChip";
import { sourceLabel } from "@/lib/sourceLabels";

/** A single clue in the browse list. The answer is hidden until you ask. */
export function ClueCard({ clue }: { clue: ClueRow }) {
  const devices = (clue.wordplay ?? "")
    .split(",")
    .map((d) => d.trim())
    .filter(Boolean);

  return (
    <Link
      href={`/clue/${clue.id}`}
      className="card group block p-4 transition-shadow hover:shadow-md focus-visible:ring-2 focus-visible:ring-ink-400 focus-visible:outline-none"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="clue-text">
            {clue.clue}
            {clue.enumeration && (
              <span className="ml-1 text-ink-500">({clue.enumeration})</span>
            )}
          </p>
          {clue.definition && (
            <p className="mt-1 text-sm text-ink-500">
              Definition: <span className="italic">{clue.definition}</span>
            </p>
          )}
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-1.5">
          {devices.map((d) => (
            <DeviceChip key={d} kind={d} size="sm" />
          ))}
        </div>
      </div>
      <div className="mt-3 flex items-center gap-3 text-xs text-ink-400">
        {clue.puzzle_name && <span>{clue.puzzle_name}</span>}
        {clue.puzzle_date && <span>{clue.puzzle_date}</span>}
        <span>{sourceLabel(clue.source)}</span>
        <span className="ml-auto opacity-0 transition-opacity group-hover:opacity-100">
          View explanation →
        </span>
      </div>
    </Link>
  );
}
