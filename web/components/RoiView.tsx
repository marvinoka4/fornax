"use client";

import { useMemo, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BarCompare } from "./BarCompare";
import { Card } from "./Card";
import { LoadGate } from "./LoadGate";
import { PaybackRange } from "./PaybackRange";
import { Segmented } from "./Segmented";
import { Slider } from "./Slider";
import type { EconomicInputs } from "@/lib/economics";
import { SCENARIO_COLOURS } from "@/lib/colours";
import { formatNumber, formatPercent, formatUsd, formatYears } from "@/lib/format";
import { analyseRoi, paybackCurve, RETROFIT_KINDS } from "@/lib/roi";
import type { EconomicsFile, ScenariosFile } from "@/lib/types";
import { useArtifact } from "@/lib/useArtifact";

export const IAC_CAPEX_NOTE =
  "Inlet air cooling coil CAPEX is excluded from the CCHP + IAC payback band. Only the absorption chiller CAPEX band was supplied.";

function Roi({ scenarios, economics }: { scenarios: ScenariosFile; economics: EconomicsFile }) {
  const ref = economics.reference;
  const caseKeys = Object.keys(scenarios);
  const [caseKey, setCaseKey] = useState(caseKeys.includes("38C") ? "38C" : caseKeys[0]);
  const [gas, setGas] = useState(ref.gas_usd_per_mmbtu.base);
  const [diesel, setDiesel] = useState(ref.diesel_usd_per_litre.base);
  const [dieselHours, setDieselHours] = useState(0);
  const [util, setUtil] = useState(100 * ref.cooling_utilisation.default);

  const e: EconomicInputs = useMemo(
    () => ({ gas_usd_per_mmbtu: gas, diesel_usd_per_l: diesel, diesel_hours_percent: dieselHours, cooling_utilisation: util / 100 }),
    [gas, diesel, dieselHours, util],
  );
  const c = scenarios[caseKey];
  const roi = useMemo(() => analyseRoi(c, ref, e), [c, ref, e]);
  const ccgt = roi.rows.find((r) => r.kind === "CCGT")!;
  const curve = useMemo(() => {
    const base = ccgt.bands.payback_years_base;
    return paybackCurve(c, ref, e, 40, base !== null ? 3 * base : undefined);
  }, [c, ref, e, ccgt.bands.payback_years_base]);

  const cx = roi.crossover;
  const describe = (name: "CCHP" | "CCHP+IAC") => {
    const x = cx[name];
    if (x.u_star !== null) {
      const faster = util / 100 > x.u_star ? `${name} pays back faster than CCGT` : `CCGT pays back faster than ${name}`;
      return `${name} and CCGT have the same base payback at ${formatPercent(100 * x.u_star, 0)} cooling utilisation. At the chosen ${formatPercent(util, 0)}, ${faster}.`;
    }
    return `${name}: ${x.status}.`;
  };

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
        <Card title="Assumptions">
          <form className="space-y-5" onSubmit={(ev) => ev.preventDefault()} aria-label="ROI controls">
            <Segmented
              label="Reference ambient"
              value={caseKey}
              onChange={setCaseKey}
              options={caseKeys.map((k) => ({ value: k, label: `${scenarios[k].ambient_C} C` }))}
            />
            <Slider label="Cooling utilisation" unit="%" value={util} min={100 * ref.cooling_utilisation.min} max={100 * ref.cooling_utilisation.max} step={1} digits={0} onChange={setUtil} hint={`default ${formatNumber(100 * ref.cooling_utilisation.default, 0)}`} />
            <p className="-mt-3 text-xs text-muted">
              Share of the useful cooling that displaces electric chiller demand. 100 % is full continuous chiller demand. The default reflects campus or estate load diversity.
            </p>
            <Slider label="Natural gas price" unit="USD/MMBtu" value={gas} min={ref.gas_usd_per_mmbtu.low} max={ref.gas_usd_per_mmbtu.high} step={0.05} digits={2} onChange={setGas} />
            <Slider label="Diesel (AGO) price" unit="USD/L" value={diesel} min={ref.diesel_usd_per_litre.low} max={ref.diesel_usd_per_litre.high} step={0.01} digits={2} onChange={setDiesel} />
            <Slider label="Diesel backup hours" unit="%" value={dieselHours} min={0} max={100} step={1} digits={0} onChange={setDieselHours} />
          </form>
          <p className="mt-4 text-xs text-muted">
            Prices, operating hours and CAPEX bands are parametric reference assumptions, not measured facts. Savings compare each retrofit with the OCGT at the same ambient temperature. Cooling is valued as displaced electricity: cooling duty times utilisation over the reference electric chiller COP of {formatNumber(ref.electric_chiller_cop, 1)}, priced at the OCGT levelised fuel cost.
          </p>
        </Card>

        <div className="space-y-6">
          <Card title="Annual savings and payback">
            <div className="grid gap-6 md:grid-cols-2">
              <BarCompare
                title="Annual fuel savings (USD)"
                unit="USD"
                data={roi.rows.map((r) => ({ name: r.kind, value: r.bands.annual_savings_usd }))}
              />
              <PaybackRange
                data={roi.rows.map((r) => ({
                  name: r.kind,
                  best: r.bands.payback_years_best,
                  base: r.bands.payback_years_base,
                  worst: r.bands.payback_years_worst,
                }))}
              />
            </div>
            <p role="note" className="mt-4 rounded-md border border-warn/40 bg-bg px-3 py-2 text-sm text-warn" data-testid="iac-capex-note">
              {IAC_CAPEX_NOTE}
            </p>
          </Card>

          <Card title="Where CCHP and CCGT cross over">
            <p className="text-sm text-ink" data-testid="crossover-text">
              {describe("CCHP")}
            </p>
            <p className="mt-1 text-sm text-ink">{describe("CCHP+IAC")}</p>
            <p className="mt-4 text-xs text-muted">Vertical axis: base payback in years. Horizontal axis: cooling utilisation in per cent. The dashed line marks the chosen utilisation.</p>
            <div className="mt-2" style={{ width: "100%", height: 300 }}>
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <LineChart data={curve} margin={{ top: 8, right: 16, bottom: 8, left: 8 }}>
                  <CartesianGrid stroke="#24324f" />
                  <XAxis dataKey="utilisation_percent" type="number" domain={[0, 100]} stroke="#9fb0cf" tick={{ fill: "#9fb0cf", fontSize: 12 }} />
                  <YAxis stroke="#9fb0cf" tick={{ fill: "#9fb0cf", fontSize: 12 }} width={40} />
                  <Tooltip contentStyle={{ background: "#0d1424", border: "1px solid #24324f", color: "#e6eefc" }} formatter={(v) => (v === null ? "No payback" : `${formatNumber(Number(v), 2)} years`)} labelFormatter={(l) => `Utilisation ${l} %`} />
                  <Legend verticalAlign="top" height={28} />
                  <ReferenceLine x={util} stroke="#9fb0cf" strokeDasharray="4 4" />
                  {RETROFIT_KINDS.map((k) => (
                    <Line key={k} dataKey={k} stroke={SCENARIO_COLOURS[k]} dot={false} strokeWidth={2} isAnimationActive={false} connectNulls={false} />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-2 text-xs text-muted">Points above three times the CCGT payback are not drawn.</p>
          </Card>

          <Card title="Side by side">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] text-left text-sm">
                <caption className="sr-only">Retrofit economics against the OCGT baseline</caption>
                <thead className="text-muted">
                  <tr>
                    <th scope="col" className="py-2 pr-3 font-medium">Quantity</th>
                    {roi.rows.map((r) => (
                      <th key={r.kind} scope="col" className="py-2 pr-3 text-right font-medium">{r.kind}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {(
                    [
                      ["Net electricity (kW)", (r: (typeof roi.rows)[number]) => formatNumber(r.plant.W_net_kW, 0)],
                      ["Useful cooling (kW)", (r) => formatNumber(r.plant.Q_cool_useful_kW, 0)],
                      ["Levelised fuel cost (USD/MWh)", (r) => formatNumber(r.evaluation.levelised_fuel_cost_usd_per_mwh, 1)],
                      ["Annual fuel spend", (r) => formatUsd(r.evaluation.annual_fuel_spend_usd)],
                      ["CO2 intensity (kg/MWh)", (r) => formatNumber(r.evaluation.co2_kg_per_mwh, 0)],
                      ["Annual savings", (r) => formatUsd(r.bands.annual_savings_usd)],
                      ["CAPEX band", (r) => `${formatUsd(r.bands.capex_low_usd)} to ${formatUsd(r.bands.capex_high_usd)}`],
                      ["Payback, best case", (r) => formatYears(r.bands.payback_years_best, 2)],
                      ["Payback, base case", (r) => formatYears(r.bands.payback_years_base, 2)],
                      ["Payback, worst case", (r) => formatYears(r.bands.payback_years_worst, 2)],
                    ] as [string, (r: (typeof roi.rows)[number]) => string][]
                  ).map(([label, f]) => (
                    <tr key={label} className="border-t border-line">
                      <th scope="row" className="py-2 pr-3 font-normal text-ink">{label}</th>
                      {roi.rows.map((r) => (
                        <td key={r.kind} className="py-2 pr-3 text-right">{f(r)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-xs text-muted">
              Best case: lowest CAPEX with the highest prices in the sensitivity range. Worst case: highest CAPEX with the lowest prices. Base case: CAPEX midpoint. {IAC_CAPEX_NOTE}
            </p>
          </Card>
        </div>
      </div>
    </div>
  );
}

export function RoiView() {
  const scenarios = useArtifact("scenarios");
  const economics = useArtifact("economics");
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">Waste-heat recovery and ROI benchmark</h1>
        <p className="mt-2 max-w-3xl text-muted">
          Compare a steam bottoming cycle (CCGT) with an exhaust-fired absorption chiller and inlet air cooling (CCHP) against the open-cycle baseline. Adjust cooling utilisation to see where the two paybacks cross.
        </p>
      </header>
      <LoadGate state={scenarios} label="the plant scenarios">
        {(s) => (
          <LoadGate state={economics} label="the economics reference">
            {(e) => <Roi scenarios={s} economics={e} />}
          </LoadGate>
        )}
      </LoadGate>
    </div>
  );
}
