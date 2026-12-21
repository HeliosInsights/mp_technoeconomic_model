"""
Page 3 — Electric Arc Furnace and liquid steel production.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, chart_layout
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_indicator)
from app.utils.defaults import DEFAULTS as _D
from methane_catalytic_pyrolysis_model.constants.economic import (
    PRICE_BFBOF_STEEL_USD_PER_TONNE,
)

st.set_page_config(page_title="EAF & Steel", layout="wide")
inject_theme()
st.title("Electric Arc Furnace (EAF) — Liquid Steel")

_INTRO = st.empty()   # filled once the model has run, so the figures are real

with st.sidebar:
    st.header("EAF Inputs")
    steel_tpy  = steel_scale_slider()
    elec_price = st.slider("Electricity price ($/MWh)", 30, 150, 80, 5)
    re_frac    = st.slider("Renewable fraction (%)", 0, 100, 80, 10) / 100
    re_capex   = st.slider("Renewable CAPEX ($/W)", 0.8, 3.0, float(_D.capex_renewable_usd_m_per_mw), 0.1,
                           help="Installed cost of behind-the-meter solar + wind. "
                                "Lower CAPEX → lower levelised electricity cost → lower LCOP.")
    st.divider()
    inc_cc     = st.toggle("Include carbon credits", value=False,
                           help="Safeguard Mechanism credits (SMCs): Scope 1 below the default steel baseline (primary iron 2.08 + ferrous feed 0.098 t CO₂e/t), declining to zero by 2050, levelised over the project life. Off = no policy revenue.")
    carbon_cr  = st.slider("Safeguard credit price (A$/t CO₂e)", 0, 200,
                           int(_D.carbon_credit_usd_per_t), 1,
                           disabled=not inc_cc)
    _ore_type = iron_ore_type_indicator()
    _rtype = reactor_type_indicator()

r  = run_model(steel_tpy=steel_tpy,
               ore_type=_ore_type,
               electricity_price_usd_per_mwh=elec_price,
               renewable_fraction=re_frac,
               capex_renewable_usd_m_per_mw=re_capex,
               include_carbon_credit=inc_cc,
               carbon_credit_usd_per_t=carbon_cr,
               mp_reactor_type=_rtype)
mf = r["mass_flows"]
ef = r["energy_flows"]
e  = r["economics"]
em = r["emissions"]
perf = r.get("performance", {})

_INTRO.markdown(
    f"""
DRI ({perf.get('dri_metallization', 0.93)*100:.0f}% metallisation) is melted in an Electric Arc
Furnace to produce liquid steel. The graphite co-product from methane pyrolysis serves as
the **carbon injection** feedstock, replacing petroleum coke.

