"""Plant scenarios built on the shared gas-turbine core.

Scenario 1, OCGT: the core with its exhaust released to the atmosphere.
"""

from __future__ import annotations

from dataclasses import dataclass

from pipeline.constants import ENERGY_TOL_KW
from pipeline.gasturbine import GasTurbineInputs, GasTurbineResult, solve_gas_turbine
from pipeline.verification import ClosureReport, closure_report


@dataclass(frozen=True)
class ExergyBalance:
    """Plant exergy balance, kW.

    exergy_in = useful + destruction + loss, with the loss being the exhaust.
    """

    fuel_physical: float
    fuel_chemical: float
    air: float
    useful: float
    destruction: dict[str, float]
    exhaust_physical: float
    exhaust_chemical: float
    destruction_entropy_route: dict[str, float]

    @property
    def exergy_in(self) -> float:
        return self.fuel_physical + self.fuel_chemical + self.air

    @property
    def total_destruction(self) -> float:
        return sum(self.destruction.values())

    @property
    def loss(self) -> float:
        return self.exhaust_physical + self.exhaust_chemical

    @property
    def residual(self) -> float:
        """kW: exergy in minus useful, destruction and loss (balance route)."""
        return self.exergy_in - self.useful - self.total_destruction - self.loss

    @property
    def residual_entropy_route(self) -> float:
        """kW: the same balance with I_k from T0 S_gen."""
        return (
            self.exergy_in
            - self.useful
            - sum(self.destruction_entropy_route.values())
            - self.loss
        )


@dataclass(frozen=True)
class OCGTResult:
    core: GasTurbineResult
    balance: ExergyBalance
    closure: ClosureReport

    @property
    def W_net(self) -> float:
        return self.core.W_net

    @property
    def eta_thermal(self) -> float:
        return self.core.eta_thermal

    @property
    def eta_exergy(self) -> float:
        return self.core.eta_exergy

    @property
    def eta_exergy_total_input(self) -> float:
        return self.core.eta_exergy_total_input


def ocgt(inp: GasTurbineInputs) -> OCGTResult:
    """Scenario 1: open-cycle gas turbine with a physical and chemical exergy balance."""
    core = solve_gas_turbine(inp)
    env = core.env
    fuel = core.streams["fuel_in"]
    exhaust = core.streams["exhaust"]
    balance = ExergyBalance(
        fuel_physical=fuel.ex_ph(env),
        fuel_chemical=fuel.ex_ch(env),
        air=core.exergy_air,
        useful=core.W_net,
        destruction={c.name: c.irreversibility for c in core.components},
        exhaust_physical=exhaust.ex_ph(env),
        exhaust_chemical=exhaust.ex_ch(env),
        destruction_entropy_route={c.name: c.irreversibility_entropy for c in core.components},
    )
    return OCGTResult(core=core, balance=balance, closure=closure_report(core.components))


def component_table(result: OCGTResult) -> list[dict]:
    """One row per component, plus the exhaust loss."""
    fuel_ex = result.balance.fuel_physical + result.balance.fuel_chemical
    rows = []
    for c in result.core.components:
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
            "component": "exhaust loss",
            "exergy_in_kW": result.balance.loss,
            "exergy_out_kW": 0.0,
            "irreversibility_kW": 0.0,
            "share_of_fuel_exergy_percent": 100.0 * result.balance.loss / fuel_ex,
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
