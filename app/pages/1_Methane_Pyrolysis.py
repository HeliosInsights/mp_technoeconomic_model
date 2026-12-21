"""
Page 1 — Methane Pyrolysis (iron-ore catalyst) process detail.
Shows: reaction chemistry, mass/energy balance, LCOH waterfall,
graphite co-product allocation.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_indicator)
from app.utils.defaults import DEFAULTS as _D

st.set_page_config(page_title="Methane Pyrolysis", layout="wide")
inject_theme()
st.title("Methane Pyrolysis — Iron-Ore Catalyst")

st.markdown("""
The core reaction converts natural gas into hydrogen and solid graphite
using a low-cost, regenerable iron-ore catalyst — no CO₂ is produced:

$$\\text{CH}_4 \\xrightarrow{\\text{Fe catalyst}} \\text{C}_{(s)} + 2\\,\\text{H}_2$$

The solid carbon co-product (graphite) is a key revenue stream and can
be used as the medium in **solid-graphite Thermal Energy Storage (TES)**,
as EAF carbon injection, or sold into battery anode markets.
""")


# ── Sidebar controls ──────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Methane Pyrolysis Inputs")

    st.subheader("Feedstock & Scale")
    ng_price     = st.slider("Natural gas price ($/GJ)", 1.0, 20.0, float(_D.ng_price_usd_per_gj), 0.5)
    fe_cat_price = st.slider(
        "Catalyst iron ore ($/kg)", 0.05, 1.00, 0.20, 0.05,
        help="Price of the low-grade iron-ore catalyst consumed in the reactor "
             "(~$200/t = $0.20/kg commercial baseline). Distinct from DRI feed ore.",
    )
    steel_tpy = steel_scale_slider()

    st.subheader("Graphite Markets")
    bat_frac  = st.slider("Graphite to battery-grade (%)", 0, 40, int(round(_D.graphite_battery_fraction * 100))) / 100
    bat_price = st.slider("Battery-grade graphite price ($/t)", 800, 3000, int(_D.graphite_price_battery_usd_per_t), 50)
    com_price = st.slider("Commodity graphite price ($/t)", 0, 600, int(_D.graphite_price_commodity_usd_per_t), 10)

    st.subheader("Energy")
    elec_price = st.slider("Electricity price ($/MWh)", 20, 200, 80, 5,
                           help="Grid rate paid for the non-renewable share of consumption.")
    re_frac    = st.slider("Renewable fraction (%)", 0, 100, 80, 5,
                           help="Share from zero-marginal-cost renewables. "
                                "Higher → lower MP electricity OPEX and lower Scope 2 "
                                "emissions → more carbon credit.") / 100
    re_capex   = st.slider(
        "Renewable CAPEX ($/W)", 0.8, 3.0, float(_D.capex_renewable_usd_m_per_mw), 0.1,
        help="Blended solar+wind installed cost. Drives the RE LCOE component "
             "in the levelised MP electricity cost.",
    )

    st.subheader("Revenue & Credits")
    inc_cc   = st.toggle("Include carbon credits", value=False,
                         help="Off = no government scheme assumed")
    cc_price = st.slider("Safeguard credit price (A$/t CO₂e)", 0, 200,
                         int(_D.carbon_credit_usd_per_t), 1,
                         disabled=not inc_cc)
    _ore_type = iron_ore_type_indicator()
    _rtype = reactor_type_indicator()

r  = run_model(ng_price_usd_per_gj=ng_price,
               steel_tpy=steel_tpy,
               ore_type=_ore_type,
               mp_catalyst_fe_ore_usd_per_kg=fe_cat_price,
               graphite_battery_fraction=bat_frac,
               graphite_price_battery_usd_per_t=bat_price,
               graphite_price_commodity_usd_per_t=com_price,
               electricity_price_usd_per_mwh=elec_price,
               renewable_fraction=re_frac,
               capex_renewable_usd_m_per_mw=re_capex,
               include_carbon_credit=inc_cc,
               carbon_credit_usd_per_t=cc_price,
               mp_reactor_type=_rtype)
mf = r["mass_flows"]
ef = r["energy_flows"]
e  = r["economics"]
ga = r["graphite_allocation"]
gr = r["graphite_revenue"]
cfg = r["config"]

# ── LCOH build-up (shared by KPI row and waterfall — uses sidebar sliders) ───
# Per-kg-H₂ cost components attributable to the methane pyrolysis plant.
#
# These MUST reconcile with the model's own lcoh_* keys, or the waterfall and the
# KPI beside it tell different stories. Two things had to change for that:
#   * CRF and operating hours now come from config rather than being hard-coded
#     as 0.08/20 yr and 8000 h — they happened to agree, but would not have
#     followed a change to either.
#   * The MP CAPEX must be the ALL-IN figure (direct + its pro-rata share of
#     contingency and owner's cost). Using the direct figure understated LCOH by
#     $0.23/kg — about 7% — on the page whose subject is LCOH.
_disc = cfg.get("discount_rate", 0.08)
_life = cfg.get("project_life_years", 20)
crf = _disc * (1 + _disc) ** _life / ((1 + _disc) ** _life - 1) if _disc > 0 else 1.0 / _life
h2_kg_yr = mf["h2_production_kg_per_h"] * cfg.get("operating_hours", 8000)

_mp_capex_all_in = e.get("capex_mp_reactor_all_in_usd_m", e["capex_mp_reactor_usd_m"])
mp_capex_per_kg    = _mp_capex_all_in * 1e6 * crf / h2_kg_yr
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

# ── KPI rows (max 4 per row) ──────────────────────────────────────────────────
h2_kt_yr = mf["h2_production_kg_per_h"] * cfg.get("operating_hours", 8000) / 1e6

row1 = st.columns(5)
row1[0].metric("H₂ produced",       f"{h2_kt_yr:.2f} kt/yr", height="stretch")
row1[1].metric("Graphite produced",  f"{mf['graphite_total_tpy']/1e3:.1f} kt/yr", height="stretch")
row1[2].metric("CH₄ consumed",       f"{mf['ch4_feed_tpy']/1e3:.1f} kt/yr", height="stretch")
row1[3].metric("Graphite revenue",   f"${gr['total_usd_m_yr']:.1f}M/yr",
                f"${gr['blended_price_usd_per_t']:.0f}/t blended", height="stretch")
_mp_T      = ef.get('mp_reactor_temperature_C', 950)
_mp_T_feed = ef.get('mp_feed_preheat_temperature_C', 400)
_mp_T_cool = ef.get('mp_product_cooling_temperature_C', 70)
row1[4].metric("Reactor temp",       f"{_mp_T:.0f} °C",
                f"Feed {_mp_T_feed:.0f} °C → Product {_mp_T_cool:.0f} °C",
                help=f"Iron-ore catalytic pyrolysis at {_mp_T:.0f} °C — below "
                     "non-catalytic thermal decomposition (1,200–1,500 °C) and "
                     "molten-metal routes (1,000–1,200 °C). Comparable to SMR "
                     "(800–900 °C) but with zero direct CO₂.",
                height="stretch")

n_row2 = 4 if inc_cc else 3
row2 = st.columns(n_row2)
row2[0].metric("LCOH (no credit)",      f"${lcoh_no_credit:.2f}/kg H₂",
                help="Pyrolysis plant cost only (CAPEX + NG + O&M + catalyst + electricity), no byproduct credit. "
                     f"Electricity: grid share ({int((1-re_frac)*100)}%) at ${elec_price}/MWh; "
                     "renewable share has zero marginal OPEX.",height="stretch")
row2[1].metric("LCOH (graphite credit)", f"${lcoh_after_g:.2f}/kg H₂",
                f"−${graphite_credit_per_kg:.2f} graphite credit",
                help="After blended graphite sale (TES + EAF C + battery + commodity, "
                     "using your sidebar prices/mix). This matches the waterfall total.",height="stretch",)
_ei = ef.get("hazer_energy_intensity_kwh_per_kg_h2", 0)

if inc_cc:
    row2[2].metric("LCOH (after carbon)", f"${lcoh_after_all:.2f}/kg H₂",
                    f"−\\${carbon_credit_per_kg:.2f} CO₂ credit @ \\${cc_price}/t",
                    help=f"Adds the avoided-CO₂ revenue at the slider price (\\${cc_price}/t CO₂).")
if inc_cc:
    row2[3].metric("Energy intensity",      f"{_ei:.1f} kWh/kg H₂",
                help="Pyrolysis electrical input: endothermic duty (via TES, η=90%) + PSA/compression aux. "
                     "Hazer Group target: 8–10 kWh/kg vs SMR 13 kWh/kg.",height="stretch",)
                

st.divider()

# ── Two-column layout ─────────────────────────────────────────────────────────
left, right = st.columns(2)

# ── Graphite allocation donut ─────────────────────────────────────────────────
with left:
    st.subheader("Graphite Co-product Allocation")
    labels = ["TES medium", "EAF carbon injection", "Battery anode", "Commodity / concrete"]
    values = [
        ga["tes_tpy"],
        ga["eaf_carbon_tpy"],
        ga["battery_tpy"],
        ga["commodity_tpy"],
    ]
    prices = [
        r["config"].get("graphite_price_tes_usd_per_t", 400),
        500,
        bat_price,
        com_price,
    ]
    revenues_m = [v * p / 1e6 for v, p in zip(values, prices)]

    fig_pie = go.Figure(go.Pie(
        labels=labels,
        values=values,
        hole=0.45,
        marker_colors=["#884EA0", "#1A5276", "#27AE60", "#145A32"],
        textinfo="label+percent",
        hovertemplate="%{label}<br>%{value:,.0f} t/yr<br>$%{customdata:.1f}M revenue<extra></extra>",
        customdata=revenues_m,
    ))
    fig_pie.update_layout(
        title=f"Total: {mf['graphite_total_tpy']/1e3:.1f} kt/yr  |  "
              f"Blended ${gr['blended_price_usd_per_t']:.0f}/t",
        height=420,
        showlegend=True,
        legend=dict(orientation="h", y=-0.18, font=dict(size=11)),
        margin=dict(t=60, b=100, l=20, r=20),
        paper_bgcolor="#F8F8F8",
    )
    st.plotly_chart(fig_pie, width="stretch")
    
    st.divider()
    
st.markdown("**Revenue by market segment (AUD M/yr)**")
seg_cols = st.columns(4)
seg_cols[0].metric("TES",       f"${gr['tes_usd_m_yr']:.1f}M", help="Graphite sold into thermal energy storage markets (assumed $400/t)")
seg_cols[1].metric("EAF C",     f"${gr['eaf_usd_m_yr']:.1f}M", help="Graphite sold for electric arc furnace carbon injection")
seg_cols[2].metric("Battery",   f"${gr['battery_usd_m_yr']:.1f}M", help="Graphite sold for battery anodes")
seg_cols[3].metric("Commodity", f"${gr['commodity_usd_m_yr']:.1f}M", help="Graphite sold as a commodity")

# ── LCOH waterfall ────────────────────────────────────────────────────────────
with right:
    st.subheader("Levelised Cost of Hydrogen — Waterfall")

    # Build waterfall from the shared LCOH components (KPI row uses the same)
    wf_steps = [
        ("CAPEX\n(annualised)", mp_capex_per_kg,    "+"),
        ("Natural Gas",         mp_ng_per_kg,       "+"),
        ("O&M",                 mp_om_per_kg,       "+"),
        ("Catalyst\n(iron ore)", mp_catalyst_per_kg, "+"),
        (f"Electricity\n(grid {int((1-re_frac)*100)}%)", mp_elec_per_kg, "+"),
        ("Graphite\nRevenue",   -graphite_credit_per_kg, "−"),
    ]
    if inc_cc and carbon_credit_per_kg > 0:
        wf_steps.append((f"Carbon Credit\n@ ${cc_price}/t CO₂",
                         -carbon_credit_per_kg, "−"))

    wf_labels  = [s[0] for s in wf_steps] + ["LCOH"]
    wf_values  = [s[1] for s in wf_steps] + [lcoh_after_all if inc_cc else lcoh_after_g]
    wf_measure = ["relative"] * len(wf_steps) + ["total"]

    fig_wf = go.Figure(go.Waterfall(
        orientation="v",
        measure=wf_measure,
        x=wf_labels,
        y=wf_values,
        connector={"line": {"color": "#AAAAAA", "width": 1}},
        decreasing={"marker": {"color": "#27AE60"}},
        increasing={"marker": {"color": "#E74C3C"}},
        totals={"marker": {"color": "#2BC0B6"}},
        text=[f"${abs(v):.2f}" for v in wf_values],
        textposition="outside",
        textfont=dict(size=11, family="Manrope, sans-serif"),
        cliponaxis=False,
    ))
    title_suffix = (f"  |  carbon credit @ ${cc_price}/t CO₂" if inc_cc else "")
    fig_wf.update_layout(
        title=f"LCOH = ${wf_values[-1]:.2f}/kg H₂  "
              f"(gas ${ng_price}/GJ, {steel_tpy//1000}kt steel/yr){title_suffix}",
        yaxis_title="$/kg H₂",
        height=420,
        margin=dict(t=60, b=80, l=60, r=20),
        paper_bgcolor="#F8F8F8",
        plot_bgcolor="#F8F8F8",
        yaxis=dict(gridcolor="#EEEEEE", automargin=True),
        xaxis=dict(automargin=True, tickfont=dict(size=10)),
    )
    st.plotly_chart(fig_wf, width="stretch")

st.divider()

# ── Mass & energy balance table ───────────────────────────────────────────────
st.subheader("Process Mass & Energy Balance")

bal_col1, bal_col2 = st.columns(2)
with bal_col1:
    st.markdown("**Mass flows (per year)**")
    st.table({
        "Stream": ["CH₄ feed", "H₂ produced", "Graphite produced",
                   "H₂ → DRI shaft", "H₂ specific yield"],
        "Value": [
            f"{mf['ch4_feed_tpy']/1e3:.1f} kt/yr",
            f"{h2_kt_yr:.2f} kt/yr",
            f"{mf['graphite_total_tpy']/1e3:.1f} kt/yr",
            f"{mf['h2_for_dri_tpy']/1e3:.2f} kt/yr",
            f"{mf['graphite_kg_per_kg_h2']:.2f} kg graphite / kg H₂",
        ],
    })

with bal_col2:
    st.markdown("**Energy flows**")
    st.table({
        "Stream": ["CH₄ HHV input", "Endothermic reactor duty",
                   "Auxiliary electricity (PSA etc.)", "H₂ LHV energy out"],
        "Value": [
            f"{mf['ch4_feed_tpy'] * 55.5 / 3600:.0f} GWh/yr",
            f"{ef['hazer_thermal_kw'] / 1000:.1f} MW",
            f"{ef['hazer_aux_elec_kw'] / 1000:.2f} MW",
            f"{h2_kg_yr * 33.3 / 1e6:.0f} GWh/yr (LHV 33.3 kWh/kg)",
        ],
    })

st.caption(
    "Stoichiometry: CH₄ → C + 2H₂  |  MW: CH₄=16, H₂=2, C=12  |  "
    "Carbon yield: 12/16 = 0.75 kg C/kg CH₄  |  "
    "H₂ yield: 4/16 = 0.25 kg H₂/kg CH₄  |  "
    "Reactor duty: 74.8 kJ/mol CH₄ (endothermic), supplied by TES process heat."
)

st.divider()

# ── LCOH Global Sensitivity Analysis (Sobol) ─────────────────────────────────
st.subheader("LCOH Global Sensitivity — Sobol Variance Decomposition")
st.markdown("""
Which inputs drive the most variance in the **Levelised Cost of Hydrogen**?
This analysis uses an **8-parameter problem** covering the direct drivers of LCOH —
feedstock, catalyst, electricity, renewable energy, graphite market, carbon policy,
and capital cost (via discount rate).

