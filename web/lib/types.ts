/** Shapes of the engine artefacts the web app reads. */

export const SCENARIO_KINDS = ["OCGT", "CCGT", "CCHP", "CCHP+IAC"] as const;
export type ScenarioKind = (typeof SCENARIO_KINDS)[number];

export interface ScenarioMetrics {
  W_net_kW: number;
  W_gas_turbine_kW: number;
  W_steam_kW: number;
  Q_cool_useful_kW: number;
  fuel_lhv_kW: number;
  eta_thermal_percent: number;
  eta_exergy_percent: number;
  euf_percent: number;
  T_exhaust_C: number;
  stack_T_C: number;
  air_flow_kg_s: number;
  closure_passes: boolean;
}

export interface ComponentRow {
  component: string;
  exergy_in_kW: number;
  exergy_out_kW: number;
  irreversibility_kW: number;
  share_of_fuel_exergy_percent: number;
  exergetic_efficiency_percent: number | null;
}

export interface ExergyBalance {
  fuel_physical: number;
  fuel_chemical: number;
  air: number;
  useful_work: number;
  useful_cooling: number;
  destruction_total: number;
  loss_stack_physical: number;
  loss_stack_chemical: number;
  loss_other: number;
  residual: number;
}

export interface ScenarioRecord {
  kind: ScenarioKind;
  metrics: ScenarioMetrics;
  extras: Record<string, number | boolean | null | Record<string, number>>;
  flags: string[];
  exergy_balance_kW: ExergyBalance;
  components: ComponentRow[];
}

export interface ReferenceCase {
  ambient_C: number;
  relative_humidity: number;
  scenarios: Record<ScenarioKind, ScenarioRecord>;
}
export type ScenariosFile = Record<string, ReferenceCase>;

export interface SweepRow {
  scenario: ScenarioKind;
  variable: string;
  value: number;
  feasible: boolean;
  W_net_kW?: number;
  eta_thermal_percent?: number;
  flags: string;
}
export type SweepsFile = Record<string, SweepRow[]>;

export interface PaybackBands {
  annual_savings_usd: number;
  annual_savings_low_prices_usd: number;
  annual_savings_high_prices_usd: number;
  capex_low_usd: number;
  capex_base_usd: number;
  capex_high_usd: number;
  payback_years_best: number | null;
  payback_years_base: number | null;
  payback_years_worst: number | null;
}

export interface EconomicsEvaluation {
  heat_rate_GJ_per_MWh: number;
  fuel_cost_usd_per_gj: number;
  levelised_fuel_cost_usd_per_mwh: number;
  annual_electricity_MWh: number;
  annual_fuel_GJ: number;
  annual_fuel_spend_usd: number;
  annual_diesel_litres: number;
  co2_kg_per_mwh: number;
  annual_co2_tonnes: number;
  displaced_electricity_kW: number;
}

export interface CrossoverResult {
  u_star: number | null;
  status: string;
  savings_at_0: number;
  savings_at_1: number;
}

export interface EconomicsVector {
  inputs: {
    gas_usd_per_mmbtu: number;
    diesel_usd_per_l: number;
    diesel_hours_percent: number;
    cooling_utilisation: number;
  };
  scenarios: Record<ScenarioKind, EconomicsEvaluation>;
  retrofits: Record<string, { annual_savings_usd: number; payback_years_base: number | null }>;
}

export interface EconomicsCase {
  scenarios: Record<ScenarioKind, EconomicsEvaluation>;
  retrofits: Record<string, PaybackBands & { retrofit: EconomicsEvaluation; baseline: EconomicsEvaluation }>;
  crossover: Record<string, CrossoverResult>;
  vectors: EconomicsVector[];
}

export interface EconomicsFile {
  label: string;
  reference: {
    operating_hours_per_year: number;
    gas_usd_per_mmbtu: { base: number; low: number; high: number };
    diesel_usd_per_litre: { base: number; low: number; high: number };
    diesel_lhv_MJ_per_litre: number;
    co2_kg_per_kg_ch4: number;
    co2_kg_per_litre_diesel: number;
    gj_per_mmbtu: number;
    co2_kg_per_GJ_gas: number;
    co2_kg_per_GJ_diesel: number;
    capex_usd: Record<string, { low: number; high: number }>;
    electric_chiller_cop: number;
    cooling_utilisation: { default: number; min: number; max: number };
  };
  cases: Record<string, EconomicsCase>;
}

export interface VerificationScenario {
  points_checked: number;
  points_feasible: number;
  worst_mass_residual_kg_s: number;
  worst_energy_residual_kW: number;
  min_irreversibility_kW: number;
  worst_route_difference_non_reacting_kW: number;
  worst_route_difference_reacting_fraction: number;
  all_gates_pass: boolean;
}

export interface VerificationFile {
  limits: Record<string, number>;
  total_points_checked: number;
  all_gates_pass: boolean;
  per_scenario: Record<ScenarioKind, VerificationScenario>;
  method: string;
}

export interface SurrogateMetrics {
  W_net_kW: number[];
  eta_thermal_percent: number[];
  eta_exergy_percent: number[];
  fuel_lhv_kW: number[];
  Q_cool_useful_kW: number[];
}

export interface SurrogateFile {
  axis_order: string[];
  axes: Record<string, number[]>;
  metrics: string[];
  scenarios: Record<ScenarioKind, SurrogateMetrics>;
  relative_humidity: number;
  base_point: { ambient_C: number; pressure_ratio: number; tit_C: number; load_factor: number };
  error: {
    limit_percent: number;
    max_percent: number;
    passes: boolean;
    test_points: number;
    per_scenario_percent: Record<ScenarioKind, Record<string, number>>;
  };
  reference_points: {
    point: number[];
    engine: Record<ScenarioKind, Record<string, number>>;
    interpolated: Record<ScenarioKind, Record<string, number>>;
  }[];
}

export interface ChecksumsFile {
  algorithm: "sha256";
  files: Record<string, string>;
}

export interface ErrataEntry {
  id: string;
  title: string;
  location: string;
  finding: string;
  source: string;
  status: "author-supplied" | "engine-verified" | "deviates";
  engine_check: Record<string, unknown> | null;
}
export interface ErrataFile {
  entries: ErrataEntry[];
}

export interface AssumptionsFile {
  assumptions: Record<string, { label: string; statement: string; rationale: string }>;
}

export interface CalibrationFile {
  case: string;
  solution: Record<string, number>;
  pressures: Record<string, number>;
  efficiencies_percent: Record<string, number>;
  targets_percent: Record<string, number>;
  deviations_percentage_points: Record<string, number>;
  agreement_band_percentage_points: number;
  targets_engine_verified: boolean;
  closure: Record<string, number | boolean>;
  components: ComponentRow[];
}

export interface ArtifactMap {
  calibration: CalibrationFile;
  scenarios: ScenariosFile;
  sweeps: SweepsFile;
  economics: EconomicsFile;
  verification: VerificationFile;
  surrogate: SurrogateFile;
  checksums: ChecksumsFile;
  errata: ErrataFile;
  assumptions: AssumptionsFile;
}
