"""
Enhanced Analysis Layer

Takes the output of `IntegratedSystemController.run()` and augments it with
the methodology developed in `run_full_model_test.py`:

- Physical pinch analysis with proper MP catalyst (Hazer) / DRI / EAF streams
- Demand-sized TES alongside the duration-sized capacity already computed
- TES merit dispatch (heat vs elec) and sink-limited throughput
- TES power rating in MW (thermal and electrical)
- Scope-1 CO2 breakdown with 50% oxidation assumption
- Plant-by-plant and integrated LCOS
- Pass-through price impact on cargo ship / EV / house

Mostly additive: it adds keys under `energy_flows`, `economics`, `emissions`,
and top-level `pinch`, `tes_dispatch`, `goods_impact`, `energy_balance` dicts.

NOT purely additive, and NOT idempotent by construction: section 2c rewrites
`grid_mwh_yr`, `renewable_mwh_yr`, `LCOP_steel_usd_per_t` and the Scope-2
emissions keys to account for TES electricity displacing grid imports. Applying
it twice would deduct that displacement twice. `enhance_result` therefore
short-circuits on an already-enhanced result — see the guard below.

Usage — `IntegratedSystemController.run()` already applies this. Callers should
NOT call it again:
    result = IntegratedSystemController(cfg).run()   # already enhanced
"""
from __future__ import annotations

from typing import Dict, Any, Optional
from dataclasses import dataclass

from methane_catalytic_pyrolysis_model.economics.cashflow import CashflowAnalysis, CashflowParameters
from methane_catalytic_pyrolysis_model.energy.heat_recovery import HeatRecoverySystem
from methane_catalytic_pyrolysis_model.constants.process import (
    TES_EFFICIENCY_HEAT,
    TES_EFFICIENCY_ELECTRICITY,
    TES_T_CHARGE_MIN_C,
)
from methane_catalytic_pyrolysis_model.constants.economic import (
    PRICE_GRAPHITE_USD_PER_TONNE,
    PRICE_BFBOF_STEEL_USD_PER_TONNE,
    PRICE_STEEL_USD_PER_TONNE,
    OPEX_MAINTENANCE_FRACTION,
    PROJECT_LIFETIME_YEARS,
    DISCOUNT_RATE,
    USD_PER_AUD,
)

# LCOP benchmarks for the green steel cost comparison
BF_BOF_LCOP_USD_PER_T = PRICE_BFBOF_STEEL_USD_PER_TONNE
# Gas-DRI-EAF and green-H2-DRI-EAF benchmarks: US$550 and US$750/t. No source
# is recorded for either; they are treated as USD literature values and
# converted at USD_PER_AUD (2026-12-21). Replace with sourced figures.
GAS_DRI_EAF_LCOP_USD_PER_T = 550 / USD_PER_AUD
GREEN_H2_DRI_EAF_LCOP_USD_PER_T = 750 / USD_PER_AUD

# EAF carbon oxidation fraction (the rest stays in steel/slag)
EAF_CARBON_OXIDATION_FRAC = 0.50

# Typical steel content for the pass-through goods analysis
GOODS = [
    # (name, steel_tonnes, reference_unit_price_usd)
    ("Container ship (14 kTEU)", 40_000.0, 150_000_000),
    ("EV car (mid-size sedan)",       0.9,      45_000),
    ("House (US median single family)", 6.0,    420_000),
]


# TES dispatch assumptions (were inline literals in section 2).
TES_CYCLES_PER_YEAR = 350
TES_DEPTH_OF_DISCHARGE = 0.90

def methane_pyrolysis_endotherm_duty_kw(plant_energy_balance: Dict[str, Any]) -> float:
    """Net thermal duty of the pyrolysis reactor in kW. Single source of truth.

    Taken from `MP_catalyst_Plant.calculate_energy_balance`: feed sensible heat
    (preheat → reactor T) plus reaction heat at reactor T (Kirchhoff-corrected,
    on CH4 actually converted) less 70 % recovery from the hot H2 + graphite.
    It is the same duty TES is sized on.

    Until 2026-10-21 this was ΔH(298 K) = 74.8 kJ/mol applied to all feed CH4,
    purged gas included — 7 % below the plant's own net duty, while TES sizing
    used the plant figure. ΔH at 950 °C is 90.6 kJ/mol.

    Supplied at ~950 C by TES discharge or direct electric resistive heating —
    never by CH4 combustion, which would create Scope-1 CO2 and burn the product.
    """
    eb = plant_energy_balance
    return max(0.0, (eb.get('reactor_duty_mw', 0.0) - eb.get('heat_recovery_mw', 0.0)) * 1000.0)


def build_process_pinch(
    *,
    dri_waste_heat_kw: float,
    eaf_elec_kw: float,
    iron_ore_tpy: float,
    ch4_feed_tpy: float,
    operating_hours: float,
) -> Dict[str, Any]:
    """Run the process pinch analysis and return its results.

    Extracted so `IntegratedSystemController` can size the electric process-heat
    load *before* it fixes the electricity balance, while `enhance_result` uses
    the same stream definitions for its reporting. Two call sites, one definition
    — do not inline a second copy of these streams.
    """
    hr = HeatRecoverySystem()

    # DRI: H2 enters the shaft at ~950 C and heats the descending ore inside the
    # reactor by countercurrent contact. Top gas exits at ~450 C (H2/H2O);
    # recovery bounded below by the 120 C steam dew-point.
    if dri_waste_heat_kw > 0:
        dri_cp, dri_dT = 1800.0, 450 - 120
        hr.add_hot_stream(
            name="DRI Top-gas",
            mass_flow_kg_s=dri_waste_heat_kw * 1000.0 / (dri_cp * dri_dT),
            cp_J_kg_K=dri_cp, T_supply_C=450, T_target_C=120,
        )

    # EAF: off-gas leaves the hood at ~1650 C; recoverable to ~400 C, below which
    # sticky particulate and acid-gas condensation start.
    eaf_waste_kw = max(0.0, eaf_elec_kw * (1 - 0.65))
    if eaf_waste_kw > 0:
        eaf_cp, eaf_dT = 1100.0, 1650 - 400
        hr.add_hot_stream(
            name="EAF Off-gas",
            mass_flow_kg_s=eaf_waste_kw * 1000.0 / (eaf_cp * eaf_dT),
            cp_J_kg_K=eaf_cp, T_supply_C=1650, T_target_C=400,
        )

    # H2 preheat is deliberately absent: H2 leaves the pyrolysis reactor already
    # at ~950 C and passes straight to the shaft. Adding it would double-count
    # internal reactor heating as an external exchange opportunity.
    if operating_hours > 0:
        hr.add_cold_stream(
            name="Ore Pre-conditioning",
            mass_flow_kg_s=iron_ore_tpy * 1000 / (operating_hours * 3600),
            cp_J_kg_K=900, T_supply_C=25, T_target_C=300,
        )
        hr.add_cold_stream(
            name="CH4 Preheat",
            mass_flow_kg_s=ch4_feed_tpy * 1000 / (operating_hours * 3600),
            cp_J_kg_K=2500.0, T_supply_C=25, T_target_C=400,
        )

    try:
        pinch = hr.perform_pinch_analysis()
    except Exception:
        pinch = {
            'pinch_temperature_C': None, 'minimum_heating_kW': 0.0,
            'minimum_cooling_kW': 0.0, 'heat_recovery_potential_kW': 0.0,
            'total_hot_duty_kW': 0.0, 'total_cold_duty_kW': 0.0,
        }

    # Heat-surplus artefact: when min_heating = 0 and the cascade minimum sits at
    # the starting boundary, the algorithm reports the highest stream temperature
    # as the "pinch". There is no internal bottleneck — suppress the number.
    if pinch['minimum_heating_kW'] == 0.0 and pinch.get('pinch_temperature_C') is not None:
        internal_zero = any(
            iv.get('cascade_out_kW', 1.0) < 1e-3 for iv in pinch.get('intervals', [])
        )
        if not internal_zero:
            pinch['pinch_temperature_C'] = None

    # Carry the stream definitions on the result so callers can report them
    # without reaching back into the HeatRecoverySystem instance.
    pinch['hot_streams'] = [
        {'name': s.name, 'T_supply_C': s.T_supply_C,
         'T_target_C': s.T_target_C, 'duty_kW': s.heat_duty_kW}
        for s in hr.hot_streams
    ]
    pinch['cold_streams'] = [
        {'name': s.name, 'T_supply_C': s.T_supply_C,
         'T_target_C': s.T_target_C, 'duty_kW': s.heat_duty_kW}
        for s in hr.cold_streams
    ]

    # Surplus heat hot enough to charge the TES.
    #
    # `minimum_cooling_kW` is the whole rejected duty regardless of grade, and
    # most of it is far too cold to charge a store that has to deliver the
    # ~1000 C pyrolysis endotherm. Take only the segment of each hot stream above
    # TES_T_CHARGE_MIN_C, pro-rata on temperature span (constant cp per stream,
    # so duty is linear in temperature). Pinch analysis assumes appropriate
    # placement — cold demands are served from the coolest adequate source — so
    # the high-grade segment is genuinely uncommitted.
    #
    # At default config only the EAF off-gas qualifies, contributing its
    # 1650 -> 1020 C segment; DRI top-gas (450 C) contributes nothing.
    high_grade_kw = 0.0
    for s in pinch['hot_streams']:
        span = s['T_supply_C'] - s['T_target_C']
        if span <= 0 or s['T_supply_C'] <= TES_T_CHARGE_MIN_C:
            continue
        usable = s['T_supply_C'] - max(s['T_target_C'], TES_T_CHARGE_MIN_C)
        high_grade_kw += s['duty_kW'] * usable / span
    # Never more than what is actually rejected: heat already consumed by a cold
    # stream is not available to the store however hot it is.
    pinch['tes_chargeable_surplus_kW'] = min(
        high_grade_kw, max(pinch.get('minimum_cooling_kW', 0.0), 0.0)
    )
    return pinch


