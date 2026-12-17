"use client";

import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { useState, useTransition, useEffect, useRef } from "react";
import { DeviceChip, deviceLabel } from "@/components/DeviceChip";
import { sourceLabel } from "@/lib/sourceLabels";

interface SourceStat {
  source: string;
  count: number;
}
interface DeviceStat {
  kind: string;
  count: number;
}

/**
 * Search box plus filters. State lives in the URL so results are
 * shareable and the back button works.
 */
export function BrowseFilters({
  q,
  wordplay,
  source,
  page,
  sources,
  devices,
}: {
  q: string;
  wordplay: string;
  source: string;
  page: number;
  sources: SourceStat[];
  devices: DeviceStat[];
}) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [isPending, startTransition] = useTransition();
  const [term, setTerm] = useState(q);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setTerm(q);
  }, [q]);

  // "/" focuses the search box, like a good search-first tool.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const typing =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);
      if (e.key === "/" && !typing) {
        e.preventDefault();
        inputRef.current?.focus();
      }
      if (e.key === "Escape" && document.activeElement === inputRef.current) {
        inputRef.current?.blur();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function apply(next: Record<string, string | undefined>) {
    const sp = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v === undefined || v === "") sp.delete(k);
      else sp.set(k, v);
    }
    if (!("page" in next)) sp.delete("page");
    startTransition(() => {
      router.push(`${pathname}?${sp.toString()}`, { scroll: false });
    });
  }

  return (
    <div className="card space-y-4 p-4">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          apply({ q: term || undefined });
        }}
        className="flex gap-2"
      >
        <div className="relative flex-1">
          <input
            ref={inputRef}
            type="search"
            value={term}
            onChange={(e) => setTerm(e.target.value)}
            placeholder="Search clues, answers or definitions…"
            className="input pr-10"
            aria-label="Search clues"
          />
          <kbd className="pointer-events-none absolute right-2.5 top-1/2 hidden -translate-y-1/2 rounded border border-ink-200 px-1.5 py-0.5 text-[10px] text-ink-400 sm:block dark:border-ink-700">
            /
          </kbd>
        </div>
        <button type="submit" className="btn btn-primary" disabled={isPending}>
          {isPending ? "Searching…" : "Search"}
        </button>
      </form>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium tracking-wide text-ink-500 uppercase">
            Wordplay
          </span>
          <button
            onClick={() => apply({ wordplay: undefined })}
            className={`chip cursor-pointer ${
              !wordplay
                ? "border-ink-900 bg-ink-900 text-ink-50 dark:border-ink-100 dark:bg-ink-100 dark:text-ink-900"
                : "border-ink-200 bg-white text-ink-600 hover:bg-ink-100 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-300 dark:hover:bg-ink-800"
            }`}
          >
            Any
          </button>
          {devices.map((d) => (
            <button
              key={d.kind}
              onClick={() =>
                apply({
                  wordplay: wordplay === d.kind ? undefined : d.kind,
                })
              }
              className={`chip dev-chip cursor-pointer ${deviceClassFor(d.kind)} ${
                wordplay === d.kind ? "ring-2 ring-current ring-offset-1" : ""
              }`}
            >
              <span className="dev-dot size-1.5 rounded-full" aria-hidden />
              {deviceLabel(d.kind)}
              <span className="opacity-60 tabular-nums">{d.count}</span>
            </button>
          ))}
        </div>

        {sources.length > 1 && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-xs font-medium tracking-wide text-ink-500 uppercase">
              Source
            </span>
            <button
              onClick={() => apply({ source: undefined })}
              className={`chip cursor-pointer ${
                !source
                  ? "border-ink-900 bg-ink-900 text-ink-50 dark:border-ink-100 dark:bg-ink-100 dark:text-ink-900"
                  : "border-ink-200 bg-white text-ink-600 hover:bg-ink-100 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-300 dark:hover:bg-ink-800"
              }`}
            >
              Any
            </button>
            {sources.map((s) => (
              <button
                key={s.source}
                onClick={() =>
                  apply({
                    source: source === s.source ? undefined : s.source,
                  })
                }
                className={`chip cursor-pointer ${
                  source === s.source
                    ? "border-ink-900 bg-ink-900 text-ink-50 dark:border-ink-100 dark:bg-ink-100 dark:text-ink-900"
                    : "border-ink-200 bg-white text-ink-600 hover:bg-ink-100 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-300 dark:hover:bg-ink-800"
                }`}
              >
                {sourceLabel(s.source)}
                <span className="opacity-60 tabular-nums">{s.count}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function deviceClassFor(kind: string): string {
  return `dev-${kind.replace(/_/g, "-")}`;
}
