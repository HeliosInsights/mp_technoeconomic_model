"""
Business Model Analysis - Hazer Revenue Stream Optimization

This module analyzes different business models for the Hazer-DRI-EAF system:

Model 1: Integrated Steel Producer
- Hazer → H2 → DRI → EAF → Steel
- Revenue: Steel sales + TES battery arbitrage
- Graphite: 6.8% to EAF, 93.2% to TES

Model 2: DRI Producer (Beneficiation Service)
- Hazer → H2 → DRI → SELL TO MARKET
- Revenue: DRI sales (premium over iron ore) + TES battery arbitrage
- Graphite: 100% to TES (no EAF)
- Value proposition: Clean, hydrogen-reduced iron ore

Model 3: Hybrid Model
- Hazer → H2 → DRI → Split between own EAF and external sales
- Revenue: Steel + DRI sales + TES battery arbitrage
- Graphite: Variable allocation based on optimization

Model 4: Pure Energy Play
- Hazer → H2 for sale + Graphite → TES battery only
- Revenue: H2 sales + TES battery arbitrage
- No steel/DRI production
"""

import sys
from pathlib import Path
from typing import Dict, Tuple

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from steel.dri import DRIReactor
from steel.eaf import ElectricArcFurnace
from energy.tes_battery import TESBattery


def calculate_model_1_integrated_steel(
    steel_production_tpy: float = 100_000,
    steel_price_usd_per_tonne: float = 700,
    tes_utilization: float = 0.50,
    elec_price_usd_per_kwh: float = 0.10,
    heat_price_usd_per_kwh: float = 0.05
) -> Dict:
    """
    Model 1: Integrated Steel Producer

    Hazer → H2 → DRI → EAF → Steel
    Graphite split: 6.8% to EAF, 93.2% to TES

    Args:
        steel_production_tpy: Steel production target [tpy]
        steel_price_usd_per_tonne: Steel market price [USD/tonne]
        tes_utilization: TES capacity utilization [fraction]
        elec_price_usd_per_kwh: Electricity price [USD/kWh]
        heat_price_usd_per_kwh: Heat price [USD/kWh]

    Returns:
        Dictionary with revenue breakdown and economics
    """
    # Run EAF to get requirements
    eaf = ElectricArcFurnace()
    eaf_result = eaf.run(steel_production_tpy=steel_production_tpy)

    # Run DRI
    dri_needed_tpy = eaf_result['mass_flows']['dri_tpy']
    dri = DRIReactor()
    dri_result = dri.run(dri_production_tpy=dri_needed_tpy)

    # Graphite allocation
    h2_tpy = dri_result['mass_flows']['h2_tpy']
    graphite_total_tpy = h2_tpy * 6.0  # CH4 → C + 2H2, ratio 6:1
    graphite_to_eaf = eaf_result['mass_flows']['carbon_tpy']
    graphite_to_tes = graphite_total_tpy - graphite_to_eaf

    # TES economics
    tes = TESBattery(graphite_capacity_tonnes=graphite_to_tes)
    annual_throughput_mwh = tes.energy_capacity_mwh * tes_utilization
    tes_economics = tes.calculate_economics(
        annual_throughput_mwh=annual_throughput_mwh,
        electricity_price_usd_per_kwh=elec_price_usd_per_kwh,
        heat_price_usd_per_kwh=heat_price_usd_per_kwh
    )

    # Revenue streams
    steel_revenue = steel_production_tpy * steel_price_usd_per_tonne
    tes_revenue = tes_economics['annual_revenue_total_usd']
    total_revenue = steel_revenue + tes_revenue

    return {
        'model': 'Integrated Steel Producer',
        'steel_tpy': steel_production_tpy,
        'dri_tpy': dri_needed_tpy,
        'h2_tpy': h2_tpy,
        'graphite_total_tpy': graphite_total_tpy,
        'graphite_to_eaf_tpy': graphite_to_eaf,
        'graphite_to_tes_tpy': graphite_to_tes,
        'tes_capacity_mwh': tes.energy_capacity_mwh,
        'revenue_steel_usd': steel_revenue,
        'revenue_tes_usd': tes_revenue,
        'revenue_total_usd': total_revenue,
        'revenue_per_tonne_steel': total_revenue / steel_production_tpy,
        'revenue_per_tonne_graphite': tes_revenue / graphite_to_tes if graphite_to_tes > 0 else 0,
        'tes_economics': tes_economics
    }


