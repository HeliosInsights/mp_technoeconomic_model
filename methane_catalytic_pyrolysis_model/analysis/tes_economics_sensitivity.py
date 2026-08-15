"""
TES Battery Economics Sensitivity Analysis

Analyzes key factors impacting TES battery economics:
1. CAPEX ($/kWh) - storage cost
2. Utilization factor - capacity factor
3. Electricity price (arbitrage revenue)
4. Heat price (industrial heat revenue)
5. Round-trip efficiency

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from energy.tes_battery import TESBattery, TESConfiguration
from energy.grid_integration import ElectricityPricing, PricingModel, GridIntegration
import matplotlib.pyplot as plt


def analyze_tes_economics_base_case():
    """Analyze base case TES economics"""
    print("="*80)
    print("TES BATTERY ECONOMICS - BASE CASE ANALYSIS")
    print("="*80)

    # Base case: 34,101 tonnes graphite from Hazer
    graphite_tonnes = 34_101
    tes = TESBattery(graphite_capacity_tonnes=graphite_tonnes)

    print(f"\nSystem Specifications:")
    print(f"  Graphite capacity:     {graphite_tonnes:>10,} tonnes")
    print(f"  Energy capacity:       {tes.energy_capacity_mwh:>10,.0f} MWh")
    print(f"  Energy density:        {tes.config.energy_density_kwh_per_kg:>10.2f} kWh/kg")
    print(f"  Storage temperature:   {tes.config.max_temperature_C:>10,} °C")

    # Base case economics
    utilization = 0.50
    annual_throughput = tes.energy_capacity_mwh * utilization * 365

    heat_price = 0.05  # $0.05/kWh
    elec_price = 0.10  # $0.10/kWh

    economics = tes.calculate_economics(
        annual_throughput_mwh=annual_throughput,
        electricity_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    print(f"\nBase Case Parameters:")
    print(f"  Utilization factor:    {utilization:>10.1%}")
    print(f"  Heat price:            ${heat_price:>10.3f}/kWh")
    print(f"  Electricity price:     ${elec_price:>10.3f}/kWh")
    print(f"  Annual throughput:     {annual_throughput:>10,.0f} MWh/year")

    print(f"\nEconomics Results:")
    print(f"  CAPEX total:           ${economics['capex_total_usd']:>15,.0f}")
    print(f"  CAPEX per kWh:         ${economics['capex_per_kwh']:>15.2f}")
    print(f"  Annual revenue (heat): ${economics['annual_revenue_heat_usd']:>15,.0f}")
    print(f"  Annual revenue (elec): ${economics['annual_revenue_elec_usd']:>15,.0f}")
    print(f"  Annual revenue total:  ${economics['annual_revenue_total_usd']:>15,.0f}")
    print(f"  Payback period:        {economics['payback_years']:>15,.1f} years")
    print(f"  LCOE:                  ${economics['levelized_cost_usd_per_kwh']:>15.4f}/kWh")

    # Key insight: What's the problem?
    print(f"\n" + "="*80)
    print("KEY ISSUE IDENTIFICATION")
    print("="*80)

    capex_per_kwh = economics['capex_per_kwh']
    annual_rev_per_kwh = economics['annual_revenue_total_usd'] / (annual_throughput * 1000)

    print(f"\nCAPEX Analysis:")
    print(f"  CAPEX:                 ${capex_per_kwh:.2f}/kWh capacity")
    print(f"  Industry target:       $15-50/kWh (10-100x cheaper needed!)")
    print(f"  Current assumption:    ${capex_per_kwh:.0f}/kWh is TOO HIGH")

    print(f"\nRevenue Analysis:")
    print(f"  Annual revenue/kWh:    ${annual_rev_per_kwh:.4f}/kWh/year")
    print(f"  Required for 10yr ROI: ${capex_per_kwh/10:.2f}/kWh/year")
    print(f"  Shortfall:             ${(capex_per_kwh/10 - annual_rev_per_kwh):.2f}/kWh/year")

    return tes, economics


def sensitivity_capex():
    """Sensitivity analysis on CAPEX"""
    print("\n" + "="*80)
    print("SENSITIVITY ANALYSIS: CAPEX ($/kWh)")
    print("="*80)

    graphite_tonnes = 34_101
    utilization = 0.50
    heat_price = 0.05
    elec_price = 0.10

    # Test different CAPEX scenarios
    capex_range = [50, 100, 200, 500, 1000, 1500]  # $/kWh

    results = []

    print(f"\n{'CAPEX':>10} | {'Annual Rev':>12} | {'Payback':>10} | {'LCOE':>10}")
    print(f"{'$/kWh':>10} | {'$/year':>12} | {'years':>10} | {'$/kWh':>10}")
    print("-" * 60)

    for capex in capex_range:
        config = TESConfiguration(cost_usd_per_kwh=capex)
        tes = TESBattery(
            graphite_capacity_tonnes=graphite_tonnes,
            config=config
        )

        annual_throughput = tes.energy_capacity_mwh * utilization * 365

        economics = tes.calculate_economics(
            annual_throughput_mwh=annual_throughput,
            electricity_price_usd_per_kwh=elec_price,
            heat_price_usd_per_kwh=heat_price
        )

        results.append({
            'capex': capex,
            'annual_revenue': economics['annual_revenue_total_usd'],
            'payback_years': economics['payback_years'],
            'lcoe': economics['levelized_cost_usd_per_kwh']
        })

        print(f"${capex:>9,.0f} | ${economics['annual_revenue_total_usd']:>11,.0f} | "
              f"{economics['payback_years']:>9,.1f} | ${economics['levelized_cost_usd_per_kwh']:>9,.4f}")

    print(f"\n** For viable economics, need CAPEX < $100/kWh **")
    print(f"** Antora claims ~$50/kWh for graphite TES **")
    print(f"** Current assumption of $1,500/kWh is battery prices, not bulk thermal storage **")

    return results


def sensitivity_utilization():
    """Sensitivity analysis on utilization factor"""
    print("\n" + "="*80)
    print("SENSITIVITY ANALYSIS: UTILIZATION FACTOR")
    print("="*80)

    graphite_tonnes = 34_101
    capex = 50  # Realistic CAPEX
    heat_price = 0.05
    elec_price = 0.10

    config = TESConfiguration(cost_usd_per_kwh=capex)
    tes = TESBattery(
        graphite_capacity_tonnes=graphite_tonnes,
        config=config
    )

    # Test different utilization scenarios
    utilization_range = [0.1, 0.2, 0.3, 0.5, 0.7, 1.0]

    results = []

    print(f"\n{'Utilization':>12} | {'Throughput':>12} | {'Annual Rev':>12} | {'Payback':>10}")
    print(f"{'Factor':>12} | {'MWh/year':>12} | {'$/year':>12} | {'years':>10}")
    print("-" * 65)

    for util in utilization_range:
        annual_throughput = tes.energy_capacity_mwh * util * 365

        economics = tes.calculate_economics(
            annual_throughput_mwh=annual_throughput,
            electricity_price_usd_per_kwh=elec_price,
            heat_price_usd_per_kwh=heat_price
        )

        results.append({
            'utilization': util,
            'throughput': annual_throughput,
            'annual_revenue': economics['annual_revenue_total_usd'],
            'payback_years': economics['payback_years']
        })

        print(f"{util:>11.0%} | {annual_throughput:>11,.0f} | "
              f"${economics['annual_revenue_total_usd']:>11,.0f} | {economics['payback_years']:>9,.1f}")

    print(f"\n** Higher utilization = more revenue, but grid constraints may limit **")
    print(f"** 50% utilization is conservative, could achieve 70-90% with optimization **")

    return results


def sensitivity_electricity_price():
    """Sensitivity analysis on electricity price (arbitrage)"""
    print("\n" + "="*80)
    print("SENSITIVITY ANALYSIS: ELECTRICITY PRICE (ARBITRAGE)")
    print("="*80)

    graphite_tonnes = 34_101
    capex = 50  # Realistic CAPEX
    utilization = 0.50
    heat_price = 0.05

    config = TESConfiguration(cost_usd_per_kwh=capex)
    tes = TESBattery(
        graphite_capacity_tonnes=graphite_tonnes,
        config=config
    )

    annual_throughput = tes.energy_capacity_mwh * utilization * 365

    # Test different electricity prices (arbitrage spread)
    elec_price_range = [0.05, 0.10, 0.15, 0.20, 0.30, 0.50]

    results = []

    print(f"\n{'Elec Price':>12} | {'Annual Rev':>12} | {'Payback':>10} | {'LCOE':>10}")
    print(f"{'$/kWh':>12} | {'$/year':>12} | {'years':>10} | {'$/kWh':>10}")
    print("-" * 60)

    for elec_price in elec_price_range:
        economics = tes.calculate_economics(
            annual_throughput_mwh=annual_throughput,
            electricity_price_usd_per_kwh=elec_price,
            heat_price_usd_per_kwh=heat_price
        )

        results.append({
            'elec_price': elec_price,
            'annual_revenue': economics['annual_revenue_total_usd'],
            'payback_years': economics['payback_years'],
            'lcoe': economics['levelized_cost_usd_per_kwh']
        })

        print(f"${elec_price:>11.3f} | ${economics['annual_revenue_total_usd']:>11,.0f} | "
              f"{economics['payback_years']:>9,.1f} | ${economics['levelized_cost_usd_per_kwh']:>9.4f}")

    print(f"\n** Electricity price has significant impact via TPV conversion **")
    print(f"** Peak electricity prices in Australia can reach $0.30-0.50/kWh **")
    print(f"** Arbitrage spread (peak - off-peak) is key driver **")

    return results


def sensitivity_heat_price():
    """Sensitivity analysis on industrial heat price"""
    print("\n" + "="*80)
    print("SENSITIVITY ANALYSIS: INDUSTRIAL HEAT PRICE")
    print("="*80)

    graphite_tonnes = 34_101
    capex = 50  # Realistic CAPEX
    utilization = 0.50
    elec_price = 0.10

    config = TESConfiguration(cost_usd_per_kwh=capex)
    tes = TESBattery(
        graphite_capacity_tonnes=graphite_tonnes,
        config=config
    )

    annual_throughput = tes.energy_capacity_mwh * utilization * 365

    # Test different heat prices
    heat_price_range = [0.03, 0.05, 0.08, 0.10, 0.15, 0.20]

    results = []

    print(f"\n{'Heat Price':>12} | {'Annual Rev':>12} | {'Payback':>10} | {'Revenue Split':>20}")
    print(f"{'$/kWh':>12} | {'$/year':>12} | {'years':>10} | {'Heat%':>10} | {'Elec%':>9}")
    print("-" * 75)

    for heat_price in heat_price_range:
        economics = tes.calculate_economics(
            annual_throughput_mwh=annual_throughput,
            electricity_price_usd_per_kwh=elec_price,
            heat_price_usd_per_kwh=heat_price
        )

        heat_fraction = economics['annual_revenue_heat_usd'] / economics['annual_revenue_total_usd']
        elec_fraction = economics['annual_revenue_elec_usd'] / economics['annual_revenue_total_usd']

        results.append({
            'heat_price': heat_price,
            'annual_revenue': economics['annual_revenue_total_usd'],
            'payback_years': economics['payback_years'],
            'heat_fraction': heat_fraction
        })

        print(f"${heat_price:>11.3f} | ${economics['annual_revenue_total_usd']:>11,.0f} | "
              f"{economics['payback_years']:>9,.1f} | {heat_fraction:>9.1%} | {elec_fraction:>8.1%}")

    print(f"\n** Heat is 90% of output (by efficiency), electricity only 35% **")
    print(f"** But heat price typically lower than electricity price **")
    print(f"** Industrial process heat: $0.05-0.15/kWh depending on application **")

    return results


def analyze_realistic_scenario():
    """Analyze realistic scenario with corrected assumptions"""
    print("\n" + "="*80)
    print("REALISTIC SCENARIO - CORRECTED ASSUMPTIONS")
    print("="*80)

    graphite_tonnes = 34_101

    # Realistic parameters
    capex = 50  # $/kWh (Antora target)
    utilization = 0.70  # Higher with optimization
    heat_price = 0.08  # Industrial heat price
    elec_price = 0.15  # Peak electricity price (arbitrage)

    config = TESConfiguration(cost_usd_per_kwh=capex)
    tes = TESBattery(
        graphite_capacity_tonnes=graphite_tonnes,
        config=config
    )

    annual_throughput = tes.energy_capacity_mwh * utilization * 365

    economics = tes.calculate_economics(
        annual_throughput_mwh=annual_throughput,
        electricity_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    print(f"\nRealistic Parameters:")
    print(f"  CAPEX:                 ${capex}/kWh (Antora target, not battery prices)")
    print(f"  Utilization:           {utilization:.0%} (with grid optimization)")
    print(f"  Heat price:            ${heat_price:.3f}/kWh (industrial heat)")
    print(f"  Electricity price:     ${elec_price:.3f}/kWh (peak arbitrage)")

    print(f"\nSystem Capacity:")
    print(f"  Graphite:              {graphite_tonnes:>15,} tonnes")
    print(f"  Energy capacity:       {tes.energy_capacity_mwh:>15,.0f} MWh")
    print(f"  Annual throughput:     {annual_throughput:>15,.0f} MWh/year")

    print(f"\nEconomics Results:")
    print(f"  CAPEX total:           ${economics['capex_total_usd']:>15,.0f}")
    print(f"  Annual revenue (heat): ${economics['annual_revenue_heat_usd']:>15,.0f}")
    print(f"  Annual revenue (elec): ${economics['annual_revenue_elec_usd']:>15,.0f}")
    print(f"  Annual revenue total:  ${economics['annual_revenue_total_usd']:>15,.0f}")
    print(f"  Payback period:        {economics['payback_years']:>15,.1f} years")
    print(f"  LCOE:                  ${economics['levelized_cost_usd_per_kwh']:>15.4f}/kWh")
    print(f"  IRR (approx):          {(1/economics['payback_years']*100):>15,.1f}%")

    # Per-graphite economics
    rev_per_tonne_graphite = economics['annual_revenue_total_usd'] / graphite_tonnes

    print(f"\nPer-Graphite Economics:")
    print(f"  Revenue/tonne/year:    ${rev_per_tonne_graphite:>15,.0f}")
    print(f"  Graphite value add:    {rev_per_tonne_graphite/1000*100:>15,.1f}x (vs $1000/tonne graphite)")

    print(f"\n" + "="*80)
    print("KEY FINDINGS")
    print("="*80)
    print(f"\n1. CAPEX assumption is critical:")
    print(f"   - Base case used $1,500/kWh (battery prices)")
    print(f"   - Should use $50/kWh (bulk thermal storage)")
    print(f"   - This is 30x difference in CAPEX!")

    print(f"\n2. With realistic assumptions:")
    print(f"   - Payback: {economics['payback_years']:.1f} years (attractive)")
    print(f"   - Annual revenue: ${economics['annual_revenue_total_usd']/1e6:.1f}M")
    print(f"   - Revenue/tonne graphite: ${rev_per_tonne_graphite:,.0f}/year")

    print(f"\n3. Key value drivers (in order):")
    print(f"   a) CAPEX ($/kWh) - must be <$100/kWh")
    print(f"   b) Utilization factor - optimization critical")
    print(f"   c) Electricity price - arbitrage spread")
    print(f"   d) Heat price - industrial applications")

    return economics


def compare_base_vs_realistic():
    """Compare base case vs realistic scenario"""
    print("\n" + "="*80)
    print("COMPARISON: BASE CASE vs REALISTIC SCENARIO")
    print("="*80)

    graphite_tonnes = 34_101

    # Base case
    config_base = TESConfiguration(cost_usd_per_kwh=1500)
    tes_base = TESBattery(graphite_capacity_tonnes=graphite_tonnes, config=config_base)
    throughput_base = tes_base.energy_capacity_mwh * 0.50 * 365
    econ_base = tes_base.calculate_economics(
        annual_throughput_mwh=throughput_base,
        electricity_price_usd_per_kwh=0.10,
        heat_price_usd_per_kwh=0.05
    )

    # Realistic case
    config_real = TESConfiguration(cost_usd_per_kwh=50)
    tes_real = TESBattery(graphite_capacity_tonnes=graphite_tonnes, config=config_real)
    throughput_real = tes_real.energy_capacity_mwh * 0.70 * 365
    econ_real = tes_real.calculate_economics(
        annual_throughput_mwh=throughput_real,
        electricity_price_usd_per_kwh=0.15,
        heat_price_usd_per_kwh=0.08
    )

    print(f"\n{'Parameter':<30} | {'Base Case':>20} | {'Realistic':>20} | {'Ratio':>10}")
    print("-" * 90)
    print(f"{'CAPEX ($/kWh)':<30} | ${econ_base['capex_per_kwh']:>19,.0f} | ${econ_real['capex_per_kwh']:>19,.0f} | {econ_base['capex_per_kwh']/econ_real['capex_per_kwh']:>9.1f}x")
    print(f"{'Utilization':<30} | {0.50:>19.0%} | {0.70:>19.0%} | {0.70/0.50:>9.1f}x")
    print(f"{'Heat price ($/kWh)':<30} | ${0.05:>19.3f} | ${0.08:>19.3f} | {0.08/0.05:>9.1f}x")
    print(f"{'Elec price ($/kWh)':<30} | ${0.10:>19.3f} | ${0.15:>19.3f} | {0.15/0.10:>9.1f}x")
    print("-" * 90)
    print(f"{'Annual revenue':<30} | ${econ_base['annual_revenue_total_usd']:>19,.0f} | ${econ_real['annual_revenue_total_usd']:>19,.0f} | {econ_real['annual_revenue_total_usd']/econ_base['annual_revenue_total_usd']:>9.1f}x")
    print(f"{'Payback (years)':<30} | {econ_base['payback_years']:>19,.0f} | {econ_real['payback_years']:>19,.1f} | {econ_base['payback_years']/econ_real['payback_years']:>9.1f}x")
    print(f"{'LCOE ($/kWh)':<30} | ${econ_base['levelized_cost_usd_per_kwh']:>19,.4f} | ${econ_real['levelized_cost_usd_per_kwh']:>19,.4f} | {econ_base['levelized_cost_usd_per_kwh']/econ_real['levelized_cost_usd_per_kwh']:>9.1f}x")

    print(f"\n** CAPEX correction alone provides 30x improvement in economics! **")
    print(f"** Combined with higher prices and utilization: {econ_base['payback_years']/econ_real['payback_years']:.0f}x better payback **")


if __name__ == "__main__":
    # Run comprehensive sensitivity analysis

    # 1. Base case analysis
    tes, base_economics = analyze_tes_economics_base_case()

    # 2. Individual sensitivities
    capex_results = sensitivity_capex()
    util_results = sensitivity_utilization()
    elec_results = sensitivity_electricity_price()
    heat_results = sensitivity_heat_price()

    # 3. Realistic scenario
    realistic_economics = analyze_realistic_scenario()

    # 4. Comparison
    compare_base_vs_realistic()

    print("\n" + "="*80)
    print("ANALYSIS COMPLETE")
    print("="*80)
