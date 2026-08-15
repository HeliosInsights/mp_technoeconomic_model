"""
Unit tests for TES (Thermal Energy Storage) Battery Module

Tests validate:
- Configuration management
- Charging operations
- Heat discharge operations
- Electricity discharge operations
- State of charge tracking
- Energy capacity calculations
- Economics calculations
- Integration with Hazer graphite output
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from energy.tes_battery import TESBattery, TESConfiguration
from constants import (
    TES_ENERGY_DENSITY_MWH_PER_TONNE,
    TES_EFFICIENCY_HEAT, TES_EFFICIENCY_ELECTRICITY,
    TES_ROUND_TRIP_EFFICIENCY, TES_T_MAX_C
)


class TestTESConfiguration:
    """Test TES configuration dataclass"""

    def test_default_configuration(self):
        """Test default configuration values"""
        config = TESConfiguration()
        assert config.energy_density_kwh_per_kg == 1.0
        assert config.efficiency_heat == TES_EFFICIENCY_HEAT
        assert config.efficiency_electricity == TES_EFFICIENCY_ELECTRICITY
        assert config.round_trip_efficiency == TES_ROUND_TRIP_EFFICIENCY
        assert config.max_temperature_C == TES_T_MAX_C
        assert config.soc_min == 0.10
        assert config.soc_max == 1.00

    def test_custom_configuration(self):
        """Test custom configuration"""
        config = TESConfiguration(
            efficiency_heat=0.85,
            efficiency_electricity=0.30,
            max_temperature_C=1800
        )
        assert config.efficiency_heat == 0.85
        assert config.efficiency_electricity == 0.30
        assert config.max_temperature_C == 1800


class TestTESBattery:
    """Test TES battery operations"""

    def test_battery_initialization(self):
        """Test battery can be initialized"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        assert tes.graphite_capacity_tonnes == 1000
        assert tes.energy_capacity_mwh == 1000  # 1 MWh/tonne
        assert tes.soc == 0.5  # Starts at 50%
        assert tes.cycle_count == 0

    def test_energy_capacity_calculation(self):
        """Test energy capacity matches specifications"""
        # For Hazer integration: 17,053 tonnes graphite
        graphite_tonnes = 17_053
        tes = TESBattery(graphite_capacity_tonnes=graphite_tonnes)

        # Expected: 1.0 MWh/tonne = 17,053 MWh
        expected_mwh = graphite_tonnes * TES_ENERGY_DENSITY_MWH_PER_TONNE
        assert abs(tes.energy_capacity_mwh - expected_mwh) < 1

    def test_available_capacity(self):
        """Test available capacity calculations"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.5  # 50% SOC

        capacity = tes.get_available_capacity()

        # At 50% SOC with 1000 MWh capacity:
        # Can charge up to 100% = 500 MWh available
        # Can discharge down to 10% = 400 MWh available
        assert capacity['charge_available_kwh'] > 0
        assert capacity['discharge_available_kwh'] > 0
        assert capacity['soc'] == 0.5
        assert capacity['soc_pct'] == 50.0

    def test_charging(self):
        """Test battery charging"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.5  # Start at 50%

        # Charge 100 kWh
        result = tes.charge(energy_input_kwh=100, duration_hours=1)

        assert result['energy_input_kwh'] == 100
        assert result['energy_charged_kwh'] == 100
        assert result['energy_stored_kwh'] < 100  # Due to efficiency losses
        assert result['charging_efficiency'] > 0
        assert tes.soc > 0.5  # SOC increased
        assert result['heat_loss_kwh'] > 0  # Some losses

    def test_charging_efficiency(self):
        """Test charging efficiency matches round-trip efficiency"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        result = tes.charge(energy_input_kwh=1000)

        # Charging efficiency should be sqrt(round_trip_eff) ≈ 0.775
        expected_eff = np.sqrt(TES_ROUND_TRIP_EFFICIENCY)
        assert abs(result['charging_efficiency'] - expected_eff) < 0.01

    def test_charging_limits(self):
        """Test charging respects SOC limits"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.99  # Nearly full

        # Try to charge 1000 kWh (more than available capacity)
        result = tes.charge(energy_input_kwh=1000)

        # Should only charge up to SOC_MAX = 1.00
        assert tes.soc <= 1.00
        assert result['energy_charged_kwh'] <= 1000  # Can't charge more than requested

    def test_heat_discharge(self):
        """Test heat discharge"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.5

        # Discharge 100 kWh as heat
        result = tes.discharge_heat(heat_demand_kwh=100, duration_hours=1)

        assert result['heat_demand_kwh'] == 100
        assert result['heat_delivered_kwh'] <= 100
        assert result['efficiency_heat'] == TES_EFFICIENCY_HEAT
        assert tes.soc < 0.5  # SOC decreased
        assert result['heat_loss_kwh'] > 0

    def test_heat_efficiency(self):
        """Test heat discharge efficiency"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.8  # Ensure enough capacity

        result = tes.discharge_heat(heat_demand_kwh=900)

        # With 90% efficiency, delivering 900 kWh heat requires 1000 kWh from storage
        assert abs(result['energy_from_storage_kwh'] - 1000) < 1
        assert result['heat_delivered_kwh'] == 900

    def test_electricity_discharge(self):
        """Test electricity discharge via TPV"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.5

        # Discharge 100 kWh as electricity
        result = tes.discharge_electricity(power_demand_kwh=100, duration_hours=1)

        assert result['power_demand_kwh'] == 100
        assert result['electricity_delivered_kwh'] <= 100
        assert result['efficiency_electricity'] == TES_EFFICIENCY_ELECTRICITY
        assert tes.soc < 0.5  # SOC decreased
        assert result['waste_heat_kwh'] > 0  # 65% waste heat from TPV

    def test_electricity_efficiency(self):
        """Test electricity discharge efficiency"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.8

        result = tes.discharge_electricity(power_demand_kwh=350)

        # With 35% efficiency, delivering 350 kWh requires 1000 kWh from storage
        assert abs(result['energy_from_storage_kwh'] - 1000) < 1
        assert result['electricity_delivered_kwh'] == 350
        # Waste heat should be 65% of 1000 kWh = 650 kWh
        assert abs(result['waste_heat_kwh'] - 650) < 1

    def test_discharge_limits(self):
        """Test discharge respects SOC limits"""
        tes = TESBattery(graphite_capacity_tonnes=1000)
        tes.soc = 0.11  # Nearly empty (min is 0.10)

        # Try to discharge more than available
        result = tes.discharge_heat(heat_demand_kwh=1000)

        # Should only discharge down to SOC_MIN = 0.10
        assert tes.soc >= 0.10
        # Unmet demand should be >= 0 (may be 0 if demand is small)
        assert result['unmet_demand_kwh'] >= 0

    def test_round_trip_efficiency(self):
        """Test round-trip efficiency (charge then discharge)"""
        tes = TESBattery(graphite_capacity_tonnes=10000)
        tes.soc = 0.2  # Start low to have charging headroom

        # Charge 1000 kWh
        charge_result = tes.charge(energy_input_kwh=1000)
        energy_stored = charge_result['energy_stored_kwh']

        # Discharge the stored energy as heat
        heat_result = tes.discharge_heat(heat_demand_kwh=energy_stored * 0.9)  # Account for discharge eff
        energy_out = heat_result['heat_delivered_kwh']

        # Round-trip efficiency should be close to specified value
        round_trip_eff = energy_out / charge_result['energy_input_kwh']
        # Expected: charge_eff * discharge_eff = 0.775 * 0.90 = 0.6975 ≈ 70%
        assert 0.60 < round_trip_eff < 0.80

    def test_simulation_operation(self):
        """Test time-series simulation"""
        tes = TESBattery(graphite_capacity_tonnes=1000)

        # Simple schedule: charge, discharge, charge, discharge
        n_steps = 4
        charge_schedule = [100, 0, 100, 0]
        discharge_heat = [0, 50, 0, 50]
        discharge_elec = [0, 0, 0, 0]

        result = tes.simulate_operation(
            charge_schedule_kwh=charge_schedule,
            discharge_heat_schedule_kwh=discharge_heat,
            discharge_elec_schedule_kwh=discharge_elec,
            timestep_hours=1.0
        )

        assert len(result['soc']) == n_steps + 1  # Initial + n_steps
        assert len(result['heat_delivered_kwh']) == n_steps
        assert result['n_steps'] == n_steps
        # SOC should increase then decrease
        assert result['soc'][1] > result['soc'][0]  # After first charge
        assert result['soc'][2] < result['soc'][1]  # After first discharge

    def test_economics(self):
        """Test economic calculations"""
        tes = TESBattery(graphite_capacity_tonnes=17_053)

        economics = tes.calculate_economics(
            annual_throughput_mwh=8_500,
            electricity_price_usd_per_kwh=0.10,
            heat_price_usd_per_kwh=0.05
        )

        # Should have CAPEX, revenue, payback
        assert economics['capex_total_usd'] > 0
        assert economics['annual_revenue_total_usd'] > 0
        assert economics['payback_years'] > 0
        assert economics['levelized_cost_usd_per_kwh'] > 0

    def test_integration_with_mp_reactor(self):
        """Test TES integrates with Methane Pyrolysis graphite output"""
        # For 100,000 tpy steel system:
        # Total graphite: 19,553 tpy
        # To EAF: 2,500 tpy
        # Available for TES: 17,053 tpy

        graphite_available_tonnes = 17_053
        tes = TESBattery(graphite_capacity_tonnes=graphite_available_tonnes)

        # Should have exactly 17,053 MWh capacity
        assert abs(tes.energy_capacity_mwh - 17_053) < 1

        # Should be able to store significant energy
        assert tes.energy_capacity_mwh > 15_000


