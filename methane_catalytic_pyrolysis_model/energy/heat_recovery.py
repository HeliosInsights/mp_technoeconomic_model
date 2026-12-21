"""
Heat Recovery System Module

This module implements industrial heat recovery with pinch analysis for the
integrated MP-TES-DRI-EAF steel production system.

Key features:
- Waste heat capture from DRI, EAF, and TES battery
- Pinch analysis for optimal heat exchanger network design
- Heat cascade analysis
- Integration with thermal energy storage (TES)
- Multi-stream heat exchange optimization

Heat Sources (for 100,000 tpy steel system):
- DRI reactor: ~18,000 kW waste heat available
- EAF: Variable waste heat from electrical input
- TES discharge (electricity mode): 65% waste heat from TPV conversion

Heat Sinks:
- DRI preheating: H₂ and ore preheat requirements
- Process heating: Various temperature levels
- TES battery charging: Store excess heat
- District heating: Low-grade heat utilization

Technology:
- Gas-gas heat exchangers (U = 75 W/m²·K)
- Gas-liquid heat exchangers (U = 200 W/m²·K)
- Minimum temperature difference: 20°C (pinch constraint)
- Recovery efficiency: 80% typical

References:
- "Hazer_DRI_EAF addition.rtf" - HX efficiency and network configuration
- Pinch Analysis methodology (Linnhoff 1982)
- Industrial heat recovery best practices
"""

import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from constants import (
    HX_EFFICIENCY_TYP, HX_EFFICIENCY_HIGH,
    HX_DELTA_T_MIN_C,
    HX_U_GAS_GAS, HX_U_GAS_LIQUID, HX_U_LIQUID_LIQUID,
    TONNE_TO_KG
)


@dataclass
class HeatStream:
    """
    Represents a heat stream (hot or cold) for pinch analysis

    Attributes:
        name: Stream identifier
        stream_type: 'hot' or 'cold'
        mass_flow_kg_s: Mass flow rate [kg/s]
        cp_J_kg_K: Specific heat capacity [J/kg·K]
        T_supply_C: Supply temperature [°C]
        T_target_C: Target temperature [°C]
        heat_duty_kW: Total heat duty [kW] (calculated)
        mcp: Heat capacity flow rate [W/K] (calculated)
    """
    name: str
    stream_type: str  # 'hot' or 'cold'
    mass_flow_kg_s: float
    cp_J_kg_K: float
    T_supply_C: float
    T_target_C: float
    heat_duty_kW: float = field(init=False)
    mcp: float = field(init=False)  # W/K

    def __post_init__(self):
        """Calculate heat duty and mcp after initialization"""
        self.mcp = self.mass_flow_kg_s * self.cp_J_kg_K  # W/K
        delta_T = abs(self.T_target_C - self.T_supply_C)
        self.heat_duty_kW = self.mcp * delta_T / 1000  # Convert to kW


@dataclass
class HeatExchangerConfiguration:
    """Configuration for heat recovery system"""

    # Heat exchanger parameters
    hx_efficiency: float = HX_EFFICIENCY_TYP  # 80% recovery
    delta_T_min_C: float = HX_DELTA_T_MIN_C  # 20°C minimum approach

    # Overall heat transfer coefficients [W/m²·K]
    U_gas_gas: float = HX_U_GAS_GAS
    U_gas_liquid: float = HX_U_GAS_LIQUID
    U_liquid_liquid: float = HX_U_LIQUID_LIQUID

    # Economic parameters
    hx_cost_per_m2: float = 500  # USD/m² (typical shell-and-tube)
    installation_factor: float = 2.5  # CAPEX multiplier for installation

    # Operating parameters
    operating_hours_per_year: float = 8000
    maintenance_cost_fraction: float = 0.03  # 3% of CAPEX per year