def tes_annual_heat_delivery(tes_capacity_mwh_th: float, heat_demand_mwh_yr: float) -> float:
    """Annual heat the TES can actually deliver, MWh/yr.

    Sink-limited: bounded by both the store's annual throughput and the demand.
    TES is sized as a *bridging buffer* (`tes_storage_hours x renewable_fraction`),
    not to carry annual load, so at default config this lands near a third of
    process heat demand. The remainder is the electric resistive heating load.
    """
    throughput = tes_capacity_mwh_th * TES_CYCLES_PER_YEAR * TES_DEPTH_OF_DISCHARGE
    return min(throughput * TES_EFFICIENCY_HEAT, max(heat_demand_mwh_yr, 0.0))


# How heat enters the methane-pyrolysis reactor. Decides whether TES can serve
# the endotherm at all.
#
#   'induction'     — Hazer's design. WO 2024/119237 heats the fluidised bed by
#                     induction: an AC coil drives current through the bed's
#                     conductive carbon. The endotherm is therefore an
#                     ELECTRICAL load at the moment of use; stored heat cannot
#                     reach it. TES serves only the DRI heat duty.
#   'heated_solids' — Pathak & McFarland (2024), Energy Fuels 38, 12576: a dense
#                     inert solid is drawn from the bed bottom, reheated outside
#                     the reactor and returned. Stored heat can reheat it, so
#                     TES serves the endotherm and the DRI duty alike. This was
#                     the model's only behaviour before 2026-12-21. The solids
#                     loop itself carries no separate CAPEX.
MP_HEATING_MODES = ('induction', 'heated_solids')


def split_process_heat(
    *,
    mp_heat_mwh_yr: float,
    dri_heat_mwh_yr: float,
    heat_recovered_mwh_yr: float,
    mp_heating_mode: str,
) -> Dict[str, float]:
    """Onsite process heat after recovery, split by what may serve it.

    Recovered heat is credited pro-rata to the two duties, so the split never
    changes the total. Returns MWh_th/yr:
      `tes_servable`   — heat TES may deliver (the store's sink);
      `induction_heat` — reactor heat that must arrive by induction (0 unless
                         mode is 'induction');
      `mp_onsite`, `dri_onsite` — each duty after its share of recovery.
    """
    if mp_heating_mode not in MP_HEATING_MODES:
        raise ValueError(
            f"mp_heating_mode must be one of {MP_HEATING_MODES}, got {mp_heating_mode!r}"
        )
    mp = max(mp_heat_mwh_yr, 0.0)
    dri = max(dri_heat_mwh_yr, 0.0)
    gross = mp + dri
    onsite = max(gross - max(heat_recovered_mwh_yr, 0.0), 0.0)
    keep = onsite / gross if gross > 0 else 0.0
    mp_onsite, dri_onsite = mp * keep, dri * keep
    if mp_heating_mode == 'induction':
        tes_servable, induction_heat = dri_onsite, mp_onsite
    else:
        tes_servable, induction_heat = onsite, 0.0
    return {
        'tes_servable': tes_servable,
        'induction_heat': induction_heat,
        'mp_onsite': mp_onsite,
        'dri_onsite': dri_onsite,
    }


def electric_process_heat_loads_kw(
    *,
    mp_heat_mwh_yr: float,
    dri_heat_mwh_yr: float,
    heat_recovered_mwh_yr: float,
    tes_capacity_mwh_th: float,
    operating_hours: float,
    mp_heating_mode: str,
    induction_efficiency: float,
) -> Dict[str, float]:
    """Process heat served by neither TES nor recovery, as electrical loads (kW_e).

    Two parts, both on the busbar and therefore split renewable/grid by
    `renewable_fraction`, billed for the grid share and carrying Scope-2:
      `induction_kw` — the reactor endotherm in 'induction' mode, drawn at
                       1 / `induction_efficiency` per unit of heat;
      `resistive_kw` — what the TES-servable duty still lacks after TES
                       delivers, at ~100 % (resistive).
    `total_kw` is their sum.
    """
    if not 0.0 < induction_efficiency <= 1.0:
        raise ValueError(f"induction_efficiency must be in (0, 1], got {induction_efficiency}")
    split = split_process_heat(
        mp_heat_mwh_yr=mp_heat_mwh_yr,
        dri_heat_mwh_yr=dri_heat_mwh_yr,
        heat_recovered_mwh_yr=heat_recovered_mwh_yr,
        mp_heating_mode=mp_heating_mode,
    )
    servable = split['tes_servable']
    resistive_mwh = max(servable - tes_annual_heat_delivery(tes_capacity_mwh_th, servable), 0.0)
    induction_mwh = split['induction_heat'] / induction_efficiency
    to_kw = 1000.0 / operating_hours if operating_hours else 0.0
    return {
        'induction_kw': induction_mwh * to_kw,
        'resistive_kw': resistive_mwh * to_kw,
        'total_kw': (induction_mwh + resistive_mwh) * to_kw,
    }


# Energy-balance node identifiers. Index order is the Sankey draw order.
EB_RE_GEN, EB_GRID, EB_WASTE, EB_SUPPL, EB_TES = 0, 1, 2, 3, 4
EB_MP, EB_DRI, EB_EAF, EB_LOSS = 5, 6, 7, 8


