"""
Shared sidebar controls.

Both helpers here deliberately avoid Streamlit's `key=` argument and instead read
and write `st.session_state` explicitly. Streamlit clears widget-keyed state on
page navigation, so a keyed widget would reset the selection every time the user
moves between pages — see docs/CLAUDE_CONTEXT.md.
"""
import streamlit as st

_REACTOR_LABELS = {
    'CC-MPR': 'CC-MPR (Counter-Current Multi-Pressure)',
    'FBR':    'FBR (Fluidized Bed)',
}

# Scale stops, kt/yr liquid steel. Chosen to bracket the meaningful points rather
# than to be evenly spaced — CAPEX scale economics are logarithmic, so linear
# steps would waste most of the slider on the flat end of the curve.
#   100  — the reference scale at which every per-unit CAPEX rate is calibrated
#   500  — the "scale to 500kt" lever on page 6
#  1200  — Whyalla's historic BF-BOF nameplate
#  1600  — Whyalla's contracted Danieli EAF capacity
STEEL_SCALE_STOPS_KT = [50, 100, 250, 500, 800, 1200, 1600, 2000]
DEFAULT_STEEL_KT = 100
REFERENCE_STEEL_KT = 100


HEATING_MODE_LABELS = {
    'induction':     'Induction (Hazer)',
    'heated_solids': 'Heated solids (TES-fed)',
}


def reactor_type_indicator() -> str:
    """Read-only reactor badge; returns the current reactor type.

    Also shows the reactor heating mode, which `run_model` applies to every page
    from session state.
    """
    rtype = st.session_state.get('mp_reactor_type', 'CC-MPR')
    heating = st.session_state.get('mp_heating_mode', 'induction')
    st.sidebar.caption(
        f"⚙️ Reactor: **{_REACTOR_LABELS[rtype]}**, heated by "
        f"**{HEATING_MODE_LABELS[heating]}** — change on Home page"
    )
    return rtype


def steel_scale_slider(*, in_sidebar: bool = True) -> float:
    """Steel production target selector. Returns capacity in tonnes/year.

    Rendered on every page that runs the model, so the scale is explorable
    wherever LCOP is shown, and shared through session state so a change on one
    page carries to the others.

    Below 2026-07-29 this had no effect worth exposing: CAPEX was applied
    linearly, so LCOP was identical to the cent at every scale. With the scale
    exponent in place it moves LCOP by ~$180/t between 100 kt and 1.6 Mt.
    """
    container = st.sidebar if in_sidebar else st

    if 'steel_kt' not in st.session_state:
        st.session_state['steel_kt'] = DEFAULT_STEEL_KT

    current = st.session_state['steel_kt']
    if current not in STEEL_SCALE_STOPS_KT:      # guard against a stale value
        current = DEFAULT_STEEL_KT

    selected = container.select_slider(
        "Steel production target (kt/yr)",
        options=STEEL_SCALE_STOPS_KT,
        value=current,
        format_func=lambda v: f"{v:,} kt" if v < 1000 else f"{v/1000:.1f} Mt",
        help=(
            "Liquid steel capacity. Process-plant CAPEX follows a 0.65 power law, "
            "so unit capital cost falls as capacity rises — the rates are "
            f"calibrated at {REFERENCE_STEEL_KT} kt/yr and renewables/TES stay "
            "linear because they are modular.\n\n"
            "Reference points: **1,200 kt** = Whyalla's historic BF-BOF nameplate, "
            "**1,600 kt** = its contracted Danieli EAF."
        ),
    )
    st.session_state['steel_kt'] = selected

    if selected != REFERENCE_STEEL_KT:
        container.caption(
            f"Scaled from the {REFERENCE_STEEL_KT} kt calibration point "
            f"(×{selected / REFERENCE_STEEL_KT:.1f} capacity)."
        )

    return float(selected) * 1000.0


def steel_scale_indicator() -> float:
    """Read-only scale badge for pages that should not offer the control."""
    kt = st.session_state.get('steel_kt', DEFAULT_STEEL_KT)
    label = f"{kt:,} kt/yr" if kt < 1000 else f"{kt/1000:.1f} Mt/yr"
    st.sidebar.caption(f"🏭 Steel target: **{label}** — change on Home page")
    return float(kt) * 1000.0


def iron_ore_type_select(*, in_sidebar: bool = True) -> str:
    """Iron oxide feedstock selector. Returns the `ore_type` key.

    The O:Fe ratio of the ore sets hydrogen demand — magnetite needs 11.1% less
    H2 per tonne of Fe than hematite. That matters for Whyalla, whose Middleback
    Ranges deposits are magnetite, while the model's seaborne DR-pellet default
    is hematite.

    Shared through session state so the choice carries across pages, and keyless
    for the same reason as the other controls here.
    """
    from methane_catalytic_pyrolysis_model.constants.process import (
        IRON_ORE_TYPES, DEFAULT_IRON_ORE_TYPE,
    )
    container = st.sidebar if in_sidebar else st

    if 'ore_type' not in st.session_state:
        st.session_state['ore_type'] = DEFAULT_IRON_ORE_TYPE

    keys = list(IRON_ORE_TYPES)
    current = st.session_state['ore_type']
    if current not in keys:
        current = DEFAULT_IRON_ORE_TYPE

    selected = container.selectbox(
        "Iron ore feedstock",
        options=keys,
        index=keys.index(current),
        format_func=lambda k: IRON_ORE_TYPES[k]['label'],
        help=(
            "Sets the reduction stoichiometry. One mol H₂ strips one mol of "
            "lattice oxygen, so the O:Fe ratio drives hydrogen demand:\n\n"
            "· **Hematite** Fe₂O₃ + 3H₂ → 2Fe + 3H₂O — O:Fe 1.500\n"
            "· **Magnetite** Fe₃O₄ + 4H₂ → 3Fe + 4H₂O — O:Fe 1.333, **11.1% less H₂**\n\n"
            "Whyalla's Middleback Ranges ore is magnetite."
        ),
    )
    st.session_state['ore_type'] = selected

    ore = IRON_ORE_TYPES[selected]
    o_per_fe = ore['o_per_formula'] / ore['fe_per_formula']
    container.caption(
        f"{ore['formula']} · O:Fe {o_per_fe:.3f} · "
        f"ΔH {ore['delta_h_j_per_mol_oxide']/1e3:.0f} kJ/mol oxide — {ore['note']}"
    )
    return selected


def iron_ore_type_indicator() -> str:
    """Read-only feedstock badge for pages that should not offer the control."""
    from methane_catalytic_pyrolysis_model.constants.process import (
        IRON_ORE_TYPES, DEFAULT_IRON_ORE_TYPE,
    )
    key = st.session_state.get('ore_type', DEFAULT_IRON_ORE_TYPE)
    st.sidebar.caption(
        f"⛏️ Ore: **{IRON_ORE_TYPES[key]['label']}** — change on Home page"
    )
    return key
