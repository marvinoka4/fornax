import "@fontsource-variable/figtree";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Nav } from "@/components/Nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "Fornax: gas-fired power plant exergy simulator",
  description:
    "Deterministic thermodynamic, exergy and exergoeconomic simulation of 1 MW to 50 MW captive gas-fired power plants.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-GB">
      <body className="font-sans antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:rounded focus:bg-card focus:px-3 focus:py-2"
        >
          Skip to content
        </a>
        <header className="border-b border-line">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-3">
            <span className="text-lg font-semibold tracking-tight text-ink">
              Fornax<span className="text-accent"> exergy simulator</span>
            </span>
            <Nav />
          </div>
        </header>
        <main id="main" className="mx-auto max-w-6xl px-5 py-8">
          {children}
        </main>
        <footer className="mx-auto max-w-6xl px-5 pb-10 pt-4 text-sm text-muted">
          Fornax is released under the MIT licence. Sister project to Caelum.
        </footer>
      </body>
    </html>
  );
}