def build_energy_balance(result: Dict[str, Any], cfg) -> Dict[str, Any]:
    """Reconciled delivered-energy balance for the integrated system.

    Emits a node/link graph in MWh/yr that a renderer can draw without doing any
    physics of its own. Internal nodes close: the sum of inbound links equals the
    sum of outbound links to within `closure_error_pct`.

    The graph is **cyclic by design**. Recovered waste heat leaves the DRI shaft
    and EAF and returns to process preheat, so `dri → waste_heat → dri` is a real
    loop and is emitted as such. Renderers must not assume a DAG. (An earlier
    revision cut the loop and drew recovered heat as an origin-less source, which
    is what a Sankey requires — it made the system's most interesting feature
    invisible.) The recycle is not double-counted as primary energy: gross heat
    demand is measured before recovery, and the recovered quantity appears once as
    an outflow from the consumers and once as an inflow to them.

    Scope is **delivered energy** (heat + electricity). Feedstock CH4 chemical
    energy (`ng_energy_mwh_yr`, ~5x the whole delivered-energy system) is
    deliberately excluded — it is a chemical input to pyrolysis, not a delivered
    energy flow, and including it would compress every other flow to invisibility.
    It is reported separately as `feedstock_ch4_mwh_yr` for captioning.

    One convention worth stating because it is a judgement call, not physics:
    supply is allocated across consumers pro-rata by demand. The model has no
    temporal resolution, so there is no basis for a merit order within a year.

    `supplementary_heat_mwh_yr` is the process heat demand that neither TES nor
    waste-heat recovery covers. The model does not currently attribute this to a
    fuel or a meter — see `notes` on the returned dict.
    """
    ef = result['energy_flows']
    hours = cfg.operating_hours

    # ── Supply side ───────────────────────────────────────────────────────
    # `renewable_mwh_yr` is TOTAL renewable generation — consumer loads plus TES
    # charging (controller Step 8). Carve the charging leg off here so what is
    # left can be split pro-rata across consumers; feeding the gross figure into
    # the pro-rata would hand every consumer a slice of the store's energy and
    # leave no sink for it.
    #
    # Derived by subtraction rather than read from `renewable_load_mwh_yr` so it
    # stays exact after section 2c revises `renewable_mwh_yr` downward for TPV
    # displacement — 2c does not revise the load-only key.
    re_gen_mwh    = max(ef.get('renewable_mwh_yr', 0.0), 0.0)   # gross RE busbar
    grid_mwh      = max(ef.get('grid_mwh_yr', 0.0), 0.0)        # gross grid busbar
    tes_charge_mwh = max(ef.get('tes_charge_mwh_yr', 0.0), 0.0)  # ELECTRICAL leg only
    # High-grade surplus that charges the store directly instead of being
    # rejected (controller Step 6c). It is a heat flow, so it never touches the
    # busbar — but the store is charged by it and the node has to see it, or TES
    # inflow falls short of what it delivers and the balance stops closing.
    tes_charge_surplus_mwh = max(ef.get('tes_charge_from_surplus_mwh_yr', 0.0), 0.0)

    # TES charging is assigned wholly to renewables — it absorbs surplus that
    # would otherwise be curtailed, so the grid leg is structurally zero. It is
    # still emitted as a link so the topology is right if that basis is ever
    # revisited, and so renderers cannot assume a single inbound leg.
    re_to_tes   = min(tes_charge_mwh, re_gen_mwh)
    grid_to_tes = min(tes_charge_mwh - re_to_tes, grid_mwh)
    re_direct_mwh   = re_gen_mwh - re_to_tes      # RE serving consumer loads
    grid_direct_mwh = grid_mwh - grid_to_tes      # grid serving consumer loads

    tes_heat_out_mwh = max(ef.get('tes_heat_delivered_mwh_yr', 0.0), 0.0)
    tes_elec_out_mwh = max(ef.get('tes_elec_delivered_mwh_yr', 0.0), 0.0)
    # Round-trip loss plus any charged-but-uncycled energy. Measured against
    # EVERYTHING that went in, electrical and surplus heat alike.
    tes_charge_total_mwh = tes_charge_mwh + tes_charge_surplus_mwh
    tes_loss_mwh = max(
        tes_charge_total_mwh - tes_heat_out_mwh - tes_elec_out_mwh, 0.0
    )

    waste_heat_mwh = max(result.get('pinch', {}).get('recovery_kw', 0.0) * hours / 1000.0, 0.0)

    # ── Demand side ───────────────────────────────────────────────────────
    mp_heat_mwh  = max(ef.get('methane_pyrolysis_endotherm_mwh_yr', 0.0), 0.0)
    dri_heat_mwh = max(ef.get('dri_net_heat_kw', 0.0) * hours / 1000.0, 0.0)
    gross_heat_mwh = mp_heat_mwh + dri_heat_mwh

    eaf_elec_mwh = max(ef.get('eaf_elec_mwh_yr', 0.0), 0.0)
    mp_aux_mwh   = max(ef.get('mp_aux_elec_mwh_yr', 0.0), 0.0)
    dri_aux_mwh  = max(ef.get('dri_aux_elec_mwh_yr', 0.0), 0.0)

    # Heat demand not met by TES or recovery. Floored at zero; if TES is
    # oversized past the heat sink the surplus already leaves as TPV or loss.
    suppl_heat_mwh = max(gross_heat_mwh - tes_heat_out_mwh - waste_heat_mwh, 0.0)

    # When `electrify_process_heat` is on, that residual is a real electrical
    # load: it draws from the same renewable/grid mix as every other load and
    # converts to heat resistively (~100% efficient, so in == out and the node
    # closes). When off, it stays an origin-less "supplementary" source with no
    # cost — the pre-2026-07-26 behaviour, kept only for comparison.
    electric_heat_mwh = max(ef.get('process_heat_elec_mwh_yr', 0.0), 0.0)
    electrified = electric_heat_mwh > 0.0
    total_elec_mwh = eaf_elec_mwh + mp_aux_mwh + dri_aux_mwh + electric_heat_mwh

    # ── Allocation ────────────────────────────────────────────────────────
    heat_share = {
        EB_MP:  mp_heat_mwh / gross_heat_mwh if gross_heat_mwh > 0 else 0.0,
        EB_DRI: dri_heat_mwh / gross_heat_mwh if gross_heat_mwh > 0 else 0.0,
    }
    elec_share = {
        EB_EAF: eaf_elec_mwh / total_elec_mwh if total_elec_mwh > 0 else 0.0,
        EB_MP:  mp_aux_mwh / total_elec_mwh if total_elec_mwh > 0 else 0.0,
        EB_DRI: dri_aux_mwh / total_elec_mwh if total_elec_mwh > 0 else 0.0,
    }
    if electrified:
        elec_share[EB_SUPPL] = electric_heat_mwh / total_elec_mwh

    links: list[dict] = []

    def _link(src: int, tgt: int, value: float, label: str) -> None:
        if value > 0.0:
            links.append({'source': src, 'target': tgt, 'value_mwh_yr': value, 'label': label})

    # The recycle loop: recovered heat physically originates in the DRI top-gas
    # and EAF off-gas streams. Split pro-rata by each unit's recoverable
    # availability, scaled so the two legs sum to exactly what pinch recovers.
    dri_avail = max(ef.get('dri_waste_heat_recovered_kw', 0.0), 0.0)
    eaf_avail = max(ef.get('eaf_waste_heat_kw', 0.0), 0.0)
    avail_tot = dri_avail + eaf_avail
    # Surplus charging is a second recycle leg, routed through the recovery node
    # rather than drawn straight from the EAF. Recovery is the node the balance
    # already treats as a legitimate re-supply of internal energy; hanging it off
    # the EAF would make a sink appear to emit supply and `test_supply_equals_demand`
    # would fail by exactly this quantity. Grade-bounded to >= TES_T_CHARGE_MIN_C
    # upstream, so it is EAF off-gas only — hence it joins the EAF leg rather than
    # being split pro-rata.
    #
    # Emitted as ONE link per node pair, not a parallel second edge: consumers
    # that key on (source, target) would silently keep only the last one.
    if avail_tot > 0 and waste_heat_mwh > 0:
        _link(EB_DRI, EB_WASTE, waste_heat_mwh * dri_avail / avail_tot,
              'DRI top-gas → heat recovery')
        _link(EB_EAF, EB_WASTE,
              waste_heat_mwh * eaf_avail / avail_tot + tes_charge_surplus_mwh,
              'EAF off-gas → heat recovery & TES charging'
              if tes_charge_surplus_mwh > 0 else 'EAF off-gas → heat recovery')
    elif tes_charge_surplus_mwh > 0:
        _link(EB_EAF, EB_WASTE, tes_charge_surplus_mwh, 'EAF off-gas → TES charging')
    _link(EB_WASTE, EB_TES, tes_charge_surplus_mwh, 'Recovered heat → TES charging')

    _link(EB_RE_GEN, EB_TES, re_to_tes, 'Renewable → TES charging')
    _link(EB_GRID, EB_TES, grid_to_tes, 'Grid → TES charging')
    for tgt, frac in elec_share.items():
        _link(EB_RE_GEN, tgt, re_direct_mwh * frac, 'Renewable → electricity')
        _link(EB_GRID, tgt, grid_direct_mwh * frac, 'Grid → electricity')
        _link(EB_TES, tgt, tes_elec_out_mwh * frac, 'TES → electricity (TPV)')
    # Where TES heat and electric heat land depends on how the reactor is heated.
    # 'heated_solids': both split pro-rata by duty, as recovered heat always is.
    # 'induction': TES heat can reach only the DRI; the reactor receives its
    # induction heat; the resistive remainder tops up the DRI. Induction heat is
    # the reactor's duty after its share of recovery — the same split the
    # controller sized the load on — and coil/converter losses go to EB_LOSS so
    # the electric-heating node still closes.
    induction_elec_mwh = max(ef.get('mp_induction_elec_mwh_yr', 0.0), 0.0)
    if induction_elec_mwh > 0.0:
        induction_heat_mwh = split_process_heat(
            mp_heat_mwh_yr=mp_heat_mwh,
            dri_heat_mwh_yr=dri_heat_mwh,
            heat_recovered_mwh_yr=waste_heat_mwh,
            mp_heating_mode='induction',
        )['induction_heat']
        induction_heat_mwh = min(induction_heat_mwh, suppl_heat_mwh)
        tes_heat_to = {EB_DRI: tes_heat_out_mwh}
        suppl_heat_to = {
            EB_MP: induction_heat_mwh,
            EB_DRI: max(suppl_heat_mwh - induction_heat_mwh, 0.0),
        }
        induction_loss_mwh = max(induction_elec_mwh - induction_heat_mwh, 0.0)
    else:
        tes_heat_to = {t: tes_heat_out_mwh * f for t, f in heat_share.items()}
        suppl_heat_to = {t: suppl_heat_mwh * f for t, f in heat_share.items()}
        induction_loss_mwh = 0.0
    for tgt, frac in heat_share.items():
        _link(EB_TES, tgt, tes_heat_to.get(tgt, 0.0), 'TES → process heat')
        _link(EB_WASTE, tgt, waste_heat_mwh * frac, 'Recovered waste heat → process')
        _link(EB_SUPPL, tgt, suppl_heat_to.get(tgt, 0.0),
              'Electric process heating → process' if electrified
              else 'Supplementary heat → process')
    _link(EB_TES, EB_LOSS, tes_loss_mwh, 'TES round-trip loss & uncycled charge')
    _link(EB_SUPPL, EB_LOSS, induction_loss_mwh, 'Induction heating loss')

    # `id` is the stable key renderers style and lay out against — never match on
    # `label`, which is display text and will change.
    nodes = [
        {'index': EB_RE_GEN, 'id': 'renewable',     'label': 'Renewable generation',  'kind': 'source'},
        {'index': EB_GRID,   'id': 'grid',          'label': 'Grid import',           'kind': 'source'},
        {'index': EB_WASTE,  'id': 'waste_heat',    'label': 'Recovered waste heat',  'kind': 'recycle'},
        {'index': EB_SUPPL,
         'id': 'electric_heat' if electrified else 'supplementary',
         'label': 'Electric process heating' if electrified else 'Supplementary heat',
         'kind': 'converter' if electrified else 'unattributed'},
        {'index': EB_TES,    'id': 'tes',           'label': 'TES (solid graphite)',  'kind': 'storage'},
        {'index': EB_MP,     'id': 'mp',            'label': 'Methane pyrolysis',     'kind': 'sink'},
        {'index': EB_DRI,    'id': 'dri',           'label': 'DRI shaft',             'kind': 'sink'},
        {'index': EB_EAF,    'id': 'eaf',           'label': 'EAF',                   'kind': 'sink'},
        {'index': EB_LOSS,   'id': 'tes_loss',      'label': 'TES losses',            'kind': 'loss'},
    ]

    # ── Closure check — the contract this whole structure exists to keep ──
    inflow = {n['index']: 0.0 for n in nodes}
    outflow = {n['index']: 0.0 for n in nodes}
    for lk in links:
        outflow[lk['source']] += lk['value_mwh_yr']
        inflow[lk['target']] += lk['value_mwh_yr']

    # Internal nodes are pass-throughs and must balance: TES (charge in, heat +
    # electricity + loss out) and the heat-recovery network (recovered in,
    # returned to preheat out). Sources and consumers are terminal by definition.
    # Electric resistive heating is a converter (electricity in, heat out at ~100%)
    # and must close too — but only once electrified; unattributed heat has no
    # inflow by construction.
    internal = (EB_TES, EB_WASTE) + ((EB_SUPPL,) if electrified else ())
    scale = max(gross_heat_mwh + total_elec_mwh, 1.0)
    closure = {
        n['label'].replace('\n', ' '): 100.0 * (inflow[n['index']] - outflow[n['index']]) / scale
        for n in nodes if n['index'] in internal
    }
    closure_error_pct = max((abs(v) for v in closure.values()), default=0.0)

    return {
        'nodes': nodes,
        'links': links,
        'units': 'MWh/yr',
        # Both are GROSS busbar totals — each includes whatever share of TES
        # charging it supplies. Keeping them gross is what makes
        # "primary supply == renewable + grid" hold against the link sums.
        're_generation_mwh_yr': re_gen_mwh,
        'grid_mwh_yr': grid_mwh,
        'tes_charge_mwh_yr': tes_charge_mwh,
        'tes_charge_renewable_mwh_yr': re_to_tes,
        'tes_charge_grid_mwh_yr': grid_to_tes,
        # Charged by high-grade surplus instead of electricity — a heat flow, so
        # it never reaches the busbar and is excluded from the three keys above.
        'tes_charge_surplus_mwh_yr': tes_charge_surplus_mwh,
        'tes_charge_total_mwh_yr': tes_charge_total_mwh,
        'waste_heat_recovered_mwh_yr': waste_heat_mwh,
        'gross_heat_demand_mwh_yr': gross_heat_mwh,
        # Consumer demand only — the pro-rata denominator, and the closure
        # `scale`. `total_elec_demand_mwh_yr` here matches the controller key of
        # the same name and additionally carries TES charging.
        'consumer_elec_demand_mwh_yr': total_elec_mwh,
        'total_elec_demand_mwh_yr': total_elec_mwh + tes_charge_mwh,
        'tes_heat_delivered_mwh_yr': tes_heat_out_mwh,
        'tes_elec_delivered_mwh_yr': tes_elec_out_mwh,
        'tes_loss_mwh_yr': tes_loss_mwh,
        'supplementary_heat_mwh_yr': suppl_heat_mwh,
        # Electricity drawn for induction minus the heat it puts into the bed.
        # Zero in 'heated_solids' mode, where all electric heat is resistive.
        'induction_loss_mwh_yr': induction_loss_mwh,
        'electric_process_heat_mwh_yr': electric_heat_mwh,
        'process_heat_electrified': electrified,
        'feedstock_ch4_mwh_yr': max(ef.get('ng_energy_mwh_yr', 0.0), 0.0),
        'closure_by_node_pct': closure,
        'closure_error_pct': closure_error_pct,
        'notes': [
            'Feedstock CH4 chemical energy is excluded — delivered energy only.',
            'Recovered waste heat is an internal recycle drawn as a source, not primary energy.',
            'Supply is allocated across consumers pro-rata by demand (no temporal resolution).',
            'TES charging is an electrical load inside total_elec_demand_mwh_yr. It is '
            'assigned wholly to renewables — a thermal battery absorbs surplus that would '
            'otherwise be curtailed — so it carries no grid purchase and no Scope-2, and '
            'the grid/renewable split is billed on consumer_elec_demand_mwh_yr.',
            (
                'Process heat not covered by TES or recovery is supplied by direct electric '
                'resistive heating: it is part of total_elec_demand_mwh_yr, splits '
                'renewable/grid by renewable_fraction, and is fully costed.'
                if electrified else
                'supplementary_heat_mwh_yr is not attributed to a fuel and is NOT included in '
                'total_elec_demand_mwh_yr — it is UNCOSTED. Set '
                'IntegratedSystemConfig.electrify_process_heat=True to cost it.'
            ),
        ],
    }


