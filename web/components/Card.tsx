import type { ReactNode } from "react";

export function Card({
  title,
  children,
  className = "",
}: {
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={"rounded-xl border border-line bg-card p-5 " + className}>
      {title ? <h2 className="mb-3 text-base font-semibold text-ink">{title}</h2> : null}
      {children}
    </section>
  );
}
