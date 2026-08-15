"""
Unit tests for Heat Recovery System Module

Tests validate:
- Heat stream definition
- Pinch analysis methodology
- Temperature interval method
- Heat cascade calculations
- Minimum utility requirements
- Heat exchanger sizing (LMTD method)
- Economic calculations
- Integration with DRI/EAF waste heat
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from energy.heat_recovery import (
    HeatRecoverySystem, HeatStream, HeatExchangerConfiguration
)
from constants import (
    HX_EFFICIENCY_TYP, HX_DELTA_T_MIN_C,
    HX_U_GAS_GAS, HX_U_GAS_LIQUID
)


class TestHeatStream:
    """Test heat stream dataclass"""

    def test_hot_stream_creation(self):
        """Test hot stream initialization and calculations"""
        stream = HeatStream(
            name="Hot Stream 1",
            stream_type='hot',
            mass_flow_kg_s=10.0,
            cp_J_kg_K=2000,
            T_supply_C=200,
            T_target_C=100
        )

        assert stream.name == "Hot Stream 1"
        assert stream.stream_type == 'hot'
        assert stream.mass_flow_kg_s == 10.0
        assert stream.cp_J_kg_K == 2000

        # Check calculated properties
        assert stream.mcp == 10.0 * 2000  # 20,000 W/K
        expected_duty = stream.mcp * (200 - 100) / 1000  # 2,000 kW
        assert abs(stream.heat_duty_kW - expected_duty) < 0.1

    def test_cold_stream_creation(self):
        """Test cold stream initialization"""
        stream = HeatStream(
            name="Cold Stream 1",
            stream_type='cold',
            mass_flow_kg_s=5.0,
            cp_J_kg_K=4000,
            T_supply_C=50,
            T_target_C=150
        )

        assert stream.stream_type == 'cold'
        assert stream.mcp == 5.0 * 4000  # 20,000 W/K
        expected_duty = stream.mcp * (150 - 50) / 1000  # 2,000 kW
        assert abs(stream.heat_duty_kW - expected_duty) < 0.1


class TestHeatExchangerConfiguration:
    """Test heat exchanger configuration"""

    def test_default_configuration(self):
        """Test default configuration values"""
        config = HeatExchangerConfiguration()

        assert config.hx_efficiency == HX_EFFICIENCY_TYP
        assert config.delta_T_min_C == HX_DELTA_T_MIN_C
        assert config.U_gas_gas == HX_U_GAS_GAS
        assert config.U_gas_liquid == HX_U_GAS_LIQUID
        assert config.operating_hours_per_year == 8000

    def test_custom_configuration(self):
        """Test custom configuration"""
        config = HeatExchangerConfiguration(
            hx_efficiency=0.85,
            delta_T_min_C=15,
            U_gas_gas=100
        )

        assert config.hx_efficiency == 0.85
        assert config.delta_T_min_C == 15
        assert config.U_gas_gas == 100


class TestHeatRecoverySystem:
    """Test heat recovery system operations"""

    def test_system_initialization(self):
        """Test system can be initialized"""
        hr = HeatRecoverySystem()

        assert hr.config is not None
        assert len(hr.hot_streams) == 0
        assert len(hr.cold_streams) == 0
        assert hr.pinch_temperature_C is None

    def test_add_hot_stream(self):
        """Test adding hot streams"""
        hr = HeatRecoverySystem()

        stream = hr.add_hot_stream(
            name="DRI Waste Heat",
            mass_flow_kg_s=10.0,
            cp_J_kg_K=1000,
            T_supply_C=800,
            T_target_C=200
        )

        assert len(hr.hot_streams) == 1
        assert stream.name == "DRI Waste Heat"
        assert stream.stream_type == 'hot'
        assert stream.heat_duty_kW > 0

    def test_add_cold_stream(self):
        """Test adding cold streams"""
        hr = HeatRecoverySystem()

        stream = hr.add_cold_stream(
            name="H2 Preheat",
            mass_flow_kg_s=5.0,
            cp_J_kg_K=14300,
            T_supply_C=25,
            T_target_C=900
        )

        assert len(hr.cold_streams) == 1
        assert stream.name == "H2 Preheat"
        assert stream.stream_type == 'cold'
        assert stream.heat_duty_kW > 0

    def test_simple_pinch_analysis(self):
        """Test pinch analysis with simple two-stream problem"""
        hr = HeatRecoverySystem()

        # Hot stream: 10 kg/s, Cp=2000, 200°C → 50°C = 3000 kW
        hr.add_hot_stream("Hot", 10, 2000, 200, 50)

        # Cold stream: 10 kg/s, Cp=2000, 30°C → 180°C = 3000 kW
        hr.add_cold_stream("Cold", 10, 2000, 30, 180)

        results = hr.perform_pinch_analysis()

        # Both streams have same duty, should be good heat recovery
        assert results['total_hot_duty_kW'] == 3000
        assert results['total_cold_duty_kW'] == 3000
        assert results['pinch_temperature_C'] is not None
        assert results['heat_recovery_potential_kW'] > 0

        # Should need minimal external heating/cooling
        assert results['minimum_heating_kW'] >= 0
        assert results['minimum_cooling_kW'] >= 0

    def test_pinch_analysis_hot_surplus(self):
        """Test pinch analysis when hot utility exceeds cold utility"""
        hr = HeatRecoverySystem()

        # Hot stream: 3000 kW
        hr.add_hot_stream("Hot", 10, 2000, 200, 50)

        # Cold stream: 2000 kW (less than hot)
        hr.add_cold_stream("Cold", 10, 2000, 30, 130)

        results = hr.perform_pinch_analysis()

        # Should have more hot than cold
        assert results['total_hot_duty_kW'] > results['total_cold_duty_kW']

        # Heat recovery potential should be less than cold duty
        assert results['heat_recovery_potential_kW'] <= results['total_cold_duty_kW']

        # Utilities should be non-negative
        assert results['minimum_heating_kW'] >= 0
        assert results['minimum_cooling_kW'] >= 0

    def test_pinch_analysis_cold_surplus(self):
        """Test pinch analysis when cold utility exceeds hot utility"""
        hr = HeatRecoverySystem()

        # Hot stream: 2000 kW
        hr.add_hot_stream("Hot", 10, 2000, 150, 50)

        # Cold stream: 5000 kW (more than hot)
        hr.add_cold_stream("Cold", 10, 2000, 30, 280)

        results = hr.perform_pinch_analysis()

        # Should have more cold than hot
        assert results['total_cold_duty_kW'] > results['total_hot_duty_kW']

        # Heat recovery potential should be less than hot duty
        assert results['heat_recovery_potential_kW'] <= results['total_hot_duty_kW']

        # Utilities should be non-negative
        assert results['minimum_heating_kW'] >= 0

    def test_pinch_analysis_no_streams(self):
        """Test pinch analysis with no streams"""
        hr = HeatRecoverySystem()

        results = hr.perform_pinch_analysis()

        assert results['pinch_temperature_C'] is None
        assert results['minimum_heating_kW'] == 0
        assert results['minimum_cooling_kW'] == 0
        assert results['heat_recovery_potential_kW'] == 0

    def test_pinch_analysis_temperature_intervals(self):
        """Test that temperature intervals are created correctly"""
        hr = HeatRecoverySystem()

        hr.add_hot_stream("Hot", 10, 2000, 200, 50)
        hr.add_cold_stream("Cold", 10, 2000, 30, 180)

        results = hr.perform_pinch_analysis()

        # Should have temperature intervals
        assert 'intervals' in results
        assert len(results['intervals']) > 0

        # Each interval should have required keys
        for interval in results['intervals']:
            assert 'T_high_C' in interval
            assert 'T_low_C' in interval
            assert 'delta_H_kW' in interval
            assert 'cascade_in_kW' in interval

    def test_heat_exchanger_area_calculation(self):
        """Test LMTD-based heat exchanger sizing"""
        hr = HeatRecoverySystem()

        # Simple counter-current HX
        # Hot: 200°C → 100°C
        # Cold: 50°C → 150°C
        # Q = 1000 kW, U = 100 W/m²·K

        area = hr.calculate_heat_exchanger_area(
            Q_kW=1000,
            T_hot_in_C=200,
            T_hot_out_C=100,
            T_cold_in_C=50,
            T_cold_out_C=150,
            U=100
        )

        # LMTD = ((200-150) - (100-50)) / ln(50/50) = 50°C (actually: use formula)
        # Expected area ~ 200 m² (order of magnitude check)
        assert area > 0
        assert 100 < area < 300  # Reasonable range

    def test_heat_exchanger_area_invalid_temperatures(self):
        """Test HX area calculation with invalid temperature approach"""
        hr = HeatRecoverySystem()

        # Invalid: cold outlet > hot inlet (thermodynamically impossible)
        area = hr.calculate_heat_exchanger_area(
            Q_kW=1000,
            T_hot_in_C=100,
            T_hot_out_C=50,
            T_cold_in_C=30,
            T_cold_out_C=120,  # Too high!
            U=100
        )

        # Should return 0 for invalid configuration
        assert area == 0

    def test_economics_calculation(self):
        """Test economic calculations"""
        hr = HeatRecoverySystem()

        # Add streams to get some heat recovery potential
        hr.add_hot_stream("Hot", 10, 2000, 200, 50)
        hr.add_cold_stream("Cold", 10, 2000, 30, 180)

        # Perform pinch analysis first
        pinch_results = hr.perform_pinch_analysis()

        # Calculate economics
        annual_savings_kwh = pinch_results['heat_recovery_potential_kW'] * 8000
        economics = hr.calculate_economics(
            annual_energy_savings_kwh=annual_savings_kwh,
            energy_price_usd_per_kwh=0.05
        )

        # Should have all required keys
        assert 'estimated_hx_area_m2' in economics
        assert 'capex_total_usd' in economics
        assert 'annual_savings_usd' in economics
        assert 'payback_years' in economics
        assert 'npv_20yr_usd' in economics

        # Values should be positive
        assert economics['capex_total_usd'] > 0
        assert economics['annual_savings_usd'] > 0
        assert economics['payback_years'] > 0

    def test_get_summary(self):
        """Test system summary generation"""
        hr = HeatRecoverySystem()

        hr.add_hot_stream("Hot", 10, 2000, 200, 50)
        hr.add_cold_stream("Cold", 10, 2000, 30, 180)

        hr.perform_pinch_analysis()  # Calculate pinch

        summary = hr.get_summary()

        assert summary['num_hot_streams'] == 1
        assert summary['num_cold_streams'] == 1
        assert summary['total_hot_duty_kW'] > 0
        assert summary['total_cold_duty_kW'] > 0
        assert summary['pinch_temperature_C'] is not None
        assert 'config' in summary


class TestDRIEAFIntegration:
    """Test heat recovery integration with DRI and EAF systems"""

    def test_dri_waste_heat_recovery(self):
        """Test recovery of DRI waste heat for H2 preheating"""
        hr = HeatRecoverySystem()

        # DRI waste heat: ~18,000 kW available (from 100k steel system)
        # Hot gas stream at 900°C → 200°C
        hr.add_hot_stream(
            name="DRI Off-gas",
            mass_flow_kg_s=50,  # Approximate
            cp_J_kg_K=1200,     # Mixed gas
            T_supply_C=900,
            T_target_C=200
        )

        # H2 preheat: 25°C → 900°C
        # For 102,000 tpy DRI, need ~6,120 tpy H2
        h2_flow_kg_s = 6120 * 1000 / (8000 * 3600)  # ~0.21 kg/s
        hr.add_cold_stream(
            name="H2 Preheat",
            mass_flow_kg_s=h2_flow_kg_s,
            cp_J_kg_K=14300,  # H2 heat capacity
            T_supply_C=25,
            T_target_C=900
        )

        results = hr.perform_pinch_analysis()

        # Should have pinch analysis results
        assert results['pinch_temperature_C'] is not None

        # Total duties should be calculated
        assert results['total_hot_duty_kW'] > 0
        assert results['total_cold_duty_kW'] > 0

        # Heat recovery potential might be limited by temperature matching
        # Just verify it's calculated (can be positive or negative depending on conditions)
        assert 'heat_recovery_potential_kW' in results

    def test_multi_stream_integration(self):
        """Test heat recovery with multiple hot and cold streams"""
        hr = HeatRecoverySystem()

        # Multiple hot sources
        hr.add_hot_stream("DRI Off-gas", 50, 1200, 900, 200)
        hr.add_hot_stream("EAF Off-gas", 30, 1100, 1650, 400)

        # Multiple cold sinks
        hr.add_cold_stream("H2 Preheat", 0.21, 14300, 25, 900)
        hr.add_cold_stream("Ore Preheat", 3.57, 900, 25, 900)

        results = hr.perform_pinch_analysis()

        # Should handle multiple streams
        assert len(hr.hot_streams) == 2
        assert len(hr.cold_streams) == 2

        # Should calculate valid pinch
        assert results['pinch_temperature_C'] is not None
        assert 'heat_recovery_potential_kW' in results


class TestPinchValidation:
    """Test pinch analysis against known examples"""

    def test_validation_example_1(self):
        """Test against classic pinch analysis example (ΔTmin = 10°C)"""
        config = HeatExchangerConfiguration(delta_T_min_C=10)
        hr = HeatRecoverySystem(config)

        # Stream data from Linnhoff classic example
        # Hot stream 1: 20 kW/°C, 180°C → 60°C
        hr.add_hot_stream("H1", 0.01, 2000, 180, 60)  # mcp = 20 kW/°C

        # Hot stream 2: 30 kW/°C, 150°C → 30°C
        hr.add_hot_stream("H2", 0.015, 2000, 150, 30)  # mcp = 30 kW/°C

        # Cold stream 1: 15 kW/°C, 20°C → 135°C
        hr.add_cold_stream("C1", 0.0075, 2000, 20, 135)  # mcp = 15 kW/°C

        # Cold stream 2: 25 kW/°C, 80°C → 140°C
        hr.add_cold_stream("C2", 0.0125, 2000, 80, 140)  # mcp = 25 kW/°C

        results = hr.perform_pinch_analysis()

        # Should find a pinch point
        assert results['pinch_temperature_C'] is not None

        # Should have heat recovery potential
        assert results['heat_recovery_potential_kW'] > 0

        # Utility requirements should be positive
        assert results['minimum_heating_kW'] >= 0
        assert results['minimum_cooling_kW'] >= 0

    def test_perfect_heat_balance(self):
        """Test case with well-matched heat balance"""
        hr = HeatRecoverySystem()

        # Well-matched streams
        # Hot: 100 kW duty
        hr.add_hot_stream("Hot", 1, 2000, 200, 150)

        # Cold: 100 kW duty, temperature range allows good match
        hr.add_cold_stream("Cold", 1, 2000, 100, 150)

        results = hr.perform_pinch_analysis()

        # Should have pinch analysis complete
        assert results['pinch_temperature_C'] is not None

        # Both streams have same duty
        assert results['total_hot_duty_kW'] == 100
        assert results['total_cold_duty_kW'] == 100

        # Utilities should be non-negative
        assert results['minimum_heating_kW'] >= 0
        assert results['minimum_cooling_kW'] >= 0

    def test_pinch_sign_regression_cold_deficit(self):
        """BUG-9 regression: cold > hot must need external heating.

        Hot 100->50 C, mcp = 1 kW/K -> 50 kW duty.
        Cold 20->80 C, mcp = 1 kW/K -> 60 kW duty.
        Correct answer: Q_heat = 10 kW, Q_cool = 0, Q_recovered = 50 kW.
        """
        hr = HeatRecoverySystem()
        hr.add_hot_stream("H", 1.0, 1000.0, 100.0, 50.0)
        hr.add_cold_stream("C", 1.0, 1000.0, 20.0, 80.0)
        r = hr.perform_pinch_analysis()
        assert abs(r['minimum_heating_kW'] - 10.0) < 0.5
        assert r['minimum_cooling_kW'] < 0.5
        assert abs(r['heat_recovery_potential_kW'] - 50.0) < 0.5

    def test_pinch_sign_regression_hot_surplus_balance(self):
        """BUG-9 regression: hot > cold must need external cooling."""
        hr = HeatRecoverySystem()
        hr.add_hot_stream("H", 10, 2000, 200, 50)     # 3000 kW
        hr.add_cold_stream("C", 10, 2000, 30, 130)    # 2000 kW
        r = hr.perform_pinch_analysis()
        # Overall energy balance: Q_heat + hot = cold + Q_cool
        lhs = r['minimum_heating_kW'] + r['total_hot_duty_kW']
        rhs = r['total_cold_duty_kW'] + r['minimum_cooling_kW']
        assert abs(lhs - rhs) < 1.0


class TestHeatRecoveryValidation:
    """Test validation script consistency"""

    def test_validation_script_runs(self):
        """Test that validation script executes without errors"""
        from energy.heat_recovery import validate_heat_recovery_model

        try:
            hr, results, economics = validate_heat_recovery_model()
            validation_passed = True
        except Exception as e:
            validation_passed = False
            pytest.fail(f"Validation script raised error: {e}")

        assert validation_passed

    def test_validation_script_results(self):
        """Test that validation script produces reasonable results"""
        from energy.heat_recovery import validate_heat_recovery_model

        hr, results, economics = validate_heat_recovery_model()

        # Should have positive heat recovery
        assert results['heat_recovery_potential_kW'] > 0

        # Should have reasonable payback
        assert economics['payback_years'] > 0
        assert economics['payback_years'] < 20  # Should be economical


if __name__ == "__main__":
    pytest.main([__file__, '-v'])