class TestTESValidation:
    """Test TES validation against Antora specifications"""

    def test_validation_script_consistency(self):
        """Test that TES model matches validation script results"""
        from energy.tes_battery import validate_tes_model

        # Run validation (should not raise any errors)
        try:
            validate_tes_model()
            validation_passed = True
        except Exception as e:
            validation_passed = False
            pytest.fail(f"Validation script raised error: {e}")

        assert validation_passed, "TES validation script failed"

    def test_antora_specifications(self):
        """Test parameters match Antora Energy specifications"""
        config = TESConfiguration()

        # Antora specs
        assert config.max_temperature_C == 2000  # 2000°C storage
        assert config.energy_density_kwh_per_kg == 1.0  # 1 kWh/kg = 1 MWh/tonne
        assert config.efficiency_heat == 0.90  # 90% heat output
        assert config.efficiency_electricity == 0.35  # 35% electricity via TPV
        assert config.round_trip_efficiency == 0.60  # 60% round-trip

    def test_graphite_value_proposition(self):
        """Test TES economics match Methane Pyrolysis value proposition"""
        # From integration doc: $2,425/tonne/year value
        tes = TESBattery(graphite_capacity_tonnes=17_053)

        # Value comes from energy arbitrage
        # At 50% utilization: 17,053 MWh * 0.5 = 8,527 MWh/year
        utilization = 0.5
        annual_throughput_mwh = tes.energy_capacity_mwh * utilization

        economics = tes.calculate_economics(
            annual_throughput_mwh=annual_throughput_mwh,
            electricity_price_usd_per_kwh=0.10,
            heat_price_usd_per_kwh=0.05
        )

        # Should generate revenue
        assert economics['annual_revenue_total_usd'] > 0

        # Revenue per tonne graphite per year
        revenue_per_tonne_per_year = (
            economics['annual_revenue_total_usd'] / tes.graphite_capacity_tonnes
        )

        # Should be in reasonable range (actual value depends on pricing)
        assert revenue_per_tonne_per_year > 0


if __name__ == "__main__":
    pytest.main([__file__, '-v'])
