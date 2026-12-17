import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import ThemeToggle from "@/components/ThemeToggle";
import { themeScript } from "@/lib/themeScript";

export const metadata: Metadata = {
  title: {
    default: "Cryptic Crossword Explainer",
    template: "%s · Cryptic Crossword Explainer",
  },
  description:
    "Learn to solve cryptic crossword clues with clear, word-by-word explanations drawn from a large corpus of published clues.",
  icons: {
    icon: [{ url: "/icon.svg", type: "image/svg+xml" }],
  },
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en-GB" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-dvh">
        <header className="sticky top-0 z-40 border-b border-ink-200 bg-ink-50/85 backdrop-blur-md dark:border-ink-800 dark:bg-ink-950/85">
          <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3">
            <Link href="/" className="flex items-center gap-2 font-semibold">
              <span
                aria-hidden
                className="grid size-7 place-items-center rounded-md bg-ink-900 text-sm font-bold text-ink-50 dark:bg-ink-100 dark:text-ink-900"
              >
                C
              </span>
              <span className="hidden sm:inline">Cryptic Explainer</span>
            </Link>
            <nav className="flex items-center gap-1 text-sm">
              <Link href="/" className="rounded-md px-2.5 py-1.5 hover:bg-ink-100 dark:hover:bg-ink-800">
                Browse
              </Link>
              <Link href="/learn" className="rounded-md px-2.5 py-1.5 hover:bg-ink-100 dark:hover:bg-ink-800">
                Learn
              </Link>
              <Link href="/solve" className="rounded-md px-2.5 py-1.5 hover:bg-ink-100 dark:hover:bg-ink-800">
                Solve
              </Link>
              <Link href="/reference" className="rounded-md px-2.5 py-1.5 hover:bg-ink-100 dark:hover:bg-ink-800">
                Reference
              </Link>
              <Link href="/practice" className="rounded-md px-2.5 py-1.5 hover:bg-ink-100 dark:hover:bg-ink-800">
                Practice
              </Link>
            </nav>
            <div className="ml-auto">
              <ThemeToggle />
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-8">{children}</main>
        <footer className="mt-16 border-t border-ink-200 py-8 text-sm text-ink-500 dark:border-ink-800">
          <div className="mx-auto max-w-6xl px-4 space-y-2">
            <p>
              Clues and solutions from{" "}
              <a
                href="https://github.com/eigenfoo/cryptics"
                className="underline underline-offset-2 hover:text-ink-800 dark:hover:text-ink-200"
                rel="noreferrer"
                target="_blank"
              >
                eigenfoo/cryptics
              </a>
              , licensed under ODbL 1.0. Parsing code adapted from the same
              project (MIT).
            </p>
            <p>
              Built for learning. Every explanation is drawn from a published
              solution, not generated.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
