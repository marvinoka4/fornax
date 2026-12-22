"""Run the full pipeline and write deterministic artefacts.

    python -m pipeline.run [--out DIR]

Artefacts: JSON, CSV, 300 DPI PNG and checksums.json. No timestamps, host
names or absolute paths are written.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pipeline import economics as eco
from pipeline.calibration import REPO_ROOT, run_calibration
from pipeline.export import write_checksums, write_csv, write_json
from pipeline.figures import exergy_figure, payback_figure, sweep_figure
from pipeline.scenarios import PlantResult, component_table
from pipeline.verification_report import build_verification_report
from pipeline.sweeps import (
    REFERENCE_AMBIENTS,
    RELATIVE_HUMIDITY,
    ROW_COLUMNS,
    SCENARIOS,
    case_inputs,
    metrics,
    run_scenario,
    sweep_all,
)

SWEEP_FILES = {
    "ambient_C": "sweeps_ambient",
    "pressure_ratio": "sweeps_pressure_ratio",
    "tit_C": "sweeps_tit",
}


def plant_energy(r: PlantResult) -> eco.PlantEnergy:
    return eco.PlantEnergy(r.W_net, r.fuel_lhv_power, r.Q_cool_useful)


def scenario_record(r: PlantResult) -> dict:
    b = r.balance
    return {
        "kind": r.kind,
        "metrics": metrics(r),
        "extras": r.extras,
        "flags": list(r.flags),
        "exergy_balance_kW": {
            "fuel_physical": b.fuel_physical,
            "fuel_chemical": b.fuel_chemical,
            "air": b.air,
            "useful_work": b.useful,
            "useful_cooling": b.useful_cooling,
            "destruction_total": b.total_destruction,
            "loss_stack_physical": b.exhaust_physical,
            "loss_stack_chemical": b.exhaust_chemical,
            "loss_other": b.other_loss,
            "residual": b.residual,
            "residual_entropy_route": b.residual_entropy_route,
        },
        "exergy_efficiency_fuel_basis_percent": 100.0 * r.eta_exergy_fuel_basis,
        "components": component_table(r),
    }


def build_reference_cases() -> dict:
    """Base results of every scenario at the reference ambients."""
    out = {}
    for ambient in REFERENCE_AMBIENTS:
        inp = case_inputs(ambient_c=ambient)
        out[f"{ambient:g}C"] = {
            "ambient_C": ambient,
            "relative_humidity": RELATIVE_HUMIDITY,
            "scenarios": {k: scenario_record(run_scenario(k, inp)) for k in SCENARIOS},
        }
    return out


def build_economics() -> dict:
    inputs_default = eco.EconomicInputs()
    capex_cchp = eco.CAPEX["cchp_absorption_chiller"]
    capex_ccgt = eco.CAPEX["ccgt_hrsg_and_steam_turbine"]
    result = {
        "label": eco.LABEL,
        "reference": {
            "operating_hours_per_year": eco.OPERATING_HOURS,
            "gas_usd_per_mmbtu": eco.GAS_PRICE,
            "diesel_usd_per_litre": eco.DIESEL_PRICE,
            "diesel_lhv_MJ_per_litre": eco.DIESEL_LHV_MJ_PER_L,
            "co2_kg_per_kg_ch4": eco.CO2_KG_PER_KG_CH4,
            "co2_kg_per_litre_diesel": eco.CO2_KG_PER_L_DIESEL,
            "co2_kg_per_GJ_gas": eco.CO2_KG_PER_GJ_GAS,
            "co2_kg_per_GJ_diesel": eco.CO2_KG_PER_GJ_DIESEL,
            "gj_per_mmbtu": eco.GJ_PER_MMBTU,
            "capex_usd": eco.CAPEX,
            "electric_chiller_cop": eco.ELECTRIC_CHILLER_COP,
            "cooling_utilisation": {"default": eco.COOLING_UTILISATION_DEFAULT, "min": 0.0, "max": 1.0},
        },
        "cases": {},
    }
    vectors = [
        {"gas_usd_per_mmbtu": 4.5, "diesel_usd_per_l": 1.0, "diesel_hours_percent": 0.0, "cooling_utilisation": 0.7},
        {"gas_usd_per_mmbtu": 6.0, "diesel_usd_per_l": 1.15, "diesel_hours_percent": 20.0, "cooling_utilisation": 1.0},
        {"gas_usd_per_mmbtu": 3.5, "diesel_usd_per_l": 0.9, "diesel_hours_percent": 5.0, "cooling_utilisation": 0.25},
    ]
    result["test_vectors"] = vectors
    for ambient in REFERENCE_AMBIENTS:
        inp = case_inputs(ambient_c=ambient)
        plants = {k: run_scenario(k, inp) for k in SCENARIOS}
        case = {"scenarios": {}, "retrofits": {}, "vectors": []}
        for k, r in plants.items():
            case["scenarios"][k] = eco.evaluate(plant_energy(r), inputs_default)
        base = plant_energy(plants["OCGT"])
        capex = {
            "CCGT": (capex_ccgt["low"], capex_ccgt["high"]),
            "CCHP": (capex_cchp["low"], capex_cchp["high"]),
            "CCHP+IAC": (capex_cchp["low"], capex_cchp["high"]),
        }
        for k, (lo, hi) in capex.items():
            case["retrofits"][k] = eco.retrofit_case(
                base, plant_energy(plants[k]), inputs_default, lo, hi
            )
        for v in vectors:
            e = eco.EconomicInputs(v["gas_usd_per_mmbtu"], v["diesel_usd_per_l"],
                                   v["diesel_hours_percent"], cooling_utilisation=v["cooling_utilisation"])
            entry = {"inputs": v, "scenarios": {}, "retrofits": {}}
            for k, r in plants.items():
                entry["scenarios"][k] = eco.evaluate(plant_energy(r), e)
            for k, (lo, hi) in capex.items():
                rc = eco.retrofit_case(base, plant_energy(plants[k]), e, lo, hi)
                entry["retrofits"][k] = {
                    "annual_savings_usd": rc["annual_savings_usd"],
                    "payback_years_base": rc["payback_years_base"],
                }
            case["vectors"].append(entry)
        case["crossover"] = {
            k: eco.cooling_utilisation_crossover(
                base, plant_energy(plants["CCGT"]), plant_energy(plants[k]), inputs_default,
                (capex_ccgt["low"], capex_ccgt["high"]), capex[k],
            )
            for k in ("CCHP", "CCHP+IAC")
        }
        result["cases"][f"{ambient:g}C"] = case
    return result


def shares(rec: dict) -> dict:
    b = rec["exergy_balance_kW"]
    total = b["fuel_physical"] + b["fuel_chemical"] + b["air"]
    return {
        "useful": (b["useful_work"] + b["useful_cooling"]) / total,
        "destruction": b["destruction_total"] / total,
        "loss": (b["loss_stack_physical"] + b["loss_stack_chemical"] + b["loss_other"]) / total,
    }


def run(out: Path, include_surrogate: bool = True) -> None:
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "calibration.json", run_calibration())

    cases = build_reference_cases()
    write_json(out / "scenarios.json", cases)

    sweeps = sweep_all()
    write_json(out / "sweeps.json", sweeps)
    for variable, rows in sweeps.items():
        write_csv(out / f"{SWEEP_FILES[variable]}.csv", rows, ROW_COLUMNS)

    write_json(out / "verification.json", build_verification_report(sweeps))
    data_dir = Path(__file__).parent / "data"
    write_json(out / "errata.json", json.loads((data_dir / "errata.json").read_text(encoding="utf-8")))
    write_json(out / "assumptions.json", json.loads((data_dir / "assumptions.json").read_text(encoding="utf-8")))

    economics = build_economics()
    write_json(out / "economics.json", economics)

    fig = out / "figures"
    sweep_figure(sweeps["ambient_C"], "ambient_C", "Ambient temperature (C)", fig / "sweep_ambient.png")
    sweep_figure(sweeps["pressure_ratio"], "pressure_ratio", "Compressor pressure ratio", fig / "sweep_pressure_ratio.png")
    sweep_figure(sweeps["tit_C"], "tit_C", "Turbine inlet temperature (C)", fig / "sweep_tit.png")
    hot = cases["38C"]["scenarios"]
    exergy_figure({k: {"shares": shares(v)} for k, v in hot.items()}, fig / "exergy_shares.png")
    payback_figure(economics["cases"]["38C"]["retrofits"], fig / "payback_bands.png")

    if include_surrogate:
        from pipeline.surrogate import build_surrogate

        surrogate = build_surrogate()
        write_json(out / "surrogate_error.json", surrogate["error"])
        write_json(out / "surrogate_grid.json", surrogate, compact=True)

    write_checksums(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Fornax pipeline.")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "artifacts")
    parser.add_argument("--skip-surrogate", action="store_true",
                        help="skip the slow surrogate grid (about 3 minutes)")
    args = parser.parse_args()
    run(args.out, include_surrogate=not args.skip_surrogate)
    print(f"artefacts written to {args.out}")


if __name__ == "__main__":
    main()
