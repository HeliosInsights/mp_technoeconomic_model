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
# USD-sourced defaults are converted explicitly at USD_PER_AUD (since
# 2026-12-21: iron ore, DRI and EAF CAPEX, steel OPEX, cost benchmarks). Each
# converted constant names its USD source value next to it. A forex layer for
# display in USD, EUR, GBP and JPY is planned; it should convert from this base.
MODEL_CURRENCY = "AUD"

# Exchange rate for converting USD-sourced inputs to the model's 2026 A$ basis.
# RBA F11.1: 2026 year-to-date mean 0.703, 0.701 on 21 Oct 2026 (2024 mean
# 0.660, 2025 0.645). One rate for all inputs; converting each at its source
# cost-year rate is a refinement not yet made.
USD_PER_AUD = 0.70

# ============================================================================
# Financial Parameters
# ============================================================================

# Discount rate: 8 % REAL, PRE-TAX. Stated 2026-12-21 (review item 3 noted it
# was never labelled). LCOP is a real levelised cost — every price is held
# constant in real terms — so it must be discounted at a real rate. Basis:
# AEMO ISP 2026 7.0 % real pre-tax; GenCost 7 % real; electrolysers 8 %
# (6-11 %). Run 10-11 % for a FOAK risk premium. The DCF in economics/
# cashflow.py adds tax and escalation on top and is NOT yet on the same basis
# (review item 3, open).
DISCOUNT_RATE = 0.08
# Economic life, years. 25 since 2026-12-21 (was 20): GenCost 2026-27 uses
# 25-30 for large plant, NLR 2026 uses 30. Run 20-30 as a sensitivity.
PROJECT_LIFETIME_YEARS = 25

# CAPEX multipliers
CAPEX_INSTALLATION_MULTIPLIER = 1.3   # 30% for installation
CAPEX_CONTINGENCY_MULTIPLIER = 1.15   # 15% contingency

# OPEX
OPEX_MAINTENANCE_FRACTION = 0.03      # 3% of CAPEX per year
OPEX_LABOR_USD_PER_YEAR = 5_000_000  # Typical labor cost


# ============================================================================
# Commodity Prices (model currency, AUD — update from market data)
# ============================================================================

# Natural gas, A$/GJ (HHV), delivered to a large industrial customer on a
# long-term contract. Set by region (user decision 2026-12-21; evidence in
# docs/research/GAS_PRICE_EVIDENCE_2026-12.md):
#   East coast / SA (Whyalla), base: 11.5 — AER median contracted reserves price
#     A$11.07 (2026); ACCC long-term contracts for 2027-28 supply A$12-13 (H1
#     2026); AEMO/ACIL Allen (Nov 2025): large industrial users "likely to
#     negotiate prices around the $12/GJ mark in the short term", easing into
#     the early 2030s; national reservation scheme from 1 Jan 2028.
#   WA (Kwinana): 7.4 — AEMO 2025 WA GSOO, average contract price A$7.37/GJ (Q2 2025).
#   Subsidised Santos–SA scenario: 6.5 — the model's earlier default; the
#     Santos–SA price (20 PJ/yr from 2030, indexed with prepayment) is undisclosed.
# Pipeline transport to site is not added separately (not found).
NG_PRICE_SA_AUD_PER_GJ = 11.5
NG_PRICE_WA_AUD_PER_GJ = 7.4
NG_PRICE_SUBSIDISED_AUD_PER_GJ = 6.5

# Legacy per-kg form, used only by config.py and examples/. Derived from the SA
# base at CH4 HHV 0.0555 GJ/kg; was an unsourced 0.20 (≈ A$3.6/GJ) until 2026-12-21.
PRICE_NATURAL_GAS_USD_PER_KG = NG_PRICE_SA_AUD_PER_GJ * 0.0555
PRICE_ELECTRICITY_USD_PER_KWH = 0.08
# DR-grade pellet, A$/t. SA Government Green Iron Supply Chain Study (Monash for
# SA DEM, Jan 2024, §6.2 and Table 3): benchmark DRI pellet price A$200/t FOB
# (CFR China US$150 less A$25 freight). The study values even integrated
# miners' pellets at this market price as their opportunity cost. Australian
# magnetite operations of 2.1-2.5 Mtpa (the scale of Middleback Ranges) show
# all-in sustaining cost US$113-114/t (≈ A$162) and full cost incl. a 7.5 % real
# capital charge A$222-223/t. Set 2026-12-21 (user decision); was seaborne DR
# pellet US$175 converted (A$250), which remains the import-parity scenario.
# See docs/research/MAGNETITE_PELLET_COST_2026-12.md.
PRICE_IRON_ORE_USD_PER_TONNE = 200.0
PRICE_IRON_ORE_SEABORNE_AUD_PER_T = 175 / USD_PER_AUD   # import-parity scenario
# Market steel reference, A$/t — billet import parity (was an unsourced 800
# until 2026-12-21). Same value as STEEL_PRICE_BILLET_AUD_PER_T below.
PRICE_STEEL_USD_PER_TONNE = 745.0
# Australian BF-BOF levelised cost of steel. Was 450 until 2026-07-29, which is a
# global/US-weighted figure; Transition Asia's country model puts AUSTRALIA at 536.
# The $86/t difference went straight into the reported green premium, so it made
# the pyrolysis route look far less competitive than it is.
# Source: literature_sources.yaml → bfbof_lcos_australia
# GEI 2024 modelled new-build BF-BOF, US$536/t (no carbon price, 5 % scrap; cost
# year unstated), converted at USD_PER_AUD → ≈ A$766/t. Entered unconverted
# until 2026-12-21, which made the green premium a currency artefact.
PRICE_BFBOF_STEEL_USD_PER_TONNE = 536 / USD_PER_AUD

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

