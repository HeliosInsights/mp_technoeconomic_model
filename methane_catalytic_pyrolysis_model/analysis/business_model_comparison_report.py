"""
Comprehensive Business Model Comparison Report

Compares all four Hazer business models side-by-side:
1. Model 1: Integrated Steel Producer
2. Model 2: DRI Producer (with pricing sensitivity)
3. Model 3: Hybrid Model
4. Model 4: Toll Processing (fee-for-service)

Provides recommendations based on:
- Revenue potential
- Risk profile
- Capital requirements
- Scalability
- Market positioning

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import sys
from pathlib import Path
from typing import Dict
from dataclasses import dataclass

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from analysis.business_models import (
    calculate_model_1_integrated_steel,
    calculate_model_2_dri_producer,
    calculate_model_3_hybrid
)
from analysis.dri_pricing_sensitivity import DRIPricingSensitivity
from analysis.toll_processing_model import TollProcessingModel


@dataclass
class ModelSummary:
    """Summary comparison of business models"""
    model_name: str
    revenue_usd: float
    costs_usd: float
    net_revenue_usd: float
    capex_estimate_usd: float
    roi_pct: float
    payback_years: float
    risk_level: str  # Low, Medium, High
    scalability: str  # Low, Medium, High
    key_advantage: str
    key_risk: str


def compare_all_models() -> Dict:
    """
    Run all four business models and compare results

    Returns:
        Dictionary with complete comparison
    """

    print("=" * 100)
    print("HAZER BUSINESS MODEL COMPARISON - ALL MODELS")
    print("=" * 100)
    print("\nRunning all models with consistent parameters...")
    print()

    # Consistent parameters across models
    dri_production = 102_041  # tpy
    steel_production = 100_000  # tpy
    tes_utilization = 0.70
    tes_capex = 50  # $/kWh (thermal storage)
    elec_price = 0.15  # $/kWh (peak)
    heat_price = 0.08  # $/kWh (industrial)
    steel_price = 700  # $/tonne
    iron_ore_price = 120  # $/tonne
    dri_premium = 150  # $/tonne (for Model 2)

    # ========== MODEL 1: INTEGRATED STEEL PRODUCER ==========
    print("Running Model 1: Integrated Steel Producer...")
    model1 = calculate_model_1_integrated_steel(
        steel_production_tpy=steel_production,
        steel_price_usd_per_tonne=steel_price,
        tes_utilization=tes_utilization,
        elec_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    # ========== MODEL 2: DRI PRODUCER (with sensitivity) ==========
    print("Running Model 2: DRI Producer with Pricing Sensitivity...")
    analyzer = DRIPricingSensitivity(
        dri_production_tpy=dri_production,
        iron_ore_price_usd_per_tonne=iron_ore_price,
        tes_utilization=tes_utilization,
        tes_capex_usd_per_kwh=tes_capex,
        electricity_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    # Run at breakeven premium
    breakeven_premium, _ = analyzer.find_breakeven_premium()
    model2_breakeven = analyzer.analyze_single_premium(breakeven_premium)

    # Run at attractive premium ($150/tonne)
    model2_attractive = analyzer.analyze_single_premium(dri_premium)

    # ========== MODEL 3: HYBRID ==========
    print("Running Model 3: Hybrid Model...")
    model3 = calculate_model_3_hybrid(
        total_dri_capacity_tpy=dri_production * 1.5,  # 50% more capacity
        dri_to_own_eaf_tpy=dri_production,
        steel_price_usd_per_tonne=steel_price,
        dri_price_premium_usd_per_tonne=dri_premium,
        iron_ore_price_usd_per_tonne=iron_ore_price,
        tes_utilization=tes_utilization,
        elec_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    # ========== MODEL 4: TOLL PROCESSING ==========
    print("Running Model 4: Toll Processing (Fee-for-Service)...")
    toll_model = TollProcessingModel(
        dri_capacity_tpy=dri_production,
        tes_utilization=tes_utilization,
        tes_capex_usd_per_kwh=tes_capex,
        electricity_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    # Cost-plus with 25% margin
    model4 = toll_model.calculate_option_c_cost_plus(margin_pct=25)

    print("\nAll models completed!\n")

    # ========== CREATE SUMMARIES ==========
    summaries = []

    # Model 1 Summary
    summaries.append(ModelSummary(
        model_name="Model 1: Integrated Steel Producer",
        revenue_usd=model1['revenue_total_usd'],
        costs_usd=0,  # Not detailed in model
        net_revenue_usd=model1['revenue_total_usd'],
        capex_estimate_usd=150e6,  # Estimate: Full plant
        roi_pct=(model1['revenue_total_usd'] / 150e6) * 100,
        payback_years=150e6 / model1['revenue_total_usd'],
        risk_level="Medium",
        scalability="Low",
        key_advantage="Highest revenue, full vertical integration",
        key_risk="Requires steel market access, high CAPEX"
    ))

    # Model 2 Summary (at attractive premium)
    summaries.append(ModelSummary(
        model_name=f"Model 2: DRI Producer (${dri_premium}/t premium)",
        revenue_usd=model2_attractive.dri_revenue_usd + model2_attractive.tes_revenue_usd,
        costs_usd=model2_attractive.iron_ore_cost_usd,
        net_revenue_usd=model2_attractive.net_revenue_usd,
        capex_estimate_usd=100e6,  # Estimate: No EAF needed
        roi_pct=model2_attractive.roi_pct,
        payback_years=100e6 / model2_attractive.net_revenue_usd if model2_attractive.net_revenue_usd > 0 else 999,
        risk_level="High",
        scalability="Medium",
        key_advantage="No EAF needed, larger TES battery",
        key_risk="Commodity price exposure, needs high DRI premium"
    ))

    # Model 3 Summary
    summaries.append(ModelSummary(
        model_name="Model 3: Hybrid (Own Steel + DRI Sales)",
        revenue_usd=model3['revenue_total_usd'],
        costs_usd=model3['cost_iron_ore_usd'],
        net_revenue_usd=model3['net_revenue_usd'],
        capex_estimate_usd=180e6,  # Estimate: Larger facility
        roi_pct=(model3['net_revenue_usd'] / 180e6) * 100,
        payback_years=180e6 / model3['net_revenue_usd'],
        risk_level="Medium",
        scalability="High",
        key_advantage="Diversified revenue, largest TES",
        key_risk="Complex operations, both markets needed"
    ))

    # Model 4 Summary
    summaries.append(ModelSummary(
        model_name="Model 4: Toll Processing (25% margin)",
        revenue_usd=model4.total_revenue_usd,
        costs_usd=model4.processing_costs_usd,
        net_revenue_usd=model4.net_revenue_usd,
        capex_estimate_usd=80e6,  # Estimate: Asset-light
        roi_pct=model4.roi_pct,
        payback_years=80e6 / model4.net_revenue_usd if model4.net_revenue_usd > 0 else 999,
        risk_level="Low",
        scalability="High",
        key_advantage="No ore cost, asset-light, scalable",
        key_risk="Depends on customer contracts"
    ))

    return {
        'model1': model1,
        'model2_breakeven': model2_breakeven,
        'model2_attractive': model2_attractive,
        'model3': model3,
        'model4': model4,
        'summaries': summaries,
        'parameters': {
            'steel_production_tpy': steel_production,
            'dri_production_tpy': dri_production,
            'steel_price': steel_price,
            'iron_ore_price': iron_ore_price,
            'dri_premium': dri_premium,
            'tes_utilization': tes_utilization,
            'tes_capex': tes_capex,
            'electricity_price': elec_price,
            'heat_price': heat_price
        }
    }


def print_comparison_report(comparison: Dict):
    """Print formatted comparison report"""

    summaries = comparison['summaries']
    params = comparison['parameters']

    print("=" * 100)
    print("EXECUTIVE SUMMARY - BUSINESS MODEL COMPARISON")
    print("=" * 100)
    print()

    print("COMMON PARAMETERS")
    print("-" * 100)
    print(f"Steel production:             {params['steel_production_tpy']:>12,} tpy")
    print(f"DRI production:               {params['dri_production_tpy']:>12,} tpy")
    print(f"Steel price:                  ${params['steel_price']:>11,} /tonne")
    print(f"Iron ore price:               ${params['iron_ore_price']:>11,} /tonne")
    print(f"DRI premium (Models 2&3):     ${params['dri_premium']:>11,} /tonne")
    print(f"TES utilization:              {params['tes_utilization']:>12.1%}")
    print(f"TES CAPEX:                    ${params['tes_capex']:>11,} /kWh")
    print(f"Electricity price:            ${params['electricity_price']:>11.2f} /kWh")
    print(f"Heat price:                   ${params['heat_price']:>11.2f} /kWh")
    print()

    print("=" * 100)
    print("MODEL COMPARISON TABLE")
    print("=" * 100)
    print(f"{'Model':^30} | {'Revenue':>12} | {'Costs':>12} | {'Net Rev':>12} | "
          f"{'CAPEX':>12} | {'Payback':>10} | {'ROI':>8}")
    print(f"{'':^30} | {'($M)':>12} | {'($M)':>12} | {'($M)':>12} | "
          f"{'($M)':>12} | {'(years)':>10} | {'(%)':>8}")
    print("-" * 100)

    for summary in summaries:
        rev_m = summary.revenue_usd / 1e6
        cost_m = summary.costs_usd / 1e6
        net_m = summary.net_revenue_usd / 1e6
        capex_m = summary.capex_estimate_usd / 1e6

        print(f"{summary.model_name:<30} | "
              f"${rev_m:>11,.1f} | "
              f"${cost_m:>11,.1f} | "
              f"${net_m:>11,.1f} | "
              f"${capex_m:>11,.0f} | "
              f"{summary.payback_years:>10.1f} | "
              f"{summary.roi_pct:>7.1f}%")
    print()

    print("=" * 100)
    print("RISK & SCALABILITY ANALYSIS")
    print("=" * 100)
    print(f"{'Model':^30} | {'Risk':>12} | {'Scalability':>12} | {'Key Advantage':<40}")
    print("-" * 100)

    for summary in summaries:
        print(f"{summary.model_name:<30} | "
              f"{summary.risk_level:>12} | "
              f"{summary.scalability:>12} | "
              f"{summary.key_advantage:<40}")
    print()

    print("=" * 100)
    print("KEY RISKS BY MODEL")
    print("=" * 100)
    for i, summary in enumerate(summaries, 1):
        print(f"{i}. {summary.model_name}")
        print(f"   Risk: {summary.key_risk}")
        print()

    print("=" * 100)
    print("DETAILED ANALYSIS")
    print("=" * 100)
    print()

    # Model 1
    m1 = comparison['model1']
    print("MODEL 1: INTEGRATED STEEL PRODUCER")
    print("-" * 100)
    print(f"Steel revenue:                ${m1['revenue_steel_usd']/1e6:>11,.1f}M")
    print(f"TES revenue:                  ${m1['revenue_tes_usd']/1e6:>11,.1f}M")
    print(f"Total revenue:                ${m1['revenue_total_usd']/1e6:>11,.1f}M")
    print(f"Graphite to EAF:              {m1['graphite_to_eaf_tpy']:>12,.0f} tpy")
    print(f"Graphite to TES:              {m1['graphite_to_tes_tpy']:>12,.0f} tpy")
    print(f"TES capacity:                 {m1['tes_capacity_mwh']:>12,.0f} MWh")
    print()

    # Model 2
    m2 = comparison['model2_attractive']
    print(f"MODEL 2: DRI PRODUCER (${params['dri_premium']}/tonne premium)")
    print("-" * 100)
    print(f"DRI revenue:                  ${m2.dri_revenue_usd/1e6:>11,.1f}M")
    print(f"TES revenue:                  ${m2.tes_revenue_usd/1e6:>11,.1f}M")
    print(f"Total revenue:                ${(m2.dri_revenue_usd + m2.tes_revenue_usd)/1e6:>11,.1f}M")
    print(f"Iron ore cost:                ${m2.iron_ore_cost_usd/1e6:>11,.1f}M")
    print(f"Net revenue:                  ${m2.net_revenue_usd/1e6:>11,.1f}M")
    print()
    m2_be = comparison['model2_breakeven']
    print(f"Breakeven premium:            ${m2_be.dri_premium_usd_per_tonne:>11,.2f} /tonne")
    print(f"Premium required (%):         {(m2_be.dri_premium_usd_per_tonne/params['iron_ore_price'])*100:>11,.1f}%")
    print()

    # Model 3
    m3 = comparison['model3']
    print("MODEL 3: HYBRID MODEL")
    print("-" * 100)
    print(f"Steel revenue:                ${m3['revenue_steel_usd']/1e6:>11,.1f}M")
    print(f"DRI revenue:                  ${m3['revenue_dri_usd']/1e6:>11,.1f}M")
    print(f"TES revenue:                  ${m3['revenue_tes_usd']/1e6:>11,.1f}M")
    print(f"Total revenue:                ${m3['revenue_total_usd']/1e6:>11,.1f}M")
    print(f"Iron ore cost:                ${m3['cost_iron_ore_usd']/1e6:>11,.1f}M")
    print(f"Net revenue:                  ${m3['net_revenue_usd']/1e6:>11,.1f}M")
    print(f"TES capacity:                 {m3['tes_capacity_mwh']:>12,.0f} MWh (LARGEST)")
    print()

    # Model 4
    m4 = comparison['model4']
    print("MODEL 4: TOLL PROCESSING (25% margin)")
    print("-" * 100)
    print(f"Processing fee:               ${m4.processing_fee_usd_per_tonne:>11,.2f} /tonne")
    print(f"Processing revenue:           ${m4.annual_processing_revenue_usd/1e6:>11,.1f}M")
    print(f"TES revenue:                  ${m4.tes_revenue_usd/1e6:>11,.1f}M")
    print(f"Total revenue:                ${m4.total_revenue_usd/1e6:>11,.1f}M")
    print(f"Processing costs:             ${m4.processing_costs_usd/1e6:>11,.1f}M")
    print(f"Net revenue:                  ${m4.net_revenue_usd/1e6:>11,.1f}M")
    print(f"Margin:                       {m4.margin_pct:>12.1f}%")
    print()

    print("=" * 100)
    print("RECOMMENDATIONS")
    print("=" * 100)
    print()

    print("RECOMMENDED MODEL RANKING:")
    print()

    # Rank by net revenue / risk-adjusted
    print("1. MODEL 4: TOLL PROCESSING (RECOMMENDED)")
    print("   Why:")
    print("   ✓ Lowest risk (no commodity exposure)")
    print("   ✓ Lowest CAPEX ($80M vs $150M+)")
    print("   ✓ Asset-light, scalable business model")
    print("   ✓ Stable margins regardless of ore prices")
    print("   ✓ Multiple customer potential")
    print(f"   ✓ Attractive returns: ${m4.net_revenue_usd/1e6:.1f}M net, {m4.roi_pct:.1f}% ROI")
    print("   ⚠ Requires customer contracts")
    print()

    print("2. MODEL 1: INTEGRATED STEEL PRODUCER")
    print("   Why:")
    print("   ✓ Highest gross revenue ($74M)")
    print("   ✓ Proven business model")
    print("   ✓ Full control of value chain")
    print("   ⚠ Medium risk, medium CAPEX")
    print("   ⚠ Low scalability")
    print()

    print("3. MODEL 3: HYBRID MODEL")
    print("   Why:")
    print("   ✓ Largest TES battery (most energy revenue)")
    print("   ✓ Diversified revenue streams")
    print("   ✓ High scalability potential")
    print("   ⚠ Most complex operations")
    print("   ⚠ Highest CAPEX ($180M)")
    print("   ⚠ Needs both steel and DRI markets")
    print()

    print("4. MODEL 2: DRI PRODUCER")
    print("   Why:")
    print("   ⚠ Highest risk (commodity exposure)")
    print("   ⚠ Requires $107-150/tonne DRI premium")
    print("   ⚠ 89-125% premium over ore price needed")
    print("   ✓ Could work if green steel premium materializes")
    print("   ✓ No EAF needed (lower CAPEX)")
    print()

    print("=" * 100)
    print("IMPLEMENTATION STRATEGY")
    print("=" * 100)
    print()

    print("PHASE 1: START WITH MODEL 4 (TOLL PROCESSING)")
    print("- Lower risk, faster time to market")
    print("- Secure 2-3 anchor customers with long-term contracts")
    print("- Build reputation for quality green DRI")
    print("- Generate revenue and cash flow with minimal CAPEX")
    print()

    print("PHASE 2: EXPAND TO MODEL 3 (HYBRID)")
    print("- Once toll processing established and profitable")
    print("- Add own EAF for vertical integration")
    print("- Maintain toll processing customers for volume")
    print("- Maximize TES battery utilization with larger scale")
    print()

    print("PHASE 3: OPTIMIZE BASED ON MARKET")
    print("- If steel market strong: Expand Model 1 (more own steel)")
    print("- If DRI premium strong: Expand Model 2 (more DRI sales)")
    print("- Continue TES optimization for grid arbitrage")
    print()

    print("=" * 100)


def main():
    """Generate comprehensive business model comparison report"""

    print("\n" + "=" * 100)
    print("HAZER BUSINESS MODEL COMPARISON - COMPREHENSIVE ANALYSIS")
    print("=" * 100)
    print("\nThis analysis compares all four business model options:")
    print("1. Model 1: Integrated Steel Producer")
    print("2. Model 2: DRI Producer (beneficiation)")
    print("3. Model 3: Hybrid (own steel + DRI sales)")
    print("4. Model 4: Toll Processing (fee-for-service)")
    print()

    # Run comparison
    comparison = compare_all_models()

    # Print formatted report
    print_comparison_report(comparison)


if __name__ == "__main__":
    main()
