"use client";

import { useEffect, useState } from "react";
import { Card } from "./Card";
import { LoadGate } from "./LoadGate";
import { Stat } from "./Stat";
import { verifyChecksums, type ChecksumRow } from "@/lib/checksum";
import { formatExp, formatNumber, formatPercent } from "@/lib/format";
import type {
  AssumptionsFile,
  CalibrationFile,
  ChecksumsFile,
  ErrataFile,
  SurrogateFile,
  VerificationFile,
} from "@/lib/types";
import { useArtifact } from "@/lib/useArtifact";

function Badge({ ok, yes = "Pass", no = "Fail" }: { ok: boolean; yes?: string; no?: string }) {
  return (
    <span
      className={
        "rounded px-2 py-0.5 text-xs font-medium " +
        (ok ? "bg-bg text-ok ring-1 ring-ok/50" : "bg-bg text-bad ring-1 ring-bad/60")
      }
    >
      {ok ? yes : no}
    </span>
  );
}

export function ChecksumTable({ manifest }: { manifest: ChecksumsFile }) {
  const [rows, setRows] = useState<ChecksumRow[] | null>(null);
  useEffect(() => {
    let alive = true;
    verifyChecksums(manifest).then((r) => alive && setRows(r));
    return () => {
      alive = false;
    };
  }, [manifest]);
  const bad = rows?.filter((r) => !r.match) ?? [];
  return (
    <Card title="Artefact checksums, verified in your browser">
      <p className="mb-3 text-sm text-muted">
        Each file is downloaded now and hashed with SHA-256 using the Web Crypto API. The result is compared with the digest the pipeline recorded in checksums.json.
      </p>
      {rows === null ? (
        <p role="status" className="text-muted">Hashing {Object.keys(manifest.files).length} files.</p>
      ) : bad.length > 0 ? (
        <p role="alert" className="mb-3 rounded-md border border-bad/60 px-3 py-2 text-bad">
          Checksum mismatch in {bad.length} {bad.length === 1 ? "file" : "files"}: {bad.map((b) => b.name).join(", ")}. The published data does not match the recorded digests.
        </p>
      ) : (
        <p role="status" className="mb-3 text-ok">All {rows.length} files match their recorded SHA-256 digests.</p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-sm">
          <caption className="sr-only">SHA-256 digest of each published artefact</caption>
          <thead className="text-muted">
            <tr>
              <th scope="col" className="py-2 pr-3 font-medium">File</th>
              <th scope="col" className="py-2 pr-3 font-medium">Recorded digest</th>
              <th scope="col" className="py-2 pr-3 font-medium">Computed digest</th>
              <th scope="col" className="py-2 font-medium">Result</th>
            </tr>
          </thead>
          <tbody className="font-mono text-xs">
            {(rows ?? Object.keys(manifest.files).sort().map((name): ChecksumRow => ({ name, expected: manifest.files[name], actual: null, bytes: null, match: false }))).map((r) => (
              <tr key={r.name} className="border-t border-line align-top">
                <th scope="row" className="py-2 pr-3 text-left font-normal text-ink">{r.name}</th>
                <td className="break-all py-2 pr-3 text-muted">{r.expected}</td>
                <td className="break-all py-2 pr-3 text-muted">{r.actual ?? (rows ? r.error ?? "not available" : "pending")}</td>
                <td className="py-2">{rows ? <Badge ok={r.match} yes="Match" no="Mismatch" /> : <span className="text-muted">Pending</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function Residuals({ v, cal }: { v: VerificationFile; cal: CalibrationFile }) {
  const L = v.limits;
  const c = cal.closure as Record<string, number | boolean>;
  return (
    <Card title="Physics verification: closure residuals">
      <p className="mb-3 text-sm text-muted">{v.method}</p>
      <p className="mb-3 text-sm">
        <strong className="text-ink">{v.total_points_checked}</strong> operating points checked across four scenarios. All gates:{" "}
        <Badge ok={v.all_gates_pass} />
      </p>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[820px] text-left text-sm">
          <caption className="sr-only">Worst-case residuals per scenario against the limits</caption>
          <thead className="text-muted">
            <tr>
              <th scope="col" className="py-2 pr-3 font-medium">Scenario</th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">Points</th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">Mass (kg/s)<br />limit {formatExp(L.mass_residual_kg_s, 0)}</th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">Energy (kW)<br />limit {formatExp(L.energy_residual_kW, 0)}</th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">Smallest I_k (kW)<br />must be 0 or more</th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">Route difference (kW)<br />limit {formatExp(L.route_difference_non_reacting_kW, 0)}</th>
              <th scope="col" className="py-2 font-medium">Result</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {Object.entries(v.per_scenario).map(([k, s]) => (
              <tr key={k} className="border-t border-line">
                <th scope="row" className="py-2 pr-3 font-normal text-ink">{k}</th>
                <td className="py-2 pr-3 text-right">{s.points_checked}</td>
                <td className="py-2 pr-3 text-right">{formatExp(s.worst_mass_residual_kg_s)}</td>
                <td className="py-2 pr-3 text-right">{formatExp(s.worst_energy_residual_kW)}</td>
                <td className="py-2 pr-3 text-right">{formatNumber(s.min_irreversibility_kW, 3)}</td>
                <td className="py-2 pr-3 text-right">{formatExp(s.worst_route_difference_non_reacting_kW)}</td>
                <td className="py-2"><Badge ok={s.all_gates_pass} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-sm text-muted">
        Irreversibility is computed twice, by exergy balance and by T0 times entropy generation, and the two routes must agree. In the combustor they differ by at most {formatExp(s0(v), 1)} of the exergy supplied (limit {formatExp(L.route_difference_reacting_fraction, 0)}), which is the mismatch between the Szargut reference environment and the dead state used here.
      </p>
      <h3 className="mt-5 text-sm font-semibold text-ink">Calibration case closure</h3>
      <dl className="mt-2 grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Mass residual" value={`${formatExp(Number(c.max_mass_residual_kg_s))} kg/s`} />
        <Stat label="Energy residual" value={`${formatExp(Number(c.max_energy_residual_kW))} kW`} />
        <Stat label="Smallest I_k" value={`${formatNumber(Number(c.min_irreversibility_balance_kW), 2)} kW`} />
        <Stat label="Combustor route difference" value={formatExp(Number(c.combustor_route_difference_fraction), 1)} note="of exergy supplied" />
      </dl>
    </Card>
  );
}

function s0(v: VerificationFile): number {
  return Math.max(...Object.values(v.per_scenario).map((s) => s.worst_route_difference_reacting_fraction));
}

function Surrogate({ s }: { s: SurrogateFile }) {
  const e = s.error;
  return (
    <Card title="Browser model: interpolation error">
      <p className="text-sm text-muted">
        The simulator interpolates a precomputed grid of engine results. The error below is the largest relative difference from a full engine solve at {e.test_points} random points that are not grid nodes.
      </p>
      <p className="mt-3 text-sm">
        Maximum error <strong className="text-ink">{formatPercent(e.max_percent, 3)}</strong> against a limit of {formatPercent(e.limit_percent, 1)}: <Badge ok={e.passes} />
      </p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[520px] text-left text-sm">
          <caption className="sr-only">Maximum interpolation error per scenario and quantity</caption>
          <thead className="text-muted">
            <tr>
              <th scope="col" className="py-2 pr-3 font-medium">Scenario</th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">Net power</th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">Thermal efficiency</th>
              <th scope="col" className="py-2 text-right font-medium">Exergy efficiency</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {Object.entries(e.per_scenario_percent).map(([k, m]) => (
              <tr key={k} className="border-t border-line">
                <th scope="row" className="py-2 pr-3 font-normal text-ink">{k}</th>
                <td className="py-2 pr-3 text-right">{formatPercent(m.W_net_kW, 3)}</td>
                <td className="py-2 pr-3 text-right">{formatPercent(m.eta_thermal_percent, 3)}</td>
                <td className="py-2 text-right">{formatPercent(m.eta_exergy_percent, 3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

const STATUS_TEXT: Record<string, string> = {
  "author-supplied": "Author supplied",
  "engine-verified": "Engine verified",
  deviates: "Deviates",
};

function Errata({ data }: { data: ErrataFile }) {
  return (
    <Card title="Thesis errata audit, 2017 to 2026">
      <p className="mb-3 text-sm text-muted">
        Corrections to the 2017 thesis, as supplied by the author. Where the engine can reproduce a corrected number, the engine value is shown next to its status.
      </p>
      <ol className="space-y-4">
        {data.entries.map((e) => {
          const check = e.engine_check as Record<string, number | string> | null;
          return (
            <li key={e.id} className="rounded-lg border border-line p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold text-ink">
                  {e.id}. {e.title}
                </h3>
                <span
                  data-status={e.status}
                  className={
                    "rounded px-2 py-0.5 text-xs font-medium ring-1 " +
                    (e.status === "engine-verified" ? "text-ok ring-ok/50" : e.status === "deviates" ? "text-bad ring-bad/60" : "text-warn ring-warn/50")
                  }
                >
                  {STATUS_TEXT[e.status]}
                </span>
              </div>
              <p className="mt-1 text-xs text-muted">{e.location}</p>
              <p className="mt-2 text-sm text-ink">{e.finding}</p>
              {check && e.id === "E1" ? (
                <p className="mt-2 text-sm text-muted">
                  Engine: thermal efficiency {formatPercent(Number(check.net_thermal_efficiency_percent), 2)}, exergy efficiency {formatPercent(Number(check.exergy_efficiency_total_input_percent), 2)} on total exergy input ({formatPercent(Number(check.exergy_efficiency_fuel_basis_percent), 2)} on the fuel stream alone). Agreement band {formatNumber(Number(check.agreement_band_percentage_points), 2)} percentage points.
                </p>
              ) : null}
              {check && e.id === "E2" ? (
                <p className="mt-2 text-sm text-muted">
                  Engine: every one of {String(check.components_checked)} component irreversibilities is non-negative. The smallest is {formatNumber(Number(check.minimum_I_k_kW), 2)} kW.
                </p>
              ) : null}
              {check && e.id === "E5" ? <p className="mt-2 text-sm text-muted">Engine: {String(check.statement)}</p> : null}
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function Assumptions({ data }: { data: AssumptionsFile }) {
  return (
    <Card title="Modelling assumptions">
      <dl className="space-y-3 text-sm">
        {Object.entries(data.assumptions).map(([key, a]) => (
          <div key={key}>
            <dt className="font-medium text-ink">
              {key.replace(/_/g, " ")} <span className="ml-1 text-xs text-muted">({a.label})</span>
            </dt>
            <dd className="text-muted">{a.statement}</dd>
            <dd className="text-xs text-muted">{a.rationale}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

export function MethodologyView() {
  const checksums = useArtifact("checksums");
  const verification = useArtifact("verification");
  const calibration = useArtifact("calibration");
  const surrogate = useArtifact("surrogate");
  const errata = useArtifact("errata");
  const assumptions = useArtifact("assumptions");
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">Methodology, verification and reproducibility</h1>
        <p className="mt-2 max-w-3xl text-muted">
          Everything on this site comes from a deterministic Python engine. This page shows how the numbers were produced, how they were checked, and how to reproduce them.
        </p>
      </header>

      <Card title="Method in brief">
        <ul className="list-disc space-y-2 pl-5 text-sm text-muted">
          <li>Real-fluid properties come from CoolProp (NIST Helmholtz equations of state, IAPWS-95 for water and steam). Gas mixtures use partial pressures, with a common enthalpy and entropy reference so reacting streams balance.</li>
          <li>Combustion follows CH4 + 2 O2 -&gt; CO2 + 2 H2O, balanced element by element. Heating values use NIST formation enthalpies at 298.15 K.</li>
          <li>Exergy has a physical part, relative to a dead state that follows the ambient temperature, and a chemical part from Szargut et al. (1988) standard chemical exergies.</li>
          <li>Net electrical output is (turbine work minus air compressor work) times the mechanical and generator efficiency, minus fuel compressor work over its motor efficiency.</li>
          <li>Gas is priced on an LHV basis. The NIST methane HHV of 55,500 kJ/kg is quoted for reference only and never enters a calculation. A price quoted per MMBtu on an HHV basis would give a higher cost per unit of LHV energy.</li>
          <li>The 38 C inlet air cooling case cools intake air to 15 C. At 65 % relative humidity the dew point is above 15 C, so water condenses and the condensate must be drained.</li>
          <li>Szargut exergies refer to 298.15 K and the Szargut atmosphere, while the dead state here is the ambient temperature with 79/21 dry air. They are used as supplied, which causes the small combustor route difference shown below.</li>
        </ul>
      </Card>

      <LoadGate state={checksums} label="the checksum manifest">{(m) => <ChecksumTable manifest={m} />}</LoadGate>
      <LoadGate state={verification} label="the verification report">
        {(v) => <LoadGate state={calibration} label="the calibration case">{(c) => <Residuals v={v} cal={c} />}</LoadGate>}
      </LoadGate>
      <LoadGate state={surrogate} label="the simulation grid">{(s) => <Surrogate s={s} />}</LoadGate>
      <LoadGate state={errata} label="the errata audit">{(e) => <Errata data={e} />}</LoadGate>
      <LoadGate state={assumptions} label="the assumptions">{(a) => <Assumptions data={a} />}</LoadGate>

      <Card title="Reproduce these results">
        <p className="mb-2 text-sm text-muted">Two consecutive runs of the pipeline produce byte-identical artefacts. From a fresh clone:</p>
        <pre className="overflow-x-auto rounded-md bg-bg p-3 text-xs text-ink">
{`python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock
.venv/bin/pytest pipeline
.venv/bin/python -m pipeline.run
.venv/bin/python -m pipeline.verify_determinism
python3 scripts/sync_artifacts.py`}
        </pre>
      </Card>
    </div>
  );
}