class HeatRecoverySystem:
    """
    Heat recovery system with pinch analysis

    Implements heat integration for the Hazer-DRI-EAF system using pinch
    analysis methodology to determine optimal heat exchanger networks.
    """

    def __init__(self, config: Optional[HeatExchangerConfiguration] = None):
        """
        Initialize heat recovery system

        Args:
            config: Heat exchanger configuration (uses defaults if None)
        """
        self.config = config or HeatExchangerConfiguration()
        self.hot_streams: List[HeatStream] = []
        self.cold_streams: List[HeatStream] = []
        self.pinch_temperature_C: Optional[float] = None
        self.minimum_utility_requirement_kW = {
            'heating': 0.0,
            'cooling': 0.0
        }

    def add_hot_stream(self, name: str, mass_flow_kg_s: float, cp_J_kg_K: float,
                       T_supply_C: float, T_target_C: float) -> HeatStream:
        """
        Add a hot stream (heat source) to the system

        Args:
            name: Stream identifier
            mass_flow_kg_s: Mass flow rate [kg/s]
            cp_J_kg_K: Specific heat capacity [J/kg·K]
            T_supply_C: Supply temperature [°C]
            T_target_C: Target temperature [°C]

        Returns:
            HeatStream object
        """
        stream = HeatStream(
            name=name,
            stream_type='hot',
            mass_flow_kg_s=mass_flow_kg_s,
            cp_J_kg_K=cp_J_kg_K,
            T_supply_C=T_supply_C,
            T_target_C=T_target_C
        )
        self.hot_streams.append(stream)
        return stream

    def add_cold_stream(self, name: str, mass_flow_kg_s: float, cp_J_kg_K: float,
                        T_supply_C: float, T_target_C: float) -> HeatStream:
        """
        Add a cold stream (heat sink) to the system

        Args:
            name: Stream identifier
            mass_flow_kg_s: Mass flow rate [kg/s]
            cp_J_kg_K: Specific heat capacity [J/kg·K]
            T_supply_C: Supply temperature [°C]
            T_target_C: Target temperature [°C]

        Returns:
            HeatStream object
        """
        stream = HeatStream(
            name=name,
            stream_type='cold',
            mass_flow_kg_s=mass_flow_kg_s,
            cp_J_kg_K=cp_J_kg_K,
            T_supply_C=T_supply_C,
            T_target_C=T_target_C
        )
        self.cold_streams.append(stream)
        return stream

    def perform_pinch_analysis(self) -> Dict:
        """
        Perform pinch analysis to find optimal heat recovery

        Uses temperature interval method to:
        1. Shift cold streams by ΔTmin
        2. Create temperature intervals
        3. Perform heat cascade
        4. Identify pinch point
        5. Calculate minimum utility requirements

        Returns:
            Dictionary with pinch analysis results
        """
        if not self.hot_streams or not self.cold_streams:
            return {
                'pinch_temperature_C': None,
                'minimum_heating_kW': 0,
                'minimum_cooling_kW': 0,
                'heat_recovery_potential_kW': 0,
                'intervals': []
            }

        # Step 1: Collect all temperatures and shift cold streams
        delta_T_min = self.config.delta_T_min_C
        temperatures = set()

        # Hot streams: use actual temperatures
        for stream in self.hot_streams:
            temperatures.add(stream.T_supply_C)
            temperatures.add(stream.T_target_C)

        # Cold streams: shift by ΔTmin for pinch analysis
        shifted_cold_temps = []
        for stream in self.cold_streams:
            T_supply_shifted = stream.T_supply_C + delta_T_min
            T_target_shifted = stream.T_target_C + delta_T_min
            temperatures.add(T_supply_shifted)
            temperatures.add(T_target_shifted)
            shifted_cold_temps.append((T_supply_shifted, T_target_shifted))

        # Step 2: Create temperature intervals (high to low)
        temp_intervals = sorted(list(temperatures), reverse=True)

        # Step 3: Calculate heat balance for each interval
        intervals = []
        for i in range(len(temp_intervals) - 1):
            T_high = temp_intervals[i]
            T_low = temp_intervals[i + 1]
            delta_T = T_high - T_low

            # Calculate net heat capacity flow rate in this interval
            net_mcp = 0  # W/K

            # Hot streams: losing heat (active if interval is between supply and target)
            for stream in self.hot_streams:
                # Stream is active if: T_target <= interval <= T_supply (since hot cools down)
                if stream.T_target_C <= T_low and T_high <= stream.T_supply_C:
                    net_mcp -= stream.mcp  # Negative (losing heat)

            # Cold streams: gaining heat (use shifted temperatures)
            for j, stream in enumerate(self.cold_streams):
                T_supply_shifted, T_target_shifted = shifted_cold_temps[j]
                # Stream is active if: T_supply <= interval <= T_target (since cold heats up)
                if T_supply_shifted <= T_low and T_high <= T_target_shifted:
                    net_mcp += stream.mcp  # Positive (gaining heat)

            # Heat surplus/deficit in this interval
            delta_H_kW = net_mcp * delta_T / 1000  # Convert to kW

            intervals.append({
                'T_high_C': T_high,
                'T_low_C': T_low,
                'delta_T_C': delta_T,
                'net_mcp_W_K': net_mcp,
                'delta_H_kW': delta_H_kW
            })

        # Step 4: Heat cascade (top-down).
        #
        # delta_H_kW is constructed with sign convention
        #   +mcp for cold, -mcp for hot
        # so a deficit interval (cold > hot) has delta_H > 0. Going top-down,
        # heat flowing out of an interval = heat_in - (cold - hot) = heat_in
        # - delta_H. Accumulate accordingly.
        heat_cascade = [0]
        for interval in intervals:
            heat_cascade.append(heat_cascade[-1] - interval['delta_H_kW'])

        # Step 5: Minimum external heating = most-negative cascade (that
        # deficit must be supplied at the top to avoid upward heat flow).
        min_cascade = min(heat_cascade)
        Q_heating_min_kW = -min_cascade if min_cascade < 0 else 0

        # Shifted cascade (all values >= 0)
        cascade_shifted = [h + Q_heating_min_kW for h in heat_cascade]

        # Step 6: Pinch point is where the shifted cascade hits 0
        pinch_idx = cascade_shifted.index(min(cascade_shifted))
        if pinch_idx < len(temp_intervals):
            self.pinch_temperature_C = temp_intervals[pinch_idx] - delta_T_min / 2
        else:
            self.pinch_temperature_C = None

        # Step 7: Minimum cooling = residual heat leaving the bottom
        Q_cooling_min_kW = cascade_shifted[-1]

        # Step 8: Heat recovery by energy balance on the cold side.
        #   Q_recovery = total_cold_demand - Q_heating_utility
        # (equivalently = total_hot_supply - Q_cooling_utility).
        total_hot_duty = sum(s.heat_duty_kW for s in self.hot_streams)
        total_cold_duty = sum(s.heat_duty_kW for s in self.cold_streams)
        heat_recovery_potential_kW = total_cold_duty - Q_heating_min_kW

        # Store results
        self.minimum_utility_requirement_kW = {
            'heating': Q_heating_min_kW,
            'cooling': Q_cooling_min_kW
        }

        # Add cascade info to intervals
        for i, interval in enumerate(intervals):
            interval['cascade_in_kW'] = cascade_shifted[i]
            interval['cascade_out_kW'] = cascade_shifted[i + 1]

        return {
            'pinch_temperature_C': self.pinch_temperature_C,
            'minimum_heating_kW': Q_heating_min_kW,
            'minimum_cooling_kW': Q_cooling_min_kW,
            'heat_recovery_potential_kW': heat_recovery_potential_kW,
            'total_hot_duty_kW': total_hot_duty,
            'total_cold_duty_kW': total_cold_duty,
            'intervals': intervals,
            'heat_cascade': cascade_shifted
        }

    def calculate_heat_exchanger_area(self, Q_kW: float, T_hot_in_C: float,
                                     T_hot_out_C: float, T_cold_in_C: float,
                                     T_cold_out_C: float, U: float) -> float:
        """
        Calculate required heat exchanger area using LMTD method

        Args:
            Q_kW: Heat duty [kW]
            T_hot_in_C: Hot stream inlet temperature [°C]
            T_hot_out_C: Hot stream outlet temperature [°C]
            T_cold_in_C: Cold stream inlet temperature [°C]
            T_cold_out_C: Cold stream outlet temperature [°C]
            U: Overall heat transfer coefficient [W/m²·K]

        Returns:
            Required heat exchanger area [m²]
        """
        # Calculate LMTD (Log Mean Temperature Difference)
        dT1 = T_hot_in_C - T_cold_out_C
        dT2 = T_hot_out_C - T_cold_in_C

        if dT1 <= 0 or dT2 <= 0:
            # Invalid configuration
            return 0

        if abs(dT1 - dT2) < 1e-6:
            LMTD = dT1
        else:
            LMTD = (dT1 - dT2) / np.log(dT1 / dT2)

        # Calculate area: Q = U × A × LMTD
        Q_W = Q_kW * 1000  # Convert to W
        A_m2 = Q_W / (U * LMTD)

        return A_m2

    def calculate_economics(self, annual_energy_savings_kwh: float,
                           energy_price_usd_per_kwh: float) -> Dict:
        """
        Calculate economics of heat recovery system

        Args:
            annual_energy_savings_kwh: Annual energy saved through heat recovery [kWh]
            energy_price_usd_per_kwh: Energy price [USD/kWh]

        Returns:
            Dictionary with economic metrics
        """
        # Estimate total HX area needed (simplified)
        pinch_results = self.perform_pinch_analysis()
        total_recovery_kW = pinch_results['heat_recovery_potential_kW']

        # Rough estimate: assume average ΔT = 50°C, U = 100 W/m²·K
        avg_delta_T = 50 # This is a simplification; actual ΔT would vary by interval and stream pairing
        avg_U = 100
        estimated_area_m2 = (total_recovery_kW * 1000) / (avg_U * avg_delta_T) if total_recovery_kW > 0 else 0

        # CAPEX
        hx_equipment_cost = estimated_area_m2 * self.config.hx_cost_per_m2
        capex_total_usd = hx_equipment_cost * self.config.installation_factor

        # OPEX
        annual_maintenance_usd = capex_total_usd * self.config.maintenance_cost_fraction

        # Revenue
        annual_savings_usd = annual_energy_savings_kwh * energy_price_usd_per_kwh
        annual_net_benefit_usd = annual_savings_usd - annual_maintenance_usd

        # Payback
        payback_years = capex_total_usd / annual_net_benefit_usd if annual_net_benefit_usd > 0 else float('inf')

        # NPV (simplified, 10% discount rate, 20 year life)
        discount_rate = 0.10
        lifetime_years = 20
        npv_usd = sum(annual_net_benefit_usd / (1 + discount_rate)**year
                     for year in range(1, lifetime_years + 1)) - capex_total_usd

        return {
            'estimated_hx_area_m2': estimated_area_m2,
            'capex_equipment_usd': hx_equipment_cost,
            'capex_total_usd': capex_total_usd,
            'annual_maintenance_usd': annual_maintenance_usd,
            'annual_energy_savings_kwh': annual_energy_savings_kwh,
            'annual_savings_usd': annual_savings_usd,
            'annual_net_benefit_usd': annual_net_benefit_usd,
            'payback_years': payback_years,
            'npv_20yr_usd': npv_usd
        }

    def get_summary(self) -> Dict:
        """
        Get summary of heat recovery system configuration

        Returns:
            Dictionary with system summary
        """
        return {
            'num_hot_streams': len(self.hot_streams),
            'num_cold_streams': len(self.cold_streams),
            'total_hot_duty_kW': sum(s.heat_duty_kW for s in self.hot_streams),
            'total_cold_duty_kW': sum(s.heat_duty_kW for s in self.cold_streams),
            'pinch_temperature_C': self.pinch_temperature_C,
            'minimum_heating_kW': self.minimum_utility_requirement_kW['heating'],
            'minimum_cooling_kW': self.minimum_utility_requirement_kW['cooling'],
            'config': {
                'hx_efficiency': self.config.hx_efficiency,
                'delta_T_min_C': self.config.delta_T_min_C,
                'U_gas_gas': self.config.U_gas_gas,
                'U_gas_liquid': self.config.U_gas_liquid
            }
        }


