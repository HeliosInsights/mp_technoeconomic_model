"""
Page 7 — Interactive Scenario Explorer.
All 29 config parameters exposed via sliders → live model re-run.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go
import numpy as np

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, chart_layout
from app.utils.sidebar import (reactor_type_indicator, STEEL_SCALE_STOPS_KT,
                               iron_ore_type_select)
from app.utils.defaults import DEFAULTS as _D

st.set_page_config(page_title="Scenario Explorer", layout="wide")
inject_theme()
st.title("Scenario Explorer — Full Parameter Control")

st.markdown("""
Adjust any parameter and the model re-runs instantly.
Results show the impact on **LCOP**, **LCOH**, graphite revenue, and CO₂ intensity.
""")

# ── Sidebar: all parameters ───────────────────────────────────────────────────
with st.sidebar:
    st.header("Scale & Operations")
    # Shared stops with the other pages. The old range capped at 500 kt, which
    # made the Whyalla case (1.2-1.6 Mt) unreachable on this page.
    steel_tpy = st.select_slider(
        "Steel output (kt/yr)",
        options=STEEL_SCALE_STOPS_KT, value=100,
        format_func=lambda v: f"{v:,} kt" if v < 1000 else f"{v/1000:.1f} Mt",
        help="1,200 kt = Whyalla BF-BOF nameplate; 1,600 kt = its contracted Danieli EAF.",
    ) * 1_000

    st.header("Feedstock Prices")
    ng_price    = st.slider("Natural gas ($/GJ)",       3.0, 20.0, float(_D.ng_price_usd_per_gj), 0.5)
    ore_price   = st.slider("Iron ore DR-grade ($/t)",  80,  350,  int(_D.iron_ore_usd_per_t / 5) * 5,  5)
    ore_grade   = st.slider("Ore Fe grade (%)",         60,  70,   67,   1) / 100
    ore_type    = iron_ore_type_select()
    # The Hazer process consumes low-grade iron ore fines as a disposable catalyst.
    # Distinct from the DR-grade pellet above, and a real lever for an operator who
    # owns their own ore: at Whyalla the Middleback Ranges magnetite would be an
    # internal transfer at cost of production, not a market purchase. Floor is set
    # low enough to model that.
    cat_price   = st.slider("Catalyst iron ore ($/kg)",  0.02, 1.00, 0.20, 0.01,
                            help="Low-grade ore fines consumed as pyrolysis catalyst "
                                 "($0.20/kg = $200/t commercial baseline). Owning the "
                                 "ore body moves this toward cost of production.")

    st.header("Energy")
    elec_price  = st.slider("Grid electricity ($/MWh)", 30,  150,  80,   5)
    re_frac     = st.slider("Renewable fraction (%)",   0,   100,  80,   10) / 100
    re_capex    = st.slider("Renewable CAPEX ($/W)",    0.8, 3.0,  float(_D.capex_renewable_usd_m_per_mw),  0.1)

    st.header("TES")
    tes_hours   = st.slider("TES storage hours",        4,   24,   12,   2)
    tes_cost    = st.slider("TES cost ($/kWh_th)",      5,   30,   15,   1)

    st.header("Graphite Markets")
    bat_frac    = st.slider("Battery-grade fraction (%)",  0, 40, int(round(_D.graphite_battery_fraction * 100)), 1)  / 100
    bat_price   = st.slider("Battery-grade price ($/t)",   800, 3000, int(_D.graphite_price_battery_usd_per_t), 50)
    com_price   = st.slider("Commodity price ($/t)",       0, 600,  int(_D.graphite_price_commodity_usd_per_t),  10)

    st.header("Revenue & Credits")
    inc_cc      = st.toggle("Include carbon credits", value=False,
                            help="Off = Hazer presentation baseline")
    carbon_cr   = st.slider("Safeguard credit (A$/t CO₂e)", 0, 200,
                            int(_D.carbon_credit_usd_per_t), 1,
                            disabled=not inc_cc)

    st.header("Finance")
    discount    = st.slider("Discount rate (%)",           5, 15,  8,  1) / 100
    _rtype = reactor_type_indicator()

# ── Run model ─────────────────────────────────────────────────────────────────
# Single source of truth for the scenario. The tornado below perturbs this dict
# rather than re-declaring it — it previously carried two hand-maintained copies,
# so adding a slider meant editing three places and forgetting one would silently
# desync the tornado baseline from the figures shown above it.
SCENARIO = dict(
    steel_tpy                         = steel_tpy,
    ng_price_usd_per_gj               = ng_price,
    iron_ore_usd_per_t                = ore_price,
    ore_grade_fe                      = ore_grade,
    ore_type                          = ore_type,
    mp_catalyst_fe_ore_usd_per_kg     = cat_price,
    electricity_price_usd_per_mwh     = elec_price,
    renewable_fraction                = re_frac,
    capex_renewable_usd_m_per_mw      = re_capex,
    tes_storage_hours                 = tes_hours,
    capex_tes_usd_per_kwh_th          = tes_cost,
    graphite_battery_fraction         = bat_frac,
    graphite_price_battery_usd_per_t  = bat_price,
    graphite_price_commodity_usd_per_t= com_price,
    include_carbon_credit             = inc_cc,
    carbon_credit_usd_per_t           = carbon_cr,
    discount_rate                     = discount,
    mp_reactor_type                   = _rtype,
)

with st.spinner("Running model…"):
    r = run_model(**SCENARIO)

e   = r["economics"]
mf  = r["mass_flows"]
ef  = r["energy_flows"]
em  = r["emissions"]
gr  = r["graphite_revenue"]
gp  = r["green_premium"]

# BF-BOF benchmark from the model (A$766/t, GEI 2024 US$536 at 0.70); was a
# hard-coded 450 until 2026-12-21.
BFBOF_TOTAL = gp["bfbof_baseline_usd_per_t"]

# ── LCOH build-up (shared by KPI row and waterfall — uses sidebar sliders) ───
# Per-kg-H₂ cost components attributable to the methane pyrolysis plant.
_cfg_r = r["config"]
_d, _n = _cfg_r["discount_rate"], _cfg_r["project_life_years"]
crf = _d * (1 + _d) ** _n / ((1 + _d) ** _n - 1) if _d > 0 else 1.0 / _n
h2_kg_yr = mf["h2_production_kg_per_h"] * _cfg_r.get("operating_hours", 8000)

mp_capex_per_kg    = e.get("capex_mp_reactor_all_in_usd_m", e["capex_mp_reactor_usd_m"]) * 1e6 * crf / h2_kg_yr
mp_ng_per_kg       = e["ng_cost_usd_m_yr"] * 1e6 / h2_kg_yr
mp_om_per_kg       = e["fixed_om_mp_reactor_usd_m_yr"] * 1e6 / h2_kg_yr
mp_catalyst_per_kg = e.get("catalyst_cost_usd_m_yr", 0.0) * 1e6 / h2_kg_yr
mp_elec_per_kg     = e.get("mp_elec_cost_usd_m_yr", 0.0) * 1e6 / h2_kg_yr

# Per-kg-H₂ credits — both react to the sidebar sliders
graphite_credit_per_kg = gr["total_usd_m_yr"] * 1e6 / h2_kg_yr     # blended price
carbon_credit_per_kg   = e.get("h2_carbon_credit_per_kg", 0.0)  # H₂-provider share: avoided vs SMR, scaled by RE fraction

lcoh_no_credit = mp_capex_per_kg + mp_ng_per_kg + mp_om_per_kg + mp_catalyst_per_kg + mp_elec_per_kg
lcoh_after_g   = max(0.0, lcoh_no_credit - graphite_credit_per_kg)
lcoh_after_all = max(0.0, lcoh_after_g   - carbon_credit_per_kg)

# ── Primary KPI banner ────────────────────────────────────────────────────────
pinch = r.get("pinch", {})

_nrow1 = 5 if inc_cc else 4

row1 = st.columns(_nrow1)
#c1, c2, c3, c4, c5, c6 = st.columns(6)
row1[0].metric("LCOP Steel",       f"${e.get('LCOP_steel_usd_per_t', 0):.0f}/t",
          f"{gp['green_premium_pct']:+.1f}% vs BF-BOF", height='stretch')
_lcop_int  = e.get('lcop_integrated_usd_per_t', 0)
_lcop_base = e.get('LCOP_steel_usd_per_t', 0)
_total_saving   = max(0, _lcop_base - _lcop_int)
_heat_saving    = e.get('heat_integration_saving_per_t_steel', 0)
_graphite_saving = e.get('graphite_saving_per_t_steel', 0)
row1[1].metric("LCOP (integrated)",
          f"${_lcop_int:.0f}/t",
          f"−\${_total_saving:.0f}/t  (heat \${_heat_saving:.0f} + graphite \${_graphite_saving:.0f})",
          help="Single-owner synergy LCOP vs stand-alone (LCOP Steel). "
               "Heat integration: process-to-process heat recovery (DRI/EAF waste heat → ore/CH4 preheat) "
               "plus low-cost TES endothermic duty charging. Always active. "
               "Graphite: EAF+TES graphite at production cost vs commodity market — "
               "active only when commodity price > LCOG (NG production cost per tonne graphite).",
          height='stretch')
row1[2].metric("LCOH",             f"\${e.get('lcoh_no_credit_usd_per_kg', 0):.2f}/kg H₂",
          help="Pyrolysis plant cost only, no byproduct credit", height='stretch')
_lcoh_slider = e.get('lcoh_slider_usd_per_kg', e.get('lcoh_commodity_usd_per_kg', 0))
_lcoh_credit = max(0, e.get('lcoh_no_credit_usd_per_kg', 0) - _lcoh_slider)
row1[3].metric("LCOH (graphite credit)",
          f"${_lcoh_slider:.2f}/kg",
          f"−${_lcoh_credit:.2f}/kg graphite credit",
          help="LCOH after blended graphite revenue at current slider prices "
               "(battery + commodity + EAF + TES). Responds to all graphite price sliders.", height='stretch')
if inc_cc:
    row1[4].metric("LCOH (after carbon)", f"\${lcoh_after_all:.2f}/kg H₂",
                    f"−\\${carbon_credit_per_kg:.2f} CO₂ credit @ \\${carbon_cr}/t",
                    help=f"Adds the avoided-CO₂ revenue at the slider price (\\${carbon_cr}/t CO₂).", height='stretch')


row2 = st.columns(4)

_scope2_kg_per_t = (em['emissions_intensity_kg_co2_per_t_steel']
                    - em.get('scope1_co2_kg_per_t_steel', 0))
row2[0].metric("CO₂ intensity (S1+S2)",
          f"{em['emissions_intensity_kg_co2_per_t_steel']:.0f} kg/t",
          f"of which Scope 2: {_scope2_kg_per_t:.0f} kg/t",
          help="Scope-1 (EAF carbon injection, 50% oxidised) + Scope-2 (grid electricity). "
               "Pyrolysis is Scope-1 zero — carbon leaves as solid graphite, not CO₂.", height='stretch')
row2[1].metric("CO₂ abated vs BF-BOF",
          f"{em['emission_reduction_tpy']/1e3:.0f} kt/yr",
          f"baseline {em['bfbof_baseline_emissions_tpy']/1e3:.0f} kt/yr → "
          f"{(em['bfbof_baseline_emissions_tpy']-em['emission_reduction_tpy'])/1e3:.0f} kt/yr",
          help="BF-BOF baseline (worldsteel 2025: 2.38 t CO₂/t steel) minus this system's "
               "cradle-to-gate emissions (Scope 1+2 + ore pelletising).", height='stretch')
row2[2].metric("Scope-1 CO₂",
          f"{em.get('scope1_co2_kg_per_t_steel', 0):.1f} kg/t",
          "EAF carbon injection (50% oxidised)",
          help="Direct process CO₂ from EAF only — graphite injected as slag reductant, "
               "50% oxidised to CO/CO₂. DRI and pyrolysis contribute zero Scope-1.", height='stretch')
row2[3].metric("Graphite revenue", f"${gr['total_usd_m_yr']:.1f}M/yr",
          f"${gr['blended_price_usd_per_t']:.0f}/t blended", height='stretch')



row3 = st.columns(4)
# ── Enhanced analysis KPI row ─────────────────────────────────────────────────


row3[0].metric("Total CAPEX",      f"${e['total_capex_usd_m']:.0f}M", height='stretch')
row3[1].metric("TES thermal power",
          f"{ef.get('tes_thermal_power_mw', 0):.1f} MWₜₕ",
          f"{ef.get('tes_discharge_hours', 0):.1f}h at rated power", height='stretch')
row3[2].metric("TES elec (TPV)",
          f"{ef.get('tes_elec_power_mw', 0):.1f} MW",
          f"η 35%  ·  {ef.get('tes_utilization_pct', 0):.0f}% utilisation", height='stretch')
row3[3].metric("Heat recovery",
          f"{pinch.get('recovery_kw', 0) / 1000:.1f} MW",
          f"${pinch.get('heat_recovery_savings_usd_yr', 0) / 1e6:.2f}M/yr saved", height='stretch')

st.divider()

# ── LCOP breakdown gauge vs BF-BOF ────────────────────────────────────────────
col_l, col_r = st.columns([1, 1])

with col_l:
    st.subheader("LCOP vs BF-BOF")
    fig_gauge = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=e["lcop_integrated_usd_per_t"],
        delta={"reference": BFBOF_TOTAL, "valueformat": ".0f",
               "prefix": "$", "suffix": "/t vs BF-BOF"},
        number={"prefix": "$", "suffix": "/t"},
        gauge={
            "axis": {"range": [400, 1400], "tickprefix": "$"},
            "bar": {"color": "#C0392B"},
            "steps": [
                {"range": [400, BFBOF_TOTAL], "color": "#D5F5E3"},
                {"range": [BFBOF_TOTAL, BFBOF_TOTAL + 250], "color": "#FDEBD0"},
                {"range": [BFBOF_TOTAL + 250, 1400], "color": "#FADBD8"},
            ],
            "threshold": {
                "line": {"color": "#1E8449", "width": 3},
                "thickness": 0.8,
                "value": BFBOF_TOTAL,
            },
        },
        title={"text": "LCOP  (green = competitive zone)"},
    ))
    fig_gauge.update_layout(height=320, paper_bgcolor="#F8F8F8",
                            margin=dict(t=60, b=20, l=30, r=30), font=dict(size=12))
    st.plotly_chart(fig_gauge, width="stretch")

with col_r:
    st.subheader("Cost Component Breakdown ($/t steel)")
    CRF = discount * (1 + discount)**20 / ((1 + discount)**20 - 1)
    S   = steel_tpy

    def pt(x_m): return x_m * 1e6 / S

    components = {
        "EAF CAPEX":            pt(e["capex_eaf_usd_m"]) * CRF,
        "DRI CAPEX":            pt(e["capex_dri_usd_m"]) * CRF,
        "Pyrolysis CAPEX":      pt(e["capex_mp_reactor_usd_m"]) * CRF,
        "RE + TES CAPEX":       pt(e["capex_renewable_usd_m"] + e["capex_tes_usd_m"]) * CRF,
        "O&M":                  pt(e["fixed_om_usd_m_yr"]),
        "Iron ore":             pt(e["iron_ore_cost_usd_m_yr"]),
        "Natural gas":          pt(e["ng_cost_usd_m_yr"]),
        "Electricity":          pt(e["elec_cost_usd_m_yr"]),
        "Graphite revenue":     -pt(e["graphite_revenue_usd_m_yr"]),
        "Carbon credits":       -pt(e["carbon_credit_revenue_usd_m_yr"]),
    }

    bar_colours = {
        "EAF CAPEX":        "#1A5276",
        "DRI CAPEX":        "#2471A3",
        "Pyrolysis CAPEX":  "#2E86C1",
        "RE + TES CAPEX":   "#5DADE2",
        "O&M":              "#884EA0",
        "Iron ore":         "#6E2C00",
        "Natural gas":      "#E67E22",
        "Electricity":      "#F4D03F",
        "Graphite revenue": "#27AE60",
        "Carbon credits":   "#1E8449",
    }

    labels = list(components.keys())
    values = list(components.values())

    fig_bar = go.Figure(go.Bar(
        x=labels,
        y=values,
        marker_color=[bar_colours[k] for k in labels],
        text=[f"${v:.0f}" for v in values],
        textposition="outside",
    ))
    fig_bar.add_hline(y=e["lcop_integrated_usd_per_t"], line_dash="dash",
                      line_color="#C0392B", line_width=1.5,
                      annotation_text=f"LCOP ${e['lcop_integrated_usd_per_t']:.0f}/t")
    fig_bar.add_hline(y=0, line_color="#333", line_width=0.5)
    fig_bar.update_layout(**chart_layout(
        xaxis=dict(tickangle=-35, automargin=True, tickfont=dict(size=10)),
        yaxis=dict(title="$/t steel", gridcolor="#EEEEEE", automargin=True,
                   tickprefix="$"),
        height=360,
        margin=dict(t=70, b=120, l=70, r=40),
    ))
    st.plotly_chart(fig_bar, width="stretch")

st.divider()

# ── Tornado chart — single-variable sensitivity ───────────────────────────────
st.subheader("Sensitivity Tornado — ±20% parameter change impact on LCOP")

base_lcop = e["lcop_integrated_usd_per_t"]
tornado_params = {
    "Natural gas price":    ("ng_price_usd_per_gj",   ng_price * 0.8, ng_price * 1.2),
    "Iron ore price":       ("iron_ore_usd_per_t",    ore_price * 0.8, ore_price * 1.2),
    "Renewable CAPEX":      ("capex_renewable_usd_m_per_mw", re_capex * 0.8, re_capex * 1.2),
    "Electricity price":    ("electricity_price_usd_per_mwh", elec_price * 0.8, elec_price * 1.2),
    "Commodity graphite $": ("graphite_price_commodity_usd_per_t", com_price * 0.8, com_price * 1.2),
    "Battery graphite $":   ("graphite_price_battery_usd_per_t", bat_price * 0.8, bat_price * 1.2),
    "Carbon credit $":      ("carbon_credit_usd_per_t", carbon_cr * 0.8, carbon_cr * 1.2),
    "Catalyst ore $":       ("mp_catalyst_fe_ore_usd_per_kg", cat_price * 0.8, cat_price * 1.2),
    "Discount rate":        ("discount_rate", discount * 0.8, discount * 1.2),
}

tornado_rows = []
for label, (param, low_val, high_val) in tornado_params.items():
    r_low  = run_model(**{**SCENARIO, param: low_val})
    r_high = run_model(**{**SCENARIO, param: high_val})
    lcop_low  = r_low["economics"]["lcop_integrated_usd_per_t"]
    lcop_high = r_high["economics"]["lcop_integrated_usd_per_t"]
    tornado_rows.append((label, lcop_low - base_lcop, lcop_high - base_lcop))

# Sort by total swing
tornado_rows.sort(key=lambda x: abs(x[2] - x[1]))
t_labels = [t[0] for t in tornado_rows]
t_low    = [t[1] for t in tornado_rows]
t_high   = [t[2] for t in tornado_rows]

fig_tor = go.Figure()
fig_tor.add_trace(go.Bar(
    name="Low (−20%)", x=t_low,  y=t_labels, orientation="h",
    marker_color="#2980B9",
))
fig_tor.add_trace(go.Bar(
    name="High (+20%)", x=t_high, y=t_labels, orientation="h",
    marker_color="#C0392B",
))
fig_tor.add_vline(x=0, line_color="#333", line_width=1)
fig_tor.update_layout(**chart_layout(
    title=f"Sensitivity to ±20% parameter variation  (base LCOP: ${base_lcop:.0f}/t)",
    xaxis=dict(title="ΔLCOP ($/t steel)", gridcolor="#EEEEEE", tickprefix="$",
               automargin=True, tickfont=dict(size=11)),
    yaxis=dict(automargin=True, tickfont=dict(size=11)),
    barmode="overlay",
    height=440,
    margin=dict(t=70, b=60, l=180, r=60),
))
st.plotly_chart(fig_tor, width="stretch")

st.divider()

# ── Global Sensitivity Analysis (Sobol) ───────────────────────────────────────
st.subheader("Global Sensitivity Analysis — Sobol Variance Decomposition")
st.markdown("""
One-at-a-time tornado charts show **local** sensitivity at a single point.
Sobol indices reveal **global** variance decomposition across the full parameter space simultaneously.

