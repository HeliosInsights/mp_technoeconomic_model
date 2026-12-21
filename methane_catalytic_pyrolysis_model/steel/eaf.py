"""
Electric Arc Furnace (EAF) Module

Models the melting of DRI (Direct Reduced Iron) in an electric arc furnace to produce liquid steel.

Key features:
- Electric heating via arc electrodes
- Carbon injection for deoxidation and alloying
- Batch operation with tap-to-tap cycle
- Energy balance and power requirements
- Uses graphite from the Methane Pyrolysis (Hazer facility) process as carbon source
"""

import numpy as np
from typing import Dict, Optional
from dataclasses import dataclass
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from constants import (
    # EAF constants
    EAF_T_MIN_C, EAF_T_OPT_C, EAF_T_MAX_C,
    EAF_CARBON_PER_TONNE_STEEL, EAF_ENERGY_KWH_PER_TONNE_MIN,
    EAF_ENERGY_KWH_PER_TONNE_TYP, EAF_ENERGY_KWH_PER_TONNE_MAX,
    EAF_TAP_TO_TAP_MIN_MIN, EAF_TAP_TO_TAP_TYP_MIN, EAF_TAP_TO_TAP_MAX_MIN,
    EAF_STEEL_LOSS, EAF_P_BAR,
    # DRI constants
    DRI_FE_CONTENT_TYP,
    # Molecular weights
    MW_FE, MW_C, MW_CO2,
    # Heat capacities
    CP_IRON, CP_STEEL,
    # Conversions
    CELSIUS_TO_KELVIN, TONNE_TO_KG, HOUR_TO_S,
    # Helper functions
    celsius_to_kelvin, tpy_to_kg_per_s
)


@dataclass
class EAFConfiguration:
    """
    Configuration parameters for EAF

    Based on typical EAF operations for DRI-based steelmaking
    """
    temperature_C: float = EAF_T_OPT_C
    energy_consumption_kwh_per_tonne: float = EAF_ENERGY_KWH_PER_TONNE_TYP
    carbon_injection_kg_per_tonne: float = EAF_CARBON_PER_TONNE_STEEL
    tap_to_tap_time_min: float = EAF_TAP_TO_TAP_TYP_MIN
    steel_loss_fraction: float = EAF_STEEL_LOSS  # 2% losses
    furnace_capacity_tonnes: float = 100  # Typical batch size
    # Fraction of injected EAF carbon that oxidises to CO2 vs dissolves in the
    # melt as alloying carbon. 0.50 = conservative; 1.00 = literature treatment
    # used in Bhaskar 2021 and Rosner 2024.
    carbon_oxidation_fraction: float = 0.50


