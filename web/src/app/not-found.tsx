import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex flex-col items-center gap-4 py-24 text-center">
      <p className="font-mono text-sm text-ink-400">404</p>
      <h1 className="font-serif text-2xl font-semibold">
        We couldn&rsquo;t find that clue
      </h1>
      <p className="max-w-md text-sm text-ink-500">
        It may have been re-scraped and given a new number, or the link may be
        out of date. There are thousands of others to work through.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
        <Link href="/" className="btn btn-primary">
          Browse clues
        </Link>
        <Link href="/learn" className="btn">
          Take a quiz
        </Link>
        <Link href="/reference" className="btn">
          Wordplay reference
        </Link>
      </div>
    </div>
  );
}