# Natural gas emission factors, kg CO2-e per GJ — Australian National Greenhouse
# Accounts Factors 2026 (DCCEEW). Combustion (Table 2, natural gas distributed
# in a pipeline): 51.53 (CO2 51.4 + CH4 0.1 + N2O 0.03). Indirect Scope 3
# (Table 6; extraction, processing, transmission to the point of use, from
# Wilkenfeld and Associates 2012 / NGER data; excludes low-pressure
# distribution leakage): SA non-metro 10.6 (Whyalla), SA metro 10.7, WA metro
# 4.1 (Kwinana / Perth), WA non-metro 4.0. The inventory leakage basis (~0.5 %)
# is contested by independent studies (higher rates in some basins).
NG_COMBUSTION_KG_CO2E_PER_GJ = 51.53
NG_SCOPE3_SA_NONMETRO_KG_CO2E_PER_GJ = 10.6
NG_SCOPE3_WA_METRO_KG_CO2E_PER_GJ = 4.1

# Fixed graphite reference for the stable `lcoh_commodity` metric, A$/t.
# Recarburiser parity — the only priced offtake (see GRAPHITE_VALUE_EAF below).
# Was 500: Hazer's US$500/t is a company aspiration benchmarked to asphalt and
# bitumen (Q1 FY27 deck), entered unconverted. Changed 2026-12-21.
PRICE_GRAPHITE_USD_PER_TONNE = 380
PRICE_HYDROGEN_USD_PER_KG = 3.00


# Steel-side operating costs not covered by energy, feedstock or fixed O&M
# (electrodes, refractories, lime/fluxes, oxygen, alloys; plant labour).
# Source: Bhaskar et al. (2022), J. Clean. Prod. 350, 131339 — Table 3 p. 6
# ("DRI OPEX" 12 and "EAF OPEX" 33 $/tls, citing Cavaliere 2019) and §2.3
# (labour 20 $/tls, citing Towler 2013). USD as published; the config converts.
# Labour covers the steel plant only — pyrolysis-plant labour is not included.
DRI_OPEX_USD_PER_TLS = 12.0
EAF_OPEX_USD_PER_TLS = 33.0
LABOUR_USD_PER_TLS = 20.0   # Bhaskar flat rate — superseded 2026-12-21, see below

# Steel-plant labour, scale-dependent (2026-12-21). NLR 2026 (OSTI 3419431)
# labour cost function, 2022 USD: US$72/t at 1 Mt, ≈63 at 1.2 Mt, 46 at 1.79 Mt
# — total labour scales at n = 0.25, so per tonne at n − 1 = −0.75. Anchored at
# US$63/t at 1.2 Mt → A$90/t at 0.70. Vogl 2018 gives €53.2/t. Bhaskar's US$20
# was ~3× low at Whyalla scale.
# Extrapolation guard: NLR tabulates ~1-1.8 Mt. Below LABOUR_MIN_SCALE_TPY the
# per-tonne rate is held at its value there; the raw function would give
# ~A$580/t at 100 kt, beyond any mini-mill evidence. Treat 100 kt labour as
# indicative only.
# ============================================================================
# Steel selling price (2026-12-21, STEEL_PRICE_EVIDENCE_2026-12.md)
# ============================================================================
# Whyalla mainly sells billet, priced at import parity: SE Asia CFR US$480-505
# (Dec 2026, BigMint/SMM) + freight/port → US$500-540 landed ≈ A$715-770 at
# 0.70. Midpoint A$745. Rolled-product prices (A$1,000-2,300) are NOT usable
# because the model has no rolling cost.
STEEL_PRICE_BILLET_AUD_PER_T = 745.0
# Green premium: European flat steel < 0.8 t CO2/t, Fastmarkets spot €125/t
# (2026; €180-200 in offtakes; China 0-71 US$; Australia none observed).
# User decision 2026-12-21: base case = European spot level. EUR→AUD 1.65
# (RBA/ECB reference ~1.66 on 11 Dec 2026; 90-day range 1.59-1.66).
AUD_PER_EUR = 1.65
GREEN_PREMIUM_EUR_PER_T = 125.0
GREEN_PREMIUM_AUD_PER_T = GREEN_PREMIUM_EUR_PER_T * AUD_PER_EUR   # ≈ A$206

