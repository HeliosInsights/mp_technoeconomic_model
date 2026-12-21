"""
Page 2 — Direct Reduction Iron (DRI) shaft furnace.
Shows: stoichiometry, mass balance, H₂ consumption, ore requirements.

Everything on this page reads from the model. It previously re-derived the
Fe₂O₃ stoichiometry in Python for the step-by-step panel and the Sankey, which
meant those two panels would have kept showing hematite numbers after the
feedstock selector was added — silently disagreeing with the KPIs above them.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import plotly.graph_objects as go

from app.utils.theme import inject_theme
from app.utils.model_runner import run_model, chart_layout
from app.utils.sidebar import (reactor_type_indicator, steel_scale_slider,
                               iron_ore_type_select)
from app.utils.defaults import DEFAULTS as _D
from methane_catalytic_pyrolysis_model.constants.process import (
    IRON_ORE_TYPES, max_fe_fraction,
)
from methane_catalytic_pyrolysis_model.constants.economic import (
    PRICE_BFBOF_STEEL_USD_PER_TONNE,
)

st.set_page_config(page_title="DRI Process", layout="wide")
inject_theme()
st.title("Direct Reduction Iron (DRI) — Hydrogen Shaft Furnace")

# DR-grade threshold. Direct reduction needs a high-Fe, low-gangue pellet:
# gangue is not removed in the shaft, it passes into the EAF and has to be
# fluxed and melted as slag. Below ~67% Fe the gangue load makes the route
# uneconomic, which is why BF-grade fines (62-65% Fe) are not DR feedstock.
DR_GRADE_MIN_FE = 0.67

# ── Sidebar controls ──────────────────────────────────────────────────────────
with st.sidebar:
    st.header("DRI Inputs")
    steel_tpy = steel_scale_slider()
    st.divider()
    ore_type = iron_ore_type_select()
    # Upper bound is the pure-oxide ceiling for the SELECTED ore — above it the
    # required oxide mass exceeds the ore mass and gangue goes negative. Hematite
    # tops out at 69.94% Fe, magnetite at 72.36%. The slider previously ran to 70%
    # regardless, which is impossible for hematite.
    _max_grade_pct = int(max_fe_fraction(ore_type) * 100)   # floor, stays legal
    ore_grade = st.slider(
        f"Ore Fe grade (%)  ·  max {max_fe_fraction(ore_type)*100:.1f}% for {IRON_ORE_TYPES[ore_type]['formula']}",
        62, _max_grade_pct, min(67, _max_grade_pct),
        help=(
            "Fe by mass in the feed. **DR-grade requires ≥67% Fe** with combined "
            "SiO₂+Al₂O₃ below ~2%.\n\n"
            "Below 67% is shown for sensitivity only — the model scales ore "
            "tonnage but does **not** charge the extra slag, flux and EAF energy "
            "that make low-grade feed unusable in practice, so it understates "
            "the penalty.\n\n"
            f"Upper bound is the **pure-{IRON_ORE_TYPES[ore_type]['formula']} ceiling "
            f"({max_fe_fraction(ore_type)*100:.2f}% Fe)** — above that the oxide mass "
            "would exceed the ore mass.\n\n"
            "Middleback Ranges magnetite concentrate reaches 68.5–69.1% Fe, which is "
            "comfortable for Fe₃O₄ but essentially impossible as hematite."
        ),
    ) / 100
    ore_price = st.slider("Iron ore price ($/t)", 80, 350, int(_D.iron_ore_usd_per_t / 5) * 5, 5)
    _rtype = reactor_type_indicator()

r   = run_model(steel_tpy=steel_tpy,
                ore_type=ore_type,
                ore_grade_fe=ore_grade,
                iron_ore_usd_per_t=ore_price,
                mp_reactor_type=_rtype)
mf  = r["mass_flows"]
ef  = r["energy_flows"]
e   = r["economics"]
cfg = r["config"]
perf = r.get("performance", {})

_ore = IRON_ORE_TYPES[ore_type]
_formula = cfg["ore_formula"]
_nFe, _nO = _ore["fe_per_formula"], _ore["o_per_formula"]

# Reaction string built from the selected chemistry, not hard-coded.
_rxn = (rf"\text{{{_formula}}} + {_nO}\,\text{{H}}_2 \rightarrow "
        rf"{_nFe}\,\text{{Fe}} + {_nO}\,\text{{H}}_2\text{{O}}")

st.markdown(f"""
Hydrogen reduces iron ore pellets in a shaft furnace at ~900–1,050 °C —
replacing coking coal with H₂ and producing water vapour instead of CO₂.

