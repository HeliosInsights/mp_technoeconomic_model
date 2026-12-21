"""
LCOP-focused Sobol sensitivity analysis for the green steel chain
(DRI shaft furnace + EAF + renewables + TES).

H₂ is treated as an EXPLICIT purchase price (not derived from NG) so this
analysis answers: "Given a H₂ market price, what parameters drive the
levelised cost of green steel?"

This is the complement to lcoh_sensitivity.py which answers the upstream
question: "What parameters drive the cost of producing H₂?"

Together they model the causal chain:
  NG price → LCOH  (Page 1)
  H₂ price → LCOP  (Page 6)

9 parameters  →  N × (D+2) = N × 11 model evaluations.
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import numpy as np
from SALib.sample.saltelli import sample as saltelli_sample
from SALib.analyze.sobol import analyze as sobol_analyze

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

LCOP_PROBLEM: dict = {
    "num_vars": 9,
    "names": [
        "h2_price_usd_per_kg",
        "capex_renewable_usd_m_per_mw",
        "renewable_fraction",
        "electricity_price_usd_per_mwh",
        "iron_ore_usd_per_t",
        "ore_grade_fe",
        "carbon_credit_usd_per_t",
        "graphite_price_commodity_usd_per_t",
        "discount_rate",
    ],
    "bounds": [
        [1.0,   6.0],   # H₂ purchase price $/kg  (turquoise $1–2 → green $5–6)
        [0.8,   2.5],   # Renewable CAPEX $/W
        [0.0,   1.0],   # Renewable fraction 0–100 %
        [30.0, 150.0],  # Electricity price $/MWh
        [100.0, 250.0], # Iron ore (DR-grade) $/t
        [0.60,  0.70],  # Ore Fe grade
        [0.0,  150.0],  # Carbon credit $/t CO₂  (0 = no scheme)
        [150.0, 600.0], # EAF carbon/graphite price $/t
        [0.05,  0.12],  # Discount rate (WACC)
    ],
}

LCOP_PARAM_LABELS: dict[str, str] = {
    "h2_price_usd_per_kg":                "H₂ cost ($/kg)",
    "capex_renewable_usd_m_per_mw":       "Renewable CAPEX ($/W)",
    "renewable_fraction":                 "Renewable fraction",
    "electricity_price_usd_per_mwh":      "Electricity ($/MWh)",
    "iron_ore_usd_per_t":                 "Iron ore — DRI feed ($/t)",
    "ore_grade_fe":                       "Ore Fe grade",
    "carbon_credit_usd_per_t":            "Carbon credit ($/t CO₂)",
    "graphite_price_commodity_usd_per_t": "EAF carbon / graphite ($/t)",
    "discount_rate":                      "Discount rate",
}

LCOP_OUTPUT_KEY = "LCOP plant-by-plant ($/t steel)"


def _compute_lcop_plant_by_plant(
    result: dict,
    h2_price: float,
    discount_rate: float,
    graphite_commodity_price: float,
    carbon_credit_usd_t: float,
) -> float:
    """
    Plant-by-plant LCOP: DRI/EAF operator buys H₂ at h2_price.

    Costs included:
      - H₂ purchase (h2_price × kg/yr)
      - Iron ore feed
      - EAF electricity (grid + renewable share)
      - EAF carbon injection at graphite commodity price
      - DRI + EAF + RE + TES CAPEX (annualised at sampled discount rate)
      - O&M on non-MP assets
    Less:
      - Carbon credit revenue

    MP reactor CAPEX/OPEX is EXCLUDED — H₂ is purchased, not produced.
    """
    e  = result["economics"]
    mf = result["mass_flows"]
    ga = result["graphite_allocation"]

    steel_tpy = mf["steel_tpy"]
    if steel_tpy <= 0:
        return np.nan

    h2_kg_yr = mf["h2_for_dri_tpy"] * 1_000

    # Capital recovery factor from the sampled discount rate over the model's
    # project life (was hard-coded to 20 years until 2026-12-21).
    n = result.get("config", {}).get("project_life_years", 25)
    crf = discount_rate * (1 + discount_rate) ** n / ((1 + discount_rate) ** n - 1)

    # Annualised CAPEX — everything except the MP reactor
    total_capex   = max(e["total_capex_usd_m"], 1.0)
    mp_capex      = e["capex_mp_reactor_usd_m"]
    non_mp_capex  = (total_capex - mp_capex) * 1e6 * crf

    # O&M — pro-rata to non-MP CAPEX share
    mp_frac      = mp_capex / total_capex
    non_mp_om    = (e["fixed_om_usd_m_yr"]
                    - e.get("fixed_om_mp_reactor_usd_m_yr", e["fixed_om_usd_m_yr"] * mp_frac)) * 1e6

    # EAF carbon injection sourced from graphite co-product at commodity price
    eaf_carbon_cost = ga.get("eaf_carbon_tpy", 0.0) * graphite_commodity_price

    # Carbon credit (already computed by model at sampled credit price)
    carbon_credit = e["carbon_credit_revenue_usd_m_yr"] * 1e6

    lcop = (
        h2_price * h2_kg_yr
        + e["iron_ore_cost_usd_m_yr"] * 1e6
        + e["elec_cost_usd_m_yr"] * 1e6
        + eaf_carbon_cost
        + non_mp_capex
        + non_mp_om
        - carbon_credit
    ) / steel_tpy

    return lcop


def run_lcop_sobol(N: int = 128, steel_tpy: int = 100_000) -> dict:
    """
    Saltelli-sampled Sobol SA over the 9 direct LCOP (green steel) drivers.

    H₂ is an explicit input price — the DRI/EAF operator perspective.

    Parameters
    ----------
    N          : Saltelli base count (actual evaluations = N × 11 for D=9)
    steel_tpy  : fixed plant scale for all evaluations

    Returns
    -------
    dict with keys: problem, param_labels, indices, n_samples, n_failed
    """
    param_values = saltelli_sample(LCOP_PROBLEM, N, calc_second_order=False)
    n = len(param_values)

    raw = np.full(n, np.nan)
    n_failed = 0

    for i, row in enumerate(param_values):
        params = {name: float(row[j]) for j, name in enumerate(LCOP_PROBLEM["names"])}

        h2_price         = params["h2_price_usd_per_kg"]
        discount_rate    = params["discount_rate"]
        graphite_price   = params["graphite_price_commodity_usd_per_t"]
        carbon_credit_t  = params["carbon_credit_usd_per_t"]

        # Build model kwargs — h2_price is NOT an IntegratedSystemConfig field;
        # NG price is fixed at a typical default since it doesn't affect
        # plant-by-plant LCOP (H₂ cost is the explicit input).
        model_kwargs = {
            k: v for k, v in params.items()
            if k not in ("h2_price_usd_per_kg",)
        }
        model_kwargs["steel_tpy"] = steel_tpy
        model_kwargs["ng_price_usd_per_gj"] = 6.5          # fixed; only affects MP (not LCOP here)
        model_kwargs["include_carbon_credit"] = True        # credit driven by sampled price (0 = no credit)

        try:
            result = IntegratedSystemController(
                IntegratedSystemConfig(**model_kwargs)
            ).run()
            raw[i] = _compute_lcop_plant_by_plant(
                result,
                h2_price=h2_price,
                discount_rate=discount_rate,
                graphite_commodity_price=graphite_price,
                carbon_credit_usd_t=carbon_credit_t,
            )
        except Exception:
            n_failed += 1

    indices: dict[str, dict] = {}
    finite_mask = np.isfinite(raw)
    if finite_mask.sum() >= n * 0.8:
        Y_clean = np.where(finite_mask, raw, np.nanmean(raw))
        si = sobol_analyze(
            LCOP_PROBLEM, Y_clean,
            calc_second_order=False,
            print_to_console=False,
        )
        indices[LCOP_OUTPUT_KEY] = {
            "S1":      si["S1"].tolist(),
            "ST":      si["ST"].tolist(),
            "S1_conf": si["S1_conf"].tolist(),
            "ST_conf": si["ST_conf"].tolist(),
        }

    return {
        "problem":      LCOP_PROBLEM,
        "param_labels": LCOP_PARAM_LABELS,
        "indices":      indices,
        "n_samples":    n,
        "n_failed":     n_failed,
    }