class ElectricArcFurnace:
    """
    Electric Arc Furnace (EAF) model

    Models the melting of DRI to produce liquid steel using electric arc heating
    and carbon injection for deoxidation.
    """

    def __init__(self, config: Optional[EAFConfiguration] = None):
        """
        Initialize EAF

        Args:
            config: EAFConfiguration object. If None, uses defaults.
        """
        self.config = config if config is not None else EAFConfiguration()

        # Validate configuration
        self._validate_config()

        # Operating conditions
        self.T_K = celsius_to_kelvin(self.config.temperature_C)
        self.tap_to_tap_time_s = self.config.tap_to_tap_time_min * 60  # Convert to seconds

    def _validate_config(self):
        """Validate configuration parameters"""
        c = self.config

        if not (EAF_T_MIN_C <= c.temperature_C <= EAF_T_MAX_C):
            raise ValueError(
                f"EAF temperature {c.temperature_C}°C outside valid range "
                f"[{EAF_T_MIN_C}, {EAF_T_MAX_C}]°C"
            )

        if not (EAF_ENERGY_KWH_PER_TONNE_MIN <= c.energy_consumption_kwh_per_tonne <= EAF_ENERGY_KWH_PER_TONNE_MAX):
            raise ValueError(
                f"EAF energy consumption {c.energy_consumption_kwh_per_tonne} kWh/tonne outside valid range "
                f"[{EAF_ENERGY_KWH_PER_TONNE_MIN}, {EAF_ENERGY_KWH_PER_TONNE_MAX}] kWh/tonne"
            )

    def calculate_stoichiometry(
        self,
        steel_production_tpy: float,
        operating_hours: float = 8000
    ) -> Dict[str, float]:
        """
        Calculate mass flows for steel production

        Args:
            steel_production_tpy: Target steel production (tonnes/year)
            operating_hours: Annual operating hours

        Returns:
            Dictionary with mass flows (kg/s and tpy)
        """
        # Convert to mass flow rate
        m_dot_steel = tpy_to_kg_per_s(steel_production_tpy, operating_hours)

        # Account for losses (2% typically lost as slag/oxidation)
        # If we want X tonnes steel out, we need X/(1-loss) tonnes DRI in
        m_dot_dri = m_dot_steel / (1 - self.config.steel_loss_fraction)

        # Carbon injection for deoxidation and alloying
        # Typical: 25 kg C per tonne steel
        m_dot_carbon = m_dot_steel * (self.config.carbon_injection_kg_per_tonne / TONNE_TO_KG)

        # Some carbon is oxidised to CO2 during melting; remainder dissolves
        # in the melt as alloying carbon. Default 0.50 is conservative; the
        # literature (Bhaskar 2021, Rosner 2024) uses ~1.00 for full oxidation.
        m_dot_carbon_oxidized = m_dot_carbon * self.config.carbon_oxidation_fraction

        # Moles of carbon oxidized
        n_dot_C_oxidized = m_dot_carbon_oxidized / MW_C

        # Moles of CO2 produced (C + O2 → CO2, but O comes from residual oxides in DRI)
        n_dot_CO2 = n_dot_C_oxidized  # 1:1 ratio
        m_dot_CO2 = n_dot_CO2 * MW_CO2

        # Convert back to tpy for reporting
        tpy_factor = operating_hours * HOUR_TO_S / TONNE_TO_KG

        return {
            # Mass flow rates (kg/s)
            'steel_kg_s': m_dot_steel,
            'dri_kg_s': m_dot_dri,
            'carbon_kg_s': m_dot_carbon,
            'co2_kg_s': m_dot_CO2,
            # Annual production (tpy)
            'steel_tpy': steel_production_tpy,
            'dri_tpy': m_dot_dri * tpy_factor,
            'carbon_tpy': m_dot_carbon * tpy_factor,
            'co2_tpy': m_dot_CO2 * tpy_factor,
            # Losses
            'losses_kg_s': m_dot_dri - m_dot_steel,
            'losses_tpy': (m_dot_dri - m_dot_steel) * tpy_factor,
            'loss_fraction': self.config.steel_loss_fraction
        }

    def calculate_energy_balance(
        self,
        mass_flows: Dict[str, float],
        T_ambient_C: float = 25
    ) -> Dict[str, float]:
        """
        Calculate energy balance for EAF

        Args:
            mass_flows: Dictionary from calculate_stoichiometry()
            T_ambient_C: Ambient temperature (°C)

        Returns:
            Dictionary with energy flows (kW, kWh)
        """
        T_ambient_K = celsius_to_kelvin(T_ambient_C)

        m_dot_dri = mass_flows['dri_kg_s']
        m_dot_steel = mass_flows['steel_kg_s']

        # Sensible heat to melt DRI and raise to tapping temperature
        # Heat from ambient to melting point (~1650°C for steel)
        Q_sensible_W = m_dot_steel * CP_STEEL * (self.T_K - T_ambient_K)

        # Latent heat of fusion for iron/steel (~247 kJ/kg)
        latent_heat_fusion = 247e3  # J/kg
        Q_latent_W = m_dot_steel * latent_heat_fusion

        # Total heat required
        Q_total_required_W = Q_sensible_W + Q_latent_W

        # Electrical energy consumption (from empirical data)
        # Typical: 450 kWh per tonne steel
        # Unit derivation: P [kW] = m [kg/s] × E [kWh/kg] × 3600 [s/h]
        #   (1 kWh = 3600 kJ; 1 kW = 1 kJ/s → kWh/s × 3600 = kW)
        energy_per_kg = self.config.energy_consumption_kwh_per_tonne / TONNE_TO_KG  # kWh/kg
        P_electric_kW = m_dot_steel * energy_per_kg * 3600  # kW

        # Efficiency (ratio of theoretical heat to actual electricity)
        efficiency = (Q_total_required_W / 1000) / P_electric_kW if P_electric_kW > 0 else 0

        # Waste heat (difference between electrical input and useful heat)
        Q_waste_heat_kW = P_electric_kW - (Q_total_required_W / 1000)

        return {
            'sensible_heat_kW': Q_sensible_W / 1000,
            'latent_heat_kW': Q_latent_W / 1000,
            'total_heat_required_kW': Q_total_required_W / 1000,
            'electrical_power_kW': P_electric_kW,
            'efficiency': efficiency,
            'waste_heat_kW': max(0, Q_waste_heat_kW),  # Only positive waste heat
            'energy_per_tonne_kwh': self.config.energy_consumption_kwh_per_tonne,
            'temperatures': {
                'tapping_C': self.config.temperature_C,
                'tapping_K': self.T_K,
                'ambient_C': T_ambient_C,
                'ambient_K': T_ambient_K
            }
        }

    def calculate_production_capacity(
        self,
        operating_hours: float = 8000
    ) -> Dict[str, float]:
        """
        Calculate production capacity based on furnace size and tap-to-tap time

        Args:
            operating_hours: Annual operating hours

        Returns:
            Dictionary with capacity metrics
        """
        # Heats per year
        hours_per_heat = self.config.tap_to_tap_time_min / 60  # hours
        heats_per_year = operating_hours / hours_per_heat

        # Annual capacity
        annual_capacity_tpy = heats_per_year * self.config.furnace_capacity_tonnes

        return {
            'furnace_capacity_tonnes': self.config.furnace_capacity_tonnes,
            'tap_to_tap_time_min': self.config.tap_to_tap_time_min,
            'heats_per_year': heats_per_year,
            'annual_capacity_tpy': annual_capacity_tpy,
            'operating_hours': operating_hours
        }

    def run(
        self,
        steel_production_tpy: float,
        operating_hours: float = 8000,
        T_ambient_C: float = 25
    ) -> Dict:
        """
        Run complete EAF simulation

        Args:
            steel_production_tpy: Target steel production (tonnes/year)
            operating_hours: Annual operating hours
            T_ambient_C: Ambient temperature (°C)

        Returns:
            Standard output dictionary with mass flows, energy, and performance
        """
        try:
            # Calculate mass flows
            mass_flows = self.calculate_stoichiometry(steel_production_tpy, operating_hours)

            # Calculate energy balance
            energy_balance = self.calculate_energy_balance(mass_flows, T_ambient_C)

            # Calculate capacity
            capacity = self.calculate_production_capacity(operating_hours)

            # Build output dictionary
            result = {
                'success': True,
                'mass_flows': {
                    'dri_tpy': mass_flows['dri_tpy'],
                    'carbon_tpy': mass_flows['carbon_tpy'],
                    'steel_tpy': mass_flows['steel_tpy'],
                    'co2_tpy': mass_flows['co2_tpy'],
                    'losses_tpy': mass_flows['losses_tpy'],
                    'dri_kg_s': mass_flows['dri_kg_s'],
                    'carbon_kg_s': mass_flows['carbon_kg_s'],
                    'steel_kg_s': mass_flows['steel_kg_s'],
                },
                'energy_flows': {
                    'electrical_power_kW': energy_balance['electrical_power_kW'],
                    'heat_required_kW': energy_balance['total_heat_required_kW'],
                    'waste_heat_kW': energy_balance['waste_heat_kW'],
                    'energy_per_tonne_kwh': energy_balance['energy_per_tonne_kwh'],
                },
                'temperatures': energy_balance['temperatures'],
                'performance': {
                    'efficiency': energy_balance['efficiency'],
                    'loss_fraction': mass_flows['loss_fraction'],
                    'carbon_per_tonne_steel': self.config.carbon_injection_kg_per_tonne,
                    'tap_to_tap_time_min': self.config.tap_to_tap_time_min,
                },
                'capacity': capacity,
                'metadata': {
                    'furnace_type': 'EAF',
                    'feedstock': 'DRI',
                },
                'error': None
            }

            return result

        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'mass_flows': {},
                'energy_flows': {},
                'performance': {}
            }


