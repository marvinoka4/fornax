"""Deterministic 300 DPI figures. Agg backend, fixed size, no metadata."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BG = "#070b16"
CARD = "#0d1424"
ACCENT = "#6fb4ff"
TEXT = "#d7e3f5"
GRID = "#24324f"
SERIES = {
    "OCGT": "#8aa0c4",
    "CCGT": "#6fb4ff",
    "CCHP": "#7fd3b0",
    "CCHP+IAC": "#f2c879",
}
DPI = 300
FIGSIZE = (8.0, 4.8)


def _style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": BG,
            "axes.facecolor": CARD,
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": GRID,
            "grid.linewidth": 0.6,
            "xtick.color": TEXT,
            "ytick.color": TEXT,
            "text.color": TEXT,
            "legend.facecolor": CARD,
            "legend.edgecolor": GRID,
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "axes.unicode_minus": False,
        }
    )


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, format="png", metadata={"Software": None}, facecolor=BG)
    plt.close(fig)


def sweep_figure(rows: list[dict], variable: str, xlabel: str, path: Path) -> None:
    _style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.0, 4.4))
    for kind, colour in SERIES.items():
        pts = [r for r in rows if r["scenario"] == kind and r["feasible"]]
        x = [r["value"] for r in pts]
        # OCGT and CCHP without IAC have identical electrical output, so OCGT is
        # drawn dashed on top of CCHP.
        style = {"linestyle": (0, (4, 3)), "zorder": 3} if kind == "OCGT" else {"zorder": 2}
        ax1.plot(x, [r["W_net_kW"] for r in pts], color=colour, label=kind, linewidth=1.8, **style)
        ax2.plot(x, [r["eta_thermal_percent"] for r in pts], color=colour, label=kind, linewidth=1.8, **style)
    ax1.set_xlabel(xlabel)
    ax1.set_ylabel("Net electrical output (kW)")
    ax2.set_xlabel(xlabel)
    ax2.set_ylabel("Net thermal efficiency, LHV (%)")
    ax1.legend()
    fig.tight_layout()
    _save(fig, path)


def exergy_figure(cases: dict[str, dict], path: Path) -> None:
    """Stacked shares of total exergy input per scenario."""
    _style()
    fig, ax = plt.subplots(figsize=FIGSIZE)
    names = list(cases)
    keys = ["useful", "destruction", "loss"]
    labels = {"useful": "Useful work and cooling", "destruction": "Destroyed", "loss": "Lost to surroundings"}
    colours = {"useful": ACCENT, "destruction": "#c97b84", "loss": "#8aa0c4"}
    bottom = [0.0] * len(names)
    for k in keys:
        vals = [100.0 * cases[n]["shares"][k] for n in names]
        ax.bar(names, vals, bottom=bottom, color=colours[k], label=labels[k], width=0.55)
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_ylabel("Share of total exergy input (%)")
    ax.legend(loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    _save(fig, path)


def payback_figure(retrofits: dict[str, dict], path: Path) -> None:
    _style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.0, 4.4))
    names = list(retrofits)
    savings = [retrofits[n]["annual_savings_usd"] / 1.0e3 for n in names]
    ax1.bar(names, savings, color=ACCENT, width=0.5)
    ax1.set_ylabel("Annual fuel savings (thousand USD)")
    for i, n in enumerate(names):
        r = retrofits[n]
        vals = [r["payback_years_best"], r["payback_years_base"], r["payback_years_worst"]]
        if any(v is None for v in vals):
            continue
        ax2.plot([i, i], [vals[0], vals[2]], color=GRID, linewidth=6, solid_capstyle="butt")
        ax2.plot([i], [vals[1]], marker="o", color=ACCENT)
    ax2.set_xticks(range(len(names)))
    ax2.set_xticklabels(names)
    ax2.set_ylabel("Simple payback (years)")
    fig.tight_layout()
    _save(fig, path)
