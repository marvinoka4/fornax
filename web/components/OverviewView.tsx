"use client";

import { useState } from "react";
import { Card } from "./Card";
import { GrassmannDiagram } from "./GrassmannDiagram";
import { LoadGate } from "./LoadGate";
import { Segmented } from "./Segmented";
import { Stat } from "./Stat";
import { formatKw, formatNumber, formatPercent } from "@/lib/format";
import { buildGrassmann } from "@/lib/sankey";
import type { CalibrationFile, ScenarioKind, ScenariosFile } from "@/lib/types";
import { useArtifact } from "@/lib/useArtifact";

const TITLES: Record<string, string> = {
  OCGT: "Open-cycle gas turbine (OCGT)",
  CCGT: "Combined cycle gas turbine (CCGT)",
  CCHP: "Combined cooling, heating and power (CCHP)",
  "CCHP+IAC": "CCHP with inlet air cooling",
};

function Calibration({ cal }: { cal: CalibrationFile }) {
  const s = cal.solution;
  const e = cal.efficiencies_percent;
  const t = cal.targets_percent;
  const d = cal.deviations_percentage_points;
  return (
    <Card title={`Calibrated baseline: Canaanland ${formatNumber(s.W_net_target_kW / 1000, 1)} MW OCGT, Ota, Ogun State`}>
      <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Net output" value={formatKw(s.W_net_kW, 1)} note={`Target ${formatKw(s.W_net_target_kW, 1)}`} />
        <Stat label="Thermal efficiency (LHV)" value={formatPercent(e.net_thermal_LHV, 2)} note={`Thesis ${formatPercent(t.net_thermal, 2)}, difference ${formatNumber(d.net_thermal, 3)} points`} />
        <Stat label="Exergy efficiency" value={formatPercent(e.exergy_total_input_basis, 2)} note={`Thesis ${formatPercent(t.overall_exergy, 2)}, difference ${formatNumber(d.exergy_total_input_basis, 3)} points`} />
        <Stat label="Air flow" value={`${formatNumber(s.air_flow_kg_s, 2)} kg/s`} note={`Exhaust ${formatNumber(s.exhaust_T_C, 0)} C`} />
      </dl>
      <p className="mt-3 text-sm text-muted">
        Exergy efficiency is net work over total exergy input (fuel plus air). On the fuel stream alone it is {formatPercent(e.exergy_fuel_basis, 2)}.
      </p>
    </Card>
  );
}

function Scenarios({ data }: { data: ScenariosFile }) {
  const [caseKey, setCaseKey] = useState("38C");
  const [iac, setIac] = useState<"with" | "without">("with");
  const c = data[caseKey];
  const cchpKind: ScenarioKind = iac === "with" ? "CCHP+IAC" : "CCHP";
  const kinds: ScenarioKind[] = ["OCGT", "CCGT", cchpKind];
  return (
    <>
      <div className="flex flex-wrap items-center gap-4">
        <Segmented
          label="Ambient temperature"
          value={caseKey}
          onChange={setCaseKey}
          options={Object.keys(data).map((k) => ({ value: k, label: `${data[k].ambient_C} C ambient` }))}
        />
        <Segmented
          label="CCHP inlet air cooling"
          value={iac}
          onChange={setIac}
          options={[
            { value: "with", label: "CCHP with inlet air cooling" },
            { value: "without", label: "CCHP without" },
          ]}
        />
        <span className="text-sm text-muted">Relative humidity {formatNumber(100 * c.relative_humidity, 0)} %, Canaanland-scale machine.</span>
      </div>
      <div className="mt-5 grid gap-5">
        {kinds.map((k) => {
          const rec = c.scenarios[k];
          const m = rec.metrics;
          return (
            <Card key={k} title={TITLES[k]}>
             <div className="grid gap-6 md:grid-cols-[240px_1fr]">
              <dl className="grid grid-cols-2 content-start gap-4 md:grid-cols-1">
                <Stat label="Net electricity" value={formatKw(m.W_net_kW)} />
                <Stat label="Thermal efficiency" value={formatPercent(m.eta_thermal_percent, 1)} />
                <Stat label="Exergy efficiency" value={formatPercent(m.eta_exergy_percent, 1)} />
                <Stat
                  label={m.Q_cool_useful_kW > 0 ? "Useful cooling" : "Stack temperature"}
                  value={m.Q_cool_useful_kW > 0 ? formatKw(m.Q_cool_useful_kW) : `${formatNumber(m.stack_T_C, 0)} C`}
                />
              </dl>
              <GrassmannDiagram title={TITLES[k]} data={buildGrassmann(rec)} />
             </div>
            </Card>
          );
        })}
      </div>
    </>
  );
}

export function OverviewView() {
  const scenarios = useArtifact("scenarios");
  const calibration = useArtifact("calibration");
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">Where the fuel exergy goes</h1>
        <p className="mt-2 max-w-3xl text-muted">
          Fornax computes thermodynamic, exergy and exergoeconomic balances for captive gas-fired plants. The diagrams
          below split the exergy entering each plant into useful output, destruction inside components and loss to the
          surroundings. Every figure is read from the deterministic engine output.
        </p>
      </header>
      <LoadGate state={calibration} label="the calibration case">{(cal) => <Calibration cal={cal} />}</LoadGate>
      <LoadGate state={scenarios} label="the plant scenarios">{(data) => <Scenarios data={data} />}</LoadGate>
    </div>
  );
}
