"""Plant scenarios built on the shared gas-turbine core.

Scenario 1, OCGT: the core with its exhaust released to the atmosphere.
Scenario 2, CCGT: the core, a single-pressure HRSG and a steam Rankine cycle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from dataclasses import replace

from scipy.optimize import brentq

from pipeline.absorption import absorption_chiller, entropic_mean_temperature
from pipeline.components import ComponentResult, Stream, power_conversion_loss
from pipeline.errors import InfeasibleCaseError
from pipeline.gasturbine import GasTurbineInputs, GasTurbineResult, solve_gas_turbine
from pipeline.humid import dew_point
from pipeline.iac import inlet_air_cooler
from pipeline.hrsg import HRSGParams, solve_hrsg
from pipeline.rankine import condenser, pump, steam_turbine
from pipeline.steam import WaterStream, saturation_pressure
from pipeline.verification import ClosureReport, closure_report


@dataclass(frozen=True)
class ExergyBalance:
    """Plant exergy balance, kW.

    exergy_in = useful work + useful cooling + destruction + loss.
    """

    fuel_physical: float
    fuel_chemical: float
    air: float
    useful: float  # net electrical work
    destruction: dict[str, float]
    exhaust_physical: float  # stack gas, physical
    exhaust_chemical: float  # stack gas, chemical
    destruction_entropy_route: dict[str, float]
    useful_cooling: float = 0.0  # exergy of cooling delivered to the external load
    other_loss: float = 0.0  # e.g. condensate leaving the plant

    @property
    def exergy_in(self) -> float:
        return self.fuel_physical + self.fuel_chemical + self.air

    @property
    def total_destruction(self) -> float:
        return sum(self.destruction.values())

    @property
    def loss(self) -> float:
        return self.exhaust_physical + self.exhaust_chemical + self.other_loss

    @property
    def residual(self) -> float:
        """kW: exergy in minus useful, destruction and loss (balance route)."""
        return (
            self.exergy_in
            - self.useful
            - self.useful_cooling
            - self.total_destruction
            - self.loss
        )

    @property
    def residual_entropy_route(self) -> float:
        """kW: the same balance with I_k from T0 S_gen."""
        return (
            self.exergy_in
            - self.useful
            - self.useful_cooling
            - sum(self.destruction_entropy_route.values())
            - self.loss
        )


@dataclass(frozen=True)
class PlantResult:
    """Result of any scenario with plant-level bookkeeping."""

    kind: str
    core: GasTurbineResult
    components: tuple[ComponentResult, ...]
    W_net: float  # kW, net electrical output of the whole plant
    Q_cool_useful: float  # kW of cooling delivered to the external load
    fuel_lhv_power: float  # kW
    balance: ExergyBalance
    closure: ClosureReport
    mass_residual: float  # kg/s, plant boundary
    energy_residual: float  # kW, plant boundary
    loss_label: str = "exhaust loss"
    flags: tuple[str, ...] = ()
    extras: dict = field(default_factory=dict)

    @property
    def eta_thermal(self) -> float:
        return self.W_net / self.fuel_lhv_power

    @property
    def energy_utilisation_factor(self) -> float:
        """(electricity + useful cooling + useful heat) over fuel LHV power."""
        return (self.W_net + self.Q_cool_useful + self.extras.get("Q_heat_useful", 0.0)) / self.fuel_lhv_power

    @property
    def eta_exergy(self) -> float:
        """Headline: (net work + useful cooling exergy) over total exergy input."""
        return (self.balance.useful + self.balance.useful_cooling) / self.balance.exergy_in

    @property
    def eta_exergy_fuel_basis(self) -> float:
        b = self.balance
        return (b.useful + b.useful_cooling) / (b.fuel_physical + b.fuel_chemical)


def _sum_heat_loss(components: Iterable[ComponentResult]) -> float:
    return sum(c.heat_loss for c in components)


def make_balance(
    core: GasTurbineResult,
    components: tuple[ComponentResult, ...],
    stack: Stream,
    W_net: float,
    cooling_exergy: float = 0.0,
    other_loss: float = 0.0,
    air: Stream | None = None,
) -> ExergyBalance:
    env = core.env
    fuel = core.streams["fuel_in"]
    air = air if air is not None else core.streams["air_in"]
    return ExergyBalance(
        fuel_physical=fuel.ex_ph(env),
        fuel_chemical=fuel.ex_ch(env),
        air=air.ex(env),
        useful=W_net,
        destruction={c.name: c.irreversibility for c in components},
        exhaust_physical=stack.ex_ph(env),
        exhaust_chemical=stack.ex_ch(env),
        destruction_entropy_route={c.name: c.irreversibility_entropy for c in components},
        useful_cooling=cooling_exergy,
        other_loss=other_loss,
    )


def ocgt(inp: GasTurbineInputs) -> PlantResult:
    """Scenario 1: open-cycle gas turbine with a physical and chemical exergy balance."""
    core = solve_gas_turbine(inp)
    comps = core.components
    balance = make_balance(core, comps, core.streams["exhaust"], core.W_net)
    return PlantResult(
        kind="OCGT",
        core=core,
        components=comps,
        W_net=core.W_net,
        Q_cool_useful=0.0,
        fuel_lhv_power=core.fuel_lhv_power,
        balance=balance,
        closure=closure_report(comps),
        mass_residual=core.mass_residual,
        energy_residual=core.energy_residual,
        loss_label="exhaust loss",
        flags=core.flags,
        extras={"T_exhaust_C": core.streams["exhaust"].T - 273.15},
    )


# --- CCGT -----------------------------------------------------------------


@dataclass(frozen=True)
class SteamCycleParams:
    hrsg: HRSGParams = HRSGParams()
    T_condenser: float = 45.0 + 273.15  # K (supplied)
    eta_steam_turbine: float = 0.80  # supplied
    eta_pump: float = 0.75  # supplied
    eta_mech_gen_steam: float = 0.96  # assumption: same as the gas-turbine value
    eta_pump_motor: float = 0.95  # assumption: same as the fuel-compressor motor


def ccgt(inp: GasTurbineInputs, steam: SteamCycleParams = SteamCycleParams()) -> PlantResult:
    """Scenario 2: CCGT with a single-pressure HRSG and a steam Rankine cycle."""
    core = solve_gas_turbine(inp)
    env = core.env
    exhaust = core.streams["exhaust"]
    p_cond = saturation_pressure(steam.T_condenser)

    unit = WaterStream.from_px("condensate", 1.0, p_cond, 0.0)
    feed_state = pump("probe", unit, steam.hrsg.p_steam, steam.eta_pump, env).outlets[0]
    sol = solve_hrsg(exhaust, feed_state, steam.hrsg, env)
    n_s = sol.steam.n_dot

    condensate = unit.with_flow("condensate", n_s)
    pmp = pump("feed pump", condensate, steam.hrsg.p_steam, steam.eta_pump, env,
               outlet_name="feedwater")
    st = steam_turbine("steam turbine", sol.steam, p_cond, steam.eta_steam_turbine, env,
                       outlet_name="turbine exhaust steam")
    cnd = condenser("condenser", st.outlets[0], env, outlet_name="condensate")
    st_gen = power_conversion_loss("steam turbine generator", st.work_out,
                                   steam.eta_mech_gen_steam, env)
    pump_motor = power_conversion_loss("feed pump motor", pmp.work_in / steam.eta_pump_motor,
                                       steam.eta_pump_motor, env)

    comps = core.components + (sol.component, st, cnd, pmp, st_gen, pump_motor)
    stack = sol.component.outlets[0]
    W_net = core.W_net + st_gen.work_out - pump_motor.work_in

    boundary_in = core.streams["air_in"].H + core.streams["fuel_in"].H
    energy_res = boundary_in - stack.H - W_net - _sum_heat_loss(comps)
    mass_res = core.streams["air_in"].m_dot + core.streams["fuel_in"].m_dot - stack.m_dot
    flags = core.flags + sol.flags
    return PlantResult(
        kind="CCGT",
        core=core,
        components=comps,
        W_net=W_net,
        Q_cool_useful=0.0,
        fuel_lhv_power=core.fuel_lhv_power,
        balance=make_balance(core, comps, stack, W_net),
        closure=closure_report(comps),
        mass_residual=mass_res,
        energy_residual=energy_res,
        loss_label="stack loss",
        flags=flags,
        extras={
            "W_gas_turbine_net_kW": core.W_net,
            "W_steam_turbine_net_kW": st_gen.work_out - pump_motor.work_in,
            "steam_flow_kg_s": sol.steam.m_dot,
            "steam_T_C": sol.steam.T - 273.15,
            "stack_T_C": stack.T - 273.15,
            "T_exhaust_C": exhaust.T - 273.15,
            "pinch_actual_K": sol.pinch_actual,
            "stack_clamped": sol.stack_clamped,
            "steam_turbine_exit_quality": st.outlets[0].quality,
            "hrsg_sections_kW": sol.sections_kW,
        },
    )


# --- CCHP -----------------------------------------------------------------


@dataclass(frozen=True)
class CCHPParams:
    cop: float = 1.15  # supplied, double-effect LiBr-H2O
    T_stack: float = 150.0 + 273.15  # K, supplied
    cop_electric_reference: float = 3.5  # supplied
    T_chilled_supply: float = 7.0 + 273.15  # K, assumption
    T_chilled_return: float = 12.0 + 273.15  # K, assumption
    T_iac_target: float = 15.0 + 273.15  # K, supplied
    T_inlet_min: float = 5.0 + 273.15  # K, icing guard, assumption


def _cchp_at_inlet(
    inp: GasTurbineInputs, T_inlet: float | None, p: CCHPParams
) -> tuple[PlantResult, float]:
    """CCHP with the compressor inlet at T_inlet (None: no IAC). Returns the
    result and the chiller capacity margin in kW (capacity minus coil duty)."""
    env = inp.env
    T_chw = entropic_mean_temperature(p.T_chilled_supply, p.T_chilled_return)
    ambient_comp = inp.air
    if T_inlet is None:
        gt_inp = inp
        n_gt = inp.n_air
        coil = None
        air_amb = Stream("ambient air", ambient_comp, n_gt, inp.T_amb, inp.P_amb)
    else:
        n_gt = inp.n_air * inp.T_amb / T_inlet  # constant inlet volume flow
        coil = inlet_air_cooler("inlet air cooler", n_gt, ambient_comp, inp.T_amb, T_inlet,
                                inp.P_amb, T_chw, env)
        air_amb = coil.component.inlets[0]
        gt_inp = replace(inp, n_air=n_gt, air=coil.air_out.comp, T_inlet=T_inlet)
    core = solve_gas_turbine(gt_inp)
    ch = absorption_chiller("absorption chiller", core.streams["exhaust"], p.T_stack, p.cop,
                            T_chw, env)
    comps = core.components + ((coil.component,) if coil else ()) + (ch.component,)
    q_coil = coil.heat_removed if coil else 0.0
    q_ext = ch.cooling_duty - q_coil
    e_per_kw = env.T0 / T_chw - 1.0
    cooling_exergy = q_ext * e_per_kw
    cond = coil.condensate if coil else None
    cond_ex = cond.ex(env) if cond else 0.0
    stack = ch.stack
    W_net = core.W_net

    boundary_in = air_amb.H + core.streams["fuel_in"].H + max(q_ext, 0.0)
    boundary_out = stack.H + (cond.H if cond else 0.0) + W_net + _sum_heat_loss(comps)
    mass_res = (
        air_amb.m_dot + core.streams["fuel_in"].m_dot - stack.m_dot - (cond.m_dot if cond else 0.0)
    )
    plant = PlantResult(
        kind="CCHP+IAC" if coil else "CCHP",
        core=core,
        components=comps,
        W_net=W_net,
        Q_cool_useful=q_ext,
        fuel_lhv_power=core.fuel_lhv_power,
        balance=make_balance(core, comps, stack, W_net, cooling_exergy, cond_ex, air_amb),
        closure=closure_report(comps),
        mass_residual=mass_res,
        energy_residual=boundary_in - boundary_out,
        loss_label="stack loss",
        flags=core.flags,
        extras={
            "T_exhaust_C": core.streams["exhaust"].T - 273.15,
            "stack_T_C": stack.T - 273.15,
            "driving_heat_kW": ch.driving_heat,
            "cooling_total_kW": ch.cooling_duty,
            "cooling_iac_kW": q_coil,
            "cooling_useful_kW": q_ext,
            "heating_useful_kW": 0.0,
            "Q_heat_useful": 0.0,
            "electric_equivalent_of_cooling_kW": q_ext / p.cop_electric_reference,
            "heat_rejected_kW": ch.heat_rejected,
            "inlet_T_C": (T_inlet if T_inlet is not None else inp.T_amb) - 273.15,
            "gas_turbine_air_flow_kg_s": core.streams["air_in"].m_dot,
            "condensate_kg_s": cond.m_dot if cond else 0.0,
            "iac_latent_kW": coil.latent_kW if coil else 0.0,
            "iac_sensible_kW": coil.sensible_kW if coil else 0.0,
            "dew_point_C": _dew_point_c(inp),
            "W_gas_turbine_net_kW": core.W_net,
        },
    )
    return plant, q_ext


def _dew_point_c(inp: GasTurbineInputs) -> float | None:
    d = dew_point(inp.T_amb, inp.P_amb, _rel_humidity(inp))
    return None if d is None else d - 273.15


def _rel_humidity(inp: GasTurbineInputs) -> float:
    from pipeline.steam import saturation_pressure

    return inp.air.get("H2O") * inp.P_amb / saturation_pressure(inp.T_amb)


def cchp(
    inp: GasTurbineInputs, iac: bool = True, params: CCHPParams = CCHPParams()
) -> PlantResult:
    """Scenario 3: CCHP, exhaust-fired absorption chiller, optional IAC.

    inp.n_air is the air flow the machine takes at the ambient temperature
    without IAC. With IAC the compressor takes the same volume flow at the
    colder inlet, so the molar flow rises in proportion to T_amb / T_inlet.
    If the chiller cannot supply the coil at the target, the inlet temperature
    is raised until coil duty equals chiller capacity.
    """
    if not iac or inp.T_amb <= params.T_iac_target + 1e-9:
        res, _ = _cchp_at_inlet(inp, None, params)
        if iac:
            res = replace(res, flags=res.flags + ("ambient at or below the IAC target; IAC inactive",))
        return res
    if params.T_iac_target < params.T_inlet_min:
        raise InfeasibleCaseError("IAC target is below the icing limit")
    res, margin = _cchp_at_inlet(inp, params.T_iac_target, params)
    if margin >= 0.0:
        return res
    f = lambda T: _cchp_at_inlet(inp, T, params)[1]
    lo, hi = params.T_iac_target, inp.T_amb - 1e-6
    if f(hi) < 0.0:
        raise InfeasibleCaseError("chiller cannot supply any inlet cooling")
    T_in = brentq(f, lo, hi, xtol=1e-9, rtol=1e-14, maxiter=200)
    res, _ = _cchp_at_inlet(inp, T_in, params)
    return replace(res, flags=res.flags + ("IAC limited by chiller capacity; inlet above target",))


# --- tables -----------------------------------------------------------------


def component_table(result: PlantResult) -> list[dict]:
    """One row per component, plus the stack or exhaust loss."""
    b = result.balance
    fuel_ex = b.fuel_physical + b.fuel_chemical
    rows = []
    for c in result.components:
        rows.append(
            {
                "component": c.name,
                "exergy_in_kW": c.exergy_in,
                "exergy_out_kW": c.exergy_out,
                "irreversibility_kW": c.irreversibility,
                "share_of_fuel_exergy_percent": 100.0 * c.irreversibility / fuel_ex,
                "exergetic_efficiency_percent": 100.0 * c.exergetic_efficiency,
            }
        )
    rows.append(
        {
            "component": result.loss_label,
            "exergy_in_kW": b.loss,
            "exergy_out_kW": 0.0,
            "irreversibility_kW": 0.0,
            "share_of_fuel_exergy_percent": 100.0 * b.loss / fuel_ex,
            "exergetic_efficiency_percent": None,
        }
    )
    return rows


def format_component_table(rows: list[dict]) -> str:
    head = f"{'component':<28}{'Ex in':>12}{'Ex out':>12}{'I_k':>12}{'% fuel Ex':>11}{'eta_ex %':>10}"
    lines = [head, "-" * len(head)]
    for r in rows:
        eta = r["exergetic_efficiency_percent"]
        eta_s = "-" if eta is None else f"{eta:.2f}"
        lines.append(
            f"{r['component']:<28}{r['exergy_in_kW']:>12.2f}{r['exergy_out_kW']:>12.2f}"
            f"{r['irreversibility_kW']:>12.2f}{r['share_of_fuel_exergy_percent']:>11.2f}{eta_s:>10}"
        )
    return "\n".join(lines)
