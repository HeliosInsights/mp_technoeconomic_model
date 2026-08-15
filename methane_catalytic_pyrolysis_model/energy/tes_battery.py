"""
Thermal Energy Storage (TES) Battery Module

Models Antora Energy solid carbon thermal battery for energy storage and dispatch.

Key Features:
- Graphite-based thermal storage at 2000°C
- Dual output: Heat (90% eff) and Electricity (35% eff via TPV)
- Energy density: 1.0 MWh/tonne graphite
- Round-trip efficiency: 60%
- 20-year lifetime, 10,000 cycles

Based on Antora Energy specifications and integration with Hazer graphite output.

Reference: Hazer_DRI_EAF integration document
"""

import numpy as np
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from constants import (
    # TES constants
    TES_ENERGY_DENSITY_KWH_PER_KG, TES_ENERGY_DENSITY_MWH_PER_TONNE,
    TES_EFFICIENCY_HEAT, TES_EFFICIENCY_ELECTRICITY, TES_ROUND_TRIP_EFFICIENCY,
    TES_T_MAX_C, TES_LIFETIME_YEARS, TES_CYCLES_MAX,
    TES_SOC_MIN, TES_SOC_MAX, TES_COST_USD_PER_KWH,
    # Graphite constants
    GRAPHITE_VALUE_TES_USD_PER_TONNE,
    # Conversions
    TONNE_TO_KG, HOUR_TO_S, CELSIUS_TO_KELVIN,
    # Helper functions
    celsius_to_kelvin
)


@dataclass
class TESConfiguration:
    """
    Configuration parameters for TES battery

    Based on Antora Energy solid carbon thermal battery specifications
    """
    energy_density_kwh_per_kg: float = TES_ENERGY_DENSITY_KWH_PER_KG
    efficiency_heat: float = TES_EFFICIENCY_HEAT  # 90% for heat output
    efficiency_electricity: float = TES_EFFICIENCY_ELECTRICITY  # 35% for TPV
    round_trip_efficiency: float = TES_ROUND_TRIP_EFFICIENCY  # 60% overall
    max_temperature_C: float = TES_T_MAX_C  # 2000°C storage temp
    soc_min: float = TES_SOC_MIN  # 10% minimum SOC
    soc_max: float = TES_SOC_MAX  # 100% maximum SOC
    lifetime_years: float = TES_LIFETIME_YEARS
    max_cycles: int = TES_CYCLES_MAX
    cost_usd_per_kwh: float = TES_COST_USD_PER_KWH


