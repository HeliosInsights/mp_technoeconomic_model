"""
Integrated System Controller

Orchestrates the Methane Pyrolysis → DRI → EAF → TES → Renewable dispatch
integrated green steel production system.

Mass flow chain:
  CH4 feed → Methane Pyrolysis → H2 + Graphite
  H2 → DRI reactor (with Fe ore) → DRI
  DRI → EAF → Liquid steel
  Graphite → [TES medium | EAF carbon | battery anode | concrete/commodity]

Energy flow chain:
  Solar/Wind → consumer electrical loads + TES charge
  Grid       → consumer electrical loads at (1 - renewable_fraction); never TES
  TES heat → DRI H2 preheat, and MP reactor endotherm only when
             `mp_heating_mode` = 'heated_solids'. In the default 'induction'
             mode (Hazer, WO 2024/119237) the endotherm is an electrical load.
  TES electricity (TPV) → EAF + MP reactor electrical loads

Every electrical load — furnace, auxiliaries, resistive process heat and TES
charging — sits inside `total_elec_demand`. TES charging is assigned wholly to
renewables (it absorbs surplus that would otherwise be curtailed), so the
grid/renewable split is billed on `consumer_elec_demand`, which excludes it.
"""

import sys
import numpy as np
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, Any, Optional

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from methane_catalytic_pyrolysis_model.steel.dri import DRIReactor, DRIConfiguration
from methane_catalytic_pyrolysis_model.steel.eaf import ElectricArcFurnace, EAFConfiguration
from methane_catalytic_pyrolysis_model.plant.mp_catalyst_plant import MP_catalyst_Plant, MethanePyrolysisPlantConfig
from methane_catalytic_pyrolysis_model.constants.process import *
from methane_catalytic_pyrolysis_model.constants.physical import *
from methane_catalytic_pyrolysis_model.constants.economic import *
from methane_catalytic_pyrolysis_model.integration.enhanced_analysis import (
    enhance_result,
    build_process_pinch,
    electric_process_heat_loads_kw,
    methane_pyrolysis_endotherm_duty_kw,
    MP_HEATING_MODES,
)

# Fixed O&M as a fraction of total CAPEX per year. Exported in result['config']
# so dashboards label it from the model rather than hard-coding a number — page 6
# claimed "4% CAPEX" against this 2% until 2026-07-29.
FIXED_OM_FRACTION = 0.02


def _h2_delivery_compression_kwh_per_kg(
    delivery_pressure_bar: float,
    inlet_T_K: float = 298.15,
    compressor_efficiency: float = 0.75,
) -> float:
    """Isentropic compression work for H₂ from 1 bar to `delivery_pressure_bar`.
    Returns kWh_e / kg H₂. Returns 0 for non-positive pressure ratio."""
    if delivery_pressure_bar <= 1.0:
        return 0.0
    gamma = 1.41
    R_over_M = 8314.0 / 2.016         # J/(kg·K) for H₂
    P_ratio = delivery_pressure_bar / 1.0
    W_J_per_kg = (
        (gamma / (gamma - 1.0)) * R_over_M * inlet_T_K
        * (P_ratio ** ((gamma - 1.0) / gamma) - 1.0) / compressor_efficiency
    )
    return W_J_per_kg / 3.6e6        # J/kg → kWh/kg


def _mp_aux_kwh_per_kg_h2(cfg) -> float:
    """Total MP plant electrical aux loads (kWh_e/kg H₂):
        PSA cycling           (cfg.mp_psa_kwh_per_kg_h2,         ≈ 0.7)
      + site auxiliaries      (cfg.mp_site_aux_kwh_per_kg_h2,    ≈ 0.7)
      + H₂ delivery compression (1 bar → cfg.mp_h2_delivery_pressure_bar,
                                   isentropic, η = 0.75; ≈ 2.6 kWh/kg @ 30 bar)

    Mirrors the build-up in validate_hazer_presentation.py. This is what the
    system actually consumes; it flows into total_elec_demand. The previous
    code's `× 0.10` lumped placeholder is dropped — the same physical loads
    are now explicit, so keeping the 0.10 would double-count."""
    return (
        cfg.mp_psa_kwh_per_kg_h2
        + cfg.mp_site_aux_kwh_per_kg_h2
        + _h2_delivery_compression_kwh_per_kg(cfg.mp_h2_delivery_pressure_bar)
    )


def _hazer_energy_intensity_kwh_per_kg_h2(
    *,
    hazer_thermal_kw: float,
    hazer_aux_elec_kw: float,
    h2_production_kg_per_h: float,
    tes_efficiency: float = 0.90,
) -> float:
    """All-electric energy intensity (kWh_e / kg H₂) for the methane-pyrolysis
    plant.  Reproduces the Hazer-slide-10 8–10 kWh/kg figure.

    Inputs:
      • `hazer_thermal_kw` — endothermic reactor duty supplied via TES.
      • `hazer_aux_elec_kw` — already includes PSA, site aux, H₂ compression,
        plant baseline (computed via `_mp_aux_kwh_per_kg_h2(cfg) × h2_kg/h`).
    """
    if h2_production_kg_per_h <= 0:
        return 0.0
    elec_heating = (hazer_thermal_kw / tes_efficiency) / h2_production_kg_per_h
    aux_per_kg = hazer_aux_elec_kw / h2_production_kg_per_h
    return elec_heating + aux_per_kg


