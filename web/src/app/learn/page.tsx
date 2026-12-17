import { randomClue } from "@/lib/db";
import { LearnQuiz } from "@/components/LearnQuiz";

export const dynamic = "force-dynamic";

export default async function LearnPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  const raw = typeof sp.seed === "string" ? sp.seed : "";
  const seed = Number.parseInt(raw, 10);
  const clue = randomClue({
    hasAnnotation: true,
    hasDevice: true,
    singleDevice: true,
    ...(Number.isFinite(seed) ? { seed } : {}),
  });

  if (!clue) {
    return (
      <div className="space-y-4">
        <h1 className="font-serif text-3xl font-semibold">Learn</h1>
        <p className="text-ink-600 dark:text-ink-300">
          No clues with explanations are available yet. Run the scraper to build
          the database.
        </p>
      </div>
    );
  }

  return <LearnQuiz clue={clue} />;
}