def calculate_model_2_dri_producer(
    dri_production_tpy: float = 102_000,
    dri_price_premium_usd_per_tonne: float = 100,  # Premium over iron ore
    iron_ore_price_usd_per_tonne: float = 120,
    tes_utilization: float = 0.50,
    elec_price_usd_per_kwh: float = 0.10,
    heat_price_usd_per_kwh: float = 0.05
) -> Dict:
    """
    Model 2: DRI Producer (Iron Ore Beneficiation Service)

    Hazer → H2 → DRI → SELL TO MARKET
    Graphite: 100% to TES (no EAF needed)

    Value proposition:
    - Clean, hydrogen-reduced iron (no coal, no coke)
    - Higher purity than traditional DRI
    - Premium pricing over iron ore
    - Decarbonized steel feedstock

    Args:
        dri_production_tpy: DRI production target [tpy]
        dri_price_premium_usd_per_tonne: DRI price premium over iron ore [USD/tonne]
        iron_ore_price_usd_per_tonne: Iron ore market price [USD/tonne]
        tes_utilization: TES capacity utilization [fraction]
        elec_price_usd_per_kwh: Electricity price [USD/kWh]
        heat_price_usd_per_kwh: Heat price [USD/kWh]

    Returns:
        Dictionary with revenue breakdown and economics
    """
    # Run DRI
    dri = DRIReactor()
    dri_result = dri.run(dri_production_tpy=dri_production_tpy)

    # Graphite allocation (NO EAF, so ALL graphite goes to TES)
    h2_tpy = dri_result['mass_flows']['h2_tpy']
    graphite_total_tpy = h2_tpy * 6.0
    graphite_to_tes = graphite_total_tpy  # 100% to TES!

    # TES economics (much larger battery now)
    tes = TESBattery(graphite_capacity_tonnes=graphite_to_tes)
    annual_throughput_mwh = tes.energy_capacity_mwh * tes_utilization
    tes_economics = tes.calculate_economics(
        annual_throughput_mwh=annual_throughput_mwh,
        electricity_price_usd_per_kwh=elec_price_usd_per_kwh,
        heat_price_usd_per_kwh=heat_price_usd_per_kwh
    )

    # Revenue streams
    dri_price = iron_ore_price_usd_per_tonne + dri_price_premium_usd_per_tonne
    dri_revenue = dri_production_tpy * dri_price
    tes_revenue = tes_economics['annual_revenue_total_usd']
    total_revenue = dri_revenue + tes_revenue

    # Iron ore cost (input cost)
    iron_ore_tpy = dri_result['mass_flows']['iron_ore_tpy']
    iron_ore_cost = iron_ore_tpy * iron_ore_price_usd_per_tonne

    # Net revenue after ore cost
    net_revenue = total_revenue - iron_ore_cost

    return {
        'model': 'DRI Producer (Beneficiation Service)',
        'dri_tpy': dri_production_tpy,
        'iron_ore_tpy': iron_ore_tpy,
        'h2_tpy': h2_tpy,
        'graphite_total_tpy': graphite_total_tpy,
        'graphite_to_eaf_tpy': 0,  # No EAF
        'graphite_to_tes_tpy': graphite_to_tes,
        'tes_capacity_mwh': tes.energy_capacity_mwh,
        'dri_price_usd_per_tonne': dri_price,
        'dri_price_premium_pct': (dri_price_premium_usd_per_tonne / iron_ore_price_usd_per_tonne) * 100,
        'revenue_dri_usd': dri_revenue,
        'revenue_tes_usd': tes_revenue,
        'revenue_total_usd': total_revenue,
        'cost_iron_ore_usd': iron_ore_cost,
        'net_revenue_usd': net_revenue,
        'revenue_per_tonne_dri': total_revenue / dri_production_tpy,
        'net_revenue_per_tonne_dri': net_revenue / dri_production_tpy,
        'revenue_per_tonne_graphite': tes_revenue / graphite_to_tes,
        'tes_economics': tes_economics
    }


