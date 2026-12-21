"""
Regression tests for the reconciled delivered-energy balance.

The energy balance exists to give the Home-page Sankey a source of truth that
provably conserves energy. The previous chart did its physics inline in the
presentation layer, using an arbitrary "TES charging <= 50% of renewable" cap
and a zero-width-link floor; at base config those two errors happened to cancel
to a 2% imbalance, and drifted apart as soon as any slider moved.

These tests pin the contract: every internal node closes, every consumer
receives exactly its demand, and no link is negative — across the config space
the dashboard sliders can reach.
"""

import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)
from methane_catalytic_pyrolysis_model.constants.process import TES_T_CHARGE_MIN_C
from methane_catalytic_pyrolysis_model.integration.enhanced_analysis import (
    enhance_result,
    EB_TES,
    EB_MP,
    EB_DRI,
    EB_EAF,
)

# Closure tolerance as a percentage of total system delivered energy.
CLOSURE_TOL_PCT = 1.0

# Config variations spanning the dashboard's slider ranges. Each is a
# (label, kwargs) pair applied on top of IntegratedSystemConfig defaults.
CONFIGS = [
    ("default",          {}),
    ("no_renewable",     {"renewable_fraction": 0.0}),
    ("full_renewable",   {"renewable_fraction": 1.0}),
    ("tes_oversized",    {"tes_oversize_factor": 4.0}),
    ("tes_minimal",      {"tes_storage_hours": 1.0}),
    ("fbr_reactor",      {"mp_reactor_type": "FBR"}),
    ("large_scale",      {"steel_tpy": 500_000}),
    ("high_h2_excess",   {"dri_h2_excess_fraction": 0.60}),
    # Default is 'induction' (since 2026-12-21); keep the TES-serves-endotherm
    # architecture and a lossy induction coil under the same contracts.
    ("heated_solids",    {"mp_heating_mode": "heated_solids"}),
    ("induction_lossy",  {"mp_induction_efficiency": 0.60}),
]


def _balance(**overrides):
    # `run()` already applies enhance_result — calling it again would deduct the
    # TES grid-displacement twice. See the guard in enhance_result.
    cfg = IntegratedSystemConfig(**overrides)
    result = IntegratedSystemController(cfg).run()
    return result["energy_balance"], result


def _flows(balance):
    """Return (inflow, outflow) dicts keyed by node index."""
    inflow, outflow = {}, {}
    for link in balance["links"]:
        outflow[link["source"]] = outflow.get(link["source"], 0.0) + link["value_mwh_yr"]
        inflow[link["target"]] = inflow.get(link["target"], 0.0) + link["value_mwh_yr"]
    return inflow, outflow


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_internal_nodes_close(label, overrides):
    """TES is a pass-through: what is charged is delivered or lost, nothing else."""
    balance, _ = _balance(**overrides)
    inflow, outflow = _flows(balance)
    scale = max(
        balance["gross_heat_demand_mwh_yr"] + balance["consumer_elec_demand_mwh_yr"], 1.0
    )

    delta_pct = 100.0 * abs(inflow.get(EB_TES, 0.0) - outflow.get(EB_TES, 0.0)) / scale
    assert delta_pct < CLOSURE_TOL_PCT, (
        f"[{label}] TES node does not close: in={inflow.get(EB_TES, 0.0):,.0f} "
        f"out={outflow.get(EB_TES, 0.0):,.0f} ({delta_pct:.2f}% of system energy)"
    )
    assert balance["closure_error_pct"] < CLOSURE_TOL_PCT


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_consumers_receive_exactly_their_demand(label, overrides):
    """Each sink's inbound links must sum to its heat + electricity demand.

    This is the check the old chart failed hardest: it showed the DRI shaft
    receiving 34.7 GWh/yr against a real demand of 117.2 GWh/yr.
    """
    balance, result = _balance(**overrides)
    ef = result["energy_flows"]
    hours = IntegratedSystemConfig(**overrides).operating_hours
    inflow, _ = _flows(balance)

    expected = {
        EB_MP: (
            ef.get("methane_pyrolysis_endotherm_mwh_yr", 0.0)
            + ef.get("mp_aux_elec_mwh_yr", 0.0)
        ),
        EB_DRI: (
            ef.get("dri_net_heat_kw", 0.0) * hours / 1000.0
            + ef.get("dri_aux_elec_mwh_yr", 0.0)
        ),
        EB_EAF: ef.get("eaf_elec_mwh_yr", 0.0),
    }
    scale = max(
        balance["gross_heat_demand_mwh_yr"] + balance["consumer_elec_demand_mwh_yr"], 1.0
    )

    for node, want in expected.items():
        got = inflow.get(node, 0.0)
        delta_pct = 100.0 * abs(got - want) / scale
        assert delta_pct < CLOSURE_TOL_PCT, (
            f"[{label}] node {node} received {got:,.0f} MWh/yr but demand is "
            f"{want:,.0f} MWh/yr ({delta_pct:.2f}% of system energy)"
        )


