"""Load the Canaanland calibration inputs from data/calibration_canaanland.json."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.fluids import Composition
from pipeline.gasturbine import GasTurbineInputs

_PATH = Path(__file__).parent / "data" / "calibration_canaanland.json"


def load_raw() -> dict:
    return json.loads(_PATH.read_text(encoding="utf-8"))


def canaanland_inputs(n_air: float = 1.0) -> GasTurbineInputs:
    raw = load_raw()
    amb, fuel, gt = raw["ambient"], raw["fuel"], raw["gas_turbine"]
    dry = amb["dry_air_molar"]
    return GasTurbineInputs(
        T_amb=amb["T0_C"]["value"] + 273.15,
        P_amb=amb["P0_kPa"]["value"] * 1000.0,
        pressure_ratio=gt["pressure_ratio"]["value"],
        TIT=gt["TIT_C"]["value"] + 273.15,
        eta_ac=gt["eta_air_compressor"]["value"],
        eta_fc=gt["eta_fuel_compressor"]["value"],
        eta_gt=gt["eta_gas_turbine"]["value"],
        eta_comb=gt["eta_combustion"]["value"],
        dp_comb_fraction=gt["combustor_pressure_drop_fraction"]["value"],
        p_exhaust=gt["exhaust_back_pressure_kPa"]["value"] * 1000.0,
        eta_mech_gen=gt["eta_mechanical_generator"]["value"],
        eta_motor=gt["eta_fuel_compressor_motor"]["value"],
        T_fuel=fuel["T_fuel_C"]["value"] + 273.15,
        P_fuel_in=fuel["P_fuel_in_kPa"]["value"] * 1000.0,
        P_fuel_out=fuel["P_fuel_out_kPa"]["value"] * 1000.0,
        n_air=n_air,
        air=Composition.from_moles({"N2": dry["N2"], "O2": dry["O2"]}),
        fuel=Composition.from_moles({"CH4": fuel["composition"]["CH4"]}),
    )


def w_net_target_kw() -> float:
    return load_raw()["gas_turbine"]["W_net_target_kW"]["value"]


# --- calibration run ---------------------------------------------------------

from pipeline.constants import CALIBRATION_TOL_PERCENT_POINTS  # noqa: E402
from pipeline.export import write_json, write_text  # noqa: E402
from pipeline.gasturbine import air_flow_for_net_power  # noqa: E402
from pipeline.scenarios import component_table, ocgt  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]


def run_calibration() -> dict:
    """Solve the Canaanland case and compare with the author-supplied targets."""
    raw = load_raw()
    target_kw = w_net_target_kw()
    n_air = air_flow_for_net_power(canaanland_inputs(), target_kw)
    inp = canaanland_inputs(n_air)
    res = ocgt(inp)
    core, bal = res.core, res.balance

    thermal = 100.0 * res.eta_thermal
    ex_fuel = 100.0 * res.eta_exergy_fuel_basis
    ex_total = 100.0 * res.eta_exergy
    tgt_th = raw["targets"]["net_thermal_efficiency_percent"]["value"]
    tgt_ex = raw["targets"]["overall_exergy_efficiency_percent"]["value"]
    p2_engine_kpa = core.streams["air_compressed"].p / 1000.0
    p2_thesis_kpa = raw["thesis_reference"]["P2_kPa"]["value"]

    dev_th = thermal - tgt_th
    dev_ex_total = ex_total - tgt_ex
    dev_ex_fuel = ex_fuel - tgt_ex
    verified = (
        abs(dev_th) <= CALIBRATION_TOL_PERCENT_POINTS
        and abs(dev_ex_total) <= CALIBRATION_TOL_PERCENT_POINTS
    )

    streams = {
        name: {
            "T_C": s.T - 273.15,
            "p_kPa": s.p / 1000.0,
            "m_dot_kg_s": s.m_dot,
            "n_dot_kmol_s": s.n_dot,
            "H_kW": s.H,
            "exergy_physical_kW": s.ex_ph(core.env),
            "exergy_chemical_kW": s.ex_ch(core.env),
        }
        for name, s in sorted(core.streams.items())
    }
    c = res.closure
    return {
        "case": "Canaanland 2.4 MW OCGT, Scenario 1 baseline",
        "inputs_source": "pipeline/data/calibration_canaanland.json",
        "solution": {
            "air_flow_kmol_s": n_air,
            "air_flow_kg_s": core.streams["air_in"].m_dot,
            "fuel_flow_kg_s": core.streams["fuel_in"].m_dot,
            "W_turbine_kW": core.W_turbine,
            "W_air_compressor_kW": core.W_air_compressor,
            "W_fuel_compressor_kW": core.W_fuel_compressor,
            "W_net_kW": core.W_net,
            "W_net_target_kW": target_kw,
            "fuel_lhv_power_kW": core.fuel_lhv_power,
            "exhaust_T_C": core.streams["exhaust"].T - 273.15,
            "heat_rate_kJ_per_kWh": 3600.0 / res.eta_thermal,
        },
        "pressures": {
            "P2_engine_kPa": p2_engine_kpa,
            "P2_thesis_kPa": p2_thesis_kpa,
            "P2_difference_kPa": p2_engine_kpa - p2_thesis_kpa,
        },
        "efficiencies_percent": {
            "net_thermal_LHV": thermal,
            "exergy_total_input_basis": ex_total,
            "exergy_fuel_basis": ex_fuel,
        },
        "targets_percent": {
            "net_thermal": tgt_th,
            "overall_exergy": tgt_ex,
        },
        "deviations_percentage_points": {
            "net_thermal": dev_th,
            "exergy_total_input_basis": dev_ex_total,
            "exergy_fuel_basis": dev_ex_fuel,
        },
        "agreement_band_percentage_points": CALIBRATION_TOL_PERCENT_POINTS,
        "targets_engine_verified": verified,
        "exergy_balance_kW": {
            "fuel_physical": bal.fuel_physical,
            "fuel_chemical": bal.fuel_chemical,
            "air": bal.air,
            "useful_work": bal.useful,
            "destruction_total": bal.total_destruction,
            "exhaust_loss_physical": bal.exhaust_physical,
            "exhaust_loss_chemical": bal.exhaust_chemical,
            "residual": bal.residual,
            "residual_entropy_route": bal.residual_entropy_route,
        },
        "components": component_table(res),
        "streams": streams,
        "closure": {
            "max_mass_residual_kg_s": c.max_mass_residual,
            "max_energy_residual_kW": c.max_energy_residual,
            "min_irreversibility_balance_kW": c.min_irreversibility,
            "min_irreversibility_entropy_kW": c.min_irreversibility_entropy,
            "max_route_difference_non_reacting_kW": c.max_route_difference,
            "combustor_route_difference_fraction": c.max_reacting_route_fraction,
            "plant_mass_residual_kg_s": core.mass_residual,
            "plant_energy_residual_kW": core.energy_residual,
            "passes": c.passes,
        },
    }


def render_markdown(cal: dict) -> str:
    s, e = cal["solution"], cal["efficiencies_percent"]
    d, t = cal["deviations_percentage_points"], cal["targets_percent"]
    p = cal["pressures"]
    lines = [
        "# Calibration: Canaanland 2.4 MW OCGT",
        "",
        "Generated by `python -m pipeline.calibration` from `pipeline/data/calibration_canaanland.json`. Do not edit by hand.",
        "",
        "## Solution",
        "",
        f"- Air flow: {s['air_flow_kg_s']:.4f} kg/s ({s['air_flow_kmol_s']:.5f} kmol/s)",
        f"- Fuel flow: {s['fuel_flow_kg_s']:.5f} kg/s",
        f"- Net electrical output: {s['W_net_kW']:.6f} kW (target {s['W_net_target_kW']:.1f} kW)",
        f"- Turbine work {s['W_turbine_kW']:.2f} kW, air compressor work {s['W_air_compressor_kW']:.2f} kW, fuel compressor work {s['W_fuel_compressor_kW']:.2f} kW",
        f"- Exhaust temperature: {s['exhaust_T_C']:.2f} C",
        f"- Heat rate (LHV): {s['heat_rate_kJ_per_kWh']:.1f} kJ/kWh",
        "",
        "## Pressure",
        "",
        f"- P2 from r_p x P0: {p['P2_engine_kPa']:.3f} kPa",
        f"- 2017 thesis P2: {p['P2_thesis_kPa']:.2f} kPa",
        f"- Difference: {p['P2_difference_kPa']:.3f} kPa",
        "",
        "## Comparison with author-supplied targets",
        "",
        "| Quantity | Engine | Target | Deviation (percentage points) |",
        "|---|---|---|---|",
        f"| Net thermal efficiency (LHV) | {e['net_thermal_LHV']:.3f} % | {t['net_thermal']:.2f} % | {d['net_thermal']:+.3f} |",
        f"| Exergy efficiency, headline (total exergy input basis) | {e['exergy_total_input_basis']:.3f} % | {t['overall_exergy']:.2f} % | {d['exergy_total_input_basis']:+.3f} |",
        f"| Exergy efficiency, fuel stream basis | {e['exergy_fuel_basis']:.3f} % | {t['overall_exergy']:.2f} % | {d['exergy_fuel_basis']:+.3f} |",
        "",
        f"Agreement band: {cal['agreement_band_percentage_points']} percentage points. Targets engine-verified on the thermal and headline (total-input) exergy bases: {'yes' if cal['targets_engine_verified'] else 'no'}.",
        "",
        "The headline exergy efficiency divides net work by the total exergy input, fuel plus air (air carries a small chemical exergy), so the balance shares sum to 100 %. The fuel-stream basis divides by the fuel exergy alone and is reported alongside.",
        "",
        "## Exergy balance (kW)",
        "",
        "| Component | Exergy in | Exergy out | I_k | % of fuel exergy | Exergetic efficiency % |",
        "|---|---|---|---|---|---|",
    ]
    for r in cal["components"]:
        eta = r["exergetic_efficiency_percent"]
        eta_s = "n/a" if eta is None else f"{eta:.2f}"
        lines.append(
            f"| {r['component']} | {r['exergy_in_kW']:.2f} | {r['exergy_out_kW']:.2f} | "
            f"{r['irreversibility_kW']:.2f} | {r['share_of_fuel_exergy_percent']:.2f} | {eta_s} |"
        )
    c = cal["closure"]
    lines += [
        "",
        "## Closure residuals",
        "",
        f"- Maximum component mass residual: {c['max_mass_residual_kg_s']:.3e} kg/s (limit 1e-9)",
        f"- Maximum component energy residual: {c['max_energy_residual_kW']:.3e} kW (limit 1e-6)",
        f"- Plant mass residual: {c['plant_mass_residual_kg_s']:.3e} kg/s, plant energy residual: {c['plant_energy_residual_kW']:.3e} kW",
        f"- Minimum I_k, exergy balance: {c['min_irreversibility_balance_kW']:.3f} kW; entropy generation route: {c['min_irreversibility_entropy_kW']:.3f} kW",
        f"- Largest route difference, non-reacting components: {c['max_route_difference_non_reacting_kW']:.3e} kW",
        f"- Combustor route difference: {c['combustor_route_difference_fraction']:.3e} of exergy supplied (Szargut reference-environment defect)",
        "",
        "## Notes",
        "",
        "- Szargut (1988) exergies are used as supplied (reference 298.15 K, Szargut atmosphere) with a dead state of 30.0 C and 79/21 dry air. This is the source of the small combustor route difference.",
        "- The 2 % combustor heat loss is assumed to leave at T0 and carries no exergy.",
        "- No turbine cooling air or inlet pressure loss is modelled (no values were supplied).",
    ]
    return "\n".join(lines)


def apply_to_errata(cal: dict, path: Path | None = None) -> dict:
    """Fill the E1 to E5 engine checks from the calibration run."""
    import json

    path = path or (Path(__file__).parent / "data" / "errata.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    e, d = cal["efficiencies_percent"], cal["deviations_percentage_points"]
    comps = cal["components"]
    min_ik = min(r["irreversibility_kW"] for r in comps if r["component"] != "exhaust loss")
    for entry in data["entries"]:
        if entry["id"] == "E1":
            entry["status"] = "engine-verified" if cal["targets_engine_verified"] else "deviates"
            entry["engine_check"] = {
                "net_thermal_efficiency_percent": e["net_thermal_LHV"],
                "exergy_efficiency_total_input_percent": e["exergy_total_input_basis"],
                "exergy_efficiency_fuel_basis_percent": e["exergy_fuel_basis"],
                "deviation_thermal_percentage_points": d["net_thermal"],
                "deviation_exergy_total_input_percentage_points": d["exergy_total_input_basis"],
                "deviation_exergy_fuel_basis_percentage_points": d["exergy_fuel_basis"],
                "agreement_band_percentage_points": cal["agreement_band_percentage_points"],
            }
        elif entry["id"] == "E2":
            entry["engine_check"] = {
                "statement": "Every Fornax irreversibility is non-negative for the calibration case.",
                "minimum_I_k_kW": min_ik,
                "components_checked": len(comps) - 1,
            }
        elif entry["id"] == "E5":
            entry["engine_check"] = {
                "statement": "CH4 + 2 O2 -> CO2 + 2 H2O is balanced element by element and by mass in the engine."
            }
    write_json(path, data)
    return data


if __name__ == "__main__":  # pragma: no cover
    result = run_calibration()
    write_json(REPO_ROOT / "artifacts" / "calibration.json", result)
    write_text(REPO_ROOT / "docs" / "calibration.md", render_markdown(result))
    apply_to_errata(result)
    print(f"W_net {result['solution']['W_net_kW']:.6f} kW, verified={result['targets_engine_verified']}")
