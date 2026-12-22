# Fornax

Fornax is a deterministic thermodynamic, exergy and exergoeconomic simulation engine for 1 MW to 50 MW captive gas-fired power plants, with an interactive web simulator. It is the sister project to Caelum.

It grew out of a revised BEng Chemical Engineering thesis on the 2.4 MW Canaanland Independent Power Plant (dual-fuel gas turbine, Ota, Ogun State, Nigeria) and generalises the method to other plants in the same size class.

## What it models

All three configurations share one gas-turbine core.

1. **OCGT.** Open-cycle gas turbine with physical and chemical (Szargut, 1988) exergy balances and balanced methane combustion, CH4 + 2 O2 -> CO2 + 2 H2O.
2. **CCGT.** Combined cycle with a single-pressure HRSG solved by pinch point (stack at 130 C or above) and a steam Rankine bottoming cycle.
3. **CCHP.** Combined cooling, heating and power with an exhaust-fired double-effect LiBr-H2O absorption chiller and optional compressor inlet air cooling.

Parametric sweeps cover ambient temperature (20 C to 42 C), compressor pressure ratio (6 to 18) and turbine inlet temperature (950 C to 1,200 C). The exergoeconomic module compares pipeline gas (USD/MMBtu) with diesel backup (USD/L) and reports levelised fuel cost, annual spend, retrofit savings, simple payback bands and CO2 intensity.

## Repository layout

| Path | Contents |
|---|---|
| `pipeline/` | Python 3.12 engine, data files and the pytest and Hypothesis suite |
| `artifacts/` | Deterministic engine output: JSON, CSV, 300 DPI PNG and SHA-256 checksums |
| `web/` | Next.js (App Router, TypeScript, Tailwind CSS, Recharts) static simulator, tested with Vitest |
| `docs/` | Methodology and calibration notes |
| `scripts/` | Repository checks and the artefact sync script |

## Quick start

Engine:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock
.venv/bin/pytest pipeline
.venv/bin/python -m pipeline.run          # about 3 minutes, writes artifacts/
.venv/bin/python -m pipeline.verify_determinism
python3 scripts/sync_artifacts.py          # copy artefacts into web/public/data
```

Web app:

```sh
cd web
npm install
npm test -- --run
npm run build        # static export in web/out
npm run dev          # local development server
```

## Reproducibility

Two consecutive pipeline runs produce byte-identical artefacts, including the PNG figures and the surrogate grid. The pinned `requirements.lock` fixes the library versions that guarantee this. Every artefact has a SHA-256 digest in `artifacts/checksums.json`, and the Methodology page recomputes each digest in the browser.

## Verification

The pytest and Hypothesis suite enforces, for every component of every scenario at every sweep point:

- mass closure below 1e-9 kg/s,
- First-Law energy closure below 1e-6 kW,
- irreversibility I_k of zero or more, computed by exergy balance and again as T0 times entropy generation, with the two routes required to agree.

The browser model interpolates a precomputed grid of engine results. Its maximum relative error against the engine is measured on independent points and displayed with the results.

## Data provenance

No number is invented. Calibration inputs, Szargut exergies, fuel prices, CAPEX bands and emission factors are listed with their sources or labelled as parametric reference assumptions in `pipeline/data/`. The thesis corrections are in `pipeline/data/errata.json`.

## Deployment

Deploy `web/` on Vercel as a static site. `web/vercel.json` sets `cleanUrls`, so `/simulator`, `/roi` and `/methodology` resolve without the `.html` suffix.

## Licence

MIT. See `LICENSE`.
