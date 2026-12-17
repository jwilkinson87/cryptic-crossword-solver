import Link from "next/link";
import lessons from "@/lib/lessons.json";
import { deviceClass, GROUP_LABELS } from "@/components/DeviceChip";

export const dynamic = "force-static";

export default function ReferenceIndexPage() {
  const lessonMap = lessons.lessons as Record<
    string,
    { name: string; group: string; summary: string }
  >;
  const ordered = lessons.ordered as [string, string[]][];

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <h1 className="font-serif text-3xl font-semibold tracking-tight">
          Wordplay reference
        </h1>
        <p className="max-w-2xl text-ink-600 dark:text-ink-300">
          The devices that setters use to build answers, and the words that
          signal them. Learn these and most clues stop being mysterious.
        </p>
      </header>

      {ordered.map(([group, kinds]) => (
        <section key={group} className="space-y-3">
          <h2 className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
            {GROUP_LABELS[group] ?? group}
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {kinds.map((kind) => {
              const lesson = lessonMap[kind];
              if (!lesson) return null;
              return (
                <li key={kind}>
                  <Link
                    href={`/reference/${kind}`}
                    className={`card block p-4 transition-shadow hover:shadow-md ${deviceClass(kind)}`}
                  >
                    <h3 className="font-serif text-lg font-semibold">
                      {lesson.name}
                    </h3>
                    <p className="mt-1 text-sm text-ink-600 dark:text-ink-300">
                      {lesson.summary}
                    </p>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