def calculate_model_3_hybrid(
    total_dri_capacity_tpy: float = 150_000,
    dri_to_own_eaf_tpy: float = 102_000,
    steel_price_usd_per_tonne: float = 700,
    dri_price_premium_usd_per_tonne: float = 100,
    iron_ore_price_usd_per_tonne: float = 120,
    tes_utilization: float = 0.50,
    elec_price_usd_per_kwh: float = 0.10,
    heat_price_usd_per_kwh: float = 0.05
) -> Dict:
    """
    Model 3: Hybrid Model

    Hazer → H2 → DRI → Split between own EAF and external sales

    Maximizes revenue by:
    - Using some DRI for own steel production
    - Selling excess DRI to market at premium
    - Optimizing graphite allocation

    Args:
        total_dri_capacity_tpy: Total DRI production capacity [tpy]
        dri_to_own_eaf_tpy: DRI allocated to own EAF [tpy]
        steel_price_usd_per_tonne: Steel market price [USD/tonne]
        dri_price_premium_usd_per_tonne: DRI price premium [USD/tonne]
        iron_ore_price_usd_per_tonne: Iron ore market price [USD/tonne]
        tes_utilization: TES capacity utilization [fraction]
        elec_price_usd_per_kwh: Electricity price [USD/kWh]
        heat_price_usd_per_kwh: Heat price [USD/kWh]

    Returns:
        Dictionary with revenue breakdown and economics
    """
    # DRI for external sales
    dri_to_market_tpy = total_dri_capacity_tpy - dri_to_own_eaf_tpy

    # Run DRI for total capacity
    dri = DRIReactor()
    dri_result = dri.run(dri_production_tpy=total_dri_capacity_tpy)

    # Calculate steel production from allocated DRI
    # Assume 2% loss in EAF: steel = DRI / 1.02
    steel_production_tpy = dri_to_own_eaf_tpy / 1.02

    # EAF carbon requirement
    carbon_per_tonne_steel = 25  # kg/tonne
    carbon_to_eaf_tpy = (steel_production_tpy * carbon_per_tonne_steel) / 1000

    # Graphite allocation
    h2_tpy = dri_result['mass_flows']['h2_tpy']
    graphite_total_tpy = h2_tpy * 6.0
    graphite_to_tes = graphite_total_tpy - carbon_to_eaf_tpy

    # TES economics
    tes = TESBattery(graphite_capacity_tonnes=graphite_to_tes)
    annual_throughput_mwh = tes.energy_capacity_mwh * tes_utilization
    tes_economics = tes.calculate_economics(
        annual_throughput_mwh=annual_throughput_mwh,
        electricity_price_usd_per_kwh=elec_price_usd_per_kwh,
        heat_price_usd_per_kwh=heat_price_usd_per_kwh
    )

    # Revenue streams
    steel_revenue = steel_production_tpy * steel_price_usd_per_tonne
    dri_price = iron_ore_price_usd_per_tonne + dri_price_premium_usd_per_tonne
    dri_revenue = dri_to_market_tpy * dri_price
    tes_revenue = tes_economics['annual_revenue_total_usd']
    total_revenue = steel_revenue + dri_revenue + tes_revenue

    # Costs
    iron_ore_tpy = dri_result['mass_flows']['iron_ore_tpy']
    iron_ore_cost = iron_ore_tpy * iron_ore_price_usd_per_tonne
    net_revenue = total_revenue - iron_ore_cost

    return {
        'model': 'Hybrid (Steel + DRI Sales)',
        'dri_total_tpy': total_dri_capacity_tpy,
        'dri_to_eaf_tpy': dri_to_own_eaf_tpy,
        'dri_to_market_tpy': dri_to_market_tpy,
        'steel_tpy': steel_production_tpy,
        'iron_ore_tpy': iron_ore_tpy,
        'h2_tpy': h2_tpy,
        'graphite_total_tpy': graphite_total_tpy,
        'graphite_to_eaf_tpy': carbon_to_eaf_tpy,
        'graphite_to_tes_tpy': graphite_to_tes,
        'tes_capacity_mwh': tes.energy_capacity_mwh,
        'revenue_steel_usd': steel_revenue,
        'revenue_dri_usd': dri_revenue,
        'revenue_tes_usd': tes_revenue,
        'revenue_total_usd': total_revenue,
        'cost_iron_ore_usd': iron_ore_cost,
        'net_revenue_usd': net_revenue,
        'revenue_per_tonne_product': total_revenue / (steel_production_tpy + dri_to_market_tpy),
        'tes_economics': tes_economics
    }


