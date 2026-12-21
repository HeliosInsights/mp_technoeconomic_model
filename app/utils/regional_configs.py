"""
Regional techno-economic configurations for green steel vs BF-BOF comparison.

Green steel inputs are calibrated to each region's actual feedstock, energy,
and carbon pricing environment.

BF-BOF cost components are independently set per region based on:
  - Steelonthenet (2026) Production Costs for the Global Steel Industry
  - TransitionZero (2022) Global Steel Production Costs Analysis
  - IEA (2020) Iron and Steel Technology Roadmap, OECD Publishing

Carbon costs reflect current policy (not future targets).

CURRENCY — known inconsistency. The model runs in A$. The two Australian
entries' green inputs are sourced A$ (2026-12-21). Every other region's inputs,
and every region's BF-BOF breakdown, are 2023 USD figures fed to the model
unconverted, so cross-region comparisons mix currencies. Convert them before
relying on this page's rankings.
"""

from methane_catalytic_pyrolysis_model.constants.economic import (
    NG_PRICE_SA_AUD_PER_GJ, NG_PRICE_WA_AUD_PER_GJ, PRICE_IRON_ORE_USD_PER_TONNE,
    NG_SCOPE3_WA_METRO_KG_CO2E_PER_GJ,
)

REGIONS = {
    "Australia — SA (Whyalla)": {
        "label": "Australia — SA (Whyalla)",
        "flag": "🇦🇺",
        "context": (
            "Whyalla, SA — east-coast gas market, Santos–SA supply from 2030. "
            "Home market for methane pyrolysis technology. Abundant Pilbara ore, "
            "east-coast gas, and excellent SA/WA solar+wind. Safeguard Mechanism "
            "carbon liability rising to $75/t CO₂ by 2030."
        ),
        "reference_route": "BF-BOF",
        "reference_co2_t_per_t_steel": 1.80,   # IEA average BF-BOF; AU mills broadly efficient
        # ── Green steel model inputs ───────────────────────────────────────
        "green": {
            # A$, sourced 2026-12-21 — the model's own defaults (see constants/economic.py).
            "ng_price_usd_per_gj":              NG_PRICE_SA_AUD_PER_GJ,   # east-coast large-industrial contract
            "iron_ore_usd_per_t":               PRICE_IRON_ORE_USD_PER_TONNE,  # seaborne DR pellet, converted
            "electricity_price_usd_per_mwh":    80.0,   # NEM SA wholesale (QED Q2 2026 ≈ A$79)
            "renewable_fraction":               0.80,
            "capex_renewable_usd_m_per_mw":     2.24,   # CSIRO GenCost 2026-27 draft solar+wind blend (2026)
            "renewable_cf":                     0.30,   # SA blended: ~22% solar, ~38% wind
            "carbon_credit_usd_per_t":          38.0,   # Safeguard Mechanism credits (SMC ~A$38, 2026)
        },
        # ── BF-BOF regional cost breakdown ($/t liquid steel) ─────────────
        # Source: BlueScope Port Kembla public cost data; WSA; GS 2021
        "bfbof": {
            "Iron ore & sinter":    145,   # Pilbara ore advantage partially offset by pelletising
            "Coking coal & coke":   150,   # AUS export coal ~$200/t; domestic slightly cheaper
            "Flux & alloys":         20,
            "Energy (gas/elec)":     30,   # Gas + grid electricity
            "Labour":                80,   # High AU wage rates (~A$100k+ average)
            "Maintenance":           38,
            "CAPEX (annualised)":    82,   # Greenfield ~$900/t capacity × CRF
            "Carbon cost":           18,   # Safeguard ~$35/t × 1.8 × 0.28 free-allocation haircut
        },
    },

    "Australia — WA (Kwinana)": {
        "label": "Australia — WA (Kwinana)",
        "flag": "🇦🇺",
        "context": (
            "Home market for methane pyrolysis technology. Abundant Pilbara ore, "
            "east-coast gas, and excellent SA/WA solar+wind. Safeguard Mechanism "
            "carbon liability rising to $75/t CO₂ by 2030."
        ),
        "reference_route": "BF-BOF",
        "reference_co2_t_per_t_steel": 1.80,   # IEA average BF-BOF; AU mills broadly efficient
        # ── Green steel model inputs ───────────────────────────────────────
        "green": {
            # A$, sourced 2026-12-21 — the model's own defaults (see constants/economic.py).
            "ng_price_usd_per_gj":              NG_PRICE_WA_AUD_PER_GJ,   # WA average contract (AEMO WA GSOO 2025)
            "ng_upstream_kg_co2e_per_gj":       NG_SCOPE3_WA_METRO_KG_CO2E_PER_GJ,  # NGA 2026 Table 6, WA metro
            "iron_ore_usd_per_t":               PRICE_IRON_ORE_USD_PER_TONNE,  # seaborne DR pellet, converted
            "electricity_price_usd_per_mwh":    80.0,   # WEM price not sourced; NEM SA figure used
            "renewable_fraction":               0.80,
            "capex_renewable_usd_m_per_mw":     2.24,   # CSIRO GenCost 2026-27 draft solar+wind blend (2026)
            "renewable_cf":                     0.30,   # SA blended: ~22% solar, ~38% wind
            "carbon_credit_usd_per_t":          38.0,   # Safeguard Mechanism credits (SMC ~A$38, 2026)
        },
        # ── BF-BOF regional cost breakdown ($/t liquid steel) ─────────────
        # Source: BlueScope Port Kembla public cost data; WSA; GS 2021
        "bfbof": {
            "Iron ore & sinter":    145,   # Pilbara ore advantage partially offset by pelletising
            "Coking coal & coke":   150,   # AUS export coal ~$200/t; domestic slightly cheaper
            "Flux & alloys":         20,
            "Energy (gas/elec)":     30,   # Gas + grid electricity
            "Labour":                80,   # High AU wage rates (~A$100k+ average)
            "Maintenance":           38,
            "CAPEX (annualised)":    82,   # Greenfield ~$900/t capacity × CRF
            "Carbon cost":           18,   # Safeguard ~$35/t × 1.8 × 0.28 free-allocation haircut
        },
    },

    "China": {
        "label": "China",
        "flag": "🇨🇳",
        "context": (
            "World's largest steel producer (~55% of global output). Very low "
            "construction and labour costs. China ETS carbon price remains low "
            "($8–12/t CO₂). Cheap solar CAPEX makes 100% RE attractive."
        ),
        "reference_route": "BF-BOF",
        "reference_co2_t_per_t_steel": 2.00,   # Higher than global avg: lower coke quality, older fleet
        "green": {
            "ng_price_usd_per_gj":              11.0,   # LNG import / West-East pipeline blend
            "iron_ore_usd_per_t":              120.0,   # CFR China (Brazilian + AUS mix)
            "electricity_price_usd_per_mwh":    60.0,   # Industrial grid; RE PPA ~$40-50/MWh
            "renewable_fraction":               0.80,
            "capex_renewable_usd_m_per_mw":     0.90,   # Very cheap Chinese solar/wind manufacturing
            "renewable_cf":                     0.25,   # North/central China blended
            "carbon_credit_usd_per_t":          10.0,   # China ETS (~CNY 70/t ≈ $10/t)
        },
        "bfbof": {
            "Iron ore & sinter":    135,   # CFR import + domestic sinter
            "Coking coal & coke":   125,   # Mix domestic + imported; efficient modern BFs
            "Flux & alloys":         18,
            "Energy (gas/elec)":     20,   # BF top-gas recovery offsets substantially
            "Labour":                25,   # Low wage rates at scale
            "Maintenance":           25,
            "CAPEX (annualised)":    62,   # Low Chinese construction costs
            "Carbon cost":            5,   # China ETS ~$10 × 1.8 × 0.28 allocation
        },
    },

    "EU (Germany)": {
        "label": "EU (Germany)",
        "flag": "🇪🇺",
        "context": (
            "Highest carbon cost globally. EU ETS currently ~€60–70/t CO₂ "
            "with free allocations phasing out under CBAM (2026–2034). "
            "High labour and energy costs, but strong policy support for "
            "green steel (H2Global, IPCEI Hydrogen)."
        ),
        "reference_route": "BF-BOF",
        "reference_co2_t_per_t_steel": 1.72,   # EU mills relatively efficient; ETS reporting data
        "green": {
            "ng_price_usd_per_gj":              15.0,   # TTF hub ~€14-18/GJ (2023-24)
            "iron_ore_usd_per_t":              165.0,   # Brazilian DR-grade + freight to Rotterdam
            "electricity_price_usd_per_mwh":   110.0,   # Industrial contract; RE PPA ~€70-90/MWh
            "renewable_fraction":               0.80,
            "capex_renewable_usd_m_per_mw":     1.55,   # Higher EU installation costs vs AUS
            "renewable_cf":                     0.22,   # N.European: ~14% solar, ~35% wind blended
            "carbon_credit_usd_per_t":          75.0,   # EU ETS ~€65/t CO₂ ≈ $72/t
        },
        "bfbof": {
            "Iron ore & sinter":    175,   # Brazilian ore CFR ARA + pelletising premium
            "Coking coal & coke":   160,   # Australian / US HCC imported
            "Flux & alloys":         22,
            "Energy (gas/elec)":     45,   # High EU energy prices
            "Labour":               105,   # German/Dutch wage rates
            "Maintenance":           48,
            "CAPEX (annualised)":    95,   # High EU construction costs
            "Carbon cost":          112,   # EU ETS €65 × 1.8 t CO₂/t × ~95% exposure (few free allowances left)
        },
    },

    "Middle East": {
        "label": "Middle East",
        "flag": "🇸🇦",
        "context": (
            "Lowest natural gas cost globally ($1–3/GJ associated/stranded gas). "
            "Already the world's leading DRI producer (SABIC, Emirates Steel). "
            "Exceptional solar irradiance. No carbon price currently. "
            "Reference route is NG-DRI-EAF, not BF-BOF."
        ),
        "reference_route": "NG-DRI-EAF",   # ME doesn't use BF-BOF
        "reference_co2_t_per_t_steel": 1.05,   # Midrex NG-DRI-EAF ~1.0–1.1 t CO₂/t steel (IEA 2020)
        "green": {
            "ng_price_usd_per_gj":               2.5,   # Associated / stranded gas (Saudi, UAE)
            "iron_ore_usd_per_t":              150.0,   # Imported; no local high-grade ore
            "electricity_price_usd_per_mwh":    38.0,   # Very cheap; industrial subsidised rate
            "renewable_fraction":               0.85,   # Excellent solar → high RE fraction viable
            "capex_renewable_usd_m_per_mw":     1.0,    # Al Shuaibah / NEOM-scale solar costs
            "renewable_cf":                     0.30,   # ~28-32% solar CF; some wind
            "carbon_credit_usd_per_t":           5.0,   # No formal carbon market
        },
        # Reference: NG-DRI-EAF (Midrex/HYL process with natural gas)
        # Not BF-BOF — ME has no significant blast furnace capacity
        "bfbof": {
            "Iron ore (DR-grade)":  160,   # Imported pellets (no coking coal line for DRI route)
            "Natural gas (DRI)":     55,   # $2.5/GJ × ~22 GJ/t DRI
            "Flux & alloys":         18,
            "Energy (elec)":         25,   # EAF electricity at $38/MWh
            "Labour":                40,   # Moderate; skilled expat workforce
            "Maintenance":           30,
            "CAPEX (annualised)":    65,   # Midrex DR shaft + EAF
            "Carbon cost":            0,
        },
    },

    "USA": {
        "label": "USA",
        "flag": "🇺🇸",
        "context": (
            "Cheapest gas globally (Henry Hub $2–4/GJ). IRA H2 Production Tax "
            "Credit up to $3/kg H₂ for low-carbon hydrogen. Few remaining "
            "integrated BF-BOF mills (Cleveland-Cliffs, US Steel). "
            "Strong RE build-out (IRA incentives)."
        ),
        "reference_route": "BF-BOF",
        "reference_co2_t_per_t_steel": 1.90,   # Older US integrated mills; WSA / EPA data
        "green": {
            "ng_price_usd_per_gj":               3.5,   # Henry Hub + transport/processing
            "iron_ore_usd_per_t":              130.0,   # Great Lakes taconite pellets
            "electricity_price_usd_per_mwh":    65.0,   # Industrial; Midwest/Texas PPA
            "renewable_fraction":               0.80,
            "capex_renewable_usd_m_per_mw":     1.2,    # Post-IRA effective cost
            "renewable_cf":                     0.30,   # SW solar ~28%; Great Plains wind ~40%
            "carbon_credit_usd_per_t":          20.0,   # Voluntary market + state credits; no federal price
        },
        "bfbof": {
            "Iron ore & sinter":    145,   # Great Lakes taconite (lower grade, higher processing)
            "Coking coal & coke":   145,   # Appalachian / imported HCC
            "Flux & alloys":         20,
            "Energy (gas/elec)":     35,
            "Labour":               115,   # USW union rates; highest globally
            "Maintenance":           48,
            "CAPEX (annualised)":   105,   # Aging US mills; high rebuild/greenfield cost
            "Carbon cost":           10,   # Voluntary / state; no federal carbon price
        },
    },
}


def get_region_names() -> list:
    return list(REGIONS.keys())


def get_bfbof_total(region_name: str) -> float:
    return sum(REGIONS[region_name]["bfbof"].values())


def get_reference_co2_t_per_t(region_name: str) -> float:
    """CO₂ intensity of the regional reference route (t CO₂ / t liquid steel)."""
    return REGIONS[region_name]["reference_co2_t_per_t_steel"]


def get_green_inputs(region_name: str) -> dict:
    """Return kwargs suitable for passing directly to run_model()."""
    return dict(REGIONS[region_name]["green"])