def validate_heat_recovery_model():
    """
    Validate heat recovery model with example system

    Uses simple two-stream example to validate pinch analysis implementation.
    """
    print("\n" + "="*70)
    print("HEAT RECOVERY SYSTEM VALIDATION")
    print("="*70)

    # Create system
    hr = HeatRecoverySystem()

    # Example: Simple two-stream problem
    # Hot stream: 100 kg/s, Cp = 2000 J/kg·K, 200°C → 50°C
    # Cold stream: 50 kg/s, Cp = 4000 J/kg·K, 30°C → 180°C

    print("\n1. STREAM DEFINITION")
    print("-" * 70)

    hot = hr.add_hot_stream(
        name="Hot Process Stream",
        mass_flow_kg_s=100,
        cp_J_kg_K=2000,
        T_supply_C=200,
        T_target_C=50
    )
    print(f"Hot stream: {hot.name}")
    print(f"  Flow rate: {hot.mass_flow_kg_s} kg/s")
    print(f"  {hot.T_supply_C}°C → {hot.T_target_C}°C")
    print(f"  Heat duty: {hot.heat_duty_kW:,.0f} kW")

    cold = hr.add_cold_stream(
        name="Cold Process Stream",
        mass_flow_kg_s=50,
        cp_J_kg_K=4000,
        T_supply_C=30,
        T_target_C=180
    )
    print(f"\nCold stream: {cold.name}")
    print(f"  Flow rate: {cold.mass_flow_kg_s} kg/s")
    print(f"  {cold.T_supply_C}°C → {cold.T_target_C}°C")
    print(f"  Heat duty: {cold.heat_duty_kW:,.0f} kW")

    # Perform pinch analysis
    print("\n2. PINCH ANALYSIS")
    print("-" * 70)

    results = hr.perform_pinch_analysis()

    print(f"Total hot duty:        {results['total_hot_duty_kW']:>10,.0f} kW")
    print(f"Total cold duty:       {results['total_cold_duty_kW']:>10,.0f} kW")
    print(f"Pinch temperature:     {results['pinch_temperature_C']:>10,.1f} °C")
    print(f"Min heating required:  {results['minimum_heating_kW']:>10,.0f} kW")
    print(f"Min cooling required:  {results['minimum_cooling_kW']:>10,.0f} kW")
    print(f"Heat recovery potential: {results['heat_recovery_potential_kW']:>8,.0f} kW")

    # Economics
    print("\n3. ECONOMICS")
    print("-" * 70)

    # Assume 8000 hours/year operation, $0.05/kWh energy cost
    annual_savings_kwh = results['heat_recovery_potential_kW'] * hr.config.operating_hours_per_year
    economics = hr.calculate_economics(
        annual_energy_savings_kwh=annual_savings_kwh,
        energy_price_usd_per_kwh=0.05
    )

    print(f"Estimated HX area:     {economics['estimated_hx_area_m2']:>10,.0f} m²")
    print(f"CAPEX (total):         ${economics['capex_total_usd']:>10,.0f}")
    print(f"Annual savings:        ${economics['annual_savings_usd']:>10,.0f}")
    print(f"Annual maintenance:    ${economics['annual_maintenance_usd']:>10,.0f}")
    print(f"Payback period:        {economics['payback_years']:>10,.1f} years")
    print(f"NPV (20 years):        ${economics['npv_20yr_usd']:>10,.0f}")

    print("\n" + "="*70)
    print("VALIDATION COMPLETE")
    print("="*70)

    return hr, results, economics


if __name__ == "__main__":
    # Run validation
    hr, results, economics = validate_heat_recovery_model()