**Selected feedstock: {_ore['label']}**

$${_rxn}$$

One mol H₂ strips one mol of lattice oxygen, so the **O:Fe ratio of
{_formula} ({_nO/_nFe:.3f})** sets hydrogen demand.
Excess H₂ (λ = {1 + cfg.get('dri_h2_excess_fraction', 0.2):.1f}) is recycled within the shaft loop.
""")

if ore_grade < DR_GRADE_MIN_FE:
    st.warning(
        f"**{ore_grade*100:.0f}% Fe is below the ~{DR_GRADE_MIN_FE*100:.0f}% DR-grade "
        "threshold.** Direct reduction does not remove gangue — it passes into the "
        "EAF to be fluxed and melted. BF-grade fines (62–65% Fe) are not viable DR "
        "feedstock for that reason. The model increases ore tonnage but does **not** "
        "charge the additional slag volume, flux or EAF energy, so the cost shown "
        "here is optimistic below this line."
    )

# ── KPI row ──────────────────────────────────────────────────────────────────
_D = mf["dri_tpy"]
row1 = st.columns(4)
row1[0].metric("DRI produced",  f"{_D/1e3:,.1f} kt/yr")
row1[1].metric("Iron ore feed", f"{mf['iron_ore_tpy']/1e3:,.1f} kt/yr",
               f"{mf['iron_ore_tpy']/_D:.3f} t ore/t DRI")
row1[2].metric("H₂ fed to shaft", f"{mf['h2_for_dri_tpy']/1e3:,.2f} kt/yr",
               f"{mf['h2_kg_per_t_dri']:.1f} kg/t DRI",
               help="Includes the λ excess, which is recycled unreacted.")
row1[3].metric("Ore cost", f"${e['iron_ore_cost_usd_m_yr']:,.1f}M/yr",
               f"${e['iron_ore_cost_usd_m_yr']*1e6/mf['steel_tpy']:.0f}/t steel")

row2 = st.columns(4)
row2[0].metric("H₂ consumed (net)", f"{mf['h2_for_dri_net_tpy']/1e3:,.2f} kt/yr",
               f"{mf['h2_for_dri_net_tpy']/_D*1000:.1f} kg/t DRI",
               help=("Stoichiometric consumption — the hydrogen actually reduced to "
                     "water. The difference from the fed rate is recycled."))
row2[1].metric("H₂ recycled", f"{mf['h2_recycled_tpy']/1e3:,.2f} kt/yr",
               f"{mf['h2_recycled_tpy']/_D*1000:.1f} kg/t DRI",
               help="Unreacted H₂ returned to the shaft inlet after dewatering.")
row2[2].metric("DRI heat duty", f"{ef['dri_net_heat_kw']/1e3:,.1f} MW net")
row2[3].metric("Reaction heat", f"{ef.get('dri_reaction_heat_kw', 0)/1e3:.2f} MW",
               help=f"Endothermic duty of {_formula} reduction "
                    f"(ΔH = {_ore['delta_h_j_per_mol_oxide']/1e3:.1f} kJ/mol oxide)")

row3 = st.columns(4)
row3[0].metric("Metallization", f"{perf.get('dri_metallization', 0)*100:.1f} %",
               help="Fraction of Fe reduced to metal in the product")
row3[1].metric("Fe content", f"{perf.get('dri_fe_content', 0)*100:.1f} %",
               help="Fe mass fraction in the DRI product")
row3[2].metric("H₂O off-gas", f"{mf.get('h2o_from_dri_tpy', 0)/1e3:,.1f} kt/yr",
               f"{mf.get('h2o_kg_per_t_dri', 0):.0f} kg/t DRI",
               help="Closes the shaft-furnace mass balance")
_dri_T = ef.get('dri_reactor_temperature_C', 900)
row3[3].metric("Reactor temp", f"{_dri_T:.0f} °C",
               help=f"Shaft operating temperature. Valid range 700–1,000 °C — hot "
                    "enough for H₂ kinetics and the metallisation target, below "
                    "the point where the burden sinters.")

st.info(
    f"**Sizing note.** The pyrolysis plant is sized on the **fed** rate "
    f"({mf['h2_kg_per_t_dri']:.1f} kg/t DRI), not the net "
    f"({mf['h2_for_dri_net_tpy']/_D*1000:.1f} kg/t). Industrial shafts (MIDREX, "
    "Energiron) recycle unreacted H₂, so only the net figure has to be "
    "manufactured — sizing on the fed rate makes the H₂ plant, CH₄ feed **and** "
    "graphite output ~20% larger than a recycling plant needs. Conservative on "
    "cost, optimistic on graphite revenue. See `docs/CHANGES.md` 2026-08-05."
)

st.divider()

# ── Two-column: stoichiometry + mass balance chart ────────────────────────────
col_left, col_right = st.columns([1, 1])

with col_left:
    st.subheader("Step-by-Step Mass Balance")
    st.caption("Per hour, at the selected scale and feedstock. All values read "
               "from the model — nothing is re-derived here.")

    _h = cfg["operating_hours"]
    kg_h = lambda tpy: tpy * 1000 / _h

    steps = {
        "1. DRI rate":            f"{kg_h(_D):,.0f} kg/h",
        "2. Fe in DRI":           f"{kg_h(_D) * perf.get('dri_fe_content', 0.92):,.0f} kg/h"
                                  f"  ({perf.get('dri_fe_content', 0.92)*100:.0f}%)",
        f"3. {_formula} mass":    f"{kg_h(mf['dri_oxide_tpy']):,.0f} kg/h",
        "4. Ore feed":            f"{kg_h(mf['iron_ore_tpy']):,.0f} kg/h"
                                  f"  →  {mf['iron_ore_tpy']/_D:.3f} t/t DRI",
        "5. Gangue (ore − oxide)": f"{kg_h(mf['dri_gangue_tpy']):,.0f} kg/h"
                                  f"  ({mf['dri_gangue_tpy']/mf['iron_ore_tpy']*100:.1f}% of ore)",
        "6a. H₂ fed":             f"{kg_h(mf['h2_for_dri_tpy']):,.1f} kg/h"
                                  f"  ({mf['h2_kg_per_t_dri']:.1f} kg/t DRI)",
        "6b. H₂ recycled":        f"{kg_h(mf['h2_recycled_tpy']):,.1f} kg/h",
        "6c. H₂ consumed (net)":  f"{kg_h(mf['h2_for_dri_net_tpy']):,.1f} kg/h"
                                  f"  ({mf['h2_for_dri_net_tpy']/_D*1000:.1f} kg/t DRI)",
        "7. H₂O produced":        f"{kg_h(mf.get('h2o_from_dri_tpy', 0)):,.0f} kg/h",
    }
    for step, val in steps.items():
        c_s, c_v = st.columns([2, 2])
        c_s.markdown(f"**{step}**")
        c_v.markdown(val)

    st.caption(
        f"`ore = Fe / ore_grade` — ore_grade is the **Fe mass fraction**, not the "
        f"{_formula} fraction, so tonnes of ore per tonne of Fe does not depend on "
        "which oxide carries that iron."
    )

with col_right:
    st.subheader("Mass Balance Sankey — per tonne DRI")

    # Per-tonne-DRI basis, taken straight from the model's own totals so the
    # balance closes by construction and follows the selected ore type.
    t_ore    = mf["iron_ore_tpy"] / _D
    t_oxide  = mf["dri_oxide_tpy"] / _D
    t_gangue = mf["dri_gangue_tpy"] / _D
    t_h2_fed = mf["h2_for_dri_tpy"] / _D
    t_h2_rec = mf["h2_recycled_tpy"] / _D
    t_h2o    = mf.get("h2o_from_dri_tpy", 0) / _D
    t_fe     = perf.get("dri_fe_content", 0.92)

    nodes_dri = [
        "Iron Ore Feed", "H₂ Feed", "DRI Shaft Furnace",
        "DRI Product (Fe)", "Gangue / Slag", "H₂O Vapour", "H₂ Recycled",
    ]
    src  = [0, 1, 2, 2, 2, 1]
    tgt  = [2, 2, 3, 4, 5, 6]
    vals = [t_ore, t_h2_fed, t_fe, t_gangue, t_h2o, t_h2_rec]

    fig_dri = go.Figure(go.Sankey(
        node=dict(
            pad=15, thickness=20, label=nodes_dri,
            color=["#6E2C00", "#2980B9", "#1A5276", "#117A65",
                   "#AAB7B8", "#85C1E9", "#AED6F1"],
            hovertemplate='%{label}<extra></extra>',
        ),
        link=dict(source=src, target=tgt, value=vals,
                  color="rgba(150,150,150,0.3)",
                  hovertemplate='%{source.label} → %{target.label}<br />'
                                '%{value:.3f} t per t DRI<extra></extra>'),
        textfont=dict(family="Arial", size=11, color="black", shadow=""),
    ))
    fig_dri.update_layout(**chart_layout(
        height=420,
        title=f"{_formula} · {ore_grade*100:.0f}% Fe · per tonne DRI",
        margin=dict(t=60, b=20, l=20, r=20),
    ))
    st.plotly_chart(fig_dri, width="stretch")

    _in, _out = t_ore + t_h2_fed, t_fe + t_gangue + t_h2o + t_h2_rec
    st.caption(
        f"In {_in:.3f} t · out {_out:.3f} t · closure {abs(_in-_out)/_in*100:.2f}%. "
        "Residual is the oxygen leaving as H₂O minus the H₂ that brought it, plus "
        "DRI product retaining some unreduced oxide at 93% metallisation."
    )

st.divider()

# ── Ore price sensitivity ─────────────────────────────────────────────────────
st.subheader("Ore Cost Sensitivity — Impact on Steel LCOP")

ore_prices = list(range(80, 260, 10))
lcops = [
    run_model(steel_tpy=steel_tpy, ore_type=ore_type, ore_grade_fe=ore_grade,
              iron_ore_usd_per_t=op, mp_reactor_type=_rtype)["economics"]["LCOP_steel_usd_per_t"]
    for op in ore_prices
]

fig_sens = go.Figure()
fig_sens.add_trace(go.Scatter(
    x=ore_prices, y=lcops, mode="lines+markers",
    line=dict(color="#E74C3C", width=2), marker=dict(size=6), name="LCOP steel",
))
# Benchmark comes from the model constant (Australian BF-BOF), not a literal.
fig_sens.add_hline(
    y=PRICE_BFBOF_STEEL_USD_PER_TONNE, line_dash="dash", line_color="#555555",
    annotation_text=f"BF-BOF baseline A${PRICE_BFBOF_STEEL_USD_PER_TONNE:,.0f}/t (Australia, GEI US$536 converted)",
    annotation_position="bottom right",
)
fig_sens.add_vline(x=ore_price, line_dash="dot", line_color="#E67E22",
                   annotation_text=f"Current ${ore_price}/t",
                   annotation_position="top right")
fig_sens.update_layout(**chart_layout(
    title=f"Steel LCOP vs iron ore price  ({_formula}, {steel_tpy/1000:,.0f} kt/yr)",
    xaxis_title="Iron ore price ($/t)",
    yaxis_title="LCOP ($/t liquid steel)",
))
st.plotly_chart(fig_sens, width="stretch")
