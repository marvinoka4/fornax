# Methodology

This note describes how Fornax produces its numbers. Values are in the files named below and are not repeated here.

## Properties and reference state

- Pure-fluid properties come from CoolProp using Helmholtz equations of state, with IAPWS-95 for water and steam.
- A gas mixture is evaluated species by species at its partial pressure and mole-fraction weighted, so the mixing entropy appears automatically. Over the temperature range used here this agrees with CoolProp's own mixture model to within about 0.1 % on enthalpy.
- Every species shares one reference: enthalpy starts from the NIST formation enthalpy at 298.15 K and entropy from the NIST standard entropy at 1 bar. Reacting and non-reacting streams therefore sit on one energy scale. Water streams (liquid and steam) use the same scale, so condensate can move between a gas stream and a water stream.
- Molar masses come from IUPAC conventional atomic weights, so the stoichiometric mass balance is exact.
- Species, enthalpies and entropies: `pipeline/data/species.json`. Szargut exergies: `pipeline/data/szargut_1988.json`.

## Heating value and fuel basis

The methane lower heating value is the supplied value in `species.json`. The formation enthalpy of methane is derived from it, and agrees with the NIST value to within 0.003 kJ/mol. Gas prices are applied on an LHV basis. The NIST higher heating value of methane, 55,500 kJ/kg, is quoted for reference only. A price quoted per MMBtu on an HHV basis would give a higher cost per unit of LHV energy.

## Exergy

Stream exergy is physical plus chemical. Physical exergy is measured from a dead state at the ambient temperature and pressure of each case. Chemical exergy uses the Szargut (1988) standard values as supplied plus the exergy of mixing, evaluated with the same property model.

Szargut values refer to 298.15 K and the Szargut model atmosphere. The dead state here is the ambient temperature with 79/21 dry air, or moist air in the humid cases. The mismatch is small (see the combustor route difference in `artifacts/verification.json`) and is accepted and reported, not corrected.

Irreversibility is computed by two routes, the exergy balance and T0 times entropy generation. Outside the combustor they agree to floating-point precision. In the combustor they differ by the reference-environment mismatch, which is bounded by a documented tolerance.

## Gas turbine core

- Stations: compressor inlet, compressor outlet, turbine inlet, turbine outlet. Fuel is compressed before the combustor.
- Net electrical output is (turbine work minus air compressor work) times the mechanical and generator efficiency, minus fuel compressor work divided by its motor efficiency.
- The combustor fuel flow is solved so the outlet reaches the set turbine inlet temperature. The 2 % combustion loss leaves to the environment at T0 and carries no exergy.
- Ambient derating assumes constant inlet volume flow. Load factor is reached by lowering turbine inlet temperature at constant air flow and pressure ratio.
- Inputs and sources: `pipeline/data/calibration_canaanland.json`. Results against the thesis targets: `docs/calibration.md`.

## CCGT

The HRSG has superheater, evaporator and economiser sections. The steam flow is the root of the pinch condition at the evaporator outlet. If the resulting stack temperature falls below the minimum, the steam flow is reduced until the stack sits at the minimum and the case is flagged. The condenser rejects heat at T0, so its full exergy decrease counts as destruction.

## CCHP and inlet air cooling

The chiller is a fixed-COP black box driven by the exhaust heat released down to the stack temperature. Inlet air cooling cools humid air at constant pressure to a target temperature. When the target is below the dew point, water condenses, the latent load is included and the condensate must be drained. With a fixed inlet volume flow, colder air raises the molar flow in proportion to the temperature ratio. If the chiller cannot supply the coil, the inlet temperature rises until coil duty equals capacity.

## Exergoeconomics

- Levelised fuel cost is heat rate times the blended fuel cost per GJ, with diesel operating hours as a share of the year at the same output and efficiency as gas.
- Retrofit savings compare the fuel cost of producing the retrofit's equivalent output in the OCGT baseline with the retrofit's actual fuel spend.
- Useful cooling is valued as displaced electricity: cooling duty times the cooling utilisation, divided by the reference electric chiller COP, priced at the baseline levelised fuel cost. No electricity tariff is assumed. The default cooling utilisation reflects campus or estate load diversity, and 100 % is full continuous chiller demand.
- Simple payback is CAPEX over annual savings. The best case uses the lowest CAPEX with the highest prices in the sensitivity range, the worst case the highest CAPEX with the lowest prices, and the base case the CAPEX midpoint. Savings below one USD a year count as no payback.
- Inlet air cooling coil CAPEX is not included in the CCHP + IAC band because no value was supplied.
- Reference values: `pipeline/data/economics_reference.json`. They are parametric reference assumptions, not measured facts.

## Browser model

The browser cannot run CoolProp. The engine therefore exports a rectilinear grid of results over ambient temperature, pressure ratio, turbine inlet temperature and load factor. The app interpolates it multilinearly. Axes are refined until the maximum relative error for net power and both efficiencies, measured at random points that are not grid nodes, is at most 0.5 %. The economics are an exact port of the Python formulae and are tested against engine-exported test vectors.

## Determinism

Artefacts use sorted keys, fixed significant digits, no timestamps and fixed figure metadata. `pipeline/verify_determinism.py` runs the pipeline twice in separate processes and compares every byte. PNG output depends on library versions, so `requirements.lock` pins them.
