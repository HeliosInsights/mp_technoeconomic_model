"""
Unit tests for DRI (Direct Reduced Iron) module

Tests validate:
- Stoichiometry calculations (Fe₂O₃ + 3H₂ → 2Fe + 3H₂O)
- Lambda factor (excess H₂) implementation
- Mass and energy balances
- Temperature and pressure ranges
- Validation against peer-reviewed literature (60 kg H₂/tonne DRI)
"""

import pytest
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from steel.dri import DRIReactor, DRIConfiguration
from constants import (
    DRI_T_OPT_C, DRI_P_OPT_BAR, DRI_METALLIZATION_TYP,
    DRI_H2_PER_TONNE_DRI, MW_H2, MW_H2O, MW_FE2O3
)


class TestDRIConfiguration:
    """Test DRI configuration dataclass"""

    def test_default_configuration(self):
        """Test default configuration values"""
        config = DRIConfiguration()
        assert config.reactor_type == "shaft"
        assert config.temperature_C == DRI_T_OPT_C
        assert config.pressure_bar == DRI_P_OPT_BAR
        assert config.target_metallization == DRI_METALLIZATION_TYP
        assert config.ore_type == "hematite"
        assert config.ore_grade == 0.65
        assert config.lambda_h2 == 1.20

    def test_custom_configuration(self):
        """Test custom configuration"""
        config = DRIConfiguration(
            temperature_C=950,
            pressure_bar=4.0,
            lambda_h2=1.15,
            ore_grade=0.70
        )
        assert config.temperature_C == 950
        assert config.pressure_bar == 4.0
        assert config.lambda_h2 == 1.15
        assert config.ore_grade == 0.70