# Node roles. `storage` and `converter` are pass-throughs — they are neither a
# source of energy nor a final consumer of it, and must not be counted as either.
SOURCE_KINDS = ("source", "recycle", "unattributed")
SINK_KINDS = ("sink", "loss")
PASSTHROUGH_KINDS = ("storage", "converter")


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_supply_equals_demand(label, overrides):
    """Total source output equals total sink intake (including losses)."""
    balance, _ = _balance(**overrides)
    inflow, outflow = _flows(balance)
    sources = {n["index"] for n in balance["nodes"] if n["kind"] in SOURCE_KINDS}
    sinks = {n["index"] for n in balance["nodes"] if n["kind"] in SINK_KINDS}

    supplied = sum(outflow.get(i, 0.0) for i in sources)
    consumed = sum(inflow.get(i, 0.0) for i in sinks)
    scale = max(supplied, 1.0)

    assert 100.0 * abs(supplied - consumed) / scale < CLOSURE_TOL_PCT, (
        f"[{label}] supply {supplied:,.0f} != demand {consumed:,.0f} MWh/yr"
    )


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_passthrough_nodes_never_count_as_supply(label, overrides):
    """TES and the resistive heater convert energy; they do not create it.

    Counting a converter's outflow as supply would double-count, because its
    inflow already came from renewable or grid.
    """
    balance, _ = _balance(**overrides)
    inflow, outflow = _flows(balance)
    for n in balance["nodes"]:
        if n["kind"] not in PASSTHROUGH_KINDS:
            continue
        i, o = inflow.get(n["index"], 0.0), outflow.get(n["index"], 0.0)
        if i or o:
            assert o <= i * 1.0001, (
                f"[{label}] {n['id']} emits {o:,.0f} but only received {i:,.0f} MWh/yr"
            )


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_no_negative_or_phantom_links(label, overrides):
    """Every link carries positive energy between two declared nodes."""
    balance, _ = _balance(**overrides)
    valid = {n["index"] for n in balance["nodes"]}

    for link in balance["links"]:
        assert link["value_mwh_yr"] > 0.0, f"[{label}] non-positive link: {link}"
        assert link["source"] in valid, f"[{label}] link from unknown node: {link}"
        assert link["target"] in valid, f"[{label}] link to unknown node: {link}"
        assert link["source"] != link["target"], f"[{label}] self-loop: {link}"


def test_renewable_generation_is_the_gross_busbar_total():
    """RE generation is one gross figure covering loads AND TES charging.

    Since 2026-08-09 `renewable_mwh_yr` is that gross total — TES charging is
    inside `total_elec_demand`, so the balance carves the charging leg back out
    rather than adding it on top. Adding `tes_charge_mwh_yr` here, as this test
    did before, now double-counts it.
    """
    balance, result = _balance()
    ef = result["energy_flows"]
    _, outflow = _flows(balance)

    assert balance["re_generation_mwh_yr"] == pytest.approx(
        ef["renewable_mwh_yr"], rel=1e-6
    )
    # Everything the RE node emits — the charging leg plus every consumer leg —
    # sums back to the gross total.
    assert outflow[0] == pytest.approx(balance["re_generation_mwh_yr"], rel=1e-6)
    # The gross total is loads plus the store, so it exceeds the load-only part.
    assert balance["re_generation_mwh_yr"] > ef["renewable_load_mwh_yr"]
    assert balance["tes_charge_renewable_mwh_yr"] == pytest.approx(
        ef["tes_charge_mwh_yr"], rel=1e-6
    )
    # The store is charged by renewables alone under the current basis.
    assert balance["tes_charge_grid_mwh_yr"] == pytest.approx(0.0, abs=1e-9)


