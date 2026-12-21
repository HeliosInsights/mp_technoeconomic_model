"""
Like-for-like steelmaking route comparison: what does methane pyrolysis
specifically add or save?

Every DRI route needs the same iron units, shaft, EAF, site and power. Loading the
whole steel cost onto methane pyrolysis makes it look expensive for reasons that
apply to every route. This module splits the integrated model's own LCOP into:

  common block   — identical for every DRI route: DR pellets, DRI shaft and EAF
                   capital (+ O&M), EAF electricity, steel consumables, labour,
                   EAF injection carbon;
  reduction block — how the iron is reduced: the reductant supply, the shaft's
                   process heat, and the shaft's auxiliary electricity.

Then it rebuilds the reduction block for the other routes on the same basis
(same site, same gas and power prices, same capital charge):

  gas_dri      — conventional natural-gas DRI (Midrex/Energiron-type, reformer
                 inside the DRI module), EAF.
  mp_dri       — the model: methane-pyrolysis hydrogen, H2-DRI, EAF.
  electrolysis — electrolytic hydrogen, H2-DRI, EAF.
  bf_bof       — whole-route benchmark only (different iron units and plant), so
                 it is not decomposed.

The MP route is not rebuilt: its common + reduction blocks reconcile to the
integrated model's LCOP exactly (tested). Costs exclude carbon-credit revenue so
the comparison is on cost alone; abatement cost is the policy question.

Source notes are on `RouteAssumptions` and in
docs/research/ROUTE_COMPARISON_2026-12.md.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any, Dict, Optional

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)
from methane_catalytic_pyrolysis_model.constants.economic import (
    PRICE_BFBOF_STEEL_USD_PER_TONNE,
    BFBOF_CO2_KG_PER_T_STEEL,
    NG_COMBUSTION_KG_CO2E_PER_GJ,
)
from methane_catalytic_pyrolysis_model.constants.physical import CH4_HHV_GJ_PER_KG


@dataclass
class RouteAssumptions:
    """Inputs for the rebuilt routes. A$ unless stated."""

    # Conventional gas DRI. Energiron ≈ 10 GJ NG/t DRI and ≈ 73 kWh/t DRI
    # (EC Innovation Centre for Industrial Transformation); Midrex 2.35 Gcal/t
    # DRI ≈ 9.8 GJ (Midrex, DOE H2@Scale 2018).
    gas_dri_gj_per_t_dri: float = 10.0
    gas_dri_elec_kwh_per_t_dri: float = 73.0

    # Electrolysis. CSIRO GenCost 2026-27 consultation draft, Apx Table B.11,
    # Current policies: alkaline A$4,305/kW (2026), A$3,882/kW (2030); PEM
    # A$4,699 / A$4,237. Specific energy is a literature-typical system figure
    # (GenCost publishes none). Runs on the plant's electricity mix and hours.
    electrolyser_capex_aud_per_kw: float = 4_305.0
    electrolyser_kwh_per_kg: float = 55.0
    # Fixed O&M, fraction of all-in electrolyser CAPEX per year. GenCost gives
    # none for electrolysers; 2 % is the model's former flat rate and inside
    # the IEA 1.5-3 % range.
    electrolyser_fixed_om_fraction: float = 0.02

    # Emission factors, kg CO2-e/GJ — NGA Factors 2026 (DCCEEW).
    # Combustion of pipeline natural gas: 51.53 (Table 2).
    ng_combustion_kg_co2_per_gj: float = NG_COMBUSTION_KG_CO2E_PER_GJ
    # Upstream (Scope 3) gas: None = use the model config's
    # `ng_upstream_kg_co2e_per_gj` (SA non-metro 10.6; WA metro 4.1, Table 6),
    # so every route on a site shares that site's factor.
    upstream_gas_kg_co2e_per_gj: Optional[float] = None

    # BF-BOF whole-route benchmark.
    bfbof_lcop_aud_per_t: float = PRICE_BFBOF_STEEL_USD_PER_TONNE
    bfbof_co2_kg_per_t: float = BFBOF_CO2_KG_PER_T_STEEL


ROUTE_LABELS = {
    "gas_dri": "Gas DRI-EAF (conventional)",
    "mp_dri": "MP-DRI-EAF (methane pyrolysis)",
    "electrolysis": "Electrolytic H₂-DRI-EAF",
    "bf_bof": "BF-BOF (benchmark)",
}


def _crf(r: float, n: int) -> float:
    return r * (1 + r) ** n / ((1 + r) ** n - 1) if r > 0 else 1.0 / n


def compare_routes(
    cfg: Optional[IntegratedSystemConfig] = None,
    assumptions: Optional[RouteAssumptions] = None,
    result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run (or reuse) the integrated model and return the route comparison.

    All per-tonne figures are A$ or kg CO2 per tonne of liquid steel.
    """
    cfg = cfg or IntegratedSystemConfig()
    a = assumptions or RouteAssumptions()
    up_ef = (a.upstream_gas_kg_co2e_per_gj if a.upstream_gas_kg_co2e_per_gj is not None
             else cfg.ng_upstream_kg_co2e_per_gj)
    r = result if result is not None else IntegratedSystemController(cfg).run()

    ec, ef, mf, em = r["economics"], r["energy_flows"], r["mass_flows"], r["emissions"]
    T = cfg.steel_tpy

    # ── Capital charge, on the controller's exact basis ──────────────────────
    crf = _crf(cfg.discount_rate, cfg.project_life_years)
    direct = sum(ec[f"capex_{k}_usd_m"] for k in ("mp_reactor", "dri", "eaf", "tes", "renewable"))
    uplift = ec["total_capex_usd_m"] / direct if direct else 1.0
    # Annuity on the uplifted (contingency + owner's) total, plus each unit's
    # own fixed O&M as the controller books it (per-unit since 2026-12-21).
    def cap_per_t(unit: str) -> float:
        return (ec[f"capex_{unit}_usd_m"] * uplift * crf
                + ec[f"fixed_om_{unit}_usd_m_yr"]) * 1e6 / T

    # ── Electricity cost per MWh, split grid / renewable as the model bills it ─
    re_mwh = ef["renewable_mwh_yr"]
    re_cost_per_mwh = (
        (ec["capex_renewable_usd_m"] * uplift * crf + ec["fixed_om_renewable_usd_m_yr"])
        * 1e6 / re_mwh if re_mwh else 0.0
    )
    grid_price = cfg.electricity_price_usd_per_mwh
    f_re = cfg.renewable_fraction
    consumer_mwh_cost = f_re * re_cost_per_mwh + (1 - f_re) * grid_price  # A$/MWh
    grid_ef = cfg.grid_emissions_kg_co2_per_mwh

    def consumer_elec(mwh_yr: float) -> tuple[float, float]:
        """(A$/t, kg CO2/t) for a consumer load billed RE/grid by renewable_fraction."""
        return mwh_yr * consumer_mwh_cost / T, mwh_yr * (1 - f_re) * grid_ef / T

    # TES charging is wholly renewable in the model (no grid share, no Scope 2).
    tes_charge_cost_per_t = ef.get("tes_charge_mwh_yr", 0.0) * re_cost_per_mwh / T

    # ── Common block ─────────────────────────────────────────────────────────
    eaf_elec_cost, eaf_elec_co2 = consumer_elec(ef["eaf_elec_mwh_yr"])
    common = {
        "Iron ore (DR pellets)": ec["iron_ore_cost_usd_m_yr"] * 1e6 / T,
        "DRI shaft capital + O&M": cap_per_t("dri"),
        "EAF capital + O&M": cap_per_t("eaf"),
        "EAF electricity": eaf_elec_cost,
        "Steel consumables": ec["steel_consumables_usd_m_yr"] * 1e6 / T,
        "Labour": ec["labour_usd_m_yr"] * 1e6 / T,
        "EAF injection carbon": ec["eaf_carbon_cost_usd_m_yr"] * 1e6 / T,
    }
    common_co2 = {
        "EAF direct (electrode + injection carbon)": em["eaf_scope1_kg_co2_per_t_steel"],
        "EAF electricity (grid share)": eaf_elec_co2,
        "Ore pelletising (upstream)": em["pellet_upstream_kg_co2_per_t_steel"],
    }

    # ── H2-DRI shaft heat block (shared by both hydrogen routes) ─────────────
    dri_aux_cost, dri_aux_co2 = consumer_elec(ef["dri_aux_elec_mwh_yr"])
    dri_heat_cost, dri_heat_co2 = consumer_elec(ef.get("process_heat_resistive_elec_mwh_yr", 0.0))
    h2_shaft = {
        "Shaft auxiliaries (electricity)": dri_aux_cost,
        "Shaft process heat (electric + TES)": dri_heat_cost + tes_charge_cost_per_t
        + cap_per_t("tes"),
    }
    h2_shaft_co2 = dri_aux_co2 + dri_heat_co2

    # ── MP reduction block (from the model itself) ───────────────────────────
    mp_ind_cost, mp_ind_co2 = consumer_elec(ef.get("mp_induction_elec_mwh_yr", 0.0))
    mp_aux_cost, mp_aux_co2 = consumer_elec(ef["mp_aux_elec_mwh_yr"])
    gas_gj_mp = mf["ch4_feed_tpy"] * 1000 * CH4_HHV_GJ_PER_KG / T
    mp_block = {
        "Natural gas": ec["ng_cost_usd_m_yr"] * 1e6 / T,
        "Pyrolysis plant capital + O&M": cap_per_t("mp_reactor"),
        "Pyrolysis electricity (heat + auxiliaries)": mp_ind_cost + mp_aux_cost,
        "Catalyst ore": ec["catalyst_cost_usd_m_yr"] * 1e6 / T,
        **h2_shaft,
        "Graphite revenue": -ec["graphite_revenue_usd_m_yr"] * 1e6 / T,
    }
    mp_co2 = {
        "Reduction (process CO2)": 0.0,  # carbon leaves as graphite; purge CO2 not booked (open item)
        "Electricity (grid share)": mp_ind_co2 + mp_aux_co2 + h2_shaft_co2,
        "Upstream gas": gas_gj_mp * up_ef,
    }

    # ── Gas DRI reduction block (rebuilt) ────────────────────────────────────
    dri_t = mf["dri_tpy"] / T
    gas_gj_dri = a.gas_dri_gj_per_t_dri * dri_t
    gdri_elec_cost, gdri_elec_co2 = consumer_elec(a.gas_dri_elec_kwh_per_t_dri * dri_t * T / 1000)
    gas_block = {
        "Natural gas": gas_gj_dri * cfg.ng_price_usd_per_gj,
        "Shaft auxiliaries (electricity)": gdri_elec_cost,
    }
    gas_co2 = {
        "Reduction (process CO2)": gas_gj_dri * a.ng_combustion_kg_co2_per_gj,
        "Electricity (grid share)": gdri_elec_co2,
        "Upstream gas": gas_gj_dri * up_ef,
    }

    # ── Electrolysis reduction block (rebuilt) ───────────────────────────────
    h2_kg_yr = mf["h2_for_dri_tpy"] * 1000
    elz_mwh_yr = h2_kg_yr * a.electrolyser_kwh_per_kg / 1000
    elz_kw = elz_mwh_yr * 1000 / cfg.operating_hours
    elz_elec_cost, elz_elec_co2 = consumer_elec(elz_mwh_yr)
    elz_block = {
        "Electrolyser capital + O&M": elz_kw * a.electrolyser_capex_aud_per_kw * uplift
                                      * (crf + a.electrolyser_fixed_om_fraction) / T,
        "Electrolyser electricity": elz_elec_cost,
        **h2_shaft,
    }
    elz_co2 = {
        "Reduction (process CO2)": 0.0,
        "Electricity (grid share)": elz_elec_co2 + h2_shaft_co2,
        "Upstream gas": 0.0,
    }

    # ── Assemble ─────────────────────────────────────────────────────────────
    common_total = sum(common.values())
    common_co2_total = sum(common_co2.values())
    credit_per_t = ec.get("carbon_credit_revenue_usd_m_yr", 0.0) * 1e6 / T

    def route(block: dict, co2: dict) -> dict:
        red = sum(block.values())
        co2_ex_up = common_co2_total + co2["Reduction (process CO2)"] + co2["Electricity (grid share)"]
        return {
            "reduction_block": block,
            "reduction_total": red,
            "lcop": common_total + red,
            "co2_breakdown": co2,
            # Cradle-to-gate incl. upstream gas — the model's comparison basis and
            # the worldsteel CO2-indicator boundary (since 2026-12-21).
            "co2_kg_per_t": co2_ex_up + co2["Upstream gas"],
            "co2_kg_per_t_ex_upstream_gas": co2_ex_up,
        }

    routes = {
        "gas_dri": route(gas_block, gas_co2),
        "mp_dri": route(mp_block, mp_co2),
        "electrolysis": route(elz_block, elz_co2),
    }
    routes["bf_bof"] = {
        "reduction_block": {}, "reduction_total": None,
        "lcop": a.bfbof_lcop_aud_per_t,
        "co2_breakdown": {}, "co2_kg_per_t": a.bfbof_co2_kg_per_t,
        "co2_kg_per_t_ex_upstream_gas": a.bfbof_co2_kg_per_t,
    }

    def abatement(route_key: str, ref_key: str, upstream: bool) -> Optional[float]:
        k = "co2_kg_per_t" if upstream else "co2_kg_per_t_ex_upstream_gas"
        d_co2 = (routes[ref_key][k] - routes[route_key][k]) / 1000
        if d_co2 <= 0:
            return None
        return (routes[route_key]["lcop"] - routes[ref_key]["lcop"]) / d_co2

    for key in routes:
        routes[key]["label"] = ROUTE_LABELS[key]
        routes[key]["abatement_vs_gas_dri"] = abatement(key, "gas_dri", True) if key != "gas_dri" else None
        routes[key]["abatement_vs_gas_dri_ex_upstream"] = (
            abatement(key, "gas_dri", False) if key != "gas_dri" else None
        )
        routes[key]["abatement_vs_bf_bof"] = abatement(key, "bf_bof", True) if key != "bf_bof" else None

    return {
        "routes": routes,
        "common_block": common,
        "common_total": common_total,
        "common_co2": common_co2,
        "reconciliation": {
            # MP route rebuilt from parts vs the model's LCOP, excluding carbon credits.
            "model_lcop_ex_credit": ec["LCOP_steel_usd_per_t"] + credit_per_t,
            "rebuilt_mp_lcop": routes["mp_dri"]["lcop"],
        },
        "basis": {
            "steel_tpy": T,
            "crf": crf,
            "capital_uplift": uplift,
            "fixed_om_fraction": r["config"]["fixed_om_fraction"],  # blended
            "fixed_om_fraction_mp": r["config"]["fixed_om_fraction_mp"],
            "fixed_om_fraction_steel": r["config"]["fixed_om_fraction_steel"],
            "renewable_cost_aud_per_mwh": re_cost_per_mwh,
            "consumer_electricity_aud_per_mwh": consumer_mwh_cost,
            "gas_gj_per_t_steel": {"mp_dri": gas_gj_mp, "gas_dri": gas_gj_dri},
            "h2_kg_per_t_steel": h2_kg_yr / T,
            "electrolyser_mw": elz_kw / 1000,
        },
        "assumptions": {**asdict(a), "upstream_gas_kg_co2e_per_gj": up_ef},
    }
