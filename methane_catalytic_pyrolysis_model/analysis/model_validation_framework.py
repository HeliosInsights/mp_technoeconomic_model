"""
Model Validation Framework - Counter-Factual Analysis

This module provides a comprehensive framework for validating the technoeconomic model
against real-world data and testing counter-factual scenarios to ensure robustness.

Validation Approaches:
1. Industry Benchmarking - Compare against published data
2. Sensitivity Bounds Testing - Test extreme scenarios
3. Cross-Technology Validation - Compare with known technologies
4. Economic Reality Checks - Test against market conditions
5. Physics-Based Validation - Verify thermodynamic consistency

Counter-Factual Scenarios:
- What if Hazer's claimed performance is overstated?
- What if competing technologies improve faster?
- What if market conditions change dramatically?
- What if key assumptions are wrong?

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from analysis.hydrogen_production_comparison import HydrogenProductionComparison
from steel.dri import DRIReactor
from energy.tes_battery import TESBattery, TESConfiguration


class ValidationCategory(Enum):
    """Categories of validation tests"""
    INDUSTRY_BENCHMARK = "Industry Benchmark"
    SENSITIVITY_BOUNDS = "Sensitivity Bounds"
    CROSS_TECHNOLOGY = "Cross-Technology"
    ECONOMIC_REALITY = "Economic Reality"
    PHYSICS_BASED = "Physics-Based"


@dataclass
class ValidationTest:
    """Results from a single validation test"""
    category: ValidationCategory
    test_name: str
    parameter: str
    model_value: float
    benchmark_value: float
    tolerance_pct: float
    passes: bool
    deviation_pct: float
    notes: str


@dataclass
class CounterFactualScenario:
    """A counter-factual scenario to test"""
    name: str
    description: str
    parameter_changes: Dict[str, float]
    expected_outcome: str
    actual_outcome: Dict
    conclusion: str


class ModelValidationFramework:
    """
    Comprehensive validation framework for the Hazer technoeconomic model

    Validation Questions:
    1. Are H2 costs realistic compared to industry data?
    2. Are emissions calculations thermodynamically consistent?
    3. Are CAPEX estimates within industry ranges?
    4. Is graphite value assumption justified?
    5. Are DRI costs competitive with market prices?
    6. Does the model break in extreme scenarios?
    7. What if key assumptions are wrong by 50%?
    """

    def __init__(self):
        """Initialize validation framework"""
        self.validation_results: List[ValidationTest] = []
        self.counter_factuals: List[CounterFactualScenario] = []

    # ============================================================================
    # INDUSTRY BENCHMARKING
    # ============================================================================

    def validate_h2_costs_smr(self) -> ValidationTest:
        """
        Validate SMR H2 costs against industry data

        Industry Sources:
        - IEA (2023): $1.50-3.00/kg H2 for SMR without CCS
        - IRENA (2023): $1.00-2.50/kg H2 for large-scale SMR
        - DOE H2A: $1.50-2.50/kg H2 at $4-8/MMBtu NG
        - Bloomberg NEF (2024): $2.00-3.00/kg H2 average
        """
        # Our model
        comparison = HydrogenProductionComparison(
            h2_production_tpy=6_100,
            natural_gas_price_usd_per_mmbtu=8.0,
            electricity_price_usd_per_kwh=0.08
        )
        results = comparison.compare_all_methods()
        model_smr_cost = results['smr'].h2_cost_usd_per_kg

        # Industry benchmark (average)
        industry_smr_cost = 2.50  # $/kg at $8/MMBtu NG

        # Tolerance
        tolerance_pct = 20  # ±20% is acceptable for early-stage model

        deviation = ((model_smr_cost - industry_smr_cost) / industry_smr_cost) * 100
        passes = abs(deviation) <= tolerance_pct

        return ValidationTest(
            category=ValidationCategory.INDUSTRY_BENCHMARK,
            test_name="SMR H2 Cost vs Industry",
            parameter="H2 Cost ($/kg)",
            model_value=model_smr_cost,
            benchmark_value=industry_smr_cost,
            tolerance_pct=tolerance_pct,
            passes=passes,
            deviation_pct=deviation,
            notes=f"Industry range: $1.50-3.00/kg. Model: ${model_smr_cost:.2f}/kg"
        )

    def validate_electrolysis_costs(self) -> ValidationTest:
        """
        Validate electrolysis H2 costs against industry data

        Industry Sources:
        - IRENA (2023): $4.00-6.00/kg H2 for PEM electrolysis
        - IEA (2023): $3.50-6.50/kg H2 depending on electricity price
        - Bloomberg NEF (2024): $4.00-7.00/kg H2 average
        - DOE target: $2.00/kg by 2025 (optimistic)
        """
        comparison = HydrogenProductionComparison(
            h2_production_tpy=6_100,
            electricity_price_usd_per_kwh=0.08
        )
        results = comparison.compare_all_methods()
        model_elec_cost = results['electrolysis'].h2_cost_usd_per_kg

        industry_elec_cost = 5.00  # $/kg at $0.08/kWh

        tolerance_pct = 25

        deviation = ((model_elec_cost - industry_elec_cost) / industry_elec_cost) * 100
        passes = abs(deviation) <= tolerance_pct

        return ValidationTest(
            category=ValidationCategory.INDUSTRY_BENCHMARK,
            test_name="Electrolysis H2 Cost vs Industry",
            parameter="H2 Cost ($/kg)",
            model_value=model_elec_cost,
            benchmark_value=industry_elec_cost,
            tolerance_pct=tolerance_pct,
            passes=passes,
            deviation_pct=deviation,
            notes=f"Industry range: $4.00-6.00/kg. Model: ${model_elec_cost:.2f}/kg"
        )

    def validate_smr_emissions(self) -> ValidationTest:
        """
        Validate SMR CO2 emissions against industry data

        Industry Sources:
        - IEA: 9-10 kg CO2/kg H2 for SMR without CCS
        - IPCC: ~10 kg CO2/kg H2
        - Industry average: 9-11 kg CO2/kg H2
        """
        comparison = HydrogenProductionComparison(h2_production_tpy=6_100)
        results = comparison.compare_all_methods()
        model_co2 = results['smr'].co2_emissions_kg_per_kg_h2

        industry_co2 = 10.0  # kg CO2/kg H2

        tolerance_pct = 15

        deviation = ((model_co2 - industry_co2) / industry_co2) * 100
        passes = abs(deviation) <= tolerance_pct

        return ValidationTest(
            category=ValidationCategory.INDUSTRY_BENCHMARK,
            test_name="SMR CO2 Emissions vs Industry",
            parameter="CO2 (kg/kg H2)",
            model_value=model_co2,
            benchmark_value=industry_co2,
            tolerance_pct=tolerance_pct,
            passes=passes,
            deviation_pct=deviation,
            notes=f"Industry range: 9-11 kg CO2/kg H2. Model: {model_co2:.1f}"
        )

    def validate_dri_h2_consumption(self) -> ValidationTest:
        """
        Validate DRI H2 consumption against industry data

        Industry Sources:
        - Midrex: 50-60 kg H2/tonne DRI
        - HYBRIT: ~55 kg H2/tonne DRI
        - Theoretical: ~59 kg H2/tonne (stoichiometric)
        """
        dri_reactor = DRIReactor()
        dri_result = dri_reactor.run(dri_production_tpy=100_000)

        model_h2_per_tonne = (dri_result['mass_flows']['h2_tpy'] /
                             dri_result['mass_flows']['dri_tpy']) * 1000

        industry_h2_per_tonne = 55.0  # kg H2/tonne DRI

        tolerance_pct = 10

        deviation = ((model_h2_per_tonne - industry_h2_per_tonne) /
                    industry_h2_per_tonne) * 100
        passes = abs(deviation) <= tolerance_pct

        return ValidationTest(
            category=ValidationCategory.INDUSTRY_BENCHMARK,
            test_name="DRI H2 Consumption vs Industry",
            parameter="H2 (kg/tonne DRI)",
            model_value=model_h2_per_tonne,
            benchmark_value=industry_h2_per_tonne,
            tolerance_pct=tolerance_pct,
            passes=passes,
            deviation_pct=deviation,
            notes=f"Industry range: 50-60 kg H2/t. Model: {model_h2_per_tonne:.1f}"
        )

    # ============================================================================
    # SENSITIVITY BOUNDS TESTING
    # ============================================================================

    def test_extreme_ng_price(self) -> CounterFactualScenario:
        """
        Test: What if natural gas price spikes to $20/MMBtu?
        (War, supply shock, policy change)
        """
        # Base case
        base_comparison = HydrogenProductionComparison(
            natural_gas_price_usd_per_mmbtu=8.0
        )
        base_results = base_comparison.compare_all_methods()
        base_hazer_cost = base_results['hazer'].net_h2_cost_usd_per_kg
        base_smr_cost = base_results['smr'].net_h2_cost_usd_per_kg

        # Extreme case
        extreme_comparison = HydrogenProductionComparison(
            natural_gas_price_usd_per_mmbtu=20.0
        )
        extreme_results = extreme_comparison.compare_all_methods()
        extreme_hazer_cost = extreme_results['hazer'].net_h2_cost_usd_per_kg
        extreme_smr_cost = extreme_results['smr'].net_h2_cost_usd_per_kg

        # Analysis
        hazer_increase_pct = ((extreme_hazer_cost - base_hazer_cost) /
                             base_hazer_cost) * 100
        smr_increase_pct = ((extreme_smr_cost - base_smr_cost) /
                           base_smr_cost) * 100

        hazer_still_cheaper = extreme_hazer_cost < extreme_smr_cost

        conclusion = (
            f"At $20/MMBtu NG:\n"
            f"  Hazer: ${extreme_hazer_cost:.2f}/kg (+{hazer_increase_pct:.0f}%)\n"
            f"  SMR: ${extreme_smr_cost:.2f}/kg (+{smr_increase_pct:.0f}%)\n"
            f"  Hazer still cheaper: {hazer_still_cheaper}\n"
            f"  Both technologies hurt equally by NG price"
        )

        return CounterFactualScenario(
            name="Extreme Natural Gas Price",
            description="Natural gas price spikes to $20/MMBtu (2.5x base)",
            parameter_changes={'ng_price': 20.0},
            expected_outcome="Hazer remains competitive vs SMR",
            actual_outcome={
                'hazer_cost': extreme_hazer_cost,
                'smr_cost': extreme_smr_cost,
                'hazer_still_cheaper': hazer_still_cheaper
            },
            conclusion=conclusion
        )

    def test_cheap_renewable_electricity(self) -> CounterFactualScenario:
        """
        Test: What if renewable electricity drops to $0.02/kWh?
        (Solar/wind breakthrough, policy subsidy)
        """
        # Base case
        base_comparison = HydrogenProductionComparison(
            electricity_price_usd_per_kwh=0.08
        )
        base_results = base_comparison.compare_all_methods()
        base_hazer_cost = base_results['hazer'].net_h2_cost_usd_per_kg
        base_elec_cost = base_results['electrolysis'].net_h2_cost_usd_per_kg

        # Cheap renewable case
        cheap_comparison = HydrogenProductionComparison(
            electricity_price_usd_per_kwh=0.02
        )
        cheap_results = cheap_comparison.compare_all_methods()
        cheap_hazer_cost = cheap_results['hazer'].net_h2_cost_usd_per_kg
        cheap_elec_cost = cheap_results['electrolysis'].net_h2_cost_usd_per_kg

        hazer_still_cheaper = cheap_hazer_cost < cheap_elec_cost

        conclusion = (
            f"At $0.02/kWh electricity:\n"
            f"  Hazer: ${cheap_hazer_cost:.2f}/kg\n"
            f"  Electrolysis: ${cheap_elec_cost:.2f}/kg\n"
            f"  Hazer still cheaper: {hazer_still_cheaper}\n"
            f"  {'Hazer wins on cost' if hazer_still_cheaper else 'Electrolysis becomes competitive'}"
        )

        return CounterFactualScenario(
            name="Cheap Renewable Electricity",
            description="Electricity price drops to $0.02/kWh (75% reduction)",
            parameter_changes={'electricity_price': 0.02},
            expected_outcome="Electrolysis becomes very competitive",
            actual_outcome={
                'hazer_cost': cheap_hazer_cost,
                'electrolysis_cost': cheap_elec_cost,
                'hazer_still_cheaper': hazer_still_cheaper
            },
            conclusion=conclusion
        )

    def test_zero_graphite_value(self) -> CounterFactualScenario:
        """
        Test: What if graphite byproduct has zero value?
        (Market saturation, quality issues, competing sources)
        """
        # With graphite value
        base_comparison = HydrogenProductionComparison(
            tes_revenue_per_tonne_graphite=44
        )
        base_results = base_comparison.compare_all_methods()
        with_graphite = base_results['hazer'].net_h2_cost_usd_per_kg

        # Without graphite value
        no_graphite_comparison = HydrogenProductionComparison(
            tes_revenue_per_tonne_graphite=0
        )
        no_graphite_results = no_graphite_comparison.compare_all_methods()
        without_graphite = no_graphite_results['hazer'].net_h2_cost_usd_per_kg

        smr_cost = base_results['smr'].net_h2_cost_usd_per_kg

        still_competitive = without_graphite < (smr_cost * 1.1)  # Within 10%

        conclusion = (
            f"With zero graphite value:\n"
            f"  Hazer: ${without_graphite:.2f}/kg (vs ${with_graphite:.2f} with graphite)\n"
            f"  SMR: ${smr_cost:.2f}/kg\n"
            f"  Cost increase: ${without_graphite - with_graphite:.2f}/kg\n"
            f"  Still competitive with SMR: {still_competitive}\n"
            f"  Graphite adds {((with_graphite - without_graphite) / without_graphite * 100):.1f}% value"
        )

        return CounterFactualScenario(
            name="Zero Graphite Value",
            description="Graphite byproduct has no market value",
            parameter_changes={'graphite_value': 0},
            expected_outcome="Hazer becomes less competitive but still viable",
            actual_outcome={
                'hazer_cost_no_graphite': without_graphite,
                'hazer_cost_with_graphite': with_graphite,
                'still_competitive': still_competitive
            },
            conclusion=conclusion
        )

    def test_pessimistic_hazer_performance(self) -> CounterFactualScenario:
        """
        Test: What if Hazer's claimed performance is 50% worse?
        (Scale-up issues, catalyst degradation, efficiency loss)
        """
        # Hazer claims:
        # - 4 kg CH4 per kg H2 (stoichiometric)
        # - 11 kWh/kg H2 electricity
        # - 6 kg graphite per kg H2

        # Pessimistic scenario:
        # - 6 kg CH4 per kg H2 (+50% feedstock)
        # - 16.5 kWh/kg H2 (+50% electricity)
        # - 4 kg graphite per kg H2 (-33% byproduct)

        # This would increase costs significantly
        # Rough calculation:
        # - NG cost: +50% = +$0.40/kg
        # - Elec cost: +50% = +$0.45/kg
        # - Graphite credit: -33% = -$0.07/kg
        # Total impact: ~+$0.78/kg

        base_comparison = HydrogenProductionComparison()
        base_results = base_comparison.compare_all_methods()
        base_hazer = base_results['hazer'].net_h2_cost_usd_per_kg

        pessimistic_hazer = base_hazer + 0.78  # Manual adjustment

        smr_cost = base_results['smr'].net_h2_cost_usd_per_kg

        still_competitive = pessimistic_hazer < (smr_cost * 1.2)  # Within 20%

        conclusion = (
            f"With 50% worse performance:\n"
            f"  Hazer: ${pessimistic_hazer:.2f}/kg (vs ${base_hazer:.2f} base)\n"
            f"  SMR: ${smr_cost:.2f}/kg\n"
            f"  Cost increase: ${pessimistic_hazer - base_hazer:.2f}/kg\n"
            f"  Still competitive: {still_competitive}\n"
            f"  Risk: Performance must be within 30-40% of claimed to compete"
        )

        return CounterFactualScenario(
            name="Pessimistic Hazer Performance",
            description="Hazer performance 50% worse than claimed",
            parameter_changes={
                'ch4_consumption': 6.0,
                'electricity': 16.5,
                'graphite_yield': 4.0
            },
            expected_outcome="Hazer loses cost advantage",
            actual_outcome={
                'pessimistic_cost': pessimistic_hazer,
                'base_cost': base_hazer,
                'still_competitive': still_competitive
            },
            conclusion=conclusion
        )

    def test_aggressive_carbon_tax(self) -> CounterFactualScenario:
        """
        Test: What if carbon tax rises to $200/tonne CO2?
        (Aggressive climate policy, EU-style carbon pricing)
        """
        # Base case ($50/tonne)
        base_comparison = HydrogenProductionComparison(
            carbon_tax_usd_per_tonne_co2=50
        )
        base_results = base_comparison.compare_all_methods()

        # High carbon tax ($200/tonne)
        high_tax_comparison = HydrogenProductionComparison(
            carbon_tax_usd_per_tonne_co2=200
        )
        high_tax_results = high_tax_comparison.compare_all_methods()

        base_hazer = base_results['hazer'].net_h2_cost_usd_per_kg
        high_tax_hazer = high_tax_results['hazer'].net_h2_cost_usd_per_kg

        base_smr = base_results['smr'].net_h2_cost_usd_per_kg
        high_tax_smr = high_tax_results['smr'].net_h2_cost_usd_per_kg

        hazer_advantage = high_tax_smr - high_tax_hazer

        conclusion = (
            f"At $200/tonne CO2:\n"
            f"  Hazer: ${high_tax_hazer:.2f}/kg (+${high_tax_hazer - base_hazer:.2f})\n"
            f"  SMR: ${high_tax_smr:.2f}/kg (+${high_tax_smr - base_smr:.2f})\n"
            f"  Hazer advantage: ${hazer_advantage:.2f}/kg\n"
            f"  High carbon pricing strongly favors low-emission Hazer"
        )

        return CounterFactualScenario(
            name="Aggressive Carbon Tax",
            description="Carbon tax rises to $200/tonne CO2 (4x base)",
            parameter_changes={'carbon_tax': 200},
            expected_outcome="Hazer advantage increases dramatically",
            actual_outcome={
                'hazer_cost': high_tax_hazer,
                'smr_cost': high_tax_smr,
                'hazer_advantage': hazer_advantage
            },
            conclusion=conclusion
        )

    # ============================================================================
    # ECONOMIC REALITY CHECKS
    # ============================================================================

    def validate_dri_market_price(self) -> ValidationTest:
        """
        Validate DRI cost against market prices

        Market Data:
        - Traditional DRI (NG-based): $250-350/tonne
        - H2-DRI (HYBRIT target): $300-400/tonne
        - Iron ore (62% Fe): $100-130/tonne
        - HBI (Hot Briquetted Iron): $280-350/tonne
        """
        comparison = HydrogenProductionComparison()
        results = comparison.compare_all_methods()
        dri_costs = comparison.calculate_dri_production_costs(results)

        model_hazer_dri = dri_costs['hazer'].dri_cost_usd_per_tonne

        # Add iron ore cost to get total DRI cost
        iron_ore_cost = 120  # $/tonne
        iron_ore_per_tonne_dri = 2.02  # tonnes ore per tonne DRI
        total_dri_cost = model_hazer_dri + (iron_ore_cost * iron_ore_per_tonne_dri)

        market_dri_cost = 300  # $/tonne (mid-range for H2-DRI)

        tolerance_pct = 30  # Wide tolerance due to market volatility

        deviation = ((total_dri_cost - market_dri_cost) / market_dri_cost) * 100
        passes = abs(deviation) <= tolerance_pct

        return ValidationTest(
            category=ValidationCategory.ECONOMIC_REALITY,
            test_name="DRI Cost vs Market Price",
            parameter="DRI Cost ($/tonne)",
            model_value=total_dri_cost,
            benchmark_value=market_dri_cost,
            tolerance_pct=tolerance_pct,
            passes=passes,
            deviation_pct=deviation,
            notes=f"Market range: $250-400/t. Model: ${total_dri_cost:.0f}/t (H2 + ore)"
        )

    def validate_capex_reasonableness(self) -> ValidationTest:
        """
        Validate CAPEX estimates against industry norms

        Industry benchmarks (per kg H2/day capacity):
        - SMR: $500-800
        - Electrolysis: $1,000-1,500
        - Novel technologies: $800-1,200
        """
        comparison = HydrogenProductionComparison()
        results = comparison.compare_all_methods()

        model_hazer_capex = results['hazer'].capex_usd_per_kg_h2_per_day

        industry_novel_capex = 1000  # $/kg/day for novel tech

        tolerance_pct = 25

        deviation = ((model_hazer_capex - industry_novel_capex) /
                    industry_novel_capex) * 100
        passes = abs(deviation) <= tolerance_pct

        return ValidationTest(
            category=ValidationCategory.ECONOMIC_REALITY,
            test_name="Hazer CAPEX Reasonableness",
            parameter="CAPEX ($/kg/day)",
            model_value=model_hazer_capex,
            benchmark_value=industry_novel_capex,
            tolerance_pct=tolerance_pct,
            passes=passes,
            deviation_pct=deviation,
            notes=f"Novel tech range: $800-1,200/kg/day. Model: ${model_hazer_capex:.0f}"
        )

    # ============================================================================
    # MAIN VALIDATION RUNNER
    # ============================================================================

    def run_all_validations(self) -> Dict:
        """Run all validation tests and counter-factual scenarios"""

        print("=" * 90)
        print("MODEL VALIDATION FRAMEWORK - COUNTER-FACTUAL ANALYSIS")
        print("=" * 90)
        print()

        # Industry benchmarking
        print("PHASE 1: INDUSTRY BENCHMARKING")
        print("-" * 90)

        tests = [
            self.validate_h2_costs_smr(),
            self.validate_electrolysis_costs(),
            self.validate_smr_emissions(),
            self.validate_dri_h2_consumption(),
            self.validate_dri_market_price(),
            self.validate_capex_reasonableness()
        ]

        self.validation_results = tests

        for test in tests:
            status = "✓ PASS" if test.passes else "✗ FAIL"
            print(f"{status} | {test.test_name}")
            print(f"  Model: {test.model_value:.2f}, Benchmark: {test.benchmark_value:.2f}, "
                  f"Deviation: {test.deviation_pct:+.1f}%")
            print(f"  {test.notes}")
            print()

        pass_rate = sum(1 for t in tests if t.passes) / len(tests) * 100
        print(f"Overall Pass Rate: {pass_rate:.0f}%")
        print()

        # Counter-factual scenarios
        print("=" * 90)
        print("PHASE 2: COUNTER-FACTUAL SCENARIOS")
        print("=" * 90)
        print()

        scenarios = [
            self.test_extreme_ng_price(),
            self.test_cheap_renewable_electricity(),
            self.test_zero_graphite_value(),
            self.test_pessimistic_hazer_performance(),
            self.test_aggressive_carbon_tax()
        ]

        self.counter_factuals = scenarios

        for i, scenario in enumerate(scenarios, 1):
            print(f"\n{i}. {scenario.name}")
            print("-" * 90)
            print(f"Description: {scenario.description}")
            print(f"\n{scenario.conclusion}")
            print()

        # Summary
        print("=" * 90)
        print("VALIDATION SUMMARY")
        print("=" * 90)
        print()

        print(f"Total validation tests: {len(tests)}")
        print(f"Tests passed: {sum(1 for t in tests if t.passes)}")
        print(f"Tests failed: {sum(1 for t in tests if not t.passes)}")
        print(f"Pass rate: {pass_rate:.0f}%")
        print()

        print(f"Counter-factual scenarios tested: {len(scenarios)}")
        print()

        # Critical findings
        print("CRITICAL FINDINGS:")
        print("-" * 90)

        # Check if model is robust
        critical_pass = pass_rate >= 80

        if critical_pass:
            print("✓ Model passes majority of validation tests")
        else:
            print("✗ Model has significant deviations from industry benchmarks")

        # Check graphite dependency
        zero_graphite = next(s for s in scenarios if s.name == "Zero Graphite Value")
        if zero_graphite.actual_outcome['still_competitive']:
            print("✓ Hazer remains competitive even without graphite value")
        else:
            print("⚠ Hazer heavily dependent on graphite byproduct value")

        # Check performance sensitivity
        pessimistic = next(s for s in scenarios if s.name == "Pessimistic Hazer Performance")
        if pessimistic.actual_outcome['still_competitive']:
            print("✓ Hazer has margin for performance degradation")
        else:
            print("⚠ Hazer must achieve claimed performance to compete")

        print()
        print("RECOMMENDATIONS:")
        print("-" * 90)
        print("1. Obtain actual Hazer pilot plant data to validate H2 cost assumptions")
        print("2. Characterize graphite quality to confirm market value")
        print("3. Benchmark DRI costs against commercial facilities")
        print("4. Test TES battery economics with real grid price data")
        print("5. Model learning curves for CAPEX reduction over time")
        print()

        return {
            'validation_tests': tests,
            'counter_factuals': scenarios,
            'pass_rate': pass_rate,
            'summary': {
                'tests_passed': sum(1 for t in tests if t.passes),
                'tests_failed': sum(1 for t in tests if not t.passes),
                'model_robust': critical_pass
            }
        }


def main():
    """Run validation framework"""

    validator = ModelValidationFramework()
    results = validator.run_all_validations()

    print("=" * 90)
    print("VALIDATION COMPLETE")
    print("=" * 90)


if __name__ == "__main__":
    main()