| Index | Meaning |
|-------|---------|
| **S₁** first-order | Fraction of output variance explained by this parameter alone |
| **Sₜ** total-order | Includes all higher-order interactions with other parameters |

**Sₜ − S₁ > 0** indicates strong interaction effects between parameters.
""")

sobol_ctrl1, sobol_ctrl2, sobol_ctrl3 = st.columns([2, 1, 1])
with sobol_ctrl1:
    sobol_N = st.select_slider(
        "Sobol base sample N  (actual model runs = N × 10)",
        options=[64, 128, 256, 512], value=128,
        help="128 → 1,536 runs ≈ 1–2 s   |   256 → 3,072 runs ≈ 3–5 s  (D=10, N×12)",
    )
with sobol_ctrl2:
    run_sobol_btn = st.button("▶ Run Sobol Analysis", type="primary")
with sobol_ctrl3:
    sobol_metric = st.selectbox(
        "Output metric",
        ["LCOP ($/t steel)", "LCOH ($/kg H₂)", "NPV ($M)", "IRR (%)"],
    )

if "sobol_result" not in st.session_state:
    st.session_state["sobol_result"] = None

if run_sobol_btn:
    from methane_catalytic_pyrolysis_model.analysis.sensitivity import run_sobol
    n_runs = sobol_N * 10
    with st.spinner(f"Running {n_runs:,} model evaluations for Sobol analysis…"):
        st.session_state["sobol_result"] = run_sobol(N=sobol_N, steel_tpy=steel_tpy)
    st.success(
        f"Done — {st.session_state['sobol_result']['n_samples']:,} runs, "
        f"{st.session_state['sobol_result']['n_failed']} failed."
    )

sobol_res = st.session_state.get("sobol_result")

if sobol_res is not None:
    all_indices = sobol_res["indices"]
    param_names_raw = sobol_res["problem"]["names"]
    plabels = sobol_res["param_labels"]
    human_labels = [plabels[n] for n in param_names_raw]

    if sobol_metric in all_indices:
        si = all_indices[sobol_metric]
        s1_raw = si["S1"]
        st_raw = si["ST"]
        s1c    = si["S1_conf"]
        stc    = si["ST_conf"]

        # Sort by ST descending
        order = sorted(range(len(st_raw)), key=lambda i: max(0, st_raw[i]), reverse=True)
        slabels  = [human_labels[i] for i in order]
        s1_vals  = [max(0.0, s1_raw[i]) for i in order]
        st_vals  = [max(0.0, st_raw[i]) for i in order]
        s1c_vals = [s1c[i] for i in order]
        stc_vals = [stc[i] for i in order]

        fig_sobol = go.Figure()
        fig_sobol.add_trace(go.Bar(
            name="Sₜ  total-order",
            x=st_vals, y=slabels, orientation="h",
            marker_color="#C0392B", opacity=0.55,
            error_x=dict(type="data", array=stc_vals, visible=True,
                         color="#922B21", thickness=1.5),
        ))
        fig_sobol.add_trace(go.Bar(
            name="S₁  first-order",
            x=s1_vals, y=slabels, orientation="h",
            marker_color="#2471A3",
            error_x=dict(type="data", array=s1c_vals, visible=True,
                         color="#1A5276", thickness=1.5),
        ))
        fig_sobol.update_layout(**chart_layout(
            title=(
                f"Sobol Sensitivity Indices — {sobol_metric}"
                f"  ({sobol_res['n_samples']:,} Saltelli samples)"
            ),
            xaxis=dict(title="Sobol index (fraction of total variance)",
                       range=[0, 1.05], gridcolor="#EEEEEE", automargin=True),
            yaxis=dict(automargin=True, tickfont=dict(size=11)),
            barmode="overlay",
            height=440,
            margin=dict(t=70, b=60, l=210, r=60),
        ))
        st.plotly_chart(fig_sobol, width="stretch")

        import pandas as pd
        df_si = pd.DataFrame({
            "Parameter":       slabels,
            "S₁  (first-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(s1_vals, s1c_vals)],
            "Sₜ  (total-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(st_vals, stc_vals)],
            "Interaction Sₜ−S₁": [f"{max(0, st_vals[i] - s1_vals[i]):.3f}" for i in range(len(slabels))],
        })
        st.dataframe(df_si, width="stretch", hide_index=True)

        # Show all four metrics as a compact tile row
        if len(all_indices) > 1:
            st.markdown("**Dominant parameter across all output metrics** (highest Sₜ):")
            tile_cols = st.columns(len(all_indices))
            for col, (mname, msi) in zip(tile_cols, all_indices.items()):
                best_idx = int(np.argmax([max(0, v) for v in msi["ST"]]))
                col.metric(mname, human_labels[best_idx],
                           f"Sₜ = {max(0, msi['ST'][best_idx]):.2f}")

    else:
        st.info(f"No Sobol indices available for '{sobol_metric}'. Re-run the analysis.")

else:
    st.info(
        "Click **▶ Run Sobol Analysis** to decompose output variance across the full "
        "9-parameter space (including renewable fraction). ~128 N takes 1–2 seconds."
    )

st.divider()

# ── Full results table ────────────────────────────────────────────────────────
with st.expander("Full model results (all outputs)"):
    import json
    # Convert to JSON-serialisable dict
    def clean(d):
        if isinstance(d, dict):
            return {k: clean(v) for k, v in d.items()}
        if isinstance(d, float):
            return round(d, 3)
        return d
    st.json(clean(r))