def test_zero_renewable_has_no_tes_charging():
    """At 0% RE the TES is unsized, so it must neither charge nor discharge."""
    balance, _ = _balance(renewable_fraction=0.0)
    inflow, outflow = _flows(balance)

    assert inflow.get(EB_TES, 0.0) == pytest.approx(0.0, abs=1.0)
    assert outflow.get(EB_TES, 0.0) == pytest.approx(0.0, abs=1.0)


def test_recycle_loop_is_a_real_cycle():
    """Recovered waste heat must originate at DRI/EAF and return to process.

    The graph is deliberately cyclic. An earlier revision cut the loop and drew
    recovered heat as an origin-less source (what a Sankey requires), which made
    the system's most interesting feature invisible.
    """
    balance, _ = _balance()
    ids = {n["index"]: n["id"] for n in balance["nodes"]}
    edges = {(ids[l["source"]], ids[l["target"]]): l["value_mwh_yr"] for l in balance["links"]}

    assert ("dri", "waste_heat") in edges, "waste heat has no origin — loop is cut"
    assert ("eaf", "waste_heat") in edges
    assert ("waste_heat", "dri") in edges, "recovered heat never returns — loop is open"

    inflow = sum(v for (s, t), v in edges.items() if t == "waste_heat")
    outflow = sum(v for (s, t), v in edges.items() if s == "waste_heat")
    assert inflow == pytest.approx(outflow, rel=1e-6), (
        "heat-recovery network must pass through everything it captures"
    )
    # The network carries two duties: heat returned to process preheat, and
    # high-grade surplus routed on to charge the TES (added 2026-08-09).
    assert inflow == pytest.approx(
        balance["waste_heat_recovered_mwh_yr"] + balance["tes_charge_surplus_mwh_yr"],
        rel=1e-6,
    )
    assert ("waste_heat", "tes") in edges


def test_recycle_is_not_counted_as_primary_supply():
    """The loop must not inflate primary energy — it circulates, it is not a source."""
    balance, result = _balance()
    ids = {n["index"]: n["id"] for n in balance["nodes"]}
    edges = [(ids[l["source"]], ids[l["target"]], l["value_mwh_yr"]) for l in balance["links"]]

    primary = sum(v for s, t, v in edges if s in ("renewable", "grid"))
    expected = balance["re_generation_mwh_yr"] + balance["grid_mwh_yr"]
    assert primary == pytest.approx(expected, rel=1e-6)
    # Recovered heat is additional throughput on top of primary, not part of it.
    assert balance["waste_heat_recovered_mwh_yr"] > 0
    assert primary < sum(v for _, _, v in edges)


# ── Electric process heating ─────────────────────────────────────────────────

def test_process_heat_is_electrified_by_default():
    """The residual heat duty must be a real electrical load, not a free input."""
    balance, result = _balance()
    ef = result["energy_flows"]

    assert balance["process_heat_electrified"] is True
    load = ef["process_heat_elec_mwh_yr"]
    # Electricity in = heat delivered + induction coil/converter loss (resistive
    # heating is ~100 %, so the loss is all induction; zero in 'heated_solids').
    assert load == pytest.approx(
        balance["supplementary_heat_mwh_yr"] + balance["induction_loss_mwh_yr"], rel=1e-6
    )
    assert load > 0

    # It is inside total electricity demand, alongside the aux loads and — since
    # 2026-08-09 — TES charging.
    assert ef["total_elec_demand_mwh_yr"] == pytest.approx(
        ef["eaf_elec_mwh_yr"] + ef["mp_aux_elec_mwh_yr"] + ef["dri_aux_elec_mwh_yr"]
        + load + ef["tes_charge_mwh_yr"],
        rel=1e-6,
    )
    # `consumer_elec_demand` is the same sum without the store — the basis the
    # grid/renewable split is billed on.
    assert ef["consumer_elec_demand_mwh_yr"] == pytest.approx(
        ef["eaf_elec_mwh_yr"] + ef["mp_aux_elec_mwh_yr"] + ef["dri_aux_elec_mwh_yr"] + load,
        rel=1e-6,
    )