def run_dcf(ec: dict, cfg, steel_tpy: float,
            steel_revenue_usd_yr: Optional[float] = None) -> CashflowAnalysis:
    """Build the project DCF from a result's economics block.

    Single definition shared by `enhance_result` (NPV/IRR/payback) and
    `analysis/breakeven.py` (after-tax break-even price), so both see the same
    cash-flow basis. `steel_revenue_usd_yr` overrides steel sales (A$/yr).

    Basis, as built (review item 3, open): 2 construction years inside the
    project life, 2 %/yr escalation on revenue and OPEX, 30 % tax with no
    loss carry-forward, 10-year straight-line depreciation, 5 % working
    capital, 10 % salvage — discounted at `cfg.discount_rate`, which is
    labelled real. LCOP uses a real annuity with none of these.
    """
    disc_rate = getattr(cfg, 'discount_rate', DISCOUNT_RATE)
    life_years = getattr(cfg, 'project_life_years', PROJECT_LIFETIME_YEARS)
    cf_params = CashflowParameters(
        project_life_years=life_years,
        construction_years=2,
        discount_rate=disc_rate,
        tax_rate=0.30,
        depreciation_years=10,
        working_capital_percent=0.05,
    )
    if steel_revenue_usd_yr is None:
        steel_revenue_usd_yr = ec['steel_revenue_usd_m_yr'] * 1e6
    cf_engine = CashflowAnalysis(cf_params)
    cf_engine.generate_cashflow(
        capex=ec['total_capex_usd_m'] * 1e6,
        annual_revenue=steel_revenue_usd_yr,
        annual_opex=ec['total_opex_usd_m_yr'] * 1e6,
        annual_production=steel_tpy,
        byproduct_revenue=(
            ec['graphite_revenue_usd_m_yr'] + ec['carbon_credit_revenue_usd_m_yr']
        ) * 1e6,
    )
    return cf_engine


