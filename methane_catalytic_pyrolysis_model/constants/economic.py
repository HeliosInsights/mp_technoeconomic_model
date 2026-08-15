"""
Economic Constants

Financial parameters, commodity prices, CAPEX/OPEX multipliers, graphite
allocation values, and validation reference numbers.

Note: Prices are indicative defaults and should be updated from market data
for any specific analysis.
"""

# ============================================================================
# Financial Parameters
# ============================================================================

DISCOUNT_RATE = 0.08        # 8% WACC
PROJECT_LIFETIME_YEARS = 20

# CAPEX multipliers
CAPEX_INSTALLATION_MULTIPLIER = 1.3   # 30% for installation
CAPEX_CONTINGENCY_MULTIPLIER = 1.15   # 15% contingency

# OPEX
OPEX_MAINTENANCE_FRACTION = 0.03      # 3% of CAPEX per year
OPEX_LABOR_USD_PER_YEAR = 5_000_000  # Typical labor cost


# ============================================================================
# Commodity Prices (USD — update from market data)
# ============================================================================

PRICE_NATURAL_GAS_USD_PER_KG = 0.20
PRICE_ELECTRICITY_USD_PER_KWH = 0.08
PRICE_IRON_ORE_USD_PER_TONNE = 175
PRICE_STEEL_USD_PER_TONNE = 800
# Australian BF-BOF levelised cost of steel. Was 450 until 2026-07-29, which is a
# global/US-weighted figure; Transition Asia's country model puts AUSTRALIA at 536.
# The $86/t difference went straight into the reported green premium, so it made
# the pyrolysis route look far less competitive than it is.
# Source: literature_sources.yaml → bfbof_lcos_australia
PRICE_BFBOF_STEEL_USD_PER_TONNE = 536

# Commodity-grade Hazer graphite baseline. Higher-value uses (battery anode,
# TES) are priced separately in the GRAPHITE_VALUE_* constants below. The
# previous value ($10 000/t) conflated battery-grade with commodity pricing.
PRICE_GRAPHITE_USD_PER_TONNE = 500
PRICE_HYDROGEN_USD_PER_KG = 3.00


# ============================================================================
# Graphite Allocation Values
# ============================================================================

GRAPHITE_ALLOCATION_PRIORITY = ['EAF', 'TES', 'market']
GRAPHITE_VALUE_EAF_USD_PER_TONNE   = 500   # $/t — EAF injection-grade (consistent with Scenario Explorer slider default)
GRAPHITE_VALUE_TES_USD_PER_TONNE   = 400   # $/t — TES-grade solid graphite (Antorra market benchmark)
GRAPHITE_VALUE_BATTERY_USD_PER_TONNE = 1500 # $/t — uncoated spherical anode (consistent with Page 1 / Scenario Explorer slider default)
GRAPHITE_VALUE_MARKET_USD_PER_TONNE = 300   # $/t — commodity / concrete additive baseline


# ============================================================================
# Validation Reference Numbers (100,000 tpy steel integrated system)
# ============================================================================

VALIDATION_STEEL_TPY = 100_000
VALIDATION_DRI_TPY = 102_000     # Including 2% losses
VALIDATION_IRON_ORE_TPY = 153_000  # 1.5x DRI mass
VALIDATION_H2_TPY = 6_120
VALIDATION_CH4_TPY = 27_714
VALIDATION_GRAPHITE_TPY = 19_553
VALIDATION_EAF_CARBON_TPY = 2_500
VALIDATION_GRAPHITE_AVAILABLE_TPY = 17_053

# Waste heat availability (100k tpy steel system)
VALIDATION_WASTE_HEAT_HAZER_KW = 5_000
VALIDATION_WASTE_HEAT_DRI_KW = 8_000
VALIDATION_WASTE_HEAT_EAF_KW = 3_000
VALIDATION_WASTE_HEAT_DRI_SOLIDS_KW = 2_000
VALIDATION_WASTE_HEAT_TOTAL_KW = 18_000


# ============================================================================
# CAPEX Scale Economics
# ============================================================================
# Process-plant capital does not scale linearly with capacity. Williams' law
# (the "six-tenths rule"):   C2 = C1 * (S2/S1)^n,  n ~ 0.6-0.7
#
# The per-unit rates in IntegratedSystemConfig are calibrated at the 100 kt/yr
# steel case and already carry a hardcoded "4x small-scale penalty" — which is
# this same idea applied crudely at a single point. Read as a continuous law,
# that 4x implies n = 0.50 between 100 kt and 1.6 Mt. Applying those rates
# LINEARLY at commercial scale therefore keeps a small-scale penalty that should
# have disappeared, and overstated CAPEX at Whyalla scale by roughly 2.4x.
#
# n = 0.65 is corroborated by two independent anchors:
#   * Hazer/KBR process design package — $8,500/t H2 @ 6.1 kt vs $4,600-4,833/t
#     @ 30-50 kt implies n = 0.65-0.71.
#   * Danieli/Liberty Whyalla EAF contract — $600/t @ 100 kt vs $203/t @ 1.6 Mt
#     implies n = 0.61.
# See literature_sources.yaml → capex_scale_exponent.
CAPEX_SCALE_REFERENCE_STEEL_TPY = 100_000.0

# Modular technologies do NOT scale: a 500 MW solar farm is five 100 MW farms,
# and TES is built from repeated identical units. Giving them an exponent below
# 1.0 would invent savings that do not exist — and renewables are the single
# largest CAPEX block, so the error would be large.
CAPEX_SCALE_EXPONENT = {
    "mp_reactor": 0.65,
    "dri":        0.65,
    "eaf":        0.65,
    "tes":        1.00,   # modular
    "renewable":  1.00,   # modular
}


def capex_scale_factor(capacity_tpy: float, exponent: float,
                       reference_tpy: float = CAPEX_SCALE_REFERENCE_STEEL_TPY) -> float:
    """Per-unit CAPEX multiplier relative to the reference scale.

    Returns exactly 1.0 at the reference scale, so the 100 kt base case is
    unchanged by switching scaling on — the correction applies only to
    extrapolation, which is where the error was.
    """
    if exponent == 1.0 or capacity_tpy <= 0 or reference_tpy <= 0:
        return 1.0
    return (capacity_tpy / reference_tpy) ** (exponent - 1.0)