At the current settings: **{ef['eaf_energy_kwh_per_t']:.0f} kWh/t steel** net electrical
energy (gross {ef['eaf_energy_per_tonne_kwh']:.0f} less a
{ef['hot_dri_credit_kwh_per_t']:.0f} kWh/t hot-DRI charging credit),
**{mf['dri_tpy']/mf['steel_tpy']:.2f} t DRI/t steel**, and
**{mf['eaf_carbon_tpy']/mf['steel_tpy']*1000:.0f} kg carbon injection/t steel**.
"""
)

# ── KPIs ──────────────────────────────────────────────────────────────────────
row1 = st.columns(4)
row1[0].metric("Steel output",       f"{mf['steel_tpy']/1e3:.0f} kt/yr")
row1[1].metric("EAF electricity",    f"{ef['eaf_elec_mwh_yr']/1e3:.0f} GWh/yr",
          f"{ef['eaf_elec_kw']/1e3:.1f} MW avg")
row1[2].metric("Renewable supply",   f"{ef['renewable_mwh_yr']/1e3:.0f} GWh/yr",
          f"{re_frac*100:.0f}%")
row1[3].metric("CO₂ intensity",      f"{em['emissions_intensity_kg_co2_per_t_steel']:.0f} kg/t",
          f"{em.get('cradle_to_gate_kg_co2_per_t_steel', 0):.0f} cradle-to-gate vs "
          f"{em['bfbof_baseline_emissions_tpy'] * 1000 / mf['steel_tpy']:,.0f} BF-BOF",
          help="Headline is Scope 1+2 (EAF direct + grid). The BF-BOF comparison — "
               "worldsteel 2025 CO₂ intensity, the baseline used for carbon credits — "
               "is made on cradle-to-gate (adds ore pelletising).")
row2 = st.columns(4)
_cc_label = (f"Carbon credits  (@ ${carbon_cr}/t CO₂)" if inc_cc
             else "Carbon credits  (toggle off)")
row2[0].metric(_cc_label,            f"${e['carbon_credit_revenue_usd_m_yr']:.1f}M/yr")
row2[1].metric("Scope-1 CO₂",        f"{em.get('scope1_co2_kg_per_t_steel', 0):.1f} kg/t",
          "EAF C injection (authoritative)",
          help="Direct process CO₂ from EAF carbon injection — computed by ElectricArcFurnace from DRI + carbon stoichiometry")

# ── EAF process performance (sourced from ElectricArcFurnace module) ─────────

row2[2].metric("Process losses",    f"{mf.get('eaf_losses_tpy', 0)/1e3:.2f} kt/yr",
          f"{perf.get('eaf_loss_fraction', 0)*100:.1f}% of DRI feed",
          help="Slag + volatiles lost during refining")

row2[3].metric("EAF efficiency",    f"{perf.get('eaf_efficiency', 0)*100:.0f} %",
          help="Electrical-to-useful-heat conversion in the arc")

row3 = st.columns(4)

row3[0].metric("EAF CO₂ (direct)",  f"{mf.get('eaf_co2_tpy', 0)/1e3:.2f} kt/yr",
          help="From carbon oxidation — sets scope-1 intensity")
row3[1].metric("Specific energy",
          f"{ef.get('eaf_energy_kwh_per_t', 0):.0f} kWh/t steel",
          f"gross {ef.get('eaf_energy_per_tonne_kwh', 0):.0f} − "
          f"{ef.get('hot_dri_credit_kwh_per_t', 0):.0f} hot-DRI credit",
          help=("NET electrical energy, which is what `eaf_elec_mwh_yr` is built from. "
                "This KPI previously showed the GROSS figure (450 kWh/t) under a "
                "'net of hot-DRI credit' label — the two differ by the credit."))
row3[2].metric("Waste heat",        f"{ef.get('eaf_waste_heat_kw', 0)/1e3:.1f} MW",
          help="Available for recovery (pre-heating scrap, co-gen, etc.)")
_eaf_T = ef.get('eaf_tapping_temperature_C', 1650)
row3[3].metric("Tapping temp",      f"{_eaf_T:.0f} °C",
          help=f"Liquid steel tapping temperature ({_eaf_T:.0f} °C). "
               "Valid range: 1,500–1,800 °C. Sets the thermal duty on the "
               "EAF and drives waste-heat availability for recovery.")

st.divider()

col_l, col_r = st.columns(2)

# ── Energy input breakdown ────────────────────────────────────────────────────
with col_l:
    st.subheader("Electrical Energy — Supply vs Demand")

    # Two stacks, not three bars. Renewable + grid IS the total demand, so the
    # previous chart plotted aux (a demand component) alongside them as if it
    # were a third source — double-counting ~30 GWh of a 157 GWh total.
    _sup = {
        "Renewable (behind-meter)": ef["renewable_mwh_yr"] / 1e3,
        "Grid (top-up)":            ef["grid_mwh_yr"] / 1e3,
    }
    _dem = {
        "EAF":                  ef["eaf_elec_mwh_yr"] / 1e3,
        "MP auxiliaries":       ef["mp_aux_elec_mwh_yr"] / 1e3,
        "DRI auxiliaries":      ef["dri_aux_elec_mwh_yr"] / 1e3,
    }
    _ph = ef.get("process_heat_elec_mwh_yr", 0.0) / 1e3
    if _ph > 0:
        _dem["Electric process heat"] = _ph
    # TES charging is a demand component, not a separate source — it sits inside
    # the renewable supply, so the two stacks still balance.
    _tes = ef.get("tes_charge_mwh_yr", 0.0) / 1e3
    if _tes > 0:
        _dem["TES charging"] = _tes

    # Keyed by label, not by position: the demand series set is conditional, so a
    # positional zip() hands "TES charging" the electric-heat colour whenever
    # process heat is not electrified.
    _DEM_COLOURS = {
        "EAF":                   "#117A65",
        "MP auxiliaries":        "#884EA0",
        "DRI auxiliaries":       "#2471A3",
        "Electric process heat": "#C2410C",
        "TES charging":          "#4a3aa7",   # C_TES — matches the flow diagram
    }

    fig_e = go.Figure()
    for (lbl, v), c in zip(_sup.items(), ["#F4D03F", "#AAB7B8"]):
        fig_e.add_trace(go.Bar(name=lbl, x=["Supply"], y=[v],
                               marker_color=c, text=f"{v:,.0f}", textposition="inside"))
    for lbl, v in _dem.items():
        fig_e.add_trace(go.Bar(name=lbl, x=["Demand"], y=[v],
                               marker_color=_DEM_COLOURS[lbl],
                               text=f"{v:,.0f}", textposition="inside"))

    fig_e.update_layout(**chart_layout(
        title=f"Total electrical demand {ef['total_elec_demand_mwh_yr']/1e3:,.0f} GWh/yr",
        yaxis_title="GWh/yr",
        barmode="stack",
        height=420,
    ))
    st.plotly_chart(fig_e, width="stretch")
    st.caption(
        f"Supply {sum(_sup.values()):,.0f} GWh = demand {sum(_dem.values()):,.0f} GWh. "
        "The two stacks are the same energy seen from either side — auxiliaries, "
        "process heat and TES charging sit **inside** the renewable/grid total, not "
        "beside it. TES charging is carried entirely by renewables: the store absorbs "
        "surplus that would otherwise be curtailed, so it adds no grid purchase."
    )

# ── Emissions comparison ──────────────────────────────────────────────────────
with col_r:
    st.subheader("CO₂ Emissions Comparison")

    routes = ["BF-BOF\n(coking coal)", "BF-BOF + CCS\n(90%)", "DRI-EAF\n(natural gas)",
              "This model\n(H₂ DRI, green)", "Green H₂\n(electrolysis)"]
    intensities = [1800, 180, 700, em["emissions_intensity_kg_co2_per_t_steel"], 25]
    colours = ["#922B21", "#E59866", "#E67E22", "#27AE60", "#1A5276"]

    fig_em = go.Figure(go.Bar(
        x=routes, y=intensities,
        marker_color=colours,
        text=[f"{v:.0f}" for v in intensities],
        textposition="outside",
    ))
    fig_em.update_layout(**chart_layout(
        title="Scope 1+2 emissions intensity by steelmaking route",
        yaxis_title="kg CO₂ / tonne liquid steel",
        xaxis=dict(automargin=True, tickfont=dict(size=10)),
    ))
    st.plotly_chart(fig_em, width="stretch")

st.divider()

# ── Electricity price sensitivity ─────────────────────────────────────────────
st.subheader("LCOP Sensitivity — Electricity Price vs Renewable Fraction")

elec_range = list(range(20, 151, 10))
re_scenarios = {
    "100% Renewable": 1.0,
    "80% Renewable":  0.80,
    "50% Renewable":  0.50,
    "Grid only":      0.0,
}

fig_sens = go.Figure()
colours_s = ["#27AE60", "#2980B9", "#E67E22", "#922B21"]
for (label, frac), col in zip(re_scenarios.items(), colours_s):
    lcops = []
    for ep in elec_range:
        # Must inherit EVERY sidebar setting that moves LCOP, or the chart
        # silently disagrees with the KPIs above it. `capex_renewable_usd_m_per_mw`
        # and `include_carbon_credit` were both missing: RE CAPEX alone swings LCOP
        # by ~$187/t, more than the whole range this chart displays, and the
        # carbon-credit toggle was honoured by the KPIs but not here.
        res = run_model(steel_tpy=steel_tpy,
                        ore_type=_ore_type,
                        electricity_price_usd_per_mwh=ep,
                        renewable_fraction=frac,
                        capex_renewable_usd_m_per_mw=re_capex,
                        include_carbon_credit=inc_cc,
                        carbon_credit_usd_per_t=carbon_cr,
                        mp_reactor_type=_rtype)
        lcops.append(res["economics"]["LCOP_steel_usd_per_t"])
    fig_sens.add_trace(go.Scatter(
        x=elec_range, y=lcops,
        mode="lines", name=label,
        line=dict(color=col, width=2),
    ))

fig_sens.add_hline(
    y=PRICE_BFBOF_STEEL_USD_PER_TONNE, line_dash="dash", line_color="#555555",
    annotation_text=f"BF-BOF A${PRICE_BFBOF_STEEL_USD_PER_TONNE:,.0f}/t (Australia, GEI US$536 converted)",
    annotation_position="bottom right")
fig_sens.add_vline(x=elec_price, line_dash="dot", line_color="#AAA",
                   annotation_text=f"${elec_price}/MWh selected",
                   annotation_position="top left")
fig_sens.update_layout(**chart_layout(
    title=(f"LCOP vs grid price at {steel_tpy/1000:,.0f} kt/yr, "
           f"RE CAPEX ${re_capex:.1f}M/MW"),
    xaxis_title="Grid electricity price ($/MWh)",
    yaxis_title="LCOP ($/t liquid steel)",
    height=440,
))
st.plotly_chart(fig_sens, width="stretch")
st.caption(
    "The lines cross because renewable and grid supply trade off: a 100% renewable "
    "plant is **flat** in grid price (it buys none) but carries the full renewable "
    "CAPEX, while grid-only is cheapest at low prices and steepest as they rise. "
    "The crossover moves with the **Renewable CAPEX** slider — which is why that "
    "slider now feeds this chart."
)
