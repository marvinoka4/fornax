import { formatNumber, formatYears } from "@/lib/format";
import { SCENARIO_COLOURS } from "@/lib/colours";

export interface RangeDatum {
  name: string;
  best: number | null;
  base: number | null;
  worst: number | null;
}

const W = 400;
const H = 300;
const M = { l: 56, r: 12, t: 14, b: 40 };

/** Payback bands: bar from best to worst, marker at base. SVG so every value has a text alternative. */
export function PaybackRange({ data }: { data: RangeDatum[] }) {
  const finite = data.flatMap((d) => [d.best, d.base, d.worst]).filter((v): v is number => v !== null);
  const max = finite.length ? Math.max(...finite) * 1.1 : 1;
  const y = (v: number) => M.t + (H - M.t - M.b) * (1 - v / max);
  const step = (W - M.l - M.r) / data.length;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  const description = data.map((d) => `${d.name}: best ${formatYears(d.best)}, base ${formatYears(d.base)}, worst ${formatYears(d.worst)}`).join(". ");
  return (
    <figure className="m-0">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Simple payback bands. ${description}`} className="h-auto w-full">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} stroke="#24324f" strokeWidth={1} />
            <text x={M.l - 8} y={y(t)} fill="#9fb0cf" fontSize={13} textAnchor="end" dominantBaseline="middle">
              {formatNumber(t, 1)}
            </text>
          </g>
        ))}
        <text transform={`translate(12 ${(H - M.b + M.t) / 2}) rotate(-90)`} fill="#9fb0cf" fontSize={13} textAnchor="middle">
          Simple payback (years)
        </text>
        {data.map((d, i) => {
          const cx = M.l + step * (i + 0.5);
          const colour = SCENARIO_COLOURS[d.name] ?? "#6fb4ff";
          return (
            <g key={d.name}>
              <text x={cx} y={H - 16} fill="#e6eefc" fontSize={13} textAnchor="middle">
                {d.name}
              </text>
              {d.best !== null && d.worst !== null && d.base !== null ? (
                <>
                  <rect x={cx - 14} y={y(d.worst)} width={28} height={Math.max(y(d.best) - y(d.worst), 1)} fill={colour} opacity={0.35} />
                  <line x1={cx - 22} x2={cx + 22} y1={y(d.base)} y2={y(d.base)} stroke={colour} strokeWidth={3} />
                </>
              ) : (
                <text x={cx} y={(H - M.b + M.t) / 2} fill="#f08a96" fontSize={13} textAnchor="middle">
                  No payback
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <figcaption className="sr-only">{description}</figcaption>
    </figure>
  );
}