class TESBattery:
    """
    Thermal Energy Storage (TES) battery model

    Models graphite-based thermal storage with dual output modes:
    1. Heat output (90% efficiency) - for process heat
    2. Electricity output (35% efficiency) - via thermophotovoltaic (TPV)

    Uses excess graphite from Hazer process as storage medium.
    """

    def __init__(
        self,
        graphite_capacity_tonnes: float,
        config: Optional[TESConfiguration] = None
    ):
        """
        Initialize TES battery

        Args:
            graphite_capacity_tonnes: Total graphite capacity (tonnes)
            config: TESConfiguration object. If None, uses defaults.
        """
        self.config = config if config is not None else TESConfiguration()
        self.graphite_capacity_tonnes = graphite_capacity_tonnes

        # Calculate energy capacity
        self.energy_capacity_kwh = (
            graphite_capacity_tonnes *
            TONNE_TO_KG *
            self.config.energy_density_kwh_per_kg
        )
        self.energy_capacity_mwh = self.energy_capacity_kwh / 1000

        # Initialize state of charge
        self.soc = 0.5  # Start at 50% SOC
        self.energy_stored_kwh = self.soc * self.energy_capacity_kwh

        # Cycle tracking
        self.cycle_count = 0
        self.total_energy_charged_kwh = 0
        self.total_energy_discharged_kwh = 0

        # Operating temperature
        self.T_storage_K = celsius_to_kelvin(self.config.max_temperature_C)

    def get_available_capacity(self) -> Dict[str, float]:
        """
        Get available charging and discharging capacity

        Returns:
            Dictionary with available capacities (kWh)
        """
        # Available charging capacity (to SOC_MAX)
        available_charge_kwh = (
            (self.config.soc_max - self.soc) * self.energy_capacity_kwh
        )

        # Available discharge capacity (to SOC_MIN)
        available_discharge_kwh = (
            (self.soc - self.config.soc_min) * self.energy_capacity_kwh
        )

        return {
            'charge_available_kwh': max(0, available_charge_kwh),
            'discharge_available_kwh': max(0, available_discharge_kwh),
            'energy_stored_kwh': self.energy_stored_kwh,
            'energy_capacity_kwh': self.energy_capacity_kwh,
            'soc': self.soc,
            'soc_pct': self.soc * 100
        }

    def charge(
        self,
        energy_input_kwh: float,
        duration_hours: float = 1.0
    ) -> Dict[str, float]:
        """
        Charge the TES battery

        Args:
            energy_input_kwh: Energy to charge (kWh)
            duration_hours: Charging duration (hours)

        Returns:
            Dictionary with charging results
        """
        # Check available capacity
        capacity = self.get_available_capacity()

        # Limit to available charging capacity
        energy_charged = min(energy_input_kwh, capacity['charge_available_kwh'])

        # Apply round-trip efficiency during charging
        # (Some losses occur during conversion to thermal energy)
        charging_efficiency = np.sqrt(self.config.round_trip_efficiency)  # ~77.5%
        energy_stored = energy_charged * charging_efficiency

        # Update state
        old_soc = self.soc
        self.energy_stored_kwh += energy_stored
        self.soc = self.energy_stored_kwh / self.energy_capacity_kwh

        # Calculate charging power
        power_input_kw = energy_input_kwh / duration_hours if duration_hours > 0 else 0

        # Track totals
        self.total_energy_charged_kwh += energy_charged

        # Heat losses during charging
        heat_loss_kwh = energy_charged - energy_stored

        return {
            'energy_input_kwh': energy_input_kwh,
            'energy_charged_kwh': energy_charged,
            'energy_stored_kwh': energy_stored,
            'heat_loss_kwh': heat_loss_kwh,
            'charging_efficiency': charging_efficiency,
            'power_input_kw': power_input_kw,
            'soc_initial': old_soc,
            'soc_final': self.soc,
            'soc_delta': self.soc - old_soc,
            'capacity_remaining_kwh': capacity['charge_available_kwh'] - energy_charged
        }

    def discharge_heat(
        self,
        heat_demand_kwh: float,
        duration_hours: float = 1.0
    ) -> Dict[str, float]:
        """
        Discharge TES battery as heat

        Args:
            heat_demand_kwh: Heat energy demanded (kWh)
            duration_hours: Discharge duration (hours)

        Returns:
            Dictionary with discharge results
        """
        # Check available capacity
        capacity = self.get_available_capacity()

        # Maximum energy that can be discharged
        max_discharge = capacity['discharge_available_kwh']

        # Energy needed from storage to meet demand (account for efficiency)
        energy_needed = heat_demand_kwh / self.config.efficiency_heat

        # Limit to available capacity
        energy_from_storage = min(energy_needed, max_discharge)

        # Actual heat delivered
        heat_delivered_kwh = energy_from_storage * self.config.efficiency_heat

        # Update state
        old_soc = self.soc
        self.energy_stored_kwh -= energy_from_storage
        self.soc = self.energy_stored_kwh / self.energy_capacity_kwh

        # Calculate power
        heat_power_kw = heat_delivered_kwh / duration_hours if duration_hours > 0 else 0

        # Track totals
        self.total_energy_discharged_kwh += energy_from_storage

        # Heat losses
        heat_loss_kwh = energy_from_storage - heat_delivered_kwh

        return {
            'heat_demand_kwh': heat_demand_kwh,
            'heat_delivered_kwh': heat_delivered_kwh,
            'energy_from_storage_kwh': energy_from_storage,
            'heat_loss_kwh': heat_loss_kwh,
            'efficiency_heat': self.config.efficiency_heat,
            'heat_power_kw': heat_power_kw,
            'soc_initial': old_soc,
            'soc_final': self.soc,
            'soc_delta': old_soc - self.soc,
            'unmet_demand_kwh': heat_demand_kwh - heat_delivered_kwh
        }

    def discharge_electricity(
        self,
        power_demand_kwh: float,
        duration_hours: float = 1.0
    ) -> Dict[str, float]:
        """
        Discharge TES battery as electricity (via TPV)

        Args:
            power_demand_kwh: Electrical energy demanded (kWh)
            duration_hours: Discharge duration (hours)

        Returns:
            Dictionary with discharge results
        """
        # Check available capacity
        capacity = self.get_available_capacity()

        # Maximum energy that can be discharged
        max_discharge = capacity['discharge_available_kwh']

        # Energy needed from storage (account for TPV efficiency)
        energy_needed = power_demand_kwh / self.config.efficiency_electricity

        # Limit to available capacity
        energy_from_storage = min(energy_needed, max_discharge)

        # Actual electricity delivered
        electricity_delivered_kwh = energy_from_storage * self.config.efficiency_electricity

        # Waste heat from TPV conversion (65% of thermal energy)
        waste_heat_kwh = energy_from_storage * (1 - self.config.efficiency_electricity)

        # Update state
        old_soc = self.soc
        self.energy_stored_kwh -= energy_from_storage
        self.soc = self.energy_stored_kwh / self.energy_capacity_kwh

        # Calculate power
        electric_power_kw = electricity_delivered_kwh / duration_hours if duration_hours > 0 else 0

        # Track totals
        self.total_energy_discharged_kwh += energy_from_storage

        return {
            'power_demand_kwh': power_demand_kwh,
            'electricity_delivered_kwh': electricity_delivered_kwh,
            'energy_from_storage_kwh': energy_from_storage,
            'waste_heat_kwh': waste_heat_kwh,
            'efficiency_electricity': self.config.efficiency_electricity,
            'electric_power_kw': electric_power_kw,
            'soc_initial': old_soc,
            'soc_final': self.soc,
            'soc_delta': old_soc - self.soc,
            'unmet_demand_kwh': power_demand_kwh - electricity_delivered_kwh
        }

    def simulate_operation(
        self,
        charge_schedule_kwh: List[float],
        discharge_heat_schedule_kwh: List[float],
        discharge_elec_schedule_kwh: List[float],
        timestep_hours: float = 1.0
    ) -> Dict[str, List[float]]:
        """
        Simulate TES operation over time

        Args:
            charge_schedule_kwh: Charging energy per timestep (list)
            discharge_heat_schedule_kwh: Heat discharge per timestep (list)
            discharge_elec_schedule_kwh: Electricity discharge per timestep (list)
            timestep_hours: Duration of each timestep (hours)

        Returns:
            Dictionary with time-series results
        """
        n_steps = len(charge_schedule_kwh)

        # Initialize arrays
        soc_history = np.zeros(n_steps + 1)
        energy_stored_history = np.zeros(n_steps + 1)
        heat_delivered_history = np.zeros(n_steps)
        elec_delivered_history = np.zeros(n_steps)
        waste_heat_history = np.zeros(n_steps)

        # Initial state
        soc_history[0] = self.soc
        energy_stored_history[0] = self.energy_stored_kwh

        # Simulate each timestep
        for i in range(n_steps):
            # Charge first
            if charge_schedule_kwh[i] > 0:
                charge_result = self.charge(charge_schedule_kwh[i], timestep_hours)

            # Then discharge heat
            if discharge_heat_schedule_kwh[i] > 0:
                heat_result = self.discharge_heat(discharge_heat_schedule_kwh[i], timestep_hours)
                heat_delivered_history[i] = heat_result['heat_delivered_kwh']

            # Then discharge electricity
            if discharge_elec_schedule_kwh[i] > 0:
                elec_result = self.discharge_electricity(discharge_elec_schedule_kwh[i], timestep_hours)
                elec_delivered_history[i] = elec_result['electricity_delivered_kwh']
                waste_heat_history[i] = elec_result['waste_heat_kwh']

            # Record state
            soc_history[i + 1] = self.soc
            energy_stored_history[i + 1] = self.energy_stored_kwh

        return {
            'soc': soc_history,
            'energy_stored_kwh': energy_stored_history,
            'heat_delivered_kwh': heat_delivered_history,
            'electricity_delivered_kwh': elec_delivered_history,
            'waste_heat_kwh': waste_heat_history,
            'timestep_hours': timestep_hours,
            'n_steps': n_steps
        }

    def calculate_economics(
        self,
        electricity_price_usd_per_kwh: float,
        heat_price_usd_per_kwh: float,
        cycles_per_year: float = 350,
        depth_of_discharge: Optional[float] = None,
        heat_fraction: Optional[float] = None,
        om_fraction_of_capex: float = 0.02,
        annual_throughput_mwh: Optional[float] = None,
    ) -> Dict[str, float]:
        """
        Calculate TES economics.

        Throughput model (preferred):
            annual_throughput = capacity × cycles/yr × DoD
        A direct `annual_throughput_mwh` override is kept for back-compat.

        Dispatch split:
            The heat/electricity split is NOT a free input — by default it is
            the economically rational merit dispatch given the two prices and
            the two efficiencies. The marginal value per kWh of discharged
            energy is:
                value_heat = efficiency_heat × heat_price
                value_elec = efficiency_electricity × electricity_price
            Whichever is higher captures all throughput (heat_fraction = 1 or 0).
            Pass `heat_fraction` explicitly to simulate a demand-constrained
            split (e.g., if heat demand caps at 60% of throughput).

        Args:
            electricity_price_usd_per_kwh: Electricity sale/avoided price ($/kWh)
            heat_price_usd_per_kwh: Heat sale/avoided price ($/kWh)
            cycles_per_year: Charge/discharge cycles per year (typ. 300–365)
            depth_of_discharge: Useful DoD per cycle; defaults to (soc_max - soc_min)
            heat_fraction: Optional override for the heat share. If None, merit
                           dispatch is used. Must be in [0, 1] if given.
            om_fraction_of_capex: Annual O&M as a fraction of CAPEX
            annual_throughput_mwh: Optional direct throughput override (MWh/year)
        """
        if depth_of_discharge is None:
            depth_of_discharge = self.config.soc_max - self.config.soc_min

        if annual_throughput_mwh is None:
            annual_throughput_mwh = (
                self.energy_capacity_mwh * cycles_per_year * depth_of_discharge
            )

        # Merit dispatch unless the caller fixes a split
        value_heat = self.config.efficiency_heat * heat_price_usd_per_kwh
        value_elec = self.config.efficiency_electricity * electricity_price_usd_per_kwh
        if heat_fraction is None:
            dispatched_to_heat = value_heat >= value_elec
            heat_fraction = 1.0 if dispatched_to_heat else 0.0
            dispatch_mode = 'merit_heat' if dispatched_to_heat else 'merit_elec'
        else:
            if not 0.0 <= heat_fraction <= 1.0:
                raise ValueError(f"heat_fraction must be in [0,1], got {heat_fraction}")
            dispatch_mode = 'demand_constrained'
        elec_fraction = 1.0 - heat_fraction

        # CAPEX
        capex_total_usd = self.energy_capacity_kwh * self.config.cost_usd_per_kwh
        capex_per_tonne_graphite = capex_total_usd / self.graphite_capacity_tonnes

        # Annual O&M
        annual_om_usd = capex_total_usd * om_fraction_of_capex

        # Energy discharged per pathway (MWh delivered to the market)
        annual_heat_mwh = annual_throughput_mwh * heat_fraction * self.config.efficiency_heat
        annual_elec_mwh = annual_throughput_mwh * elec_fraction * self.config.efficiency_electricity

        annual_revenue_heat = annual_heat_mwh * 1000 * heat_price_usd_per_kwh
        annual_revenue_elec = annual_elec_mwh * 1000 * electricity_price_usd_per_kwh
        annual_revenue_gross = annual_revenue_heat + annual_revenue_elec
        annual_revenue_net = annual_revenue_gross - annual_om_usd

        payback_years = capex_total_usd / annual_revenue_net if annual_revenue_net > 0 else float('inf')

        # LCOS: (CAPEX + lifetime O&M) / lifetime energy delivered
        lifetime_delivered_mwh = (
            (annual_heat_mwh + annual_elec_mwh) * self.config.lifetime_years
        )
        levelized_cost_usd_per_kwh = (
            (capex_total_usd + annual_om_usd * self.config.lifetime_years)
            / (lifetime_delivered_mwh * 1000)
        ) if lifetime_delivered_mwh > 0 else float('inf')

        return {
            'capex_total_usd': capex_total_usd,
            'capex_per_kwh': self.config.cost_usd_per_kwh,
            'capex_per_tonne_graphite': capex_per_tonne_graphite,
            'energy_capacity_mwh': self.energy_capacity_mwh,
            'cycles_per_year': cycles_per_year,
            'depth_of_discharge': depth_of_discharge,
            'annual_throughput_mwh': annual_throughput_mwh,
            'dispatch_mode': dispatch_mode,
            'heat_fraction': heat_fraction,
            'elec_fraction': elec_fraction,
            'marginal_value_heat_usd_per_kwh': value_heat,
            'marginal_value_elec_usd_per_kwh': value_elec,
            'annual_heat_mwh': annual_heat_mwh,
            'annual_elec_mwh': annual_elec_mwh,
            'annual_om_usd': annual_om_usd,
            'annual_revenue_heat_usd': annual_revenue_heat,
            'annual_revenue_elec_usd': annual_revenue_elec,
            'annual_revenue_gross_usd': annual_revenue_gross,
            'annual_revenue_net_usd': annual_revenue_net,
            'annual_revenue_total_usd': annual_revenue_net,  # legacy alias (net of O&M)
            'payback_years': payback_years,
            'levelized_cost_usd_per_kwh': levelized_cost_usd_per_kwh,
            'lifetime_years': self.config.lifetime_years
        }

    def get_status(self) -> Dict[str, float]:
        """Get current battery status"""
        return {
            'graphite_capacity_tonnes': self.graphite_capacity_tonnes,
            'energy_capacity_kwh': self.energy_capacity_kwh,
            'energy_capacity_mwh': self.energy_capacity_mwh,
            'energy_stored_kwh': self.energy_stored_kwh,
            'soc': self.soc,
            'soc_pct': self.soc * 100,
            'cycle_count': self.cycle_count,
            'total_charged_kwh': self.total_energy_charged_kwh,
            'total_discharged_kwh': self.total_energy_discharged_kwh,
            'temperature_C': self.config.max_temperature_C,
            'temperature_K': self.T_storage_K
        }


