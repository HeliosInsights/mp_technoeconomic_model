"""
Page 8 — Regional techno-economic comparison.
Green steel LCOP vs regional BF-BOF (or NG-DRI-EAF) across five key markets,
with all feedstock, energy, carbon, and RE inputs adjusted per region.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go
import numpy as np

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, chart_layout
from app.utils.regional_configs import REGIONS, get_bfbof_total, get_green_inputs, get_reference_co2_t_per_t
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_indicator)

st.set_page_config(page_title="Regional Comparison", layout="wide")
inject_theme()
st.title("Regional Techno-Economic Comparison")

st.markdown("""
Green steel economics vary enormously by region — driven by gas price, carbon policy,
ore logistics, labour, and renewable resource quality.

Each region uses **its own feedstock prices, electricity cost, RE capacity factor,
and carbon price**. The BF-BOF (or NG-DRI-EAF) baseline is also independently
calibrated per region.

*Sources: Steelonthenet (2026) Production Costs for the Global Steel Industry;
TransitionZero (2022) Global Steel Production Costs Analysis;
IEA (2020) Iron and Steel Technology Roadmap, OECD Publishing.*
""")

# ── Region selector ────────────────────────────────────────────────────────────
all_regions = list(REGIONS.keys())
selected = st.multiselect(
    "Select regions to compare",
    options=all_regions,
    default=all_regions,
)

with st.sidebar:
    st.subheader("Plant scale")
    _steel_tpy = steel_scale_slider()
    st.divider()
    _ore_type = iron_ore_type_indicator()
    _rtype = reactor_type_indicator()

if not selected:
    st.warning("Select at least one region.")
    st.stop()

st.divider()

# ── Run model for each selected region ────────────────────────────────────────
with st.spinner("Running regional models…"):
    results = {}
    for region in selected:
        inputs = get_green_inputs(region)
        inputs['mp_reactor_type'] = _rtype
        inputs.setdefault('steel_tpy', _steel_tpy)
        inputs.setdefault('ore_type', _ore_type)
        results[region] = run_model(**inputs)

# ── KPI comparison banner ─────────────────────────────────────────────────────
st.subheader("Key Metrics by Region")
cols = st.columns(len(selected))
for col, region in zip(cols, selected):
    r = results[region]
    e = r["economics"]
    bfbof_total = get_bfbof_total(region)
    green_premium = e["LCOP_steel_usd_per_t"] - bfbof_total
    ref_route = REGIONS[region]["reference_route"]
    with col:
        st.markdown(f"#### {REGIONS[region]['flag']} {REGIONS[region]['label']}")
        st.metric("Green Steel LCOP", f"${e['LCOP_steel_usd_per_t']:.0f}/t")
        st.metric(
            f"{ref_route} baseline",
            f"${bfbof_total:.0f}/t",
            delta=f"{'−' if green_premium < 0 else '+'}${abs(green_premium):.0f}/t green premium",
            delta_color="inverse",
        )
        st.caption(REGIONS[region]["context"])

st.divider()

# ── Side-by-side: BF-BOF stacks vs Green LCOP ─────────────────────────────────
col_l, col_r = st.columns(2)

# Colour palette for BF-BOF components (consistent across regions)
BFBOF_COMPONENT_COLOURS = {
    "Iron ore & sinter":    "#6E2C00",
    "Iron ore (DR-grade)":  "#6E2C00",
    "Coking coal & coke":   "#4D4D4D",
    "Natural gas (DRI)":    "#E67E22",
    "Flux & alloys":        "#AAB7B8",
    "Energy (gas/elec)":    "#717D7E",
    "Energy (elec)":        "#F4D03F",
    "Labour":               "#884EA0",
    "Maintenance":          "#616A6B",
    "CAPEX (annualised)":   "#2C3E50",
    "Carbon cost":          "#C0392B",
}

with col_l:
    st.subheader("Reference Route Cost Stack by Region")
    fig_bf = go.Figure()
    for region in selected:
        bfbof = REGIONS[region]["bfbof"]
        ref_label = f"{REGIONS[region]['flag']} {region}"
        bottom = 0
        for component, val in bfbof.items():
            colour = BFBOF_COMPONENT_COLOURS.get(component, "#95A5A6")
            fig_bf.add_trace(go.Bar(
                name=component,
                x=[ref_label],
                y=[val],
                base=bottom,
                marker_color=colour,
                text=f"${val}" if val >= 20 else "",
                textposition="inside",
                insidetextanchor="middle",
                showlegend=(region == selected[0]),  # legend once only
            ))
            bottom += val

    fig_bf.update_layout(**chart_layout(
        title="BF-BOF / reference route production cost ($/t steel)",
        yaxis=dict(title="$/t steel", gridcolor="#EEEEEE", automargin=True,
                   tickprefix="$"),
        barmode="stack",
        height=500,
        margin=dict(t=70, b=130, l=70, r=20),
        legend=dict(orientation="h", y=-0.30, font=dict(size=10)),
    ))
    st.plotly_chart(fig_bf, width="stretch")

with col_r:
    st.subheader("Green Steel LCOP vs Reference Route")

    GREEN_COMPONENTS = [
        ("CAPEX (annualised)",  "capex_colours"),
        ("Fixed O&M",           "#884EA0"),
        ("Iron ore",            "#6E2C00"),
        ("Natural gas",         "#E67E22"),
        ("Grid electricity",    "#F4D03F"),
        ("Graphite revenue",    "#27AE60"),
        ("Carbon credits",      "#1E8449"),
    ]
    CAPEX_COLOURS = ["#1A5276", "#2471A3", "#2E86C1", "#5DADE2"]

    fig_green = go.Figure()
    CRF = 0.08 * (1.08**20) / ((1.08**20) - 1)

    for region in selected:
        r  = results[region]
        e  = r["economics"]
        S  = r["config"]["steel_tpy"]
        reg_inputs = get_green_inputs(region)
        regional_crf = (
            reg_inputs.get("discount_rate", 0.08)
            * (1 + reg_inputs.get("discount_rate", 0.08))**20
            / ((1 + reg_inputs.get("discount_rate", 0.08))**20 - 1)
        )
        def pt(x_m): return x_m * 1e6 / S

        components = {
            "EAF CAPEX":           pt(e["capex_eaf_usd_m"])    * regional_crf,
            "DRI CAPEX":           pt(e["capex_dri_usd_m"])    * regional_crf,
            "Pyrolysis CAPEX":     pt(e["capex_mp_reactor_usd_m"])  * regional_crf,
            "RE + TES CAPEX":      pt(e["capex_renewable_usd_m"] + e["capex_tes_usd_m"]) * regional_crf,
            "Fixed O&M":           pt(e["fixed_om_usd_m_yr"]),
            "Iron ore":            pt(e["iron_ore_cost_usd_m_yr"]),
            "Natural gas":         pt(e["ng_cost_usd_m_yr"]),
            "Grid electricity":    pt(e["elec_cost_usd_m_yr"]),
            "Graphite revenue":   -pt(e["graphite_revenue_usd_m_yr"]),
            "Carbon credits":     -pt(e["carbon_credit_revenue_usd_m_yr"]),
        }
        comp_colours = CAPEX_COLOURS + [
            "#884EA0", "#6E2C00", "#E67E22", "#F4D03F", "#27AE60", "#1E8449"
        ]

        reg_label = f"{REGIONS[region]['flag']} {region}"
        bottom = 0
        for (lbl, val), colour in zip(components.items(), comp_colours):
            is_credit = val < 0
            base_val = bottom + val if is_credit else bottom
            fig_green.add_trace(go.Bar(
                name=lbl,
                x=[reg_label],
                y=[abs(val)],
                base=base_val,
                marker_color=colour,
                marker_pattern_shape="/" if is_credit else "",
                text=f"${abs(val):.0f}" if abs(val) >= 15 else "",
                textposition="inside",
                insidetextanchor="middle",
                showlegend=(region == selected[0]),
            ))
            bottom += val

        # LCOP marker line per region
        fig_green.add_trace(go.Scatter(
            x=[reg_label],
            y=[e["LCOP_steel_usd_per_t"]],
            mode="markers+text",
            marker=dict(symbol="line-ew", size=20, color="#C0392B",
                        line=dict(color="#C0392B", width=2)),
            text=[f"${e['LCOP_steel_usd_per_t']:.0f}"],
            textposition="top center",
            showlegend=(region == selected[0]),
            name="Green LCOP",
        ))

    fig_green.update_layout(**chart_layout(
        title="Green steel cost components by region ($/t steel)",
        yaxis=dict(title="$/t steel", gridcolor="#EEEEEE", automargin=True,
                   tickprefix="$"),
        barmode="stack",
        height=500,
        margin=dict(t=70, b=130, l=70, r=20),
        legend=dict(orientation="h", y=-0.30, font=dict(size=10)),
    ))
    st.plotly_chart(fig_green, width="stretch")

st.divider()

# ── Green premium / discount chart ────────────────────────────────────────────
st.subheader("Green Premium vs Reference Route")

premiums   = []
reg_labels = []
bar_cols   = []
for region in selected:
    e = results[region]["economics"]
    bfbof_total = get_bfbof_total(region)
    premium = e["LCOP_steel_usd_per_t"] - bfbof_total
    premiums.append(premium)
    reg_labels.append(f"{REGIONS[region]['flag']} {region}")
    bar_cols.append("#27AE60" if premium <= 0 else "#C0392B")

fig_prem = go.Figure(go.Bar(
    x=premiums,
    y=reg_labels,
    orientation="h",
    marker_color=bar_cols,
    text=[f"{'−' if p < 0 else '+'}${abs(p):.0f}/t" for p in premiums],
    textposition="outside",
))
fig_prem.add_vline(x=0, line_color="#333", line_width=1.5)
fig_prem.update_layout(**chart_layout(
    title="Green premium (+) or green discount (−) vs regional reference route",
    xaxis=dict(title="$/t steel vs reference route", gridcolor="#EEEEEE",
               tickprefix="$", automargin=True),
    yaxis=dict(automargin=True, tickfont=dict(size=12)),
    height=350,
    margin=dict(t=70, b=60, l=200, r=120),
    showlegend=False,
))
st.plotly_chart(fig_prem, width="stretch")

st.divider()

# ── Break-even carbon price ────────────────────────────────────────────────────
st.subheader("Break-Even Carbon Price — Where Green Steel Becomes Competitive")
st.caption(
    "The additional carbon price (on top of the current level) needed to close "
    "the green premium. CO₂ abatement is region-specific: BF-BOF regions use "
    "their reference-route CO₂ intensity (1.7–2.0 t/t); NG-DRI-EAF regions "
    "(e.g. Middle East) use ~1.05 t/t. Green steel CO₂ is taken from the model."
)

bep_data = []
for region in selected:
    e          = results[region]["economics"]
    em         = results[region]["emissions"]
    bfbof_tot  = get_bfbof_total(region)
    premium    = e["LCOP_steel_usd_per_t"] - bfbof_tot
    current_cr = get_green_inputs(region)["carbon_credit_usd_per_t"]
    # Region-specific abatement: reference route CO₂ minus modelled green steel CO₂
    ref_co2    = get_reference_co2_t_per_t(region)
    green_co2  = em.get("emissions_intensity_kg_co2_per_t_steel", 200.0) / 1_000  # kg → t
    co2_abated = max(ref_co2 - green_co2, 0.1)   # floor at 0.1 t to avoid div/0
    # Break-even additional carbon price = premium / CO2 abated
    extra_needed = max(0.0, premium / co2_abated)
    bep_total    = current_cr + extra_needed
    bep_data.append({
        "region":       f"{REGIONS[region]['flag']} {region}",
        "current_cr":   current_cr,
        "extra_needed": extra_needed,
        "bep_total":    bep_total,
        "co2_abated":   co2_abated,
        "competitive":  premium <= 0,
    })

fig_bep = go.Figure()
# Current carbon price portion
fig_bep.add_trace(go.Bar(
    name="Current carbon credit ($/t CO₂)",
    x=[d["region"] for d in bep_data],
    y=[d["current_cr"] for d in bep_data],
    marker_color="#2980B9",
    text=[f"${d['current_cr']:.0f}" for d in bep_data],
    textposition="inside", insidetextanchor="middle",
))
# Additional carbon price needed
fig_bep.add_trace(go.Bar(
    name="Additional carbon price needed to reach parity",
    x=[d["region"] for d in bep_data],
    y=[d["extra_needed"] for d in bep_data],
    marker_color="#E67E22",
    text=[
        "✅ Competitive now" if d["competitive"] else f"+${d['extra_needed']:.0f}/t"
        for d in bep_data
    ],
    textposition="outside",
    customdata=[[d["co2_abated"]] for d in bep_data],
    hovertemplate=(
        "<b>%{x}</b><br>"
        "Additional carbon price needed: $%{y:.0f}/t CO₂<br>"
        "CO₂ abated vs reference route: %{customdata[0]:.2f} t/t steel"
        "<extra></extra>"
    ),
))

# Reference lines for key policy thresholds
for price, label, colour in [
    (30,  "Current AUS ($30)",  "#AAB7B8"),
    (75,  "EU ETS ($75)",       "#884EA0"),
    (100, "IEA target ($100)",  "#27AE60"),
    (150, "Net-zero scenario",  "#C0392B"),
]:
    fig_bep.add_hline(y=price, line_dash="dot", line_color=colour, line_width=1.2,
                      annotation_text=label, annotation_font_color=colour,
                      annotation_position="right")

fig_bep.update_layout(**chart_layout(
    title="Carbon price required for green steel parity ($/t CO₂)",
    yaxis=dict(title="Carbon price ($/t CO₂)", gridcolor="#EEEEEE",
               automargin=True, tickprefix="$"),
    barmode="stack",
    height=460,
    margin=dict(t=70, b=80, l=80, r=160),
))
st.plotly_chart(fig_bep, width="stretch")

st.divider()

# ── Regional inputs table ──────────────────────────────────────────────────────
with st.expander("Regional input assumptions (click to expand)"):
    import pandas as pd
    rows = []
    for region in selected:
        inp = get_green_inputs(region)
        bfbof_tot = get_bfbof_total(region)
        rows.append({
            "Region":                   f"{REGIONS[region]['flag']} {region}",
            "Reference route":          REGIONS[region]["reference_route"],
            "NG price ($/GJ)":          f"${inp['ng_price_usd_per_gj']:.1f}",
            "Iron ore ($/t)":           f"${inp['iron_ore_usd_per_t']:.0f}",
            "Electricity ($/MWh)":      f"${inp['electricity_price_usd_per_mwh']:.0f}",
            "RE CAPEX ($/W)":           f"${inp['capex_renewable_usd_m_per_mw']:.2f}",
            "RE capacity factor":       f"{inp['renewable_cf']*100:.0f}%",
            "Renewable fraction":       f"{inp['renewable_fraction']*100:.0f}%",
            "Carbon credit ($/t CO₂)":  f"${inp['carbon_credit_usd_per_t']:.0f}",
            "Reference cost ($/t)":     f"${bfbof_tot:.0f}",
        })
    st.dataframe(pd.DataFrame(rows).set_index("Region"), width="stretch")

st.caption(
    "Sources: Steelonthenet (2026) Production Costs for the Global Steel Industry · "
    "TransitionZero (2022) Global Steel Production Costs Analysis · "
    "IEA (2020) Iron and Steel Technology Roadmap, OECD Publishing. All costs 2023 USD."
)
