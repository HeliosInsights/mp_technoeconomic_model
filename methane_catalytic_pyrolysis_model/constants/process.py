"""
Process Constants

Operating conditions, stoichiometry, and design parameters for Hazer, DRI, EAF,
TES battery, heat recovery, catalyst, and separation processes.
"""

from methane_catalytic_pyrolysis_model.constants.physical import (
    MW_C, MW_CH4, MW_H2, MW_FE2O3, MW_FE,
)

# ============================================================================
# Hazer Process Constants
# ============================================================================

# Stoichiometry (CH4 -> C + 2H2). Derived from molecular weights so they
# stay consistent with physical.py; never hardcode ratios elsewhere.
MP_C_PER_CH4 = MW_C / MW_CH4           # 0.7487 kg_C / kg_CH4
MP_H2_PER_CH4 = (2 * MW_H2) / MW_CH4   # 0.2513 kg_H2 / kg_CH4

# Per-kg-H2 mass ratios. These are the authoritative values for plant-level
# mass balance. Legacy modules had 3.8 and 2.9 hardcoded (BUG-6); those were
# rounded approximations of the same stoichiometry.
MP_CH4_PER_KG_H2 = MW_CH4 / (2 * MW_H2)  # 3.978 kg_CH4 / kg_H2
MP_C_PER_KG_H2 = MW_C / (2 * MW_H2)      # 2.978 kg_C / kg_H2

# Operating conditions
MP_T_MIN_C = 600
MP_T_OPT_C = 850
MP_T_MAX_C = 1000

MP_P_MIN_BAR = 1
MP_P_OPT_BAR = 5
MP_P_MAX_BAR = 12

# Typical conversion
MP_CONVERSION_FBR = 0.58    # 58% for single FBR
MP_CONVERSION_CCMPR = 0.88  # 88% for CC-MPR

# Carbon quality
MP_GRAPHITE_PURITY_MIN = 0.89  # 89 wt%
MP_GRAPHITE_PURITY_TYP = 0.90  # 90 wt%


# ============================================================================
# DRI Process Constants
# ============================================================================

# Stoichiometry (Fe2O3 + 3H2 → 2Fe + 3H2O)
DRI_H2_PER_FE2O3 = (3 * MW_H2) / MW_FE2O3  # 0.038 kg_H2/kg_Fe2O3
DRI_H2_PER_TONNE_DRI = 60  # kg_H2 per tonne DRI (typical) - ** NEED TO UPDATE BASED ON ACTUAL MASS BALANCE **

# Operating conditions
DRI_T_MIN_C = 700
DRI_T_OPT_C = 900
DRI_T_MAX_C = 1000

DRI_P_MIN_BAR = 2
DRI_P_OPT_BAR = 3
DRI_P_MAX_BAR = 5

# Residence time
DRI_RESIDENCE_TIME_MIN_HR = 4
DRI_RESIDENCE_TIME_TYP_HR = 6
DRI_RESIDENCE_TIME_MAX_HR = 8

# Metallization
DRI_METALLIZATION_MIN = 0.90  # 90%
DRI_METALLIZATION_TYP = 0.93  # 93%
DRI_METALLIZATION_MAX = 0.95  # 95%

# Iron content
DRI_FE_CONTENT_TYP = 0.92  # 92 wt%

# Heat of reaction
# Fe₂O₃ + 3H₂ → 2Fe + 3H₂O  ΔH°₂₉₈ = +98.8 kJ/mol (endothermic)
# ΔHf°: Fe₂O₃ = -824.2 kJ/mol, H₂O(g) = -241.8 kJ/mol, Fe = H₂ = 0
# ΔH = 3×(-241.8) − (-824.2) = -725.4 + 824.2 = +98.8 kJ/mol → +100 kJ/mol rounded
DRI_DELTA_H = +100e3  # J/mol Fe2O3 (endothermic — reaction absorbs heat)


# ============================================================================
# EAF Process Constants
# ============================================================================

# Carbon injection
EAF_CARBON_PER_TONNE_STEEL = 25  # kg carbon per tonne steel

# Operating conditions
EAF_T_MIN_C = 1500
EAF_T_OPT_C = 1650
EAF_T_MAX_C = 1800

EAF_P_BAR = 1  # Atmospheric pressure

# Energy consumption - ** NEED TO VALIDATE **
EAF_ENERGY_KWH_PER_TONNE_MIN = 350
EAF_ENERGY_KWH_PER_TONNE_TYP = 450
EAF_ENERGY_KWH_PER_TONNE_MAX = 550

