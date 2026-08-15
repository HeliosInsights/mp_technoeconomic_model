"""
Unit tests for EAF (Electric Arc Furnace) module

Tests validate:
- Stoichiometry calculations (DRI + C → Steel)
- Carbon injection requirements (25 kg/tonne steel)
- Energy consumption (450 kWh/tonne typical)
- Mass and energy balances
- Integration with DRI output (102,000 tpy DRI → 100,000 tpy steel)
- Graphite usage from Hazer process
"""

import pytest
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from steel.eaf import ElectricArcFurnace, EAFConfiguration
from constants import (
    EAF_T_OPT_C, EAF_ENERGY_KWH_PER_TONNE_TYP,
    EAF_CARBON_PER_TONNE_STEEL, EAF_STEEL_LOSS,
    EAF_TAP_TO_TAP_TYP_MIN
)


class TestEAFConfiguration:
    """Test EAF configuration dataclass"""

    def test_default_configuration(self):
        """Test default configuration values"""
        config = EAFConfiguration()
        assert config.temperature_C == EAF_T_OPT_C
        assert config.energy_consumption_kwh_per_tonne == EAF_ENERGY_KWH_PER_TONNE_TYP
        assert config.carbon_injection_kg_per_tonne == EAF_CARBON_PER_TONNE_STEEL
        assert config.tap_to_tap_time_min == EAF_TAP_TO_TAP_TYP_MIN
        assert config.steel_loss_fraction == EAF_STEEL_LOSS
        assert config.furnace_capacity_tonnes == 100

    def test_custom_configuration(self):
        """Test custom configuration"""
        config = EAFConfiguration(
            temperature_C=1700,
            energy_consumption_kwh_per_tonne=500,
            carbon_injection_kg_per_tonne=30,
            furnace_capacity_tonnes=150
        )
        assert config.temperature_C == 1700
        assert config.energy_consumption_kwh_per_tonne == 500
        assert config.carbon_injection_kg_per_tonne == 30
        assert config.furnace_capacity_tonnes == 150