def validate_eaf_model():
    """
    Validate EAF model against known data

    For 100,000 tpy steel:
    - Need ~102,000 tpy DRI (2% losses)
    - Carbon injection: 2,500 tpy (25 kg/tonne steel)
    - Energy: 450 kWh/tonne × 100,000 tpy = 45 GWh/year
    """
    print("=" * 70)
    print("EAF Model Validation")
    print("=" * 70)

    # Create EAF
    config = EAFConfiguration(
        temperature_C=1650,
        energy_consumption_kwh_per_tonne=450,
        carbon_injection_kg_per_tonne=25
    )
    eaf = ElectricArcFurnace(config)

    # Run for 100,000 tpy steel
    result = eaf.run(steel_production_tpy=100_000, operating_hours=8000)

    if result['success']:
        print("\n✓ EAF Simulation Successful")
        print(f"\nMass Flows (Annual):")
        print(f"  DRI input:      {result['mass_flows']['dri_tpy']:>10,.0f} tpy")
        print(f"  Carbon input:   {result['mass_flows']['carbon_tpy']:>10,.0f} tpy")
        print(f"  Steel output:   {result['mass_flows']['steel_tpy']:>10,.0f} tpy")
        print(f"  CO₂ emissions:  {result['mass_flows']['co2_tpy']:>10,.0f} tpy")
        print(f"  Losses:         {result['mass_flows']['losses_tpy']:>10,.0f} tpy")

        print(f"\nMass Flows (Continuous):")
        print(f"  DRI input:      {result['mass_flows']['dri_kg_s']:>10.3f} kg/s")
        print(f"  Carbon input:   {result['mass_flows']['carbon_kg_s']:>10.3f} kg/s")
        print(f"  Steel output:   {result['mass_flows']['steel_kg_s']:>10.3f} kg/s")

        print(f"\nEnergy Flows:")
        print(f"  Electrical power:     {result['energy_flows']['electrical_power_kW']:>10,.0f} kW")
        print(f"  Heat required:        {result['energy_flows']['heat_required_kW']:>10,.0f} kW")
        print(f"  Waste heat:           {result['energy_flows']['waste_heat_kW']:>10,.0f} kW")
        print(f"  Energy/tonne:         {result['energy_flows']['energy_per_tonne_kwh']:>10.1f} kWh")

        print(f"\nPerformance:")
        print(f"  Efficiency:           {result['performance']['efficiency']:.1%}")
        print(f"  Loss fraction:        {result['performance']['loss_fraction']:.1%}")
        print(f"  Carbon/tonne steel:   {result['performance']['carbon_per_tonne_steel']:.1f} kg")
        print(f"  Tap-to-tap time:      {result['performance']['tap_to_tap_time_min']:.0f} min")
        print(f"  Temperature:          {result['temperatures']['tapping_C']:.0f}°C")

        print(f"\nCapacity:")
        print(f"  Furnace size:         {result['capacity']['furnace_capacity_tonnes']:.0f} tonnes/heat")
        print(f"  Heats per year:       {result['capacity']['heats_per_year']:,.0f}")
        print(f"  Annual capacity:      {result['capacity']['annual_capacity_tpy']:,.0f} tpy")

        # Validation checks
        print(f"\nValidation:")
        dri_needed = result['mass_flows']['dri_tpy']
        carbon_needed = result['mass_flows']['carbon_tpy']

        # Expected values (from integration document)
        expected_dri = 102_000  # tpy (100k steel + 2% losses)
        expected_carbon = 2_500  # tpy (25 kg/tonne × 100k)

        dri_error = abs(dri_needed - expected_dri) / expected_dri * 100
        carbon_error = abs(carbon_needed - expected_carbon) / expected_carbon * 100

        print(f"  DRI requirement: {dri_needed:,.0f} tpy (expected: {expected_dri:,.0f}, error: {dri_error:.2f}%)")
        print(f"  Carbon requirement: {carbon_needed:,.0f} tpy (expected: {expected_carbon:,.0f}, error: {carbon_error:.2f}%)")

        if dri_error < 1 and carbon_error < 1:
            print(f"  ✓ Validation passed")
        else:
            print(f"  ✗ Validation needs review")
    else:
        print(f"\n✗ Simulation failed: {result['error']}")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    validate_eaf_model()
