"use client";

import { useMemo, useState } from "react";
import { BarCompare } from "./BarCompare";
import { Card } from "./Card";
import { LoadGate } from "./LoadGate";
import { Slider } from "./Slider";
import { formatNumber, formatUsd } from "@/lib/format";
import { defaultInputs, simulate, type SimInputs } from "@/lib/simulate";
import { bounds } from "@/lib/surrogate";
import type { EconomicsFile, SurrogateFile } from "@/lib/types";
import { useArtifact } from "@/lib/useArtifact";

function Simulator({ surrogate, economics }: { surrogate: SurrogateFile; economics: EconomicsFile }) {
  const ref = economics.reference;
  const defaults = useMemo(() => defaultInputs(surrogate, ref), [surrogate, ref]);
  const [inp, setInp] = useState<SimInputs>(defaults);
  const set = <K extends keyof SimInputs>(k: K, v: SimInputs[K]) => setInp((s) => ({ ...s, [k]: v }));
  const rows = useMemo(() => simulate(surrogate, ref, inp), [surrogate, ref, inp]);
  const [aLo, aHi] = bounds(surrogate, "ambient_C");
  const [pLo, pHi] = bounds(surrogate, "pressure_ratio");
  const [tLo, tHi] = bounds(surrogate, "tit_C");
  const [lLo, lHi] = bounds(surrogate, "load_factor");
  const e = surrogate.error;

  return (
    <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
      <Card title="Operating point and prices">
        <form className="space-y-5" onSubmit={(ev) => ev.preventDefault()} aria-label="Simulator controls">
          <Slider label="Ambient temperature" unit="C" value={inp.ambient_C} min={aLo} max={aHi} step={0.5} onChange={(v) => set("ambient_C", v)} hint={`rated ${formatNumber(defaults.ambient_C, 0)}`} />
          <Slider label="Compressor pressure ratio" unit="" value={inp.pressure_ratio} min={pLo} max={pHi} step={0.1} onChange={(v) => set("pressure_ratio", v)} hint={`rated ${formatNumber(defaults.pressure_ratio, 1)}`} />
          <Slider label="Turbine inlet temperature" unit="C" value={inp.tit_C} min={tLo} max={tHi} step={5} digits={0} onChange={(v) => set("tit_C", v)} hint={`rated ${formatNumber(defaults.tit_C, 0)}`} />
          <Slider label="Load factor" unit="%" value={100 * inp.load_factor} min={100 * lLo} max={100 * lHi} step={1} digits={0} onChange={(v) => set("load_factor", v / 100)} />
          <hr className="border-line" />
          <Slider label="Natural gas price" unit="USD/MMBtu" value={inp.gas_usd_per_mmbtu} min={ref.gas_usd_per_mmbtu.low} max={ref.gas_usd_per_mmbtu.high} step={0.05} digits={2} onChange={(v) => set("gas_usd_per_mmbtu", v)} />
          <Slider label="Diesel (AGO) price" unit="USD/L" value={inp.diesel_usd_per_l} min={ref.diesel_usd_per_litre.low} max={ref.diesel_usd_per_litre.high} step={0.01} digits={2} onChange={(v) => set("diesel_usd_per_l", v)} />
          <Slider label="Diesel backup hours" unit="%" value={inp.diesel_hours_percent} min={0} max={100} step={1} digits={0} onChange={(v) => set("diesel_hours_percent", v)} />
          <button type="button" onClick={() => setInp(defaults)} className="rounded-md border border-line px-3 py-1.5 text-sm text-muted hover:text-ink">
            Reset to the calibration point
          </button>
        </form>
        <p className="mt-4 text-xs text-muted">
          Prices are parametric reference assumptions, not measured facts. Gas is priced on an LHV basis for {formatNumber(ref.operating_hours_per_year, 0)} operating hours a year.
        </p>
      </Card>

      <div className="space-y-6">
        <Card title="Results">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <caption className="sr-only">Plant results at the chosen operating point</caption>
              <thead className="text-muted">
                <tr>
                  <th scope="col" className="py-2 pr-3 font-medium">Quantity</th>
                  {rows.map((r) => (
                    <th key={r.kind} scope="col" className="py-2 pr-3 text-right font-medium">{r.kind}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {[
                  ["Net electricity (kW)", (r: (typeof rows)[number]) => formatNumber(r.W_net_kW, 0)],
                  ["Power derating vs rated ambient (%)", (r: (typeof rows)[number]) => formatNumber(r.derating_percent, 1)],
                  ["Thermal efficiency, LHV (%)", (r: (typeof rows)[number]) => formatNumber(r.eta_thermal_percent, 1)],
                  ["Exergy efficiency (%)", (r: (typeof rows)[number]) => formatNumber(r.eta_exergy_percent, 1)],
                  ["Useful cooling (kW)", (r: (typeof rows)[number]) => formatNumber(r.Q_cool_useful_kW, 0)],
                  ["CO2 intensity (kg/MWh)", (r: (typeof rows)[number]) => formatNumber(r.co2_kg_per_mwh, 0)],
                  ["Levelised fuel cost (USD/MWh)", (r: (typeof rows)[number]) => formatNumber(r.levelised_fuel_cost_usd_per_mwh, 1)],
                  ["Annual fuel spend", (r: (typeof rows)[number]) => formatUsd(r.annual_fuel_spend_usd)],
                  ["Annual diesel (litres)", (r: (typeof rows)[number]) => formatNumber(r.annual_diesel_litres, 0)],
                ].map(([label, f]) => (
                  <tr key={label as string} className="border-t border-line">
                    <th scope="row" className="py-2 pr-3 font-normal text-ink">{label as string}</th>
                    {rows.map((r) => (
                      <td key={r.kind} className="py-2 pr-3 text-right">{(f as (r: (typeof rows)[number]) => string)(r)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <div className="grid gap-6 md:grid-cols-2">
          <Card><BarCompare title="Net electricity (kW)" unit="kW" data={rows.map((r) => ({ name: r.kind, value: r.W_net_kW }))} /></Card>
          <Card><BarCompare title="Annual fuel spend (USD)" unit="USD" data={rows.map((r) => ({ name: r.kind, value: r.annual_fuel_spend_usd }))} /></Card>
        </div>
        <p className="text-sm text-muted" role="note">
          Results are interpolated from a precomputed grid of engine solves. Maximum interpolation error against the engine on {e.test_points} independent points: {formatNumber(e.max_percent, 2)} % (limit {formatNumber(e.limit_percent, 1)} %) for net power and both efficiencies. Power derating is measured against the same machine at the rated ambient temperature of {formatNumber(defaults.ambient_C, 0)} C and full load. Load factor lowers turbine inlet temperature at fixed pressure ratio and air flow. Intake air is at {formatNumber(100 * surrogate.relative_humidity, 0)} % relative humidity, so the OCGT at the calibration point differs slightly from the dry-air thesis case.
        </p>
      </div>
    </div>
  );
}

export function SimulatorView() {
  const surrogate = useArtifact("surrogate");
  const economics = useArtifact("economics");
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">Parametric simulator</h1>
        <p className="mt-2 max-w-3xl text-muted">
          Move the sliders to see power derating, efficiency, carbon intensity and fuel spend update for all four plant configurations.
        </p>
      </header>
      <LoadGate state={surrogate} label="the simulation grid">
        {(s) => (
          <LoadGate state={economics} label="the economics reference">
            {(e) => <Simulator surrogate={s} economics={e} />}
          </LoadGate>
        )}
      </LoadGate>
    </div>
  );
}