def test_electric_heating_follows_the_renewable_slider():
    """The load must split RE/grid by renewable_fraction like any other load.

    The split is billed on CONSUMER demand. TES charging is also a load inside
    `total_elec_demand`, but it is assigned wholly to renewables — the store
    absorbs surplus that would otherwise be curtailed — so it is added to the
    renewable side and never to grid.
    """
    for frac in (0.0, 0.5, 1.0):
        _, result = _balance(renewable_fraction=frac)
        ef = result["energy_flows"]
        consumer = ef["consumer_elec_demand_mwh_yr"]
        # TPV displacement can revise the split; at oversize 1.0 it is inactive.
        assert ef["grid_mwh_yr"] == pytest.approx(consumer * (1 - frac), rel=1e-6), (
            f"grid share wrong at renewable_fraction={frac}"
        )
        assert ef["renewable_load_mwh_yr"] == pytest.approx(consumer * frac, rel=1e-6)
        assert ef["renewable_mwh_yr"] == pytest.approx(
            consumer * frac + ef["tes_charge_mwh_yr"], rel=1e-6
        )


def test_electrification_raises_cost_emissions_and_renewable_build():
    """Turning it on must move every downstream quantity it should."""
    on = IntegratedSystemController(IntegratedSystemConfig()).run()
    off = IntegratedSystemController(
        IntegratedSystemConfig(electrify_process_heat=False)
    ).run()

    assert on["energy_flows"]["total_elec_demand_mwh_yr"] > off["energy_flows"]["total_elec_demand_mwh_yr"]
    assert on["energy_flows"]["renewable_mw_needed"] > off["energy_flows"]["renewable_mw_needed"]
    assert on["economics"]["elec_cost_usd_m_yr"] > off["economics"]["elec_cost_usd_m_yr"]
    assert on["economics"]["total_capex_usd_m"] > off["economics"]["total_capex_usd_m"]
    assert on["economics"]["LCOP_steel_usd_per_t"] > off["economics"]["LCOP_steel_usd_per_t"]
    assert on["emissions"]["grid_emissions_tpy"] > off["emissions"]["grid_emissions_tpy"]


def test_electric_heater_closes_and_is_fed_by_the_busbar():
    """Resistive heating is ~100% efficient: electricity in == heat out."""
    balance, _ = _balance()
    ids = {n["index"]: n["id"] for n in balance["nodes"]}
    inflow, outflow = _flows(balance)
    heater = next(n for n in balance["nodes"] if n["id"] == "electric_heat")

    assert heater["kind"] == "converter"
    i, o = inflow[heater["index"]], outflow[heater["index"]]
    assert i == pytest.approx(o, rel=1e-6)

    feeders = {ids[l["source"]] for l in balance["links"] if l["target"] == heater["index"]}
    assert feeders <= {"renewable", "grid", "tes"}
    assert "renewable" in feeders, "heater must draw from the same busbar as other loads"


def test_legacy_mode_still_reports_the_gap():
    """With the flag off the duty is uncosted again, and must say so loudly."""
    balance, result = _balance(electrify_process_heat=False)
    inflow, _ = _flows(balance)
    node = next(n for n in balance["nodes"] if n["id"] == "supplementary")

    assert balance["process_heat_electrified"] is False
    assert node["kind"] == "unattributed"
    assert inflow.get(node["index"], 0.0) == 0.0, "unattributed heat must have no origin"
    assert result["energy_flows"].get("process_heat_elec_mwh_yr", 0.0) == 0.0
    assert any("UNCOSTED" in n for n in balance["notes"])


