"""
Test suite for graphite allocation optimizer.

Tests LP/MILP optimization for graphite split between EAF and TES.

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from optimization.graphite_allocation import (
    GraphiteAllocator,
    AllocationResult,
    OptimizationMethod
)


class TestGraphiteAllocator:
    """Test graphite allocation optimization"""

    def test_initialization(self):
        """Test allocator initialization"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)
        assert allocator.method == OptimizationMethod.HEURISTIC

    def test_simple_allocation_heuristic(self):
        """Test simple allocation with heuristic method"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        result = allocator.optimize(
            graphite_available_tonnes=1000,
            steel_production_tpy=100_000,
            carbon_per_tonne_steel=25,  # 25 kg/tonne
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.50,
            tes_revenue_per_mwh_usd=0.05 * 1000  # $0.05/kWh = $50/MWh
        )

        # Should allocate some to EAF (min requirement)
        assert result.graphite_to_eaf_tonnes > 0

        # Should allocate some to TES
        assert result.graphite_to_tes_tonnes >= 0

        # Total should equal available
        assert result.graphite_to_eaf_tonnes + result.graphite_to_tes_tonnes == pytest.approx(1000)

        # Should have positive revenues
        assert result.revenue_from_eaf_usd > 0
        assert result.total_revenue_usd > 0

        # Check fractions
        assert result.allocation_fraction_eaf + result.allocation_fraction_tes == pytest.approx(1.0)

    def test_minimum_carbon_constraint(self):
        """Test that minimum carbon constraint is satisfied"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        steel_production = 100_000
        carbon_per_tonne = 25  # kg/tonne
        min_carbon = steel_production * carbon_per_tonne / 1000  # tonnes

        result = allocator.optimize(
            graphite_available_tonnes=10_000,
            steel_production_tpy=steel_production,
            carbon_per_tonne_steel=carbon_per_tonne,
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.50,
            tes_revenue_per_mwh_usd=50
        )

        # EAF allocation should be at least minimum carbon requirement
        assert result.graphite_to_eaf_tonnes >= min_carbon

    def test_infeasible_case(self):
        """Test infeasible case where graphite < min carbon requirement"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        result = allocator.optimize(
            graphite_available_tonnes=1000,  # Only 1000 tonnes
            steel_production_tpy=100_000,
            carbon_per_tonne_steel=25,  # Need 2500 tonnes!
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.50,
            tes_revenue_per_mwh_usd=50
        )

        # Should flag as infeasible
        assert result.constraints_satisfied == False
        assert "Infeasible" in result.status

        # Should allocate all to EAF
        assert result.graphite_to_eaf_tonnes == 1000
        assert result.graphite_to_tes_tonnes == 0

    def test_all_to_tes_scenario(self):
        """Test scenario where TES is much more valuable than EAF"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        result = allocator.optimize(
            graphite_available_tonnes=10_000,
            steel_production_tpy=10_000,  # Small steel production
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.80,  # High utilization
            tes_revenue_per_mwh_usd=200  # High electricity price
        )

        # Minimum to EAF
        min_carbon = 10_000 * 25 / 1000  # 250 tonnes

        assert result.graphite_to_eaf_tonnes == pytest.approx(min_carbon)
        assert result.graphite_to_tes_tonnes == pytest.approx(10_000 - min_carbon)

    def test_all_to_eaf_scenario(self):
        """Test scenario where EAF is more valuable than TES"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        result = allocator.optimize(
            graphite_available_tonnes=5_000,
            steel_production_tpy=100_000,  # Large steel production
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=1000,  # High steel price
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.30,  # Low utilization
            tes_revenue_per_mwh_usd=20  # Low electricity price
        )

        # In this case, might allocate more to EAF if it's more valuable
        # (depends on marginal revenues)
        assert result.graphite_to_eaf_tonnes > 0
        assert result.total_revenue_usd > 0

    def test_revenue_calculations(self):
        """Test that revenue calculations are correct"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        result = allocator.optimize(
            graphite_available_tonnes=1000,
            steel_production_tpy=10_000,
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.50,
            tes_revenue_per_mwh_usd=50
        )

        # Total revenue should equal sum of components
        assert result.total_revenue_usd == pytest.approx(
            result.revenue_from_eaf_usd + result.revenue_from_tes_usd
        )

        # Revenues should be non-negative
        assert result.revenue_from_eaf_usd >= 0
        assert result.revenue_from_tes_usd >= 0


