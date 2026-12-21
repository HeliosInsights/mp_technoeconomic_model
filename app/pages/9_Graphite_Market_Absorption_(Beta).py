"""
Page 9 — Graphite Market Absorption

At Mt-scale green steel output, Hazer co-produces graphite in volumes that
begin to represent a material fraction of the global natural graphite market.
Flat $/t pricing is only valid while the plant is a price-taker.

This page shows:
  • Volume context: co-product output vs global market segments
  • Price collapse curve: blended $/t as plant volume scales up
  • LCOP sensitivity: what price collapse costs per tonne of steel
  • Minimum market-development requirements per scale step
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go
import numpy as np
import pandas as pd
import math

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, chart_layout
from app.utils.sidebar import reactor_type_indicator, iron_ore_type_indicator
from methane_catalytic_pyrolysis_model.constants.economic import (
    PRICE_BFBOF_STEEL_USD_PER_TONNE,
)

st.set_page_config(page_title="Graphite Market Absorption 'beta'", layout="wide")
inject_theme()
st.title("Graphite Market Absorption Analysis")

st.markdown("""
The Hazer process co-produces **~2.98 kg graphite per kg H₂**.  At green-steel
scale the graphite stream can reach hundreds of kt/yr — a material fraction of
global natural graphite supply.  Once the plant becomes a **price-maker** in any
segment, the blended $/t price collapses and the LCOP impact must be quantified.
""")

# ── Market segment definitions ────────────────────────────────────────────────
# Each segment: label, max_absorption_kt (realistic addressable), price_floor $/t,
# price_ceiling $/t, description.
# Sources: Benchmark Mineral Intelligence; IEA Critical Minerals Report 2024;
#          Antora Energy TES specs; World Steel Association EAF carbon data.

SEGMENTS = [
    {
        "name": "Battery anode",
        "color": "#2196F3",
        "max_kt": 80,          # addressable before meaningful price deflation (~10% of 2024 market)
        "price_base": 1500,    # $/t — current synthetic/natural blended market
        "price_floor": 600,    # $/t — floor at large volume
        "note": "Uncoated spherical graphite; requires spheroidisation + purification (≈$300/t processing cost)",
    },
    {
        "name": "EAF carbon injection",
        "color": "#9C27B0",
        "max_kt": 60,          # ~15 kg/t × 4 Mt/yr new EAF capacity
        "price_base": 500,     # $/t
        "price_floor": 250,    # $/t
        "note": "Tied to EAF steelmaking growth; requires consistent graphitisation grade",
    },
    {
        "name": "TES medium",
        "color": "#FF9800",
        "max_kt": 500,         # growing fast; limited by TES deployment rate
        "price_base": 400,     # $/t — Antora-style solid graphite TES
        "price_floor": 200,    # $/t — commodity once abundant supply
        "note": "Tied to TES build-out rate; self-limiting: Hazer graphite feeds its own TES",
    },
    {
        "name": "Commodity / concrete",
        "color": "#607D8B",
        "max_kt": 2_000,       # essentially unlimited — global cement = 4 Gt/yr
        "price_base": 150,     # $/t — low-value but enormous volume
        "price_floor": 80,     # $/t
        "note": "Price-insensitive to Hazer volumes; acts as volume overflow sink",
    },
]

TOTAL_ADDRESSABLE_KT = sum(s["max_kt"] for s in SEGMENTS)  # kt/yr ceiling before floor prices

# ── Sidebar controls ──────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Scale & Assumptions")
    _rtype = reactor_type_indicator()
    scale_opts = [50, 100, 200, 500, 1_000, 2_000, 5_000]
    steel_ktpy = st.select_slider(
        "Steel production scale (kt/yr)",
        options=scale_opts,
        value=500,
    )
    steel_tpy = steel_ktpy * 1_000

    st.divider()
    _ore_type = iron_ore_type_indicator()
    st.subheader("Graphite intensity")
    # Defaults are seeded FROM the model rather than hard-coded. The previous
    # literals (55.0 kg H2/t DRI, 1,150 kg DRI/t steel) disagreed with the model
    # this page also runs — DRI/t was 12.7% high and H2/t DRI 8% low, which
    # partly cancelled to a ~5% overstatement of the graphite volume that is the
    # entire subject of the page. They are still editable: this is an exploratory
    # "what if the intensities were different" page, so overriding is the point —
    # but the starting values should be the model's.
    _seed = run_model(steel_tpy=steel_tpy, ore_type=_ore_type,
                      mp_reactor_type=_rtype)["mass_flows"]
    _d_graph = _seed["graphite_total_tpy"] / _seed["h2_for_dri_tpy"]
    _d_h2    = _seed["h2_kg_per_t_dri"]
    _d_dri   = _seed["dri_tpy"] / steel_tpy * 1000

    graphite_kg_per_kg_h2 = st.number_input(
        "Graphite / H₂ (kg/kg)", value=round(_d_graph, 3), step=0.01, format="%.3f",
        help="Model value at the current settings. Stoichiometric ceiling is 2.979.",
    )
    h2_kg_per_t_dri = st.number_input(
        "H₂ per tonne DRI (kg/t)", value=round(_d_h2, 1), step=1.0, format="%.1f",
        help=("Model value — this is the FED rate including the recycled excess, "
              "and it depends on ore type: hematite ~59.8, magnetite ~53.1."),
    )
    dri_kg_per_t_steel = st.number_input(
        "DRI per tonne steel (kg/t)", value=round(_d_dri, 0), step=10.0, format="%.0f",
        help="Model value at the current settings.",
    )

    st.divider()
    st.subheader("Market assumptions")
    bat_prem_frac = st.slider(
        "Battery market: volume at which price deflation begins (% of ceiling)",
        min_value=10, max_value=100, value=30, step=5,
    ) / 100.0
    tpv_sensitivity = st.checkbox("Show LCOP sensitivity band", value=True)

# ── Derived graphite volume ───────────────────────────────────────────────────
dri_tpy = steel_tpy * dri_kg_per_t_steel / 1_000       # tonnes DRI
h2_tpy  = dri_tpy * h2_kg_per_t_dri / 1_000            # tonnes H2
graphite_tpy = h2_tpy * graphite_kg_per_kg_h2           # tonnes graphite
graphite_kt  = graphite_tpy / 1_000

# ── Section 1: Volume context KPIs ───────────────────────────────────────────
st.subheader("Volume Context")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Steel output", f"{steel_ktpy:,.0f} kt/yr")
c2.metric("H₂ produced", f"{h2_tpy/1000:,.1f} kt/yr")
c3.metric("Graphite co-product", f"{graphite_kt:,.1f} kt/yr")
c4.metric(
    "vs global natural graphite",
    f"{graphite_kt / 1_200 * 100:.1f}%",
    help="Global natural graphite supply ≈ 1,200 kt/yr (IEA 2024)",
)
c5.metric(
    "vs battery anode market",
    f"{graphite_kt / 800 * 100:.1f}%",
    help="Global graphite for battery anodes ≈ 800 kt/yr (natural + synthetic, IEA 2024)",
)

st.divider()

# ── Section 2: Volume vs market segments ─────────────────────────────────────
st.subheader("Graphite Output vs Market Segment Absorption Capacity")

cum_capacity = 0
seg_names, seg_capacities, seg_colors = [], [], []
for s in SEGMENTS:
    seg_names.append(s["name"])
    seg_capacities.append(s["max_kt"])
    seg_colors.append(s["color"])
    cum_capacity += s["max_kt"]

fig_bar = go.Figure()
fig_bar.add_trace(go.Bar(
    x=seg_names,
    y=seg_capacities,
    marker_color=seg_colors,
    name="Market absorption capacity (kt/yr)",
    text=[f"{v:,.0f} kt" for v in seg_capacities],
    textposition="auto",
))
fig_bar.add_hline(
    y=graphite_kt,
    line_dash="dash",
    line_color="#E53935",
    line_width=2,
    #annotation_text=f"This plant: {graphite_kt:,.1f} kt/yr",
    #annotation_position="bottom right",
    #annotation_font_color="#E53935",
)

fig_bar.add_annotation(
    x=0.105, # Refers to the far right of the plot area when xref="paper"
    y=math.log10(graphite_kt),
    xref="paper",
    yref="y",
    text=f"Graphite: {graphite_kt:,.1f} kt/yr",
    showarrow=False,
    font=dict(color="#E53935"),
    bgcolor="rgba(255, 255, 255, 0.8)", # Adds a slight background for legibility
    xanchor="right",
    yanchor="bottom"
)

fig_bar.update_layout(
    **chart_layout(height=380))

fig_bar.update_layout(
    title=f"Market Segment Absorption Capacities vs Plant Output: {steel_ktpy:,} kt/yr Steel",
    yaxis_title="kt graphite / yr",
    showlegend=False,
    yaxis=dict(type="log", range=[1, 4], gridcolor="#EEEEEE"),
)
st.plotly_chart(fig_bar, width="stretch")

# Annotation table
seg_df = pd.DataFrame([
    {
        "Market": s["name"],
        "Max absorption (kt/yr)": f"{s['max_kt']:,}",
        "Price (base) $/t": f"${s['price_base']:,}",
        "Price (floor) $/t": f"${s['price_floor']:,}",
        "Note": s["note"],
    }
    for s in SEGMENTS
])
with st.expander("Segment assumptions"):
    st.dataframe(seg_df, width="stretch", hide_index=True)

st.divider()

# ── Section 3: Price collapse curve ──────────────────────────────────────────
st.subheader("Blended Graphite Price vs Scale (Price Collapse Curve)")

st.markdown("""
As plant scale increases, graphite fills each market segment sequentially
(highest price first).  Once a segment's realistic absorption capacity is
exceeded, excess volume spills into the next tier at a lower price.
The **blended price** is the volume-weighted average across all active segments.
""")

# Build price curve: sweep scale from 10 kt to 2,000 kt
volumes_kt = np.linspace(1, 2_000, 400)

def blended_price_at_volume(vol_kt: float) -> tuple[float, dict]:
    """Return blended $/t and per-segment kt allocated at given total volume."""
    remaining = vol_kt
    total_revenue = 0.0
    alloc = {}
    for s in SEGMENTS:
        take = min(remaining, s["max_kt"] * bat_prem_frac
                   if s["name"].startswith("Battery") else s["max_kt"])
        # For battery: only up to bat_prem_frac × max before floor pricing kicks in
        # Extra beyond that gets battery floor price
        if s["name"].startswith("Battery"):
            threshold = s["max_kt"] * bat_prem_frac
            take_premium = min(remaining, threshold)
            take_floor   = min(max(remaining - threshold, 0), s["max_kt"] - threshold)
            alloc[s["name"]] = take_premium + take_floor
            total_revenue += take_premium * s["price_base"] + take_floor * s["price_floor"]
            remaining -= (take_premium + take_floor)
        else:
            take = min(remaining, s["max_kt"])
            # linear price decline from base to floor as segment fills
            fill_frac = take / s["max_kt"] if s["max_kt"] > 0 else 0
            effective_price = s["price_base"] - fill_frac * (s["price_base"] - s["price_floor"])
            alloc[s["name"]] = take
            total_revenue += take * effective_price
            remaining -= take
        if remaining <= 0:
            break
    if remaining > 0:
        # Volume overflows all defined segments — goes to commodity at floor
        alloc["overflow"] = remaining
        total_revenue += remaining * 50  # $50/t landfill/near-zero value
    blended = total_revenue / vol_kt if vol_kt > 0 else 0
    return blended, alloc

prices = [blended_price_at_volume(v)[0] for v in volumes_kt]

fig_price = go.Figure()

# Shaded bands for price tiers
tier_boundaries = []
cumulative = 0
for s in SEGMENTS:
    tier_boundaries.append((cumulative, cumulative + s["max_kt"], s["price_base"], s["color"]))
    cumulative += s["max_kt"]

for (x0, x1, price, color) in tier_boundaries:
    fig_price.add_vrect(
        x0=x0, x1=min(x1, 2000),
        fillcolor=color, opacity=0.06,
        line_width=0,
    )

fig_price.add_trace(go.Scatter(
    x=volumes_kt,
    y=prices,
    mode="lines",
    line=dict(color="#1B5E20", width=3),
    name="Blended price ($/t)",
))

# Mark current plant volume
current_price, _ = blended_price_at_volume(graphite_kt)
fig_price.add_vline(
    x=graphite_kt,
    line_dash="dash", line_color="#E53935", line_width=2,
    annotation_text=f"This plant\n{graphite_kt:,.0f} kt → ${current_price:.0f}/t",
    annotation_position="top right",
    annotation_font_color="#E53935",
)

# Mark segment boundaries
cumx = 0
for s in SEGMENTS:
    cumx += s["max_kt"]
    if cumx <= 2000:
        fig_price.add_vline(
            x=cumx,
            line_dash="dot", line_color="#999", line_width=1,
            annotation_text=s["name"].split(" ")[0],
            annotation_position="bottom right",
            annotation_font_size=10,
            annotation_font_color="#666",
        )

fig_price.update_layout(
    **chart_layout(height=420))

fig_price.update_layout(
    title="Blended Graphite Price vs Annual Production Volume",
    xaxis_title="Graphite production (kt/yr)",
    yaxis_title="Blended price ($/t)",
    yaxis=dict(range=[0, 1700], gridcolor="#EEEEEE"),
)
st.plotly_chart(fig_price, width="stretch")

# ── Section 4: LCOP sensitivity ───────────────────────────────────────────────
st.subheader("LCOP Impact — Graphite Price Sensitivity")

st.markdown("""
Graphite revenue offsets the steel LCOP.  The chart below shows how the
**LCOP ($/t steel)** responds to blended graphite price across the scale range.
""")

@st.cache_data(show_spinner=False)
def run_lcop_sweep(steel_ktpy_val: int, ore_type: str = "hematite") -> dict:
    """Run model at given scale and return economics dict."""
    try:
        r = run_model(steel_tpy=steel_ktpy_val * 1_000, ore_type=ore_type,
                      mp_reactor_type=_rtype)
        return r.get("economics", {})
    except Exception:
        return {}

# Graphite revenue = volume × blended_price
# LCOP_base = model LCOP with existing graphite assumptions
# LCOP_adjusted = LCOP_base + (existing_graphite_credit − new_graphite_revenue) / steel_tpy

with st.spinner("Running base model…"):
    base_e = run_lcop_sweep(steel_ktpy, _ore_type)

base_lcop = base_e.get("LCOP_steel_usd_per_t", 0)
base_graphite_rev_m = base_e.get("graphite_revenue_usd_m_yr", 0)

# Price range for sensitivity
price_range = np.linspace(50, 1600, 100)
lcop_adj = []
graphite_revenue_m = []
for gp in price_range:
    new_rev_m = graphite_tpy * gp / 1e6
    delta_rev_m = new_rev_m - base_graphite_rev_m
    delta_lcop = -delta_rev_m * 1e6 / steel_tpy
    lcop_adj.append(base_lcop + delta_lcop)
    graphite_revenue_m.append(new_rev_m)

fig_lcop = go.Figure()

if tpv_sensitivity:
    # ±15% uncertainty band
    fig_lcop.add_trace(go.Scatter(
        x=list(price_range) + list(reversed(price_range)),
        y=[v * 1.05 for v in lcop_adj] + list(reversed([v * 0.95 for v in lcop_adj])),
        fill="toself",
        fillcolor="rgba(33,150,243,0.1)",
        line=dict(width=0),
        showlegend=False,
        name="±5% uncertainty",
    ))

fig_lcop.add_trace(go.Scatter(
    x=price_range,
    y=lcop_adj,
    mode="lines",
    line=dict(color="#1565C0", width=2.5),
    name="LCOP ($/t steel)",
))

# Mark BF-BOF baseline
fig_lcop.add_hline(
    y=PRICE_BFBOF_STEEL_USD_PER_TONNE, line_dash="dash", line_color="#B71C1C",
    annotation_text=f"BF-BOF baseline A${PRICE_BFBOF_STEEL_USD_PER_TONNE:,.0f}/t (Australia, GEI US$536 converted)",
    annotation_position="top left",
    annotation_font_color="#B71C1C",
)

# Mark current blended price for this scale
fig_lcop.add_vline(
    x=current_price,
    line_dash="dash", line_color="#E65100",
    annotation_text=f"Current blended\n${current_price:.0f}/t",
    annotation_position="top right",
    annotation_font_color="#E65100",
)

fig_lcop.update_layout(
    **chart_layout(height=380),
    title=f"LCOP Sensitivity to Blended Graphite Price — {steel_ktpy:,} kt/yr steel",
    xaxis_title="Blended graphite price ($/t)",
    yaxis_title="LCOP ($/t steel)",
)
st.plotly_chart(fig_lcop, width="stretch")

# ── Section 5: Scale sweep — graphite revenue and LCOP at multiple scales ────
st.subheader("Scale Sweep — Graphite Revenue & LCOP at Each Scale Step")

sweep_scales = [50, 100, 200, 500, 1_000, 2_000, 5_000]
sweep_rows = []
for sk in sweep_scales:
    sk_tpy = sk * 1_000
    sk_dri_tpy  = sk_tpy * dri_kg_per_t_steel / 1_000
    sk_h2_tpy   = sk_dri_tpy * h2_kg_per_t_dri / 1_000
    sk_gph_tpy  = sk_h2_tpy * graphite_kg_per_kg_h2
    sk_gph_kt   = sk_gph_tpy / 1_000
    sk_price, _  = blended_price_at_volume(sk_gph_kt)
    sk_rev_m     = sk_gph_tpy * sk_price / 1e6
    sk_pct_market = sk_gph_kt / 1_200 * 100  # vs 1,200 kt global supply

    sweep_rows.append({
        "Steel (kt/yr)": f"{sk:,}",
        "Graphite (kt/yr)": f"{sk_gph_kt:.1f}",
        "% of global supply": f"{sk_pct_market:.1f}%",
        "Blended price ($/t)": f"${sk_price:.0f}",
        "Graphite revenue ($M/yr)": f"${sk_rev_m:.1f}M",
        "Price regime": (
            "Price-taker ✓" if sk_gph_kt < 80
            else "Approaching ceiling ⚠" if sk_gph_kt < 250
            else "Price-maker ⚡"
        ),
    })

sweep_df = pd.DataFrame(sweep_rows)
st.dataframe(sweep_df, width="stretch", hide_index=True)

# ── Section 6: Minimum market development requirements ───────────────────────
st.subheader("Market Development Requirements per Scale Step")

st.markdown("""
To realise the **modelled blended price**, each scale step requires demonstrated
market development in the segments below.  Unmet demand in higher-value segments
causes graphite to spill into lower-price tiers.
""")

req_data = []
for sk in sweep_scales:
    sk_tpy  = sk * 1_000
    sk_gph_kt = (sk_tpy * dri_kg_per_t_steel / 1_000 *
                 h2_kg_per_t_dri / 1_000 * graphite_kg_per_kg_h2) / 1_000
    _, alloc = blended_price_at_volume(sk_gph_kt)
    bat_kt   = alloc.get("Battery anode", 0) or alloc.get("Battery anode (uncoated spherical)", 0)
    eaf_kt   = alloc.get("EAF carbon injection", 0)
    tes_kt   = alloc.get("TES medium", 0)
    com_kt   = alloc.get("Commodity / concrete", 0)
    ovf_kt   = alloc.get("overflow", 0)
    req_data.append({
        "Steel (kt/yr)": f"{sk:,}",
        "Total graphite (kt/yr)": f"{sk_gph_kt:.0f}",
        "→ Battery anode (kt)": f"{bat_kt:.0f}",
        "→ EAF carbon (kt)": f"{eaf_kt:.0f}",
        "→ TES medium (kt)": f"{tes_kt:.0f}",
        "→ Commodity (kt)": f"{com_kt:.0f}",
        "→ Overflow / waste (kt)": f"{ovf_kt:.0f}" if ovf_kt > 0.5 else "—",
    })

req_df = pd.DataFrame(req_data)
st.dataframe(req_df, width="stretch", hide_index=True)

# ── Section 7: Market development gap chart ──────────────────────────────────
st.subheader("Market Absorption Gap Chart")

fig_stack = go.Figure()
seg_kts = {s["name"]: [] for s in SEGMENTS}
seg_kts["overflow"] = []
scale_labels = [f"{sk}kt" for sk in sweep_scales]

for sk in sweep_scales:
    sk_tpy  = sk * 1_000
    sk_gph_kt = (sk_tpy * dri_kg_per_t_steel / 1_000 *
                 h2_kg_per_t_dri / 1_000 * graphite_kg_per_kg_h2) / 1_000
    _, alloc = blended_price_at_volume(sk_gph_kt)
    for s in SEGMENTS:
        seg_kts[s["name"]].append(alloc.get(s["name"], 0))
    seg_kts["overflow"].append(alloc.get("overflow", 0))

for s in SEGMENTS:
    fig_stack.add_trace(go.Bar(
        name=s["name"],
        x=scale_labels,
        y=seg_kts[s["name"]],
        marker_color=s["color"],
    ))

fig_stack.add_trace(go.Bar(
    name="Overflow (no market)",
    x=scale_labels,
    y=seg_kts["overflow"],
    marker_color="#EF9A9A",
))

fig_stack.update_layout(
    **chart_layout(height=400, legend_y=-0.25))
fig_stack.update_layout(
    barmode="stack",
    title="Graphite Volume Absorbed by Market Segment at Each Scale",
    xaxis_title="Steel production scale",
    yaxis_title="Graphite volume (kt/yr)",
    legend=dict(orientation="h", y=-0.3, font=dict(size=10)),
)
st.plotly_chart(fig_stack, width="stretch")

st.info(
    "**Key takeaway:** Beyond ~500 kt/yr steel, the battery-anode and TES segments saturate "
    "and graphite spills into commodity concrete/asphalt at \\$80–150/t.  "
    "Active market development (TES deployment, battery supply-chain qualification, "
    "EAF partnerships) is required to sustain \\$300+/t blended pricing at scale."
)