| Index | Meaning |
|-------|---------|
| **S₁** first-order | Fraction of LCOH variance explained by this parameter alone |
| **Sₜ** total-order | Includes all interaction effects with other parameters |

Sₜ − S₁ > 0 signals interactions (e.g. NG price × renewable fraction cross-effects).
Parameter ranges: NG \\$3–15/GJ · Electricity \\$30–150/MWh · RE CAPEX \\$0.8–2.5/W ·
Renewable fraction 0–100% · Graphite \\$150–600/t · Carbon credit \\$0–150/t · Discount rate 5–12%.
""",unsafe_allow_html=True)

_p1_sobol_c1, _p1_sobol_c2, _p1_sobol_c3 = st.columns([2, 1, 1])
with _p1_sobol_c1:
    _p1_sobol_N = st.select_slider(
        "Sobol base sample N  (model runs = N × 10)",
        options=[64, 128, 256, 512], value=128,
        help="128 → 1,280 runs ≈ 1–2 s   |   256 → 2,560 runs ≈ 2–4 s  (D=8, N×10)",
        key="p1_sobol_N",
    )
with _p1_sobol_c2:
    _p1_run_btn = st.button("▶ Run Sobol Analysis", type="primary", key="p1_sobol_run")
with _p1_sobol_c3:
    _p1_metric = st.selectbox(
        "LCOH metric",
        ["LCOH (after graphite)", "LCOH (no credit)", "LCOH (after all credits)"],
        key="p1_sobol_metric",
        help=(
            "**No credit** — cost only (CAPEX + NG + O&M + catalyst + electricity).  "
            "**After graphite** — deducts blended graphite revenue.  "
            "**After all credits** — also deducts carbon credit (sampled 0–150 $/t CO₂)."
        ),
    )

if "p1_lcoh_sobol_result" not in st.session_state:
    st.session_state["p1_lcoh_sobol_result"] = None

if _p1_run_btn:
    from methane_catalytic_pyrolysis_model.analysis.lcoh_sensitivity import run_lcoh_sobol
    _n_runs = _p1_sobol_N * 10
    with st.spinner(f"Running {_n_runs:,} LCOH model evaluations…"):
        st.session_state["p1_lcoh_sobol_result"] = run_lcoh_sobol(
            N=_p1_sobol_N, steel_tpy=steel_tpy
        )
    _p1r = st.session_state["p1_lcoh_sobol_result"]
    st.success(f"Done — {_p1r['n_samples']:,} samples, {_p1r['n_failed']} failed.")

_p1_sobol_res = st.session_state.get("p1_lcoh_sobol_result")
if _p1_sobol_res is not None:
    _p1_idx   = _p1_sobol_res["indices"]
    _p1_plab  = _p1_sobol_res["param_labels"]
    _p1_pnam  = _p1_sobol_res["problem"]["names"]
    _p1_hlab  = [_p1_plab[n] for n in _p1_pnam]

    if _p1_metric in _p1_idx:
        _si = _p1_idx[_p1_metric]
        _order = sorted(range(len(_si["ST"])), key=lambda i: max(0, _si["ST"][i]), reverse=True)
        _sl  = [_p1_hlab[i] for i in _order]
        _s1v = [max(0.0, _si["S1"][i]) for i in _order]
        _stv = [max(0.0, _si["ST"][i]) for i in _order]
        _s1c = [_si["S1_conf"][i] for i in _order]
        _stc = [_si["ST_conf"][i] for i in _order]

        from app.utils.model_runner import chart_layout
        fig_sobol = go.Figure()
        fig_sobol.add_trace(go.Bar(
            name="Sₜ  total-order", x=_stv, y=_sl, orientation="h",
            marker_color="#C0392B", opacity=0.55,
            error_x=dict(type="data", array=_stc, visible=True,
                         color="#922B21", thickness=1.5),
        ))
        fig_sobol.add_trace(go.Bar(
            name="S₁  first-order", x=_s1v, y=_sl, orientation="h",
            marker_color="#2471A3",
            error_x=dict(type="data", array=_s1c, visible=True,
                         color="#1A5276", thickness=1.5),
        ))
        fig_sobol.update_layout(**chart_layout(
            title=f"Sobol Sensitivity — {_p1_metric}  ({_p1_sobol_res['n_samples']:,} samples, {steel_tpy//1000} kt/yr steel)",
            xaxis=dict(title="Sobol index (fraction of total variance)",
                       range=[0, 1.05], gridcolor="#EEEEEE", automargin=True),
            yaxis=dict(automargin=True, tickfont=dict(size=11)),
            barmode="overlay",
            height=420,
            margin=dict(t=70, b=40, l=210, r=40),
        ))
        st.plotly_chart(fig_sobol, width="stretch")

        import pandas as pd
        df_sobol = pd.DataFrame({
            "Parameter":          _sl,
            "S₁ (first-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(_s1v, _s1c)],
            "Sₜ (total-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(_stv, _stc)],
            "Interaction Sₜ−S₁": [f"{max(0, _stv[i] - _s1v[i]):.3f}" for i in range(len(_sl))],
        })
        with st.expander("Full index table"):
            st.dataframe(df_sobol, width="stretch", hide_index=True)

        # Highlight top driver and interaction signal
        _has_interactions = any((_stv[i] - _s1v[i]) > 0.05 for i in range(len(_sl)))
        st.info(
            f"**Top driver of {_p1_metric} variance:** "
            f"**{_sl[0]}** (Sₜ = {_stv[0]:.2f}).  "
            + (
                "Strong interaction effects detected — two or more parameters jointly "
                "influence LCOH beyond their individual contributions."
                if _has_interactions else
                "Parameters act largely independently across the global range."
            )
        )
    else:
        st.info(f"No indices computed for '{_p1_metric}'. Re-run the analysis.")
else:
    st.info(
        "Click **▶ Run Sobol Analysis** to identify which of the 8 direct LCOH drivers "
        "(NG price, catalyst, electricity, RE CAPEX, renewable fraction, graphite price, "
        "carbon credit, discount rate) contribute most to LCOH uncertainty."
    )