def test_mp_carries_its_share_of_process_heat_in_lcoh():
    """MP's endotherm is part of the resistive load, so LCOH must feel it."""
    on = IntegratedSystemController(IntegratedSystemConfig()).run()
    off = IntegratedSystemController(
        IntegratedSystemConfig(electrify_process_heat=False)
    ).run()

    assert on["economics"]["mp_process_heat_elec_mwh_yr"] > 0
    assert on["economics"]["mp_elec_cost_usd_m_yr"] > off["economics"]["mp_elec_cost_usd_m_yr"]


def test_tes_credit_equals_the_grid_opex_it_actually_displaces():
    """The TES credit must be an avoided cost, not a notional discount on spot.

    Two prior bases were wrong: 75% of spot on the full endotherm (crediting a
    purchase that was never booked), then 75% of spot on delivered heat (which
    handed back $2.65M/yr against a $1.42M/yr charge). The counterfactual for
    TES heat is resistive heating, whose only OPEX is its grid share.
    """
    cfg = IntegratedSystemConfig()
    result = IntegratedSystemController(cfg).run()
    pinch, ef = result["pinch"], result["energy_flows"]

    expected = (
        ef["tes_heat_delivered_mwh_yr"]
        * (1 - cfg.renewable_fraction) * cfg.electricity_price_usd_per_mwh
    )
    assert pinch["endotherm_tes_saving_usd_yr"] == pytest.approx(expected, rel=1e-6)


def test_tes_credit_never_exceeds_the_cost_it_offsets():
    """A saving larger than the charge it offsets is a phantom benefit."""
    for frac in (0.0, 0.5, 0.8):
        on = IntegratedSystemController(
            IntegratedSystemConfig(renewable_fraction=frac)
        ).run()
        off = IntegratedSystemController(
            IntegratedSystemConfig(renewable_fraction=frac, electrify_process_heat=False)
        ).run()
        added_opex = (
            on["economics"]["elec_cost_usd_m_yr"] - off["economics"]["elec_cost_usd_m_yr"]
        ) * 1e6
        credit = on["pinch"]["endotherm_tes_saving_usd_yr"]
        assert credit <= added_opex + 1.0, (
            f"at renewable_fraction={frac} TES credit ${credit:,.0f} exceeds the "
            f"${added_opex:,.0f} OPEX it offsets"
        )


def test_enhance_result_is_idempotent():
    """Re-applying enhance_result must not deduct TES grid displacement twice.

    Only reachable when TES delivers TPV electricity (oversize > 1). At default
    config TPV output is zero, so a double-application is silently harmless —
    which is exactly why this needs pinning.
    """
    cfg = IntegratedSystemConfig(tes_oversize_factor=4.0)
    result = IntegratedSystemController(cfg).run()

    before = {
        "grid": result["energy_flows"]["grid_mwh_yr"],
        "renewable": result["energy_flows"]["renewable_mwh_yr"],
        "lcop": result["economics"]["LCOP_steel_usd_per_t"],
    }
    assert result["energy_flows"]["tes_elec_delivered_mwh_yr"] > 0, (
        "test is vacuous unless TPV electricity is actually dispatched"
    )

    enhance_result(result, cfg)

    assert result["energy_flows"]["grid_mwh_yr"] == pytest.approx(before["grid"])
    assert result["energy_flows"]["renewable_mwh_yr"] == pytest.approx(before["renewable"])
    assert result["economics"]["LCOP_steel_usd_per_t"] == pytest.approx(before["lcop"])


def test_feedstock_excluded_from_graph():
    """CH4 chemical energy is reported but never drawn — it would dwarf everything."""
    balance, result = _balance()
    assert balance["feedstock_ch4_mwh_yr"] == pytest.approx(
        result["energy_flows"]["ng_energy_mwh_yr"], rel=1e-9
    )
    drawn = sum(link["value_mwh_yr"] for link in balance["links"])
    assert balance["feedstock_ch4_mwh_yr"] > drawn * 0.5


