"""Gas-turbine closure with multi-species fuels (CH4, C2H6, C3H8, CO2, N2)."""
from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from pipeline.calibration import canaanland_inputs
from pipeline.constants import ENERGY_TOL_KW, IRREV_FLOOR_KW, MASS_TOL_KG_S
from pipeline.exergy import species_reference_defect
from pipeline.fluids import SPECIES, Composition
from pipeline.gasturbine import air_flow_for_net_power
from pipeline.scenarios import ocgt

MIXES = [
    {"CH4": 1.0},
    {"CH4": 0.9, "C2H6": 0.1},
    {"CH4": 0.85, "C2H6": 0.07, "C3H8": 0.03, "CO2": 0.02, "N2": 0.03},
    {"CH4": 0.6, "CO2": 0.2, "N2": 0.2},
    {"C2H6": 1.0},
    {"C3H8": 1.0},
]


def _run(mix):
    inp = replace(canaanland_inputs(), fuel=Composition.from_moles(mix))
    inp = replace(inp, n_air=air_flow_for_net_power(inp, 2400.0))
    return inp, ocgt(inp)


@pytest.mark.parametrize("mix", MIXES)
def test_mass_energy_and_second_law_close(mix):
    _, r = _run(mix)
    assert abs(r.mass_residual) < MASS_TOL_KG_S
    assert abs(r.energy_residual) < ENERGY_TOL_KW
    assert r.closure.max_mass_residual < MASS_TOL_KG_S
    assert r.closure.max_energy_residual < ENERGY_TOL_KW
    assert r.closure.min_irreversibility >= -IRREV_FLOOR_KW
    assert r.closure.min_irreversibility_entropy >= -IRREV_FLOOR_KW


@pytest.mark.parametrize("mix", MIXES)
def test_combustor_route_difference_equals_reference_defect(mix):
    """The two irreversibility routes differ only by the Szargut reference defect."""
    inp, r = _run(mix)
    comb = r.core.component("combustor")
    n_f = r.core.streams["fuel_in"].n_dot
    predicted = n_f * sum(
        x * species_reference_defect(s, inp.env) for s, x in zip(SPECIES, inp.fuel.x)
    )
    assert comb.route_difference == pytest.approx(-predicted, abs=ENERGY_TOL_KW)


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    c2=st.floats(0.0, 0.2),
    c3=st.floats(0.0, 0.1),
    co2=st.floats(0.0, 0.1),
    n2=st.floats(0.0, 0.1),
)
def test_hypothesis_mixtures_close(c2, c3, co2, n2):
    # CoolProp cannot evaluate vanishing partial pressures (below about 1e-75
    # of total). Fractions below the humid-air floor of 1e-9 are taken as zero.
    c2, c3, co2, n2 = (0.0 if v < 1e-9 else v for v in (c2, c3, co2, n2))
    ch4 = 1.0 - c2 - c3 - co2 - n2
    _, r = _run({"CH4": ch4, "C2H6": c2, "C3H8": c3, "CO2": co2, "N2": n2})
    assert abs(r.mass_residual) < MASS_TOL_KG_S
    assert abs(r.energy_residual) < ENERGY_TOL_KW
    assert r.closure.min_irreversibility >= -IRREV_FLOOR_KW
