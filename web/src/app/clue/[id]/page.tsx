import Link from "next/link";
import { notFound } from "next/navigation";
import { getClue } from "@/lib/db";
import { HighlightedClue } from "@/components/HighlightedClue";
import { DeviceChip, deviceLabel, deviceGroup, GROUP_LABELS } from "@/components/DeviceChip";
import { ClueReveal } from "@/components/ClueReveal";
import lessons from "@/lib/lessons.json";
import { sourceLabel } from "@/lib/sourceLabels";

export const dynamic = "force-dynamic";

export default async function CluePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const clueId = Number(id);
  if (!Number.isInteger(clueId) || clueId <= 0) notFound();

  const clue = getClue(clueId);
  if (!clue) notFound();

  const lessonMap = lessons.lessons as Record<
    string,
    { name: string; group: string; summary: string; explain: string; look_for: string[] }
  >;
  const usedDevices = clue.devices.map((d) => d.kind);
  const uniqueKinds = Array.from(new Set(usedDevices));

  return (
    <div className="space-y-8">
      <nav className="text-sm text-ink-500">
        <Link href="/" className="hover:underline">
          Browse
        </Link>
        <span className="mx-1.5">/</span>
        <span className="text-ink-700 dark:text-ink-200">Clue</span>
      </nav>

      {/* ---------- The clue itself ---------- */}
      <section className="card p-6 sm:p-8">
        <div className="flex items-start justify-between gap-4">
          <p className="clue-text text-xl sm:text-2xl">
            <HighlightedClue clue={clue.clue} highlights={clue.highlights} />
          </p>
          {clue.clue_number && (
            <span className="shrink-0 font-mono text-xs text-ink-400">
              {clue.puzzle_name} {clue.clue_number}
            </span>
          )}
        </div>

        {clue.enumeration && (
          <p className="mt-2 font-mono text-sm text-ink-500">
            ({clue.enumeration})
          </p>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-1.5">
          {uniqueKinds.length > 0 ? (
            uniqueKinds.map((k) => <DeviceChip key={k} kind={k} />)
          ) : clue.cryptic_def ? (
            <span className="text-xs text-ink-400">
              No device — the definition is the wordplay
            </span>
          ) : (
            <span className="text-xs text-ink-400">
              Device not detected automatically
            </span>
          )}
        </div>

        {clue.cryptic_def ? (
          <p className="mt-4 rounded-lg border border-ink-200 bg-ink-50 p-3 text-sm leading-relaxed text-ink-700 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-200">
            <span className="font-semibold">This definition is a cryptic one.</span>{" "}
            It is not a plain description of the answer &mdash; it is a pun that
            only works when you read the answer as a whole. That is why it can
            read oddly on its own.
          </p>
        ) : null}

        <ClueReveal
          answer={clue.answer}
          definition={clue.definition}
          annotation={clue.annotation}
        />
      </section>

      {/* ---------- The setter's explanation ---------- */}
      {clue.annotation && (
        <section className="card p-6 sm:p-8">
          <h2 className="mb-3 text-xs font-semibold tracking-widest text-ink-500 uppercase">
            The setter&rsquo;s explanation
          </h2>
          <p className="text-[1.05rem] leading-relaxed whitespace-pre-wrap">
            {clue.annotation}
          </p>
        </section>
      )}

      {/* ---------- Wordplay breakdown ---------- */}
      {clue.pieces.length > 0 && (
        <section className="card p-6 sm:p-8">
          <h2 className="mb-3 text-xs font-semibold tracking-widest text-ink-500 uppercase">
            Pieces of wordplay
          </h2>
          <ul className="space-y-2">
            {clue.pieces.map((p, i) => (
              <li key={i} className="flex flex-wrap items-baseline gap-2">
                <span className="font-mono font-semibold">{p.text}</span>
                {p.letters && p.letters !== p.text && (
                  <span className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-700 dark:bg-ink-800 dark:text-ink-200">
                    {p.letters}
                  </span>
                )}
                {p.gloss && (
                  <span className="text-ink-500">&mdash; {p.gloss}</span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* ---------- Lesson cards for each device used ---------- */}
      {uniqueKinds.length > 0 && (
        <section className="space-y-4">
          <h2 className="text-xs font-semibold tracking-widest text-ink-500 uppercase">
            What {uniqueKinds.length === 1 ? "this device means" : "these devices mean"}
          </h2>
          {uniqueKinds.map((kind) => {
            const lesson = lessonMap[kind];
            if (!lesson) return null;
            const group = deviceGroup(kind);
            return (
              <article
                key={kind}
                className={`card p-6 dev-rule dev-${kind.replace(/_/g, "-")}`}
              >
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-serif text-lg font-semibold">{lesson.name}</h3>
                  <span className="chip text-[11px]">
                    {GROUP_LABELS[group] ?? group}
                  </span>
                </div>
                <p className="mt-2 font-medium">{lesson.summary}</p>
                <p className="mt-2 leading-relaxed text-ink-600 dark:text-ink-300">
                  {lesson.explain}
                </p>
                {lesson.look_for.length > 0 && (
                  <div className="mt-4">
                    <p className="text-xs font-semibold tracking-wide text-ink-500 uppercase">
                      Words to look for
                    </p>
                    <ul className="mt-1.5 space-y-1 text-sm text-ink-600 dark:text-ink-300">
                      {lesson.look_for.map((l) => (
                        <li key={l} className="flex gap-2">
                          <span aria-hidden className="text-ink-400">
                            ·
                          </span>
                          <span>{l}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <Link
                  href={`/reference/${kind}`}
                  className="mt-4 inline-block text-sm text-ink-600 underline underline-offset-4 hover:text-ink-900 dark:text-ink-300 dark:hover:text-ink-50"
                >
                  More on {lesson.name.toLowerCase()} →
                </Link>
              </article>
            );
          })}
        </section>
      )}

      {/* ---------- Source ---------- */}
      <footer className="text-xs text-ink-400">
        {clue.source_url ? (
          <Link
            href={clue.source_url}
            className="underline underline-offset-4 hover:text-ink-600"
            rel="noreferrer noopener"
            target="_blank"
          >
            {sourceLabel(clue.source)}
          </Link>
        ) : (
          <span>{sourceLabel(clue.source)}</span>
        )}
        {clue.puzzle_date && <span className="ml-2">{clue.puzzle_date}</span>}
      </footer>
    </div>
  );
}