def enhance_result(result: Dict[str, Any], cfg) -> Dict[str, Any]:
    """Mutate `result` in-place with enhanced-analysis keys and return it.

    Idempotent by short-circuit, not by construction. Section 2c rewrites the
    renewable/grid split and LCOP for TES electricity displacement; running it
    twice deducts the displacement twice, which is silent at default config
    (TPV output is zero until `tes_oversize_factor` > 1) and materially wrong
    above it. Guard rather than trust callers.
    """
    if result.get('_enhanced'):
        return result
    result['_enhanced'] = True

    mf = result['mass_flows']
    ef = result['energy_flows']
    ec = result['economics']
    ga = result['graphite_allocation']

    operating_hours = cfg.operating_hours
    steel_tpy = mf['steel_tpy']

    # ------------------------------------------------------------------
    # 1. Pinch analysis — shared stream definitions (see build_process_pinch)
    # ------------------------------------------------------------------
    pinch = build_process_pinch(
        dri_waste_heat_kw=ef.get('dri_waste_heat_kw', 0.0),
        eaf_elec_kw=ef['eaf_elec_kw'],
        iron_ore_tpy=mf['iron_ore_tpy'],
        ch4_feed_tpy=mf['ch4_feed_tpy'],
        operating_hours=operating_hours,
    )
    # The controller's figure, from the plant energy balance (see
    # methane_pyrolysis_endotherm_duty_kw) — not recomputed here.
    methane_pyrolysis_endotherm_kw = ef['hazer_thermal_kw']
    methane_pyrolysis_endotherm_mwh_yr = (
        methane_pyrolysis_endotherm_kw * operating_hours / 1000.0
    )

    hr_recovery_kw     = pinch['heat_recovery_potential_kW']
    hr_recovery_mwh_yr = hr_recovery_kw * operating_hours / 1000.0

    # Process-to-process recovery value: natural-gas cost displaced.
    # 1 kWh_th = 0.003 600 GJ  →  $/GJ × 0.0036 = $/kWh_th
    ng_price_per_kwh_th = cfg.ng_price_usd_per_gj * 0.0036
    process_recovery_savings_usd_yr = hr_recovery_mwh_yr * 1000.0 * ng_price_per_kwh_th

    # TES heat saving: the counterfactual for TES-delivered heat is direct
    # electric resistive heating, whose only OPEX is the grid share of its
    # electricity — TES charging itself is assigned wholly to renewables and
    # carries no grid purchase. So the saving is exactly the grid OPEX that TES
    # displaces. Computed in section 2, once dispatch is known.
    #
    # Rebased 2026-07-26 from the FULL MP endotherm to the heat TES actually
    # delivers. The old basis credited a saving on the whole 31.8 GWh/yr endotherm
    # against a spot purchase that was never booked anywhere — process heat had no
    # cost line at all. Only genuinely TES-supplied heat earns the credit.
    elec_price_usd_per_kwh = cfg.electricity_price_usd_per_mwh / 1000.0
    endotherm_tes_saving_usd_yr = 0.0   # set in section 2 once dispatch is known

    # Initial savings (process recovery + endotherm TES).
    hr_savings_usd_yr = process_recovery_savings_usd_yr + endotherm_tes_saving_usd_yr

    _heat_surplus = pinch['pinch_temperature_C'] is None and pinch['minimum_heating_kW'] == 0.0
    _surplus_kw   = pinch['minimum_cooling_kW']  # residual hot heat after all cold demands met
    _surplus_available_mwh_yr = (
        _surplus_kw * operating_hours / 1000.0 if _heat_surplus else 0.0
    )

    result['pinch'] = {
        'pinch_temperature_C':              pinch['pinch_temperature_C'],
        'heat_surplus':                     _heat_surplus,
        'surplus_heat_kw':                  _surplus_kw if _heat_surplus else 0.0,
        'pinch_label': (
            "No internal pinch — system heat-surplus throughout"
            if _heat_surplus else
            f"{pinch['pinch_temperature_C']:.0f}°C"
        ),
        'min_heating_kw':                   pinch['minimum_heating_kW'],
        'min_cooling_kw':                   pinch['minimum_cooling_kW'],
        # The part of the rejected duty hot enough to charge the store
        # (>= TES_T_CHARGE_MIN_C). Far smaller than `min_cooling_kw`, because
        # most rejected heat is low-grade — see build_process_pinch.
        'tes_chargeable_surplus_kw':        pinch.get('tes_chargeable_surplus_kW', 0.0),
        'recovery_kw':                      hr_recovery_kw,
        'recovery_mwh_yr':                  hr_recovery_mwh_yr,
        'total_hot_duty_kw':                pinch['total_hot_duty_kW'],
        'total_cold_duty_kw':               pinch['total_cold_duty_kW'],
        'methane_pyrolysis_endotherm_kw':   methane_pyrolysis_endotherm_kw,
        'methane_pyrolysis_endotherm_mwh_yr':   methane_pyrolysis_endotherm_mwh_yr,
        'process_recovery_savings_usd_yr':  process_recovery_savings_usd_yr,
        'endotherm_tes_saving_usd_yr':      endotherm_tes_saving_usd_yr,
        'heat_recovery_savings_usd_yr':     hr_savings_usd_yr,
        'hot_streams':                      pinch.get('hot_streams', []),
        'cold_streams':                     pinch.get('cold_streams', []),
    }

    # ------------------------------------------------------------------
    # 2. TES: power rating in MW, demand-sized capacity, merit dispatch
    # ------------------------------------------------------------------
    # Power rating: peak thermal discharge must equal the process heat duty
    # (otherwise TES can't keep the process hot during an RE lull).
    tes_process_heat_kw = ef.get('tes_process_heat_kw', 0.0)
    tes_thermal_power_mw = tes_process_heat_kw / 1000.0
    # TPV electrical output scales with TPV conversion efficiency vs heat eff
    tes_elec_power_mw = (
        tes_thermal_power_mw * (TES_EFFICIENCY_ELECTRICITY / TES_EFFICIENCY_HEAT)
    )
    # Discharge duration = capacity_mwh / thermal_power_mw
    tes_capacity_mwh = ef.get('tes_capacity_mwh_th', 0.0)
    tes_discharge_hours = (
        tes_capacity_mwh / tes_thermal_power_mw if tes_thermal_power_mw > 0 else 0.0
    )

    # Expose endotherm as an energy-flow key so UI pages can display it
    ef['methane_pyrolysis_endotherm_kw']      = methane_pyrolysis_endotherm_kw
    ef['methane_pyrolysis_endotherm_mwh_yr']  = methane_pyrolysis_endotherm_mwh_yr

    # The heat TES may serve — the same split the controller used to size the
    # electric heating loads, so the two cannot drift. In 'heated_solids' mode
    # it is the endotherm plus the DRI duty, net of recovery; in 'induction'
    # mode the endotherm arrives electrically and only the DRI share remains.
    dri_annual_mwh = (
        ef.get('dri_net_heat_kw', 0.0) * operating_hours / 1000
    )
    onsite_heat_demand_mwh = split_process_heat(
        mp_heat_mwh_yr=methane_pyrolysis_endotherm_mwh_yr,
        dri_heat_mwh_yr=dri_annual_mwh,
        heat_recovered_mwh_yr=hr_recovery_mwh_yr,
        mp_heating_mode=cfg.mp_heating_mode,
    )['tes_servable']
    # Onsite electricity sink for TES dispatch via TPV (η ≈ 35%).
    # Includes EAF + MP plant aux (PSA, site aux, H₂ compression) + DRI aux
    # so the merit-dispatch step can route any residual TES throughput
    # (after the heat sink is filled) to these auxiliary loads.
    onsite_elec_demand_mwh = (
        ef.get('eaf_elec_mwh_yr', 0.0)
        + ef.get('mp_aux_elec_mwh_yr', 0.0)
        + ef.get('dri_aux_elec_mwh_yr', 0.0)
    )
    cycles_per_year = TES_CYCLES_PER_YEAR
    dod = TES_DEPTH_OF_DISCHARGE
    tes_demand_sized_mwh = (
        onsite_heat_demand_mwh / (cycles_per_year * dod * TES_EFFICIENCY_HEAT)
        if onsite_heat_demand_mwh > 0 else 0.0
    )

    # Sink-limited merit dispatch on the ACTUAL (duration-sized) TES.
    # Uses the same helper the controller used to size the resistive-heating load,
    # so the two views of "how much heat does TES actually deliver" cannot drift.
    capacity_throughput_mwh = tes_capacity_mwh * cycles_per_year * dod
    heat_delivered_mwh = tes_annual_heat_delivery(tes_capacity_mwh, onsite_heat_demand_mwh)

    # Complete the rebased TES heat credit now that dispatch is known (see the
    # note in section 1).
    #
    # Basis is the ACTUAL avoided cost, not a notional discount on spot. With
    # process heat electrified, the counterfactual for TES-delivered heat is
    # electric resistive heating, whose only OPEX is the grid share of its
    # electricity — the renewable share carries CAPEX, already in the RE build,
    # either way. So the saving is exactly the grid OPEX that TES displaces.
    #
    # The previous `x elec_price x 0.75` basis would credit $2.65M/yr here, more
    # than the entire $1.42M/yr OPEX increase electrification adds — the model
    # would charge for the heat and hand back more than it charged.
    endotherm_tes_saving_usd_yr = (
        heat_delivered_mwh * (1.0 - cfg.renewable_fraction)
        * cfg.electricity_price_usd_per_mwh
    )
    hr_savings_usd_yr += endotherm_tes_saving_usd_yr
    result['pinch']['endotherm_tes_saving_usd_yr'] = endotherm_tes_saving_usd_yr
    input_for_heat = heat_delivered_mwh / TES_EFFICIENCY_HEAT if TES_EFFICIENCY_HEAT else 0.0
    residual_capacity_mwh = max(capacity_throughput_mwh - input_for_heat, 0.0)
    elec_delivered_mwh = min(
        residual_capacity_mwh * TES_EFFICIENCY_ELECTRICITY,
        onsite_elec_demand_mwh,
    )
    input_for_elec = (
        elec_delivered_mwh / TES_EFFICIENCY_ELECTRICITY
        if TES_EFFICIENCY_ELECTRICITY else 0.0
    )
    actual_throughput_mwh = input_for_heat + input_for_elec
    actual_heat_fraction = (
        input_for_heat / actual_throughput_mwh if actual_throughput_mwh > 0 else 1.0
    )
    utilization_pct = (
        100.0 * actual_throughput_mwh / capacity_throughput_mwh
        if capacity_throughput_mwh > 0 else 0.0
    )

    # TES economics (purely additive — doesn't touch controller's existing
    # TES CAPEX which remains in `economics.capex_tes_usd_m`).
    heat_revenue = heat_delivered_mwh * 1000 * 0.05
    elec_revenue = elec_delivered_mwh * 1000 * 0.10
    tes_capex_usd = ec.get('capex_tes_usd_m', 0.0) * 1e6
    tes_om_usd_yr = tes_capex_usd * OPEX_MAINTENANCE_FRACTION
    tes_net_revenue_usd_yr = heat_revenue + elec_revenue - tes_om_usd_yr
    tes_payback_years = (
        tes_capex_usd / tes_net_revenue_usd_yr
        if tes_net_revenue_usd_yr > 0 else float('inf')
    )

    ef['tes_thermal_power_mw']        = tes_thermal_power_mw
    ef['tes_elec_power_mw']           = tes_elec_power_mw
    ef['tes_discharge_hours']         = tes_discharge_hours
    ef['tes_demand_sized_capacity_mwh'] = tes_demand_sized_mwh
    ef['onsite_heat_demand_mwh_yr']   = onsite_heat_demand_mwh
    ef['onsite_elec_demand_mwh_yr']   = onsite_elec_demand_mwh
    ef['tes_throughput_mwh_yr']       = actual_throughput_mwh
    ef['tes_heat_delivered_mwh_yr']   = heat_delivered_mwh
    ef['tes_elec_delivered_mwh_yr']   = elec_delivered_mwh
    ef['tes_utilization_pct']         = utilization_pct

    # ------------------------------------------------------------------
    # 2c. TES electricity output displaces grid imports.
    #
    # Operationally, TES discharges during low-renewable periods (overnight
    # solar gaps, wind lulls) — which are exactly the periods when grid
    # imports would otherwise be required. So TES electricity output
    # substitutes against grid first (most valuable), then against direct
    # renewable consumption only after grid is fully displaced.
    #
    # Without this step the controller's `grid_mwh_yr = total_elec_demand
    # × (1 - renewable_fraction)` is a fixed slice that never benefits from
    # TES dispatch — and oversizing TES adds CAPEX with no corresponding
    # OPEX or Scope-2 emissions saving. With this step, the LCOP correctly
    # reflects the TES-vs-grid trade-off the user is sizing for.
    # ------------------------------------------------------------------
    grid_mwh_before = ef.get('grid_mwh_yr', 0.0)
    grid_displaced_mwh = min(elec_delivered_mwh, grid_mwh_before)
    re_direct_displaced_mwh = max(elec_delivered_mwh - grid_displaced_mwh, 0.0)

    grid_mwh_after = grid_mwh_before - grid_displaced_mwh
    re_direct_after = max(ef.get('renewable_mwh_yr', 0.0) - re_direct_displaced_mwh, 0.0)

    elec_cost_savings_usd_yr = grid_displaced_mwh * cfg.electricity_price_usd_per_mwh
    grid_emissions_savings_tpy = (
        grid_displaced_mwh * cfg.grid_emissions_kg_co2_per_mwh / 1000.0
    )

    # Update energy_flows
    ef['grid_mwh_yr']                       = grid_mwh_after
    ef['renewable_mwh_yr']                  = re_direct_after
    ef['tes_grid_displacement_mwh_yr']      = grid_displaced_mwh
    ef['tes_re_direct_displacement_mwh_yr'] = re_direct_displaced_mwh

    # Update economics — grid OPEX drops, net cost drops, LCOP drops
    if elec_cost_savings_usd_yr > 0:
        ec['elec_cost_usd_m_yr']      -= elec_cost_savings_usd_yr / 1e6
        ec['total_opex_usd_m_yr']     -= elec_cost_savings_usd_yr / 1e6
        ec['net_cost_usd_m_yr']       -= elec_cost_savings_usd_yr / 1e6
        ec['LCOP_steel_usd_per_t']    -= elec_cost_savings_usd_yr / cfg.steel_tpy
        ec['tes_elec_grid_savings_usd_m_yr'] = elec_cost_savings_usd_yr / 1e6
    else:
        ec['tes_elec_grid_savings_usd_m_yr'] = 0.0

    # Update emissions — grid Scope-2 falls
    em = result.get('emissions', {})
    if em and grid_emissions_savings_tpy > 0:
        em['grid_emissions_tpy'] = max(
            em.get('grid_emissions_tpy', 0.0) - grid_emissions_savings_tpy, 0.0
        )
        # Recompute combined intensity (Scope-1 + Scope-2)
        eaf_scope1 = em.get('eaf_scope1_co2_tpy', 0.0)
        em['emissions_intensity_kg_co2_per_t_steel'] = (
            (eaf_scope1 + em['grid_emissions_tpy']) * 1000 / cfg.steel_tpy
            if cfg.steel_tpy > 0 else 0.0
        )
        # Cradle-to-gate (adds upstream pellet emissions on top)
        if 'pellet_upstream_kg_co2_per_t_steel' in em:
            em['cradle_to_gate_kg_co2_per_t_steel'] = (
                em['emissions_intensity_kg_co2_per_t_steel']
                + em['pellet_upstream_kg_co2_per_t_steel']
                + em.get('ng_upstream_kg_co2_per_t_steel', 0.0)
            )
        # Keep the headline reduction on the same (cradle-to-gate) figure, so it
        # agrees with the goods table and the dashboards after TES displacement.
        # Carbon-credit revenue was fixed in the controller and is not re-run.
        if 'bfbof_baseline_emissions_tpy' in em:
            em['emission_reduction_tpy'] = (
                em['bfbof_baseline_emissions_tpy']
                - em.get('cradle_to_gate_kg_co2_per_t_steel', 0.0) * cfg.steel_tpy / 1000
            )
        em['tes_grid_emissions_savings_tpy'] = grid_emissions_savings_tpy

    # ------------------------------------------------------------------
    # 2b. TES charging assist — surplus hot gas displaces electrical charging.
    #
    # Modelled in the controller (Step 6c) as a heat flow that reduces
    # `tes_charge_elec_kw`, NOT as a dollar credit here. Replaced on 2026-08-09:
    # the old version credited `elec_price x 0.25` against a charging cost that
    # had no line item at all, was flat across renewable_fraction, still paid out
    # at 100% renewables where no grid cost exists, and was bounded in MWh_th
    # while priced in MWh_e. Physicalising it makes the saving fall out of the
    # energy balance — less electricity bought, smaller renewable build — and
    # scale correctly on its own.
    # ------------------------------------------------------------------
    tes_charging_assist_mwh_yr = ef.get('tes_charge_from_surplus_mwh_yr', 0.0)
    result['pinch']['surplus_available_mwh_yr']   = _surplus_available_mwh_yr
    result['pinch']['tes_charging_assist_mwh_yr'] = tes_charging_assist_mwh_yr
    result['pinch']['heat_recovery_savings_usd_yr'] = hr_savings_usd_yr

    result['tes_dispatch'] = {
        'heat_fraction':                  actual_heat_fraction,
        'elec_fraction':                  1 - actual_heat_fraction,
        'heat_revenue_usd_yr':            heat_revenue,
        'elec_revenue_usd_yr':            elec_revenue,
        'om_usd_yr':                      tes_om_usd_yr,
        'net_revenue_usd_yr':             tes_net_revenue_usd_yr,
        'payback_years':                  tes_payback_years,
        'charging_assist_mwh_yr':         tes_charging_assist_mwh_yr,
    }

    # ------------------------------------------------------------------
    # 3. Scope-1 CO2 breakdown — prefer authoritative EAF module value
    #    (ElectricArcFurnace computes CO2 from DRI + carbon stoichiometry).
    #    Fall back to the 50% oxidation approximation only if the controller
    #    did not surface eaf_co2_tpy (e.g. legacy result dicts).
    # ------------------------------------------------------------------
    carbon_to_eaf_tpy = ga.get('eaf_carbon_tpy', 0.0)
    authoritative_eaf_co2 = result.get('mass_flows', {}).get('eaf_co2_tpy')
    if authoritative_eaf_co2 is not None and authoritative_eaf_co2 > 0:
        scope1_co2_tpy = authoritative_eaf_co2
    else:
        scope1_co2_tpy = carbon_to_eaf_tpy * EAF_CARBON_OXIDATION_FRAC * (44 / 12)
    # Grid scope-2 already tracked in result['emissions'] — keep as-is
    result['emissions']['scope1_co2_tpy'] = scope1_co2_tpy
    result['emissions']['scope1_co2_kg_per_t_steel'] = (
        scope1_co2_tpy * 1000 / steel_tpy if steel_tpy else 0.0
    )
    co2_sequestered_tpy = (
        ga.get('tes_tpy', 0.0) + ga.get('battery_tpy', 0.0)
        + ga.get('commodity_tpy', 0.0)
    )
    result['emissions']['co2_sequestered_tpy'] = co2_sequestered_tpy
    result['emissions']['co2_equivalent_avoided_tpy'] = co2_sequestered_tpy * (44 / 12)

    # ------------------------------------------------------------------
    # 4. LCOH (commodity-credit) + LCOP_green (plant-by-plant) + LCOP_integrated
    #
    # All three metrics use the same CAPEX / OPEX as the controller's LCOP_steel,
    # so they are directly comparable — no parallel cost build-up needed.
    # ------------------------------------------------------------------
    # Read the financial basis off cfg, not the module constants. Using
    # DISCOUNT_RATE / PROJECT_LIFETIME_YEARS here froze EVERY lcoh_* variant at
    # 8% / 20 yr while LCOP (controller) and NPV both responded to the config —
    # so a 12% WACC run reported an unchanged $3.2854/kg alongside an LCOP that
    # had moved $120/t. Same defect as the DCF block, found 2026-08-05 by a page-1
    # reconciliation test. See docs/CHANGES.md.
    _lcoh_rate = getattr(cfg, 'discount_rate', DISCOUNT_RATE)
    _lcoh_life = getattr(cfg, 'project_life_years', PROJECT_LIFETIME_YEARS)
    crf = (
        (_lcoh_rate * (1 + _lcoh_rate) ** _lcoh_life)
        / ((1 + _lcoh_rate) ** _lcoh_life - 1)
        if _lcoh_rate > 0 else 1.0 / _lcoh_life
    )

    h2_needed_tpy      = mf['h2_for_dri_tpy']
    graphite_total_tpy = mf['graphite_total_tpy']
    h2_kg              = h2_needed_tpy * 1000   # kg/yr

    # ── Methane Pyrolysis-attributable annual costs (controller CAPEX as single source) ──
    #
    # The MP reactor carries its pro-rata share of EPCM and contingency. Without
    # this gross-up LCOH would be blind to the capital indirects that LCOP pays —
    # the two metrics would describe different capital stacks. `capex_direct_usd_m`
    # is the pre-indirects total, so the ratio is the uplift factor.
    _direct_total = ec.get('capex_direct_usd_m', ec['total_capex_usd_m'])
    _indirect_uplift = (
        ec['total_capex_usd_m'] / _direct_total if _direct_total > 0 else 1.0
    )
    methane_pyrolysis_capex_usd_m = ec['capex_mp_reactor_usd_m'] * _indirect_uplift
    ec['capex_mp_reactor_all_in_usd_m'] = methane_pyrolysis_capex_usd_m

    methane_pyrolysis_capex_ann = methane_pyrolysis_capex_usd_m * 1e6 * crf
    methane_pyrolysis_frac      = methane_pyrolysis_capex_usd_m / ec['total_capex_usd_m']
    # Pyrolysis O&M at its own rate (3 %) since 2026-12-21; pro-rata fallback
    # only for results built before per-unit O&M existed.
    methane_pyrolysis_om        = (ec['fixed_om_mp_reactor_usd_m_yr'] * 1e6
                                   if 'fixed_om_mp_reactor_usd_m_yr' in ec
                                   else ec['fixed_om_usd_m_yr'] * 1e6 * methane_pyrolysis_frac)
    methane_pyrolysis_ng_cost   = ec['ng_cost_usd_m_yr'] * 1e6
    methane_pyrolysis_catalyst  = ec.get('catalyst_cost_usd_m_yr', 0.0) * 1e6

    # MP plant electricity (PSA + compression + site aux) — full levelised cost.
    #
    # Two components:
    #   1. Renewable CAPEX share — allocated to the MP plant in two steps:
    #      (a) Only the fraction of RE capex that serves direct electricity demand
    #          is considered (capex_renewable is sized for electricity + TES
    #          charging combined; TES-charging RE capex is a system cost, not an
    #          MP plant cost).
    #      (b) Within the electricity-serving RE capex, MP's pro-rata share =
    #          mp_aux_elec / consumer_elec_demand (consumer, not TES-inclusive —
    #          see the denominator note below).
    #      Lower capex_renewable_usd_m_per_mw → lower mp_re_capex_ann → lower LCOH.
    #   2. Grid electricity OPEX — (1 − re_frac) of MP electricity at spot rate.
    #      Lower re_frac → more grid OPEX; higher elec_price → more grid OPEX.
    #   3. Electric process heating — the MP reactor's endothermic duty is part of
    #      the resistive-heating load, so MP carries its pro-rata share (by heat
    #      demand). Without this the pyrolysis plant would consume 950 °C reaction
    #      heat and never pay for it, and LCOH would be flat on renewable_fraction
    #      and electricity price for that duty.
    #      In 'induction' mode MP carries its whole induction load and none of the
    #      resistive top-up, which then serves only the DRI duty.
    _mp_heat_mwh = max(ef.get('methane_pyrolysis_endotherm_mwh_yr', 0.0), 0.0)
    _dri_heat_mwh = max(ef.get('dri_net_heat_kw', 0.0) * operating_hours / 1000.0, 0.0)
    _gross_heat = _mp_heat_mwh + _dri_heat_mwh
    _mp_resistive_share = (
        _mp_heat_mwh / _gross_heat
        if cfg.mp_heating_mode == 'heated_solids' and _gross_heat > 0 else 0.0
    )
    mp_process_heat_elec_mwh_yr = (
        ef.get('mp_induction_elec_mwh_yr', 0.0)
        + ef.get('process_heat_resistive_elec_mwh_yr', 0.0) * _mp_resistive_share
    )

    mp_elec_mwh_yr    = ef.get('mp_aux_elec_mwh_yr', 0.0) + mp_process_heat_elec_mwh_yr
    # CONSUMER demand is the right denominator, not `total_elec_demand_mwh_yr`.
    # Both are exported and they differ by TES charging; using the TES-inclusive
    # total here would shrink MP's share while `re_elec_share` below simultaneously
    # widens, and MP's allocated RE capex would move ~6% for what is meant to be a
    # pure accounting change. The two denominators must stay on the same basis.
    consumer_elec_mwh_yr = max(ef.get('consumer_elec_demand_mwh_yr', 1.0), 1.0)
    mp_elec_fraction  = mp_elec_mwh_yr / consumer_elec_mwh_yr  # MP's share of consumer demand
    ec['mp_process_heat_elec_mwh_yr'] = mp_process_heat_elec_mwh_yr

    # RE capacity is sized for both electricity supply and TES charging; only
    # the electricity-serving portion is attributed to MP plant LCOH. TES-charging
    # RE capex is a system cost, not an MP plant cost.
    #
    # Numerator is post-2c (TPV displacement reduces the RE actually drawn by
    # loads); denominator is the as-built generation the capex paid for, which 2c
    # does not revise. Mixing the two bases shifts LCOH at high renewable
    # fractions, where 2c starts displacing renewable rather than grid.
    _tes_charge_mwh   = max(ef.get('tes_charge_mwh_yr', 0.0), 0.0)
    re_for_elec_mwh   = max(ef.get('renewable_mwh_yr', 0.0) - _tes_charge_mwh, 0.0)
    re_total_gen_mwh  = max(
        ef.get('renewable_load_mwh_yr', 0.0) + _tes_charge_mwh, 1.0
    )
    re_elec_share     = re_for_elec_mwh / re_total_gen_mwh  # fraction of RE for electricity

    mp_re_capex_ann   = (ec.get('capex_renewable_usd_m', 0.0) * 1e6
                         * re_elec_share * mp_elec_fraction * crf)
    mp_grid_opex      = (mp_elec_mwh_yr * (1.0 - cfg.renewable_fraction)
                         * cfg.electricity_price_usd_per_mwh)
    methane_pyrolysis_elec = mp_re_capex_ann + mp_grid_opex
    ec['mp_elec_cost_usd_m_yr'] = methane_pyrolysis_elec / 1e6

    methane_pyrolysis_total_cost = (
        methane_pyrolysis_capex_ann
        + methane_pyrolysis_ng_cost
        + methane_pyrolysis_om
        + methane_pyrolysis_catalyst
        + methane_pyrolysis_elec
    )

    # ── Graphite price references ─────────────────────────────────────────────
    graphite_commodity_credit = graphite_total_tpy * PRICE_GRAPHITE_USD_PER_TONNE
    com_price_slider          = cfg.graphite_price_commodity_usd_per_t
    blended_graphite_revenue  = ec['graphite_revenue_usd_m_yr'] * 1e6

    # LCOG (internal, not surfaced): NG production cost per tonne graphite.
    # Represents what the integrated plant "spends" making each tonne of graphite.
    lcog_usd_per_t = (
        methane_pyrolysis_ng_cost / graphite_total_tpy
        if graphite_total_tpy > 0 else 0.0
    )

    # Graphite allocations
    alloc_tes_tpy = ga.get('tes_tpy', 0.0)

    lcoh_no_credit = methane_pyrolysis_total_cost / h2_kg if h2_kg else 0.0
    # Stable benchmark (constant $500/t) — does not move with sliders, by design
    lcoh_commodity = max(0.0, (methane_pyrolysis_total_cost - graphite_commodity_credit) / h2_kg) if h2_kg else 0.0
    # Slider-driven LCOH: MP cost net of full blended graphite revenue at current market prices
    lcoh_slider    = max(0.0, (methane_pyrolysis_total_cost - blended_graphite_revenue) / h2_kg) if h2_kg else 0.0

    # ── LCOP_steel is the stand-alone / market-price reference ───────────────
    # ec['LCOP_steel_usd_per_t'] (from system_controller) already accounts for
    # all graphite revenues at slider market prices — it IS the stand-alone LCOP.
    lcop_steel = ec.get('LCOP_steel_usd_per_t', 0.0)

    # ── LCOP_integrated (single owner, full synergies) ───────────────────────
    # Two categories of saving vs stand-alone, both applied as deductions from
    # LCOP_steel so the metrics share the same base and are directly comparable:
    #
    # 1. Graphite saving: EAF + TES graphite consumed internally at LCOG
    #    (NG production cost) rather than market price. Non-zero only when
    #    commodity price > LCOG; otherwise integrated buys from market.
    #
    # 2. Heat integration saving: frictionless internal heat flows that a
    #    stand-alone operator cannot access without cross-boundary contracts.
    #    Sources (already computed in section 1 as hr_savings_usd_yr):
    #      a) Process-to-process recovery — DRI top-gas + EAF off-gas
    #         preheat ore and CH4 feed, displacing NG-equivalent heating.
    #      b) MP endothermic duty supplied via low-cost TES charging (off-peak
    #         renewable curtailment at ~25% of grid rate vs full grid rate).
    #      c) TES charging-assist credit when heat-surplus hot gas displaces
    #         electrical charging.
    lcog_internal_per_t  = min(lcog_usd_per_t, com_price_slider)
    internal_tpy         = carbon_to_eaf_tpy + alloc_tes_tpy
    graphite_saving_per_t_steel = (
        (com_price_slider - lcog_internal_per_t) * internal_tpy / steel_tpy
        if steel_tpy else 0.0
    )
    heat_integration_saving_per_t_steel = hr_savings_usd_yr / steel_tpy if steel_tpy else 0.0

    lcop_integrated = max(0.0, lcop_steel
                          - graphite_saving_per_t_steel
                          - heat_integration_saving_per_t_steel)

    # lcop_green kept for backward compat — equals LCOP_steel (stand-alone reference)
    lcop_green = lcop_steel

    ec['lcoh_commodity_usd_per_kg']              = lcoh_commodity
    ec['lcoh_no_credit_usd_per_kg']              = lcoh_no_credit
    ec['lcoh_slider_usd_per_kg']                 = lcoh_slider
    ec['graphite_commodity_credit_usd_yr']        = graphite_commodity_credit
    ec['lcop_green_usd_per_t']                   = lcop_green
    ec['lcop_integrated_usd_per_t']              = lcop_integrated
    ec['graphite_saving_per_t_steel']            = graphite_saving_per_t_steel
    ec['heat_integration_saving_per_t_steel']    = heat_integration_saving_per_t_steel
    ec['tes_payback_years']                      = tes_payback_years
    ec['heat_recovery_savings_usd_yr']           = hr_savings_usd_yr

    # ------------------------------------------------------------------
    # 5. Pass-through goods impact
    # ------------------------------------------------------------------
    # Unclipped: negative = MP Plant (Hazer) is cheaper than that benchmark (an advantage)
    delta_vs_bfbof   = lcop_integrated - BF_BOF_LCOP_USD_PER_T
    delta_vs_greenh2 = lcop_integrated - GREEN_H2_DRI_EAF_LCOP_USD_PER_T
    # Market = the model's commodity steel price (billet import parity), not
    # the green premium on top.
    delta_vs_market  = lcop_integrated - getattr(cfg, 'steel_price_usd_per_t', PRICE_STEEL_USD_PER_TONNE)

    # Emissions avoided vs BF-BOF, per tonne of steel and per unit of goods.
    # Same basis as the headline `emission_reduction_tpy`: worldsteel's 2025
    # BF-BOF CO2 intensity (Scope 1+2 + some Scope 3) against this system's
    # cradle-to-gate figure (EAF direct + grid + ore pelletising). Read from
    # `result['emissions']`, which is final by this point, so the column follows
    # every input that moves emissions (renewable fraction, grid factor, heating
    # mode, EAF carbon oxidation, pellet upstream).
    #
    # Boundary (SUPERVISOR_REVIEW action 7): since 2026-12-21 cradle-to-gate
    # includes upstream natural gas at the NGA 2026 Scope 3 factor, matching
    # worldsteel's CO2 indicator (which counts upstream of purchased fuels).
    _em = result.get('emissions', {})
    bfbof_kg_co2_per_t = (
        _em.get('bfbof_baseline_emissions_tpy', 0.0) * 1000.0 / steel_tpy
        if steel_tpy else 0.0
    )
    model_kg_co2_per_t = _em.get('cradle_to_gate_kg_co2_per_t_steel', 0.0)
    co2_avoided_kg_per_t = bfbof_kg_co2_per_t - model_kg_co2_per_t
    co2_reduction_pct = (
        co2_avoided_kg_per_t / bfbof_kg_co2_per_t * 100.0 if bfbof_kg_co2_per_t else 0.0
    )
    # Second benchmark: conventional DRI-EAF (worldsteel 2025, same boundary as
    # BF-BOF). Display only — carbon credits stay on the BF-BOF baseline.
    dri_eaf_kg_co2_per_t = float(getattr(cfg, 'dri_eaf_co2_kg_per_t_steel', 0.0))
    co2_avoided_vs_dri_eaf_kg_per_t = dri_eaf_kg_co2_per_t - model_kg_co2_per_t
    co2_reduction_vs_dri_eaf_pct = (
        co2_avoided_vs_dri_eaf_kg_per_t / dri_eaf_kg_co2_per_t * 100.0
        if dri_eaf_kg_co2_per_t else 0.0
    )

    goods_impact = {
        'bfbof_kg_co2_per_t_steel':     bfbof_kg_co2_per_t,
        'model_kg_co2_per_t_steel':     model_kg_co2_per_t,
        'co2_avoided_kg_per_t_steel':   co2_avoided_kg_per_t,
        'co2_reduction_pct':            co2_reduction_pct,
        'dri_eaf_kg_co2_per_t_steel':           dri_eaf_kg_co2_per_t,
        'co2_avoided_vs_dri_eaf_kg_per_t_steel': co2_avoided_vs_dri_eaf_kg_per_t,
        'co2_reduction_vs_dri_eaf_pct':         co2_reduction_vs_dri_eaf_pct,
        'emissions_basis':              ('Cradle-to-gate (EAF direct + grid + ore pelletising + upstream gas) '
                                         'vs worldsteel 2025 BF-BOF and DRI-EAF CO₂ intensity'),
        'lcop_integrated_usd_per_t':  lcop_integrated,
        'delta_vs_bfbof_usd_per_t':   delta_vs_bfbof,
        'delta_vs_greenh2_usd_per_t': delta_vs_greenh2,
        'delta_vs_market_usd_per_t':  delta_vs_market,
        'benchmarks': {
            'bfbof_usd_per_t':    BF_BOF_LCOP_USD_PER_T,
            'gas_dri_usd_per_t':  GAS_DRI_EAF_LCOP_USD_PER_T,
            'green_h2_usd_per_t': GREEN_H2_DRI_EAF_LCOP_USD_PER_T,
            'market_usd_per_t':   getattr(cfg, 'steel_price_usd_per_t', PRICE_STEEL_USD_PER_TONNE),
        },
        'goods': [
            {
                'name':                   name,
                'steel_tonnes':           steel_t,
                'unit_price_usd':         unit_price,
                'premium_vs_bfbof_usd':   steel_t * delta_vs_bfbof,
                'premium_vs_greenh2_usd': steel_t * delta_vs_greenh2,
                'premium_vs_market_usd':  steel_t * delta_vs_market,
                'pct_of_unit_price':      (steel_t * delta_vs_bfbof) / unit_price * 100
                                          if unit_price else 0.0,
                'co2_avoided_t':          steel_t * co2_avoided_kg_per_t / 1000.0,
                'co2_bfbof_t':            steel_t * bfbof_kg_co2_per_t / 1000.0,
                'co2_model_t':            steel_t * model_kg_co2_per_t / 1000.0,
                'co2_avoided_vs_dri_eaf_t': steel_t * co2_avoided_vs_dri_eaf_kg_per_t / 1000.0,
            }
            for name, steel_t, unit_price in GOODS
        ],
    }
    result['goods_impact'] = goods_impact

    # ------------------------------------------------------------------
    # 6. DCF — NPV, IRR, payback
    # Fully uses the controller's revenue/opex numbers so it is consistent
    # with LCOP_steel. CAPEX schedule: 40% year-0, 60% year-1 (2-yr build).
    # ------------------------------------------------------------------
    # Read straight off cfg, not result['config'] — the config dict is a display
    # subset and omitted `discount_rate` entirely until 2026-07-29, so this
    # silently fell back to the 8% constant and NPV/IRR/payback did not respond
    # to the discount rate at all while LCOP did.
    cf_engine = run_dcf(ec, cfg, steel_tpy)

    npv_usd = cf_engine.get_npv()
    try:
        irr_val = cf_engine.get_irr()
    except Exception:
        irr_val = float('nan')
    payback     = cf_engine.get_payback_period(discounted=False)
    payback_disc = cf_engine.get_payback_period(discounted=True)

    ec['npv_usd_m']             = npv_usd / 1e6
    ec['irr_pct']               = irr_val * 100 if irr_val == irr_val else None
    ec['payback_yr']            = payback
    ec['discounted_payback_yr'] = payback_disc
    # Store lightweight cashflow series for the S-curve chart on page 6
    df = cf_engine.cashflow_df
    ec['dcf_years']                = df['Year'].tolist()
    ec['dcf_cumulative_cf_usd_m']  = (df['Cumulative_Cash_Flow'] / 1e6).tolist()
    ec['dcf_cumulative_dcf_usd_m'] = (df['Cumulative_Discounted_CF'] / 1e6).tolist()
    ec['dcf_free_cf_usd_m']        = (df['Free_Cash_Flow'] / 1e6).tolist()

    # ------------------------------------------------------------------
    # 6. Reconciled delivered-energy balance (Sankey source of truth).
    #    Built last so it sees the post-2c revised renewable/grid split.
    # ------------------------------------------------------------------
    result['energy_balance'] = build_energy_balance(result, cfg)

    return result