class TestDRIReactor:
    """Test DRI reactor calculations"""

    def test_reactor_initialization(self):
        """Test reactor can be initialized"""
        reactor = DRIReactor()
        assert reactor.config is not None
        assert reactor.T_K > 0
        assert reactor.P_Pa > 0

    def test_temperature_validation(self):
        """Test temperature range validation"""
        # Valid temperature
        config = DRIConfiguration(temperature_C=900)
        reactor = DRIReactor(config)
        assert reactor.T_K == 900 + 273.15

        # Temperature outside valid range should raise error
        with pytest.raises(ValueError):
            config = DRIConfiguration(temperature_C=500)  # Too low
            reactor = DRIReactor(config)

        with pytest.raises(ValueError):
            config = DRIConfiguration(temperature_C=1200)  # Too high
            reactor = DRIReactor(config)

    def test_stoichiometry_calculation(self):
        """Test stoichiometric mass balance calculations"""
        reactor = DRIReactor()

        # Calculate for 100,000 tpy DRI
        mass_flows = reactor.calculate_stoichiometry(
            dri_production_tpy=100_000,
            operating_hours=8000
        )

        # Verify all required keys are present
        required_keys = [
            'dri_tpy', 'ore_tpy', 'h2_tpy', 'h2o_tpy', 'h2_unreacted_tpy',
            'dri_kg_s', 'ore_kg_s', 'h2_kg_s', 'h2o_kg_s',
            'n_Fe', 'n_Fe2O3', 'n_H2', 'n_H2_stoich', 'n_H2O',
            'metallization', 'fe_content', 'lambda_h2'
        ]
        for key in required_keys:
            assert key in mass_flows, f"Missing key: {key}"

        # Verify DRI production matches target
        assert abs(mass_flows['dri_tpy'] - 100_000) < 1, "DRI production mismatch"

        # Verify all masses are positive
        assert mass_flows['ore_tpy'] > 0
        assert mass_flows['h2_tpy'] > 0
        assert mass_flows['h2o_tpy'] > 0

    def test_h2_consumption_validation(self):
        """Test H₂ consumption matches industry standard (60 kg/tonne DRI)"""
        reactor = DRIReactor()

        # Calculate for 1 tonne DRI
        mass_flows = reactor.calculate_stoichiometry(
            dri_production_tpy=1000,  # 1000 tpy for easy calculation
            operating_hours=8000
        )

        # Calculate H₂ per tonne DRI
        h2_per_tonne = (mass_flows['h2_tpy'] / mass_flows['dri_tpy']) * 1000

        # Should be close to 60 kg/tonne (with lambda = 1.20)
        expected = DRI_H2_PER_TONNE_DRI
        error = abs(h2_per_tonne - expected) / expected * 100

        assert error < 5, f"H₂ consumption error {error:.2f}% exceeds 5% threshold"
        assert 55 < h2_per_tonne < 65, f"H₂ consumption {h2_per_tonne:.1f} kg outside reasonable range"

    def test_lambda_factor_effect(self):
        """Test that lambda factor increases H₂ consumption"""
        # Test with no excess (lambda = 1.0)
        config1 = DRIConfiguration(lambda_h2=1.0)
        reactor1 = DRIReactor(config1)
        mass1 = reactor1.calculate_stoichiometry(dri_production_tpy=1000)

        # Test with 20% excess (lambda = 1.2)
        config2 = DRIConfiguration(lambda_h2=1.2)
        reactor2 = DRIReactor(config2)
        mass2 = reactor2.calculate_stoichiometry(dri_production_tpy=1000)

        # H₂ consumption should be 20% higher with lambda = 1.2
        ratio = mass2['h2_tpy'] / mass1['h2_tpy']
        assert abs(ratio - 1.2) < 0.01, f"Lambda factor not applied correctly: ratio={ratio:.3f}"

        # Unreacted H₂ should be non-zero with lambda > 1
        assert mass2['h2_unreacted_tpy'] > 0, "No unreacted H₂ with lambda > 1"
        assert mass1['h2_unreacted_tpy'] == 0, "Unreacted H₂ present with lambda = 1"

    def test_water_production(self):
        """Test water production from stoichiometry (Fe₂O₃ + 3H₂ → 2Fe + 3H₂O)"""
        reactor = DRIReactor()
        mass_flows = reactor.calculate_stoichiometry(dri_production_tpy=100_000)

        # For every 3 mol H₂ consumed, 3 mol H₂O produced (1:1 ratio)
        # But only stoichiometric H₂ is converted, not excess
        n_H2_stoich = mass_flows['n_H2_stoich']
        n_H2O = mass_flows['n_H2O']

        assert abs(n_H2O - n_H2_stoich) < 0.01, "H₂O/H₂ molar ratio should be 1:1"

        # Mass ratio should be MW_H2O/MW_H2 = 18/2 = 9
        h2_stoich_mass = n_H2_stoich * MW_H2
        h2o_mass = n_H2O * MW_H2O
        mass_ratio = h2o_mass / h2_stoich_mass
        expected_ratio = MW_H2O / MW_H2

        assert abs(mass_ratio - expected_ratio) < 0.01, f"H₂O/H₂ mass ratio mismatch"

    def test_ore_grade_effect(self):
        """Test that lower ore grade increases ore requirement.

        NOTE: `ore_grade` is the Fe MASS FRACTION, not the Fe₂O₃ fraction — the
        original comments here said "70% Fe₂O₃" while passing 0.70 as Fe, which
        is the same confusion recorded as a fixed bug at dri.py:165. 0.70 Fe is
        also above the 69.94% pure-hematite ceiling and is now rejected outright,
        so this uses 0.69.
        """
        # High grade ore (69% Fe — just under the pure-Fe₂O₃ ceiling of 69.94%)
        config1 = DRIConfiguration(ore_grade=0.69)
        reactor1 = DRIReactor(config1)
        mass1 = reactor1.calculate_stoichiometry(dri_production_tpy=100_000)

        # Low grade ore (60% Fe)
        config2 = DRIConfiguration(ore_grade=0.60)
        reactor2 = DRIReactor(config2)
        mass2 = reactor2.calculate_stoichiometry(dri_production_tpy=100_000)

        # Lower grade should require more ore
        assert mass2['ore_tpy'] > mass1['ore_tpy'], "Ore requirement should increase with lower grade"

        # Ore ratio should match the inverse grade ratio
        ratio = mass2['ore_tpy'] / mass1['ore_tpy']
        expected_ratio = 0.69 / 0.60
        assert abs(ratio - expected_ratio) < 0.01, "Ore grade scaling incorrect"

    def test_energy_balance(self):
        """Test heat balance calculations"""
        reactor = DRIReactor()
        mass_flows = reactor.calculate_stoichiometry(dri_production_tpy=100_000)
        energy = reactor.calculate_heat_balance(mass_flows, T_ambient_C=25)

        # Verify energy balance keys
        required_keys = [
            'reaction_heat_kW', 'preheat_h2_kW', 'preheat_ore_kW',
            'preheat_total_kW', 'product_heat_kW', 'net_heat_kW',
            'waste_heat_available_kW', 'temperatures'
        ]
        for key in required_keys:
            assert key in energy, f"Missing energy key: {key}"

        # Preheat energy should be positive
        assert energy['preheat_total_kW'] > 0
        assert energy['preheat_h2_kW'] > 0
        assert energy['preheat_ore_kW'] > 0

        # Waste heat should be non-negative
        assert energy['waste_heat_available_kW'] >= 0

    def test_full_simulation_run(self):
        """Test complete DRI simulation for 100,000 tpy steel system"""
        reactor = DRIReactor()

        # This is the DRI requirement for 100,000 tpy steel (from EAF)
        result = reactor.run(dri_production_tpy=102_000, operating_hours=8000)

        assert result['success'] == True, f"Simulation failed: {result.get('error')}"
        assert result['error'] is None

        # Verify mass flows (note: run() uses 'iron_ore_tpy' not 'ore_tpy')
        assert result['mass_flows']['dri_tpy'] == 102_000
        assert result['mass_flows']['h2_tpy'] > 0
        assert result['mass_flows']['iron_ore_tpy'] > 0
        assert result['mass_flows']['h2o_tpy'] > 0

        # Verify energy flows
        assert result['energy_flows']['net_heat_required_kW'] != 0  # Can be positive or negative
        assert result['energy_flows']['waste_heat_available_kW'] >= 0

        # Verify performance metrics
        assert 0.9 <= result['performance']['metallization'] <= 0.95
        assert 0.9 <= result['performance']['fe_content'] <= 0.95

    def test_mass_balance_closure(self):
        """Test that mass is conserved in the reactor"""
        reactor = DRIReactor()
        mass_flows = reactor.calculate_stoichiometry(dri_production_tpy=100_000)

        # Input: Ore + H₂
        mass_in = mass_flows['ore_kg_s'] + mass_flows['h2_kg_s']

        # Output: DRI + H₂O + unreacted H₂ + gangue (ore - Fe₂O₃)
        # Gangue = ore - Fe₂O₃ = ore * (1 - ore_grade)
        fe2o3_mass = mass_flows['n_Fe2O3'] * MW_FE2O3
        gangue_mass = mass_flows['ore_kg_s'] - fe2o3_mass

        mass_out = (mass_flows['dri_kg_s'] +
                   mass_flows['h2o_kg_s'] +
                   mass_flows['h2_unreacted_kg_s'] +
                   gangue_mass)

        # Mass should be conserved within 5% (some discrepancy due to non-Fe elements in DRI)
        balance_error = abs(mass_in - mass_out) / mass_in * 100
        assert balance_error < 5, f"Mass balance error {balance_error:.2f}% exceeds 5%"

    def test_integration_with_100k_steel_system(self):
        """Test DRI integrates correctly with 100,000 tpy steel target"""
        reactor = DRIReactor()

        # For 100,000 tpy steel, need ~102,000 tpy DRI (2% EAF losses)
        result = reactor.run(dri_production_tpy=102_000)

        # H₂ requirement should be ~6,100 tpy (from integration doc)
        h2_required = result['mass_flows']['h2_tpy']
        expected_h2 = 6_120  # From integration document
        error = abs(h2_required - expected_h2) / expected_h2 * 100

        assert error < 5, f"H₂ requirement {h2_required:.0f} tpy differs from expected {expected_h2} tpy by {error:.1f}%"


class TestDRIValidation:
    """Test DRI validation against peer-reviewed literature"""

    def test_validation_script_consistency(self):
        """Test that DRI model matches validation script results"""
        from steel.dri import validate_dri_model

        # Run validation (should not raise any errors)
        # Capture would require redirecting stdout, so just ensure it runs
        try:
            validate_dri_model()
            validation_passed = True
        except Exception as e:
            validation_passed = False
            pytest.fail(f"Validation script raised error: {e}")

        assert validation_passed, "DRI validation script failed"

    def test_against_jcelpro_notebook(self):
        """Test parameters match peer-reviewed JCElPro article"""
        reactor = DRIReactor()

        # Temperature should be 900°C (from notebook line 1224)
        assert reactor.config.temperature_C == 900

        # Lambda factor should be 1.20 (from notebook line 463)
        assert reactor.config.lambda_h2 == 1.20

        # Metallization should be ~0.93-0.94 (from notebook)
        assert 0.92 <= reactor.config.target_metallization <= 0.94


if __name__ == "__main__":
    pytest.main([__file__, '-v'])
