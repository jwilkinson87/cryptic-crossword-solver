/**
 * Human-readable labels for data sources.
 *
 * Kept in its own module (no "use client") so both server and client
 * components can use it.
 */
const SOURCE_LABELS: Record<string, string> = {
  times_xwd_times: "Times for the Times",
  fifteensquared: "Fifteen Squared",
  bigdave44: "Big Dave",
  "1across": "1Across",
  natpostcryptic: "National Post",
  thenationcryptic: "The Nation",
  thehinducrosswordcorner: "The Hindu",
  newyorker: "The New Yorker",
};

export function sourceLabel(source: string): string {
  return SOURCE_LABELS[source] ?? source.replace(/_/g, " ");
}
