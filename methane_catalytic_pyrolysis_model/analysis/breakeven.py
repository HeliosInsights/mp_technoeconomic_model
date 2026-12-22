"""
Break-even steel price and the levers that move it (2026-12-21).

The investment case is presented as a break-even price with its levers, not
as an NPV at an assumed price (STEEL_PRICE_EVIDENCE_2026-12.md):

* `breakeven_prices` — the selling price at which the project covers its
  costs, on two bases:
    - LCOP: real, pre-tax levelised cost at the model discount rate. This is
      the headline break-even.
    - DCF: the realised price (incl. any premium) at which the after-tax DCF
      has NPV = 0. The DCF escalates at 2 %/yr, taxes at 30 % and counts its
      2 construction years inside the life, so it is not on the LCOP basis
      (review item 3, open) — shown for reference.
* `lever_waterfall` — applies levers cumulatively from the current defaults
  and reports each step's effect on LCOP. Each lever is tagged with whether it
  is specific to methane pyrolysis or common to every DRI route, because only
  the former says anything about the pyrolysis method itself.
* `downside_risks` — single cost-raising scenarios against the base.

`runner` is any callable taking IntegratedSystemConfig keyword overrides and
returning a model result; the dashboard passes its cached `run_model`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from scipy.optimize import brentq

from methane_catalytic_pyrolysis_model.constants.economic import (
    NG_PRICE_WA_AUD_PER_GJ,
    STEEL_PRICE_BILLET_AUD_PER_T,
)
from methane_catalytic_pyrolysis_model.integration.enhanced_analysis import run_dcf
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemConfig,
    IntegratedSystemController,
)

Runner = Callable[..., Dict[str, Any]]

# Scope tags for levers.
MP_SPECIFIC = "pyrolysis-specific"
ALL_H2_DRI = "all hydrogen-DRI routes"
ALL_DRI = "all DRI routes"
POLICY = "policy (all low-carbon routes)"
GAS_ROUTES = "gas routes (MP uses ~1.5× gas DRI's gas)"


def default_runner(**kw) -> Dict[str, Any]:
    return IntegratedSystemController(IntegratedSystemConfig(**kw)).run()


@dataclass
class Lever:
    key: str
    label: str
    overrides: Dict[str, Any]
    scope: str
    source: str


# Cost-reducing levers, applied in this order. Values are sourced; see the
# `source` field and the research notes it names.
DEFAULT_LEVERS: List[Lever] = [
    Lever("safeguard", "Safeguard credits on (A$38/t CO₂e)",
          {"include_carbon_credit": True}, POLICY,
          "economics/safeguard.py; SMC ~A$38 (2026)"),
    Lever("gas", f"Gas A$11.5 → A${NG_PRICE_WA_AUD_PER_GJ:g}/GJ (WA contract level)",
          {"ng_price_usd_per_gj": NG_PRICE_WA_AUD_PER_GJ}, GAS_ROUTES,
          "GAS_PRICE_EVIDENCE_2026-12.md. Gas DRI gains too, but MP uses ~1.5× more gas per t"),
    Lever("graphite", "Graphite: 2 % battery-grade at A$1,600/t net of purification",
          {"graphite_battery_fraction": 0.02, "graphite_price_battery_usd_per_t": 1600.0},
          MP_SPECIFIC,
          "COMMERCIAL_COST_EVIDENCE.md: spherical US$1,575-1,900 less ≥US$450 purification, few kt/yr"),
    Lever("renewables", "Renewables at GenCost 2030 (A$2.00M/MW)",
          {"capex_renewable_usd_m_per_mw": 2.00}, ALL_H2_DRI,
          "CSIRO GenCost 2026-27 draft, Apx Table B.1, 2030"),
    Lever("ore", "DR pellets A$200 → A$162/t (own magnetite at cash cost)",
          {"iron_ore_usd_per_t": 162.0}, ALL_DRI,
          "SA Green Iron Study AISC; a vertical-integration effect the study advises against"),
]

# Cost-raising scenarios, each applied alone to the base.
DEFAULT_RISKS: List[Lever] = [
    Lever("foak", "Pyrolysis FOAK ×1.3", {"foak_capex_multiplier_hazer": 1.3}, MP_SPECIFIC,
          "CDP +29 % over budget"),
    Lever("licence", "Licence fee A$75M per 40 kt/yr H₂",
          {"licence_fee_aud_m_per_kt_h2": 1.875}, MP_SPECIFIC,
          "Hazer CEO remark, A$50-100M per 30-50 kt [company aspiration]"),
    Lever("gas_high", "Gas A$14.3/GJ (ACCC 2026-27 long-term upper)",
          {"ng_price_usd_per_gj": 14.3}, GAS_ROUTES, "ACCC, H1 2026"),
    Lever("wacc", "Discount rate 10 % (FOAK risk premium)",
          {"discount_rate": 0.10}, ALL_DRI, "AEMO/GenCost range"),
    Lever("induction", "Induction efficiency 0.75 (was 0.90)",
          {"mp_induction_efficiency": 0.75}, MP_SPECIFIC, "patents/vendor notes 60-90 %"),
]


def _lcop(res: Dict[str, Any]) -> float:
    return res["economics"]["LCOP_steel_usd_per_t"]


def dcf_breakeven_price(res: Dict[str, Any], cfg: IntegratedSystemConfig) -> Optional[float]:
    """Realised steel price (A$/t, incl. premium) at which the DCF NPV is zero."""
    ec = res["economics"]
    t = cfg.steel_tpy

    def npv(p: float) -> float:
        return run_dcf(ec, cfg, t, steel_revenue_usd_yr=p * t).get_npv()

    lo, hi = 0.0, 10_000.0
    if npv(lo) > 0 or npv(hi) < 0:
        return None
    return brentq(npv, lo, hi, xtol=0.01)


def breakeven_prices(base_kwargs: Optional[Dict[str, Any]] = None,
                     runner: Runner = default_runner) -> Dict[str, Any]:
    """Break-even prices and what they mean against the price references."""
    kw = dict(base_kwargs or {})
    cfg = IntegratedSystemConfig(**kw)
    res = runner(**kw)
    ec, em = res["economics"], res["emissions"]
    lcop = _lcop(res)
    credit_per_t = ec["carbon_credit_revenue_usd_m_yr"] * 1e6 / cfg.steel_tpy
    lcop_pre_credit = lcop + credit_per_t
    billet = cfg.steel_price_usd_per_t
    realised = billet + cfg.green_premium_aud_per_t

    # Safeguard price that closes the gap to billet with no premium. The
    # levelised credit is linear in the SMC price.
    sg_per_t_at_price = em.get("safeguard_levelised_aud_per_t_steel", 0.0)
    smc_needed = None
    if sg_per_t_at_price > 0 and cfg.carbon_credit_usd_per_t > 0:
        per_dollar = sg_per_t_at_price / cfg.carbon_credit_usd_per_t
        smc_needed = max(lcop_pre_credit - billet, 0.0) / per_dollar

    return {
        "lcop": lcop,
        "lcop_pre_credit": lcop_pre_credit,
        "dcf_breakeven": dcf_breakeven_price(res, cfg),
        "billet_price": billet,
        "green_premium": cfg.green_premium_aud_per_t,
        "realised_price": realised,
        "premium_needed_over_billet": lcop - billet,
        "margin_at_realised_price": realised - lcop,
        "smc_price_to_break_even_at_billet": smc_needed,
        "safeguard_levelised_per_t": sg_per_t_at_price,
        "bfbof_benchmark": res["green_premium"]["bfbof_baseline_usd_per_t"],
        "npv_usd_m": ec["npv_usd_m"],
        "irr_pct": ec["irr_pct"],
    }


def lever_waterfall(base_kwargs: Optional[Dict[str, Any]] = None,
                    levers: Optional[List[Lever]] = None,
                    runner: Runner = default_runner,
                    scale_to_tpy: Optional[float] = None) -> List[Dict[str, Any]]:
    """Apply levers cumulatively; each row carries LCOP after the step and the
    step's change. The first row is the base. `scale_to_tpy`, if larger than
    the base scale, adds a final scale step (common to all routes)."""
    kw = dict(base_kwargs or {})
    levers = list(DEFAULT_LEVERS if levers is None else levers)
    base_tpy = kw.get("steel_tpy", IntegratedSystemConfig().steel_tpy)
    if scale_to_tpy and scale_to_tpy > base_tpy:
        levers.append(Lever("scale", f"Scale {base_tpy/1e3:,.0f} → {scale_to_tpy/1e3:,.0f} kt/yr",
                            {"steel_tpy": scale_to_tpy}, ALL_DRI,
                            "NLR exponents; Whyalla AIP 1.5-1.6 Mtpa"))
    prev = _lcop(runner(**kw))
    rows = [{"key": "base", "label": "Base case", "lcop": prev, "delta": 0.0,
             "scope": "", "source": ""}]
    for lv in levers:
        kw.update(lv.overrides)
        now = _lcop(runner(**kw))
        rows.append({"key": lv.key, "label": lv.label, "lcop": now, "delta": now - prev,
                     "scope": lv.scope, "source": lv.source})
        prev = now
    return rows


def downside_risks(base_kwargs: Optional[Dict[str, Any]] = None,
                   risks: Optional[List[Lever]] = None,
                   runner: Runner = default_runner) -> List[Dict[str, Any]]:
    """Each risk alone against the base: LCOP and its change."""
    kw = dict(base_kwargs or {})
    base = _lcop(runner(**kw))
    out = []
    for lv in (DEFAULT_RISKS if risks is None else risks):
        now = _lcop(runner(**{**kw, **lv.overrides}))
        out.append({"key": lv.key, "label": lv.label, "lcop": now, "delta": now - base,
                    "scope": lv.scope, "source": lv.source})
    return out
