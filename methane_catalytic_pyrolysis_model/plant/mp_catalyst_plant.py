"""
A complete catalytic methane pyrolysis plant model

Integrates:
- Methane pyrolysis reactor
- PSA separation
- Heat integration
- Mass and energy balances
- Economic calculations

Based on Hazer process parameters and literature data
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from methane_catalytic_pyrolysis_model.core.enthalpy import EnthalpyCalculator, Stream
from methane_catalytic_pyrolysis_model.core.reactors import FluidizedBedReactor, CounterCurrentMPR
from methane_catalytic_pyrolysis_model.core.catalyst import CatalystProperties, CatalystLifecycle
from methane_catalytic_pyrolysis_model.economics import LCOH, GraphiteLedger, FinancialParameters
from methane_catalytic_pyrolysis_model.constants.process import MP_CH4_PER_KG_H2, MP_C_PER_KG_H2
from methane_catalytic_pyrolysis_model.constants.physical import MW_CH4, MW_CO2, MW_H2, R,H2_HHV_MJ_PER_KG,CH4_HHV_MJ_PER_KG,H2_HHV_MWH_PER_KG
from methane_catalytic_pyrolysis_model.constants.economic import NG_PRICE_SA_AUD_PER_GJ

@dataclass
class MethanePyrolysisPlantConfig:
    """Configuration parameters for Methane Pyrolysis plant"""
    # Production capacity
    h2_production_kg_per_h: float = 7600  # 7.6 t/h H2

    # Reactor parameters
    reactor_temperature_K: float = 1223.15  # 950°C
    reactor_pressure_bar: float = 1.0  # Atmospheric
    single_pass_conversion: float = 0.70  # 70% single pass
    overall_conversion: float = 0.90  # 90% with recycle

    # Stoichiometry. Defaults come from MW-derived constants (see
    # constants/process.py). These are the stoichiometric (consumed) ratios
    # and do not change with conversion. Override only for non-ideal selectivity.
    ch4_per_kg_h2: float = MP_CH4_PER_KG_H2   # 3.978 kg CH4 consumed / kg H2
    graphite_per_kg_h2: float = MP_C_PER_KG_H2  # 2.978 kg C produced / kg H2

    # --- Reactor physics integration ---
    # When use_reactor_physics=True (default), temperature, pressure, and
    # reactor_type drive conversion via the analytic CSTR / CC-MPR model in
    # core/reactors.py.  The results override single_pass_conversion and set
    # the effective fresh CH4 feed (ch4_feed_per_kg_h2 > ch4_per_kg_h2 when
    # conversion < 100%).
    use_reactor_physics: bool = True
    reactor_type: str = 'CC-MPR'             # 'FBR' or 'CC-MPR'
    catalyst_type: str = 'hematite'
    catalyst_particle_diameter_m: float = 0.001  # 1 mm
    # Space time τ = m_cat / Q_CH4  [kg·s/mol].  Calibrated so that the
    # analytic CSTR gives X_sp ≈ 0.70 at 950 °C / 1 bar (FBR base case).
    catalyst_space_time_kg_s_per_mol: float = 1.22
    # Pressure profile ordered HIGH→LOW per patent US 2024/0327212 A1:
    # gas enters at stage 0 (high P), exits at stage n-1 (low P).
    cc_mpr_pressure_profile_bar: List[float] = field(default_factory=lambda: [12.0, 4.0, 1.0])
    cc_mpr_n_stages: int = 3
    # Fraction of unconverted CH4 that is purged / lost as tail gas rather than
    # recycled.  Drives overall_conversion from single_pass_conversion.
    recycle_purge_fraction: float = 0.10

    # Catalyst lifecycle — flow-through consumption model (CatalystLifecycle).
    # ΔC_max is the carbon utility: cumulative g_C delivered per g_Fe before the
    # particle fragments and exits with the graphite product.
    #
    # 9.0 g_C/g_Fe — measured carbon yield for Hazer iron-ore catalyst across
    # all ore types tested (analytical Fe₂O₃, analytical Fe₃O₄, high-grade
    # hematite Pilbara, goethite Yandi). Source: patent US 2024/0327212 A1,
    # Figure 6 (850 °C, atmospheric pressure, 19 hr run).
    # The earlier 5.0 g_C/g_Fe (Pathak & McFarland 2024, 1-bar FBR deactivation
    # endpoint) was from a different catalyst/architecture and underestimates
    # Hazer utility by ~1.8×.
    carbon_utility_g_per_g_Fe: float = 9.0
    sintering_loss_fraction_yr: float = 0.02     # secondary irreversible loss (fraction of inventory/yr)

    fe_catalyst_per_kg_c: float = 0.31  # legacy — kept for backward-compat call sites; unused when use_reactor_physics=True

    # Energy requirements
    electricity_mwh_per_tonne_h2: float = 0.10  # Electrical auxiliaries <-this should be calcualted based on the mass balance and process assumptions, not a fixed input. To review.
    gas_gj_per_tonne_c: float = 86  # Fuel gas for process heat

    # Temperatures
    feed_preheat_temp_K: float = 673.15  # 400°C
    product_cooling_temp_K: float = 343.15  # 70°C

    # PSA parameters
    psa_h2_purity: float = 0.99999  # 99.999%
    psa_h2_recovery: float = 0.90  # 90%
    psa_electricity_mwh_per_tonne_h2: float = 0.08

    # Economic parameters
    # - NPV: $80-100M USD for 50,000+ t/year plant (20-year license)
    # - H2 production costs: $1.00/kg (US), $1.50-2.30/kg (Europe/Australia)
    # - Graphite value: $200-300/tonne ($0.20-0.30/kg) conservative estimate
    capex_usd_per_tpd_h2: float = 2.8e6  # $2.8M per tonne/day H2 capacity (calibrated to Hazer data)
    fixed_opex_percent_capex: float = 0.02  # 2% of CAPEX per year
    plant_availability: float = 0.90  # 90% uptime

    # First-of-a-kind CAPEX uplift. Applied as a multiplier on `capex_usd_per_tpd_h2`.
    # 1.0  = NOAK (Nth-of-a-kind, calibrated to Hazer's announced commercial figures)
    # 1.3  = late-FOAK / 2nd commercial unit (Merrow, RAND process-plant literature avg)
    # 1.5  = FOAK / first commercial deployment (DOE H2A, IEA H₂ assumption for novel processes)
    # 1.8  = aggressive FOAK with high process+project contingency (AACE Class 4, +50% upper bound)
    foak_capex_multiplier: float = 1.0

    # Market prices — Australian base case, aligned with IntegratedSystemConfig defaults.
    # Override per region: US Henry Hub ng=$3.5/GJ; European grid ~220 g CO2/MWh.
    ng_price_usd_per_gj: float = NG_PRICE_SA_AUD_PER_GJ  # A$/GJ — large-industrial long-term contract, SA base (constants/economic.py)
    electricity_price_usd_per_mwh: float = 80.0     # Australian grid average
    fe_ore_price_usd_per_kg: float = 0.20           # Low grade catalyst ore (~$200/t low-grade)
    graphite_price_usd_per_kg: float = 0.30         # $300/t commodity baseline
    h2_selling_price_usd_per_kg: float = 2.50
    carbon_credit_usd_per_tonne_co2: float = 30.0   # Conservative (no scheme / voluntary)

    # Grid emissions intensity — kg CO2/MWh
    # Australian NEM average ~150; Norwegian hydro ~18; NSW coal ~550
    grid_emissions_intensity_kg_co2_per_mwh: float = 150.0

    # Financial
    financial_params: FinancialParameters = field(default_factory=FinancialParameters)


class MP_catalyst_Plant:
    """
    Complete Methane Pyrolysis (Hazer) plant model
    """

    def __init__(self, config: Optional[MethanePyrolysisPlantConfig] = None):
        self.config = config or MethanePyrolysisPlantConfig()
        self.mass_balance = None
        self.energy_balance = None
        self.economics_result = None
        self.enthalpy_calc = EnthalpyCalculator()

    def _compute_reactor_conversion(self) -> Dict[str, float]:
        """
        Use core/reactors.py physics to compute single-pass and overall conversion.

        The analytic CSTR (FBR) or iterative CC-MPR solver is driven by
        reactor_temperature_K, reactor_pressure_bar, reactor_type, and
        catalyst_space_time_kg_s_per_mol.  Results are capped by thermodynamic
        equilibrium inside solve_steady_state().

        Returns:
            dict with keys: single_pass_conversion, overall_conversion, Da
        """
        cfg = self.config

        # Molar CH4 feed estimate from target H2 production (stoichiometric basis)
        h2_kg_s = cfg.h2_production_kg_per_h / 3600.0
        Q_CH4_mol_s = (h2_kg_s / MW_H2) * 1000.0 / 2.0   # mol/s

        cat_props = CatalystProperties(
            catalyst_type=cfg.catalyst_type,
            particle_diameter=cfg.catalyst_particle_diameter_m,
        )
        T = cfg.reactor_temperature_K
        P = cfg.reactor_pressure_bar * 1e5  # Pa

        if cfg.reactor_type == 'CC-MPR':
            n = cfg.cc_mpr_n_stages
            pressure_profile = [p * 1e5 for p in cfg.cc_mpr_pressure_profile_bar]
            per_stage_m_cat = Q_CH4_mol_s * cfg.catalyst_space_time_kg_s_per_mol / n
            reactor_params = {
                'diameter': 1.0,   # dummy geometry — analytic CSTR doesn't use it
                'height': 1.0,
                'catalyst': cat_props,
                'catalyst_mass': per_stage_m_cat,
            }
            total_m_cat = per_stage_m_cat * n
            M_circ = total_m_cat / (n * 3600.0)   # ~1 h residence per stage
            cc_mpr = CounterCurrentMPR(
                n_reactors=n,
                pressure_profile=pressure_profile,
                temperature=T,
                reactor_params=reactor_params,
            )
            result = cc_mpr.solve_system(Q_CH4_mol_s, M_catalyst_circ=M_circ)
            X_sp = float(result['total_conversion']) / 100.0
            Da = None
            m_cat = total_m_cat
            # CC-MPR: use average carbon loading across all stages as deposition rate
            n_C_total = float(np.sum(result['n_C']))   # mol/s total carbon
            r_C_per_kg = n_C_total / max(m_cat, 1e-9)
        else:  # FBR (default)
            m_cat = Q_CH4_mol_s * cfg.catalyst_space_time_kg_s_per_mol
            reactor = FluidizedBedReactor(
                diameter=1.0,
                height=1.0,
                T=T,
                P=P,
                catalyst_properties=cat_props,
                catalyst_mass=m_cat,
            )
            result = reactor.solve_steady_state(Q_CH4_mol_s)
            X_sp = float(result['conversion']) / 100.0
            Da = result.get('Da')
            r_C_per_kg = float(result.get('carbon_loading', 0.0))  # mol_C/(kg_cat·s)

        # Overall conversion with recycle + purge model:
        #   X_overall = X_sp / (1 − (1−p)·(1−X_sp))
        p = cfg.recycle_purge_fraction
        denom = 1.0 - (1.0 - p) * (1.0 - X_sp)
        X_overall = X_sp / denom if denom > 1e-9 else X_sp
        X_overall = min(X_overall, 1.0)

        # H₂ mole fraction in reactor outlet: y_H₂ = 2X / (1 + 2X)
        h2_mole_fraction = (2.0 * X_sp) / (1.0 + 2.0 * X_sp) if X_sp > 0 else 0.0

        return {
            'single_pass_conversion': X_sp,
            'overall_conversion':     X_overall,
            'Da':                     Da,
            'm_cat_kg':               m_cat,
            'r_C_mol_per_kg_s':       r_C_per_kg,
            'h2_mole_fraction':       h2_mole_fraction,
        }

    def calculate_mass_balance(self) -> Dict[str, float]:
        """
        Calculate complete mass balance for the plant

        Returns:
            Dictionary with flow rates (kg/h)
        """
        # --- Conversion: physics-driven or config input ---
        if self.config.use_reactor_physics:
            reactor_conv = self._compute_reactor_conversion()
            X_sp            = reactor_conv['single_pass_conversion']
            X_overall       = reactor_conv['overall_conversion']
            m_cat_kg        = reactor_conv['m_cat_kg']
            r_C_mol_per_kg_s = reactor_conv['r_C_mol_per_kg_s']
            h2_mol_frac     = reactor_conv['h2_mole_fraction']
            physics_mode    = self.config.reactor_type
        else:
            X_sp            = self.config.single_pass_conversion
            X_overall       = self.config.overall_conversion
            physics_mode    = 'fixed'
            # Estimate catalyst inventory and deposition rate from stoichiometry
            h2_kg_s         = self.config.h2_production_kg_per_h / 3600.0
            Q_CH4_mol_s     = (h2_kg_s / MW_H2) * 1000.0 / 2.0
            m_cat_kg        = Q_CH4_mol_s * self.config.catalyst_space_time_kg_s_per_mol
            r_C_mol_per_kg_s = (Q_CH4_mol_s * X_sp) / max(m_cat_kg, 1e-9)
            h2_mol_frac     = (2.0 * X_sp) / (1.0 + 2.0 * X_sp)

        # --- Mass flows ---
        h2_production = self.config.h2_production_kg_per_h

        # PSA: the reactor must make the gross H2; the slip leaves in the tail gas.
        h2_gross       = h2_production / self.config.psa_h2_recovery
        h2_lost_in_psa = h2_gross - h2_production

        # Stoichiometric (consumed) basis — fixed by CH4 → C + 2H2, on GROSS H2.
        # Computing these from the net product left the PSA slip with no methane
        # behind it (hydrogen balance +11 % at 90 % recovery).
        ch4_consumed    = h2_gross * self.config.ch4_per_kg_h2   # 3.978 kg/kg gross H2
        graphite_production = h2_gross * self.config.graphite_per_kg_h2  # 2.978 kg/kg gross H2

        # Fresh feed accounts for purge losses at the physics-derived conversion.
        # ch4_feed_per_kg_h2 = 3.978 / (X_overall · PSA recovery) per kg net H2
        ch4_fresh_feed  = ch4_consumed / X_overall
        ch4_purged      = ch4_fresh_feed - ch4_consumed  # lost to tail gas / purge

        # Single source of truth for operating hours — used by lifecycle AND mass balance dict
        op_hours = 8760.0 * self.config.plant_availability

        # Catalyst lifecycle — physics-derived makeup rate
        cat_props_for_lifecycle = CatalystProperties(
            catalyst_type=self.config.catalyst_type,
            particle_diameter=self.config.catalyst_particle_diameter_m,
        )
        lifecycle = CatalystLifecycle(
            catalyst_props             = cat_props_for_lifecycle,
            m_cat_inventory_kg         = m_cat_kg,
            T_K                        = self.config.reactor_temperature_K,
            operating_hours_yr         = op_hours,
            carbon_utility_g_per_g_Fe  = self.config.carbon_utility_g_per_g_Fe,
            sintering_loss_fraction_yr = self.config.sintering_loss_fraction_yr,
            catalyst_cost_usd_per_t    = self.config.fe_ore_price_usd_per_kg * 1000.0,
        )
        lc    = lifecycle.makeup_analysis(
            r_C_mol_per_kg_s   = r_C_mol_per_kg_s,
            c_production_kg_hr = graphite_production,
        )
        lc_em = lifecycle.fresh_reduction_emissions(lc['catalyst_makeup_kg_yr'], h2_mol_frac)

        # Hourly Fe makeup (kg_Fe/h) — what shows up in the mass-balance summary
        fe_catalyst_makeup = lc['fe_makeup_kg_yr'] / op_hours

        # Tail gas: purged unreacted CH4 + PSA H2 slip
        tail_gas_total = ch4_purged + h2_lost_in_psa
        tail_gas_heating_value_gj_per_h = (
            ch4_purged     * CH4_HHV_MJ_PER_KG  / 1000 +   # CH4 HHV: 55.5 GJ/t
            h2_lost_in_psa * H2_HHV_MJ_PER_KG / 1000      # H2  HHV: 142 GJ/t
        )
        # The energy balance burns all of it for reactor heat, so the purged
        # CH4's carbon leaves as CO2 (the H2 slip burns to water).
        tail_gas_co2_kg_h = ch4_purged * MW_CO2 / MW_CH4

        self.mass_balance = {
            # Inputs (fresh feed basis — what you purchase)
            'ch4_feed_kg_h': ch4_fresh_feed,
            'ch4_feed_per_kg_h2': ch4_fresh_feed / h2_production,
            'natural_gas_feed_kg_h': ch4_fresh_feed / 0.9,  # NG is ~90% CH4
            'fe_catalyst_makeup_kg_h': fe_catalyst_makeup,
            'fresh_water_kg_h': 0,

            # Reactor conversion (physics-driven or fixed)
            'ch4_consumed_kg_h': ch4_consumed,
            'ch4_purged_kg_h': ch4_purged,
            'conversion_single_pass': X_sp,
            'conversion_overall': X_overall,
            'physics_mode': physics_mode,

            # Products
            'h2_gross_kg_h': h2_gross,
            'h2_product_kg_h': h2_production,
            'h2_lost_psa_kg_h': h2_lost_in_psa,
            'graphite_product_kg_h': graphite_production,

            # Tail gas
            'tail_gas_total_kg_h': tail_gas_total,
            'tail_gas_heating_value_gj_h': tail_gas_heating_value_gj_per_h,
            'tail_gas_co2_kg_yr': tail_gas_co2_kg_h * op_hours,

            # Annual basis
            'operating_hours_per_year': op_hours,
            'h2_annual_tonnes':         h2_production    * op_hours / 1000.0,
            'graphite_annual_tonnes':   graphite_production * op_hours / 1000.0,

            # Catalyst lifecycle (flow-through, mass-balance derived)
            'catalyst_inventory_kg':              m_cat_kg,
            'catalyst_r_C_mol_per_kg_s':          r_C_mol_per_kg_s,
            'catalyst_h2_mole_fraction':          h2_mol_frac,
            'catalyst_residence_time_h':          lc['residence_time_h'],
            'catalyst_carbon_utility_g_per_g_Fe': lc['carbon_utility_g_per_g_Fe'],
            'catalyst_iron_mass_fraction':        lc['iron_mass_fraction'],
            'catalyst_flow_through_loss_kg_yr':   lc['flow_through_loss_kg_yr'],
            'catalyst_sintering_loss_kg_yr':      lc['sintering_loss_kg_yr'],
            'catalyst_makeup_kg_yr':              lc['catalyst_makeup_kg_yr'],
            'catalyst_makeup_tpy':                lc['catalyst_makeup_tpy'],
            'fe_makeup_kg_yr':                    lc['fe_makeup_kg_yr'],
            'fe_makeup_tpy':                      lc['fe_makeup_tpy'],
            'catalyst_reduction_co2_kg_yr':       lc_em['co2_kg_yr'],
            'catalyst_reduction_h2o_kg_yr':       lc_em['h2o_kg_yr'],
            'catalyst_co2_selectivity':           lc_em['co2_selectivity'],
            'catalyst_ore_oxygen_fraction':       lc_em['ore_oxygen_fraction'],
        }

        return self.mass_balance

    def calculate_energy_balance(self) -> Dict[str, float]:
        """
        Calculate complete energy balance using NASA 7-term polynomial thermodynamics.

        Reactor duty is computed from first principles:
          1. Feed sensible heat  — Stream enthalpy to heat fresh CH4 from preheat T to reactor T
          2. Reaction endothermy — Kirchhoff-corrected ΔH_rxn(T) for converted CH4 only
          3. Product heat recovery — H2 + graphite cooled from T_reactor to T_cool via HX
          4. Tail gas combustion  — HHV of purged CH4 + PSA H2 slip
          5. Net deficit → supplemental electric heating
          6. Feed compression     — isentropic work at P > 1 bar
        """
        if self.mass_balance is None:
            self.calculate_mass_balance()

        T_reactor = self.config.reactor_temperature_K
        T_feed    = self.config.feed_preheat_temp_K    # 400°C
        T_cool    = self.config.product_cooling_temp_K  # 70°C
        T_ref     = 298.15

        ch4_feed_kg_h     = self.mass_balance['ch4_feed_kg_h']
        ch4_consumed_kg_h = self.mass_balance['ch4_consumed_kg_h']
        h2_gross_kg_h     = self.mass_balance['h2_gross_kg_h']
        graphite_kg_h     = self.mass_balance['graphite_product_kg_h']
        h2_annual_tonnes  = self.mass_balance['h2_annual_tonnes']
        op_hours          = self.mass_balance['operating_hours_per_year']

        # ── 1. Feed sensible heat ─────────────────────────────────────────────
        # All fresh CH4 (including fraction that will be purged) must be heated
        # from preheat temperature to reactor temperature.
        feed_preheat = Stream('CH4_preheat', 'CH4', ch4_feed_kg_h, T_feed)
        feed_hot     = Stream('CH4_hot',     'CH4', ch4_feed_kg_h, T_reactor)
        Q_sensible_kw = feed_hot.get_enthalpy_flow() - feed_preheat.get_enthalpy_flow()

        # ── 2. Reaction endothermy — Kirchhoff-corrected ΔH_rxn(T) ──────────
        # ΔH_rxn(T) = ΔH°_rxn(298) + ΔCp_integrated(298→T)
        #           = ΔH°_rxn(298) + [ΔH_sensible(products) − ΔH_sensible(reactant)]
        # where ΔH_sensible(X, T) = (H(T) − H(298)) = calculate_enthalpy(T_ref) × MW [kJ/mol]
        def _sensible_kJ_per_mol(species: str, T: float, MW_g_mol: float) -> float:
            # calculate_enthalpy() returns J/g ÷ 1000 (labelled as kJ/kg but 1000× too small).
            # Multiplying by MW in g/mol — rather than kg/mol — absorbs that factor so the
            # result is correct in kJ/mol: (J/g ÷ 1000) × (g/mol) = J/mol ÷ 1000 = kJ/mol.
            s = Stream('_tmp', species, 1.0, T)
            return s.calculate_enthalpy(T_ref) * MW_g_mol

        Hf298 = {'CH4': -74.87, 'C': 0.0, 'H2': 0.0}  # kJ/mol
        delta_H_rxn_kJ_mol = (
            (Hf298['C']  + _sensible_kJ_per_mol('C',   T_reactor, 12.011)) +
            2 * (Hf298['H2'] + _sensible_kJ_per_mol('H2', T_reactor,  2.016)) -
            (Hf298['CH4'] + _sensible_kJ_per_mol('CH4', T_reactor, 16.043))
        )
        # Reaction heat scales with moles of CH4 actually converted
        n_ch4_converted_mol_h = ch4_consumed_kg_h * 1000.0 / 16.043
        # mol/h × kJ/mol / 3600 s/h = kJ/s = kW
        Q_reaction_kw = n_ch4_converted_mol_h * delta_H_rxn_kJ_mol / 3600.0

        Q_reactor_total_kw = Q_sensible_kw + Q_reaction_kw

        # ── 3. Heat recovery from hot product streams ─────────────────────────
        # H2 (gross, before PSA) and graphite both leave reactor at T_reactor.
        h2_hot = Stream('H2_hot', 'H2', h2_gross_kg_h,  T_reactor)
        c_hot  = Stream('C_hot',  'C',  graphite_kg_h,   T_reactor)
        Q_recovery_raw = self.enthalpy_calc.heat_recovery_potential(
            [h2_hot, c_hot], cool_to_temp=T_cool
        )
        Q_recovery_kw = Q_recovery_raw * 0.70  # 70% HX effectiveness

        # ── 4. Tail gas combustion heat ───────────────────────────────────────
        tail_gas_heat_kw = self.mass_balance['tail_gas_heating_value_gj_h'] * 1000.0 / 3.6

        # ── 5. Net external heat after process integration ────────────────────
        heat_available_kw   = Q_recovery_kw + tail_gas_heat_kw
        net_heat_required_kw = max(0.0, Q_reactor_total_kw - heat_available_kw)

        # ── 6. Electricity ────────────────────────────────────────────────────
        elec_pyrolysis_mwh_yr = h2_annual_tonnes * self.config.electricity_mwh_per_tonne_h2
        elec_psa_mwh_yr       = h2_annual_tonnes * self.config.psa_electricity_mwh_per_tonne_h2
        elec_aux_mwh_yr       = h2_annual_tonnes * 0.02

        # Feed compression — isentropic work for pressurising CH4 from 1 bar to P
        if self.config.reactor_pressure_bar > 1.1:
            gamma     = 1.31   # CH4 heat capacity ratio
            eta_comp  = 0.75   # polytropic efficiency
            P_ratio   = self.config.reactor_pressure_bar
            W_kJ_per_kg = (
                (gamma / (gamma - 1.0)) *
                (R * 1000.0 / MW_CH4) *   # J/(kg·K)
                298.15 *
                (P_ratio ** ((gamma - 1.0) / gamma) - 1.0) /
                eta_comp
            ) / 1000.0   # kJ/kg
            W_comp_kw = (ch4_feed_kg_h / 3600.0) * W_kJ_per_kg
            elec_compression_mwh_yr = W_comp_kw * op_hours / 1000.0
        else:
            elec_compression_mwh_yr = 0.0

        # Supplemental electric heating if heat balance is in deficit
        elec_heating_mwh_yr = (
            net_heat_required_kw * op_hours / 1000.0 if net_heat_required_kw > 0 else 0.0
        )

        total_electricity_mwh_yr = (
            elec_pyrolysis_mwh_yr + elec_psa_mwh_yr + elec_aux_mwh_yr +
            elec_heating_mwh_yr + elec_compression_mwh_yr
        )

        self.energy_balance = {
            # Thermal (MW / kW)
            'reactor_duty_mw':            Q_reactor_total_kw / 1000.0,
            'reactor_sensible_heat_mw':   Q_sensible_kw      / 1000.0,
            'reactor_reaction_heat_mw':   Q_reaction_kw      / 1000.0,
            'delta_H_rxn_kJ_per_mol':     delta_H_rxn_kJ_mol,
            'heat_recovery_mw':           Q_recovery_kw      / 1000.0,
            'tail_gas_heat_available_mw': tail_gas_heat_kw   / 1000.0,
            'net_heat_required_mw':       net_heat_required_kw / 1000.0,

            # Electrical (annual MWh/yr)
            'elec_pyrolysis_mwh_year':    elec_pyrolysis_mwh_yr,
            'elec_psa_mwh_year':          elec_psa_mwh_yr,
            'elec_auxiliaries_mwh_year':  elec_aux_mwh_yr,
            'elec_heating_mwh_year':      elec_heating_mwh_yr,
            'elec_compression_mwh_year':  elec_compression_mwh_yr,
            'total_electricity_mwh_year': total_electricity_mwh_yr,

            # Per unit
            'electricity_per_kg_h2_kwh':    total_electricity_mwh_yr * 1000.0 / (h2_annual_tonnes * 1000.0),
            'total_energy_per_kg_h2_mwh':   total_electricity_mwh_yr / (h2_annual_tonnes * 1000.0),
        }

        return self.energy_balance

    def calculate_emissions(self) -> Dict[str, float]:
        """
        Calculate GHG emissions (Scope 1, 2, 3)

        Returns:
            Dictionary with emissions breakdown (kg CO2e)
        """
        if self.mass_balance is None:
            self.calculate_mass_balance()
        if self.energy_balance is None:
            self.calculate_energy_balance()

        h2_annual_kg = self.mass_balance['h2_annual_tonnes'] * 1000

        # Scope 1: Direct emissions
        # The converted CH₄'s carbon stays solid; two streams still emit CO₂:
        #  - tail gas: purged unreacted CH₄ is burned for reactor heat in the
        #    energy balance, so its carbon must be booked here (0.10 kg CO₂/kg H₂
        #    for CC-MPR, 0.46 for FBR at default config);
        #  - fresh catalyst reduction: oxygen transfers to H₂ (→ H₂O) or trace
        #    carbon (→ CO₂); effectively zero at H₂ fractions > 0.3.
        cat_co2_kg_yr = self.mass_balance.get('catalyst_reduction_co2_kg_yr', 0.0)
        tail_gas_co2_kg_yr = self.mass_balance.get('tail_gas_co2_kg_yr', 0.0)
        scope_1_kg_co2_per_kg_h2 = (cat_co2_kg_yr + tail_gas_co2_kg_yr) / max(h2_annual_kg, 1.0)

        # Scope 2: Indirect from electricity (grid emissions)
        grid_intensity_kg_co2_per_mwh = self.config.grid_emissions_intensity_kg_co2_per_mwh
        total_elec_mwh = self.energy_balance['total_electricity_mwh_year']
        scope_2_kg_co2_per_kg_h2 = (
            total_elec_mwh * grid_intensity_kg_co2_per_mwh / h2_annual_kg
        )

        # Scope 3: Upstream (NG extraction, transmission)
        ch4_kg_per_kg_h2 = self.config.ch4_per_kg_h2
        ch4_leakage_rate = 0.005  # 0.5% (conservative)
        ch4_gwp = 28  # GWP100 for methane

        ng_upstream_emissions_kg_co2_per_kg_ch4 = 0.5  # Extraction, processing
        ch4_leakage_co2e_kg_per_kg_ch4 = ch4_leakage_rate * ch4_gwp

        scope_3_kg_co2_per_kg_h2 = ch4_kg_per_kg_h2 * (
            ng_upstream_emissions_kg_co2_per_kg_ch4 +
            ch4_leakage_co2e_kg_per_kg_ch4
        )

        total_emissions_kg_co2_per_kg_h2 = (
            scope_1_kg_co2_per_kg_h2 +
            scope_2_kg_co2_per_kg_h2 +
            scope_3_kg_co2_per_kg_h2
        )

        # Comparison: SMR with CCS
        smr_ccs_emissions_kg_co2_per_kg_h2 = 3.5  # Literature value
        smr_no_ccs_emissions_kg_co2_per_kg_h2 = 9.0

        # Avoided emissions
        avoided_vs_smr_kg_co2_per_kg_h2 = (
            smr_no_ccs_emissions_kg_co2_per_kg_h2 - total_emissions_kg_co2_per_kg_h2
        )

        # Carbon sequestration value (graphite)
        graphite_kg_per_kg_h2 = self.config.graphite_per_kg_h2
        co2_avoided_per_kg_c = 3.67  # kg CO2 per kg C (if graphite replaces combustion)
        carbon_sequestration_credit_kg_co2_per_kg_h2 = (
            graphite_kg_per_kg_h2 * co2_avoided_per_kg_c
        )

        return {
            'scope_1_kg_co2_per_kg_h2': scope_1_kg_co2_per_kg_h2,
            'scope_2_kg_co2_per_kg_h2': scope_2_kg_co2_per_kg_h2,
            'scope_3_kg_co2_per_kg_h2': scope_3_kg_co2_per_kg_h2,
            'total_emissions_kg_co2_per_kg_h2': total_emissions_kg_co2_per_kg_h2,
            'smr_ccs_comparison_kg_co2_per_kg_h2': smr_ccs_emissions_kg_co2_per_kg_h2,
            'smr_no_ccs_comparison_kg_co2_per_kg_h2': smr_no_ccs_emissions_kg_co2_per_kg_h2,
            'avoided_vs_smr_kg_co2_per_kg_h2': avoided_vs_smr_kg_co2_per_kg_h2,
            'carbon_sequestration_potential_kg_co2_per_kg_h2': carbon_sequestration_credit_kg_co2_per_kg_h2,
            'total_annual_emissions_tonnes_co2': total_emissions_kg_co2_per_kg_h2 * h2_annual_kg / 1000,
            'total_annual_avoided_tonnes_co2': avoided_vs_smr_kg_co2_per_kg_h2 * h2_annual_kg / 1000
        }

    def calculate_economics(self, graphite_ledger: Optional[GraphiteLedger] = None) -> Dict[str, float]:
        """
        Calculate complete economics including LCOH

        Args:
            graphite_ledger: Optional GraphiteLedger for detailed allocation

        Returns:
            Dictionary with economic results
        """
        if self.mass_balance is None:
            self.calculate_mass_balance()
        if self.energy_balance is None:
            self.calculate_energy_balance()

        h2_annual_kg = self.mass_balance['h2_annual_tonnes'] * 1000
        h2_capacity_tpd = self.config.h2_production_kg_per_h * 24 / 1000

        # CAPEX (NOAK basis × FOAK uplift; default multiplier=1.0 preserves NOAK)
        total_capex = (
            h2_capacity_tpd
            * self.config.capex_usd_per_tpd_h2
            * self.config.foak_capex_multiplier
        )

        # Fixed OPEX
        fixed_opex_annual = total_capex * self.config.fixed_opex_percent_capex

        # Variable OPEX components
        # Natural gas
        ng_annual_gj = (
            self.mass_balance['natural_gas_feed_kg_h'] *
            self.mass_balance['operating_hours_per_year'] *
            52.2 / 1000  # NG HHV: 52.2 GJ/t
        )
        ng_cost_annual = ng_annual_gj * self.config.ng_price_usd_per_gj
        ng_cost_per_kg_h2 = ng_cost_annual / h2_annual_kg

        # Electricity
        elec_cost_annual = (
            self.energy_balance['total_electricity_mwh_year'] *
            self.config.electricity_price_usd_per_mwh
        )
        elec_cost_per_kg_h2 = elec_cost_annual / h2_annual_kg

        # Catalyst (iron ore) — cost from lifecycle-derived annual makeup
        catalyst_annual_kg   = self.mass_balance['catalyst_makeup_kg_yr']
        catalyst_cost_annual = catalyst_annual_kg * self.config.fe_ore_price_usd_per_kg
        catalyst_cost_per_kg_h2 = catalyst_cost_annual / h2_annual_kg

        # Total variable OPEX
        variable_opex_per_kg_h2 = (
            ng_cost_per_kg_h2 +
            elec_cost_per_kg_h2 +
            catalyst_cost_per_kg_h2
        )

        # Byproduct revenue (graphite)
        if graphite_ledger:
            graphite_revenue_annual = graphite_ledger.get_total_revenue()
        else:
            graphite_annual_kg = self.mass_balance['graphite_annual_tonnes'] * 1000
            graphite_revenue_annual = graphite_annual_kg * self.config.graphite_price_usd_per_kg

        # Carbon credits
        emissions = self.calculate_emissions()
        carbon_credits_annual = (
            emissions['total_annual_avoided_tonnes_co2'] *
            self.config.carbon_credit_usd_per_tonne_co2
        )

        # Calculate LCOH
        lcoh_calculator = LCOH(self.config.financial_params)
        lcoh_result = lcoh_calculator.calculate(
            capex=total_capex,
            fixed_opex_annual=fixed_opex_annual,
            variable_opex_per_kg=variable_opex_per_kg_h2,
            h2_production_annual=h2_annual_kg,
            byproduct_revenue_annual=graphite_revenue_annual,
            carbon_credit_annual=carbon_credits_annual
        )

        # Add breakdown
        self.economics_result = {
            **lcoh_result,
            'total_capex_usd': total_capex,
            'total_capex_usd_m': total_capex / 1e6,
            'fixed_opex_annual_usd': fixed_opex_annual,
            'ng_cost_annual_usd': ng_cost_annual,
            'electricity_cost_annual_usd': elec_cost_annual,
            'catalyst_cost_annual_usd': catalyst_cost_annual,
            'graphite_revenue_annual_usd': graphite_revenue_annual,
            'carbon_credits_annual_usd': carbon_credits_annual,
            'ng_cost_per_kg_h2': ng_cost_per_kg_h2,
            'electricity_cost_per_kg_h2': elec_cost_per_kg_h2,
            'catalyst_cost_per_kg_h2': catalyst_cost_per_kg_h2,
            'graphite_revenue_per_kg_h2': graphite_revenue_annual / h2_annual_kg,
            'carbon_credit_per_kg_h2': carbon_credits_annual / h2_annual_kg
        }

        return self.economics_result

    def run_complete_analysis(self) -> Dict[str, any]:
        """
        Run complete plant analysis

        Returns:
            Dictionary with all results
        """
        mass = self.calculate_mass_balance()
        energy = self.calculate_energy_balance()
        emissions = self.calculate_emissions()
        economics = self.calculate_economics()

        return {
            'mass_balance': mass,
            'energy_balance': energy,
            'emissions': emissions,
            'economics': economics,
            'config': self.config
        }

    def generate_summary_report(self) -> str:
        """Generate text summary report"""
        results = self.run_complete_analysis()

        report = []
        report.append("=" * 80)
        report.append("METHANE PYROLYSIS CATALYST (HAZER) PLANT - TECHNO-ECONOMIC ANALYSIS")
        report.append("=" * 80)

        # Plant configuration
        report.append("\nPLANT CONFIGURATION:")
        report.append(f"  H2 Production Capacity: {self.config.h2_production_kg_per_h:,.0f} kg/h ({self.config.h2_production_kg_per_h/1000:.1f} t/h)")
        report.append(f"  Annual Production (at {self.config.plant_availability*100:.0f}% availability):")
        report.append(f"    - Hydrogen: {results['mass_balance']['h2_annual_tonnes']:,.0f} tonnes/year")
        report.append(f"    - Graphite: {results['mass_balance']['graphite_annual_tonnes']:,.0f} tonnes/year")
        report.append(f"  Reactor Temperature: {self.config.reactor_temperature_K-273.15:.0f}°C")
        report.append(f"  Conversion: {self.config.overall_conversion*100:.0f}% overall")

        # Mass balance
        report.append("\nMASS BALANCE:")
        report.append(f"  Natural Gas Feed: {results['mass_balance']['natural_gas_feed_kg_h']:,.0f} kg/h")
        report.append(f"  Iron Catalyst Makeup: {results['mass_balance']['fe_catalyst_makeup_kg_h']:.1f} kg/h")
        report.append(f"  Hydrogen Product: {results['mass_balance']['h2_product_kg_h']:,.0f} kg/h")
        report.append(f"  Graphite Product: {results['mass_balance']['graphite_product_kg_h']:,.0f} kg/h")

        # Energy balance
        report.append("\nENERGY BALANCE:")
        report.append(f"  Reactor Thermal Duty: {results['energy_balance']['reactor_duty_mw']:.2f} MW")
        report.append(f"  Heat Recovery: {results['energy_balance']['heat_recovery_mw']:.2f} MW")
        report.append(f"  Tail Gas Heat Available: {results['energy_balance']['tail_gas_heat_available_mw']:.2f} MW")
        report.append(f"  Net Heat Required: {results['energy_balance']['net_heat_required_mw']:.2f} MW")
        report.append(f"  Total Electricity: {results['energy_balance']['total_electricity_mwh_year']:,.0f} MWh/year")
        report.append(f"  Electricity per kg H2: {results['energy_balance']['electricity_per_kg_h2_kwh']:.3f} kWh/kg")

        # Emissions
        report.append("\nEMISSIONS:")
        report.append(f"  Total Emissions: {results['emissions']['total_emissions_kg_co2_per_kg_h2']:.3f} kg CO2e/kg H2")
        report.append(f"    - Scope 1 (Direct): {results['emissions']['scope_1_kg_co2_per_kg_h2']:.3f} kg CO2e/kg H2")
        report.append(f"    - Scope 2 (Electricity): {results['emissions']['scope_2_kg_co2_per_kg_h2']:.3f} kg CO2e/kg H2")
        report.append(f"    - Scope 3 (Upstream): {results['emissions']['scope_3_kg_co2_per_kg_h2']:.3f} kg CO2e/kg H2")
        report.append(f"  Comparison to SMR (no CCS): {results['emissions']['smr_no_ccs_comparison_kg_co2_per_kg_h2']:.1f} kg CO2e/kg H2")
        report.append(f"  Avoided Emissions: {results['emissions']['avoided_vs_smr_kg_co2_per_kg_h2']:.2f} kg CO2e/kg H2 ({results['emissions']['avoided_vs_smr_kg_co2_per_kg_h2']/results['emissions']['smr_no_ccs_comparison_kg_co2_per_kg_h2']*100:.0f}% reduction)")
        report.append(f"  Total Annual Avoided: {results['emissions']['total_annual_avoided_tonnes_co2']:,.0f} tonnes CO2e/year")

        # Economics
        ec = results['economics']
        costs_per_kg = (
            ec['lcoh_capex_component'] + ec['lcoh_fixed_opex_component']
            + ec['ng_cost_per_kg_h2'] + ec['electricity_cost_per_kg_h2']
            + ec['catalyst_cost_per_kg_h2']
        )
        lcoh_no_credit   = costs_per_kg
        lcoh_commodity   = costs_per_kg - ec['graphite_revenue_per_kg_h2']
        lcoh_all_credits = costs_per_kg - ec['graphite_revenue_per_kg_h2'] - ec['carbon_credit_per_kg_h2']

        report.append("\nECONOMICS:")
        report.append(f"  Total CAPEX: ${ec['total_capex_usd_m']:.1f} million")
        report.append(f"  Fixed OPEX: ${ec['fixed_opex_annual_usd']/1e6:.2f} million/year")
        report.append("\n  LCOH Scenarios:")
        report.append(f"    No credit (costs only):          ${lcoh_no_credit:.3f}/kg H2")
        report.append(f"    With graphite credit ($300/t):   ${lcoh_commodity:.3f}/kg H2")
        report.append(f"    With graphite + carbon credit:   ${lcoh_all_credits:.3f}/kg H2")
        report.append("\n  Cost Breakdown (per kg H2):")
        report.append(f"      + CAPEX:       ${ec['lcoh_capex_component']:.3f}/kg")
        report.append(f"      + Fixed OPEX:  ${ec['lcoh_fixed_opex_component']:.3f}/kg")
        report.append(f"      + Natural Gas: ${ec['ng_cost_per_kg_h2']:.3f}/kg")
        report.append(f"      + Electricity: ${ec['electricity_cost_per_kg_h2']:.3f}/kg")
        report.append(f"      + Catalyst:    ${ec['catalyst_cost_per_kg_h2']:.3f}/kg")
        report.append(f"      - Graphite:   -${ec['graphite_revenue_per_kg_h2']:.3f}/kg")
        report.append(f"      - C credits:  -${ec['carbon_credit_per_kg_h2']:.3f}/kg")
        report.append(f"\n  Annual Economics:")
        report.append(f"    Graphite Revenue: ${ec['graphite_revenue_annual_usd']/1e6:.2f} million/year")
        report.append(f"    Carbon Credits:   ${ec['carbon_credits_annual_usd']/1e6:.2f} million/year")

        report.append("\n" + "=" * 80)

        return "\n".join(report)


if __name__ == "__main__":
    # Base case: Australian market defaults (matches IntegratedSystemConfig)
    print("\nRunning Methane Pyrolysis Plant Analysis...")

    config = MethanePyrolysisPlantConfig(h2_production_kg_per_h=7600)  # 7.6 t/h, all other defaults apply

    plant = MP_catalyst_Plant(config)

    # Generate and print summary
    print(plant.generate_summary_report())

    # Export detailed results
    results = plant.run_complete_analysis()

    print("\n\nDetailed results available in 'results' dictionary")
    print("Access with: results['mass_balance'], results['energy_balance'], etc.")