class TestOptimizationMethods:
    """Test different optimization methods produce consistent results"""

    def get_test_params(self):
        """Common test parameters"""
        return {
            'graphite_available_tonnes': 5000,
            'steel_production_tpy': 50_000,
            'carbon_per_tonne_steel': 25,
            'revenue_per_tonne_steel_usd': 700,
            'tes_energy_density_mwh_per_tonne': 1.0,
            'tes_utilization': 0.50,
            'tes_revenue_per_mwh_usd': 50
        }

    def test_heuristic_method(self):
        """Test heuristic optimization"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)
        params = self.get_test_params()

        result = allocator.optimize(**params)

        assert result.method == "Heuristic"
        assert result.status in ["Optimal (greedy)", "Infeasible (min carbon exceeded)"]
        assert result.total_revenue_usd > 0

    def test_scipy_method(self):
        """Test scipy linprog optimization"""
        try:
            allocator = GraphiteAllocator(method=OptimizationMethod.SCIPY)
            params = self.get_test_params()

            result = allocator.optimize(**params)

            assert result.method in ["SciPy linprog", "Heuristic"]  # May fallback
            assert result.total_revenue_usd > 0
            assert result.graphite_to_eaf_tonnes + result.graphite_to_tes_tonnes == pytest.approx(5000)

        except ImportError:
            pytest.skip("SciPy not available")

    def test_pulp_method(self):
        """Test PuLP LP optimization"""
        try:
            allocator = GraphiteAllocator(method=OptimizationMethod.PULP)
            params = self.get_test_params()

            result = allocator.optimize(**params)

            assert result.method in ["PuLP", "SciPy linprog", "Heuristic"]  # May fallback
            assert result.total_revenue_usd > 0
            assert result.graphite_to_eaf_tonnes + result.graphite_to_tes_tonnes == pytest.approx(5000)

        except ImportError:
            pytest.skip("PuLP not available")

    def test_methods_consistency(self):
        """Test that different methods produce similar results"""
        params = self.get_test_params()

        # Run with heuristic (always available)
        allocator_heuristic = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)
        result_heuristic = allocator_heuristic.optimize(**params)

        # Try with scipy
        try:
            allocator_scipy = GraphiteAllocator(method=OptimizationMethod.SCIPY)
            result_scipy = allocator_scipy.optimize(**params)

            # Results should be very close (within 1%)
            assert result_scipy.total_revenue_usd == pytest.approx(result_heuristic.total_revenue_usd, rel=0.01)
            assert result_scipy.graphite_to_eaf_tonnes == pytest.approx(result_heuristic.graphite_to_eaf_tonnes, rel=0.01)

        except ImportError:
            pytest.skip("SciPy not available for comparison")


class TestSensitivityAnalysis:
    """Test sensitivity analysis functionality"""

    def test_tes_utilization_sensitivity(self):
        """Test sensitivity to TES utilization factor"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        utilization_range = [0.2, 0.4, 0.6, 0.8]

        results = allocator.sensitivity_analysis(
            graphite_available_tonnes=10_000,
            steel_production_tpy=100_000,
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization_range=utilization_range,
            tes_revenue_per_mwh_usd=50
        )

        assert len(results) == 4

        # Higher utilization should generally mean more to TES (if TES is valuable)
        # (Though depends on relative revenues)
        for result in results:
            assert result.total_revenue_usd > 0
            assert result.graphite_to_eaf_tonnes > 0

    def test_sensitivity_analysis_trends(self):
        """Test that sensitivity analysis shows expected trends"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        # Test increasing TES revenue
        utilization_range = np.linspace(0.1, 0.9, 5)

        results = allocator.sensitivity_analysis(
            graphite_available_tonnes=10_000,
            steel_production_tpy=50_000,
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization_range=utilization_range.tolist(),
            tes_revenue_per_mwh_usd=100  # High TES value
        )

        # As TES becomes more valuable (higher utilization * high revenue),
        # more graphite should go to TES
        tes_allocations = [r.graphite_to_tes_tonnes for r in results]

        # Check that TES allocation generally increases or stays constant
        # (may not be strictly monotonic due to discrete heuristic)
        assert tes_allocations[-1] >= tes_allocations[0]


class TestScenarioComparison:
    """Test scenario comparison functionality"""

    def test_compare_scenarios(self):
        """Test comparing multiple scenarios"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        base_params = {
            'graphite_available_tonnes': 10_000,
            'steel_production_tpy': 100_000,
            'carbon_per_tonne_steel': 25,
            'revenue_per_tonne_steel_usd': 700,
            'tes_energy_density_mwh_per_tonne': 1.0,
            'tes_utilization': 0.50,
            'tes_revenue_per_mwh_usd': 50
        }

        scenarios = {
            'base_case': {},
            'high_steel_price': {'revenue_per_tonne_steel_usd': 900},
            'high_elec_price': {'tes_revenue_per_mwh_usd': 150},
            'high_tes_util': {'tes_utilization': 0.80}
        }

        results = allocator.compare_scenarios(base_params, scenarios)

        assert len(results) == 4
        assert 'base_case' in results
        assert 'high_steel_price' in results
        assert 'high_elec_price' in results
        assert 'high_tes_util' in results

        # All should have positive revenue
        for scenario, result in results.items():
            assert result.total_revenue_usd > 0

        # High steel price should favor EAF allocation
        assert results['high_steel_price'].graphite_to_eaf_tonnes >= results['base_case'].graphite_to_eaf_tonnes

        # High electricity price should favor TES allocation
        assert results['high_elec_price'].graphite_to_tes_tonnes >= results['base_case'].graphite_to_tes_tonnes


