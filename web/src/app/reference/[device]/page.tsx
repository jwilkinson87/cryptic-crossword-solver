import Link from "next/link";
import lessons from "@/lib/lessons.json";
import { deviceClass, GROUP_LABELS } from "@/components/DeviceChip";
import { cluesForDevice } from "@/lib/db";
import { sourceLabel } from "@/lib/sourceLabels";

export const dynamic = "force-dynamic";

export function generateStaticParams() {
  return (lessons.ordered as [string, string[]][]).flatMap(([, kinds]) =>
    kinds.map((k) => ({ device: k })),
  );
}

export default async function ReferencePage({
  params,
}: {
  params: Promise<{ device: string }>;
}) {
  const { device } = await params;
  const lessonMap = lessons.lessons as Record<
    string,
    {
      name: string;
      group: string;
      summary: string;
      explain: string;
      look_for: string[];
      example: string;
    }
  >;
  const lesson = lessonMap[device];

  if (!lesson) {
    return (
      <div className="space-y-4">
        <h1 className="font-serif text-2xl font-semibold">Unknown device</h1>
        <Link href="/reference" className="btn">
          Back to reference
        </Link>
      </div>
    );
  }

  const group = lesson.group;
  const siblings = (lessons.groups as Record<string, string>);
  const inGroup = Object.entries(siblings)
    .filter(([, g]) => g === group)
    .map(([k]) => k);

  const examples = cluesForDevice(device, 12).filter(
    (c) => c.clue && c.answer,
  );

  return (
    <div className="space-y-8">
      <nav className="text-sm text-ink-500">
        <Link href="/reference" className="hover:underline">
          Reference
        </Link>
        <span className="mx-1.5">/</span>
        <span className="text-ink-700 dark:text-ink-200">{lesson.name}</span>
      </nav>

      <header className={`card p-6 sm:p-8 dev-rule ${deviceClass(device)}`}>
        <p className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
          {GROUP_LABELS[group] ?? group}
        </p>
        <h1 className="mt-1 font-serif text-3xl font-semibold">{lesson.name}</h1>
        <p className="mt-2 text-lg font-medium">{lesson.summary}</p>
        <p className="mt-3 leading-relaxed text-ink-600 dark:text-ink-300">
          {lesson.explain}
        </p>
      </header>

      <section className="card p-6 sm:p-8">
        <h2 className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
          Words to look for
        </h2>
        <ul className="mt-3 space-y-1.5">
          {lesson.look_for.map((l) => (
            <li key={l} className="flex gap-2">
              <span aria-hidden className="text-ink-400">
                ·
              </span>
              <span>{l}</span>
            </li>
          ))}
        </ul>
      </section>

      {lesson.example && (
        <section className="card p-6 sm:p-8">
          <h2 className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
            Example
          </h2>
          <p className="mt-2 leading-relaxed">{lesson.example}</p>
        </section>
      )}

      {examples.length > 0 && (
        <section className="card p-6 sm:p-8">
          <h2 className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
            Real clues using this device
          </h2>
          <ul className="mt-3 space-y-2.5">
            {examples.map((c) => (
              <li key={c.id}>
                <Link
                  href={`/clue/${c.id}`}
                  className="block rounded-lg border border-ink-200 p-3 transition-colors hover:bg-ink-50 dark:border-ink-800 dark:hover:bg-ink-900"
                >
                  <p className="clue-text">
                    {c.clue}
                    {c.enumeration && (
                      <span className="ml-1 text-ink-500">({c.enumeration})</span>
                    )}
                  </p>
                  {c.answer && (
                    <p className="mt-1 font-serif text-sm font-semibold tracking-wide">
                      {c.answer}
                    </p>
                  )}
                  <p className="mt-0.5 text-xs text-ink-400">
                    {c.puzzle_name || sourceLabel(c.source)}
                  </p>
                </Link>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-sm">
            <Link href={`/?wordplay=${device}`} className="text-ink-600 underline hover:no-underline dark:text-ink-300">
              Browse all {examples.length === 40 ? "" : ""}clues using this device →
            </Link>
          </p>
        </section>
      )}

      <section className="card p-6 sm:p-8">
        <h2 className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
          Other devices in this group
        </h2>
        <ul className="mt-3 flex flex-wrap gap-2">
          {inGroup
            .filter((k) => k !== device)
            .map((k) => (
              <li key={k}>
                <Link href={`/reference/${k}`} className={`chip dev-chip ${deviceClass(k)}`}>
                  <span className="dev-dot size-1.5 rounded-full" aria-hidden />
                  {lessonMap[k].name}
                </Link>
              </li>
            ))}
        </ul>
      </section>
    </div>
  );
}