class TestEAFReactor:
    """Test EAF calculations"""

    def test_reactor_initialization(self):
        """Test reactor can be initialized"""
        eaf = ElectricArcFurnace()
        assert eaf.config is not None
        assert eaf.T_K > 0
        assert eaf.tap_to_tap_time_s > 0

    def test_temperature_validation(self):
        """Test temperature range validation"""
        # Valid temperature
        config = EAFConfiguration(temperature_C=1650)
        eaf = ElectricArcFurnace(config)
        assert eaf.T_K == 1650 + 273.15

        # Temperature outside valid range should raise error
        with pytest.raises(ValueError):
            config = EAFConfiguration(temperature_C=1400)  # Too low
            eaf = ElectricArcFurnace(config)

        with pytest.raises(ValueError):
            config = EAFConfiguration(temperature_C=1900)  # Too high
            eaf = ElectricArcFurnace(config)

    def test_energy_validation(self):
        """Test energy consumption range validation"""
        # Valid energy consumption
        config = EAFConfiguration(energy_consumption_kwh_per_tonne=450)
        eaf = ElectricArcFurnace(config)
        assert eaf.config.energy_consumption_kwh_per_tonne == 450

        # Energy outside valid range should raise error
        with pytest.raises(ValueError):
            config = EAFConfiguration(energy_consumption_kwh_per_tonne=300)  # Too low
            eaf = ElectricArcFurnace(config)

        with pytest.raises(ValueError):
            config = EAFConfiguration(energy_consumption_kwh_per_tonne=600)  # Too high
            eaf = ElectricArcFurnace(config)

    def test_stoichiometry_calculation(self):
        """Test stoichiometric mass balance calculations"""
        eaf = ElectricArcFurnace()

        # Calculate for 100,000 tpy steel
        mass_flows = eaf.calculate_stoichiometry(
            steel_production_tpy=100_000,
            operating_hours=8000
        )

        # Verify all required keys are present
        required_keys = [
            'steel_tpy', 'dri_tpy', 'carbon_tpy', 'co2_tpy', 'losses_tpy',
            'steel_kg_s', 'dri_kg_s', 'carbon_kg_s', 'loss_fraction'
        ]
        for key in required_keys:
            assert key in mass_flows, f"Missing key: {key}"

        # Verify steel production matches target
        assert mass_flows['steel_tpy'] == 100_000, "Steel production mismatch"

        # Verify all masses are positive
        assert mass_flows['dri_tpy'] > 0
        assert mass_flows['carbon_tpy'] > 0
        assert mass_flows['losses_tpy'] > 0

    def test_dri_requirement(self):
        """Test DRI requirement for 100,000 tpy steel"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)

        # With 2% losses, need 100,000 / 0.98 ≈ 102,041 tpy DRI
        expected_dri = 100_000 / (1 - EAF_STEEL_LOSS)
        error = abs(mass_flows['dri_tpy'] - expected_dri) / expected_dri * 100

        assert error < 0.1, f"DRI requirement error {error:.3f}% too high"
        assert 101_000 < mass_flows['dri_tpy'] < 103_000, "DRI requirement outside reasonable range"

    def test_carbon_injection(self):
        """Test carbon injection requirement (25 kg/tonne steel)"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)

        # Should be 25 kg carbon per tonne steel = 2,500 tpy for 100,000 tpy steel
        expected_carbon = 100_000 * (EAF_CARBON_PER_TONNE_STEEL / 1000)  # Convert kg to tonnes
        error = abs(mass_flows['carbon_tpy'] - expected_carbon) / expected_carbon * 100

        assert error < 0.1, f"Carbon requirement error {error:.3f}% too high"
        assert abs(mass_flows['carbon_tpy'] - 2_500) < 1, "Carbon should be exactly 2,500 tpy"

    def test_steel_losses(self):
        """Test steel production losses (2% typical)"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)

        # Losses should be ~2% of DRI input
        loss_fraction = mass_flows['losses_tpy'] / mass_flows['dri_tpy']
        assert abs(loss_fraction - EAF_STEEL_LOSS) < 0.001, "Loss fraction incorrect"

        # For 100,000 tpy steel, losses should be ~2,041 tpy
        expected_losses = mass_flows['dri_tpy'] - mass_flows['steel_tpy']
        assert abs(mass_flows['losses_tpy'] - expected_losses) < 1, "Loss calculation incorrect"

    def test_co2_emissions(self):
        """Test CO₂ emissions from carbon oxidation"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)

        # Some carbon is oxidized to CO₂ (assume 50% in model)
        # C + O₂ → CO₂: 12 kg C → 44 kg CO₂ (ratio 44/12 = 3.67)
        carbon_oxidized_fraction = 0.50
        expected_co2 = mass_flows['carbon_tpy'] * carbon_oxidized_fraction * (44/12)

        # CO₂ should be positive but less than if all carbon oxidized
        assert mass_flows['co2_tpy'] > 0
        assert mass_flows['co2_tpy'] < mass_flows['carbon_tpy'] * (44/12)

        # Should be close to expected value
        error = abs(mass_flows['co2_tpy'] - expected_co2) / expected_co2 * 100
        assert error < 5, f"CO₂ emission calculation error {error:.1f}%"

    def test_energy_balance(self):
        """Test energy balance calculations"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)
        energy = eaf.calculate_energy_balance(mass_flows, T_ambient_C=25)

        # Verify energy balance keys
        required_keys = [
            'sensible_heat_kW', 'latent_heat_kW', 'total_heat_required_kW',
            'electrical_power_kW', 'efficiency', 'waste_heat_kW',
            'energy_per_tonne_kwh', 'temperatures'
        ]
        for key in required_keys:
            assert key in energy, f"Missing energy key: {key}"

        # All energy values should be positive
        assert energy['sensible_heat_kW'] > 0
        assert energy['latent_heat_kW'] > 0
        assert energy['total_heat_required_kW'] > 0
        assert energy['electrical_power_kW'] > 0

        # Efficiency should be positive (can be >1 since it's theoretical heat / electrical input)
        assert energy['efficiency'] > 0

    def test_electrical_power_requirement(self):
        """Test electrical power requirement (450 kWh/tonne typical)"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)
        energy = eaf.calculate_energy_balance(mass_flows)

        # For 100,000 tpy at 8,000 hours/year
        # Average power = 100,000 tonnes * 450 kWh/tonne / 8,000 hours = 5,625 kW
        steel_kg_s = mass_flows['steel_kg_s']
        expected_power = steel_kg_s * (EAF_ENERGY_KWH_PER_TONNE_TYP / 1000) * 1000

        error = abs(energy['electrical_power_kW'] - expected_power) / expected_power * 100
        assert error < 0.1, f"Electrical power calculation error {error:.3f}%"

    def test_capacity_calculation(self):
        """Test production capacity calculations"""
        eaf = ElectricArcFurnace()
        capacity = eaf.calculate_production_capacity(operating_hours=8000)

        # Verify capacity keys
        required_keys = [
            'furnace_capacity_tonnes', 'tap_to_tap_time_min',
            'heats_per_year', 'annual_capacity_tpy', 'operating_hours'
        ]
        for key in required_keys:
            assert key in capacity, f"Missing capacity key: {key}"

        # Values should be positive
        assert capacity['furnace_capacity_tonnes'] > 0
        assert capacity['tap_to_tap_time_min'] > 0
        assert capacity['heats_per_year'] > 0
        assert capacity['annual_capacity_tpy'] > 0

        # Heats per year = operating_hours / (tap_to_tap_time / 60)
        expected_heats = 8000 / (EAF_TAP_TO_TAP_TYP_MIN / 60)
        assert abs(capacity['heats_per_year'] - expected_heats) < 1

    def test_full_simulation_run(self):
        """Test complete EAF simulation for 100,000 tpy steel"""
        eaf = ElectricArcFurnace()
        result = eaf.run(steel_production_tpy=100_000, operating_hours=8000)

        assert result['success'] == True, f"Simulation failed: {result.get('error')}"
        assert result['error'] is None

        # Verify mass flows
        assert result['mass_flows']['steel_tpy'] == 100_000
        assert result['mass_flows']['dri_tpy'] > 100_000
        assert result['mass_flows']['carbon_tpy'] > 0

        # Verify energy flows
        assert result['energy_flows']['electrical_power_kW'] > 0
        assert result['energy_flows']['energy_per_tonne_kwh'] == EAF_ENERGY_KWH_PER_TONNE_TYP

        # Verify performance metrics
        assert result['performance']['efficiency'] > 0
        assert result['performance']['loss_fraction'] == EAF_STEEL_LOSS
        assert result['performance']['carbon_per_tonne_steel'] == EAF_CARBON_PER_TONNE_STEEL

    def test_mass_balance_closure(self):
        """Test that mass is conserved in the furnace"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)

        # Input: DRI + Carbon
        mass_in = mass_flows['dri_kg_s'] + mass_flows['carbon_kg_s']

        # Output: Steel + CO₂ + Losses
        mass_out = mass_flows['steel_kg_s'] + mass_flows['co2_kg_s'] + mass_flows['losses_kg_s']

        # Mass should be conserved within 3% (some carbon remains in steel, not all oxidizes)
        balance_error = abs(mass_in - mass_out) / mass_in * 100
        assert balance_error < 3, f"Mass balance error {balance_error:.2f}% exceeds 3%"

    def test_hazer_graphite_compatibility(self):
        """Test that EAF can use graphite from Hazer process"""
        eaf = ElectricArcFurnace()
        mass_flows = eaf.calculate_stoichiometry(steel_production_tpy=100_000)

        # For 100,000 tpy steel, need 2,500 tpy carbon
        # Hazer produces ~19,553 tpy graphite for this system
        # So EAF uses ~12.8% of Hazer graphite production
        hazer_graphite_total = 19_553  # From integration document
        graphite_to_eaf_fraction = mass_flows['carbon_tpy'] / hazer_graphite_total

        assert 0.10 < graphite_to_eaf_fraction < 0.15, "EAF graphite fraction outside expected range"
        assert mass_flows['carbon_tpy'] < hazer_graphite_total, "EAF needs more carbon than Hazer produces"


class TestEAFIntegration:
    """Test EAF integration with DRI and Hazer systems"""

    def test_dri_eaf_integration(self):
        """Test DRI output matches EAF input for 100,000 tpy steel"""
        from steel.dri import DRIReactor

        # EAF for 100,000 tpy steel
        eaf = ElectricArcFurnace()
        eaf_result = eaf.run(steel_production_tpy=100_000)
        dri_needed = eaf_result['mass_flows']['dri_tpy']

        # DRI to produce required amount
        dri = DRIReactor()
        dri_result = dri.run(dri_production_tpy=dri_needed)

        # DRI output should match EAF input
        assert abs(dri_result['mass_flows']['dri_tpy'] - dri_needed) < 1

    def test_integration_with_validation_script(self):
        """Test EAF matches steel chain validation expectations"""
        eaf = ElectricArcFurnace()
        result = eaf.run(steel_production_tpy=100_000)

        # Expected values from integration document
        expected_dri = 102_000
        expected_carbon = 2_500

        dri_error = abs(result['mass_flows']['dri_tpy'] - expected_dri) / expected_dri * 100
        carbon_error = abs(result['mass_flows']['carbon_tpy'] - expected_carbon) / expected_carbon * 100

        assert dri_error < 1, f"DRI requirement error {dri_error:.2f}% exceeds 1%"
        assert carbon_error < 1, f"Carbon requirement error {carbon_error:.2f}% exceeds 1%"


class TestEAFValidation:
    """Test EAF validation against industry standards"""

    def test_validation_script_consistency(self):
        """Test that EAF model matches validation script results"""
        from steel.eaf import validate_eaf_model

        # Run validation (should not raise any errors)
        try:
            validate_eaf_model()
            validation_passed = True
        except Exception as e:
            validation_passed = False
            pytest.fail(f"Validation script raised error: {e}")

        assert validation_passed, "EAF validation script failed"

    def test_industry_standard_parameters(self):
        """Test parameters match industry standards"""
        eaf = ElectricArcFurnace()

        # Temperature should be 1650°C (typical for EAF steelmaking)
        assert eaf.config.temperature_C == 1650

        # Energy consumption should be 450 kWh/tonne (typical for DRI-based EAF)
        assert eaf.config.energy_consumption_kwh_per_tonne == 450

        # Carbon injection should be 25 kg/tonne
        assert eaf.config.carbon_injection_kg_per_tonne == 25

        # Tap-to-tap time should be 45 min (typical)
        assert eaf.config.tap_to_tap_time_min == 45


if __name__ == "__main__":
    pytest.main([__file__, '-v'])
