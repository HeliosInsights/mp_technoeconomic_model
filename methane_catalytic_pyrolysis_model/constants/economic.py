"""
Economic Constants

Financial parameters, commodity prices, CAPEX/OPEX multipliers, graphite
allocation values, and validation reference numbers.

Note: Prices are indicative defaults and should be updated from market data
for any specific analysis.
"""

# ============================================================================
# Model Currency
# ============================================================================
# Every monetary input and output in the model is in Australian dollars.
# The `_usd_` / `_USD_` in identifiers (e.g. `ng_price_usd_per_gj`,
# `LCOP_steel_usd_per_t`) is legacy naming kept because result keys are an
# interface; read it as "currency units", i.e. AUD.
#
# Several defaults were sourced in USD and have NOT yet been converted (seaborne
# iron ore, graphite market benchmarks, international CAPEX literature, the
# BF-BOF benchmark) — see docs/CLAUDE_CONTEXT.md. A forex layer for display in
# USD, EUR, GBP and JPY is planned; it should convert from this base currency.
MODEL_CURRENCY = "AUD"

# Placeholder exchange rate for converting USD-sourced inputs, until the forex
# layer exists. 0.66 is the rate already used for the pyrolysis CAPEX entry in
# literature_sources.yaml; replace both together.
USD_PER_AUD = 0.66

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
# Commodity Prices (model currency, AUD — update from market data)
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

# BF-BOF CO2 intensity, kg CO2 per tonne of crude steel. worldsteel
# Sustainability Indicators 2026 (2025 data), CO2 emissions intensity by route,
# p. 5: BF-BOF 2.38 (2024 2.34, 2023 2.33). Boundary: worldsteel CO2 data
# collection methodology — Scope 1, Scope 2 and SOME Scope 3 (upstream emissions
# of purchased fuels, alloys and lime), net of credits for exported process
# gases and generated electricity. Compared against the model's CRADLE-TO-GATE
# figure (Scope 1+2 + ore pelletising), the closest boundary the model has;
# upstream natural gas is still missing on the model side. The broader GHG
# indicator (adds CH4, N2O, upstream mining) is 2.65 t CO2e/t — use it only once
# the model books upstream gas and methane leakage.
# Replaced a flat, unsourced 1.8 t/t on 2026-12-21.
# Source: literature_sources.yaml → bfbof_co2_intensity
BFBOF_CO2_KG_PER_T_STEEL = 2380.0

# Conventional DRI-EAF CO2 intensity, kg CO2 per tonne of crude steel. Same
# worldsteel report, table and boundary as BF-BOF above: DRI-EAF 1.47 (2025;
# 2024 1.47, 2023 1.43); GHG indicator 1.67 t CO2e/t. The route the model's
# hydrogen most directly displaces. The report does not say whether coal-based
# DRI is in the average; the model's own blocks rebuilt as a gas-reforming DRI
# plant give ~0.8-1.2 t/t, so 1.47 may flatter the model slightly against a
# gas-only benchmark. See docs/research/DRI_EAF_BENCHMARK_COMPARISON.md.
# Source: literature_sources.yaml → dri_eaf_co2_intensity
DRI_EAF_CO2_KG_PER_T_STEEL = 1470.0

# Commodity-grade graphite baseline. Higher-value uses (battery anode,
# TES) are priced separately in the GRAPHITE_VALUE_* constants below. The
# previous value ($10 000/t) conflated battery-grade with commodity pricing.
PRICE_GRAPHITE_USD_PER_TONNE = 500
PRICE_HYDROGEN_USD_PER_KG = 3.00


# Steel-side operating costs not covered by energy, feedstock or fixed O&M
# (electrodes, refractories, lime/fluxes, oxygen, alloys; plant labour).
# Source: Bhaskar et al. (2022), J. Clean. Prod. 350, 131339 — Table 3 p. 6
# ("DRI OPEX" 12 and "EAF OPEX" 33 $/tls, citing Cavaliere 2019) and §2.3
# (labour 20 $/tls, citing Towler 2013). USD as published; the config converts.
# Labour covers the steel plant only — pyrolysis-plant labour is not included.
DRI_OPEX_USD_PER_TLS = 12.0
EAF_OPEX_USD_PER_TLS = 33.0
LABOUR_USD_PER_TLS = 20.0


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
# Process-plant capital does not scale linearly with capacity. To compensate for this
# , the facility capaex is adjusted according to Williams' law (the "six-tenths rule"):   C2 = C1 * (S2/S1)^n,  n ~ 0.6-0.7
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

# Modular technologies scale, but far more weakly than process plant. A 500 MW
# solar farm is essentially five 100 MW farms: module and turbine cost per watt
# is set by the factory, not the site, so the six-tenths rule does not apply.
# What does compound with size is the shared scope — civil works, roads, the
# substation and grid connection, EPC mobilisation, and soft costs are spread
# over more megawatts. TES is the same shape: repeated identical graphite blocks
# with some shared containment, controls and heat-extraction infrastructure.
#
# n = 0.90 prices that shared-scope benefit without claiming the volumetric
# economies that only single large vessels enjoy. Over the 16x span from the
# 100 kt reference to 1.6 Mt it yields 16^-0.10 = 0.758, i.e. $/MW falls 24%
# ($1.50M -> $1.14M) and LCOP falls ~$39/t. Compare n = 0.65 process plant,
# which over the same span gives 16^-0.35 = 0.38.
#
# Set 2026-08-15, revised up from 1.00 (pure linear). The earlier value assumed
# NO scale benefit at all, which understates the shared-scope effect; 0.85 was
# briefly used and claimed ~34% off $/MW, more than published utility-scale cost
# curves support above ~50-100 MW. Renewables are the single largest CAPEX block,
# so this exponent moves LCOP more than any other scaling assumption — see
# docs/scope/SCOPE_capex_scale_exponent.md before changing it again.
CAPEX_SCALE_EXPONENT = {
    "mp_reactor": 0.65,
    "dri":        0.65,
    "eaf":        0.65,
    "tes":        0.90,   # modular — shared containment/controls only
    "renewable":  0.90,   # modular — shared civils/substation/EPC only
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
