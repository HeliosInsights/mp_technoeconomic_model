"""
LCOH-focused Sobol sensitivity analysis for the Methane Pyrolysis plant.

8 parameters that directly drive the Levelised Cost of Hydrogen:
  NG price, catalyst cost, electricity price, RE CAPEX, renewable fraction,
  commodity graphite price, carbon credit price, discount rate.

Actual evaluations = N × (D+2) = N × 10  (D=8).

Three LCOH outputs are decomposed:
  "LCOH (no credit)"          — cost only, no byproduct credit
  "LCOH (after graphite)"     — after blended graphite revenue
  "LCOH (after all credits)"  — after graphite + carbon credit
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

LCOH_PROBLEM: dict = {
    "num_vars": 8,
    "names": [
        "ng_price_usd_per_gj",
        "mp_catalyst_fe_ore_usd_per_kg",
        "electricity_price_usd_per_mwh",
        "capex_renewable_usd_m_per_mw",
        "renewable_fraction",
        "graphite_price_commodity_usd_per_t",
        "carbon_credit_usd_per_t",
        "discount_rate",
    ],
    "bounds": [
        [3.0,  15.0],   # NG $/GJ
        [0.05,  1.00],  # Catalyst iron ore $/kg
        [30.0, 150.0],  # Electricity $/MWh
        [0.8,   2.5],   # Renewable CAPEX $/W
        [0.0,   1.0],   # Renewable fraction 0–100 %
        [150.0, 600.0], # Commodity graphite $/t
        [0.0,  150.0],  # Carbon credit $/t CO₂  (0 = no scheme)
        [0.05,  0.12],  # Discount rate (WACC)
    ],
}

LCOH_PARAM_LABELS: dict[str, str] = {
    "ng_price_usd_per_gj":                "Natural gas ($/GJ)",
    "mp_catalyst_fe_ore_usd_per_kg":      "Catalyst iron ore ($/kg)",
    "electricity_price_usd_per_mwh":      "Electricity ($/MWh)",
    "capex_renewable_usd_m_per_mw":       "Renewable CAPEX ($/W)",
    "renewable_fraction":                 "Renewable fraction",
    "graphite_price_commodity_usd_per_t": "Commodity graphite ($/t)",
    "carbon_credit_usd_per_t":            "Carbon credit ($/t CO₂)",
    "discount_rate":                      "Discount rate",
}

LCOH_OUTPUT_KEYS: list[str] = [
    "LCOH (no credit)",
    "LCOH (after graphite)",
    "LCOH (after all credits)",
]


def _compute_lcoh(
    result: dict,
    discount_rate: float,
) -> tuple[float, float, float]:
    """
    Compute three LCOH variants from a model result dict, applying the
    sampled discount rate for CAPEX annualisation (CRF).

    Returns (lcoh_no_credit, lcoh_after_graphite, lcoh_after_all_credits).
    """
    e  = result["economics"]
    mf = result["mass_flows"]
    gr = result["graphite_revenue"]

    h2_kg_yr = mf["h2_production_kg_per_h"] * 8_000
    if h2_kg_yr <= 0:
        return np.nan, np.nan, np.nan

    # Capital recovery factor from the sampled discount rate over the model's
    # project life (was hard-coded to 20 years until 2026-12-21).
    n = result.get("config", {}).get("project_life_years", 25)
    crf = discount_rate * (1 + discount_rate) ** n / ((1 + discount_rate) ** n - 1)

    total_capex = max(e["total_capex_usd_m"], 1.0)
    mp_capex_share = e["capex_mp_reactor_usd_m"] / total_capex

    mp_capex  = e["capex_mp_reactor_usd_m"] * 1e6 * crf / h2_kg_yr
    mp_ng     = e["ng_cost_usd_m_yr"]                 * 1e6 / h2_kg_yr
    mp_om     = e.get("fixed_om_mp_reactor_usd_m_yr",
                      e["fixed_om_usd_m_yr"] * mp_capex_share) * 1e6 / h2_kg_yr
    mp_cat    = e.get("catalyst_cost_usd_m_yr",  0.0) * 1e6 / h2_kg_yr
    mp_elec   = e.get("mp_elec_cost_usd_m_yr",   0.0) * 1e6 / h2_kg_yr

    g_credit  = gr["total_usd_m_yr"]                            * 1e6 / h2_kg_yr
    cc_credit = e["carbon_credit_revenue_usd_m_yr"]             * 1e6 / h2_kg_yr

    lcoh_no   = mp_capex + mp_ng + mp_om + mp_cat + mp_elec
    lcoh_g    = lcoh_no  - g_credit
    lcoh_all  = lcoh_g   - cc_credit

    return lcoh_no, lcoh_g, lcoh_all


def run_lcoh_sobol(N: int = 128, steel_tpy: int = 100_000) -> dict:
    """
    Saltelli-sampled Sobol SA over the 8 direct LCOH drivers.

    Parameters
    ----------
    N          : Saltelli base count (actual evaluations = N × 10 for D=8)
    steel_tpy  : fixed plant scale for all evaluations

    Returns
    -------
    dict with keys: problem, param_labels, indices, n_samples, n_failed
    """
    param_values = saltelli_sample(LCOH_PROBLEM, N, calc_second_order=False)
    n = len(param_values)

    raw: dict[str, np.ndarray] = {k: np.full(n, np.nan) for k in LCOH_OUTPUT_KEYS}
    n_failed = 0

    for i, row in enumerate(param_values):
        kwargs: dict = {
            name: float(row[j])
            for j, name in enumerate(LCOH_PROBLEM["names"])
        }
        discount_rate = kwargs["discount_rate"]   # keep in kwargs for IntegratedSystemConfig
        kwargs["steel_tpy"] = steel_tpy
        # Always enable carbon credits so the sampled price (0–150) drives revenue
        kwargs["include_carbon_credit"] = True

        try:
            result = IntegratedSystemController(
                IntegratedSystemConfig(**kwargs)
            ).run()
            no, g, all_ = _compute_lcoh(result, discount_rate)
            raw["LCOH (no credit)"][i]          = no
            raw["LCOH (after graphite)"][i]      = g
            raw["LCOH (after all credits)"][i]   = all_
        except Exception:
            n_failed += 1

    indices: dict[str, dict] = {}
    for out_name, Y in raw.items():
        finite_mask = np.isfinite(Y)
        if finite_mask.sum() < n * 0.8:
            continue
        Y_clean = np.where(finite_mask, Y, np.nanmean(Y))
        si = sobol_analyze(
            LCOH_PROBLEM, Y_clean,
            calc_second_order=False,
            print_to_console=False,
        )
        indices[out_name] = {
            "S1":      si["S1"].tolist(),
            "ST":      si["ST"].tolist(),
            "S1_conf": si["S1_conf"].tolist(),
            "ST_conf": si["ST_conf"].tolist(),
        }

    return {
        "problem":      LCOH_PROBLEM,
        "param_labels": LCOH_PARAM_LABELS,
        "indices":      indices,
        "n_samples":    n,
        "n_failed":     n_failed,
    }