@dataclass
class IntegratedSystemConfig:
    # Scale
    steel_tpy: float = 100_000
    operating_hours: float = 8_000   # every unit, including the pyrolysis plant, runs on this
                                     # (a separate `plant_availability` = 0.90 → 7,884 h was
                                     # removed 2026-10-21: CH4 and graphite were on different hours)

    # Iron ore
    ore_grade_fe: float = 0.67          # DR-grade (67% Fe)
    # Iron oxide feedstock. Sets the O:Fe ratio and therefore hydrogen demand —
    # magnetite needs 11.1% less H2 per tonne of Fe than hematite. Whyalla's
    # Middleback Ranges deposits are magnetite; the seaborne DR-pellet default is
    # hematite. See constants/process.py -> IRON_ORE_TYPES.
    ore_type: str = DEFAULT_IRON_ORE_TYPE
    iron_ore_usd_per_t: float = PRICE_IRON_ORE_USD_PER_TONNE   # DR-pellet price

    # Methane Pyrolysis feedstock
    ng_price_usd_per_gj: float = 6.5   # A$/GJ (model currency is AUD) — subsidised Whyalla
                                       # contract estimate; literature_sources.yaml → santos_whyalla_gas_contract

    # Graphite allocation (fractions of total graphite, must sum <= 1.0).
    # The EAF is not a fraction: it takes exactly its carbon demand (25 kg/t
    # steel) from the plant's own graphite before anything is sold. Until
    # 2026-10-21 it got a fixed 2 % (358 t/yr against a 2,500 t/yr demand), and
    # the other 2,142 t was neither bought nor removed from graphite sales.
    graphite_tes_fraction: float = 0.10    # Into TES medium
    graphite_battery_fraction: float = 0.05  # Battery-grade anode
    # remainder = concrete/commodity

    # Graphite prices by market
    graphite_price_tes_usd_per_t: float = GRAPHITE_VALUE_TES_USD_PER_TONNE      # TES-grade
    graphite_price_eaf_usd_per_t: float = GRAPHITE_VALUE_EAF_USD_PER_TONNE      # EAF carbon injection
    graphite_price_battery_usd_per_t: float = GRAPHITE_VALUE_BATTERY_USD_PER_TONNE # Battery anode
    graphite_price_commodity_usd_per_t: float = GRAPHITE_VALUE_MARKET_USD_PER_TONNE  # Concrete/commodity

    # Energy / grid
    electricity_price_usd_per_mwh: float = PRICE_ELECTRICITY_USD_PER_KWH * 1000  # $/MWh
    grid_emissions_kg_co2_per_mwh: float = 150.0
    renewable_fraction: float = 0.80        # 0.5, 0.8, 1.0

    # Products
    steel_price_usd_per_t: float = 700.0
    h2_export_price_usd_per_kg: float = 3.5   # Surplus H2 not used in DRI
    carbon_credit_usd_per_t: float = 30.0

    # Carbon credits — off by default (matches Hazer corporate presentation baseline;
    # no government subsidy / voluntary-market credit assumed in base case)
    include_carbon_credit: bool = False

    # Finance
    discount_rate: float = DISCOUNT_RATE
    project_life_years: int = PROJECT_LIFETIME_YEARS

    # Steel-side OPEX beyond energy, feedstock and fixed O&M, A$ per tonne of
    # liquid steel. Defaults are Bhaskar et al. (2022) USD figures converted at
    # USD_PER_AUD — see constants/economic.py. Until 2026-10-21 none of these
    # was costed at all.
    dri_opex_aud_per_t_steel: float = DRI_OPEX_USD_PER_TLS / USD_PER_AUD
    eaf_opex_aud_per_t_steel: float = EAF_OPEX_USD_PER_TLS / USD_PER_AUD
    labour_aud_per_t_steel: float = LABOUR_USD_PER_TLS / USD_PER_AUD

    # CAPEX (A$ M)
    capex_mp_reactor_usd_m_per_kt_h2: float = 8.5   # $8.5M per kt/yr H2 capacity (NOAK)
    capex_dri_usd_m_per_kt_dri: float = 0.8    # $0.8M/kt — literature H2-DRI + 4× small-scale penalty
    capex_eaf_usd_m_per_kt_steel: float = 0.6  # $0.6M/kt — literature greenfield EAF + 4× small-scale penalty

    # ── Process tuning knobs (literature-anchored, exposed for sensitivity) ────
    #
    # MP-reactor auxiliary loads beyond endothermic duty.  Validates against
    # validate_hazer_presentation.py: PSA + site aux + H2 delivery compression
    # bring the all-electric energy intensity to ~9.7 kWh/kg, matching
    # Hazer slide 10 (8–10 kWh/kg vs SMR 13).
    mp_psa_kwh_per_kg_h2: float = 0.7        # PSA cycling (0.5–1.0 kWh/kg @ 85% recovery)
    mp_site_aux_kwh_per_kg_h2: float = 0.7   # cooling water, instrument air, HVAC
    mp_h2_delivery_pressure_bar: float = 30.0  # 0 = no compression credit; 30 = pipeline supply
    #
    # EAF carbon oxidation fraction (50% conservative; 100% matches Bhaskar 2021
    # / Rosner 2024 literature treatment of EAF C → CO2).
    eaf_carbon_oxidation_fraction: float = 0.50
    #
    # Upstream Scope-3 emissions for ore pelletisation.
    # Bhaskar 2021 (EU-28 baseline): ~120 kg CO2/t steel for conventional pelletising.
    # 0 = HYBRIT-style fossil-free pellet (assumes upstream decarbonised separately).
    pellet_upstream_co2_kg_per_t_steel: float = 120.0
    #
    # BF-BOF comparison baseline, kg CO2/t steel. worldsteel 2025 BF-BOF CO2
    # intensity (Scope 1+2 + some Scope 3) — compared against this system's
    # cradle-to-gate figure. See constants/economic.py → BFBOF_CO2_KG_PER_T_STEEL.
    bfbof_co2_kg_per_t_steel: float = BFBOF_CO2_KG_PER_T_STEEL
    # Second benchmark: conventional DRI-EAF (worldsteel 2025, same boundary).
    # Display only — carbon credits stay on the BF-BOF baseline.
    dri_eaf_co2_kg_per_t_steel: float = DRI_EAF_CO2_KG_PER_T_STEEL
    #
    # DRI shaft H2 excess factor (lambda_h2). Rosner 2024 finds 21–30% optimal
    # for break-even LCOH; higher excess increases recycle compression and
    # pre-heat duty without proportionate metallisation gain.
    dri_h2_excess_fraction: float = 0.20
    #
    # MP reactor type: 'CC-MPR' (Counter-Current Multi-Pressure, default) or
    # 'FBR' (Fluidized Bed, single-stage 1 bar baseline).
    mp_reactor_type: str = 'CC-MPR'
    #
    # Iron-ore catalyst price for the methane pyrolysis plant (distinct from
    # the DRI feed ore `iron_ore_usd_per_t`).  Low-grade ore at ~$200/t
    # (= $0.20/kg) is the commercial Hazer assumption.  Higher-grade or
    # pre-processed catalyst material can be $0.5–2 /kg.
    mp_catalyst_fe_ore_usd_per_kg: float = 0.20

    # FOAK uplift on the Hazer (methane pyrolysis) CAPEX only.
    # DRI and EAF are mature technologies — no FOAK premium applied.
    # 1.0 = NOAK (default), 1.3 = late-FOAK, 1.5 = FOAK (DOE H2A / IEA), 1.8 = aggressive FOAK.
    foak_capex_multiplier_hazer: float = 1.0

    # How heat enters the MP reactor — see enhanced_analysis.MP_HEATING_MODES.
    #   'induction'     (default): Hazer's design, WO 2024/119237. The endotherm
    #                   is an electrical load; TES serves only the DRI heat duty.
    #   'heated_solids': Pathak & McFarland 2024 two-component bed. Stored heat
    #                   reheats a circulating inert solid, so TES serves the
    #                   endotherm too. Reproduces results before 2026-12-21.
    mp_heating_mode: str = 'induction'
    # Electricity to bed heat for induction heating. Weakly sourced: patents and
    # vendor notes give 60-90 % overall; 0.90 needs the coil and converter
    # cooling heat recovered. Run 0.6-0.9 as a sensitivity. Only used in
    # 'induction' mode.
    mp_induction_efficiency: float = 0.90

    # TES: sized from thermal duty, not from graphite output
    tes_storage_hours: float = 12.0             # Hours of process heat to store (overnight solar gap)
    capex_tes_usd_per_kwh_th: float = 15.0      # $/kWh_th — Antorra solid-carbon heat-only target
    # (use ~50 $/kWh_e if TPV electricity output is required)
    # Oversize multiplier on TES capacity. 1.0 = sized for thermal duty only;
    # >1.0 grows capacity so residual throughput (after heat sink saturates)
    # can be dispatched as TPV electricity to EAF / MP aux / DRI aux loads.
    # Example: setting 2.0 doubles capex_tes but enables ~half the throughput
    # to flow as electricity at TPV η ≈ 35%.
    tes_oversize_factor: float = 1.0
    capex_renewable_usd_m_per_mw: float = 1.5   # Solar+wind blended
    renewable_cf: float = 0.30                  # Blended capacity factor (solar+wind mix, region-specific)
    # ── Capital basis and indirects ───────────────────────────────────────────
    #
    # DECLARED BASIS for every per-unit CAPEX rate above (2026-07-29):
    #   TURN-KEY EPC, COMMISSIONED, WALK-AWAY PRICE.
    # i.e. equipment + installation + engineering + procurement + construction
    # management + commissioning + contractor margin are all INSIDE the rate.
    #
    # Two consequences, and they matter:
    #  * EPCM is already inside a turn-key price, so `epcm_fraction` is ZERO.
    #    Setting it non-zero double-counts. The field is retained only so a
    #    non-turn-key basis (equipment-only, or installed-only) can be modelled —
    #    which would also require restating the unit rates themselves.
    #  * External benchmarks must be normalised to this basis before comparison.
    #    Equipment-only figures run 2.5-4x lower and are NOT comparable.
    #
    # Still genuinely outside an EPC wrap, and therefore additive:
    epcm_fraction: float = 0.0           # inside the turn-key basis — see above
    contingency_fraction: float = 0.15   # owner's contingency, of (direct + EPCM)
    owners_cost_fraction: float = 0.07   # land, permits, owner's team, spares,
                                         # first fill, insurance — of direct cost

    # Apply the six-tenths scale law to process-plant CAPEX (see
    # constants/economic.py → CAPEX_SCALE_EXPONENT). No effect at the 100 kt
    # reference scale; set False to reproduce pre-2026-07-29 linear behaviour.
    apply_capex_scaling: bool = True
    # Process heat that neither TES nor heat recovery covers (~60% of heat demand
    # at default config, because TES is sized as a bridging buffer rather than to
    # carry annual load) is supplied by direct electric resistive heating. It then
    # joins `total_elec_demand`, splits RE/grid by `renewable_fraction`, sizes into
    # the renewable build, is billed at the grid rate and carries Scope-2.
    # Set False to reproduce pre-2026-07-26 results, where that duty had no source
    # and no cost — LCOP was understated by ~$71/t at base config.
    electrify_process_heat: bool = True


