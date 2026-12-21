"""
Page 5 — Like-for-like route comparison.

What does methane pyrolysis specifically add or save? Every DRI route needs the
same iron units, shaft, EAF, site and power, so those are shown once as a common
block. Only the reduction block — how the iron is reduced — differs. Built by
`methane_catalytic_pyrolysis_model.analysis.route_comparison`.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, chart_layout, HEATING_MODE_KEY
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_indicator)
from methane_catalytic_pyrolysis_model.integration.system_controller import IntegratedSystemConfig
from methane_catalytic_pyrolysis_model.analysis.route_comparison import (
    compare_routes, RouteAssumptions, ROUTE_LABELS,
)

st.set_page_config(page_title="Route Comparison", layout="wide")
inject_theme()
st.title("Route Comparison — what methane pyrolysis specifically adds")

st.markdown(
    "Every DRI route needs the same iron ore, DRI shaft, electric arc furnace, site and "
    "power. Those costs are shown once, as a **common block**. Only the **reduction "
    "block** — how the iron is reduced — differs between routes, so the gap between "
    "the bars is the specific cost of each way of making the reducing gas. All routes "
    "use the same gas and power prices, capital charge and plant scale. Costs exclude "
    "carbon-credit revenue; the abatement cost below is the policy question."
)

with st.sidebar:
    st.header("Route comparison")
    steel_tpy = steel_scale_slider()
    st.divider()
    ore_type = iron_ore_type_indicator()
    rtype = reactor_type_indicator()

kwargs = dict(steel_tpy=steel_tpy, ore_type=ore_type, mp_reactor_type=rtype)
r = run_model(**kwargs)
cfg = IntegratedSystemConfig(
    **kwargs, **{HEATING_MODE_KEY: st.session_state.get(HEATING_MODE_KEY, "induction")}
)
a = RouteAssumptions()
out = compare_routes(cfg, a, result=r)
routes = out["routes"]
order = ["bf_bof", "gas_dri", "mp_dri", "electrolysis"]

with st.sidebar:
    st.divider()
    st.subheader("Assumptions (read-only)")
    b = out["basis"]
    st.caption(
        f"• Gas: **A${cfg.ng_price_usd_per_gj:.1f}/GJ** — MP uses "
        f"{b['gas_gj_per_t_steel']['mp_dri']:.1f} GJ/t steel, gas DRI "
        f"{b['gas_gj_per_t_steel']['gas_dri']:.1f}  \n"
        f"• Iron ore (DR pellet): **A${cfg.iron_ore_usd_per_t:.0f}/t**  \n"
        f"• Electricity (RE {cfg.renewable_fraction:.0%} + grid): "
        f"**A${b['consumer_electricity_aud_per_mwh']:.0f}/MWh**  \n"
        f"• Renewables: A${cfg.capex_renewable_usd_m_per_mw:.2f}M/MW (GenCost 2026-27)  \n"
        f"• Electrolyser: **A${a.electrolyser_capex_aud_per_kw:,.0f}/kW** alkaline (GenCost "
        f"2026-27, 2026), {a.electrolyser_kwh_per_kg:.0f} kWh/kg, "
        f"{b['electrolyser_mw']:,.0f} MW  \n"
        f"• Gas DRI: {a.gas_dri_gj_per_t_dri:.1f} GJ/t DRI, {a.gas_dri_elec_kwh_per_t_dri:.0f} kWh/t DRI  \n"
        f"• Gas combustion {a.ng_combustion_kg_co2_per_gj:.2f} kg CO₂e/GJ; upstream gas "
        f"{out['assumptions']['upstream_gas_kg_co2e_per_gj']:.1f} kg CO₂e/GJ (NGA 2026 Scope 3)  \n"
        f"• Capital: CRF {b['crf']:.3f} × uplift {b['capital_uplift']:.2f} + "
        f"O&M {b['fixed_om_fraction_mp']:.0%} pyrolysis, {b['fixed_om_fraction_steel']:.0%} steel, "
        f"GenCost per-kW for renewables  \n"
        f"• BF-BOF: A${a.bfbof_lcop_aud_per_t:,.0f}/t, {a.bfbof_co2_kg_per_t:,.0f} kg CO₂/t (whole route)"
    )

# ── Headline metrics ──────────────────────────────────────────────────────────
cols = st.columns(4)
mp = routes["mp_dri"]
for col, key in zip(cols, order):
    v = routes[key]
    delta = None if key == "mp_dri" else f"MP {mp['lcop'] - v['lcop']:+,.0f}/t"
    col.metric(v["label"], f"A${v['lcop']:,.0f}/t", delta=delta, delta_color="off",
               help=f"{v['co2_kg_per_t']:,.0f} kg CO₂/t cradle-to-gate")

# ── Stacked cost chart ────────────────────────────────────────────────────────
st.subheader("Cost per tonne of steel: common block + reduction block")
fig = go.Figure()
dri_keys = ["gas_dri", "mp_dri", "electrolysis"]
labels = [routes[k]["label"] for k in dri_keys]
fig.add_bar(x=labels, y=[out["common_total"]] * 3, name="Common block (ore, shaft, EAF, …)",
            marker_color="#B0BEC5")
items = []
for k in dri_keys:
    for name in routes[k]["reduction_block"]:
        if name not in items:
            items.append(name)
palette = ["#13293D", "#E07A5F", "#3D405B", "#81B29A", "#F2CC8F", "#6D597A", "#B56576", "#2A9D8F"]
for i, name in enumerate(items):
    fig.add_bar(x=labels, y=[routes[k]["reduction_block"].get(name, 0.0) for k in dri_keys],
                name=name, marker_color=palette[i % len(palette)])
fig.add_hline(y=routes["bf_bof"]["lcop"], line_dash="dash", line_color="#555",
              annotation_text=f"BF-BOF A${routes['bf_bof']['lcop']:,.0f}/t")
fig.update_layout(**chart_layout(height=460), barmode="relative",
                  yaxis_title="A$ per tonne of steel")
st.plotly_chart(fig, width="stretch")

# ── Reduction block table ─────────────────────────────────────────────────────
st.subheader("The reduction block, line by line (A$/t steel)")
rows = []
for name in items:
    rows.append({"Item": name, **{routes[k]["label"]: routes[k]["reduction_block"].get(name, 0.0)
                                  for k in dri_keys}})
rows.append({"Item": "Reduction block total", **{routes[k]["label"]: routes[k]["reduction_total"]
                                                 for k in dri_keys}})
rows.append({"Item": "Common block", **{routes[k]["label"]: out["common_total"] for k in dri_keys}})
rows.append({"Item": "LCOP", **{routes[k]["label"]: routes[k]["lcop"] for k in dri_keys}})
st.dataframe(pd.DataFrame(rows).set_index("Item").style.format("{:,.0f}"), width="stretch")

# ── Emissions and abatement ───────────────────────────────────────────────────
st.subheader("Emissions and the cost of abatement")
fmt = lambda x: "—" if x is None else f"A${x:,.0f}"
em_rows = []
for k in order:
    v = routes[k]
    em_rows.append({
        "Route": v["label"],
        "LCOP (A$/t)": f"{v['lcop']:,.0f}",
        "CO₂e cradle-to-gate (kg/t)": f"{v['co2_kg_per_t']:,.0f}",
        "CO₂e excl. upstream gas (kg/t)": f"{v['co2_kg_per_t_ex_upstream_gas']:,.0f}",
        "A$/t CO₂ vs gas DRI": fmt(v["abatement_vs_gas_dri"]),
        "A$/t CO₂ vs gas DRI, excl. upstream": fmt(v["abatement_vs_gas_dri_ex_upstream"]),
        "A$/t CO₂ vs BF-BOF": fmt(v["abatement_vs_bf_bof"]),
    })
st.table(pd.DataFrame(em_rows).set_index("Route"))
st.caption(
    "Abatement cost = (LCOP of the route − LCOP of the reference) ÷ CO₂ avoided. A negative "
    "value means the route is cheaper *and* cleaner. BF-BOF is a whole-route benchmark "
    "(worldsteel 2025 CO₂ intensity; GEI US$536/t converted), not rebuilt on this site. "
    "Cradle-to-gate includes upstream natural gas (NGA 2026 Scope 3), matching the "
    "worldsteel indicator, which counts upstream emissions of purchased fuels."
)

with st.expander("Caveats — read before quoting these numbers"):
    st.markdown(
        "- **One DRI capital rate for every route.** The core DRI plant — shaft, reformer *or* gas "
        "heater, compressors — has similar base cost for natural-gas or hydrogen operation "
        "(IECC Berkeley 2025), so gas DRI and the H₂ routes share it. Hydrogen storage and "
        "buffering are not costed for the H₂ routes.\n"
        "- **Upstream gas uses the inventory factor** (NGA 2026, ~0.5 % leakage basis). Independent "
        "studies argue for higher leakage; MP burns ~50 % more gas than gas DRI, so a higher factor "
        "narrows its advantage.\n"
        "- **Electrolysis runs flat** at the plant's annual RE/grid mix — no hourly matching, "
        "storage or stack replacement.\n"
        "- **MP purge CO₂** is not yet booked in the integrated route (open item)."
    )
