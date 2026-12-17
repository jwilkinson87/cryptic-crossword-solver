import type { Highlight } from "@/lib/db";

/**
 * Renders a clue with the definition and the wordplay parts highlighted.
 *
 * The highlights come from the pipeline, which maps the fodder named in the
 * published solution back onto the clue text.
 */
export function HighlightedClue({
  clue,
  highlights,
}: {
  clue: string;
  highlights: Highlight[];
}) {
  if (!highlights.length) {
    return <span>{clue}</span>;
  }

  const parts: React.ReactNode[] = [];
  let cursor = 0;

  highlights
    .slice()
    .sort((a, b) => a.start - b.start)
    .forEach((h, i) => {
      if (h.start < cursor) return; // overlapping — skip
      if (h.start > cursor) {
        parts.push(<span key={`t${i}`}>{clue.slice(cursor, h.start)}</span>);
      }
      const cls =
        h.kind === "definition"
          ? "hl-definition"
          : h.kind === "fodder"
            ? "hl-fodder"
            : "hl-wordplay";
      parts.push(
        <span
          key={`h${i}`}
          className={cls}
          title={h.gloss ? `${h.kind}: ${h.gloss}` : h.kind}
        >
          {clue.slice(h.start, h.end)}
        </span>,
      );
      cursor = h.end;
    });

  if (cursor < clue.length) {
      parts.push(<span key="tail">{clue.slice(cursor)}</span>);
    }

  return <>{parts}</>;
}