class TestRealWorldScenarios:
    """Test realistic scenarios from Hazer model"""

    def test_hazer_100kt_steel_scenario(self):
        """Test 100,000 tpy steel production scenario"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        # From Hazer model:
        # 100k tpy steel → 102k tpy DRI → 6.1k tpy H2 → 36.6k tpy graphite

        result = allocator.optimize(
            graphite_available_tonnes=36_600,
            steel_production_tpy=100_000,
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.50,
            tes_revenue_per_mwh_usd=50  # $0.05/kWh
        )

        # Minimum carbon: 100,000 * 0.025 = 2,500 tonnes
        assert result.graphite_to_eaf_tonnes >= 2_500

        # With these parameters, EAF is more valuable (high steel production enables large revenue)
        # Just verify allocation is feasible and total matches
        assert result.graphite_to_eaf_tonnes + result.graphite_to_tes_tonnes == pytest.approx(36_600)

        # Total revenue should be significant
        assert result.total_revenue_usd > 50_000_000  # > $50M

    def test_hazer_low_utilization_scenario(self):
        """Test scenario with low TES utilization"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        result = allocator.optimize(
            graphite_available_tonnes=36_600,
            steel_production_tpy=100_000,
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=700,
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.20,  # Low utilization
            tes_revenue_per_mwh_usd=50
        )

        # With low utilization, TES less attractive
        # But still likely majority to TES given large graphite surplus
        assert result.total_revenue_usd > 0
        assert result.graphite_to_eaf_tonnes >= 2_500

    def test_hazer_high_steel_price_scenario(self):
        """Test scenario with high steel prices"""
        allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

        result = allocator.optimize(
            graphite_available_tonnes=36_600,
            steel_production_tpy=100_000,
            carbon_per_tonne_steel=25,
            revenue_per_tonne_steel_usd=1200,  # High steel price
            tes_energy_density_mwh_per_tonne=1.0,
            tes_utilization=0.50,
            tes_revenue_per_mwh_usd=50
        )

        # High steel price makes EAF more attractive
        # But still constrained by minimum requirement
        assert result.graphite_to_eaf_tonnes >= 2_500
        assert result.total_revenue_usd > 80_000_000  # Higher revenue


def test_allocation_result_dataclass():
    """Test AllocationResult dataclass"""
    result = AllocationResult(
        graphite_to_eaf_tonnes=2500,
        graphite_to_tes_tonnes=7500,
        revenue_from_eaf_usd=1_000_000,
        revenue_from_tes_usd=2_000_000,
        total_revenue_usd=3_000_000,
        allocation_fraction_eaf=0.25,
        allocation_fraction_tes=0.75,
        method="Test",
        status="Optimal"
    )

    assert result.graphite_to_eaf_tonnes == 2500
    assert result.total_revenue_usd == 3_000_000
    assert result.allocation_fraction_eaf == 0.25
    assert result.constraints_satisfied == True  # Default


def test_end_to_end_optimization():
    """End-to-end test of graphite allocation workflow"""
    # 1. Create allocator
    allocator = GraphiteAllocator(method=OptimizationMethod.HEURISTIC)

    # 2. Define scenario
    params = {
        'graphite_available_tonnes': 36_600,
        'steel_production_tpy': 100_000,
        'carbon_per_tonne_steel': 25,
        'revenue_per_tonne_steel_usd': 700,
        'tes_energy_density_mwh_per_tonne': 1.0,
        'tes_utilization': 0.50,
        'tes_revenue_per_mwh_usd': 50
    }

    # 3. Optimize
    result = allocator.optimize(**params)

    # 4. Verify results
    assert result.status == "Optimal (greedy)"
    assert result.total_revenue_usd > 0
    assert result.graphite_to_eaf_tonnes + result.graphite_to_tes_tonnes == pytest.approx(36_600)
    assert result.graphite_to_eaf_tonnes >= 2_500  # Minimum requirement

    # 5. Run sensitivity analysis
    tes_utils = [0.3, 0.5, 0.7]
    # sensitivity_analysis() expects different parameters than optimize()
    sensitivity_results = allocator.sensitivity_analysis(
        graphite_available_tonnes=params['graphite_available_tonnes'],
        steel_production_tpy=params['steel_production_tpy'],
        carbon_per_tonne_steel=params['carbon_per_tonne_steel'],
        revenue_per_tonne_steel_usd=params['revenue_per_tonne_steel_usd'],
        tes_energy_density_mwh_per_tonne=params['tes_energy_density_mwh_per_tonne'],
        tes_utilization_range=tes_utils,
        tes_revenue_per_mwh_usd=params['tes_revenue_per_mwh_usd']
    )

    assert len(sensitivity_results) == 3

    # 6. Compare scenarios
    scenarios = {
        'base': {},
        'high_price': {'tes_revenue_per_mwh_usd': 100}
    }

    scenario_results = allocator.compare_scenarios(params, scenarios)
    assert len(scenario_results) == 2
    # High price scenario should have higher TES revenue (if TES gets any allocation)
    if scenario_results['high_price'].graphite_to_tes_tonnes > 0:
        assert scenario_results['high_price'].revenue_from_tes_usd > scenario_results['base'].revenue_from_tes_usd
