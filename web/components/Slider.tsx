"use client";

import { useId } from "react";
import { formatNumber } from "@/lib/format";

export function Slider({
  label,
  unit,
  value,
  min,
  max,
  step,
  digits = 1,
  onChange,
  hint,
}: {
  label: string;
  unit: string;
  value: number;
  min: number;
  max: number;
  step: number;
  digits?: number;
  onChange: (v: number) => void;
  hint?: string;
}) {
  const id = useId();
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-sm font-medium text-ink">
          {label}
        </label>
        <output htmlFor={id} className="tabular-nums text-sm text-accent">
          {formatNumber(value, digits)} {unit}
        </output>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-1 w-full accent-accent"
        aria-valuetext={`${formatNumber(value, digits)} ${unit}`}
      />
      <div className="flex justify-between text-xs text-muted">
        <span>{formatNumber(min, digits)}</span>
        {hint ? <span>{hint}</span> : null}
        <span>{formatNumber(max, digits)}</span>
      </div>
    </div>
  );
}
