"""
Home page — system overview, process flow diagram, and live KPI cards.
Run with:
    streamlit run app/Home.py
from the repo root.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import plotly.graph_objects as go

from app.utils.model_runner import run_model
from app.utils.theme import inject_theme, PROCESS_FLOW_HTML
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_select, HEATING_MODE_LABELS)
from app.utils.energy_flow import energy_flow_figure
from app.utils.defaults import DEFAULTS as _D

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Green Steel TEA — Methane Pyrolysis + DRI/EAF",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_theme()

# ── Header ───────────────────────────────────────────────────────────────────
st.markdown(
    '<span class="tea-eyebrow">Techno-Economic Analysis · Methane Pyrolysis</span>',
    unsafe_allow_html=True,
)
st.title("Turquoise Hydrogen & Green Steel")
st.markdown(
    "This techno-economic model explores the economics of producing **hydrogen** via methane pyrolysis aka **turquoise hydrogen** "
    "and integrating it into a Green Steel production route. \n"
    "\n"


    "\n"
    
    "**Why Turquoise Hydrogen (Methane Pyrolysis)?**\n"
    "\n"
    "Hydrogen is critical to a multitude of exisiting products (i.e ammonia for fertiliser) and processes (i.e chemical refinement). We use ~100 MTPA of H₂ and the demand for it is only increasing. The big challenge is, that, as it stands today H₂ is mostly produced (~95%) via a process called 'Steam-Methane Reforming'(SMR). SMR uses steam to split methane and in the process generates CO₂, a lot of it.  \n"
    "What makes Turquoise Hydrogen interesting is that it sits at the intersection between two current net-zero H₂ production methods.\n" 
    "\n - **'Blue' hydrogen (SMR + CCS)** is a process that produces H₂ using conventonal SMR while relying on capturing and storing gasous CO₂ emissions. \n"
    "\n - **'Green' hydrogen** - Utilises electrolysis, that is, splitting water using renewable electricity. \n"
    "\n"
    
    "The distinct benefit of Tuquoise Hydrogen is that it combines the best of both methods — it can leverage existing natural gas infrastructure and feedstock, while eliminating direct CO₂ emissions by producing solid carbon instead of CO₂.\n" 
    "\nIt also requires much less energy than other hydrogen production methods. For example Green H₂ currently requires 55/kWh/kg of H₂ whereas Turquoise H₂ requires only 9-10/kWh/kg  *(up to 5x less)*. \n"

    "Balancing the economics, technical feasibility and scale-up risk of different decarbonisation pathways is critical to achieving net-zero by 2050.  \n"
    "\n"
    "This particular model, simulates what is called 'catalytic methane pyrolysis'. This is, due to the fact that it uses an iron-ore catalyst the process can operate at a lower temperature and it also yieds solid graphite as the co-product. " 
    "However, not all methane pyrolysis processes produce graphite. Other methods using different techniques such as plasma torches, microwaves, extreme heat may render different forms of carbon, most commonly, 'carbon black' which is used in tyres and printing inks. "
    "Interestingly, due to the volume of graphite produced, additional markets may benefit. " 
    "These may include Thermal Energy Storage (TES), concrete and asphalt and entirely new uses yet to be unlocked.\n"
    "This model utilises data from work completed by the Hazer Group in Australia and the Antorra TES product.\n"
    "\n"
    "Hazer utilises a patented iron-ore catalyst and has demonstrated the process at pilot scale. Antora are a US-based company that utilises graphite blocks as their heat storage medium and uses TPV for electricty generation. \n"
    "\n"

    "**Turquoise hydrogen**\n"
    "\n(CH₄ → C + 2H₂) — releasing hydrogen with **no direct CO₂** and generating solid graphite\n"
    "\nThe process is endothermic and requires a source of heat, which in this model is provided by a combination of behind-the-meter renewables and thermal energy storage. "
    "The ability to integrate renewable energy into the process is a key advantage of methane pyrolysis, and allows for significant reductions in Scope 2 emissions. "
    "Additionally, although the model assumes Natural Gas as the feedstock, methane pyrolysis can also be serviced by biogas or renewable natural gas, which could further reduce the carbon intensity of the process and potentially generate negative emissions if the biogas is sourced from waste materials.  \n"
    "\n"

    "\nThe journey to decarbonisation is ever unfolding, and I hope this model highlights how as one avenue is developed, additional and complementary opportunities may arise.\n "
    "\n"


    "**Integrated system:**\n " \
    "\nMethane Pyrolysis (iron-ore catalyst) → H₂ DRI shaft furnace → EAF liquid steel, with solid-graphite Thermal Energy Storage and behind-the-meter renewables.  \n")
st.markdown(PROCESS_FLOW_HTML, unsafe_allow_html=True)
st.markdown(
    "\nUse the sidebar to navigate each process step, or open **Scenario Explorer** for full parameter control.\n"
    "\n"

     "***Disclaimer:** This exercise is for demonstration only and is not an endorsement of any particular technology or company. The model is built on publicly available data and reasonable assumptions, but has not been independently verified.*  \n"
)

# ── Process flow strip ────────────────────────────────────────────────────────

# ── Sidebar controls ─────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Base-Case Settings")
    inc_cc = st.toggle(
        "Include carbon credits", value=False,
        help="Safeguard Mechanism credits (SMCs): Scope 1 below the default steel baseline (primary iron 2.08 + ferrous feed 0.098 t CO₂e/t), declining to zero by 2050, levelised over the project life. Off = no policy revenue.",
    )
    cc_price = st.slider(
        "Safeguard credit price (A$/t CO₂e)", 0, 200, int(_D.carbon_credit_usd_per_t), 1,
        disabled=not inc_cc,
    )
    st.divider()
    st.subheader("Reactor type")
    if "mp_reactor_type" not in st.session_state:
        st.session_state["mp_reactor_type"] = "CC-MPR"
    _rtype_sel = st.radio(
        "MP reactor configuration",
        options=["CC-MPR", "FBR"],
        index=0 if st.session_state["mp_reactor_type"] == "CC-MPR" else 1,
        horizontal=True,
        help=(
            "**CC-MPR** — Counter-Current Multi-Pressure Reactor. "
            "Three stages at rising pressure; 85–86 % single-pass CH₄ conversion.\n\n"
            "**FBR** — Fluidized Bed Reactor (single-stage, 1 bar baseline). "
            "~70 % single-pass conversion; more catalyst makeup per kg H₂."
        ),
    )
    st.session_state["mp_reactor_type"] = _rtype_sel
    if "mp_heating_mode" not in st.session_state:
        st.session_state["mp_heating_mode"] = "induction"
    _heat_modes = list(HEATING_MODE_LABELS)
    st.session_state["mp_heating_mode"] = st.radio(
        "How the reactor is heated",
        options=_heat_modes,
        index=_heat_modes.index(st.session_state["mp_heating_mode"]),
        format_func=HEATING_MODE_LABELS.get,
        help=(
            "**Induction (Hazer)** — the fluidised bed is heated by induction "
            "through its conductive carbon (Hazer patent WO 2024/119237). The "
            "reaction heat is an electrical load, so thermal storage serves "
            "only the DRI heat duty.\n\n"
            "**Heated solids (TES-fed)** — a circulating inert solid is reheated "
            "outside the reactor and returned (Pathak & McFarland 2024). Stored "
            "heat can reheat it, so thermal storage serves the reaction heat "
            "too. Not Hazer's design; the solids loop carries no separate CAPEX."
        ),
    )
    st.divider()
    st.subheader("Plant scale")
    steel_tpy = steel_scale_slider()
    st.divider()
    st.subheader("Iron ore feedstock")
    ore_type = iron_ore_type_select()
    st.divider()
    st.subheader("Key Inputs")
    ng_price = st.slider(
        "Natural gas price ($/GJ)", 2.0, 20.0, float(_D.ng_price_usd_per_gj), 0.5,
        help="Wellhead / city-gate price of methane feedstock. "
             "The largest single LCOH cost driver.",
    )
    elec_price = st.slider(
        "Electricity price ($/MWh)", 20, 200, 80, 5,
        help="Grid rate for the non-renewable share of electricity. "
             "Combined with renewable fraction, this sets the blended electricity cost.",
    )
    re_frac = st.slider(
        "Renewable fraction (%)", 0, 100, 80, 5,
        help="Share of electricity from zero-marginal-cost renewables. "
             "Higher → lower MP electricity OPEX and lower Scope-2 emissions.",
    ) / 100
    re_capex = st.slider(
        "Renewable CAPEX ($/W)", 0.8, 3.0, float(_D.capex_renewable_usd_m_per_mw), 0.1,
        help="Blended solar+wind installed cost. Drives the levelised RE cost "
             "component of MP electricity.",
    )
    fe_cat_price = st.slider(
        "Catalyst iron ore ($/kg)", 0.05, 1.00, 0.20, 0.05,
        help="Price of the low-grade iron-ore catalyst consumed in the methane "
             "pyrolysis reactor (~$200/t = $0.20/kg commercial baseline). "
             "Distinct from the DRI feed ore price.",
    )

# ── Load base-case model ─────────────────────────────────────────────────────
with st.spinner("Loading base-case model…"):
    r = run_model(
        steel_tpy=steel_tpy,
        ore_type=ore_type,
        include_carbon_credit=inc_cc,
        carbon_credit_usd_per_t=cc_price,
        mp_reactor_type=_rtype_sel,
        ng_price_usd_per_gj=ng_price,
        electricity_price_usd_per_mwh=elec_price,
        renewable_fraction=re_frac,
        capex_renewable_usd_m_per_mw=re_capex,
        mp_catalyst_fe_ore_usd_per_kg=fe_cat_price,
    )

e  = r["economics"]
mf = r["mass_flows"]
ef = r["energy_flows"]
em = r["emissions"]
gp = r["green_premium"]
gr = r["graphite_revenue"]

# ── LCOH build-up (same logic as the Methane Pyrolysis page so KPIs agree) ──
_cfg_r = r["config"]
_d, _n = _cfg_r["discount_rate"], _cfg_r["project_life_years"]
crf = _d * (1 + _d) ** _n / ((1 + _d) ** _n - 1) if _d > 0 else 1.0 / _n
h2_kg_yr = mf["h2_production_kg_per_h"] * _cfg_r.get("operating_hours", 8000)
_mp_capex = e.get("capex_mp_reactor_all_in_usd_m", e["capex_mp_reactor_usd_m"]) * 1e6 * crf / h2_kg_yr
_mp_ng    = e["ng_cost_usd_m_yr"] * 1e6 / h2_kg_yr
_mp_om    = e["fixed_om_mp_reactor_usd_m_yr"] * 1e6 / h2_kg_yr
_mp_cat   = e.get("catalyst_cost_usd_m_yr", 0.0) * 1e6 / h2_kg_yr
_mp_elec  = e.get("mp_elec_cost_usd_m_yr",  0.0) * 1e6 / h2_kg_yr
_g_credit = gr["total_usd_m_yr"] * 1e6 / h2_kg_yr     # blended price
_cc_per_kg = e.get("h2_carbon_credit_per_kg", 0.0)  # H₂-provider share only (avoided vs SMR, scaled by RE fraction)
lcoh_no_credit = _mp_capex + _mp_ng + _mp_om + _mp_cat + _mp_elec
lcoh_blended   = max(0.0, lcoh_no_credit - _g_credit)
lcoh_after_all = max(0.0, lcoh_blended  - _cc_per_kg)

# ── KPI cards ────────────────────────────────────────────────────────────────
st.subheader("Base-Case Key Performance Indicators")

st.markdown(
    f"The base case assumes a **{steel_tpy/1000:,.0f} kt/yr** steel plant, \\${_D.ng_price_usd_per_gj:.1f}/GJ natural gas "
    "(large-industrial long-term contract, east coast), 80% renewable "
    f"electricity with a blended cost of \\$80/MWh and renewable CAPEX of \\${_D.capex_renewable_usd_m_per_mw:.1f}M/MW "
    "(CSIRO GenCost solar + wind blend). "
    "Adjust the sliders in the sidebar to see how the KPIs change with different assumptions — "
    "**plant scale now drives unit CAPEX** via a 0.65 power law on process plant.\n"
)

row1 = st.columns(3)

row1[0].metric("LCOP Steel",        f"${e['LCOP_steel_usd_per_t']:.0f}/t",
          help=(
              "Levelised cost of production per tonne liquid steel. "
              "Uses **blended graphite revenue** (battery + TES + EAF + commodity). "
              "The row below shows LCOP (integrated) which uses commodity graphite only — "
              "the conservative single-owner benchmark used for BF-BOF comparisons."
          ),height='stretch')
row1[1].metric("Green Premium",     f"+${gp['green_premium_usd_per_t']:.0f}/t",
          f"{gp['green_premium_pct']:.1f}% vs BF-BOF",
          help="Cost premium vs conventional blast-furnace basic-oxygen furnace ($450/t). "
               "Computed from LCOP (integrated) — conservative graphite credit.",height='stretch')
row1[2].metric("H₂ Production",     f"{mf['h2_production_kg_per_h']*8000/1e6:.1f} kt/yr",
          help="Hydrogen produced via methane pyrolysis (iron-ore catalyst)",height='stretch')

row2 = st.columns(3)
row2[0].metric("Graphite Output",   f"{mf['graphite_total_tpy']/1e3:.1f} kt/yr",
          help="Solid graphite co-product from methane pyrolysis",height='stretch')
row2[1].metric("CO₂ Reduction",     f"{em['emission_reduction_tpy']/1e3:.0f} kt/yr",
          f"{em.get('cradle_to_gate_kg_co2_per_t_steel', 0):.0f} vs "
          f"{em['bfbof_baseline_emissions_tpy'] * 1000 / r['config']['steel_tpy']:,.0f} kg CO₂/t BF-BOF",
          help="Scope 1+2 emissions vs BF-BOF baseline",height='stretch')
row2[2].metric("Total CAPEX",       f"${e['total_capex_usd_m']:.0f}M",
          help="Total capital expenditure across all plant components",height='stretch')

st.divider()
st.markdown(
    "#### Integrated Economics, TES Power & Carbon Emissions\n"
    "<small>**LCOH** = cost of producing 1 kg H₂ at the pyrolysis plant. "
    "**LCOP (integrated)** = steel cost when a single owner runs the whole chain "
    "(H₂ is an internal transfer, not bought at market). "
    "LCOP (integrated) uses commodity graphite credit only — the conservative BF-BOF comparison benchmark. "
    "LCOP Steel above uses the full blended graphite market.</small>",
    unsafe_allow_html=True,
)
row3=st.columns(4 if inc_cc else 3)

row3[0].metric("LCOP (integrated)", f"${e.get('lcop_integrated_usd_per_t', 0):.0f}/t",
                help="Levelised cost of production — single owner, commodity graphite credit only",height='stretch')
row3[1].metric("LCOH (graphite credit)", f"${lcoh_blended:.2f}/kg",
                f"−${_g_credit:.2f} graphite credit",
                help=(
                    f"Levelised cost of H₂ after blended graphite revenue (TES + EAF C + battery + commodity). "
                    f"Inputs: NG ${ng_price}/GJ · electricity ${elec_price}/MWh · "
                    f"{int(re_frac*100)}% renewable · RE CAPEX ${re_capex}/W. "
                    "Matches the Methane Pyrolysis page waterfall."
                ),height='stretch')
row3[2].metric("Scope-1 CO₂",      f"{em.get('scope1_co2_kg_per_t_steel', 0):.1f} kg/t",
                "EAF carbon oxidation (50%)",
                help="Direct process CO₂ from EAF carbon injection",height='stretch')
if inc_cc:
    row3[3].metric("LCOH (after carbon)", f"${lcoh_after_all:.2f}/kg",
                    f"−${_cc_per_kg:.2f} CO₂ credit @ ${cc_price}/t",
                    help=f"LCOH after blended graphite revenue plus avoided-CO₂ credit "
                         f"at ${cc_price}/t CO₂. Matches the Methane Pyrolysis page column 8.",height='stretch')


_row4 = st.columns(3)
_row4[0].metric("TES Thermal Power", f"{ef.get('tes_thermal_power_mw', 0):.1f} MWₜₕ",
                help="Peak thermal discharge — sized to process heat duty (Hazer + DRI preheat)",height='stretch')
_row4[1].metric("TES Elec Power",    f"{ef.get('tes_elec_power_mw', 0):.1f} MW",
                "via TPV (η≈35%)",
                help="Electrical discharge via thermophotovoltaic conversion",height='stretch')
_row4[2].metric("TES Capacity",      f"{ef.get('tes_capacity_mwh_th', 0):.0f} MWhₜₕ",
                f"{ef.get('tes_discharge_hours', 0):.1f}h at rated power",height='stretch')

st.divider()

# ── Process flow diagrams ─────────────────────────────────────────────────────
st.subheader("Integrated System Process Flow")

ga  = r["graphite_allocation"]
h2_t = mf["h2_for_dri_tpy"]

tab_mat, tab_en = st.tabs(["Materials Flow (kt/yr)", "Energy Flow (GWh/yr)"])

# ── Materials Sankey ──────────────────────────────────────────────────────────
with tab_mat:
    # Nodes — left-to-right: inputs → pyrolysis → intermediates → DRI → EAF → outputs
    #  0  Natural Gas
    #  1  Iron Ore (DR-grade, DRI feed)
    #  2  Methane Pyrolysis
    #  3  H₂ (to DRI)
    #  4  Graphite (co-product)
    #  5  DRI Shaft Furnace
    #  6  Electric Arc Furnace
    #  7  Graphite → TES
    #  8  Graphite → Battery
    #  9  Graphite → Commodity
    # 10  Graphite → EAF Carbon
    # 11  Liquid Steel
    # 12  DRI Off-gas (H₂O steam)  — closes the DR shaft mass balance
    # 13  EAF Slag (gangue + oxidation losses — leaves via the EAF, not the DRI)
    # 14  Iron-ore Catalyst (Hazer makeup — consumed with graphite product)
    mat_nodes = [
        "Natural Gas",
        "Iron Ore (DR-grade)",
        "Methane Pyrolysis\n(Iron-ore Catalyst)",
        "H₂",
        "Graphite\n(co-product)",
        "DRI Shaft Furnace",
        "Electric Arc\nFurnace",
        "Graphite → TES",
        "Graphite → Battery",
        "Graphite → Commodity",
        "Graphite → EAF Carbon",
        "Liquid Steel",
        "DRI Off-gas\n(H₂O steam)",
        "EAF Slag\n(gangue + losses)",
        "Iron-ore Catalyst\n(Hazer makeup)",
    ]
    # x/y in [0.001, 0.999] — controls left-to-right column and vertical position
    mat_x = [0.01, 0.01, 0.22, 0.3, 0.3, 0.65, 0.84, 0.99, 0.99, 0.99, 0.84, 0.99, 0.84, 0.99, 0.01]
    mat_y = [0.02, 0.60, 0.08, 0.125, 0.01, 0.65, 0.45, 0.01, 0.04, 0.1, 0.25, 0.50, 0.88, 0.78, 0.20]
    mat_colors = [
        "#E67E22",  # natural gas
        "#6E2C00",  # iron ore (DRI)
        "#8E44AD",  # pyrolysis
        "#2980B9",  # H2
        "#27AE60",  # graphite
        "#1A5276",  # DRI
        "#117A65",  # EAF
        "#884EA0",  # graphite → TES
        "#1E8449",  # graphite → battery
        "#145A32",  # graphite → commodity
        "#196F3D",  # graphite → EAF C
        "#1ABC9C",  # liquid steel
        "#5DADE2",  # DRI off-gas (H₂O)
        "#AAB7B8",  # gangue / slag
        "#A04000",  # iron-ore catalyst (Hazer)
    ]

    eaf_c = ga["eaf_carbon_tpy"] / 1000
    # DRI off-gas: H₂O evolved in Fe₂O₃ + 3H₂ → 2Fe + 3H₂O (~445 kg/t DRI).
    # Shaft balance closes with just ore + H₂  →  DRI + H₂O:
    #   In : iron_ore (140 kt) + H₂ (6 kt)  = 146 kt
    #   Out: DRI     (102 kt) + H₂O (45 kt) = 147 kt   (~1% tolerance)
    # Gangue physically travels inside the DRI pellet and exits via the EAF as slag.
    h2o_dri_kt = mf.get("h2o_from_dri_tpy", 0.0) / 1000
    # EAF slag/losses — authoritative value from ElectricArcFurnace module
    # (gangue pass-through + metal oxidation losses ≈ 2% of DRI feed).
    eaf_slag_kt = max(mf.get("eaf_losses_tpy", 0.0) / 1000, 0.01)
    # Hazer iron-ore catalyst consumed (exits embedded in graphite product)
    catalyst_kt = max(mf.get("catalyst_makeup_tpy", 0.0) / 1000, 0.01)

    mat_src = [0,  2,  2,  1,  3,  4,  4,  4,  4,  5, 10,  6,  5,  6, 14]
    mat_tgt = [2,  3,  4,  5,  5,  7,  8,  9, 10,  6,  6, 11, 12, 13,  2]
    mat_val = [
        mf["ch4_feed_tpy"] / 1000,                        # gas → pyrolysis
        h2_t / 1000,                                       # pyrolysis → H₂
        (mf["graphite_total_tpy"] + mf.get("catalyst_makeup_tpy", 0)) / 1000,
        # ↑ graphite output includes embedded catalyst (closes pyrolysis node balance)
        mf["iron_ore_tpy"] / 1000,                        # iron ore → DRI
        h2_t / 1000,                                       # H₂ → DRI
        ga["tes_tpy"] / 1000,                              # graphite → TES
        ga["battery_tpy"] / 1000,                          # graphite → battery
        ga["commodity_tpy"] / 1000,                        # graphite → commodity
        eaf_c,                                             # graphite → EAF carbon node
        mf["dri_tpy"] / 1000,                             # DRI pellets → EAF (gangue carried inside)
        eaf_c,                                             # EAF carbon → EAF
        mf["steel_tpy"] / 1000,                           # EAF → liquid steel
        max(h2o_dri_kt, 0.01),                            # DRI → H₂O off-gas (closes shaft balance)
        eaf_slag_kt,                                       # EAF → Slag (gangue + oxidation losses)
        catalyst_kt,                                       # iron-ore catalyst → pyrolysis
    ]

    fig_mat = go.Figure(go.Sankey(
        arrangement="fixed",
        node=dict(
            pad=30,           # Increased padding to prevent vertical overlap
            thickness=15,
            line=dict(color="white", width=0.5),
            label=mat_nodes,
            color=mat_colors,
            x=mat_x,
            y=mat_y,
            hovertemplate='%{label}<extra></extra>'
        ),
        link=dict(
            source=mat_src,
            target=mat_tgt,
            value=mat_val,
            color="rgba(200,200,200,0.15)",
            # FIX A: Custom hover for links
            hovertemplate='Source: %{source.label}<br />' +
                        'Target: %{target.label}<br />' +
                        'Value: %{value:.1f} kt/yr<extra></extra>'
        ),

        textfont=dict(
                family="Arial",
                size=11,
                color="black",
                shadow=""
        ),
    ))
    fig_mat.update_layout(
        title_text="Material Flows — Methane Pyrolysis → DRI → EAF  |  kt/yr",
        font_size=12,
        height=480,
        margin=dict(l=10, r=10, t=48, b=10),
        paper_bgcolor="#ffffff",
    )
    st.plotly_chart(fig_mat, width="stretch")
    st.caption(
        "All flows in kt/yr (kilotonnes per year). "
        f"Iron ore (~{mf['iron_ore_tpy']/1e3:,.0f} kt) dominates the input width; liquid steel "
        f"({mf['steel_tpy']/1e3:,.0f} kt) is the primary solid product. "
        f"**Iron-ore catalyst** (~{catalyst_kt:.1f} kt/yr) enters the Methane Pyrolysis node as the Hazer catalyst "
        "and exits embedded in the graphite product — it is consumed, not regenerated (ΔC_max = 5 g_C/g_Fe). "
        "Graphite co-product (~18 kt) is allocated across TES storage medium, battery-grade, commodity, "
        "and EAF carbon injection. **DRI shaft-furnace balance:** ore (140) + H₂ (6) → DRI (102, gangue "
        "carried inside the pellet) + H₂O (45). **EAF balance:** DRI (102) + carbon (2.5) → Steel (100) "
        "+ CO₂ (4.6) + Slag (2, gangue + oxidation losses)."
    )

# ── Energy flow diagram ───────────────────────────────────────────────────────
# Renders `result['energy_balance']` via app/utils/energy_flow.py. All physics
# lives in enhanced_analysis.build_energy_balance and is pinned by
# tests/test_energy/test_energy_balance.py. Do NOT reintroduce flow arithmetic
# here: the original version did, and its inline 50%-of-renewable charging cap
# silently misreported the DRI heat duty by 3x.
#
# Deliberately not a Sankey. The system's defining feature is a cycle (waste heat
# recovered from DRI/EAF and returned to process preheat); a Sankey is a DAG and
# has to cut that loop and redraw it as a phantom source.
with tab_en:
    eb = r.get("energy_balance")

    if not eb or not eb.get("links"):
        st.info("Energy balance unavailable for this configuration.")
    else:
        # MUST be components.html, not st.html: Streamlit sanitises st.html with
        # DOMPurify under `USE_PROFILES: {html: true}`, and with the SVG profile
        # absent the entire <svg> subtree is dropped silently — the chart renders
        # as nothing. components.html writes an iframe srcdoc, which is untouched.
        _fig = energy_flow_figure(eb)
        components.html(_fig.document, height=_fig.height, scrolling=False)

        _GWH = 1e3
        _suppl_gwh = eb["supplementary_heat_mwh_yr"] / _GWH
        _feed_gwh = eb["feedstock_ch4_mwh_yr"] / _GWH
        _hr_saving = r.get("pinch", {}).get("heat_recovery_savings_usd_yr", 0) / 1e6

        st.caption(
            "**Scope is delivered energy** — feedstock CH\u2084 "
            f"({_feed_gwh:,.0f} GWh/yr HHV) is excluded because it is a chemical input to "
            "pyrolysis, and at ~5\u00d7 the whole delivered-energy system it would compress every "
            "other flow to invisibility.  **The amber loop is the heat-recovery circuit** "
            "\u2014 DRI top-gas and EAF off-gas captured and returned to process preheat "
            + f"(\\${_hr_saving:.1f}" + "M/yr saving), only possible with co-located process "
            "streams.  Supply is routed to the process hub rather than to individual units "
            "because the model resolves **supply mix and demand mix, not which source serves "
            "which unit** \u2014 every value shown traces to a model output."
        )

        _share = 100 * eb["supplementary_heat_mwh_yr"] / max(eb["gross_heat_demand_mwh_yr"], 1)
        if _suppl_gwh > 0.05 and eb.get("process_heat_electrified"):
            st.caption(
                f"**Electric process heating ({_suppl_gwh:,.0f} GWh/yr, {_share:.0f}% of process "
                "heat demand)** is the duty that neither TES nor waste-heat recovery covers \u2014 TES "
                "is sized as a bridging buffer (`tes_storage_hours` \u00d7 `renewable_fraction`), not "
                "to carry annual heat load. "
                + (
                    "The reactor's reaction heat is drawn by **induction** (Hazer's design), which "
                    "stored heat cannot serve, so TES covers only the DRI duty and the rest of the "
                    "DRI duty is direct electric resistive heating. "
                    if r["energy_flows"].get("mp_heating_mode") == "induction"
                    else "It is modelled as direct electric resistive heating. "
                )
                + "The load sits inside `total_elec_demand`, splits renewable/grid on the "
                "sidebar slider, sizes into the renewable build, and carries Scope-2 emissions.\n\n"
                "Charging the store is also part of `total_elec_demand`, but it is carried "
                "entirely by renewables — a thermal battery absorbs surplus that would "
                "otherwise be curtailed — so it adds no grid purchase and no Scope-2. High-grade "
                "surplus heat above 1,020 °C charges it directly and displaces that electricity."
            )
        elif _suppl_gwh > 0.05:
            st.warning(
                f"**Supplementary process heat ({_suppl_gwh:,.0f} GWh/yr, {_share:.0f}% of "
                "process heat demand)** is **not attributed to a fuel or meter and is "
                "uncosted** \u2014 absent from `total_elec_demand_mwh_yr` and from the NG bill, so "
                "LCOH and LCOP do not pay for it. Set "
                "`IntegratedSystemConfig.electrify_process_heat=True` to cost it as electric "
                "resistive heating."
            )

        # Node balance — the accessible equivalent of the diagram, and the relief
        # the palette's sub-3:1 contrast slots oblige.
        with st.expander("Node balance"):
            _lbl = {n["id"]: n["label"] for n in eb["nodes"]}
            _nid = {n["index"]: n["id"] for n in eb["nodes"]}

            st.markdown("**Node closure** — internal nodes must pass through everything they receive.")
            _in, _out = {}, {}
            for _lk in eb["links"]:
                _out[_nid[_lk["source"]]] = _out.get(_nid[_lk["source"]], 0.0) + _lk["value_mwh_yr"]
                _in[_nid[_lk["target"]]] = _in.get(_nid[_lk["target"]], 0.0) + _lk["value_mwh_yr"]
            st.dataframe(
                pd.DataFrame([
                    {
                        "Node": _lbl[n["id"]],
                        "Role": n["kind"],
                        "In (GWh/yr)": round(_in.get(n["id"], 0.0) / _GWH, 1),
                        "Out (GWh/yr)": round(_out.get(n["id"], 0.0) / _GWH, 1),
                        "Balance": (
                            f"{(_in.get(n['id'], 0.0) - _out.get(n['id'], 0.0)) / _GWH:+,.1f}"
                            if n["kind"] in ("storage", "recycle") else "terminal"
                        ),
                    }
                    for n in sorted(eb["nodes"], key=lambda n: n["index"])
                    if _in.get(n["id"], 0.0) or _out.get(n["id"], 0.0)
                ]),
                width="stretch", hide_index=True,
            )

            st.markdown("**Every flow on the diagram**")
            st.dataframe(
                pd.DataFrame([
                    {
                        "From": _lbl[_nid[lk["source"]]],
                        "To": _lbl[_nid[lk["target"]]],
                        "GWh/yr": round(lk["value_mwh_yr"] / _GWH, 1),
                        "Stream": lk["label"],
                    }
                    for lk in sorted(eb["links"], key=lambda l: -l["value_mwh_yr"])
                ]),
                width="stretch", hide_index=True,
            )

            for _note in eb.get("notes", []):
                st.caption(f"· {_note}")

        st.info(
            "Every value on the diagram traces to a model output — open **Node balance** "
            "above for the per-node closure check and the full flow list."
        )

st.divider()

# ── Cost summary table ────────────────────────────────────────────────────────
_steel_kt = r["mass_flows"]["steel_tpy"] / 1_000
st.subheader(f"Cost & Revenue Summary  ({_steel_kt:.0f} kt/yr steel, NG ${ng_price}/GJ, {int(re_frac*100)}% renewable)")

col_a, col_b = st.columns(2)

with col_a:
    st.markdown("**CAPEX (AUD millions)**")
    capex_data = {
        "Methane Pyrolysis Plant": e["capex_mp_reactor_usd_m"],
        "DRI Shaft Furnace":       e["capex_dri_usd_m"],
        "Electric Arc Furnace":    e["capex_eaf_usd_m"],
        "Renewable + TES":         e["capex_renewable_usd_m"] + e["capex_tes_usd_m"],
        "**Total CAPEX**":         e["total_capex_usd_m"],
    }
    for label, val in capex_data.items():
        cols = st.columns([3, 1])
        cols[0].markdown(label)
        cols[1].markdown(f"**${val:.0f}M**")

with col_b:
    st.markdown("**Annual OPEX & Revenue (AUD millions/yr)**")
    cc_label = (f"Carbon Credits  (@ ${cc_price}/t CO₂)" if inc_cc
                else "Carbon Credits  (toggle off)")
    opex_data = {
        "Natural Gas (feed)":                -e["ng_cost_usd_m_yr"],
        "Iron Ore (DR-grade, DRI feed)":     -e["iron_ore_cost_usd_m_yr"],
        "Iron-ore Catalyst":  -e.get("catalyst_cost_usd_m_yr", 0.0),
        "Electricity (grid top-up)":         -e["elec_cost_usd_m_yr"],
        f"Fixed O&M (blended {r['config'].get('fixed_om_fraction', 0.02) * 100:.1f}% CAPEX)": -e["fixed_om_usd_m_yr"],
        "EAF carbon (own graphite)":         -e["eaf_carbon_cost_usd_m_yr"],
        "DRI & EAF consumables":             -e["steel_consumables_usd_m_yr"],
        "Labour (steel plant)":              -e["labour_usd_m_yr"],
        "Graphite Revenue":                  +e["graphite_revenue_usd_m_yr"],
        cc_label:                            +e["carbon_credit_revenue_usd_m_yr"],
        "Steel Revenue":                     +e["steel_revenue_usd_m_yr"],
        "**EBITDA**":                        +e["ebitda_usd_m_yr"],
    }
    for label, val in opex_data.items():
        cols = st.columns([3, 1])
        cols[0].markdown(label)
        if val > 0:    colour = "green"
        elif val < 0:  colour = "red"
        else:          colour = "#888"
        cols[1].markdown(f"<span style='color:{colour}'>**${val:+.1f}M**</span>",
                         unsafe_allow_html=True)
    st.caption("LCOP = (Total cost − graphite − carbon credits) ÷ steel output "
               f"= ${e['net_cost_usd_m_yr']:.0f}M ÷ {r['mass_flows']['steel_tpy']/1e3:.0f} kt"
               f" = **${e['LCOP_steel_usd_per_t']:.0f}/t**")

st.divider()

# ── Global Sensitivity Analysis (Sobol) ──────────────────────────────────────
st.subheader("System-Level Sensitivity — Sobol Variance Decomposition")
st.markdown("""
This analysis covers the **full integrated system** (10 parameters, LCOP / LCOH / NPV / IRR).
For focused, purpose-built analyses that follow the cost chain:

