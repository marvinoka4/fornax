import { layoutSankey, type FlowKind, type Grassmann } from "@/lib/sankey";
import { formatNumber } from "@/lib/format";

const FILL: Record<FlowKind, string> = { useful: "#6fb4ff", destroyed: "#f08a96", lost: "#9fb0cf" };

const W = 640;
const H = 300;
const GAP = 8;
const NODE_W = 14;
const LEFT = 8;
const RIGHT_X = 260;

export function GrassmannDiagram({ title, data }: { title: string; data: Grassmann }) {
  const ribbons = layoutSankey(data, H, GAP);
  const description = `Grassmann diagram for ${title}. ` + data.flows.map((f) => `${f.label} ${formatNumber((100 * f.value) / data.total, 1)} per cent`).join(", ") + ".";
  return (
    <figure className="m-0">
      <svg viewBox={`0 0 ${W} ${H + 24}`} role="img" aria-label={description} className="h-auto w-full max-w-[760px]">
        <rect x={LEFT} y={0} width={NODE_W} height={H} fill="#e6eefc" opacity={0.85} />
        {ribbons.map((r) => {
          const x0 = LEFT + NODE_W;
          const x1 = RIGHT_X;
          const mid = (x0 + x1) / 2;
          const d =
            `M${x0},${r.y0} C${mid},${r.y0} ${mid},${r.y1} ${x1},${r.y1} ` +
            `L${x1},${r.y1 + r.height} C${mid},${r.y1 + r.height} ${mid},${r.y0 + r.height} ${x0},${r.y0 + r.height} Z`;
          const pct = (100 * r.flow.value) / data.total;
          return (
            <g key={r.flow.id}>
              <path d={d} fill={FILL[r.flow.kind]} opacity={0.45} />
              <rect x={x1} y={r.y1} width={NODE_W} height={Math.max(r.height, 1)} fill={FILL[r.flow.kind]} />
              <line x1={x1 + NODE_W} y1={r.y1 + r.height / 2} x2={x1 + NODE_W + 8} y2={r.labelY} stroke="#24324f" />
              <text x={x1 + NODE_W + 12} y={r.labelY - 7} fontSize={13} fill="#e6eefc" dominantBaseline="middle">
                {r.flow.label}
              </text>
              <text x={x1 + NODE_W + 12} y={r.labelY + 8} fontSize={12} fill="#9fb0cf" dominantBaseline="middle">
                {formatNumber(pct, 1)} %
              </text>
            </g>
          );
        })}
        <text x={LEFT} y={H + 16} fontSize={12} fill="#9fb0cf">
          Exergy input {formatNumber(data.total, 0)} kW
        </text>
      </svg>
      <figcaption className="sr-only">{description}</figcaption>
      <details className="mt-2 text-sm text-muted">
        <summary className="cursor-pointer">Flow values as a table</summary>
        <table className="mt-2 w-full text-left">
          <caption className="sr-only">Exergy flows for {title}</caption>
          <thead>
            <tr>
              <th scope="col" className="py-1 pr-3 font-medium">Flow</th>
              <th scope="col" className="py-1 pr-3 text-right font-medium">kW</th>
              <th scope="col" className="py-1 text-right font-medium">Share of input</th>
            </tr>
          </thead>
          <tbody>
            {data.flows.map((f) => (
              <tr key={f.id}>
                <th scope="row" className="py-1 pr-3 font-normal text-ink">{f.label}</th>
                <td className="py-1 pr-3 text-right tabular-nums">{formatNumber(f.value, 0)}</td>
                <td className="py-1 text-right tabular-nums">{formatNumber((100 * f.value) / data.total, 1)} %</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
