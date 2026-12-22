"use client";

import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SCENARIO_COLOURS } from "@/lib/colours";
import { formatNumber } from "@/lib/format";

export interface BarDatum {
  name: string;
  value: number;
}

export function BarCompare({
  title,
  unit,
  data,
  digits = 0,
  height = 240,
}: {
  title: string;
  unit: string;
  data: BarDatum[];
  digits?: number;
  height?: number;
}) {
  return (
    <figure className="m-0" aria-label={title}>
      <figcaption className="mb-2 text-sm font-medium text-ink">{title}</figcaption>
      <div style={{ width: "100%", height }}>
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
            <CartesianGrid stroke="#24324f" vertical={false} />
            <XAxis dataKey="name" stroke="#9fb0cf" tick={{ fill: "#9fb0cf", fontSize: 12 }} />
            <YAxis stroke="#9fb0cf" tick={{ fill: "#9fb0cf", fontSize: 12 }} tickFormatter={(v: number) => formatNumber(v, digits)} width={72} />
            <Tooltip
              cursor={{ fill: "#0d1424" }}
              contentStyle={{ background: "#0d1424", border: "1px solid #24324f", color: "#e6eefc" }}
              formatter={(v) => [`${formatNumber(Number(v), digits)} ${unit}`, title]}
            />
            <Bar dataKey="value" isAnimationActive={false}>
              {data.map((d) => (
                <Cell key={d.name} fill={SCENARIO_COLOURS[d.name] ?? "#6fb4ff"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
