"""
Page 4 — Antorra-style solid graphite Thermal Energy Storage (TES).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go
import numpy as np

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, chart_layout
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_indicator)
from methane_catalytic_pyrolysis_model.constants.economic import (
    PRICE_BFBOF_STEEL_USD_PER_TONNE,
)

st.set_page_config(page_title="Thermal Energy Storage (TES)", layout="wide")
inject_theme()
st.title("Thermal Energy Storage — Solid Graphite (Antorra-style)")

st.markdown("""
The methane pyrolysis co-product graphite doubles as the **storage medium**
for a solid-state Thermal Energy Storage (TES) system.  This is the same
principle as Antorra Energy's technology — graphite is electrically heated
(resistive), stores energy at ~1 MWh<sub>th</sub>/tonne, and delivers **process heat**
to the endothermic methane pyrolysis reactor and DRI pre-heat duty.

**Key advantage vs Li-ion:**  heat-only TES costs **\\$5–15/kWh<sub>th</sub>** vs
\\$150–300/kWh for battery storage.  The graphite is already produced as a
by-product, so the incremental CAPEX is very low.
""", unsafe_allow_html=True)

with st.sidebar:
    st.header("TES Inputs")
    steel_tpy   = steel_scale_slider()
    tes_hours   = st.slider("TES storage hours",  4, 24, 12, 2)
    tes_cost    = st.slider("TES CAPEX ($/kWh_th)", 5, 30, 15, 1)
    re_frac     = st.slider("Renewable fraction (%)", 50, 100, 80, 10) / 100
    oversize    = st.slider(
        "TES oversize factor", 1.0, 6.0, 1.0, 0.25,
        help="1.0 = sized only for the thermal duty (any electricity dispatch "
             "is sink-limited to whatever heat can't absorb). >1.0 grows the "
             "TES so residual throughput can be sent through TPV (η≈35%) "
             "to EAF / MP aux / DRI aux loads — at the cost of more graphite "
             "and more CAPEX. At base config the heat sink absorbs everything up "
             "to ~3× — TPV electricity first appears at about 3.0×, and "
             "beyond that residual throughput flows to the electricity sink.",
    )
    _ore_type = iron_ore_type_indicator()
    _rtype = reactor_type_indicator()

r  = run_model(steel_tpy=steel_tpy,
               ore_type=_ore_type,
               tes_storage_hours=tes_hours,
               capex_tes_usd_per_kwh_th=tes_cost,
               renewable_fraction=re_frac,
               tes_oversize_factor=oversize,
               mp_reactor_type=_rtype)
mf = r["mass_flows"]
ef = r["energy_flows"]
e  = r["economics"]

# ── KPIs ──────────────────────────────────────────────────────────────────────
row1 = st.columns(4)

row1[0].metric("Thermal power",   f"{ef.get('tes_thermal_power_mw', 0):.1f} MWₜₕ",
          "Peak discharge",height='stretch')
row1[1].metric("Elec power (TPV)", f"{ef.get('tes_elec_power_mw', 0):.1f} MW",
          f"η={35}% via TPV",height='stretch')
row1[2].metric("TES capacity",    f"{ef['tes_capacity_mwh_th']:.0f} MWhₜₕ",
          f"{ef.get('tes_discharge_hours', 0):.1f}h at rated power",height='stretch')
_tes_T = ef.get('tes_storage_temperature_C', 2000)
row1[3].metric("Storage temp",    f"{_tes_T:,.0f} °C",
          help=f"Graphite storage medium operates at up to {_tes_T:,} °C — "
               "far above molten salt TES (~565 °C) or Li-ion (~60 °C). "
               "High temperature enables high energy density (~1 MWhₜₕ/tonne) "
               "and direct process-heat delivery without a heat exchanger penalty.",height='stretch')

row2 = st.columns(3)
row2[0].metric("Graphite medium", f"{ef['tes_graphite_medium_t']:.0f} t",height='stretch',)
row2[1].metric("TES CAPEX",       f"${e['capex_tes_usd_m']:.2f}M",
          f"${tes_cost}/kWhₜₕ",height='stretch',)
row2[2].metric("Utilization",
          f"{ef.get('tes_utilization_pct', 0):.0f}%",
          "Sink-limited",height='stretch')
st.divider()

col_l, col_r = st.columns(2)

# ── TES sizing breakdown ──────────────────────────────────────────────────────
with col_l:
    st.subheader("TES Sizing Methodology")

    hazer_kw = ef["hazer_thermal_kw"]
    dri_kw   = ef["dri_net_heat_kw"]
    total_kw = ef["tes_process_heat_kw"]
    cap_mwh  = ef["tes_capacity_mwh_th"]

    st.markdown(f"""