# ─────────────────────────────────────────────────────────────────────────────
# TES charging as an electrical load (2026-08-09)
#
# Before this date TES charging was added only to the renewable SIZING term. It
# was in no demand total, no energy-balance sink and no dashboard chart, and the
# sizing line added it a second time on top of a renewable figure that was
# load-only. These pin the contract that replaced it.
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("frac", [0.25, 0.5, 0.8, 1.0])
def test_tes_charging_is_inside_total_elec_demand(frac):
    """Every electrical load is on one busbar, TES charging included."""
    _, result = _balance(renewable_fraction=frac)
    ef = result["energy_flows"]

    assert ef["total_elec_demand_mwh_yr"] == pytest.approx(
        ef["eaf_elec_mwh_yr"] + ef["mp_aux_elec_mwh_yr"] + ef["dri_aux_elec_mwh_yr"]
        + ef["process_heat_elec_mwh_yr"] + ef["tes_charge_mwh_yr"],
        rel=1e-9,
    )
    # The two totals differ by exactly the charging energy — nothing else.
    assert ef["total_elec_demand_mwh_yr"] - ef["consumer_elec_demand_mwh_yr"] == (
        pytest.approx(ef["tes_charge_mwh_yr"], rel=1e-9)
    )
    # The store must be charged, but not necessarily from the busbar: since the
    # 2026-12-21 DRI heat fix the store is small enough that surplus EAF off-gas
    # can charge it entirely (electric charging 0 at 25 % RE).
    assert ef["tes_charge_total_kw"] > 0
    assert ef["tes_charge_mwh_yr"] >= 0


@pytest.mark.parametrize("frac", [0.0, 0.25, 0.5, 0.8, 1.0])
def test_tes_charging_never_becomes_a_grid_purchase(frac):
    """The store absorbs surplus renewable, so it adds no grid cost or Scope-2.

    This is the deliberate asymmetry in the design: TES charging is a load for
    sizing and accounting, but it is assigned wholly to renewables. If it ever
    starts splitting by `renewable_fraction`, grid MWh will exceed consumer
    demand and this fails.
    """
    _, result = _balance(renewable_fraction=frac)
    ef = result["energy_flows"]

    assert ef["grid_mwh_yr"] == pytest.approx(
        ef["consumer_elec_demand_mwh_yr"] * (1 - frac), rel=1e-6
    )
    assert ef["grid_mwh_yr"] <= ef["consumer_elec_demand_mwh_yr"] + 1e-6
    assert ef["renewable_mwh_yr"] == pytest.approx(
        ef["consumer_elec_demand_mwh_yr"] * frac + ef["tes_charge_mwh_yr"], rel=1e-6
    )


def test_renewable_sizing_does_not_double_count_tes_charging():
    """RE capacity follows the gross renewable total, once.

    Until 2026-08-09 the sizing line read
    `renewable_mwh_yr + tes_charge_mwh_yr` against a `renewable_mwh_yr` that had
    already grown to include the store — the phantom add this pins against.
    """
    for frac in (0.25, 0.5, 0.8, 1.0):
        cfg = IntegratedSystemConfig(renewable_fraction=frac)
        result = IntegratedSystemController(cfg).run()
        ef = result["energy_flows"]
        assert result["renewable_metrics"]["renewable_mw_needed"] == pytest.approx(
            ef["renewable_mwh_yr"] / (cfg.renewable_cf * cfg.operating_hours), rel=1e-9
        )


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_tes_delivers_no_more_than_it_was_charged(label, overrides):
    """The store is a pass-through: output plus loss cannot exceed input.

    Charging runs on `operating_hours / 24` cycles while dispatch runs on
    TES_CYCLES_PER_YEAR x depth-of-discharge. The gap is real standby loss and
    lands in the TES-losses node — but it must never go negative, which would
    mean the store emitting energy it never received.
    """
    balance, result = _balance(**overrides)
    ef = result["energy_flows"]
    # TOTAL charge — electrical plus surplus heat. Testing the electrical leg
    # alone would skip vacuously wherever surplus covers the whole requirement
    # (`tes_minimal` does exactly that), which is the case most worth checking.
    charged = ef["tes_charge_mwh_yr"] + ef["tes_charge_from_surplus_mwh_yr"]
    if charged <= 0:
        pytest.skip(f"[{label}] TES is unsized at this config")

    delivered = ef["tes_heat_delivered_mwh_yr"] + ef["tes_elec_delivered_mwh_yr"]
    assert delivered <= charged * 1.0001, (
        f"[{label}] TES delivered {delivered:,.0f} MWh/yr on {charged:,.0f} charged"
    )
    assert balance["tes_loss_mwh_yr"] >= -1e-6
    assert balance["tes_charge_total_mwh_yr"] == pytest.approx(charged, rel=1e-9)


