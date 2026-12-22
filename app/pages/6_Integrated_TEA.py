"""
Page 6 — Full integrated techno-economic analysis.
Shows the BF-BOF vs green steel comparison and all levers.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go
import numpy as np

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, default_result, chart_layout
from app.utils.defaults import DEFAULTS as _D
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_indicator, HEATING_MODE_LABELS)

st.set_page_config(page_title="Integrated TEA", layout="wide")
inject_theme()
st.title("Integrated Techno-Economic Analysis")

st.markdown("""
Full cost comparison: **Methane Pyrolysis + H₂ DRI + EAF + TES + Renewables**
versus conventional **BF-BOF** steelmaking, and the levers available to close
the green premium.
""")

# BF-BOF reference. The TOTAL is the authority — it comes from the model constant
# (Australian LCOS, Transition Asia; see literature_sources.yaml → bfbof_lcos_australia).
# The line items below are an illustrative global cost breakdown summing to $450/t,
# rescaled pro-rata to the Australian total so the stack and the total agree.
# Before 2026-07-29 the page hard-coded $450 — a global/US-weighted figure — which
# understated the benchmark by $86/t and inflated the reported green premium.
from methane_catalytic_pyrolysis_model.constants.economic import PRICE_BFBOF_STEEL_USD_PER_TONNE

_BFBOF_SHAPE = {
    "Iron ore & sinter": 115,
    "Coking coal & coke": 145,
    "Flux & alloys": 20,
    "Energy (gas/elec)": 25,
    "Labour": 45,
    "Maintenance": 30,
    "CAPEX (annualised)": 70,
}
BFBOF_TOTAL = PRICE_BFBOF_STEEL_USD_PER_TONNE
_scale = BFBOF_TOTAL / sum(_BFBOF_SHAPE.values())
BFBOF = {k: round(v * _scale) for k, v in _BFBOF_SHAPE.items()}

with st.sidebar:
    st.header("Base-Case Settings")
    inc_cc  = st.toggle("Include Safeguard credits", value=False,
                        help="Safeguard Mechanism credits (SMCs): Scope 1 below the default steel baseline (primary iron 2.08 + ferrous feed 0.098 t CO₂e/t), declining to zero by 2050, levelised over the project life. Off = no policy revenue.")
    cc_price = st.slider("Safeguard credit price (A$/t CO₂e)", 0, 200,
                         int(_D.carbon_credit_usd_per_t), 1, disabled=not inc_cc)
    st.divider()
    st.subheader("Plant scale")
    _steel_tpy = steel_scale_slider()
    st.divider()
    _ore_type = iron_ore_type_indicator()
    _rtype = reactor_type_indicator()

with st.spinner("Running base-case model…"):
    r = run_model(steel_tpy=_steel_tpy, ore_type=_ore_type, include_carbon_credit=inc_cc,
                  carbon_credit_usd_per_t=cc_price, mp_reactor_type=_rtype)
e  = r["economics"]
S  = r["config"]["steel_tpy"]

# Read-only: the emissions assumptions behind the CO₂ column of the goods table.
# Every value is read back from the model result, so the panel shows what was
# actually used rather than restating defaults.
with st.sidebar:
    st.divider()
    st.subheader("Emissions assumptions")
    _em  = r.get("emissions", {})
    _gi0 = r.get("goods_impact", {})
    _heat_mode = r.get("energy_flows", {}).get("mp_heating_mode", "induction")
    st.caption(
        "Read-only — the values this page's CO₂ figures are built on.  \n"
        f"• Renewable share of electricity: **{r['config'].get('renewable_fraction', 0) * 100:.0f}%**  \n"
        f"• Grid emissions factor: **{_em.get('grid_emissions_kg_co2_per_mwh', 0):,.0f} kg CO₂/MWh**  \n"
        f"• Reactor heating: **{HEATING_MODE_LABELS.get(_heat_mode, _heat_mode)}** (set on Home)  \n"
        f"• EAF carbon oxidised to CO₂: **{_em.get('eaf_carbon_oxidation_fraction', 0) * 100:.0f}%**  \n"
        f"• Ore pelletising (upstream): **{_em.get('pellet_upstream_kg_co2_per_t_steel', 0):,.0f} kg CO₂/t**  \n"
        f"• MP-DRI-EAF, Scope 1+2: **{_em.get('emissions_intensity_kg_co2_per_t_steel', 0):,.0f} kg CO₂/t**  \n"
        f"• MP-DRI-EAF, cradle-to-gate: **{_em.get('cradle_to_gate_kg_co2_per_t_steel', 0):,.0f} kg CO₂/t** (compared)  \n"
        f"• BF-BOF baseline: **{_gi0.get('bfbof_kg_co2_per_t_steel', 0):,.0f} kg CO₂/t** (worldsteel 2025)  \n"
        f"• DRI-EAF benchmark: **{_gi0.get('dri_eaf_kg_co2_per_t_steel', 0):,.0f} kg CO₂/t** (worldsteel 2025)  \n"
        f"• Upstream natural gas: **{_em.get('ng_upstream_kg_co2_per_t_steel', 0):,.0f} kg CO₂e/t** (NGA 2026 Scope 3)  \n"
        f"• Compared on: {_gi0.get('emissions_basis', '—')}"
    )
    # Read-only commercial assumptions (2026-12-21).
    _ec, _cf = r["economics"], r["config"]
    st.subheader("Commercial assumptions")
    st.caption(
        "Read-only — sourced defaults; see docs/CHANGES.md 2026-12-21h.  \n"
        f"• Steel price: **A${_ec.get('steel_price_aud_per_t', 0):,.0f}/t** billet, import parity  \n"
        f"• Green premium: **A${_ec.get('green_premium_aud_per_t', 0):,.0f}/t** "
        "(EU spot €125 × 1.65; none observed in Australia)  \n"
        f"• Discount rate: **{_cf.get('discount_rate', 0) * 100:.0f}% real pre-tax**, "
        f"{_cf.get('project_life_years', 0)} years  \n"
        f"• Fixed O&M: pyrolysis **{_cf.get('fixed_om_fraction_mp', 0):.0%}**, steel "
        f"**{_cf.get('fixed_om_fraction_steel', 0):.0%}**, renewables "
        f"**A${_cf.get('renewable_fixed_om_aud_per_kw_yr', 0):.1f}/kW/yr** (GenCost)  \n"
        f"• Labour: **A${_ec.get('labour_usd_m_yr', 0) * 1e6 / S:,.0f}/t** (NLR 2026, scale-dependent)  \n"
        f"• Pyrolysis FOAK ×**{_D.foak_capex_multiplier_hazer:.1f}**, licence fee "
        f"**A${_ec.get('capex_licence_usd_m', 0):,.0f}M** (both scenarios only)  \n"
        f"• Safeguard credits worth **A${_em.get('safeguard_levelised_aud_per_t_steel', 0):,.0f}/t** "
        f"levelised at A${cc_price:,.0f}/t CO₂e — "
        f"**{'on' if inc_cc else 'off'}**"
    )
_grid_pct = int(round((1 - r["config"].get("renewable_fraction", 0.80)) * 100))

# CRF and the O&M rate come from the model config — never hard-code them here.
# A hardcoded CRF = 0.08... silently disagreed with the model whenever the
# discount rate moved, and the waterfall labelled O&M "4%" against a model that
# uses 2%. Both fixed 2026-07-29.
_disc = r["config"].get("discount_rate", 0.08)
_life = r["config"].get("project_life_years", 20)
CRF = _disc * (1 + _disc) ** _life / ((1 + _disc) ** _life - 1) if _disc > 0 else 1.0 / _life
_om_pct = r["config"].get("fixed_om_fraction", 0.02) * 100   # blended across units

def per_t(x_m):
    return x_m * 1e6 / S

# Every cost line, actual graphite revenue, and the two integration savings —
# so the bars sum exactly to lcop_integrated (pinned by
# test_page6_waterfall_reconciles). Until 2026-10-21 the bars used a $500/t
# credit on all graphite and omitted the savings, and did not reconcile.
GREEN = {
    "CAPEX: EAF":                        per_t(e["capex_eaf_usd_m"])    * CRF,
    "CAPEX: DRI":                        per_t(e["capex_dri_usd_m"])    * CRF,
    "CAPEX: Pyrolysis":                  per_t(e["capex_mp_reactor_usd_m"])  * CRF,
    "CAPEX: Renewable + TES":            per_t(e["capex_renewable_usd_m"] + e["capex_tes_usd_m"]) * CRF,
    "CAPEX: contingency + owner's":      per_t(e.get("capex_epcm_usd_m", 0) + e.get("capex_contingency_usd_m", 0) + e.get("capex_owners_usd_m", 0)) * CRF,
    f"Fixed O&M (blended {_om_pct:.1f}% CAPEX)": per_t(e["fixed_om_usd_m_yr"]),
    "Iron ore (DR-grade)":               per_t(e["iron_ore_cost_usd_m_yr"]),
    "Natural gas (feed)":                per_t(e["ng_cost_usd_m_yr"]),
    f"Grid electricity ({_grid_pct}%)":  per_t(e["elec_cost_usd_m_yr"]),
    "Catalyst (iron ore)":               per_t(e.get("catalyst_cost_usd_m_yr", 0)),
    "EAF carbon (own graphite)":         per_t(e["eaf_carbon_cost_usd_m_yr"]),
    "DRI & EAF consumables":             per_t(e["steel_consumables_usd_m_yr"]),
    "Labour (steel plant)":              per_t(e["labour_usd_m_yr"]),
    "Graphite revenue":                  -per_t(e["graphite_revenue_usd_m_yr"]),
    "Carbon credits":                    -per_t(e["carbon_credit_revenue_usd_m_yr"]),
    "Heat integration saving":           -e["heat_integration_saving_per_t_steel"],
    "Graphite internal saving":          -e["graphite_saving_per_t_steel"],
}
GREEN_TOTAL = e.get("lcop_integrated_usd_per_t", e["LCOP_steel_usd_per_t"])

st.divider()

# ── Side-by-side cost breakdown ───────────────────────────────────────────────
col_l, col_r = st.columns(2)

with col_l:
    st.subheader(f"BF-BOF Cost Stack (A${BFBOF_TOTAL:,.0f}/t)")
    
    # A professional, high-contrast "Corporate Slate" palette
    colors = ["#264653", "#2a9d8f", "#8ab17d", "#b5838d", "#6d597a", "#355070", "#4a4e69"]
    
    fig_bf = go.Figure()

    for (lbl, val), col in zip(BFBOF.items(), colors):
        fig_bf.add_trace(go.Bar(
            name=lbl,
            x=["BF-BOF"], 
            y=[val],
            marker=dict(color=col, line=dict(color='#FFFFFF', width=1)),
            text=f"${val}",
            textposition="inside",
            insidetextanchor="middle",
            textfont=dict(family="Inter, sans-serif", size=14, color="white"),
            hovertemplate=f"<b>{lbl}</b><br>Cost: ${val}/t<extra></extra>"
        ))

    # Add the "Total" target line
    fig_bf.add_hline(
        y=BFBOF_TOTAL, 
        line_dash="dot", 
        line_color="#333", 
        line_width=2,
        annotation_text=f"Total: A${BFBOF_TOTAL:,.0f}/t ",
        annotation_position="top right",
        annotation_font=dict(size=12, color="#333", family="Inter, sans-serif")
    )

    fig_bf.update_layout(
        barmode="stack",
        showlegend=True,
        # Tightened the Y-axis range to make the bar fill the space better
        yaxis=dict(
            title="Cost ($/t steel)", 
            range=[0, BFBOF_TOTAL + 100], 
            gridcolor="#F0F0F0",
            zeroline=False
        ),
        xaxis=dict(showgrid=False),
        height=500,
        margin=dict(t=20, b=20, l=20, r=20),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(
            orientation="v", 
            yanchor="middle", 
            y=0.5, 
            xanchor="left", 
            x=1.1, # Move legend to the right to prevent vertical squishing
            font=dict(size=12, family="Inter, sans-serif")
        ),
        # This is the "magic" that keeps small segments clean
        uniformtext=dict(minsize=10, mode='hide') 
    )

    st.plotly_chart(fig_bf, width="stretch")

with col_r:
    st.subheader(f"Green Steel Waterfall (${GREEN_TOTAL:.0f}/t)")

    # Compute true y-axis ceiling = peak of the running cumulative sum
    running, peak = 0, 0
    for v in GREEN.values():
        running += v
        peak = max(peak, running)

    # x-labels: wrap long names onto two lines so -30° tilt stays legible
    x_labels = [k.replace(" (", "<br>(") for k in GREEN.keys()]

    # Plotly's go.Waterfall takes a single colour for increasing/decreasing/totals
    # (no per-bar arrays). Use one cost colour for additions, green for credits.
    fig_wf = go.Figure(go.Waterfall(
        name="Green Steel",
        orientation="v",
        measure=["relative"] * len(GREEN),
        x=x_labels,
        y=list(GREEN.values()),
        connector={"line": {"color": "#AAA", "width": 1, "dash": "dot"}},
        decreasing={"marker": {"color": "#27AE60"}},   # green for credits
        increasing={"marker": {"color": "#2471A3"}},   # blue for cost components
        totals={"marker": {"color": "#34495E"}},
        text=[f"<b>${abs(v):.0f}</b>" for v in GREEN.values()],
        textposition="outside",
        textfont=dict(size=13, family="Manrope, sans-serif", color="#222"),
        cliponaxis=False,
    ))

    # Reference lines
    fig_wf.add_hline(
        y=GREEN_TOTAL, line_dash="dash", line_color="#C0392B", line_width=2,
        annotation_text=f"<b>Green ${GREEN_TOTAL:.0f}/t</b>",
        annotation_position="top left", annotation_font=dict(size=12, color="#C0392B"),
    )
    fig_wf.add_hline(
        y=BFBOF_TOTAL, line_dash="dot", line_color="#555", line_width=1.5,
        annotation_text=f"BF-BOF A${BFBOF_TOTAL:,.0f}/t",
        annotation_position="bottom left", annotation_font=dict(size=11, color="#555"),
    )

    fig_wf.update_layout(
        showlegend=False,
        yaxis=dict(
            title="$/t steel",
            range=[0, peak * 1.25],
            gridcolor="#F0F0F0", zeroline=False, tickprefix="$",
        ),
        xaxis=dict(tickangle=-30, tickfont=dict(size=10), automargin=True),
        height=550,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=40, b=140, l=60, r=40),
        uniformtext=dict(minsize=10, mode="hide"),
    )

    st.plotly_chart(fig_wf, width="stretch")

# ── Break-even price and the levers that move it ─────────────────────────────
# Rebuilt 2026-12-21. The case is presented as a break-even price with its
# levers (STEEL_PRICE_EVIDENCE_2026-12.md), not as an NPV at an assumed price.
# The old chart started from a stale base (4 % O&M, A$6.5 gas, A$175 ore) and
# showed levers one at a time; this one is cumulative from the live defaults,
# computed by analysis/breakeven.py.
from methane_catalytic_pyrolysis_model.analysis.breakeven import (
    breakeven_prices, lever_waterfall, downside_risks, MP_SPECIFIC,
)

st.subheader("Break-even Steel Price and the Levers that Move It")

_be_kw = dict(steel_tpy=_steel_tpy, ore_type=_ore_type, mp_reactor_type=_rtype,
              include_carbon_credit=False, carbon_credit_usd_per_t=cc_price)
_be = breakeven_prices(_be_kw, runner=run_model)

b1, b2, b3, b4 = st.columns(4)
b1.metric("Break-even price (LCOP)", f"A${_be['lcop']:,.0f}/t",
          help="Real, pre-tax levelised cost at the model discount rate, excluding "
               "Safeguard credits — the price the plant must realise to earn its cost of capital.")
b2.metric("Billet import parity", f"A${_be['billet_price']:,.0f}/t",
          delta=f"{_be['billet_price'] - _be['lcop']:+,.0f} vs break-even",
          delta_color="normal" if _be['billet_price'] >= _be['lcop'] else "inverse")
b3.metric("Premium needed over billet", f"A${max(_be['premium_needed_over_billet'], 0):,.0f}/t",
          delta=f"model assumes A${_be['green_premium']:,.0f}",
          delta_color="off")
_smc = _be["smc_price_to_break_even_at_billet"]
b4.metric("Safeguard price to close it alone",
          f"A${_smc:,.0f}/t CO₂e" if _smc is not None else "n/a",
          delta="above A$87.72 ceiling" if (_smc or 0) > 87.72 else "within ceiling",
          delta_color="inverse" if (_smc or 0) > 87.72 else "normal",
          help="SMC price at which levelised Safeguard credits alone close the gap to the "
               "billet price with no green premium. The cost containment price (2026-27) is A$87.72.")
if _be["dcf_breakeven"] is not None:
    st.caption(
        f"After-tax DCF break-even (NPV = 0): **A${_be['dcf_breakeven']:,.0f}/t** realised price. "
        "The DCF escalates at 2 %/yr, taxes at 30 % and counts its 2 construction years inside "
        "the project life, so it is not on the LCOP basis (review item 3, open); shown for reference."
    )

_scale_target = 1_600_000 if _steel_tpy < 1_600_000 else None
_wf = lever_waterfall(_be_kw, runner=run_model, scale_to_tpy=_scale_target)
_risks = downside_risks(_be_kw, runner=run_model)

_SCOPE_COL = {
    MP_SPECIFIC: "#1E8449",
}
_x = [r_["label"] for r_ in _wf] + ["After all levers"]
_y = [_wf[0]["lcop"]] + [r_["delta"] for r_ in _wf[1:]] + [_wf[-1]["lcop"]]
_measure = ["absolute"] + ["relative"] * (len(_wf) - 1) + ["total"]
_text = [f"A${_wf[0]['lcop']:,.0f}"] + [f"{r_['delta']:+,.0f}" for r_ in _wf[1:]] + [f"A${_wf[-1]['lcop']:,.0f}"]
fig_lev = go.Figure(go.Waterfall(
    x=_x, y=_y, measure=_measure, text=_text, textposition="outside",
    decreasing=dict(marker=dict(color="#5B8DB8")),
    increasing=dict(marker=dict(color="#C0392B")),
    totals=dict(marker=dict(color="#7F8C8D")),
    connector=dict(line=dict(color="#BBBBBB", width=1)),
))
for _val, _name, _col in [
    (_be["billet_price"], "Billet import parity", "#555555"),
    (_be["realised_price"], "Billet + green premium", "#1E8449"),
    (_be["bfbof_benchmark"], "BF-BOF cost (GEI)", "#884EA0"),
]:
    fig_lev.add_hline(y=_val, line_dash="dash", line_color=_col, line_width=1.5,
                      annotation_text=f"{_name} A${_val:,.0f}",
                      annotation_position="top right", annotation_font=dict(size=10, color=_col))
fig_lev.update_layout(**chart_layout(height=480))
fig_lev.update_layout(
    title="Cumulative levers from the current base (LCOP, A$/t steel)",
    yaxis=dict(title="A$/t steel", tickprefix="A$", gridcolor="#EEEEEE",
               range=[min(r_["lcop"] for r_ in _wf) * 0.75, max(_wf[0]["lcop"], _be["realised_price"]) * 1.08]),
    xaxis=dict(tickangle=-20, automargin=True),
    showlegend=False,
    margin=dict(t=70, b=120, l=70, r=40),
)
st.plotly_chart(fig_lev, width="stretch")

import pandas as _pd
st.markdown("**What each lever is and who else gets it**")
st.dataframe(
    _pd.DataFrame([
        {"Lever": r_["label"], "Change in LCOP (A$/t)": round(r_["delta"]),
         "Applies to": r_["scope"], "Basis": r_["source"]}
        for r_ in _wf[1:]
    ]),
    hide_index=True, width="stretch",
)
_mp_only = sum(r_["delta"] for r_ in _wf[1:] if r_["scope"] == MP_SPECIFIC)
st.caption(
    f"Only the levers marked *{MP_SPECIFIC}* say anything about methane pyrolysis itself "
    f"(together {_mp_only:+,.0f} A$/t). Ore, renewables and scale lower every DRI route "
    "alike — see page 5 for the like-for-like route comparison. Own-ore at cash cost moves "
    "the mining margin into the steel number, which the SA Green Iron Study advises against."
)

_gap_after = _wf[-1]["lcop"] - _be["billet_price"]
if _gap_after > 0:
    st.warning(
        f"**With every lever, break-even is A${_wf[-1]['lcop']:,.0f}/t — still "
        f"A${_gap_after:,.0f}/t above billet import parity.** The case then needs a green "
        "premium or further policy."
    )
else:
    st.success(
        f"**With every lever, break-even is A${_wf[-1]['lcop']:,.0f}/t — "
        f"A${-_gap_after:,.0f}/t below billet import parity**, with no green premium."
    )

st.markdown("**Downside risks** — each alone, against the base")
st.dataframe(
    _pd.DataFrame([
        {"Risk": r_["label"], "LCOP (A$/t)": round(r_["lcop"]),
         "Change (A$/t)": f"{r_['delta']:+,.0f}", "Applies to": r_["scope"], "Basis": r_["source"]}
        for r_ in _risks
    ]),
    hide_index=True, width="stretch",
)

st.divider()

# ── Emissions intensity chart ─────────────────────────────────────────────────
st.subheader("CO₂ Abatement Cost")
em = r["emissions"]
# CO₂ avoided per t steel on the model's comparison basis (worldsteel BF-BOF vs
# cradle-to-gate) — the same figure as the goods table. Was a hard-coded 1,800
# kg/t against Scope 1+2 until 2026-12-21.
_gi_ab = r.get("goods_impact", {})
_co2_bf_kg = _gi_ab.get("bfbof_kg_co2_per_t_steel", 0.0)
_co2_mod_kg = _gi_ab.get("model_kg_co2_per_t_steel", 0.0)
_co2_abated_t = max(_gi_ab.get("co2_avoided_kg_per_t_steel", 0.0), 1e-9) / 1000
abatement_cost = (GREEN_TOTAL - BFBOF_TOTAL) / _co2_abated_t
_abatement_context = (
    "below the Safeguard credit market (~A$38)" if abatement_cost < 38
    else "below the Safeguard ceiling (A$87.72)" if abatement_cost < 87.72
    else "below IEA NZE 2030 (~A$200)" if abatement_cost < 200
    else "above IEA NZE 2030 (~A$200) — carbon policy or scale needed"
)
st.metric(
    "Green premium abatement cost",
    f"A${abatement_cost:,.0f} / t CO₂e avoided",
    delta=_abatement_context,
    delta_color="normal" if abatement_cost < 87.72 else "inverse",
    help=(
        f"(A${GREEN_TOTAL:.0f} − A${BFBOF_TOTAL:,.0f}) ÷ "
        f"(({_co2_bf_kg:,.0f} − {_co2_mod_kg:,.0f}) kg CO₂/t ÷ 1000, worldsteel BF-BOF vs cradle-to-gate) "
        f"= ${abatement_cost:.0f}/t CO₂ avoided ({_co2_abated_t:.2f} t CO₂ abated per t steel)."
    )
)

# Policy benchmark comparison — A$, sourced (2026-12-21; was unsourced USD).
_benchmarks = [
    ("Safeguard credit, market (2026)",      38.0,  "#AAB7B8"),
    ("Safeguard cost containment (2026-27)", 87.72, "#884EA0"),
    ("IEA NZE 2030, advanced economies",     140 / 0.70, "#27AE60"),
]
_fig_bm = go.Figure()
_fig_bm.add_trace(go.Bar(
    x=[b[0] for b in _benchmarks],
    y=[b[1] for b in _benchmarks],
    marker_color=[b[2] for b in _benchmarks],
    text=[f"A${b[1]:,.0f}/t" for b in _benchmarks],
    textposition="outside",
    name="Policy benchmarks",
))
_fig_bm.add_hline(
    y=abatement_cost,
    line_dash="dash", line_color="#C0392B", line_width=2,
    annotation_text=f"This model: ${abatement_cost:.0f}/t CO₂",
    annotation_position="top left",
    annotation_font=dict(size=12, color="#C0392B"),
)
_fig_bm.update_layout(
    title="Abatement cost vs carbon policy benchmarks",
    yaxis=dict(title="$/t CO₂ avoided", gridcolor="#EEEEEE", tickprefix="$"),
    xaxis=dict(showgrid=False),
    showlegend=False,
    height=280,
    margin=dict(t=50, b=20, l=60, r=40),
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
)
st.plotly_chart(_fig_bm, width="stretch")
st.caption(
    "Benchmarks, A$/t CO₂e: Safeguard Mechanism credits ~A$38 (market, 2026) and the A$87.72 "
    "cost containment price (2026-27, CER); IEA Net Zero 2030 price for advanced economies "
    "US$140 at 0.70. Abatement cost = (LCOP − BF-BOF cost) ÷ CO₂ avoided vs worldsteel BF-BOF, "
    "cradle-to-gate. Page 5 gives the same figure against gas DRI."
)

st.divider()

# ── LCOP benchmarks (integrated + plant-by-plant) ─────────────────────────────
st.subheader("LCOP Benchmarking — Integrated vs Alternatives")

gi = r.get("goods_impact", {})
bm = gi.get("benchmarks", {})
lcop_int   = e.get("lcop_integrated_usd_per_t", GREEN_TOTAL)
lcop_green_val = e.get("lcop_green_usd_per_t", GREEN_TOTAL)

bench_labels = [
    "Hazer + DRI/EAF\n(LCOP integrated)",
    "Hazer + DRI/EAF\n(LCOP plant-by-plant)",
    "BF-BOF\n(conventional)",
    "Gas-DRI + EAF\n(blue H₂)",
    "Green-H₂ DRI + EAF\n(electrolysis)",
]
bench_vals = [
    lcop_int,
    lcop_green_val,
    bm.get("bfbof_usd_per_t", BFBOF_TOTAL),
    bm.get("gas_dri_usd_per_t", 550),
    bm.get("green_h2_usd_per_t", 750),
]
bench_colours = ["#1E8449", "#27AE60", "#7F8C8D", "#E67E22", "#2980B9"]

fig_bench = go.Figure(go.Bar(
    x=bench_vals, y=bench_labels, orientation="h",
    marker_color=bench_colours,
    text=[f"${v:.0f}/t" for v in bench_vals],
    textposition="outside",
))
fig_bench.update_layout(**chart_layout(
    title="Levelised Cost of Production (LCOP) — Hazer system vs industry benchmarks",
    xaxis_title="LCOP ($/t liquid steel)",
    height=360,
))
fig_bench.update_layout(
    yaxis=dict(autorange="reversed", automargin=True),
    margin=dict(t=70, b=40, l=200, r=80),
)
st.plotly_chart(fig_bench, width="stretch")

st.caption(
    "**LCOP integrated:** single owner, commodity graphite credit only — conservative benchmark "
    "with the same CAPEX/OPEX as the primary LCOP_steel figure.  "
    "**LCOP plant-by-plant:** DRI/EAF operator buys H₂ from Hazer at LCOH_commodity transfer price."
)

st.divider()

# ── DCF — NPV / IRR / Payback ─────────────────────────────────────────────────
st.subheader("Project DCF — NPV, IRR & Payback")
st.caption(
    f"{_life}-year DCF at {_disc*100:.0f}% WACC — 2 years construction (CAPEX 40%/60%) then "
    f"{_life - 1} operating years. Revenue: steel sales + graphite + carbon credits, escalated "
    "at 2%/yr alongside OPEX. Tax 30% with no loss carry-forward, straight-line depreciation "
    "over 10 yr, working capital 5% of revenue, salvage value 10% of CAPEX at end of life.  "
    "**Note:** the DCF escalates cashflows at 2%/yr against a nominal discount rate, whereas "
    "LCOP uses a real CRF with no escalation — NPV is therefore struck on a slightly more "
    "favourable basis than LCOP implies."
)

npv   = e.get("npv_usd_m", 0.0)
irr   = e.get("irr_pct")
pb    = e.get("payback_yr", float("inf"))
pb_d  = e.get("discounted_payback_yr", float("inf"))

mc1, mc2, mc3, mc4 = st.columns(4)
npv_color = "normal" if npv >= 0 else "inverse"
mc1.metric("NPV",                   f"${npv:.1f} M",   delta="Positive" if npv >= 0 else "Negative", delta_color=npv_color)
mc2.metric("IRR",                   f"{irr:.1f}%" if irr else "N/A",
           delta="Above WACC" if irr and irr > 8 else "Below WACC",
           delta_color="normal" if irr and irr > 8 else "inverse")
_life_lbl = f">{r['config'].get('project_life_years', 25)} yr"
mc3.metric("Payback (undiscounted)", f"{pb:.1f} yr"  if pb < 99 else _life_lbl)
mc4.metric("Payback (discounted)",   f"{pb_d:.1f} yr" if pb_d < 99 else _life_lbl)

# S-curve chart
years    = e.get("dcf_years", [])
cum_cf   = e.get("dcf_cumulative_cf_usd_m", [])
cum_dcf  = e.get("dcf_cumulative_dcf_usd_m", [])
fcf      = e.get("dcf_free_cf_usd_m", [])

if years:
    fig_dcf = go.Figure()
    fig_dcf.add_trace(go.Bar(
        x=years, y=fcf, name="Annual Free Cash Flow",
        marker_color=["#E74C3C" if v < 0 else "#27AE60" for v in fcf],
        opacity=0.6, yaxis="y2",
    ))
    fig_dcf.add_trace(go.Scatter(
        x=years, y=cum_cf, name="Cumulative FCF (undiscounted)",
        line=dict(color="#2980B9", width=2), mode="lines+markers",
    ))
    fig_dcf.add_trace(go.Scatter(
        x=years, y=cum_dcf, name="Cumulative DCF (NPV curve)",
        line=dict(color="#8E44AD", width=2, dash="dash"), mode="lines+markers",
    ))
    fig_dcf.add_hline(y=0, line_color="black", line_width=1, line_dash="dot")
    fig_dcf.update_layout(**chart_layout(height=420, legend_y=1.10))
    fig_dcf.update_layout(
        title="Cumulative cashflow S-curve",
        xaxis_title="Project year",
        yaxis=dict(title="Cumulative AUD (M)", tickprefix="$", ticksuffix="M",
                   gridcolor="#eee5e9", automargin=True),
        yaxis2=dict(title="Annual FCF (M)", overlaying="y", side="right",
                    tickprefix="$", ticksuffix="M", showgrid=False),
    )
    st.plotly_chart(fig_dcf, width="stretch")

st.divider()

# ── Pass-through impact on consumer goods ─────────────────────────────────────
st.subheader("Price Pass-Through Impact on Consumer Goods")
st.markdown(
    "How much does the green-steel premium add to the unit price of typical "
    "steel-containing goods? The premium scales with steel content per unit — "
    "heavy goods (ships) absorb more, light goods (cars, houses) very little."
)

goods = gi.get("goods", [])
if goods:
    delta_bfbof = gi.get("delta_vs_bfbof_usd_per_t", 0.0)
    delta_green = gi.get("delta_vs_greenh2_usd_per_t", 0.0)
    delta_mkt   = gi.get("delta_vs_market_usd_per_t", 0.0)

    gcol1, gcol2, gcol3, gcol4, gcol5 = st.columns(5)
    def fmt_delta(v):
        return f"−${abs(v):.0f}/t  (cheaper)" if v < 0 else f"+${v:.0f}/t"

    def fmt_co2_change_kg(avoided):
        """Change vs a benchmark, kg/t: a saving shows as −, an increase as +."""
        return f"{-avoided:+,.0f} kg/t".replace("-", "−")

    def fmt_pct_change(reduction_pct):
        return f"{-reduction_pct:+.1f}%".replace("-", "−")

    def fmt_co2_t(v):
        """Tonnes CO₂, precision suited to the size (cars ~1 t, ships ~10⁴ t)."""
        return f"{v:,.0f} t" if abs(v) >= 100 else f"{v:,.2f} t"

    gcol1.metric("vs BF-BOF",        fmt_delta(delta_bfbof),
                 delta=f"{delta_bfbof:+.0f}", delta_color="inverse" if delta_bfbof > 0 else "normal")
    gcol2.metric("vs Green H₂",      fmt_delta(delta_green),
                 delta=f"{delta_green:+.0f}", delta_color="inverse" if delta_green > 0 else "normal")
    gcol3.metric("vs Market Steel",  fmt_delta(delta_mkt),
                 delta=f"{delta_mkt:+.0f}", delta_color="inverse" if delta_mkt > 0 else "normal")
    _co2_bf   = gi.get("bfbof_kg_co2_per_t_steel", 0.0)
    _co2_mod  = gi.get("model_kg_co2_per_t_steel", 0.0)
    _co2_pct  = gi.get("co2_reduction_pct", 0.0)
    gcol4.metric("CO₂ vs BF-BOF",
                 fmt_co2_change_kg(gi.get('co2_avoided_kg_per_t_steel', 0.0)),
                 delta=fmt_pct_change(_co2_pct), delta_color="inverse",
                 help=f"BF-BOF {_co2_bf:,.0f} kg CO₂/t (worldsteel 2025) vs MP-DRI-EAF "
                      f"{_co2_mod:,.0f} kg CO₂/t (cradle-to-gate). Updates with renewable "
                      "fraction, grid emissions factor, reactor heating mode and pellet "
                      "upstream — see Emissions assumptions in the sidebar.")
    _co2_dri     = gi.get("dri_eaf_kg_co2_per_t_steel", 0.0)
    _co2_dri_pct = gi.get("co2_reduction_vs_dri_eaf_pct", 0.0)
    gcol5.metric("CO₂ vs DRI-EAF",
                 fmt_co2_change_kg(gi.get('co2_avoided_vs_dri_eaf_kg_per_t_steel', 0.0)),
                 delta=fmt_pct_change(_co2_dri_pct), delta_color="inverse",
                 help=f"Conventional DRI-EAF {_co2_dri:,.0f} kg CO₂/t (worldsteel 2025, "
                      f"same boundary as BF-BOF) vs MP-DRI-EAF {_co2_mod:,.0f} kg CO₂/t "
                      "(cradle-to-gate). The route Hazer's hydrogen most directly "
                      "displaces. Display only — carbon credits use the BF-BOF baseline.")

    import pandas as pd
    df = pd.DataFrame([
        {
            "Product":              g["name"],
            "Steel content (t)":    f"{g['steel_tonnes']:,.1f}",
            "Unit price":           f"${g['unit_price_usd']:,.0f}",
            "vs BF-BOF":            f"${g['premium_vs_bfbof_usd']:+,.0f}",
            "vs Green H₂":          f"${g.get('premium_vs_greenh2_usd', 0):+,.0f}",
            "vs Market Steel":      f"${g.get('premium_vs_market_usd', 0):+,.0f}",
            "% of unit price":      f"{g['pct_of_unit_price']:.2f}%",
            "CO₂ avoided vs BF-BOF": (
                f"{fmt_co2_t(g.get('co2_avoided_t', 0.0))}  ({fmt_pct_change(_co2_pct)})"
            ),
            "CO₂ avoided vs DRI-EAF": (
                f"{fmt_co2_t(g.get('co2_avoided_vs_dri_eaf_t', 0.0))}  ({fmt_pct_change(_co2_dri_pct)})"
            ),
        }
        for g in goods
    ])
    st.table(df)

    st.caption(
        "Delta = Hazer integrated LCOP minus benchmark × steel content per unit. "
        "Negative values mean Hazer steel is cheaper than that reference. "
        "For light-steel goods (EVs, houses) the pass-through is sub-1%.  \n"
        f"**CO₂ avoided** = steel content × (benchmark − MP-DRI-EAF {_co2_mod:,.0f}) "
        f"kg CO₂/t, against BF-BOF {_co2_bf:,.0f} and conventional DRI-EAF {_co2_dri:,.0f} "
        "— worldsteel's 2025 CO₂ intensities by route (Sustainability Indicators 2026: "
        "Scope 1, 2 and some Scope 3, i.e. upstream of purchased fuels, alloys and lime). "
        "The DRI-EAF average may include coal-based DRI; against a gas-only DRI plant "
        "(~1.0–1.2 t/t on the model's own blocks) the saving is smaller. "
        "The model side is cradle-to-gate: "
        "EAF direct + grid electricity + ore pelletising + upstream natural gas (NGA 2026 Scope 3 "
        "factor). The upstream factor rests on the inventory's ~0.5 % methane-leakage basis, which "
        "independent studies consider low, so treat the saving as optimistic on that point."
    )

st.divider()

# ── LCOP Global Sensitivity Analysis (Sobol) ─────────────────────────────────
st.subheader("LCOP Global Sensitivity — Sobol Variance Decomposition")
st.markdown("""
Which inputs drive the most variance in the **Levelised Cost of Green Steel**?

