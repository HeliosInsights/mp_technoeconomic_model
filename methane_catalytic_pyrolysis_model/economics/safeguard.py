"""
Safeguard Mechanism credits (SMCs) for a steelworks converted to DRI-EAF.

Added 2026-12-21 to replace the old carbon credit (CO2 avoided vs BF-BOF ×
price × renewable fraction), which paid on a cradle-to-gate saving that the
Safeguard Mechanism does not recognise and double-counted renewables.

How the Safeguard Mechanism pays a converted steelworks
-------------------------------------------------------
* Covered emissions are Scope 1 only (NGER). Grid electricity, upstream gas
  and purchased pellets are outside it.
* A facility with primary steel as a historical production variable may split
  its baseline into two production variables (Safeguard Rule ss 14A, 19A,
  added 2024; DCCEEW production-variable definitions 2024, items 39A, 44A):
    - primary iron (steelmaking): t metallic iron products excl. gangue,
      default 2.08 t CO2-e/t (Part 20 Div 4);
    - ferrous feed (steelmaking): t cast steel, default 0.0981 t CO2-e/t
      (Part 20 Div 9, cold ferrous feed).
  Both values are AR5. Existing facilities move from site-specific to default
  intensities by 2029-30, so defaults apply from 2030 on.
* Baselines decline 4.9 %/yr from 2023-24 to 2029-30, then 3.285 %/yr to zero
  in 2049-50. Trade-exposed (TEBA) facilities can apply for lower rates:
  `decline_scale` < 1 models that.
* SMC issued per t below baseline (one SMC = 1 t CO2-e). A facility that drops
  below the 100 kt threshold can keep earning SMCs if it was covered before
  (Safeguard Rule s 58B; CER SMC guideline) — Whyalla was.

Simplifications, stated
-----------------------
* Defaults only. Whyalla's own historical intensity does not matter from 2030.
* Pelletising is treated as purchased (no pellet production variable, no
  pellet Scope 1), matching the model's upstream treatment.
* Pyrolysis purge CO2 is not yet booked as Scope 1 (open item).
* SMC price is held constant in real terms. Market ~A$38 (mid-2026); the cost
  containment price A$87.72 (2026-27, CPI + 2 %) is the ceiling.
"""

from __future__ import annotations

from typing import Dict, List

# Schedule 1 default emissions intensities, t CO2-e per unit (AR5).
SAFEGUARD_EI_PRIMARY_IRON = 2.08        # per t metallic iron products excl. gangue
SAFEGUARD_EI_FERROUS_FEED = 0.0981      # per t continuously cast steel
# Legislated baseline decline rates.
SAFEGUARD_DECLINE_TO_2030 = 0.049       # per year, FY2023-24 .. FY2029-30
SAFEGUARD_DECLINE_AFTER_2030 = 0.03285  # per year, FY2030-31 .. FY2049-50
# SMC price, A$/t CO2-e. CER / Carbon Pulse: SMCs A$38-39.25 (Jun-Aug 2026);
# generic ACCU A$37.50-37.75 (2026).
SMC_PRICE_AUD_PER_T = 38.0


def baseline_factor(fy_end_year: int, decline_scale: float = 1.0) -> float:
    """Baseline as a fraction of its undeclined level, for the financial year
    ending 30 June `fy_end_year` (2024 = FY2023-24 = first decline year)."""
    years_to_2030 = min(max(fy_end_year - 2023, 0), 7)
    years_after = max(fy_end_year - 2030, 0)
    f = 1.0 - decline_scale * (SAFEGUARD_DECLINE_TO_2030 * years_to_2030
                               + SAFEGUARD_DECLINE_AFTER_2030 * years_after)
    return max(f, 0.0)


def smc_schedule(
    metallic_iron_tpy: float,
    steel_tpy: float,
    scope1_tpy: float,
    first_fy_end: int,
    life_years: int,
    ei_primary_iron: float = SAFEGUARD_EI_PRIMARY_IRON,
    ei_ferrous_feed: float = SAFEGUARD_EI_FERROUS_FEED,
    decline_scale: float = 1.0,
) -> List[Dict[str, float]]:
    """Year-by-year baseline and SMCs (t CO2-e) over the project life."""
    undeclined = metallic_iron_tpy * ei_primary_iron + steel_tpy * ei_ferrous_feed
    rows = []
    for i in range(life_years):
        fy = first_fy_end + i
        baseline = undeclined * baseline_factor(fy, decline_scale)
        rows.append({
            "fy_end": fy,
            "baseline_tpy": baseline,
            "scope1_tpy": scope1_tpy,
            "smc_tpy": max(baseline - scope1_tpy, 0.0),
        })
    return rows


def levelised_smc_revenue(
    schedule: List[Dict[str, float]],
    price_aud_per_t: float,
    discount_rate: float,
) -> float:
    """Constant annual revenue with the same present value as the declining
    SMC stream (A$/yr), so it can sit in the annuity-based LCOP."""
    n = len(schedule)
    if n == 0:
        return 0.0
    r = discount_rate
    pv = sum(row["smc_tpy"] * price_aud_per_t / (1 + r) ** (i + 1)
             for i, row in enumerate(schedule))
    if r <= 0:
        return pv / n
    crf = r * (1 + r) ** n / ((1 + r) ** n - 1)
    return pv * crf