class IntegratedSystemController:
    """
    Orchestrates: MP reactor(Hazer)Plant → DRI → EAF → TES → Renewable dispatch

    Mass flow chain:
      CH4 feed → MP reactor → H2 + Graphite
      H2 → DRI reactor (with Fe ore) → DRI
      DRI → EAF → Liquid steel
      Graphite → [TES medium | EAF carbon | battery anode | concrete/commodity]

    Energy flow chain:
      Solar/Wind → consumer electrical loads + TES charge
      Grid       → consumer electrical loads at (1 - renewable_fraction)
      TES heat → MP reactor (endothermic) + DRI H2 preheat
      TES electricity (TPV) → EAF + MP reactor electrical loads
    """

    def __init__(self, config: IntegratedSystemConfig = None):
        self.config = config or IntegratedSystemConfig()

    def run(self) -> Dict[str, Any]:
        """
        Run complete integrated system analysis.
        Returns dict with keys: mass_flows, energy_flows, graphite_allocation,
        economics, emissions, thermal_efficiency, renewable_metrics
        """
        cfg = self.config

        # ---------------------------------------------------------------
        # Step 1: EAF — determine DRI requirement (base energy, before hot-charge)
        # ---------------------------------------------------------------
        eaf_config = EAFConfiguration(
            temperature_C=1650,
            energy_consumption_kwh_per_tonne=450,
            carbon_injection_kg_per_tonne=25,
            carbon_oxidation_fraction=cfg.eaf_carbon_oxidation_fraction,
        )
        eaf = ElectricArcFurnace(eaf_config)
        eaf_result = eaf.run(cfg.steel_tpy, cfg.operating_hours)

        if not eaf_result['success']:
            raise RuntimeError(f"EAF simulation failed: {eaf_result.get('error')}")

        dri_tpy = eaf_result['mass_flows']['dri_tpy']
        eaf_carbon_needed_tpy = eaf_result['mass_flows']['carbon_tpy']
        # Authoritative EAF outputs (previously discarded — now surfaced for
        # emissions reconciliation and KPI display downstream)
        eaf_co2_tpy = eaf_result['mass_flows'].get('co2_tpy', 0.0)
        eaf_losses_tpy = eaf_result['mass_flows'].get('losses_tpy', 0.0)
        eaf_waste_heat_kw = eaf_result['energy_flows'].get('waste_heat_kW', 0.0)
        eaf_electrical_power_kw = eaf_result['energy_flows'].get('electrical_power_kW', 0.0)
        eaf_energy_per_tonne_kwh = eaf_result['energy_flows'].get('energy_per_tonne_kwh', 0.0)
        eaf_efficiency = eaf_result.get('performance', {}).get('efficiency', 0.0)

        # ---------------------------------------------------------------
        # Step 2: DRI reactor — determine H2 requirement and waste heat
        # ---------------------------------------------------------------
        dri_config = DRIConfiguration(
            temperature_C=900,
            pressure_bar=3,
            target_metallization=0.93,
            ore_grade=cfg.ore_grade_fe,
            ore_type=cfg.ore_type,
            lambda_h2=1.0 + cfg.dri_h2_excess_fraction,
        )
        dri = DRIReactor(dri_config)
        dri_result = dri.run(dri_tpy, cfg.operating_hours)

        if not dri_result['success']:
            raise RuntimeError(f"DRI simulation failed: {dri_result.get('error')}")

        h2_for_dri_tpy = dri_result['mass_flows']['h2_tpy']
        iron_ore_tpy = dri_result['mass_flows']['iron_ore_tpy']
        dri_waste_heat_kw = dri_result['energy_flows']['waste_heat_available_kW']
        # Authoritative DRI outputs (previously discarded — now surfaced for
        # mass-balance validation, Sankey off-gas stream, and KPI display)
        h2o_from_dri_tpy = dri_result['mass_flows'].get('h2o_tpy', 0.0)
        dri_reaction_heat_kw = dri_result['energy_flows'].get('reaction_heat_kW', 0.0)
        dri_preheat_required_kw = dri_result['energy_flows'].get('preheat_required_kW', 0.0)
        dri_metallization = dri_result.get('performance', {}).get('metallization', 0.0)
        dri_fe_content = dri_result.get('performance', {}).get('fe_content', 0.0)
        dri_residence_time_hr = dri_result.get('performance', {}).get('residence_time_hr', 0.0)

        # ── Hot DRI feed credit ──────────────────────────────────────────
        # DRI exits the shaft furnace at ~900°C and is charged hot into the EAF.
        # Sensible heat saved vs cold charging (25°C):
        #   Cp_iron × (900 - 25)°C = 450 J/kg/K × 875 K = 393,750 J/kg = 109.4 kWh/t
        # Practical capture (60%): accounts for transport losses and partial cooling.
        # This heat offsets electrical energy at EAF efficiency (~65%):
        #   credit = 109.4 kWh/t × 0.60 capture = 65.6 kWh/t electrical saving
        _cp_iron_j_kg_k    = 450.0
        _dri_exit_t_c      = 900.0
        _ambient_t_c       = 25.0
        _hot_charge_capture = 0.60          # fraction of sensible heat usefully transferred
        _hot_dri_credit_kwh_per_t = (
            _cp_iron_j_kg_k * (_dri_exit_t_c - _ambient_t_c)   # J/kg
            / 3_600_000                                          # → kWh/kg
            * 1_000                                              # → kWh/t
            * _hot_charge_capture
        )   # ~65.6 kWh/t  (electrical saving via reduced sensible heat demand)

        eaf_energy_net_kwh_per_t = max(
            350.0,   # floor: minimum EAF energy even with hot DRI
            450.0 - _hot_dri_credit_kwh_per_t,
        )
        eaf_elec_kw = (
            (cfg.steel_tpy / cfg.operating_hours)   # t/h
            * eaf_energy_net_kwh_per_t               # kWh/t → kW
        )
        eaf_elec_mwh_yr = eaf_elec_kw * cfg.operating_hours / 1000

        # H2 production rate needed (kg/h)
        h2_production_kg_per_h = h2_for_dri_tpy * 1000 / cfg.operating_hours

        # ---------------------------------------------------------------
        # Step 3: Size Hazer to meet H2 demand
        # ---------------------------------------------------------------
        hazer_config = MethanePyrolysisPlantConfig(
            h2_production_kg_per_h=h2_production_kg_per_h,
            ng_price_usd_per_gj=cfg.ng_price_usd_per_gj,
            electricity_price_usd_per_mwh=cfg.electricity_price_usd_per_mwh,
            plant_availability=cfg.operating_hours / 8760.0,
            graphite_price_usd_per_kg=cfg.graphite_price_commodity_usd_per_t / 1000.0,
            carbon_credit_usd_per_tonne_co2=cfg.carbon_credit_usd_per_t,
            grid_emissions_intensity_kg_co2_per_mwh=cfg.grid_emissions_kg_co2_per_mwh,
            foak_capex_multiplier=cfg.foak_capex_multiplier_hazer,
            reactor_type=cfg.mp_reactor_type,
            fe_ore_price_usd_per_kg=cfg.mp_catalyst_fe_ore_usd_per_kg,
        )

        hazer_result = None
        hazer_success = False
        try:
            hazer_plant = MP_catalyst_Plant(hazer_config)
            hazer_result = hazer_plant.run_complete_analysis()
            # run_complete_analysis returns a plain dict (no 'success' key)
            # — if it didn't raise, it succeeded
            hazer_success = hazer_result is not None and 'mass_balance' in hazer_result
        except Exception as _exc:
            hazer_success = False

        # Analytical fallback if HazerPlant fails
        if not hazer_success:
            graphite_tpy = h2_for_dri_tpy * MP_C_PER_KG_H2
            ch4_tpy = h2_for_dri_tpy * MP_CH4_PER_KG_H2
            hazer_elec_kw = h2_production_kg_per_h * 0.10 * 1000 / 1000  # 0.10 MWh/t H2
            hazer_ng_cost_usd_yr = (
                ch4_tpy * 1000 * 55.5e-3  # GJ/kg CH4 * 55.5 MJ/kg
                * cfg.ng_price_usd_per_gj
            )
            hazer_result = {
                'success': False,  # flag for downstream
                'mass_balance': {
                    'graphite_annual_tonnes': graphite_tpy,
                    'h2_annual_tonnes': h2_for_dri_tpy,
                    'ch4_feed_kg_h': ch4_tpy * 1000 / cfg.operating_hours,
                },
                'economics': {
                    'total_opex_usd': hazer_ng_cost_usd_yr,
                    'total_capex_usd': (
                        cfg.capex_mp_reactor_usd_m_per_kt_h2
                        * (h2_for_dri_tpy / 1000)
                        * cfg.foak_capex_multiplier_hazer
                        * 1e6
                    ),
                    'ng_cost_usd': hazer_ng_cost_usd_yr,
                },
            }
            graphite_tpy_hazer = graphite_tpy
        else:
            mb = hazer_result.get('mass_balance', {})
            graphite_tpy_hazer = mb.get(
                'graphite_annual_tonnes',
                h2_for_dri_tpy * MP_C_PER_KG_H2
            )

        # Extract Hazer catalyst cost (iron-ore catalyst makeup) for economics roll-up
        hazer_ec = hazer_result.get('economics', {})
        catalyst_cost_usd_yr = hazer_ec.get('catalyst_cost_annual_usd', 0.0)

        # ---------------------------------------------------------------
        # Step 4: Graphite allocation across 4 markets
        # ---------------------------------------------------------------
        total_graphite_tpy = graphite_tpy_hazer
        # EAF carbon comes off the top; any shortfall is bought in (below).
        alloc_eaf_carbon = min(eaf_carbon_needed_tpy, total_graphite_tpy)
        alloc_tes = total_graphite_tpy * cfg.graphite_tes_fraction
        alloc_battery = total_graphite_tpy * cfg.graphite_battery_fraction
        alloc_commodity = max(0.0, total_graphite_tpy - alloc_eaf_carbon - alloc_tes - alloc_battery)

        graphite_revenue_tes = alloc_tes * cfg.graphite_price_tes_usd_per_t
        graphite_revenue_eaf = alloc_eaf_carbon * cfg.graphite_price_eaf_usd_per_t
        graphite_revenue_battery = alloc_battery * cfg.graphite_price_battery_usd_per_t
        graphite_revenue_commodity = alloc_commodity * cfg.graphite_price_commodity_usd_per_t
        total_graphite_revenue_usd = (
            graphite_revenue_tes
            + graphite_revenue_eaf
            + graphite_revenue_battery
            + graphite_revenue_commodity
        )

        # Blended graphite price (A$/t) for reference
        blended_graphite_price = (
            total_graphite_revenue_usd / total_graphite_tpy
            if total_graphite_tpy > 0 else 0.0
        )

        # ---------------------------------------------------------------
        # Step 5: TES capacity — sized from process heat duty × storage hours
        #                        scaled by renewable fraction
        #
        # The TES supplies high-temperature heat to:
        #   (a) Methane-pyrolysis reactor endothermic duty (from MP plant
        #       energy_balance: reactor duty net of internal product-stream
        #       heat recovery — ≈ 5.4 kWh_th/kg H₂ at base config) — ONLY in
        #       `mp_heating_mode` = 'heated_solids'. Under 'induction' (default)
        #       the endotherm is an electrical load (Step 6b).
        #   (b) DRI H₂ preheating (from dri_result) — in both modes
        #
        # Sizing basis: total heat demand × storage hours × renewable fraction
        #   At 100% RE: full storage needed — no grid backup, TES bridges all overnight gaps
        #   At 80% RE:  grid provides 20%, so TES covers 80% of overnight heat demand
        #   At 50% RE:  grid provides 50%, so TES only needs to cover 50% of the gap
        #
        # Cost basis:   Antorra solid-carbon thermal storage, heat-only output
        #               ≈ $5–15/kWh_th  (vs $120–180/kWh for Li-ion batteries)
        # ---------------------------------------------------------------
        # Pull thermal duty from the MP plant energy balance — it captures
        # NASA-polynomial-corrected ΔH_rxn at operating T plus product-stream
        # heat recovery. Falls back to a literature-anchored ratio only if
        # the physics model failed (analytical fallback path).
        if hazer_success and 'energy_balance' in (hazer_result or {}):
            hazer_thermal_kw_prelim = methane_pyrolysis_endotherm_duty_kw(
                hazer_result['energy_balance']
            )
        else:
            # Analytical fallback: reaction enthalpy ΔH ≈ 74.8 kJ/mol CH₄
            # → ~5.2 kWh_th/kg H₂ before product-stream HX recovery.
            hazer_thermal_kw_prelim = h2_production_kg_per_h * 5.2
        dri_net_heat_kw = dri_result['energy_flows']['net_heat_required_kW']
        # Credit recoverable waste heat (hot DRI + steam) against TES duty
        dri_waste_heat_recovered_kw = dri_result['energy_flows']['waste_heat_available_kW']
        dri_net_heat_after_recovery_kw = max(0.0, dri_net_heat_kw - dri_waste_heat_recovered_kw)
        # The heat TES is sized against. Under induction the reactor endotherm
        # arrives electrically, so stored heat cannot serve it and it is left
        # out; only the DRI duty is stored for.
        if cfg.mp_heating_mode not in MP_HEATING_MODES:
            raise ValueError(
                f"mp_heating_mode must be one of {MP_HEATING_MODES}, got {cfg.mp_heating_mode!r}"
            )
        tes_serves_endotherm = cfg.mp_heating_mode == 'heated_solids'
        total_process_heat_kw = (
            (hazer_thermal_kw_prelim if tes_serves_endotherm else 0.0)
            + dri_net_heat_after_recovery_kw
        )

        # TES must bridge the RE generation gap (overnight / wind lull).
        # Fraction of that gap covered by TES = renewable_fraction (grid covers the rest).
        # `tes_oversize_factor` scales the capacity above pure thermal sizing
        # so that residual throughput can be dispatched as TPV electricity.
        tes_capacity_mwh_th = (
            total_process_heat_kw * cfg.tes_storage_hours * cfg.renewable_fraction
            * cfg.tes_oversize_factor / 1000
        )  # MWh_th
        # Graphite medium needed for on-site TES (consumed as capital, not sold)
        tes_graphite_medium_t = tes_capacity_mwh_th   # 1 tonne per MWh (Antorra spec)
        tes_energy_capacity_mwh = tes_capacity_mwh_th   # use our thermal sizing
        tes_capex_usd = tes_capacity_mwh_th * 1000 * cfg.capex_tes_usd_per_kwh_th

        # Total power needed to charge the store. One full charge per operating
        # day, expressed as an average power so it can join the kW-basis demand
        # sum in Step 7; the annual energy is identical to the
        # `tes_capacity_mwh_th * operating_days` this replaces.
        #
        # No charge-side loss: resistive elements heat graphite directly, so
        # 1 MWh_e in is 1 MWh_th stored (TES_EFFICIENCY_CHARGE). The 0.90 is
        # discharge-side and is applied once, downstream, in
        # `enhanced_analysis.tes_annual_heat_delivery`. Applying it here as well
        # would inflate the charging load by 11%.
        tes_charge_total_kw = (
            tes_capacity_mwh_th * 1000.0 / 24.0 / TES_EFFICIENCY_CHARGE
        )

        # ---------------------------------------------------------------
        # Step 6: Hazer energy demands (thermal already computed for TES sizing)
        # ---------------------------------------------------------------
        hazer_thermal_kw = hazer_thermal_kw_prelim          # kW_th endothermic duty
        # MP plant electrical aux: PSA + site aux + H₂ delivery compression
        # + plant baseline. Sized from cfg.mp_* knobs so they actually flow
        # into total_elec_demand (and thus into renewable sizing, grid imports,
        # and the TES electricity sink) — not just into the reporting metric.
        mp_aux_kwh_per_kg_h2 = _mp_aux_kwh_per_kg_h2(cfg)
        hazer_aux_elec_kw = h2_production_kg_per_h * mp_aux_kwh_per_kg_h2

        # DRI auxiliary electricity (compression, pumps): ~50 kWh/t DRI
        dri_aux_kw = (dri_tpy / cfg.operating_hours) * 50  # kWh/h → kW

        # ---------------------------------------------------------------
        # Step 6b: Electric process heating
        # ---------------------------------------------------------------
        # TES is sized as a bridging buffer (tes_storage_hours × renewable_fraction),
        # not to carry annual heat load, so it and the heat-recovery network
        # together cover only part of process heat demand. The remainder is
        # supplied by direct electric resistive heating and must be a real load on
        # the busbar — otherwise it has no source and no cost, which is how the
        # model behaved until 2026-07-26.
        #
        # Computed here, before the electricity balance is fixed, using the same
        # pinch and TES-dispatch helpers `enhance_result` uses downstream, so the
        # two cannot drift. No iteration is needed: adding an electrical load does
        # not change process heat demand or TES sizing.
        _ch4_feed_tpy_prelim = (
            hazer_result.get('mass_balance', {}).get(
                'ch4_feed_kg_h', h2_production_kg_per_h * MP_CH4_PER_KG_H2
            ) * cfg.operating_hours / 1000
        )
        _pinch_prelim = build_process_pinch(
            dri_waste_heat_kw=dri_waste_heat_kw,
            eaf_elec_kw=eaf_elec_kw,
            iron_ore_tpy=iron_ore_tpy,
            ch4_feed_tpy=_ch4_feed_tpy_prelim,
            operating_hours=cfg.operating_hours,
        )
        # In 'induction' mode the reactor endotherm is drawn here as an induction
        # load, and only the DRI duty is left for TES and resistive top-up.
        _heat_loads = (
            electric_process_heat_loads_kw(
                mp_heat_mwh_yr=hazer_thermal_kw_prelim * cfg.operating_hours / 1000,
                dri_heat_mwh_yr=dri_net_heat_kw * cfg.operating_hours / 1000,
                heat_recovered_mwh_yr=(
                    _pinch_prelim['heat_recovery_potential_kW'] * cfg.operating_hours / 1000
                ),
                tes_capacity_mwh_th=tes_capacity_mwh_th,
                operating_hours=cfg.operating_hours,
                mp_heating_mode=cfg.mp_heating_mode,
                induction_efficiency=cfg.mp_induction_efficiency,
            )
            if cfg.electrify_process_heat
            else {'induction_kw': 0.0, 'resistive_kw': 0.0, 'total_kw': 0.0}
        )
        mp_induction_elec_kw = _heat_loads['induction_kw']
        process_heat_resistive_elec_kw = _heat_loads['resistive_kw']
        process_heat_elec_kw = _heat_loads['total_kw']

        # ---------------------------------------------------------------
        # Step 6c: Surplus hot gas charges the TES directly
        # ---------------------------------------------------------------
        # High-grade surplus that would otherwise be rejected can charge the
        # store instead of resistive elements, so it displaces ELECTRICAL
        # charging one-for-one (thermal in, thermal stored).
        #
        # Bounded by grade, not by total rejected duty: `tes_chargeable_surplus_kW`
        # counts only the segment of each hot stream above TES_T_CHARGE_MIN_C
        # (1020 C). Using raw `minimum_cooling_kW` would let 450 C DRI top-gas
        # charge a store that has to deliver the ~1000 C pyrolysis endotherm.
        #
        # Until 2026-08-09 this effect was a bolt-on dollar credit priced at 25%
        # of spot — a discount on a charging cost that had no line item, paid even
        # at 100% renewables where there was no grid cost to discount. Modelling
        # it as the heat flow it actually is makes it scale correctly and show up
        # in the energy balance.
        tes_charge_from_surplus_kw = min(
            _pinch_prelim.get('tes_chargeable_surplus_kW', 0.0),
            tes_charge_total_kw,
        )
        tes_charge_elec_kw = tes_charge_total_kw - tes_charge_from_surplus_kw

        # ---------------------------------------------------------------
        # Step 7: Total electrical demand
        # ---------------------------------------------------------------
        # Every electrical load in the system on one busbar: furnace, plant
        # auxiliaries, resistive process heat, and TES charging. TES charging
        # joined this sum on 2026-08-09; before that it was added only to the
        # renewable sizing term in Step 8, so it appeared in no demand total, in
        # no energy-balance sink, and on no dashboard chart.
        #
        # `consumer_elec_demand` is the same sum WITHOUT TES charging — i.e. the
        # loads that consume electricity as electricity. Both are needed: the
        # grid/renewable split below is billed on consumer demand, while the
        # renewable build must generate for consumers and the store alike. Keep
        # them distinct; collapsing them is what the 2026-08-09 change fixed.
        consumer_elec_demand_kw = (
            eaf_elec_kw + hazer_aux_elec_kw + dri_aux_kw + process_heat_elec_kw
        )
        total_elec_demand_kw = consumer_elec_demand_kw + tes_charge_elec_kw

        consumer_elec_demand_mwh_yr = consumer_elec_demand_kw * cfg.operating_hours / 1000
        total_elec_demand_mwh_yr = total_elec_demand_kw * cfg.operating_hours / 1000
        # Re-derived from the same kW as the demand sum, so the two views of
        # "how much does TES charge" cannot drift apart.
        tes_charge_mwh_yr = tes_charge_elec_kw * cfg.operating_hours / 1000

        # ---------------------------------------------------------------
        # Step 8: Renewable generation sizing
        # ---------------------------------------------------------------
        # TES charging is assigned wholly to renewables. A thermal battery earns
        # its keep by absorbing behind-the-meter surplus that would otherwise be
        # curtailed, so charging it carries no grid purchase and no Scope-2 — the
        # same premise the sizing LP states explicitly in
        # `optimization/re_sizing.py` ("curtailment is not waste when a resistive
        # heater is available").
        #
        # Consequently the grid/renewable split is taken on CONSUMER demand, and
        # the TES leg is added back on the renewable side only. Splitting the
        # TES-inclusive total instead would bill the store for grid power it
        # never draws.
        renewable_load_mwh_yr = consumer_elec_demand_mwh_yr * cfg.renewable_fraction
        grid_mwh_yr = consumer_elec_demand_mwh_yr * (1.0 - cfg.renewable_fraction)
        renewable_mwh_yr = renewable_load_mwh_yr + tes_charge_mwh_yr

        # Auto-size renewable capacity using region-specific blended CF.
        # `renewable_mwh_yr` is already the total the build must generate — loads
        # plus the store. Until 2026-08-09 this line added `tes_charge_mwh_yr` a
        # second time on top of a renewable figure that was load-only.
        renewable_cf = cfg.renewable_cf
        renewable_mw_needed = (
            renewable_mwh_yr / (renewable_cf * cfg.operating_hours)
        )

        # ---------------------------------------------------------------
        # Step 9: CAPEX / OPEX
        # ---------------------------------------------------------------
        # CAPEX components (A$ M). FOAK uplift applies to Hazer only.
        #
        # Scale economics: the per-unit rates are calibrated at the 100 kt/yr steel
        # case and carry a small-scale penalty. Applying them linearly at commercial
        # scale keeps that penalty and overstates CAPEX ~2.4x at Whyalla scale.
        # `capex_scale_factor` returns exactly 1.0 at the reference, so the base
        # case is unchanged — only extrapolation is corrected.
        # DRI and H2 output are both linear in steel_tpy, so one ratio serves all.
        def _sf(component: str) -> float:
            if not cfg.apply_capex_scaling:
                return 1.0
            return capex_scale_factor(cfg.steel_tpy, CAPEX_SCALE_EXPONENT[component])

        capex_mp_reactor_usd_m = (
            cfg.capex_mp_reactor_usd_m_per_kt_h2
            * (h2_for_dri_tpy / 1000)
            * cfg.foak_capex_multiplier_hazer
            * _sf("mp_reactor")
        )
        capex_dri_usd_m = cfg.capex_dri_usd_m_per_kt_dri * (dri_tpy / 1000) * _sf("dri")
        capex_eaf_usd_m = cfg.capex_eaf_usd_m_per_kt_steel * (cfg.steel_tpy / 1000) * _sf("eaf")
        capex_tes_usd_m = tes_capex_usd / 1e6 * _sf("tes")
        capex_renewable_usd_m = (
            cfg.capex_renewable_usd_m_per_mw * renewable_mw_needed * _sf("renewable")
        )

        # Direct (battery-limits installed) cost — the sum of the unit rates above.
        # THIS is the basis the per-unit $/t and $/kg rates are defined on; any
        # external benchmark must be normalised to the same basis before it can be
        # compared. See docs/research/CAPEX_BENCHMARK_COMPARISON.md.
        capex_direct_usd_m = (
            capex_mp_reactor_usd_m
            + capex_dri_usd_m
            + capex_eaf_usd_m
            + capex_tes_usd_m
            + capex_renewable_usd_m
        )

        # Indirects on top of the turn-key EPC basis. EPCM defaults to zero because
        # it is already inside a turn-key price — see the config block.
        capex_epcm_usd_m = capex_direct_usd_m * cfg.epcm_fraction
        capex_contingency_usd_m = (
            (capex_direct_usd_m + capex_epcm_usd_m) * cfg.contingency_fraction
        )
        capex_owners_usd_m = capex_direct_usd_m * cfg.owners_cost_fraction

        total_capex_usd_m = (
            capex_direct_usd_m
            + capex_epcm_usd_m
            + capex_contingency_usd_m
            + capex_owners_usd_m
        )

        # Annualised CAPEX (capital recovery factor)
        r = cfg.discount_rate
        n = cfg.project_life_years
        crf = r * (1 + r)**n / ((1 + r)**n - 1)
        annual_capex_usd = total_capex_usd_m * 1e6 * crf

        # OPEX components
        # Natural gas cost
        hazer_mb = hazer_result.get('mass_balance', {})
        ch4_feed_kg_h = hazer_mb.get(
            'ch4_feed_kg_h',
            h2_production_kg_per_h * MP_CH4_PER_KG_H2
        )
        ch4_tpy_calc = ch4_feed_kg_h * cfg.operating_hours / 1000
        # CH4 HHV = 55.5 MJ/kg = 0.0555 GJ/kg → cost: tonnes * kg/t * GJ/kg * $/GJ
        ng_cost_usd_yr = ch4_tpy_calc * 1000 * CH4_HHV_GJ_PER_KG * cfg.ng_price_usd_per_gj

        # Iron ore cost
        iron_ore_cost_usd_yr = iron_ore_tpy * cfg.iron_ore_usd_per_t

        # Electricity cost
        elec_cost_usd_yr = grid_mwh_yr * cfg.electricity_price_usd_per_mwh

        # Fixed O&M — single source of truth, also exported in result['config']
        fixed_om_usd_yr = total_capex_usd_m * 1e6 * FIXED_OM_FRACTION

        # EAF injection carbon at the EAF transfer price. The graphite it comes
        # from is credited at the same price in Step 4, so own-supplied carbon
        # nets to zero; the cost of graphite NOT sold to the market is what
        # remains. Any shortfall beyond own graphite is bought at the same price.
        eaf_carbon_cost_usd_yr = eaf_carbon_needed_tpy * cfg.graphite_price_eaf_usd_per_t

        # Steel-side consumables and labour (A$/t steel × steel)
        steel_consumables_usd_yr = (
            cfg.dri_opex_aud_per_t_steel + cfg.eaf_opex_aud_per_t_steel
        ) * cfg.steel_tpy
        labour_usd_yr = cfg.labour_aud_per_t_steel * cfg.steel_tpy

        total_opex_usd_yr = (
            ng_cost_usd_yr
            + iron_ore_cost_usd_yr
            + catalyst_cost_usd_yr
            + elec_cost_usd_yr
            + fixed_om_usd_yr
            + eaf_carbon_cost_usd_yr
            + steel_consumables_usd_yr
            + labour_usd_yr
        )

        # Total annual cost
        total_annual_cost_usd = annual_capex_usd + total_opex_usd_yr

        # ---------------------------------------------------------------
        # Step 10: Revenues
        # ---------------------------------------------------------------
        steel_revenue_usd_yr = cfg.steel_tpy * cfg.steel_price_usd_per_t
        graphite_revenue_usd_yr = total_graphite_revenue_usd

        # Carbon credits: reduction vs the BF-BOF baseline, on matched boundaries.
        # BF-BOF: worldsteel 2025 CO2 intensity (Scope 1+2 + some Scope 3,
        # `cfg.bfbof_co2_kg_per_t_steel`). This system: cradle-to-gate = EAF
        # Scope 1 + grid Scope 2 + ore pelletising upstream. Until 2026-12-21 this
        # was a flat 1.8 t/t against Scope 1+2 only. Upstream natural gas is
        # still not booked here, so the reduction remains an upper bound.
        grid_emissions_tpy = grid_mwh_yr * cfg.grid_emissions_kg_co2_per_mwh / 1000
        bfbof_baseline_emissions_tpy = cfg.steel_tpy * cfg.bfbof_co2_kg_per_t_steel / 1000
        system_scope12_tpy = eaf_co2_tpy + grid_emissions_tpy
        pellet_upstream_tpy = cfg.pellet_upstream_co2_kg_per_t_steel * cfg.steel_tpy / 1000
        emission_reduction_tpy = (
            bfbof_baseline_emissions_tpy - system_scope12_tpy - pellet_upstream_tpy
        )
        # Carbon credits scale with renewable fraction: green steel credit schemes
        # require demonstrable clean-energy credentials. At 0% renewable (full
        # grid), no green premium claim can be made; at 100% RE the full
        # emission-reduction credit is earned. Linear scaling in between.
        carbon_credit_revenue_usd_yr = (
            max(0.0, emission_reduction_tpy) * cfg.carbon_credit_usd_per_t
            * cfg.renewable_fraction
            if cfg.include_carbon_credit else 0.0
        )

        # H2 export (none assumed — all H2 to DRI)
        h2_export_revenue_usd_yr = 0.0

        total_revenue_usd_yr = (
            steel_revenue_usd_yr
            + graphite_revenue_usd_yr
            + carbon_credit_revenue_usd_yr
            + h2_export_revenue_usd_yr
        )

        # ---------------------------------------------------------------
        # Step 11: LCOP steel and system LCOH
        # ---------------------------------------------------------------
        # Net cost after by-product credits (graphite + carbon)
        net_cost_usd_yr = (
            total_annual_cost_usd
            - graphite_revenue_usd_yr
            - carbon_credit_revenue_usd_yr
        )
        lcop_steel_usd_per_t = net_cost_usd_yr / cfg.steel_tpy

        # NOTE: the former `lcoh_system_usd_per_kg` metric (total integrated-plant
        # annualised cost ÷ H₂ output) is structurally misleading — it loaded 100%
        # of the DRI/EAF/TES/renewables CAPEX onto H₂, which is never sold.  It has
        # been removed.  The fair H₂ unit cost is `lcoh_no_credit_usd_per_kg`
        # (Hazer-plant costs only, no byproduct credit) computed by enhanced_analysis.py.

        # Green premium vs BF-BOF baseline of $450/t
        bfbof_baseline_usd_per_t = PRICE_BFBOF_STEEL_USD_PER_TONNE
        green_premium_usd_per_t = lcop_steel_usd_per_t - bfbof_baseline_usd_per_t

        # ---------------------------------------------------------------
        # Step 12: Thermal efficiency
        # useful energy outputs / total energy inputs
        # ---------------------------------------------------------------
        # Inputs: NG chemical energy + renewable electricity
        # CH4 HHV = 55.5 MJ/kg = 0.0555 GJ/kg = 0.0555/3.6 MWh/kg = 0.01542 MWh/kg
        ng_energy_mwh_yr = ch4_tpy_calc * 1000 * CH4_HHV_MWH_PER_KG  # tonnes * kg/t * MWh/kg
        renewable_energy_input_mwh_yr = renewable_mwh_yr
        grid_energy_input_mwh_yr = grid_mwh_yr
        total_energy_input_mwh_yr = (
            ng_energy_mwh_yr
            + renewable_energy_input_mwh_yr
            + grid_energy_input_mwh_yr
        )

        # System thermal efficiency definition:
        # H2 production efficiency = H2 LHV out / (CH4 HHV in + electrical in)
        # This gives a meaningful sub-100% metric for the Hazer+DRI+EAF chain.
        #
        # CH4 HHV = 55.5 MJ/kg = 0.01542 MWh/kg
        ng_energy_hhv_mwh_yr = ch4_tpy_calc * 1000 * CH4_HHV_MWH_PER_KG
        # Total electrical input
        total_elec_input_mwh_yr = total_elec_demand_mwh_yr
        # Total energy input (primary energy basis)
        total_energy_input_for_eff_mwh_yr = ng_energy_hhv_mwh_yr + total_elec_input_mwh_yr

        # Useful outputs:
        # (1) H2 LHV output (delivered to DRI reactor) = h2_for_dri_tpy * 33.3 kWh/kg
        h2_lhv_out_mwh_yr = h2_for_dri_tpy * 1000 * 33.3 / 1000
        # (2) EAF useful heat output in steel = EAF elec * EAF heat efficiency
        eaf_useful_out_mwh_yr = eaf_elec_mwh_yr * 0.65

        # Reported as:
        steel_energy_out_mwh_yr = eaf_useful_out_mwh_yr       # useful steel-making energy
        h2_energy_out_mwh_yr = h2_lhv_out_mwh_yr              # H2 chemical energy to DRI
        total_useful_energy_out_mwh_yr = steel_energy_out_mwh_yr + h2_energy_out_mwh_yr

        thermal_efficiency_pct = (
            100.0 * total_useful_energy_out_mwh_yr / total_energy_input_for_eff_mwh_yr
            if total_energy_input_for_eff_mwh_yr > 0 else 0.0
        )

        # ---------------------------------------------------------------
        # Build comprehensive result dict
        # ---------------------------------------------------------------
        result = {
            'success': True,

            'mass_flows': {
                'steel_tpy': cfg.steel_tpy,
                'dri_tpy': dri_tpy,
                'h2_for_dri_tpy': h2_for_dri_tpy,
                # H2 FED to the shaft (includes the lambda excess). The excess is
                # recycled unreacted, so the NET figure below is what the pyrolysis
                # plant must actually MAKE. The plant is currently sized on the FED
                # rate — see docs/CHANGES.md 2026-08-05.
                'h2_for_dri_net_tpy': dri_result['mass_flows']['h2_net_tpy'],
                'h2_recycled_tpy': dri_result['mass_flows']['h2_unreacted_tpy'],
                'dri_oxide_tpy': dri_result['mass_flows']['oxide_tpy'],
                'dri_gangue_tpy': (
                    dri_result['mass_flows']['iron_ore_tpy']
                    - dri_result['mass_flows']['oxide_tpy']
                ),
                'graphite_total_tpy': total_graphite_tpy,
                'iron_ore_tpy': iron_ore_tpy,
                'ch4_feed_tpy': ch4_tpy_calc,
                'ch4_converted_tpy': hazer_result.get('mass_balance', {}).get(
                    'ch4_consumed_kg_h', h2_production_kg_per_h * MP_CH4_PER_KG_H2
                ) * cfg.operating_hours / 1000,
                'ch4_purged_tpy': hazer_result.get('mass_balance', {}).get(
                    'ch4_purged_kg_h', 0.0
                ) * cfg.operating_hours / 1000,
                'h2_production_kg_per_h': h2_production_kg_per_h,
                # DRI off-gas and EAF process losses (authoritative — from
                # DRIReactor and ElectricArcFurnace modules; close the mass balance)
                'h2o_from_dri_tpy': h2o_from_dri_tpy,
                'eaf_carbon_tpy': eaf_carbon_needed_tpy,
                'eaf_co2_tpy': eaf_co2_tpy,
                'eaf_losses_tpy': eaf_losses_tpy,
                # Hazer catalyst makeup (iron-ore consumed with graphite product)
                'catalyst_makeup_tpy': hazer_result.get('mass_balance', {}).get('catalyst_makeup_tpy', 0.0),
                'fe_makeup_tpy': hazer_result.get('mass_balance', {}).get('fe_makeup_tpy', 0.0),
                # specific intensities
                'h2_kg_per_t_dri': h2_for_dri_tpy * 1000 / dri_tpy,
                'graphite_kg_per_kg_h2': total_graphite_tpy * 1000 / (h2_for_dri_tpy * 1000),
                'h2o_kg_per_t_dri': h2o_from_dri_tpy * 1000 / dri_tpy if dri_tpy > 0 else 0.0,
            },

            'energy_flows': {
                'eaf_elec_kw': eaf_elec_kw,
                'eaf_elec_mwh_yr': eaf_elec_mwh_yr,
                'eaf_energy_kwh_per_t': eaf_energy_net_kwh_per_t,
                # Authoritative EAF energy outputs (from ElectricArcFurnace module)
                'eaf_electrical_power_kw': eaf_electrical_power_kw,
                'eaf_energy_per_tonne_kwh': eaf_energy_per_tonne_kwh,
                'eaf_waste_heat_kw': eaf_waste_heat_kw,
                # Authoritative DRI energy outputs (from DRIReactor module)
                'dri_reaction_heat_kw': dri_reaction_heat_kw,
                'dri_preheat_required_kw': dri_preheat_required_kw,
                'hot_dri_credit_kwh_per_t': _hot_dri_credit_kwh_per_t,
                'hazer_thermal_kw': hazer_thermal_kw,
                'hazer_aux_elec_kw': hazer_aux_elec_kw,
                'dri_aux_kw': dri_aux_kw,
                'dri_waste_heat_kw': dri_waste_heat_kw,
                'dri_waste_heat_recovered_kw': dri_waste_heat_recovered_kw,
                # Electric process heating for the heat that neither TES nor
                # heat recovery covers: induction for the reactor endotherm (in
                # 'induction' mode) plus resistive top-up of the TES-servable
                # duty. `process_heat_elec_*` is the sum; part of total_elec_demand.
                'mp_heating_mode': cfg.mp_heating_mode,
                'mp_induction_efficiency': cfg.mp_induction_efficiency,
                'mp_induction_elec_kw': mp_induction_elec_kw,
                'mp_induction_elec_mwh_yr': mp_induction_elec_kw * cfg.operating_hours / 1000,
                'process_heat_resistive_elec_kw': process_heat_resistive_elec_kw,
                'process_heat_resistive_elec_mwh_yr': (
                    process_heat_resistive_elec_kw * cfg.operating_hours / 1000
                ),
                'process_heat_elec_kw': process_heat_elec_kw,
                'process_heat_elec_mwh_yr': process_heat_elec_kw * cfg.operating_hours / 1000,
                # `total_elec_demand` includes TES charging; `consumer_elec_demand`
                # does not. The grid/renewable split is billed on the consumer
                # figure — see Step 8. Reading the wrong one is how TES charging
                # would silently acquire a grid bill it never incurs.
                'consumer_elec_demand_kw': consumer_elec_demand_kw,
                'consumer_elec_demand_mwh_yr': consumer_elec_demand_mwh_yr,
                'total_elec_demand_kw': total_elec_demand_kw,
                'total_elec_demand_mwh_yr': total_elec_demand_mwh_yr,
                # `renewable_mwh_yr` is TOTAL renewable generation (loads + TES
                # charging); `renewable_load_mwh_yr` is the load-serving part.
                'renewable_mwh_yr': renewable_mwh_yr,
                'renewable_load_mwh_yr': renewable_load_mwh_yr,
                'grid_mwh_yr': grid_mwh_yr,
                'tes_capacity_mwh_th': tes_energy_capacity_mwh,
                'tes_graphite_medium_t': tes_graphite_medium_t,
                'tes_process_heat_kw': total_process_heat_kw,
                # `tes_charge_mwh_yr` is the ELECTRICAL charging energy — the part
                # that reaches the busbar. Surplus hot gas covers the rest.
                'tes_charge_elec_kw': tes_charge_elec_kw,
                'tes_charge_mwh_yr': tes_charge_mwh_yr,
                'tes_charge_total_kw': tes_charge_total_kw,
                'tes_charge_from_surplus_kw': tes_charge_from_surplus_kw,
                'tes_charge_from_surplus_mwh_yr': (
                    tes_charge_from_surplus_kw * cfg.operating_hours / 1000
                ),
                'dri_net_heat_kw': dri_net_heat_kw,
                'renewable_mw_needed': renewable_mw_needed,
                'ng_energy_mwh_yr': ng_energy_mwh_yr,
                'total_energy_input_mwh_yr': total_energy_input_mwh_yr,
                'total_useful_energy_out_mwh_yr': total_useful_energy_out_mwh_yr,
                # Hazer-only electrical energy intensity (kWh_e per kg H₂ produced).
                # 'heated_solids': endothermic duty is supplied via TES charged
                # electrically. Dividing by TES_EFFICIENCY_HEAT (0.90) is correct
                # and is NOT a misapplied charge efficiency: delivering Q of heat
                # requires Q/0.90 drawn from the store, which requires
                # Q/0.90/TES_EFFICIENCY_CHARGE (=1.00) of electricity in.
                # 'induction': the duty is drawn through the coil at
                # `mp_induction_efficiency` instead.
                # Now reconciled with validate_hazer_presentation.py: adds PSA,
                # site auxiliaries, and H₂ delivery compression to match
                # Hazer slide 10 (8–10 kWh/kg vs SMR 13).
                'hazer_energy_intensity_kwh_per_kg_h2': _hazer_energy_intensity_kwh_per_kg_h2(
                    hazer_thermal_kw=hazer_thermal_kw,
                    hazer_aux_elec_kw=hazer_aux_elec_kw,
                    h2_production_kg_per_h=h2_production_kg_per_h,
                    tes_efficiency=(
                        TES_EFFICIENCY_HEAT if tes_serves_endotherm
                        else cfg.mp_induction_efficiency
                    ),
                ),
                # MP plant electrical breakdown — needed by the TES merit-dispatch
                # so it can route TPV electricity to PSA / site aux / H₂ compression
                # alongside the EAF as candidate electricity sinks.
                'mp_aux_kwh_per_kg_h2': mp_aux_kwh_per_kg_h2,
                'mp_aux_elec_mwh_yr':   hazer_aux_elec_kw * cfg.operating_hours / 1000,
                'dri_aux_elec_mwh_yr':  dri_aux_kw * cfg.operating_hours / 1000,
                # Process temperatures — model-authoritative, not hardcoded
                'mp_reactor_temperature_C':       round(hazer_config.reactor_temperature_K - 273.15),
                'mp_feed_preheat_temperature_C':  round(hazer_config.feed_preheat_temp_K - 273.15),
                'mp_product_cooling_temperature_C': round(hazer_config.product_cooling_temp_K - 273.15),
                'dri_reactor_temperature_C':      dri_result['temperatures']['reactor_C'],
                'eaf_tapping_temperature_C':      eaf_result['temperatures']['tapping_C'],
                'tes_storage_temperature_C':      TES_T_MAX_C,
            },

            'graphite_allocation': {
                'total_tpy': total_graphite_tpy,
                'tes_tpy': alloc_tes,
                'eaf_carbon_tpy': alloc_eaf_carbon,
                'battery_tpy': alloc_battery,
                'commodity_tpy': alloc_commodity,
                'tes_fraction': cfg.graphite_tes_fraction,
                'eaf_fraction': alloc_eaf_carbon / total_graphite_tpy if total_graphite_tpy else 0.0,
                'battery_fraction': cfg.graphite_battery_fraction,
                'commodity_fraction': alloc_commodity / total_graphite_tpy if total_graphite_tpy else 0.0,
            },

            'graphite_revenue': {
                'tes_usd_m_yr': graphite_revenue_tes / 1e6,
                'eaf_usd_m_yr': graphite_revenue_eaf / 1e6,
                'battery_usd_m_yr': graphite_revenue_battery / 1e6,
                'commodity_usd_m_yr': graphite_revenue_commodity / 1e6,
                'total_usd_m_yr': total_graphite_revenue_usd / 1e6,
                'blended_price_usd_per_t': blended_graphite_price,
            },

            'economics': {
                # CAPEX (A$ M)
                'capex_mp_reactor_usd_m': capex_mp_reactor_usd_m,
                'capex_dri_usd_m': capex_dri_usd_m,
                'capex_eaf_usd_m': capex_eaf_usd_m,
                'capex_tes_usd_m': capex_tes_usd_m,
                'capex_renewable_usd_m': capex_renewable_usd_m,
                # Direct (battery-limits installed) vs indirects — keep separate so a
                # waterfall can show them and so external benchmarks can be compared
                # on a stated basis rather than against an all-in number.
                'capex_direct_usd_m': capex_direct_usd_m,
                'capex_epcm_usd_m': capex_epcm_usd_m,
                'capex_contingency_usd_m': capex_contingency_usd_m,
                'capex_owners_usd_m': capex_owners_usd_m,
                'total_capex_usd_m': total_capex_usd_m,
                # Annualised CAPEX
                'annual_capex_usd_m': annual_capex_usd / 1e6,
                # OPEX (A$ M/yr)
                'ng_cost_usd_m_yr': ng_cost_usd_yr / 1e6,
                'iron_ore_cost_usd_m_yr': iron_ore_cost_usd_yr / 1e6,
                'catalyst_cost_usd_m_yr': catalyst_cost_usd_yr / 1e6,
                'elec_cost_usd_m_yr': elec_cost_usd_yr / 1e6,
                'fixed_om_usd_m_yr': fixed_om_usd_yr / 1e6,
                'eaf_carbon_cost_usd_m_yr': eaf_carbon_cost_usd_yr / 1e6,
                'steel_consumables_usd_m_yr': steel_consumables_usd_yr / 1e6,
                'labour_usd_m_yr': labour_usd_yr / 1e6,
                'total_opex_usd_m_yr': total_opex_usd_yr / 1e6,
                # Revenues (A$ M/yr)
                'steel_revenue_usd_m_yr': steel_revenue_usd_yr / 1e6,
                'graphite_revenue_usd_m_yr': graphite_revenue_usd_yr / 1e6,
                'carbon_credit_revenue_usd_m_yr': carbon_credit_revenue_usd_yr / 1e6,
                'total_revenue_usd_m_yr': total_revenue_usd_yr / 1e6,
                # Key metrics
                'LCOP_steel_usd_per_t': lcop_steel_usd_per_t,
                'net_cost_usd_m_yr': net_cost_usd_yr / 1e6,
                'ebitda_usd_m_yr': (total_revenue_usd_yr - total_opex_usd_yr) / 1e6,
                # H₂-provider carbon credit — based on emissions avoided vs SMR grey H₂
                # (not the full system credit). Sourced from MP plant emissions model;
                # scaled by renewable fraction (clean-energy credential requirement).
                'h2_carbon_credit_per_kg': (
                    (hazer_result or {}).get('emissions', {})
                    .get('avoided_vs_smr_kg_co2_per_kg_h2', 0.0)
                    * cfg.carbon_credit_usd_per_t / 1000.0
                    * cfg.renewable_fraction
                    if cfg.include_carbon_credit else 0.0
                ),
            },

            'emissions': {
                # Scope 1: direct process CO₂ from EAF carbon injection (authoritative
                # — computed by ElectricArcFurnace.run from DRI + carbon stoichiometry,
                # at the configured oxidation fraction)
                'eaf_scope1_co2_tpy': eaf_co2_tpy,
                'eaf_scope1_kg_co2_per_t_steel': (
                    eaf_co2_tpy * 1000 / cfg.steel_tpy if cfg.steel_tpy > 0 else 0.0
                ),
                'eaf_carbon_oxidation_fraction': cfg.eaf_carbon_oxidation_fraction,
                # Scope 2: grid electricity emissions
                'grid_emissions_tpy': grid_emissions_tpy,
                # Scope 3 (upstream): ore pelletisation emissions.
                # Bhaskar 2021 (EU-28): ~120 kg CO2/t steel for fossil-fired
                # pelletising; HYBRIT-style fossil-free pelletising ≈ 0.
                'pellet_upstream_co2_tpy': cfg.pellet_upstream_co2_kg_per_t_steel * cfg.steel_tpy / 1000,
                'pellet_upstream_kg_co2_per_t_steel': cfg.pellet_upstream_co2_kg_per_t_steel,
                'bfbof_baseline_emissions_tpy': bfbof_baseline_emissions_tpy,
                'emission_reduction_tpy': emission_reduction_tpy,
                # Scope 1+2 only (operational footprint at the steel mill)
                'emissions_intensity_kg_co2_per_t_steel': (
                    (eaf_co2_tpy + grid_emissions_tpy) * 1000 / cfg.steel_tpy
                    if cfg.steel_tpy > 0 else 0.0
                ),
                # Scope 1+2+3 including upstream pelletising (full cradle-to-gate
                # operational + upstream materials emissions intensity)
                'cradle_to_gate_kg_co2_per_t_steel': (
                    (eaf_co2_tpy + grid_emissions_tpy) * 1000 / cfg.steel_tpy
                    + cfg.pellet_upstream_co2_kg_per_t_steel
                    if cfg.steel_tpy > 0 else 0.0
                ),
                'grid_emissions_kg_co2_per_mwh': cfg.grid_emissions_kg_co2_per_mwh,
            },

            'performance': {
                # DRI
                'dri_metallization': dri_metallization,
                'dri_fe_content': dri_fe_content,
                'dri_residence_time_hr': dri_residence_time_hr,
                # EAF
                'eaf_efficiency': eaf_efficiency,
                'eaf_loss_fraction': (
                    eaf_losses_tpy / dri_tpy if dri_tpy > 0 else 0.0
                ),
            },

            'thermal_efficiency': {
                'system_thermal_efficiency_pct': thermal_efficiency_pct,
                'steel_energy_out_mwh_yr': steel_energy_out_mwh_yr,
                'h2_energy_out_mwh_yr': h2_energy_out_mwh_yr,
                'total_useful_out_mwh_yr': total_useful_energy_out_mwh_yr,
                'total_input_mwh_yr': total_energy_input_for_eff_mwh_yr,
            },

            # STALE snapshot — `enhance_result` revises `renewable_mwh_yr` and
            # `grid_mwh_yr` in `energy_flows` for TPV displacement but never
            # touches these copies, so they already disagree whenever TES
            # discharges electricity. Read `energy_flows` instead. Kept only
            # because an orphan analysis script still reads it.
            'renewable_metrics': {
                'renewable_fraction': cfg.renewable_fraction,
                'renewable_penetration_pct': cfg.renewable_fraction * 100,
                'renewable_mw_needed': renewable_mw_needed,
                'renewable_mwh_yr': renewable_mwh_yr,
                'grid_mwh_yr': grid_mwh_yr,
                'tes_capacity_mwh_th': tes_energy_capacity_mwh,
            },

            'green_premium': {
                'LCOP_steel_usd_per_t': lcop_steel_usd_per_t,
                'bfbof_baseline_usd_per_t': bfbof_baseline_usd_per_t,
                'green_premium_usd_per_t': green_premium_usd_per_t,
                'green_premium_pct': (
                    green_premium_usd_per_t / bfbof_baseline_usd_per_t * 100
                ),
            },

            'config': {
                'steel_tpy': cfg.steel_tpy,
                'operating_hours': cfg.operating_hours,
                'renewable_fraction': cfg.renewable_fraction,
                'ng_price_usd_per_gj': cfg.ng_price_usd_per_gj,
                'graphite_blended_price': blended_graphite_price,
                'include_carbon_credit': cfg.include_carbon_credit,
                'carbon_credit_usd_per_t': cfg.carbon_credit_usd_per_t,
                'ore_type': cfg.ore_type,
                'ore_formula': dri_result['metadata']['ore_formula'],
                'ore_label': dri_result['metadata']['ore_label'],
                # Consumed by enhance_result section 6 (DCF) and by the dashboard
                # to annualise CAPEX. Before 2026-07-29 this was absent, so the
                # DCF silently fell back to the 8% constant and NPV/IRR/payback
                # did not respond to `discount_rate` at all.
                'discount_rate': cfg.discount_rate,
                'project_life_years': cfg.project_life_years,
                'fixed_om_fraction': FIXED_OM_FRACTION,
            }
        }

        result = enhance_result(result, cfg)
        return result


if __name__ == '__main__':
    controller = IntegratedSystemController()
    result = controller.run()
    print(f"LCOP steel:    ${result['economics']['LCOP_steel_usd_per_t']:,.0f} /t")
    print(f"LCOH H2:       ${result['economics']['lcoh_no_credit_usd_per_kg']:.2f} /kg H2  (Hazer-only, no byproduct credit)")
    print(f"Total CAPEX:   ${result['economics']['total_capex_usd_m']:.1f} M")
    print(f"Graphite rev:  ${result['graphite_revenue']['total_usd_m_yr']:.1f} M/yr")
    print(f"Thermal eff:   {result['thermal_efficiency']['system_thermal_efficiency_pct']:.1f}%")
    print(f"Green premium: ${result['green_premium']['green_premium_usd_per_t']:,.0f} /t vs BF-BOF")
