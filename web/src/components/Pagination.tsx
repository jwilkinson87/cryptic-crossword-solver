"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

/** Build a link to a given page, preserving the current filters. */
function pageHref(
  pathname: string,
  params: URLSearchParams,
  page: number
): string {
  const sp = new URLSearchParams(params.toString());
  if (page <= 1) sp.delete("page");
  else sp.set("page", String(page));
  const qs = sp.toString();
  return qs ? `${pathname}?${qs}` : pathname;
}

/**
 * Simple previous/next pager with a window of page numbers.
 */
export function Pagination({
  page,
  total,
  perPage,
}: {
  page: number;
  total: number;
  perPage: number;
}) {
  const pathname = usePathname();
  const params = useSearchParams();

  const pageCount = Math.ceil(total / perPage);
  if (pageCount <= 1) return null;

  // Window of up to 7 page numbers centred on the current page.
  let start = Math.max(1, page - 3);
  const end = Math.min(pageCount, start + 6);
  start = Math.max(1, end - 6);
  const pages: number[] = [];
  for (let i = start; i <= end; i++) pages.push(i);

  const btn =
    "rounded-lg border border-ink-200 px-3 py-1.5 text-sm transition-colors " +
    "hover:bg-ink-100 disabled:opacity-40 disabled:hover:bg-transparent " +
    "dark:border-ink-700 dark:hover:bg-ink-800";

  return (
    <nav
      className="flex flex-wrap items-center justify-center gap-1.5 pt-2"
      aria-label="Pagination"
    >
      <Link
        href={pageHref(pathname, params, page - 1)}
        className={btn}
        aria-disabled={page <= 1}
        aria-label="Previous page"
      >
        ←
      </Link>

      {start > 1 && (
        <>
          <Link href={pageHref(pathname, params, 1)} className={btn}>
            1
          </Link>
          {start > 2 && <span className="px-1 text-ink-400">…</span>}
        </>
      )}

      {pages.map((p) =>
        p === page ? (
          <span
            key={p}
            aria-current="page"
            className="rounded-lg border border-ink-900 bg-ink-900 px-3 py-1.5 text-sm font-medium text-ink-50 dark:border-ink-100 dark:bg-ink-100 dark:text-ink-900"
          >
            {p}
          </span>
        ) : (
          <Link key={p} href={pageHref(pathname, params, p)} className={btn}>
            {p}
          </Link>
        )
      )}

      {end < pageCount && (
        <>
          {end < pageCount - 1 && <span className="px-1 text-ink-400">…</span>}
          <Link href={pageHref(pathname, params, pageCount)} className={btn}>
            {pageCount}
          </Link>
        </>
      )}

      <Link
        href={pageHref(pathname, params, page + 1)}
        className={btn}
        aria-disabled={page >= pageCount}
        aria-label="Next page"
      >
        →
      </Link>
    </nav>
  );
}
