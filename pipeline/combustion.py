"""Combustion stoichiometry, element balances and heating values.

Complete combustion of a hydrocarbon C_x H_y:

    C_x H_y + (x + y/4) O2 -> x CO2 + (y/2) H2O

so that CH4 + 2 O2 -> CO2 + 2 H2O. Species without both carbon and hydrogen
(N2, O2, CO2, H2O) pass through unchanged.
"""

from __future__ import annotations

from pipeline.fluids import ATOMS, H_FORMATION, MOLAR_MASS, SPECIES

COMBUSTIBLE: tuple[str, ...] = tuple(
    s for s in SPECIES if "C" in ATOMS[s] and "H" in ATOMS[s]
)


class InsufficientOxidantError(ValueError):
    """Raised when the oxygen supplied cannot burn the fuel completely."""


def element_totals(moles: dict[str, float]) -> dict[str, float]:
    """Total kmol of each element in a species mole dictionary."""
    totals: dict[str, float] = {}
    for sp, n in moles.items():
        for el, count in ATOMS[sp].items():
            totals[el] = totals.get(el, 0.0) + n * count
    return totals


def element_balance_residual(
    reactants: dict[str, float], products: dict[str, float]
) -> float:
    """Largest absolute element imbalance, kmol."""
    a, b = element_totals(reactants), element_totals(products)
    return max(abs(a.get(el, 0.0) - b.get(el, 0.0)) for el in set(a) | set(b))


def oxygen_required(fuel: dict[str, float]) -> float:
    """kmol O2 needed for complete combustion of the fuel mixture."""
    need = 0.0
    for sp, n in fuel.items():
        if sp in COMBUSTIBLE:
            need += n * (ATOMS[sp]["C"] + ATOMS[sp]["H"] / 4.0)
    return need


def complete_combustion(
    fuel: dict[str, float], oxidant: dict[str, float]
) -> dict[str, float]:
    """Product moles from complete combustion, element balanced.

    Raises InsufficientOxidantError when oxygen is short.
    """
    required = oxygen_required(fuel)
    o2_available = oxidant.get("O2", 0.0)
    if o2_available + 1e-15 < required:
        raise InsufficientOxidantError(
            f"oxygen supplied {o2_available:.6g} kmol is below the {required:.6g} kmol required"
        )
    products: dict[str, float] = {}

    def add(sp: str, n: float) -> None:
        if n != 0.0:
            products[sp] = products.get(sp, 0.0) + n

    for source in (fuel, oxidant):
        for sp, n in source.items():
            if sp in COMBUSTIBLE:
                add("CO2", n * ATOMS[sp]["C"])
                add("H2O", n * ATOMS[sp]["H"] / 2.0)
            elif sp == "O2":
                continue
            else:
                add(sp, n)
    add("O2", max(o2_available - required, 0.0))
    return products


def mass_of(moles: dict[str, float]) -> float:
    """Mass in kg of a species mole dictionary (kmol to kg)."""
    return sum(n * MOLAR_MASS[sp] for sp, n in moles.items())


def lhv_molar(species: str) -> float:
    """Lower heating value, kJ/kmol, to CO2 and H2O(g) at 298.15 K."""
    if species not in COMBUSTIBLE:
        return 0.0
    c, h = ATOMS[species]["C"], ATOMS[species]["H"]
    return H_FORMATION[species] - (c * H_FORMATION["CO2"] + (h / 2.0) * H_FORMATION["H2O"])


def lhv_mass(species: str) -> float:
    """Lower heating value, kJ/kg."""
    return lhv_molar(species) / MOLAR_MASS[species]


def mixture_lhv_molar(comp) -> float:
    """Lower heating value of a fuel mixture, kJ per kmol of mixture.

    comp is a Composition. Non-combustible species (N2, CO2, ...) contribute zero.
    """
    return sum(x * lhv_molar(sp) for sp, x in zip(SPECIES, comp.x) if x > 0.0)


def mixture_oxygen_required(comp) -> float:
    """kmol O2 per kmol of fuel mixture for complete combustion."""
    return oxygen_required(comp.as_dict())
