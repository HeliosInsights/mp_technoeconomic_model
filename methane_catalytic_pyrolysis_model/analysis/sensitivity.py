"""
Global sensitivity analysis — Sobol variance decomposition via SALib.

run_sobol(N, steel_tpy) → dict with S1/ST indices for LCOP, LCOH, NPV, IRR.
Saltelli sampling with calc_second_order=False: N × (D+2) model evaluations.
D=10 parameters → N × 12 runs.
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

PROBLEM: dict = {
    "num_vars": 10,
    "names": [
        "ng_price_usd_per_gj",
        "electricity_price_usd_per_mwh",
        "iron_ore_usd_per_t",
        "graphite_price_commodity_usd_per_t",
        "carbon_credit_usd_per_t",
        "discount_rate",
        "capex_renewable_usd_m_per_mw",
        "ore_grade_fe",
        "renewable_fraction",
        "mp_catalyst_fe_ore_usd_per_kg",
    ],
    "bounds": [
        [5.0,  15.0],   # NG $/GJ
        [40.0, 120.0],  # electricity $/MWh
        [100.0, 250.0], # iron ore $/t (DRI feed)
        [150.0, 500.0], # commodity graphite $/t
        [0.0,   80.0],  # carbon credit $/t CO₂
        [0.05,  0.12],  # discount rate
        [0.8,   2.5],   # renewable CAPEX $/W
        [0.60,  0.70],  # ore Fe grade
        [0.0,   1.0],   # renewable fraction 0–100 %
        [0.05,  1.00],  # MP catalyst iron-ore $/kg
    ],
}

PARAM_LABELS: dict[str, str] = {
    "ng_price_usd_per_gj":                 "Natural gas ($/GJ)",
    "electricity_price_usd_per_mwh":       "Electricity ($/MWh)",
    "iron_ore_usd_per_t":                  "Iron ore — DRI ($/t)",
    "graphite_price_commodity_usd_per_t":  "Commodity graphite ($/t)",
    "carbon_credit_usd_per_t":             "Carbon credit ($/t CO₂)",
    "discount_rate":                       "Discount rate",
    "capex_renewable_usd_m_per_mw":        "Renewable CAPEX ($/W)",
    "ore_grade_fe":                        "Ore Fe grade",
    "renewable_fraction":                  "Renewable fraction",
    "mp_catalyst_fe_ore_usd_per_kg":       "Catalyst iron ore ($/kg)",
}

OUTPUT_KEYS: dict[str, tuple[str, str]] = {
    # display name → (result dict path, economics key)
    "LCOP ($/t steel)": ("economics", "LCOP_steel_usd_per_t"),
    "LCOH ($/kg H₂)":   ("economics", "lcoh_no_credit_usd_per_kg"),
    "NPV ($M)":         ("economics", "npv_usd_m"),
    "IRR (%)":          ("economics", "irr_pct"),
}


def run_sobol(N: int = 128, steel_tpy: int = 100_000) -> dict:
    """
    Run Saltelli-sampled Sobol global SA.

    Parameters
    ----------
    N : Saltelli base count  (actual evaluations = N × (D+2) = N × 12 for D=10)
    steel_tpy : fixed scale for all evaluations

    Returns
    -------
    dict with keys: problem, param_labels, indices, n_samples, n_failed
    """
    param_values = saltelli_sample(PROBLEM, N, calc_second_order=False)
    n = len(param_values)

    raw: dict[str, np.ndarray] = {k: np.full(n, np.nan) for k in OUTPUT_KEYS}
    n_failed = 0

    for i, row in enumerate(param_values):
        kwargs: dict = {name: float(row[j]) for j, name in enumerate(PROBLEM["names"])}
        kwargs["steel_tpy"] = steel_tpy
        try:
            result = IntegratedSystemController(IntegratedSystemConfig(**kwargs)).run()
            for out_name, (section, key) in OUTPUT_KEYS.items():
                raw[out_name][i] = result[section].get(key, np.nan)
        except Exception:
            n_failed += 1

    indices: dict[str, dict] = {}
    for out_name, Y in raw.items():
        finite_mask = np.isfinite(Y)
        if finite_mask.sum() < n * 0.8:
            continue
        Y_clean = np.where(finite_mask, Y, np.nanmean(Y))
        si = sobol_analyze(
            PROBLEM, Y_clean,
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
        "problem":      PROBLEM,
        "param_labels": PARAM_LABELS,
        "indices":      indices,
        "n_samples":    n,
        "n_failed":     n_failed,
    }
