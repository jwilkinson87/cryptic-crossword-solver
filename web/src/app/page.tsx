import { Suspense } from "react";
import { searchClues, getStats } from "@/lib/db";
import { BrowseFilters } from "@/components/BrowseFilters";
import { ClueCard } from "@/components/ClueCard";
import { EmptyState } from "@/components/EmptyState";
import { Pagination } from "@/components/Pagination";

export const dynamic = "force-dynamic";

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  const q = typeof sp.q === "string" ? sp.q : "";
  const wordplay = typeof sp.wordplay === "string" ? sp.wordplay : "";
  const source = typeof sp.source === "string" ? sp.source : "";
  const page = Math.max(1, Number(typeof sp.page === "string" ? sp.page : 1) || 1);

  const perPage = 20;
  const { total, rows } = searchClues({
    q,
    wordplay: wordplay || undefined,
    source: source || undefined,
    hasAnnotation: true,
    limit: perPage,
    offset: (page - 1) * perPage,
  });

  const stats = getStats();

  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h1 className="font-serif text-3xl font-semibold tracking-tight">
          Cryptic crossword clues, explained
        </h1>
        <p className="max-w-2xl text-ink-600 dark:text-ink-300">
          Browse a large corpus of published cryptic clues. Each one comes with
          the setter&rsquo;s own written solution, broken down so you can see
          exactly which part of the clue gives which part of the answer.
        </p>
        {stats.total > 0 && (
          <p className="text-sm text-ink-500">
            {stats.total.toLocaleString()} clues &middot;{" "}
            {stats.withAnnotation.toLocaleString()} with explanations
          </p>
        )}
      </section>

      <Suspense fallback={<div className="h-24 skeleton rounded-xl" />}>
        <BrowseFilters
          q={q}
          wordplay={wordplay}
          source={source}
          page={page}
          sources={stats.sources}
          devices={stats.devices}
        />
      </Suspense>

      {rows.length === 0 ? (
        <EmptyState
          title="No clues match"
          body={
            q
              ? `Nothing found for “${q}”. Try a different word, or clear the filters.`
              : "Try adjusting the filters, or pick a wordplay device to explore."
          }
        />
      ) : (
        <>
          <p className="text-sm text-ink-500">
            {total.toLocaleString()} clue{total === 1 ? "" : "s"} found
          </p>
          <ul className="space-y-3">
            {rows.map((row) => (
              <li key={row.id}>
                <ClueCard clue={row} />
              </li>
            ))}
          </ul>
          <Suspense fallback={null}>
            <Pagination page={page} total={total} perPage={perPage} />
          </Suspense>
        </>
      )}
    </div>
  );
}