# Batch time
EAF_TAP_TO_TAP_MIN_MIN = 30
EAF_TAP_TO_TAP_TYP_MIN = 45
EAF_TAP_TO_TAP_MAX_MIN = 60

# Steel losses
EAF_STEEL_LOSS = 0.02  # 2% losses from DRI to steel


# ============================================================================
# TES Battery Constants (Antora-style)
# ============================================================================

# Energy density
TES_ENERGY_DENSITY_KWH_PER_KG = 1.0    # kWh/kg graphite
TES_ENERGY_DENSITY_MWH_PER_TONNE = 1.0  # MWh/tonne graphite

# Efficiency — DISCHARGE side
TES_EFFICIENCY_HEAT = 0.90          # 90% heat output
TES_EFFICIENCY_ELECTRICITY = 0.35   # 35% electricity via TPV
TES_ROUND_TRIP_EFFICIENCY = 0.60    # 60% overall

# Efficiency — CHARGE side.
# Resistive elements heat the graphite directly, so there is no Carnot penalty
# on the way IN: 1 MWh_e delivered to the heaters is 1 MWh_th stored. This is
# the only charge-side value in the repo with a stated basis — the sizing LP
# carries the same number as `ETA_TES_CHARGE` (optimization/re_sizing.py).
#
# Do NOT reuse TES_EFFICIENCY_HEAT here. It is discharge-side, and applying it
# to charging would inflate the charging load by 11%. `energy/tes_battery.py`
# applies sqrt(TES_ROUND_TRIP_EFFICIENCY) = 0.775 on charge, but that module is
# a separate standalone model and is not on the integrated path.
TES_EFFICIENCY_CHARGE = 1.00

# Operating temperature
TES_T_MAX_C = 2000  # °C

# TES_T_CHARGE_MIN_C is defined with the heat-exchange constants below, once
# HX_DELTA_T_MIN_C exists.

# Lifetime
TES_LIFETIME_YEARS = 20
TES_CYCLES_MAX = 10000

# SOC limits
TES_SOC_MIN = 0.10  # 10% minimum
TES_SOC_MAX = 1.00  # 100% maximum

# Cost
TES_COST_USD_PER_KWH = 30  # $/kWh capacity


# ============================================================================
# Heat Recovery Constants
# ============================================================================

HX_EFFICIENCY_TYP = 0.80   # 80%
HX_EFFICIENCY_HIGH = 0.90  # 90% (best case)
HX_DELTA_T_MIN_C = 20      # °C (minimum approach temperature for pinch analysis)

# Minimum source temperature that can usefully charge the TES.
# The store's job is to deliver the methane-pyrolysis endotherm, so a heat source
# must be hotter than the reactor's top operating temperature plus the exchanger
# approach. Surplus process heat BELOW this line cannot charge it — you cannot
# heat a store with gas cooler than the duty it has to serve. Of the recoverable
# streams only the EAF off-gas (1650 °C) has a segment above it; DRI top-gas
# tops out at 450 °C and is ineligible entirely.
TES_T_CHARGE_MIN_C = MP_T_MAX_C + HX_DELTA_T_MIN_C  # 1020 °C

# Heat transfer coefficients (W/m²·K)
HX_U_GAS_GAS = 75
HX_U_GAS_LIQUID = 200
HX_U_LIQUID_LIQUID = 350


# ============================================================================
# Catalyst Properties
# ============================================================================

# Carbon loading limits
CATALYST_MAX_CARBON_LOADING = 75.0  # mol_C/kg_cat (from patent)
CATALYST_CARBON_YIELD = 9.0         # g_C/g_Fe (typical)

# Catalyst types composition (wt%)
CATALYST_HEMATITE_PURITY = 0.99
CATALYST_MAGNETITE_PURITY = 0.95
CATALYST_GOETHITE_PURITY = 0.88

# Particle properties
CATALYST_PARTICLE_SIZE_MIN_MM = 0.5
CATALYST_PARTICLE_SIZE_TYP_MM = 1.0
CATALYST_PARTICLE_SIZE_MAX_MM = 5.0

CATALYST_POROSITY_TYP = 0.40
CATALYST_SURFACE_AREA_TYP = 10.0  # m²/g


# ============================================================================
# Separation Efficiencies
# ============================================================================

