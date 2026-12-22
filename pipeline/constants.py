"""Physical constants, tolerances and default dead state.

Internal units: kmol, kg, kJ, kW, K, Pa. A molar enthalpy in kJ/kmol equals
the CoolProp value in J/mol, so no conversion is applied at that boundary.
"""

# Universal gas constant, kJ/(kmol K). CODATA 2018 exact value.
R_KJ_PER_KMOL_K = 8.31446261815324

# Standard state used by the species data: 298.15 K, 1 bar.
T_STD_K = 298.15
P_STD_PA = 1.0e5

# Low pressure at which CoolProp evaluates the ideal-gas limit, Pa.
P_IDEAL_LIMIT_PA = 1.0

# Default dead state (owner-supplied, revised thesis Table 5).
T0_DEFAULT_K = 303.15
P0_DEFAULT_PA = 101325.0

# Verification tolerances (requirements 9.1 to 9.3).
MASS_TOL_KG_S = 1.0e-9
ENERGY_TOL_KW = 1.0e-6
# Floating-point noise floor for irreversibility: I_k >= -IRREV_FLOOR_KW.
IRREV_FLOOR_KW = 1.0e-6

# Temperature search bracket for property inversions, K.
T_SEARCH_MIN_K = 275.0
T_SEARCH_MAX_K = 2000.0

# Allowed difference between the two irreversibility routes in a reacting
# component, as a fraction of the exergy supplied to it. It covers the
# Szargut reference-environment defect, which is at most 1.2e-4 of the CH4
# chemical exergy for dead-state temperatures from 20 C to 42 C.
REACTING_ROUTE_TOL_FRACTION = 2.0e-4

# Agreement band, in percentage points, within which a calibration target is
# reported as engine-verified. Deviations are always reported in full.
CALIBRATION_TOL_PERCENT_POINTS = 0.01