| Page | Analysis | Question answered |
|------|----------|-------------------|
| **Methane Pyrolysis** (page 1) | LCOH Sobol — 8 parameters | What drives hydrogen production cost? |
| **Integrated TEA** (page 6)    | LCOP Sobol — 9 parameters | Given a H₂ price, what drives green steel cost? |

| Sobol index | Meaning |
|-------------|---------|
| **S₁** first-order | Fraction of variance explained by this parameter alone |
| **Sₜ** total-order | Includes all interaction effects with other parameters |

> For full parameter control and tornado charts, see **Scenario Explorer** (page 7).
""")

_sobol_c1, _sobol_c2, _sobol_c3 = st.columns([2, 1, 1])
with _sobol_c1:
    _sobol_N = st.select_slider(
        "Sobol base sample N  (model runs = N × 12)",
        options=[64, 128, 256, 512], value=128,
        help="128 → 1,536 runs ≈ 1–2 s   |   256 → 3,072 runs ≈ 3–5 s  (D=10, N×12)",
    )
with _sobol_c2:
    _run_sobol_btn = st.button("▶ Run Sobol Analysis", type="primary")
with _sobol_c3:
    _sobol_metric = st.selectbox(
        "Output metric",
        ["LCOP ($/t steel)", "LCOH ($/kg H₂)", "NPV ($M)", "IRR (%)"],
        key="home_sobol_metric",
    )

if "home_sobol_result" not in st.session_state:
    st.session_state["home_sobol_result"] = None

if _run_sobol_btn:
    from methane_catalytic_pyrolysis_model.analysis.sensitivity import run_sobol
    _n_runs = _sobol_N * 12
    with st.spinner(f"Running {_n_runs:,} Sobol evaluations…"):
        st.session_state["home_sobol_result"] = run_sobol(N=_sobol_N, steel_tpy=steel_tpy)
    st.success(
        f"Done — {st.session_state['home_sobol_result']['n_samples']:,} samples, "
        f"{st.session_state['home_sobol_result']['n_failed']} failed."
    )

_sobol_res = st.session_state.get("home_sobol_result")
if _sobol_res is not None:
    _all_idx  = _sobol_res["indices"]
    _plabels  = _sobol_res["param_labels"]
    _pnames   = _sobol_res["problem"]["names"]
    _hlabels  = [_plabels[n] for n in _pnames]

    if _sobol_metric in _all_idx:
        _si = _all_idx[_sobol_metric]
        _order = sorted(range(len(_si["ST"])), key=lambda i: max(0, _si["ST"][i]), reverse=True)
        _sl   = [_hlabels[i] for i in _order]
        _s1v  = [max(0.0, _si["S1"][i]) for i in _order]
        _stv  = [max(0.0, _si["ST"][i]) for i in _order]
        _s1c  = [_si["S1_conf"][i] for i in _order]
        _stc  = [_si["ST_conf"][i] for i in _order]

        _fig_s = go.Figure()
        _fig_s.add_trace(go.Bar(
            name="Sₜ  total-order", x=_stv, y=_sl, orientation="h",
            marker_color="#C0392B", opacity=0.55,
            error_x=dict(type="data", array=_stc, visible=True,
                         color="#922B21", thickness=1.5),
        ))
        _fig_s.add_trace(go.Bar(
            name="S₁  first-order", x=_s1v, y=_sl, orientation="h",
            marker_color="#2471A3",
            error_x=dict(type="data", array=_s1c, visible=True,
                         color="#1A5276", thickness=1.5),
        ))
        from app.utils.model_runner import chart_layout
        _fig_s.update_layout(**chart_layout(
            title=f"Sobol Indices — {_sobol_metric}  ({_sobol_res['n_samples']:,} samples)",
            xaxis=dict(title="Sobol index (fraction of total variance)",
                       range=[0, 1.05], gridcolor="#EEEEEE", automargin=True),
            yaxis=dict(automargin=True, tickfont=dict(size=11)),
            barmode="overlay",
            height=400,
            margin=dict(t=70, b=40, l=210, r=40),
        ))
        st.plotly_chart(_fig_s, width="stretch")

        import pandas as pd
        _df_si = pd.DataFrame({
            "Parameter":          _sl,
            "S₁ (first-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(_s1v, _s1c)],
            "Sₜ (total-order)":  [f"{v:.3f} ± {c:.3f}" for v, c in zip(_stv, _stc)],
            "Interaction Sₜ−S₁": [f"{max(0, _stv[i] - _s1v[i]):.3f}" for i in range(len(_sl))],
        })
        with st.expander("Full index table"):
            st.dataframe(_df_si, width="stretch", hide_index=True)
    else:
        st.info(f"No Sobol indices for '{_sobol_metric}'. Re-run the analysis.")
else:
    st.info("Click **▶ Run Sobol Analysis** to identify which parameters drive the most "
            "variance across LCOP, LCOH, NPV, and IRR simultaneously.")

st.divider()
st.caption(
    "Model: Methane Pyrolysis (iron-ore catalyst) → H₂ DRI → EAF, "
    "with Antorra-style solid graphite TES and behind-the-meter solar/wind.  "
    "BF-BOF baseline: $450/t (large integrated mill, 1–3 Mt/yr, "
    "IEA (2020), Iron and Steel Technology Roadmap: Towards more sustainable steelmaking, OECD Publishing, Paris, https://doi.org/10.1787/3dcc2a1b-en."
)