This analysis treats **H₂ as an explicit purchased input** ($/kg) — the DRI/EAF operator's
perspective — rather than deriving it from NG price. This lets you see directly how
sensitive steel cost is to the hydrogen market price vs. electricity, iron ore, and
financing costs.

Together with the **LCOH Sobol on the Methane Pyrolysis page**, these two analyses tell
the full cost chain story:

> **NG price → LCOH** (Page 1) → **H₂ price → LCOP** (this page)

| Index | Meaning |
|-------|---------|
| **S₁** first-order | Fraction of LCOP variance explained by this parameter alone |
| **Sₜ** total-order | Includes all interaction effects with other parameters |

Parameter ranges: H₂ \\$1–6/kg · RE CAPEX \\$0.8–2.5/W · RE fraction 0–100% ·
Electricity \\$30–150/MWh · Iron ore \\$100–250/t · Fe grade 60–70% ·
Carbon credit \\$0–150/t · EAF carbon/graphite \\$150–600/t · Discount rate 5–12%.
""",unsafe_allow_html=True)

_p6_c1, _p6_c2 = st.columns([2, 1])
with _p6_c1:
    _p6_sobol_N = st.select_slider(
        "Sobol base sample N  (model runs = N × 11)",
        options=[64, 128, 256, 512], value=128,
        help="128 → 1,408 runs ≈ 1–2 s   |   256 → 2,816 runs ≈ 2–4 s  (D=9, N×11)",
        key="p6_sobol_N",
    )
with _p6_c2:
    _p6_run_btn = st.button("▶ Run LCOP Sobol", type="primary", key="p6_sobol_run")

if "p6_lcop_sobol_result" not in st.session_state:
    st.session_state["p6_lcop_sobol_result"] = None

if _p6_run_btn:
    from methane_catalytic_pyrolysis_model.analysis.lcop_sensitivity import run_lcop_sobol, LCOP_OUTPUT_KEY
    _n_runs = _p6_sobol_N * 11
    with st.spinner(f"Running {_n_runs:,} LCOP model evaluations…"):
        st.session_state["p6_lcop_sobol_result"] = run_lcop_sobol(
            N=_p6_sobol_N, steel_tpy=S
        )
    _p6r = st.session_state["p6_lcop_sobol_result"]
    st.success(f"Done — {_p6r['n_samples']:,} samples, {_p6r['n_failed']} failed.")

_p6_sobol_res = st.session_state.get("p6_lcop_sobol_result")
if _p6_sobol_res is not None:
    from methane_catalytic_pyrolysis_model.analysis.lcop_sensitivity import LCOP_OUTPUT_KEY
    _p6_idx   = _p6_sobol_res["indices"]
    _p6_plab  = _p6_sobol_res["param_labels"]
    _p6_pnam  = _p6_sobol_res["problem"]["names"]
    _p6_hlab  = [_p6_plab[n] for n in _p6_pnam]

    if LCOP_OUTPUT_KEY in _p6_idx:
        _si = _p6_idx[LCOP_OUTPUT_KEY]
        _order = sorted(range(len(_si["ST"])), key=lambda i: max(0, _si["ST"][i]), reverse=True)
        _sl  = [_p6_hlab[i] for i in _order]
        _s1v = [max(0.0, _si["S1"][i]) for i in _order]
        _stv = [max(0.0, _si["ST"][i]) for i in _order]
        _s1c = [_si["S1_conf"][i] for i in _order]
        _stc = [_si["ST_conf"][i] for i in _order]

        fig_p6s = go.Figure()
        fig_p6s.add_trace(go.Bar(
            name="Sₜ  total-order", x=_stv, y=_sl, orientation="h",
            marker_color="#C0392B", opacity=0.55,
            error_x=dict(type="data", array=_stc, visible=True,
                         color="#922B21", thickness=1.5),
        ))
        fig_p6s.add_trace(go.Bar(
            name="S₁  first-order", x=_s1v, y=_sl, orientation="h",
            marker_color="#2471A3",
            error_x=dict(type="data", array=_s1c, visible=True,
                         color="#1A5276", thickness=1.5),
        ))
        fig_p6s.update_layout(**chart_layout(
            title=f"Sobol Sensitivity — {LCOP_OUTPUT_KEY}  ({_p6_sobol_res['n_samples']:,} samples)",
            xaxis=dict(title="Sobol index (fraction of total variance)",
                       range=[0, 1.05], gridcolor="#EEEEEE", automargin=True),
            yaxis=dict(automargin=True, tickfont=dict(size=11)),
            barmode="overlay",
            height=420,
            margin=dict(t=70, b=40, l=220, r=40),
        ))
        st.plotly_chart(fig_p6s, width="stretch")

        import pandas as pd
        df_p6s = pd.DataFrame({
            "Parameter":          _sl,
            "S₁ (first-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(_s1v, _s1c)],
            "Sₜ (total-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(_stv, _stc)],
            "Interaction Sₜ−S₁": [f"{max(0, _stv[i] - _s1v[i]):.3f}" for i in range(len(_sl))],
        })
        with st.expander("Full index table"):
            st.dataframe(df_p6s, width="stretch", hide_index=True)

        _top = _sl[0]
        _has_interactions = any((_stv[i] - _s1v[i]) > 0.05 for i in range(len(_sl)))
        st.info(
            f"**Top driver of LCOP variance:** **{_top}** (Sₜ = {_stv[0]:.2f}).  "
            + (
                "Strong interaction effects — two or more parameters jointly "
                "influence green steel cost beyond their individual contributions."
                if _has_interactions else
                "Parameters act largely independently across the global range."
            )
        )
        st.caption(
            "H₂ cost range $1–6/kg covers: turquoise H₂ from cheap gas (~$1.5/kg), "
            "blue H₂ with CCS (~$2.5–3.5/kg), green H₂ from electrolysis (~$4–6/kg). "
            "The LCOH Sobol on the **Methane Pyrolysis page** shows which inputs drive "
            "H₂ cost within the turquoise pathway."
        )
    else:
        st.info("Re-run the analysis to see LCOP sensitivity results.")
else:
    st.info(
        "Click **▶ Run LCOP Sobol** to identify which of the 9 parameters — "
        "H₂ price, renewable energy, electricity, iron ore, iron ore grade, "
        "carbon credit, EAF carbon cost, and discount rate — "
        "contribute most to green steel cost uncertainty."
    )