| Component | Heat duty |
|-----------|-----------|
| Methane pyrolysis reactor (endothermic) | **{hazer_kw/1e3:.2f} MW** |
| DRI shaft furnace (net pre-heat) | **{dri_kw/1e3:.2f} MW** |
| **Total process heat** | **{total_kw/1e3:.2f} MW** |
| × Storage hours ({tes_hours} h) | {total_kw/1e3*tes_hours:.1f} MWh<sub>th</sub> |
| × Renewable fraction ({re_frac*100:.0f}%) | {total_kw/1e3*tes_hours*re_frac:.1f} MWh<sub>th</sub> |
| × Oversize factor ({oversize:.2f}×) | |
| **TES capacity** | **{cap_mwh:.1f} MWh<sub>th</sub>** |
| ÷ 1 MWh<sub>th</sub>/t graphite | |
| **Graphite storage medium** | **{cap_mwh:.1f} t** |

**CAPEX:** {cap_mwh:.1f} MWh<sub>th</sub> × 1,000 kWh/MWh × \\${tes_cost} kWh<sub>th</sub>
= **\\${cap_mwh * tes_cost / 1000:.2f}M**
    """, unsafe_allow_html=True)

    st.caption(
        "Sizing basis: thermal duty × storage hours × renewable fraction × oversize. "
        "The renewable-fraction term is easy to miss — TES only has to bridge the "
        "**renewable** share of the gap, since grid supply covers the rest, so at "
        f"{re_frac*100:.0f}% RE the store is {re_frac*100:.0f}% of the full-duty "
        "reservoir. This table previously showed duty × hours alone, which did not "
        "reproduce the capacity in the row beneath it. "
        "1 tonne of graphite stores ~1 MWh_th at operating temperature.\n\n"
        "That is the **sizing** rationale, not a statement about where the charging "
        "energy comes from: charging is a load on the busbar inside "
        "`total_elec_demand`, carried entirely by renewables (surplus that would "
        "otherwise be curtailed), with high-grade waste heat above 1,020 °C "
        "displacing part of it."
    )

# ── Cost comparison: TES vs battery ──────────────────────────────────────────
with col_r:
    st.subheader("TES vs Battery Storage — Cost Comparison")

    cap_kwh = ef["tes_capacity_mwh_th"] * 1000   # kWh_th

    storage_types = ["Antorra Solid\nGraphite TES\n(this model)",
                     "Li-ion\n(grid-scale)",
                     "Vanadium Flow\nBattery",
                     "Molten Salt\nTES (CSP)"]
    cost_per_kwh  = [tes_cost, 250, 300, 25]
    total_cost_m  = [cap_kwh * c / 1e6 for c in cost_per_kwh]
    bar_colours      = ["#27AE60", "#922B21", "#E67E22", "#2980B9"]
    # rgba equivalents at 50% opacity for the second series
    bar_colours_faded = [
        "rgba(39,174,96,0.5)",
        "rgba(146,43,33,0.5)",
        "rgba(230,126,34,0.5)",
        "rgba(41,128,185,0.5)",
    ]

    fig_comp = go.Figure()
    fig_comp.add_trace(go.Bar(
        name="Unit cost ($/kWh)",
        x=storage_types,
        y=cost_per_kwh,
        offsetgroup=1,
        marker_color=bar_colours,
        text=[f"${c}/kWh" for c in cost_per_kwh],
        textposition="outside",
        yaxis="y",
    ))
    fig_comp.add_trace(go.Bar(
        name=f"Total CAPEX for {cap_kwh/1000:.0f} MWh_th",
        x=storage_types,
        y=total_cost_m,
        offsetgroup=2,
        marker_color=bar_colours_faded,
        text=[f"${v:.2f}M" for v in total_cost_m],
        textposition="outside",
        yaxis="y2",
    ))
    fig_comp.update_layout(
        title=f"Storage cost comparison for {cap_kwh/1000:.0f} MWh capacity",
        yaxis=dict(title="$/kWh", gridcolor="#EEEEEE", automargin=True),
        yaxis2=dict(title="Total CAPEX ($M)", overlaying="y", side="right", automargin=True),
        barmode="group",
        height=420,
        paper_bgcolor="#F8F8F8",
        plot_bgcolor="#F8F8F8",
        legend=dict(orientation="h", y=1.10),
        margin=dict(t=80, b=120, l=60, r=60),
    )
    st.plotly_chart(fig_comp, width="stretch")

st.divider()

# ── Pinch Analysis — Heat Integration ─────────────────────────────────────────
st.subheader("Heat Integration — Pinch Analysis")

pinch = r.get("pinch", {})
if pinch:
    p1, p2, p3, p4 = st.columns(4)
    _pinch_T = pinch.get('pinch_temperature_C')
    p1.metric("Pinch point",
              pinch.get('pinch_label', f"{_pinch_T:.0f} °C" if _pinch_T is not None else "N/A"),
              help="None = system is heat-surplus; no internal temperature bottleneck")
    p2.metric("Heat recovery",       f"{pinch.get('recovery_kw', 0) / 1000:.1f} MW",
              f"{pinch.get('recovery_mwh_yr', 0):,.0f} MWh/yr")
    p3.metric("Min. external heat",  f"{pinch.get('min_heating_kw', 0) / 1000:.1f} MW",
              "after internal recovery")
    p4.metric("Annual savings",      f"${pinch.get('heat_recovery_savings_usd_yr', 0) / 1e6:.2f}M/yr",
              help="Process recovery (NG displaced) + Hazer endotherm TES saving")

    hot_s  = pinch.get("hot_streams", [])
    cold_s = pinch.get("cold_streams", [])
    if hot_s or cold_s:
        all_s   = hot_s + cold_s
        names   = [s["name"] for s in all_s]
        duties  = [s["duty_kW"] / 1000 for s in all_s]
        t_range = [f"{s['T_supply_C']}°C → {s['T_target_C']}°C" for s in all_s]
        colours = ["#E74C3C"] * len(hot_s) + ["#2980B9"] * len(cold_s)

        fig_pinch = go.Figure(go.Bar(
            y=names, x=duties, orientation="h",
            marker_color=colours,
            text=[f"{d:.1f} MW  ({t})" for d, t in zip(duties, t_range)],
            textposition="outside",
        ))
        fig_pinch.update_layout(
            title="Stream heat duties — red: hot (available to give)  |  blue: cold (require heating)",
            xaxis_title="Heat duty (MW)",
            height=300,
            paper_bgcolor="#F8F8F8", plot_bgcolor="#F8F8F8",
            showlegend=False,
            margin=dict(t=60, b=40, l=220, r=160),
            xaxis=dict(automargin=True, gridcolor="#EEEEEE"),
            yaxis=dict(automargin=True),
            font=dict(size=11),
        )
        st.plotly_chart(fig_pinch, width="stretch")

    # Stream list is rendered from the model, not asserted. The previous caption
    # described an H2 preheat stream that does not exist (H2 leaves the pyrolysis
    # reactor already at ~950 C, so preheating it would double-count internal
    # reactor heat) and quoted the wrong temperatures for the two that do.
    _hot_txt = ", ".join(f"{s['name']} ({s['T_supply_C']:.0f}→{s['T_target_C']:.0f} °C)"
                         for s in hot_s) or "none"
    _cold_txt = ", ".join(f"{s['name']} ({s['T_supply_C']:.0f}→{s['T_target_C']:.0f} °C)"
                          for s in cold_s) or "none"
    st.caption(
        f"Hot streams: {_hot_txt}.  Cold streams: {_cold_txt}.  \n"
        f"Recoverable heat {pinch.get('recovery_kw', 0) / 1000:.1f} MW reduces external heating "
        f"from {pinch.get('total_cold_duty_kw', 0) / 1000:.1f} MW gross to "
        f"{pinch.get('min_heating_kw', 0) / 1000:.1f} MW net.  \n"
        "The MP endothermic duty is **not** a pinch stream — it is required at "
        "~950 °C, above any available hot stream, so it is served by "
        + ("induction heating (Hazer's design; stored heat cannot reach it)"
           if ef.get('mp_heating_mode') == 'induction'
           else "TES discharge or direct electric heating")
        + " rather than process-to-process recovery."
    )

st.divider()

# ── Merit Dispatch — Heat vs Electricity ──────────────────────────────────────
st.subheader("Merit Dispatch — Heat vs Electricity")

td = r.get("tes_dispatch", {})
if td:
    row1 = st.columns(2)
    row1[0].metric("Heat delivered",  f"{ef.get('tes_heat_delivered_mwh_yr', 0):,.0f} MWhₜₕ/yr")
    row1[1].metric("Elec delivered",  f"{ef.get('tes_elec_delivered_mwh_yr', 0):,.0f} MWh/yr")
    row2 = st.columns(2)
    row2[0].metric("Net TES revenue", f"${td.get('net_revenue_usd_yr', 0) / 1e6:.2f}M/yr")
    payback = td.get("payback_years", float("inf"))
    row2[1].metric("TES payback",     f"{payback:.1f} yr" if payback != float("inf") else "—")

    # Saturation diagnostic — explains why elec dispatch is often 0
    heat_sink_mwh = ef.get('onsite_heat_demand_mwh_yr', 0)
    elec_sink_mwh = ef.get('onsite_elec_demand_mwh_yr', 0)
    throughput_mwh = ef.get('tes_throughput_mwh_yr', 0)
    eaf_mwh = ef.get('eaf_elec_mwh_yr', 0)
    mp_aux_mwh = ef.get('mp_aux_elec_mwh_yr', 0)
    dri_aux_mwh = ef.get('dri_aux_elec_mwh_yr', 0)

    st.markdown(
        f"**Sink composition** &nbsp;·&nbsp; "
        f"Heat: **{heat_sink_mwh:,.0f}** MWhₜₕ/yr "
        + ("(DRI net heat − recovery; the MP endotherm is induction-heated) "
           if ef.get('mp_heating_mode') == 'induction'
           else "(MP endotherm + DRI net heat − recovery) ")
        + "&nbsp;|&nbsp; "
        f"Electricity: **{elec_sink_mwh:,.0f}** MWh/yr "
        f"(EAF {eaf_mwh:,.0f} + MP aux {mp_aux_mwh:,.0f} + DRI aux {dri_aux_mwh:,.0f})"
    )
    if heat_sink_mwh > throughput_mwh and ef.get('tes_elec_delivered_mwh_yr', 0) == 0:
        st.info(
            f"**Heat saturates the dispatch.** Annual TES throughput "
            f"({throughput_mwh:,.0f} MWh) is smaller than the heat sink "
            f"({heat_sink_mwh:,.0f} MWh), so all stored energy goes out as heat "
            f"at η≈90%. To send TES through TPV to the {elec_sink_mwh:,.0f} "
            f"MWh/yr electricity sink (EAF + MP aux + DRI aux), increase "
            f"**TES oversize factor** in the sidebar — that grows capacity "
            f"beyond pure thermal sizing at the cost of more graphite + CAPEX."
        )
    st.caption(
        "Dispatch is sink-limited: fill process heat first (η ≈ 90%), then "
        "electricity via TPV (η ≈ 35%) to EAF, MP plant aux (PSA, site aux, "
        "H₂ delivery compression) and DRI aux."
    )
else:
    st.info("Run with a non-zero TES capacity to see merit dispatch results.")

st.divider()

# ── LCOP sensitivity — TES storage hours vs cost rate ─────────────────────────
st.subheader("LCOP Sensitivity — TES Storage Hours vs Cost Rate")

hours_range = [2, 4, 6, 8, 12, 16, 24]
cost_scenarios = {f"${c}/kWh_th": c for c in [5, 10, 15, 25]}

fig_sens = go.Figure()
sc_colours = ["#1E8449", "#2980B9", "#E67E22", "#922B21"]
for (label, tc), col in zip(cost_scenarios.items(), sc_colours):
    lcops = []
    for hr in hours_range:
        # Must inherit every sidebar setting that moves LCOP. `tes_oversize_factor`
        # is a slider on THIS page and was omitted — it is worth up to $167/t
        # (1.0x -> 6.0x), so the chart could contradict the KPIs above it.
        res = run_model(steel_tpy=steel_tpy,
                        ore_type=_ore_type,
                        tes_storage_hours=hr,
                        capex_tes_usd_per_kwh_th=tc,
                        renewable_fraction=re_frac,
                        tes_oversize_factor=oversize,
                        mp_reactor_type=_rtype)
        lcops.append(res["economics"]["LCOP_steel_usd_per_t"])
    fig_sens.add_trace(go.Scatter(
        x=hours_range, y=lcops,
        mode="lines+markers", name=label,
        line=dict(color=col, width=2), marker=dict(size=7),
    ))

fig_sens.add_hline(
    y=PRICE_BFBOF_STEEL_USD_PER_TONNE, line_dash="dash", line_color="#555",
    annotation_text=f"BF-BOF A${PRICE_BFBOF_STEEL_USD_PER_TONNE:,.0f}/t (Australia, GEI US$536 converted)",
    annotation_position="bottom right")
fig_sens.add_vline(x=tes_hours, line_dash="dot", line_color="#AAA",
                   annotation_text=f"{tes_hours}h selected")
fig_sens.update_layout(**chart_layout(
    title=(f"LCOP vs TES sizing and cost rate  ·  {steel_tpy/1000:,.0f} kt/yr, "
           f"{re_frac*100:.0f}% RE, oversize {oversize:.2f}×"),
    xaxis_title="TES storage hours",
    yaxis_title="LCOP ($/t liquid steel)",
    height=440,
))
st.plotly_chart(fig_sens, width="stretch")