@pytest.mark.parametrize("frac", [0.25, 0.5, 0.8, 1.0])
def test_mp_electricity_allocation_stays_on_the_consumer_basis(frac):
    """MP's RE-capex share must not move when TES joins `total_elec_demand`.

    Two denominators drive it: MP's share of electricity demand, and the share of
    the renewable build that serves loads rather than the store. Both must sit on
    the CONSUMER basis. Repointing either at the TES-inclusive total — the
    obvious "cleanup" once TES is a load — shifts MP's allocated renewable capex
    by ~6% and moves LCOH, for a change that is meant to be accounting-only.
    """
    cfg = IntegratedSystemConfig(renewable_fraction=frac)
    result = IntegratedSystemController(cfg).run()
    ef, ec = result["energy_flows"], result["economics"]

    r_, n_ = cfg.discount_rate, cfg.project_life_years
    crf = r_ * (1 + r_) ** n_ / ((1 + r_) ** n_ - 1)

    mp_elec = ef["mp_aux_elec_mwh_yr"] + ec["mp_process_heat_elec_mwh_yr"]
    tes_charge = ef["tes_charge_mwh_yr"]
    re_for_elec = ef["renewable_mwh_yr"] - tes_charge          # post-TPV, load-serving
    re_total_gen = ef["renewable_load_mwh_yr"] + tes_charge    # as-built generation

    expected = (
        ec["capex_renewable_usd_m"] * 1e6
        * (re_for_elec / re_total_gen)
        * (mp_elec / ef["consumer_elec_demand_mwh_yr"])
        * crf
        + mp_elec * (1 - frac) * cfg.electricity_price_usd_per_mwh
    )
    assert ec["mp_elec_cost_usd_m_yr"] * 1e6 == pytest.approx(expected, rel=1e-9)


# ─────────────────────────────────────────────────────────────────────────────
# Surplus hot gas charging the TES (2026-08-09)
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_only_high_grade_surplus_can_charge_the_store(label, overrides):
    """Charging heat must be hotter than the duty the store has to serve.

    The store delivers the ~1000 C pyrolysis endotherm, so a source below
    TES_T_CHARGE_MIN_C cannot charge it however much of it there is. Most
    rejected heat is low-grade — DRI top-gas tops out at 450 C — so the
    chargeable part is strictly smaller than the total rejected duty. Bounding
    on `min_cooling_kw` instead would let 450 C gas charge a 1020 C store.
    """
    _, result = _balance(**overrides)
    p = result["pinch"]

    chargeable = p["tes_chargeable_surplus_kw"]
    assert chargeable >= 0.0
    assert chargeable <= p["min_cooling_kw"] + 1e-6, (
        f"[{label}] chargeable surplus exceeds the heat actually rejected"
    )
    # No hot stream below the charging threshold may contribute.
    eligible = [s for s in p["hot_streams"] if s["T_supply_C"] > TES_T_CHARGE_MIN_C]
    if not eligible:
        assert chargeable == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize("label,overrides", CONFIGS, ids=[c[0] for c in CONFIGS])
def test_surplus_charging_displaces_electricity_one_for_one(label, overrides):
    """Heat into the store is electricity the busbar no longer has to supply."""
    _, result = _balance(**overrides)
    ef = result["energy_flows"]

    total = ef["tes_charge_total_kw"]
    assert ef["tes_charge_from_surplus_kw"] + ef["tes_charge_elec_kw"] == (
        pytest.approx(total, rel=1e-9)
    ), f"[{label}] charging legs do not sum to the store's requirement"
    # Surplus can cover the charge but never more than it.
    assert ef["tes_charge_from_surplus_kw"] <= total + 1e-9
    assert ef["tes_charge_elec_kw"] >= -1e-9
