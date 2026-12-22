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