PSA_H2_RECOVERY = 0.85           # 85%
PSA_H2_PURITY = 0.999            # 99.9%
GRAPHITE_SEPARATION_EFFICIENCY = 0.95  # 95%
IRON_BENEFICIATION_FACTOR = 6.9  # Upgrade from 12.9% to 88.8% Fe


# ============================================================================
# Iron Ore Feedstock Types
# ============================================================================
# The DRI shaft reduces an iron oxide with H2, one mol H2 per mol of lattice
# oxygen. The oxygen-to-iron ratio is therefore the parameter that sets hydrogen
# demand — and it differs materially between ores:
#
#   hematite   Fe2O3 + 3H2 -> 2Fe + 3H2O    O:Fe = 1.500
#   magnetite  Fe3O4 + 4H2 -> 3Fe + 4H2O    O:Fe = 1.333   <- 11.1% less H2
#   wustite    FeO   +  H2 ->  Fe +  H2O    O:Fe = 1.000
#
# This matters for Whyalla specifically: the Middleback Ranges deposits are
# MAGNETITE, while the model defaulted to hematite (seaborne DR pellet) and had
# the stoichiometry hardcoded. `ore_type` existed as a config field but was never
# read — it was copied into a reporting dict and nothing else.
#
# Reduction enthalpies are computed from standard enthalpies of formation at
# 298 K with H2O as vapour:
#   Hf(Fe2O3) = -824.2, Hf(Fe3O4) = -1118.4, Hf(FeO) = -272.0,
#   Hf(H2O,g) = -241.8 kJ/mol
# giving +98.8, +151.2 and +30.2 kJ/mol of oxide respectively. Hematite is held
# at DRI_DELTA_H (100.0) rather than 98.8 so the pre-existing base case is
# reproduced exactly; the 1.2% difference is literature rounding.
IRON_ORE_TYPES = {
    'hematite': {
        'formula':    'Fe2O3',
        'label':      'Hematite (Fe₂O₃)',
        'fe_per_formula': 2,
        'o_per_formula':  3,
        'mw':         159.69,
        'delta_h_j_per_mol_oxide': DRI_DELTA_H,      # 100.0 kJ/mol — see note above
        'note':       'Seaborne DR-grade pellet feed. Model default.',
    },
    'magnetite': {
        'formula':    'Fe3O4',
        'label':      'Magnetite (Fe₃O₄)',
        'fe_per_formula': 3,
        'o_per_formula':  4,
        'mw':         231.53,
        'delta_h_j_per_mol_oxide': 151.2e3,
        'note':       'Middleback Ranges / Whyalla feed. 11.1% less H₂ per t Fe.',
    },
    'wustite': {
        'formula':    'FeO',
        'label':      'Wüstite (FeO) — pre-reduced',
        'fe_per_formula': 1,
        'o_per_formula':  1,
        'mw':         71.844,
        'delta_h_j_per_mol_oxide': 30.2e3,
        'note':       'Partially pre-reduced feed. Lowest H₂ demand.',
    },
    'goethite': {
        'formula':    'FeO(OH)',
        'label':      'Goethite (FeO·OH) — calcines to hematite',
        'fe_per_formula': 2,      # modelled AFTER calcination: 2FeO(OH) -> Fe2O3 + H2O
        'o_per_formula':  3,
        'mw':         159.69,
        'delta_h_j_per_mol_oxide': DRI_DELTA_H,
        'note':       ('Common in Pilbara ores. Dehydrates above ~300 °C to hematite, '
                       'so reduction stoichiometry is identical; the ~10% loss on '
                       'ignition should be reflected in the Fe grade you set. '
                       'Calcination heat is NOT modelled.'),
    },
}

DEFAULT_IRON_ORE_TYPE = 'hematite'


def max_fe_fraction(ore_type: str) -> float:
    """Theoretical maximum Fe mass fraction for a pure oxide — the hard ceiling
    on `ore_grade`.

        hematite  Fe2O3  69.94%
        magnetite Fe3O4  72.36%
        wustite   FeO    77.73%

    A grade above this is not a low-gangue ore, it is impossible: the oxide mass
    needed to carry that much Fe would exceed the ore mass, and the model would
    report NEGATIVE gangue. Worth enforcing rather than trusting the caller —
    the DRI page's grade slider ran to 70%, which is above the hematite ceiling.
    """
    ore = IRON_ORE_TYPES[str(ore_type).strip().lower()]
    return ore['fe_per_formula'] * MW_FE / ore['mw']
