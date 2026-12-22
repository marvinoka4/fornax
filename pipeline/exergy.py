"""Physical and chemical exergy of gas streams.

Per kmol of a gas mixture with mole fractions x_i at (T, p), relative to a
dead state (T0, P0):

    ex_ph = (h - h0) - T0 (s - s0)           h0, s0 at (T0, P0), same composition
    ex_ch = sum_i x_i ex_ch,i + sum_i x_i [g_i(T0, x_i P0) - g_i(T0, P0)]

with g = h - T0 s. ex_ch,i are the Szargut (1988) standard chemical exergies
from data/szargut_1988.json, used as supplied. The second sum is the exergy
of mixing, evaluated with the same property model as every other quantity.
For an ideal mixture it equals R T0 sum_i x_i ln x_i. Using the model value
keeps stream exergy exactly consistent with enthalpy and entropy, so that the
exergy-balance and entropy-generation routes agree for any component without
chemical reaction.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pipeline.constants import P0_DEFAULT_PA, T0_DEFAULT_K
from pipeline.fluids import (
    SPECIES,
    Composition,
    mixture_h,
    mixture_s,
    species_h,
    species_s,
)

_RAW = json.loads(
    (Path(__file__).parent / "data" / "szargut_1988.json").read_text(encoding="utf-8")
)
EX_CH_STANDARD: dict[str, float] = {
    sp: float(_RAW["values_kJ_per_kmol"][sp]["value"]) for sp in SPECIES
}


@dataclass(frozen=True)
class Environment:
    """Dead state."""

    T0: float = T0_DEFAULT_K
    P0: float = P0_DEFAULT_PA


DEFAULT_ENV = Environment()


def _gibbs(species: str, T: float, p: float) -> float:
    return species_h(species, T, p) - T * species_s(species, T, p)


def chemical_exergy(comp: Composition, env: Environment = DEFAULT_ENV) -> float:
    """Chemical exergy, kJ/kmol of mixture."""
    standard = sum(x * EX_CH_STANDARD[s] for s, x in zip(SPECIES, comp.x))
    mixing = 0.0
    for s, x in zip(SPECIES, comp.x):
        if x > 0.0:
            mixing += x * (_gibbs(s, env.T0, x * env.P0) - _gibbs(s, env.T0, env.P0))
    return standard + mixing


def physical_exergy(
    comp: Composition, T: float, p: float, env: Environment = DEFAULT_ENV
) -> float:
    """Physical exergy, kJ/kmol of mixture."""
    h = mixture_h(comp, T, p)
    s = mixture_s(comp, T, p)
    h0 = mixture_h(comp, env.T0, env.P0)
    s0 = mixture_s(comp, env.T0, env.P0)
    return (h - h0) - env.T0 * (s - s0)


def total_exergy(
    comp: Composition, T: float, p: float, env: Environment = DEFAULT_ENV
) -> float:
    return physical_exergy(comp, T, p, env) + chemical_exergy(comp, env)


def reference_consistency_defect(env: Environment = DEFAULT_ENV) -> float:
    """Mismatch between Szargut exergies and the property model, kJ per kmol CH4.

    For CH4 + 2 O2 -> CO2 + 2 H2O at the dead state with pure species at P0,
    thermodynamic consistency requires

        ex_CH4 + 2 ex_O2 - ex_CO2 - 2 ex_H2O = -delta_G(T0, P0).

    The returned value is (-delta_G) minus the Szargut side. It is zero for a
    perfectly consistent reference environment. A non-zero value is the amount
    by which the two routes to irreversibility differ in the combustor, per
    kmol of CH4 burned. It arises because the Szargut values refer to 298.15 K
    and the Szargut model atmosphere, not to the dead state used here.
    """
    def g(sp: str) -> float:
        return _gibbs(sp, env.T0, env.P0)

    delta_g = g("CO2") + 2.0 * g("H2O") - g("CH4") - 2.0 * g("O2")
    szargut_side = (
        EX_CH_STANDARD["CH4"]
        + 2.0 * EX_CH_STANDARD["O2"]
        - EX_CH_STANDARD["CO2"]
        - 2.0 * EX_CH_STANDARD["H2O"]
    )
    return -delta_g - szargut_side


def species_reference_defect(species: str, env: Environment = DEFAULT_ENV) -> float:
    """Reference-environment defect per kmol of a combustible species, kJ/kmol.

    Generalises reference_consistency_defect to any C_x H_y species. For
    C_x H_y + (x + y/4) O2 -> x CO2 + (y/2) H2O it returns (-delta_G) minus the
    Szargut side. Species without carbon and hydrogen return 0.
    """
    from pipeline.fluids import ATOMS

    atoms = ATOMS[species]
    if "C" not in atoms or "H" not in atoms:
        return 0.0
    c, h = atoms["C"], atoms["H"]
    o2 = c + h / 4.0

    def g(sp: str) -> float:
        return _gibbs(sp, env.T0, env.P0)

    delta_g = c * g("CO2") + (h / 2.0) * g("H2O") - g(species) - o2 * g("O2")
    szargut_side = (
        EX_CH_STANDARD[species]
        + o2 * EX_CH_STANDARD["O2"]
        - c * EX_CH_STANDARD["CO2"]
        - (h / 2.0) * EX_CH_STANDARD["H2O"]
    )
    return -delta_g - szargut_side