def validate_tes_model():
    """
    Validate TES model against Hazer integration specifications

    For 100,000 tpy steel system:
    - Graphite available for TES: 17,053 tpy
    - Expected energy capacity: 17,053 MWh
    - Expected value: $2,425/tonne/year
    """
    print("=" * 70)
    print("TES Battery Model Validation")
    print("=" * 70)

    # Create TES battery with graphite from Hazer integration
    graphite_for_tes_tonnes = 17_053  # From integration document
    tes = TESBattery(graphite_capacity_tonnes=graphite_for_tes_tonnes)

    print(f"\nTES Configuration:")
    print(f"  Graphite capacity:     {tes.graphite_capacity_tonnes:>10,.0f} tonnes")
    print(f"  Energy capacity:       {tes.energy_capacity_mwh:>10,.0f} MWh")
    print(f"  Energy capacity:       {tes.energy_capacity_kwh:>10,.0f} kWh")
    print(f"  Storage temperature:   {tes.config.max_temperature_C:>10,.0f} °C")
    print(f"  Heat efficiency:       {tes.config.efficiency_heat:>10.1%}")
    print(f"  Electricity efficiency:{tes.config.efficiency_electricity:>10.1%}")
    print(f"  Round-trip efficiency: {tes.config.round_trip_efficiency:>10.1%}")

    # Test charging
    print(f"\n{'─' * 70}")
    print("Test: Charge 1000 kWh")
    print("─" * 70)
    charge_result = tes.charge(energy_input_kwh=1000, duration_hours=2)
    print(f"  Energy input:          {charge_result['energy_input_kwh']:>10,.0f} kWh")
    print(f"  Energy stored:         {charge_result['energy_stored_kwh']:>10,.0f} kWh")
    print(f"  Charging efficiency:   {charge_result['charging_efficiency']:>10.1%}")
    print(f"  SOC change:            {charge_result['soc_initial']:.1%} → {charge_result['soc_final']:.1%}")

    # Test heat discharge
    print(f"\n{'─' * 70}")
    print("Test: Discharge 500 kWh as heat")
    print("─" * 70)
    heat_result = tes.discharge_heat(heat_demand_kwh=500, duration_hours=1)
    print(f"  Heat demand:           {heat_result['heat_demand_kwh']:>10,.0f} kWh")
    print(f"  Heat delivered:        {heat_result['heat_delivered_kwh']:>10,.0f} kWh")
    print(f"  Heat efficiency:       {heat_result['efficiency_heat']:>10.1%}")
    print(f"  SOC change:            {heat_result['soc_initial']:.1%} → {heat_result['soc_final']:.1%}")

    # Test electricity discharge
    print(f"\n{'─' * 70}")
    print("Test: Discharge 200 kWh as electricity")
    print("─" * 70)
    elec_result = tes.discharge_electricity(power_demand_kwh=200, duration_hours=1)
    print(f"  Power demand:          {elec_result['power_demand_kwh']:>10,.0f} kWh")
    print(f"  Electricity delivered: {elec_result['electricity_delivered_kwh']:>10,.0f} kWh")
    print(f"  Waste heat:            {elec_result['waste_heat_kwh']:>10,.0f} kWh")
    print(f"  Electricity efficiency:{elec_result['efficiency_electricity']:>10.1%}")
    print(f"  SOC change:            {elec_result['soc_initial']:.1%} → {elec_result['soc_final']:.1%}")

    # Economics
    print(f"\n{'─' * 70}")
    print("Economics")
    print("─" * 70)

    # Assume 50% utilization factor: 17,053 MWh * 0.5 = 8,527 MWh/year throughput
    utilization_factor = 0.5
    annual_throughput_mwh = tes.energy_capacity_mwh * utilization_factor

    economics = tes.calculate_economics(
        annual_throughput_mwh=annual_throughput_mwh,
        electricity_price_usd_per_kwh=0.10,
        heat_price_usd_per_kwh=0.05
    )

    print(f"  CAPEX total:           ${economics['capex_total_usd']:>10,.0f}")
    print(f"  CAPEX per tonne:       ${economics['capex_per_tonne_graphite']:>10,.0f}/tonne")
    print(f"  Annual throughput:     {annual_throughput_mwh:>10,.0f} MWh")
    print(f"  Annual heat output:    {economics['annual_heat_mwh']:>10,.0f} MWh")
    print(f"  Annual elec output:    {economics['annual_elec_mwh']:>10,.0f} MWh")
    print(f"  Annual revenue:        ${economics['annual_revenue_total_usd']:>10,.0f}")
    print(f"  Payback period:        {economics['payback_years']:>10.1f} years")
    print(f"  LCOE:                  ${economics['levelized_cost_usd_per_kwh']:>10.3f}/kWh")

    # Validation
    print(f"\n{'─' * 70}")
    print("Validation")
    print("─" * 70)

    # Expected: 1.0 MWh/tonne
    expected_capacity_mwh = graphite_for_tes_tonnes * 1.0
    capacity_error = abs(tes.energy_capacity_mwh - expected_capacity_mwh) / expected_capacity_mwh * 100

    print(f"  Expected capacity:     {expected_capacity_mwh:>10,.0f} MWh")
    print(f"  Actual capacity:       {tes.energy_capacity_mwh:>10,.0f} MWh")
    print(f"  Error:                 {capacity_error:>10.2f}%")

    if capacity_error < 1:
        print(f"  ✓ Validation passed")
    else:
        print(f"  ✗ Validation failed")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    validate_tes_model()