LABOUR_AUD_PER_T_AT_ANCHOR = 63.0 / 0.70
LABOUR_ANCHOR_STEEL_TPY = 1_200_000.0
LABOUR_SCALE_EXPONENT = 0.25
LABOUR_MIN_SCALE_TPY = 500_000.0


# ============================================================================
# Graphite Allocation Values
# ============================================================================

GRAPHITE_ALLOCATION_PRIORITY = ['EAF', 'TES', 'market']
# A$/t, sourced 2026-12-21 (literature_sources.yaml → graphite_*_price):
#   EAF / recarburiser 380: Hazer–Green Steel of WA LOI (Mar 2026), landed
#     anthracite less 5 % ≈ A$380; Hazer's Generation Steel in-principle offtake
#     at A$400 (Dec 2026). Non-binding. Also the own-EAF transfer price.
#   TES-grade 380: no price evidence; recarburiser parity. Antora's carbon comes
#     from a graphite-electrode maker (GrafTech), not as-produced pyrolysis carbon.
#   Battery 1,500: kept as the upside price only; the base allocation sells none
#     (no purification cost or qualified offtake — see graphite_battery_fraction).
#   Bulk commodity 140: US$100/t bulk construction/asphalt outlets (Musa et al.
#     2026) at USD_PER_AUD 0.70. Was 300, USD-sourced and unconverted.
GRAPHITE_VALUE_EAF_USD_PER_TONNE   = 380
GRAPHITE_VALUE_TES_USD_PER_TONNE   = 380
GRAPHITE_VALUE_BATTERY_USD_PER_TONNE = 1500
GRAPHITE_VALUE_MARKET_USD_PER_TONNE = 140

# External recarburiser offtake, t/yr: graphite sold at the EAF/recarburiser
# price beyond the plant's own EAF. Capped at the only priced volume, the Hazer–
# Green Steel of WA LOI "up to 8,500 t/yr from 2030". The rest is bulk commodity.
GRAPHITE_RECARBURISER_OFFTAKE_TPY = 8_500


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
# n = 0.65 was "corroborated" by a Hazer/KBR design package and a Danieli/
# Liberty EAF contract. Both figures come from an AI-generated document
# (COMMERCIAL_COST_EVIDENCE.md); neither is a primary source. Since 2026-12-21
# the steel units use NLR 2026 unit exponents instead (see CAPEX_SCALE_EXPONENT)
# and 0.65 is kept only for pyrolysis within one train.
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
#
# Steel units, 2026-12-21: NLR 2026 cost functions (OSTI 3419431, 2022 USD,
# total plant cost) give EAF + casting n = 0.46 and DRI shaft n = 0.89 — the
# EAF has strong scale economies, the shaft almost none. Was 0.65 for both.
# Pyrolysis: 0.65 within a single train (PDP single train 10-50 kt/yr H2), then
# MP_MULTI_TRAIN_EXPONENT across identical trains above MP_TRAIN_H2_TPY.
CAPEX_SCALE_EXPONENT = {
    "mp_reactor": 0.65,   # within one train — see MP_TRAIN_H2_TPY
    "dri":        0.89,   # NLR 2026
    "eaf":        0.46,   # NLR 2026
    "tes":        0.90,   # modular — shared containment/controls only
    "renewable":  0.90,   # modular — shared civils/substation/EPC only
}

# Pyrolysis train size and the exponent across trains (2026-12-21). Largest
# single train in Hazer's process design scope is 50 kt/yr H2; beyond it
# capacity is added as near-identical trains sharing utilities, ~0.9-1.0
# (COMMERCIAL_COST_EVIDENCE.md). 1.2 Mt steel needs ~73 kt/yr H2 = 2 trains.
MP_TRAIN_H2_TPY = 50_000.0
MP_MULTI_TRAIN_EXPONENT = 0.95

# The DRI and EAF CAPEX rates are entered at the 100 kt reference but the
# evidence for them sits at commercial scale (Whyalla AIP EAF band at
# 1.5-1.6 Mt; NLR and Midrex at 1-2.5 Mt). When the exponent changed on
# 2026-12-21 the rates were re-anchored so the cost at this scale is unchanged
# and only the extrapolation (to 100 kt, or beyond 1.2 Mt) moves.
CAPEX_RATE_ANCHOR_STEEL_TPY = 1_200_000.0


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


def reanchor_rate(rate_at_reference: float, old_exponent: float, new_exponent: float,
                  anchor_tpy: float = CAPEX_RATE_ANCHOR_STEEL_TPY) -> float:
    """Restate a reference-scale rate for a new exponent so the per-unit cost
    at `anchor_tpy` is unchanged: rate × sf(anchor, old) / sf(anchor, new)."""
    return (rate_at_reference * capex_scale_factor(anchor_tpy, old_exponent)
            / capex_scale_factor(anchor_tpy, new_exponent))