def compare_business_models() -> None:
    """Compare all business models side-by-side"""

    print("\n" + "="*80)
    print("  HAZER BUSINESS MODEL COMPARISON")
    print("="*80)

    # Common parameters
    tes_util = 0.50
    elec_price = 0.10
    heat_price = 0.05
    steel_price = 700  # USD/tonne
    iron_ore_price = 120  # USD/tonne
    dri_premium = 100  # USD/tonne premium over ore

    # Model 1: Integrated Steel
    print("\n" + "-"*80)
    print("MODEL 1: INTEGRATED STEEL PRODUCER")
    print("-"*80)
    m1 = calculate_model_1_integrated_steel(
        steel_production_tpy=100_000,
        steel_price_usd_per_tonne=steel_price,
        tes_utilization=tes_util,
        elec_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    print(f"Steel production:      {m1['steel_tpy']:>10,.0f} tpy")
    print(f"DRI required:          {m1['dri_tpy']:>10,.0f} tpy")
    print(f"H2 required:           {m1['h2_tpy']:>10,.0f} tpy")
    print(f"Graphite total:        {m1['graphite_total_tpy']:>10,.0f} tpy")
    print(f"  To EAF:              {m1['graphite_to_eaf_tpy']:>10,.0f} tpy ({m1['graphite_to_eaf_tpy']/m1['graphite_total_tpy']*100:>5.1f}%)")
    print(f"  To TES:              {m1['graphite_to_tes_tpy']:>10,.0f} tpy ({m1['graphite_to_tes_tpy']/m1['graphite_total_tpy']*100:>5.1f}%)")
    print(f"TES capacity:          {m1['tes_capacity_mwh']:>10,.0f} MWh")
    print(f"\nRevenue breakdown:")
    print(f"  Steel sales:         ${m1['revenue_steel_usd']:>10,.0f}")
    print(f"  TES arbitrage:       ${m1['revenue_tes_usd']:>10,.0f}")
    print(f"  TOTAL:               ${m1['revenue_total_usd']:>10,.0f}")
    print(f"\nValue per unit:")
    print(f"  Per tonne steel:     ${m1['revenue_per_tonne_steel']:>10,.2f}")
    print(f"  Per tonne graphite:  ${m1['revenue_per_tonne_graphite']:>10,.2f}")

    # Model 2: DRI Producer
    print("\n" + "-"*80)
    print("MODEL 2: DRI PRODUCER (BENEFICIATION SERVICE)")
    print("-"*80)
    m2 = calculate_model_2_dri_producer(
        dri_production_tpy=102_000,
        dri_price_premium_usd_per_tonne=dri_premium,
        iron_ore_price_usd_per_tonne=iron_ore_price,
        tes_utilization=tes_util,
        elec_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    print(f"DRI production:        {m2['dri_tpy']:>10,.0f} tpy")
    print(f"Iron ore required:     {m2['iron_ore_tpy']:>10,.0f} tpy")
    print(f"H2 required:           {m2['h2_tpy']:>10,.0f} tpy")
    print(f"Graphite total:        {m2['graphite_total_tpy']:>10,.0f} tpy")
    print(f"  To EAF:              {m2['graphite_to_eaf_tpy']:>10,.0f} tpy (NO EAF)")
    print(f"  To TES:              {m2['graphite_to_tes_tpy']:>10,.0f} tpy (100.0%)")
    print(f"TES capacity:          {m2['tes_capacity_mwh']:>10,.0f} MWh")
    print(f"\nPricing:")
    print(f"  Iron ore price:      ${iron_ore_price:>10,.0f} /tonne")
    print(f"  DRI premium:         ${dri_premium:>10,.0f} /tonne ({m2['dri_price_premium_pct']:.1f}%)")
    print(f"  DRI selling price:   ${m2['dri_price_usd_per_tonne']:>10,.0f} /tonne")
    print(f"\nRevenue breakdown:")
    print(f"  DRI sales:           ${m2['revenue_dri_usd']:>10,.0f}")
    print(f"  TES arbitrage:       ${m2['revenue_tes_usd']:>10,.0f}")
    print(f"  TOTAL:               ${m2['revenue_total_usd']:>10,.0f}")
    print(f"\nCosts:")
    print(f"  Iron ore:            ${m2['cost_iron_ore_usd']:>10,.0f}")
    print(f"\nNet revenue:           ${m2['net_revenue_usd']:>10,.0f}")
    print(f"\nValue per unit:")
    print(f"  Per tonne DRI (net): ${m2['net_revenue_per_tonne_dri']:>10,.2f}")
    print(f"  Per tonne graphite:  ${m2['revenue_per_tonne_graphite']:>10,.2f}")

    # Model 3: Hybrid
    print("\n" + "-"*80)
    print("MODEL 3: HYBRID (OWN STEEL + DRI SALES)")
    print("-"*80)
    m3 = calculate_model_3_hybrid(
        total_dri_capacity_tpy=150_000,
        dri_to_own_eaf_tpy=102_000,
        steel_price_usd_per_tonne=steel_price,
        dri_price_premium_usd_per_tonne=dri_premium,
        iron_ore_price_usd_per_tonne=iron_ore_price,
        tes_utilization=tes_util,
        elec_price_usd_per_kwh=elec_price,
        heat_price_usd_per_kwh=heat_price
    )

    print(f"DRI total capacity:    {m3['dri_total_tpy']:>10,.0f} tpy")
    print(f"  To own EAF:          {m3['dri_to_eaf_tpy']:>10,.0f} tpy")
    print(f"  To market:           {m3['dri_to_market_tpy']:>10,.0f} tpy")
    print(f"Steel production:      {m3['steel_tpy']:>10,.0f} tpy")
    print(f"Iron ore required:     {m3['iron_ore_tpy']:>10,.0f} tpy")
    print(f"H2 required:           {m3['h2_tpy']:>10,.0f} tpy")
    print(f"Graphite total:        {m3['graphite_total_tpy']:>10,.0f} tpy")
    print(f"  To EAF:              {m3['graphite_to_eaf_tpy']:>10,.0f} tpy ({m3['graphite_to_eaf_tpy']/m3['graphite_total_tpy']*100:>5.1f}%)")
    print(f"  To TES:              {m3['graphite_to_tes_tpy']:>10,.0f} tpy ({m3['graphite_to_tes_tpy']/m3['graphite_total_tpy']*100:>5.1f}%)")
    print(f"TES capacity:          {m3['tes_capacity_mwh']:>10,.0f} MWh")
    print(f"\nRevenue breakdown:")
    print(f"  Steel sales:         ${m3['revenue_steel_usd']:>10,.0f}")
    print(f"  DRI sales:           ${m3['revenue_dri_usd']:>10,.0f}")
    print(f"  TES arbitrage:       ${m3['revenue_tes_usd']:>10,.0f}")
    print(f"  TOTAL:               ${m3['revenue_total_usd']:>10,.0f}")
    print(f"\nCosts:")
    print(f"  Iron ore:            ${m3['cost_iron_ore_usd']:>10,.0f}")
    print(f"\nNet revenue:           ${m3['net_revenue_usd']:>10,.0f}")

    # Comparison summary
    print("\n" + "="*80)
    print("  SUMMARY COMPARISON")
    print("="*80)

    print(f"\n{'Model':<40s} {'Revenue':<20s} {'Net Revenue':<20s}")
    print("-"*80)
    print(f"{'1. Integrated Steel':<40s} ${m1['revenue_total_usd']:>18,.0f}  N/A (no ore cost)")
    print(f"{'2. DRI Producer':<40s} ${m2['revenue_total_usd']:>18,.0f}  ${m2['net_revenue_usd']:>18,.0f}")
    print(f"{'3. Hybrid':<40s} ${m3['revenue_total_usd']:>18,.0f}  ${m3['net_revenue_usd']:>18,.0f}")

    print(f"\n{'Model':<40s} {'TES Capacity (MWh)':<20s}")
    print("-"*80)
    print(f"{'1. Integrated Steel':<40s} {m1['tes_capacity_mwh']:>18,.0f}")
    print(f"{'2. DRI Producer':<40s} {m2['tes_capacity_mwh']:>18,.0f}")
    print(f"{'3. Hybrid':<40s} {m3['tes_capacity_mwh']:>18,.0f}")

    print("\n" + "="*80)
    print("KEY INSIGHTS:")
    print("="*80)
    print(f"• Model 2 (DRI Producer) has {m2['tes_capacity_mwh']/m1['tes_capacity_mwh']:.1f}x MORE TES capacity")
    print(f"  → {m2['graphite_total_tpy']:,.0f} tonnes graphite (100% to TES)")
    print(f"• Model 2 creates NEW MARKET: Clean hydrogen-reduced iron ore")
    print(f"• DRI premium of ${dri_premium}/tonne ({m2['dri_price_premium_pct']:.0f}%) justifiable for:")
    print(f"  - Zero coal/coke emissions")
    print(f"  - Higher purity")
    print(f"  - Decarbonized steel supply chain")
    print(f"• Model 3 (Hybrid) maximizes flexibility and diversifies revenue")

    print("\n" + "="*80)


if __name__ == "__main__":
    compare_business_models()
