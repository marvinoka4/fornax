"""Property layer: reference state, mixture additivity, inversions, IAPWS-95."""

import math

import CoolProp.CoolProp as CP
import pytest

from pipeline.constants import ENERGY_TOL_KW, R_KJ_PER_KMOL_K, T_STD_K
from pipeline.fluids import (
    ATOMS,
    DRY_AIR,
    H_FORMATION,
    LHV_CH4_KJ_PER_KG,
    MOLAR_MASS,
    S_STANDARD,
    SPECIES,
    Composition,
    mixture_h,
    mixture_s,
    species_h,
    species_s,
    temperature_from_h,
    temperature_from_s,
)

FLUE = Composition.from_moles({"N2": 0.75, "O2": 0.13, "CO2": 0.04, "H2O": 0.08})


def test_iapws95_verification_values():
    # Wagner and Pruss (2002), J. Phys. Chem. Ref. Data 31, Table 6.6 (IAPWS-95
    # computer-program verification), T = 300 K, rho = 996.556 kg/m3.
    kw = ("T", 300.0, "D", 996.556, "Water")
    assert CP.PropsSI("P", *kw) == pytest.approx(0.992418352e5, rel=1e-8)
    assert CP.PropsSI("S", *kw) == pytest.approx(0.393062643e3, rel=1e-8)
    assert CP.PropsSI("CVMASS", *kw) == pytest.approx(0.413018112e4, rel=1e-8)
    assert CP.PropsSI("A", *kw) == pytest.approx(0.150151914e4, rel=1e-8)


def test_molar_masses_conserve_mass_in_reaction():
    lhs = MOLAR_MASS["CH4"] + 2.0 * MOLAR_MASS["O2"]
    rhs = MOLAR_MASS["CO2"] + 2.0 * MOLAR_MASS["H2O"]
    assert lhs == pytest.approx(rhs, abs=1e-12)


def test_species_formulas_present():
    assert ATOMS["CH4"] == {"C": 1, "H": 4}
    assert set(ATOMS) == set(SPECIES)


def test_enthalpy_reference_is_formation_enthalpy_in_ideal_gas_limit():
    for sp in SPECIES:
        assert species_h(sp, T_STD_K, 1.0) == pytest.approx(H_FORMATION[sp], abs=1e-9)


def test_derived_methane_formation_enthalpy_matches_nist():
    # NIST Chemistry WebBook lists -74.87 kJ/mol for CH4(g).
    assert H_FORMATION["CH4"] / 1000.0 == pytest.approx(-74.87, abs=0.02)


def test_lhv_recovered_from_formation_enthalpies():
    delta_h = H_FORMATION["CO2"] + 2.0 * H_FORMATION["H2O"] - H_FORMATION["CH4"]
    assert -delta_h / MOLAR_MASS["CH4"] == pytest.approx(LHV_CH4_KJ_PER_KG, rel=1e-12)


def test_standard_entropy_reproduced_at_one_bar():
    # Real-gas residual entropy at 1 bar is small for permanent gases. Propane is
    # much closer to condensation at 298.15 K, so its residual is larger and
    # gets a wider (measured, not assumed) tolerance.
    wide = {"C3H8": 0.35}
    for sp in SPECIES:
        assert species_s(sp, T_STD_K, 1.0e5) == pytest.approx(
            S_STANDARD[sp], abs=wide.get(sp, 0.15)
        )


def test_mixture_matches_coolprop_mixture_air():
    name = "Nitrogen[0.79]&Oxygen[0.21]"
    cp = CP.PropsSI("Hmolar", "T", 650.0, "P", 1.0e6, name) - CP.PropsSI(
        "Hmolar", "T", 298.15, "P", 1.0, name
    )
    mine = mixture_h(DRY_AIR, 650.0, 1.0e6) - mixture_h(DRY_AIR, 298.15, 1.0)
    assert mine == pytest.approx(cp, rel=5e-4)


def test_mixture_matches_coolprop_mixture_flue_gas():
    name = "Nitrogen[0.75]&Oxygen[0.13]&CarbonDioxide[0.04]&Water[0.08]"
    cp = CP.PropsSI("Hmolar", "T", 1323.0, "P", 1.0e6, name) - CP.PropsSI(
        "Hmolar", "T", 500.0, "P", 1.0e5, name
    )
    mine = mixture_h(FLUE, 1323.0, 1.0e6) - mixture_h(FLUE, 500.0, 1.0e5)
    assert mine == pytest.approx(cp, rel=1e-3)


def test_entropy_of_mixing_at_low_pressure():
    comp = Composition.from_moles({"N2": 0.5, "O2": 0.5})
    p = 10.0
    s_mix = mixture_s(comp, 400.0, p)
    s_parts = 0.5 * species_s("N2", 400.0, p) + 0.5 * species_s("O2", 400.0, p)
    expected = -R_KJ_PER_KMOL_K * (2 * 0.5 * math.log(0.5))
    assert s_mix - s_parts == pytest.approx(expected, rel=1e-4)


def test_enthalpy_additivity_over_composition():
    # The mixture enthalpy is the mole-weighted sum at partial pressures.
    p, T = 8.0e5, 900.0
    direct = mixture_h(FLUE, T, p)
    summed = sum(x * species_h(s, T, x * p) for s, x in zip(SPECIES, FLUE.x) if x > 0)
    assert direct == pytest.approx(summed, abs=1e-9)


@pytest.mark.parametrize("T", [320.0, 650.0, 1100.0, 1323.0, 1700.0])
def test_temperature_inversions_round_trip(T):
    p = 5.0e5
    assert temperature_from_h(FLUE, p, mixture_h(FLUE, T, p)) == pytest.approx(T, abs=1e-8)
    assert temperature_from_s(FLUE, p, mixture_s(FLUE, T, p)) == pytest.approx(T, abs=1e-8)


def test_stream_split_and_adiabatic_merge_close_energy():
    """Split a stream, heat one branch, merge: energy closes below 1e-6 kW."""
    p = 1.0e6
    n_total = 0.40  # kmol/s
    t_in = 700.0
    comp = FLUE
    h_in = mixture_h(comp, t_in, p)
    n_a, n_b = 0.15 * n_total, 0.85 * n_total
    # Branch A is heated to 900 K by an external duty; branch B is unchanged.
    h_a_out = mixture_h(comp, 900.0, p)
    duty = n_a * (h_a_out - h_in)
    # Adiabatic merge back to p.
    h_merge = (n_a * h_a_out + n_b * h_in) / n_total
    t_merge = temperature_from_h(comp, p, h_merge)
    residual = (
        n_total * h_in + duty - n_total * mixture_h(comp, t_merge, p)
    )  # kW, in = out
    assert abs(residual) < ENERGY_TOL_KW
    assert 700.0 < t_merge < 900.0


def test_extended_species_are_data_driven():
    assert SPECIES[:5] == ("N2", "O2", "CO2", "H2O", "CH4")
    assert {"C2H6", "C3H8"} <= set(SPECIES)
    assert ATOMS["C2H6"] == {"C": 2, "H": 6}
    assert ATOMS["C3H8"] == {"C": 3, "H": 8}
    assert H_FORMATION["C2H6"] == -84680.0
    assert H_FORMATION["C3H8"] == -103850.0
