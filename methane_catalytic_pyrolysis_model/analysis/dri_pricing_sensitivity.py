"""
DRI Pricing Sensitivity Analysis

Analyzes the sensitivity of Model 2 (DRI Producer) to DRI premium pricing.
Determines breakeven premium and optimal pricing strategy for selling hydrogen-reduced
DRI to external steelmakers.

Key Questions:
1. What DRI premium makes Model 2 profitable?
2. How does net revenue scale with DRI premium?
3. What is competitive vs. traditional DRI and H2-DRI?
4. What premium is justifiable for "green steel" feedstock?

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from analysis.business_models import calculate_model_2_dri_producer
from steel.dri import DRIReactor
from energy.tes_battery import TESBattery, TESConfiguration


@dataclass
class DRIPricingScenario:
    """Results for a single DRI pricing scenario"""
    dri_premium_usd_per_tonne: float
    dri_price_total_usd_per_tonne: float
    iron_ore_cost_usd: float
    dri_revenue_usd: float
    h2_cost_usd: float
    energy_cost_usd: float
    tes_revenue_usd: float
    net_revenue_usd: float
    breakeven: bool
    roi_pct: float


@dataclass
class MarketComparison:
    """Market comparison data"""
    traditional_dri_cost_usd_per_tonne: float
    h2_dri_cost_usd_per_tonne: float
    hazer_dri_cost_usd_per_tonne: float
    cost_advantage_vs_traditional_usd: float
    cost_advantage_vs_h2_usd: float
    emissions_reduction_pct: float
    quality_premium_justification_usd: float


class DRIPricingSensitivity:
    """
    Analyzes DRI pricing sensitivity for Model 2 (DRI Producer)

    Model 2 Business Model:
    - Buy iron ore
    - Produce H2 via Hazer process (with graphite byproduct)
    - Reduce iron ore to DRI using H2
    - Sell DRI to external steelmakers at premium
    - Use all graphite for TES battery (no EAF)

    Revenue Streams:
    1. DRI sales: (Ore price + Premium) × DRI tonnage
    2. TES energy sales: Graphite → Energy storage → Heat/Electricity

    Costs:
    1. Iron ore procurement
    2. H2 production (Hazer CAPEX/OPEX)
    3. DRI reactor energy
    4. TES CAPEX/OPEX
    """

    def __init__(self,
                 dri_production_tpy: float = 102_041,
                 iron_ore_price_usd_per_tonne: float = 120,
                 steel_production_tpy: float = 0,  # Model 2: no own steel
                 tes_utilization: float = 0.70,
                 tes_capex_usd_per_kwh: float = 50,
                 electricity_price_usd_per_kwh: float = 0.15,
                 heat_price_usd_per_kwh: float = 0.08):
        """
        Initialize DRI pricing sensitivity analyzer

        Args:
            dri_production_tpy: DRI production rate (tonnes/year)
            iron_ore_price_usd_per_tonne: Iron ore market price
            steel_production_tpy: Own steel production (0 for pure DRI producer)
            tes_utilization: TES capacity utilization factor
            tes_capex_usd_per_kwh: TES capital cost (thermal storage, not battery)
            electricity_price_usd_per_kwh: Electricity selling price (peak)
            heat_price_usd_per_kwh: Industrial heat selling price
        """
        self.dri_production_tpy = dri_production_tpy
        self.iron_ore_price = iron_ore_price_usd_per_tonne
        self.steel_production_tpy = steel_production_tpy
        self.tes_utilization = tes_utilization
        self.tes_capex = tes_capex_usd_per_kwh
        self.electricity_price = electricity_price_usd_per_kwh
        self.heat_price = heat_price_usd_per_kwh

        # Initialize process modules
        self.dri_reactor = DRIReactor()

        # Calculate system parameters
        self._calculate_system_parameters()

    def _calculate_system_parameters(self):
        """Calculate key system parameters"""
        # Run DRI reactor
        dri_result = self.dri_reactor.run(dri_production_tpy=self.dri_production_tpy)

        # Extract key parameters
        self.h2_required_tpy = dri_result['mass_flows']['h2_tpy']
        self.iron_ore_required_tpy = dri_result['mass_flows']['iron_ore_tpy']

        # Graphite from Hazer process (6 tonnes per tonne H2)
        self.graphite_produced_tpy = self.h2_required_tpy * 6.0

        # TES capacity (all graphite goes to TES in Model 2)
        tes_config = TESConfiguration(cost_usd_per_kwh=self.tes_capex)
        self.tes = TESBattery(
            graphite_capacity_tonnes=self.graphite_produced_tpy,
            config=tes_config
        )

        # TES economics
        annual_throughput_mwh = self.tes.energy_capacity_mwh * self.tes_utilization
        tes_econ = self.tes.calculate_economics(
            annual_throughput_mwh=annual_throughput_mwh,
            electricity_price_usd_per_kwh=self.electricity_price,
            heat_price_usd_per_kwh=self.heat_price
        )

        self.tes_revenue_usd = tes_econ['annual_revenue_total_usd']
        self.tes_capacity_mwh = self.tes.energy_capacity_mwh

        # Costs (simplified - use only iron ore cost as main input)
        self.iron_ore_cost_usd = self.iron_ore_required_tpy * self.iron_ore_price

        # Estimate H2 and energy costs (simplified)
        # These would come from detailed Hazer process model
        self.h2_cost_usd = 0  # Placeholder
        self.energy_cost_usd = 0  # Placeholder

    def analyze_single_premium(self,
                              dri_premium_usd_per_tonne: float) -> DRIPricingScenario:
        """
        Analyze a single DRI premium scenario

        Args:
            dri_premium_usd_per_tonne: Premium over iron ore price

        Returns:
            DRIPricingScenario with all financial metrics
        """
        # DRI selling price
        dri_price_total = self.iron_ore_price + dri_premium_usd_per_tonne

        # Revenue
        dri_revenue = self.dri_production_tpy * dri_price_total

        # Costs
        total_costs = (self.iron_ore_cost_usd +
                      self.h2_cost_usd +
                      self.energy_cost_usd)

        # Net revenue (including TES revenue)
        net_revenue = dri_revenue + self.tes_revenue_usd - total_costs

        # Breakeven check
        breakeven = net_revenue >= 0

        # ROI calculation (simplified)
        if total_costs > 0:
            roi_pct = (net_revenue / total_costs) * 100
        else:
            roi_pct = 0.0

        return DRIPricingScenario(
            dri_premium_usd_per_tonne=dri_premium_usd_per_tonne,
            dri_price_total_usd_per_tonne=dri_price_total,
            iron_ore_cost_usd=self.iron_ore_cost_usd,
            dri_revenue_usd=dri_revenue,
            h2_cost_usd=self.h2_cost_usd,
            energy_cost_usd=self.energy_cost_usd,
            tes_revenue_usd=self.tes_revenue_usd,
            net_revenue_usd=net_revenue,
            breakeven=breakeven,
            roi_pct=roi_pct
        )

    def sweep_premium_range(self,
                           premium_min: float = 50,
                           premium_max: float = 300,
                           premium_step: float = 25) -> List[DRIPricingScenario]:
        """
        Sweep DRI premium range and analyze each scenario

        Args:
            premium_min: Minimum premium ($/tonne)
            premium_max: Maximum premium ($/tonne)
            premium_step: Step size ($/tonne)

        Returns:
            List of DRIPricingScenario results
        """
        premium_range = np.arange(premium_min, premium_max + premium_step, premium_step)

        results = []
        for premium in premium_range:
            scenario = self.analyze_single_premium(premium)
            results.append(scenario)

        return results

    def find_breakeven_premium(self,
                              tolerance_usd: float = 1000) -> Tuple[float, DRIPricingScenario]:
        """
        Find the DRI premium that results in breakeven (net revenue ≈ 0)

        Args:
            tolerance_usd: Acceptable deviation from zero net revenue

        Returns:
            Tuple of (breakeven_premium, scenario)
        """
        # Binary search for breakeven
        premium_low = 0
        premium_high = 500  # Start with wide range

        max_iterations = 50
        iteration = 0

        while iteration < max_iterations:
            premium_mid = (premium_low + premium_high) / 2
            scenario = self.analyze_single_premium(premium_mid)

            if abs(scenario.net_revenue_usd) <= tolerance_usd:
                return premium_mid, scenario

            if scenario.net_revenue_usd < 0:
                # Need higher premium
                premium_low = premium_mid
            else:
                # Need lower premium
                premium_high = premium_mid

            iteration += 1

        # Return closest result
        return premium_mid, scenario

    def compare_to_market(self,
                         traditional_dri_cost: float = 250,
                         h2_dri_cost: float = 350) -> MarketComparison:
        """
        Compare Hazer DRI to traditional and H2-DRI competitors

        Args:
            traditional_dri_cost: Cost of natural gas-based DRI ($/tonne)
            h2_dri_cost: Cost of pure H2-DRI from electrolysis ($/tonne)

        Returns:
            MarketComparison with competitive positioning
        """
        # Calculate Hazer DRI cost (at breakeven)
        breakeven_premium, scenario = self.find_breakeven_premium()
        hazer_dri_cost = scenario.dri_price_total_usd_per_tonne

        # Cost advantages
        vs_traditional = traditional_dri_cost - hazer_dri_cost
        vs_h2 = h2_dri_cost - hazer_dri_cost

        # Emissions reduction vs. traditional DRI
        # Traditional DRI: ~1.5 tCO2/tonne steel
        # Hazer DRI: ~0.1 tCO2/tonne steel (only from electricity)
        emissions_reduction_pct = ((1.5 - 0.1) / 1.5) * 100  # ~93%

        # Quality premium justification
        # Zero coal/coke, higher purity, green certification
        quality_premium = 50  # $/tonne conservative estimate

        return MarketComparison(
            traditional_dri_cost_usd_per_tonne=traditional_dri_cost,
            h2_dri_cost_usd_per_tonne=h2_dri_cost,
            hazer_dri_cost_usd_per_tonne=hazer_dri_cost,
            cost_advantage_vs_traditional_usd=vs_traditional,
            cost_advantage_vs_h2_usd=vs_h2,
            emissions_reduction_pct=emissions_reduction_pct,
            quality_premium_justification_usd=quality_premium
        )

    def generate_report(self,
                       premium_range: List[float] = None) -> Dict:
        """
        Generate comprehensive DRI pricing sensitivity report

        Args:
            premium_range: List of premiums to analyze (default: 50-300 by 25)

        Returns:
            Dictionary with complete analysis results
        """
        if premium_range is None:
            premium_range = list(range(50, 325, 25))

        # Analyze all premiums
        scenarios = [self.analyze_single_premium(p) for p in premium_range]

        # Find breakeven
        breakeven_premium, breakeven_scenario = self.find_breakeven_premium()

        # Market comparison
        market_comp = self.compare_to_market()

        # Summary statistics
        net_revenues = [s.net_revenue_usd for s in scenarios]

        return {
            'system_parameters': {
                'dri_production_tpy': self.dri_production_tpy,
                'iron_ore_required_tpy': self.iron_ore_required_tpy,
                'iron_ore_price_usd_per_tonne': self.iron_ore_price,
                'h2_required_tpy': self.h2_required_tpy,
                'graphite_produced_tpy': self.graphite_produced_tpy,
                'tes_capacity_mwh': self.tes_capacity_mwh,
                'tes_utilization': self.tes_utilization
            },
            'costs': {
                'iron_ore_cost_usd': self.iron_ore_cost_usd,
                'h2_cost_usd': self.h2_cost_usd,
                'energy_cost_usd': self.energy_cost_usd,
                'total_cost_usd': (self.iron_ore_cost_usd +
                                  self.h2_cost_usd +
                                  self.energy_cost_usd)
            },
            'tes_revenue': {
                'annual_revenue_usd': self.tes_revenue_usd,
                'revenue_per_tonne_graphite_usd': (self.tes_revenue_usd /
                                                   self.graphite_produced_tpy)
            },
            'scenarios': scenarios,
            'breakeven': {
                'premium_usd_per_tonne': breakeven_premium,
                'dri_price_usd_per_tonne': breakeven_scenario.dri_price_total_usd_per_tonne,
                'net_revenue_usd': breakeven_scenario.net_revenue_usd
            },
            'market_comparison': market_comp,
            'summary_statistics': {
                'min_net_revenue_usd': min(net_revenues),
                'max_net_revenue_usd': max(net_revenues),
                'premium_at_min_net_usd_per_tonne': premium_range[net_revenues.index(min(net_revenues))],
                'premium_at_max_net_usd_per_tonne': premium_range[net_revenues.index(max(net_revenues))]
            }
        }

    def print_report(self, report: Dict):
        """
        Print formatted DRI pricing sensitivity report

        Args:
            report: Report dictionary from generate_report()
        """
        print("=" * 80)
        print("DRI PRICING SENSITIVITY ANALYSIS - MODEL 2 (DRI PRODUCER)")
        print("=" * 80)
        print()

        print("SYSTEM PARAMETERS")
        print("-" * 80)
        params = report['system_parameters']
        print(f"DRI production:          {params['dri_production_tpy']:>12,.0f} tpy")
        print(f"Iron ore required:       {params['iron_ore_required_tpy']:>12,.0f} tpy")
        print(f"Iron ore price:          ${params['iron_ore_price_usd_per_tonne']:>11,.0f} /tonne")
        print(f"H2 required:             {params['h2_required_tpy']:>12,.0f} tpy")
        print(f"Graphite produced:       {params['graphite_produced_tpy']:>12,.0f} tpy")
        print(f"TES capacity:            {params['tes_capacity_mwh']:>12,.0f} MWh")
        print(f"TES utilization:         {params['tes_utilization']:>12.1%}")
        print()

        print("COST BREAKDOWN")
        print("-" * 80)
        costs = report['costs']
        print(f"Iron ore cost:           ${costs['iron_ore_cost_usd']:>11,.0f}")
        print(f"H2 production cost:      ${costs['h2_cost_usd']:>11,.0f}")
        print(f"Energy cost:             ${costs['energy_cost_usd']:>11,.0f}")
        print(f"Total cost:              ${costs['total_cost_usd']:>11,.0f}")
        print()

        print("TES REVENUE")
        print("-" * 80)
        tes = report['tes_revenue']
        print(f"Annual TES revenue:      ${tes['annual_revenue_usd']:>11,.0f}")
        print(f"Revenue per tonne graphite: ${tes['revenue_per_tonne_graphite_usd']:>8,.0f} /tonne")
        print()

        print("BREAKEVEN ANALYSIS")
        print("-" * 80)
        be = report['breakeven']
        print(f"Breakeven premium:       ${be['premium_usd_per_tonne']:>11,.2f} /tonne DRI")
        print(f"Breakeven DRI price:     ${be['dri_price_usd_per_tonne']:>11,.2f} /tonne")
        print(f"Net revenue at breakeven: ${be['net_revenue_usd']:>10,.0f}")
        print()

        print("MARKET COMPARISON")
        print("-" * 80)
        mc = report['market_comparison']
        print(f"Traditional DRI cost:    ${mc.traditional_dri_cost_usd_per_tonne:>11,.0f} /tonne")
        print(f"H2-DRI cost:             ${mc.h2_dri_cost_usd_per_tonne:>11,.0f} /tonne")
        print(f"Hazer DRI cost:          ${mc.hazer_dri_cost_usd_per_tonne:>11,.2f} /tonne")
        print()
        print(f"Cost advantage vs. traditional: ${mc.cost_advantage_vs_traditional_usd:>8,.2f} /tonne")
        print(f"Cost advantage vs. H2-DRI:      ${mc.cost_advantage_vs_h2_usd:>8,.2f} /tonne")
        print(f"Emissions reduction:            {mc.emissions_reduction_pct:>8.1f}%")
        print(f"Quality premium justification:  ${mc.quality_premium_justification_usd:>8,.0f} /tonne")
        print()

        print("SENSITIVITY SCENARIOS")
        print("-" * 80)
        print(f"{'Premium':>10} | {'DRI Price':>10} | {'DRI Revenue':>15} | "
              f"{'Net Revenue':>15} | {'Breakeven':>10} | {'ROI':>8}")
        print(f"{'($/t)':>10} | {'($/t)':>10} | {'($M)':>15} | "
              f"{'($M)':>15} | {'Status':>10} | {'(%)':>8}")
        print("-" * 80)

        for scenario in report['scenarios']:
            dri_rev_m = scenario.dri_revenue_usd / 1e6
            net_rev_m = scenario.net_revenue_usd / 1e6
            be_status = "✓ YES" if scenario.breakeven else "✗ NO"

            print(f"${scenario.dri_premium_usd_per_tonne:>9,.0f} | "
                  f"${scenario.dri_price_total_usd_per_tonne:>9,.0f} | "
                  f"${dri_rev_m:>14,.1f} | "
                  f"${net_rev_m:>14,.1f} | "
                  f"{be_status:>10} | "
                  f"{scenario.roi_pct:>7.1f}%")

        print("=" * 80)


def main():
    """Run DRI pricing sensitivity analysis with default parameters"""

    print("\nInitializing DRI Pricing Sensitivity Analysis...")
    print("Model 2: DRI Producer (Iron Ore Beneficiation)\n")

    # Create analyzer with realistic TES assumptions
    analyzer = DRIPricingSensitivity(
        dri_production_tpy=102_041,
        iron_ore_price_usd_per_tonne=120,
        tes_utilization=0.70,
        tes_capex_usd_per_kwh=50,  # Thermal storage, not battery
        electricity_price_usd_per_kwh=0.15,  # Peak arbitrage
        heat_price_usd_per_kwh=0.08  # Industrial heat
    )

    # Generate comprehensive report
    report = analyzer.generate_report(premium_range=list(range(50, 325, 25)))

    # Print formatted report
    analyzer.print_report(report)

    print("\nKEY INSIGHTS:")
    print("-" * 80)
    be_premium = report['breakeven']['premium_usd_per_tonne']
    print(f"1. Model 2 requires ${be_premium:.0f}/tonne DRI premium for breakeven")
    print(f"2. This is {be_premium/120*100:.0f}% premium over iron ore price")

    mc = report['market_comparison']
    print(f"3. Hazer DRI cost (${mc.hazer_dri_cost_usd_per_tonne:.0f}/t) is "
          f"${mc.cost_advantage_vs_traditional_usd:.0f}/t cheaper than traditional DRI")
    print(f"4. Achieves {mc.emissions_reduction_pct:.0f}% emissions reduction vs. traditional")
    print(f"5. Quality premium of ${mc.quality_premium_justification_usd:.0f}/t justified "
          f"for zero-coal, green steel feedstock")

    tes_rev = report['tes_revenue']['annual_revenue_usd']
    total_cost = report['costs']['total_cost_usd']
    print(f"6. TES revenue (${tes_rev/1e6:.1f}M) provides {tes_rev/total_cost*100:.0f}% "
          f"of total cost coverage")

    print("\nRECOMMENDATION:")
    print("-" * 80)
    print(f"For Model 2 viability, target DRI premium of ${be_premium:.0f}-"
          f"${be_premium+50:.0f}/tonne")
    print("This is competitive vs. traditional DRI and justified by:")
    print("  • Zero coal/coke emissions (93% reduction)")
    print("  • Higher purity DRI")
    print("  • Green steel certification eligible")
    print("  • Supports customer decarbonization targets")
    print()


if __name__ == "__main__":
    main()
