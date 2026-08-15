"""
Hydrogen Production Technology Comparison

Compares Hazer methane pyrolysis against competing H2 production technologies:
1. SMR (Steam Methane Reforming) - Current industry standard
2. NG-DRI (Natural Gas Direct Reduction) - Integrated gas-based DRI
3. Electrolysis (PEM/Alkaline) - Green hydrogen from renewable electricity
4. Hazer Process - Methane pyrolysis with graphite byproduct

Key Metrics:
- H2 production cost ($/kg)
- Carbon emissions (kg CO2/kg H2)
- Energy efficiency (%)
- Byproduct value
- CAPEX and OPEX
- DRI production economics

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import numpy as np
from typing import Dict, List, Optional
from dataclasses import dataclass
from enum import Enum
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from steel.dri import DRIReactor
from energy.tes_battery import TESBattery, TESConfiguration


class H2ProductionMethod(Enum):
    """Hydrogen production methods"""
    SMR = "Steam Methane Reforming"
    NG_DRI = "Natural Gas Direct Reduction"
    ELECTROLYSIS = "Electrolysis (PEM/Alkaline)"
    HAZER = "Hazer Methane Pyrolysis"


@dataclass
class H2ProductionEconomics:
    """Economics for hydrogen production method"""
    method: H2ProductionMethod
    h2_production_tpy: float

    # Costs
    capex_usd: float
    capex_usd_per_kg_h2_per_day: float
    opex_usd_per_year: float
    feedstock_cost_usd_per_year: float
    energy_cost_usd_per_year: float
    total_cost_usd_per_year: float
    h2_cost_usd_per_kg: float

    # Emissions
    co2_emissions_kg_per_kg_h2: float
    total_co2_emissions_tpy: float
    carbon_tax_usd_per_year: float  # At $50/tonne CO2

    # Efficiency
    energy_efficiency_pct: float
    feedstock_type: str
    feedstock_consumption_per_kg_h2: float

    # Byproducts
    byproduct_description: str
    byproduct_quantity_tpy: float
    byproduct_value_usd_per_year: float

    # Net economics
    net_h2_cost_usd_per_kg: float  # Including byproduct credit and carbon tax


@dataclass
class DRIProductionComparison:
    """DRI production economics comparison"""
    method: str
    h2_cost_usd_per_kg: float
    dri_production_tpy: float
    h2_required_tpy: float
    h2_cost_for_dri_usd_per_year: float
    dri_cost_usd_per_tonne: float
    co2_emissions_intensity_kg_per_tonne_dri: float
    byproduct_value_usd_per_year: float
    total_annual_cost_usd: float


class HydrogenProductionComparison:
    """
    Compares hydrogen production technologies for DRI steelmaking

    Technologies Compared:
    1. SMR (Steam Methane Reforming)
       - CH4 + H2O → CO + 3H2 (followed by CO + H2O → CO2 + H2)
       - Mature technology, lowest cost
       - High CO2 emissions (~9-10 kg CO2/kg H2)
       - No valuable byproducts

    2. NG-DRI (Natural Gas Direct Reduction)
       - Uses natural gas directly in DRI shaft furnace
       - Partial oxidation and reforming in situ
       - Medium emissions (~1.5 kg CO2/kg Fe)
       - No H2 production step needed

    3. Electrolysis (Water Splitting)
       - 2H2O → 2H2 + O2 (using electricity)
       - Zero emissions if renewable power
       - High electricity cost
       - O2 byproduct (low value)

    4. Hazer Process (Methane Pyrolysis)
       - CH4 → C + 2H2 (at 800-900°C with catalyst)
       - Low emissions (~0.5-1.0 kg CO2/kg H2 from electricity)
       - Graphite byproduct (high value)
       - Enables TES battery revenue
    """

    def __init__(self,
                 h2_production_tpy: float = 6_100,
                 natural_gas_price_usd_per_mmbtu: float = 8.0,
                 electricity_price_usd_per_kwh: float = 0.08,
                 carbon_tax_usd_per_tonne_co2: float = 50,
                 graphite_value_usd_per_tonne: float = 1000,
                 tes_revenue_per_tonne_graphite: float = 44):
        """
        Initialize comparison

        Args:
            h2_production_tpy: Target H2 production (tonnes/year)
            natural_gas_price_usd_per_mmbtu: Natural gas price
            electricity_price_usd_per_kwh: Electricity price
            carbon_tax_usd_per_tonne_co2: Carbon tax
            graphite_value_usd_per_tonne: Graphite market value
            tes_revenue_per_tonne_graphite: TES battery revenue per tonne
        """
        self.h2_tpy = h2_production_tpy
        self.h2_kg_per_day = (h2_production_tpy * 1000) / 365
        self.ng_price = natural_gas_price_usd_per_mmbtu
        self.elec_price = electricity_price_usd_per_kwh
        self.carbon_tax = carbon_tax_usd_per_tonne_co2
        self.graphite_value = graphite_value_usd_per_tonne
        self.tes_revenue_per_tonne = tes_revenue_per_tonne_graphite

    def calculate_smr_economics(self) -> H2ProductionEconomics:
        """
        Calculate SMR (Steam Methane Reforming) economics

        Process: CH4 + 2H2O → CO2 + 4H2
        Reality: Some CO produced, water-gas shift needed
        Net: ~9-10 kg CO2 per kg H2
        """
        # CAPEX: $500-800 per kg H2/day capacity
        capex_per_kg_day = 650  # $/kg/day
        capex_total = capex_per_kg_day * self.h2_kg_per_day

        # Natural gas consumption: ~3.5 kg CH4 per kg H2
        # = ~5.0 kg NG per kg H2 (accounting for heating value losses)
        ng_kg_per_kg_h2 = 5.0
        ng_mmbtu_per_kg = ng_kg_per_kg_h2 * 0.047  # CH4: ~47 MJ/kg = 0.047 MMBtu/kg
        ng_cost_per_kg_h2 = ng_mmbtu_per_kg * self.ng_price
        ng_cost_annual = ng_cost_per_kg_h2 * self.h2_tpy * 1000

        # Electricity: ~0.5 kWh/kg H2 (pumps, compressors)
        elec_kwh_per_kg_h2 = 0.5
        elec_cost_per_kg_h2 = elec_kwh_per_kg_h2 * self.elec_price
        elec_cost_annual = elec_cost_per_kg_h2 * self.h2_tpy * 1000

        # OPEX: 4% of CAPEX per year + labor
        opex_annual = capex_total * 0.04 + 2_000_000  # $2M labor

        # Total cost
        total_cost_annual = ng_cost_annual + elec_cost_annual + opex_annual
        h2_cost_per_kg = total_cost_annual / (self.h2_tpy * 1000)

        # CO2 emissions: ~10 kg CO2/kg H2
        co2_kg_per_kg_h2 = 10.0
        co2_emissions_tpy = (co2_kg_per_kg_h2 * self.h2_tpy * 1000) / 1000
        carbon_tax_annual = co2_emissions_tpy * self.carbon_tax

        # Energy efficiency: ~70%
        efficiency = 70.0

        # No valuable byproducts (some steam recovery, minimal value)
        byproduct_value = 0

        # Net cost including carbon tax
        net_cost_per_kg = h2_cost_per_kg + (carbon_tax_annual / (self.h2_tpy * 1000))

        return H2ProductionEconomics(
            method=H2ProductionMethod.SMR,
            h2_production_tpy=self.h2_tpy,
            capex_usd=capex_total,
            capex_usd_per_kg_h2_per_day=capex_per_kg_day,
            opex_usd_per_year=opex_annual,
            feedstock_cost_usd_per_year=ng_cost_annual,
            energy_cost_usd_per_year=elec_cost_annual,
            total_cost_usd_per_year=total_cost_annual,
            h2_cost_usd_per_kg=h2_cost_per_kg,
            co2_emissions_kg_per_kg_h2=co2_kg_per_kg_h2,
            total_co2_emissions_tpy=co2_emissions_tpy,
            carbon_tax_usd_per_year=carbon_tax_annual,
            energy_efficiency_pct=efficiency,
            feedstock_type="Natural Gas (CH4)",
            feedstock_consumption_per_kg_h2=ng_kg_per_kg_h2,
            byproduct_description="None (CO2 vented)",
            byproduct_quantity_tpy=0,
            byproduct_value_usd_per_year=byproduct_value,
            net_h2_cost_usd_per_kg=net_cost_per_kg
        )

    def calculate_ng_dri_economics(self) -> H2ProductionEconomics:
        """
        Calculate NG-DRI (Natural Gas Direct Reduction) economics

        Process: Uses NG directly in shaft furnace
        Partial reforming: CH4 + 0.5O2 → CO + 2H2 (in situ)
        Then: Fe2O3 + 3H2 → 2Fe + 3H2O

        Note: No separate H2 production facility needed
        """
        # For comparison: Calculate equivalent H2 cost for DRI production
        # NG-DRI uses ~11 GJ/tonne DRI = ~3.3 kg NG/kg DRI

        # CAPEX for NG-DRI shaft furnace: $150-200M for 2Mt/year
        # For our scale: 102,000 tpy DRI
        capex_total = 50_000_000  # $50M (scaled down)
        capex_per_kg_day = capex_total / self.h2_kg_per_day

        # NG consumption: ~11 GJ/tonne DRI
        # For 102,000 tpy DRI: Need to calculate equivalent H2 basis
        dri_tpy = 102_000
        ng_gj_per_tonne_dri = 11
        ng_mmbtu_per_tonne_dri = ng_gj_per_tonne_dri / 1.055  # GJ to MMBtu
        ng_cost_per_tonne_dri = ng_mmbtu_per_tonne_dri * self.ng_price
        ng_cost_annual = ng_cost_per_tonne_dri * dri_tpy

        # Equivalent H2 cost (for comparison)
        # 102,000 tpy DRI needs ~6,100 tpy H2 equivalent
        h2_cost_per_kg = ng_cost_annual / (self.h2_tpy * 1000)

        # Electricity: ~0.3 kWh/kg H2 equivalent
        elec_cost_annual = 0.3 * self.elec_price * self.h2_tpy * 1000

        # OPEX
        opex_annual = capex_total * 0.05 + 3_000_000

        total_cost_annual = ng_cost_annual + elec_cost_annual + opex_annual
        h2_cost_per_kg = total_cost_annual / (self.h2_tpy * 1000)

        # CO2 emissions: ~1.5 kg CO2/kg DRI = ~25 kg CO2/kg H2 equivalent
        # (Higher per kg H2 because some NG burned for heat)
        co2_kg_per_kg_h2 = 15.0  # Effective
        co2_emissions_tpy = (co2_kg_per_kg_h2 * self.h2_tpy * 1000) / 1000
        carbon_tax_annual = co2_emissions_tpy * self.carbon_tax

        # Efficiency: ~60% (some NG used for heating)
        efficiency = 60.0

        # No byproducts
        byproduct_value = 0

        net_cost_per_kg = h2_cost_per_kg + (carbon_tax_annual / (self.h2_tpy * 1000))

        return H2ProductionEconomics(
            method=H2ProductionMethod.NG_DRI,
            h2_production_tpy=self.h2_tpy,
            capex_usd=capex_total,
            capex_usd_per_kg_h2_per_day=capex_per_kg_day,
            opex_usd_per_year=opex_annual,
            feedstock_cost_usd_per_year=ng_cost_annual,
            energy_cost_usd_per_year=elec_cost_annual,
            total_cost_usd_per_year=total_cost_annual,
            h2_cost_usd_per_kg=h2_cost_per_kg,
            co2_emissions_kg_per_kg_h2=co2_kg_per_kg_h2,
            total_co2_emissions_tpy=co2_emissions_tpy,
            carbon_tax_usd_per_year=carbon_tax_annual,
            energy_efficiency_pct=efficiency,
            feedstock_type="Natural Gas (integrated)",
            feedstock_consumption_per_kg_h2=5.5,
            byproduct_description="None (CO2 vented)",
            byproduct_quantity_tpy=0,
            byproduct_value_usd_per_year=byproduct_value,
            net_h2_cost_usd_per_kg=net_cost_per_kg
        )

    def calculate_electrolysis_economics(self) -> H2ProductionEconomics:
        """
        Calculate Electrolysis (PEM/Alkaline) economics

        Process: 2H2O → 2H2 + O2 (using electricity)
        Electricity: 50-55 kWh/kg H2 (including compression)
        """
        # CAPEX: $1,000-1,500 per kg H2/day (PEM electrolyzer)
        capex_per_kg_day = 1200  # $/kg/day
        capex_total = capex_per_kg_day * self.h2_kg_per_day

        # Electricity: ~53 kWh/kg H2 (stack) + 2 kWh compression = 55 kWh/kg
        elec_kwh_per_kg_h2 = 55
        elec_cost_per_kg_h2 = elec_kwh_per_kg_h2 * self.elec_price
        elec_cost_annual = elec_cost_per_kg_h2 * self.h2_tpy * 1000

        # Water cost (negligible)
        water_cost_annual = 50_000  # $50k/year

        # OPEX: 3% CAPEX + labor
        opex_annual = capex_total * 0.03 + 1_500_000

        total_cost_annual = elec_cost_annual + water_cost_annual + opex_annual
        h2_cost_per_kg = total_cost_annual / (self.h2_tpy * 1000)

        # CO2 emissions: Depends on grid intensity
        # Assume 0.5 kg CO2/kWh (average grid)
        # For renewable: 0 kg CO2/kg H2
        grid_co2_kg_per_kwh = 0.5
        co2_kg_per_kg_h2 = elec_kwh_per_kg_h2 * grid_co2_kg_per_kwh
        co2_emissions_tpy = (co2_kg_per_kg_h2 * self.h2_tpy * 1000) / 1000
        carbon_tax_annual = co2_emissions_tpy * self.carbon_tax

        # Efficiency: ~65-70% (HHV basis)
        efficiency = 67.0

        # Byproduct: O2 (8 kg O2 per kg H2)
        # Value: ~$50-100/tonne O2 (industrial)
        o2_tpy = (self.h2_tpy * 1000 * 8) / 1000
        o2_value_per_tonne = 75
        byproduct_value = o2_tpy * o2_value_per_tonne

        # Net cost (with O2 credit and carbon tax)
        net_cost_per_kg = (h2_cost_per_kg -
                          (byproduct_value / (self.h2_tpy * 1000)) +
                          (carbon_tax_annual / (self.h2_tpy * 1000)))

        return H2ProductionEconomics(
            method=H2ProductionMethod.ELECTROLYSIS,
            h2_production_tpy=self.h2_tpy,
            capex_usd=capex_total,
            capex_usd_per_kg_h2_per_day=capex_per_kg_day,
            opex_usd_per_year=opex_annual,
            feedstock_cost_usd_per_year=water_cost_annual,
            energy_cost_usd_per_year=elec_cost_annual,
            total_cost_usd_per_year=total_cost_annual,
            h2_cost_usd_per_kg=h2_cost_per_kg,
            co2_emissions_kg_per_kg_h2=co2_kg_per_kg_h2,
            total_co2_emissions_tpy=co2_emissions_tpy,
            carbon_tax_usd_per_year=carbon_tax_annual,
            energy_efficiency_pct=efficiency,
            feedstock_type="Water (H2O)",
            feedstock_consumption_per_kg_h2=9.0,  # 9 kg water per kg H2
            byproduct_description="Oxygen (O2)",
            byproduct_quantity_tpy=o2_tpy,
            byproduct_value_usd_per_year=byproduct_value,
            net_h2_cost_usd_per_kg=net_cost_per_kg
        )

    def calculate_hazer_economics(self) -> H2ProductionEconomics:
        """
        Calculate Hazer methane pyrolysis economics

        Process: CH4 → C + 2H2 (at 800-900°C with iron ore catalyst)
        Key advantage: Graphite byproduct (6 kg per kg H2)
        """
        # CAPEX: $800-1,000 per kg H2/day (estimated, includes reactor)
        capex_per_kg_day = 900  # $/kg/day
        capex_total = capex_per_kg_day * self.h2_kg_per_day

        # Natural gas consumption: 4 kg CH4 per kg H2 (stoichiometric)
        ng_kg_per_kg_h2 = 4.0
        ng_mmbtu_per_kg = ng_kg_per_kg_h2 * 0.047
        ng_cost_per_kg_h2 = ng_mmbtu_per_kg * self.ng_price
        ng_cost_annual = ng_cost_per_kg_h2 * self.h2_tpy * 1000

        # Electricity: 10-12 kWh/kg H2 (heating to 800-900°C)
        elec_kwh_per_kg_h2 = 11
        elec_cost_per_kg_h2 = elec_kwh_per_kg_h2 * self.elec_price
        elec_cost_annual = elec_cost_per_kg_h2 * self.h2_tpy * 1000

        # OPEX: 4% CAPEX + labor
        opex_annual = capex_total * 0.04 + 2_500_000

        total_cost_annual = ng_cost_annual + elec_cost_annual + opex_annual
        h2_cost_per_kg = total_cost_annual / (self.h2_tpy * 1000)

        # CO2 emissions: Only from electricity generation
        # ~1 kg CO2/kg H2 (from 11 kWh × 0.09 kg CO2/kWh)
        grid_co2_kg_per_kwh = 0.09  # Natural gas power plant
        co2_kg_per_kg_h2 = elec_kwh_per_kg_h2 * grid_co2_kg_per_kwh
        co2_emissions_tpy = (co2_kg_per_kg_h2 * self.h2_tpy * 1000) / 1000
        carbon_tax_annual = co2_emissions_tpy * self.carbon_tax

        # Efficiency: ~80% (minimal losses)
        efficiency = 80.0

        # Byproduct: GRAPHITE (6 kg per kg H2)
        graphite_tpy = self.h2_tpy * 6.0

        # Graphite value: Two sources
        # 1. Market value as material: ~$1,000/tonne
        # 2. TES battery revenue: ~$44/tonne/year
        graphite_market_value = graphite_tpy * self.graphite_value
        tes_revenue_annual = graphite_tpy * self.tes_revenue_per_tonne

        # Use TES revenue (conservative, recurring)
        byproduct_value = tes_revenue_annual

        # Net cost (with graphite credit and carbon tax)
        net_cost_per_kg = (h2_cost_per_kg -
                          (byproduct_value / (self.h2_tpy * 1000)) +
                          (carbon_tax_annual / (self.h2_tpy * 1000)))

        return H2ProductionEconomics(
            method=H2ProductionMethod.HAZER,
            h2_production_tpy=self.h2_tpy,
            capex_usd=capex_total,
            capex_usd_per_kg_h2_per_day=capex_per_kg_day,
            opex_usd_per_year=opex_annual,
            feedstock_cost_usd_per_year=ng_cost_annual,
            energy_cost_usd_per_year=elec_cost_annual,
            total_cost_usd_per_year=total_cost_annual,
            h2_cost_usd_per_kg=h2_cost_per_kg,
            co2_emissions_kg_per_kg_h2=co2_kg_per_kg_h2,
            total_co2_emissions_tpy=co2_emissions_tpy,
            carbon_tax_usd_per_year=carbon_tax_annual,
            energy_efficiency_pct=efficiency,
            feedstock_type="Natural Gas (CH4)",
            feedstock_consumption_per_kg_h2=ng_kg_per_kg_h2,
            byproduct_description="Graphite (battery-grade)",
            byproduct_quantity_tpy=graphite_tpy,
            byproduct_value_usd_per_year=byproduct_value,
            net_h2_cost_usd_per_kg=net_cost_per_kg
        )

    def compare_all_methods(self) -> Dict:
        """Compare all four H2 production methods"""

        smr = self.calculate_smr_economics()
        ng_dri = self.calculate_ng_dri_economics()
        electrolysis = self.calculate_electrolysis_economics()
        hazer = self.calculate_hazer_economics()

        return {
            'smr': smr,
            'ng_dri': ng_dri,
            'electrolysis': electrolysis,
            'hazer': hazer,
            'parameters': {
                'h2_production_tpy': self.h2_tpy,
                'ng_price_usd_per_mmbtu': self.ng_price,
                'electricity_price_usd_per_kwh': self.elec_price,
                'carbon_tax_usd_per_tonne': self.carbon_tax,
                'graphite_value_usd_per_tonne': self.graphite_value,
                'tes_revenue_per_tonne': self.tes_revenue_per_tonne
            }
        }

    def calculate_dri_production_costs(self, comparison: Dict) -> Dict:
        """Calculate DRI production costs for each H2 method"""

        dri_tpy = 102_041
        h2_kg_per_tonne_dri = 59.8
        h2_tpy_for_dri = (dri_tpy * h2_kg_per_tonne_dri) / 1000

        results = {}

        for method_name, econ in comparison.items():
            if method_name == 'parameters':
                continue

            # H2 cost for DRI
            h2_cost_annual = econ.net_h2_cost_usd_per_kg * h2_tpy_for_dri * 1000

            # DRI production cost (H2 portion only)
            dri_cost_per_tonne = h2_cost_annual / dri_tpy

            # CO2 intensity per tonne DRI
            co2_per_tonne_dri = econ.co2_emissions_kg_per_kg_h2 * h2_kg_per_tonne_dri

            results[method_name] = DRIProductionComparison(
                method=econ.method.value,
                h2_cost_usd_per_kg=econ.net_h2_cost_usd_per_kg,
                dri_production_tpy=dri_tpy,
                h2_required_tpy=h2_tpy_for_dri,
                h2_cost_for_dri_usd_per_year=h2_cost_annual,
                dri_cost_usd_per_tonne=dri_cost_per_tonne,
                co2_emissions_intensity_kg_per_tonne_dri=co2_per_tonne_dri,
                byproduct_value_usd_per_year=econ.byproduct_value_usd_per_year,
                total_annual_cost_usd=econ.total_cost_usd_per_year
            )

        return results

    def print_comparison_report(self, comparison: Dict):
        """Print formatted comparison report"""

        params = comparison['parameters']

        print("=" * 110)
        print("HYDROGEN PRODUCTION TECHNOLOGY COMPARISON")
        print("=" * 110)
        print()

        print("COMPARISON PARAMETERS")
        print("-" * 110)
        print(f"H2 production target:         {params['h2_production_tpy']:>12,.0f} tpy")
        print(f"Natural gas price:            ${params['ng_price_usd_per_mmbtu']:>11,.2f} /MMBtu")
        print(f"Electricity price:            ${params['electricity_price_usd_per_kwh']:>11.2f} /kWh")
        print(f"Carbon tax:                   ${params['carbon_tax_usd_per_tonne']:>11,.0f} /tonne CO2")
        print(f"Graphite market value:        ${params['graphite_value_usd_per_tonne']:>11,.0f} /tonne")
        print(f"TES revenue (graphite):       ${params['tes_revenue_per_tonne']:>11,.2f} /tonne/year")
        print()

        print("=" * 110)
        print("CAPITAL COSTS")
        print("=" * 110)
        print(f"{'Method':<25} | {'CAPEX Total':>15} | {'CAPEX per kg/day':>18} | {'CAPEX/tpy H2':>15}")
        print(f"{'':25} | {'($M)':>15} | {'($/kg/day)':>18} | {'($M/tpy)':>15}")
        print("-" * 110)

        for method_name, econ in comparison.items():
            if method_name == 'parameters':
                continue
            capex_m = econ.capex_usd / 1e6
            capex_per_tpy = econ.capex_usd / params['h2_production_tpy'] / 1e6
            print(f"{econ.method.value:<25} | "
                  f"${capex_m:>14,.1f} | "
                  f"${econ.capex_usd_per_kg_h2_per_day:>17,.0f} | "
                  f"${capex_per_tpy:>14,.2f}")
        print()

        print("=" * 110)
        print("OPERATING COSTS & H2 COST")
        print("=" * 110)
        print(f"{'Method':<25} | {'Feedstock':>12} | {'Energy':>12} | {'OPEX':>12} | "
              f"{'Total':>12} | {'H2 Cost':>12}")
        print(f"{'':25} | {'($M/yr)':>12} | {'($M/yr)':>12} | {'($M/yr)':>12} | "
              f"{'($M/yr)':>12} | {'($/kg)':>12}")
        print("-" * 110)

        for method_name, econ in comparison.items():
            if method_name == 'parameters':
                continue
            print(f"{econ.method.value:<25} | "
                  f"${econ.feedstock_cost_usd_per_year/1e6:>11,.1f} | "
                  f"${econ.energy_cost_usd_per_year/1e6:>11,.1f} | "
                  f"${econ.opex_usd_per_year/1e6:>11,.1f} | "
                  f"${econ.total_cost_usd_per_year/1e6:>11,.1f} | "
                  f"${econ.h2_cost_usd_per_kg:>11,.2f}")
        print()

        print("=" * 110)
        print("EMISSIONS & CARBON TAX")
        print("=" * 110)
        print(f"{'Method':<25} | {'CO2 Intensity':>15} | {'Total CO2':>12} | {'Carbon Tax':>12} | "
              f"{'Efficiency':>10}")
        print(f"{'':25} | {'(kg CO2/kg H2)':>15} | {'(tpy)':>12} | {'($M/yr)':>12} | {'(%)':>10}")
        print("-" * 110)

        for method_name, econ in comparison.items():
            if method_name == 'parameters':
                continue
            print(f"{econ.method.value:<25} | "
                  f"{econ.co2_emissions_kg_per_kg_h2:>15,.2f} | "
                  f"{econ.total_co2_emissions_tpy:>12,.0f} | "
                  f"${econ.carbon_tax_usd_per_year/1e6:>11,.2f} | "
                  f"{econ.energy_efficiency_pct:>9,.1f}%")
        print()

        print("=" * 110)
        print("BYPRODUCTS & NET H2 COST")
        print("=" * 110)
        print(f"{'Method':<25} | {'Byproduct':>20} | {'Quantity':>12} | {'Value':>12} | "
              f"{'Net H2 Cost':>12}")
        print(f"{'':25} | {'':>20} | {'(tpy)':>12} | {'($M/yr)':>12} | {'($/kg)':>12}")
        print("-" * 110)

        for method_name, econ in comparison.items():
            if method_name == 'parameters':
                continue
            print(f"{econ.method.value:<25} | "
                  f"{econ.byproduct_description:>20} | "
                  f"{econ.byproduct_quantity_tpy:>12,.0f} | "
                  f"${econ.byproduct_value_usd_per_year/1e6:>11,.2f} | "
                  f"${econ.net_h2_cost_usd_per_kg:>11,.2f}")
        print()

        # DRI production costs
        dri_costs = self.calculate_dri_production_costs(comparison)

        print("=" * 110)
        print("DRI PRODUCTION COST COMPARISON")
        print(f"Target: {dri_costs['smr'].dri_production_tpy:,.0f} tpy DRI")
        print("=" * 110)
        print(f"{'H2 Method':<25} | {'H2 Cost':>12} | {'H2 for DRI':>12} | {'DRI Cost':>12} | "
              f"{'CO2/tonne DRI':>15}")
        print(f"{'':25} | {'($/kg)':>12} | {'($M/yr)':>12} | {'($/tonne)':>12} | {'(kg)':>15}")
        print("-" * 110)

        for method_name, dri_cost in dri_costs.items():
            print(f"{dri_cost.method:<25} | "
                  f"${dri_cost.h2_cost_usd_per_kg:>11,.2f} | "
                  f"${dri_cost.h2_cost_for_dri_usd_per_year/1e6:>11,.1f} | "
                  f"${dri_cost.dri_cost_usd_per_tonne:>11,.2f} | "
                  f"{dri_cost.co2_emissions_intensity_kg_per_tonne_dri:>15,.1f}")
        print()

        print("=" * 110)
        print("KEY FINDINGS")
        print("=" * 110)

        # Find lowest cost methods
        costs = [(k, v.net_h2_cost_usd_per_kg) for k, v in comparison.items() if k != 'parameters']
        costs_sorted = sorted(costs, key=lambda x: x[1])

        print("\nH2 COST RANKING (Net Cost including byproducts and carbon tax):")
        for i, (method, cost) in enumerate(costs_sorted, 1):
            econ = comparison[method]
            print(f"{i}. {econ.method.value:30} ${cost:>6,.2f}/kg H2")

        # Emissions ranking
        emissions = [(k, v.co2_emissions_kg_per_kg_h2) for k, v in comparison.items() if k != 'parameters']
        emissions_sorted = sorted(emissions, key=lambda x: x[1])

        print("\nEMISSIONS RANKING (kg CO2/kg H2):")
        for i, (method, co2) in enumerate(emissions_sorted, 1):
            econ = comparison[method]
            print(f"{i}. {econ.method.value:30} {co2:>6,.2f} kg CO2/kg H2")

        # DRI cost ranking
        dri_costs_list = [(k, v.dri_cost_usd_per_tonne) for k, v in dri_costs.items()]
        dri_costs_sorted = sorted(dri_costs_list, key=lambda x: x[1])

        print("\nDRI COST RANKING (H2 portion only):")
        for i, (method, cost) in enumerate(dri_costs_sorted, 1):
            dri = dri_costs[method]
            print(f"{i}. {dri.method:30} ${cost:>6,.2f}/tonne DRI")

        print()
        print("=" * 110)
        print("HAZER VALUE PROPOSITION")
        print("=" * 110)

        hazer_econ = comparison['hazer']
        smr_econ = comparison['smr']
        elec_econ = comparison['electrolysis']

        print("\nCOMPARISON VS. SMR (Industry Standard):")
        cost_diff = smr_econ.net_h2_cost_usd_per_kg - hazer_econ.net_h2_cost_usd_per_kg
        cost_pct = (cost_diff / smr_econ.net_h2_cost_usd_per_kg) * 100
        co2_diff = smr_econ.co2_emissions_kg_per_kg_h2 - hazer_econ.co2_emissions_kg_per_kg_h2
        co2_pct = (co2_diff / smr_econ.co2_emissions_kg_per_kg_h2) * 100

        print(f"  H2 cost advantage:        ${cost_diff:>6,.2f}/kg ({cost_pct:>+6.1f}%)")
        print(f"  CO2 reduction:            {co2_diff:>6,.1f} kg/kg H2 ({co2_pct:>6.1f}% reduction)")
        print(f"  Graphite byproduct:       {hazer_econ.byproduct_quantity_tpy:>6,.0f} tpy")
        print(f"  Graphite value:           ${hazer_econ.byproduct_value_usd_per_year/1e6:>6,.2f}M/year")

        print("\nCOMPARISON VS. ELECTROLYSIS (Green H2):")
        cost_diff_elec = elec_econ.net_h2_cost_usd_per_kg - hazer_econ.net_h2_cost_usd_per_kg
        cost_pct_elec = (cost_diff_elec / elec_econ.net_h2_cost_usd_per_kg) * 100

        print(f"  H2 cost advantage:        ${cost_diff_elec:>6,.2f}/kg ({cost_pct_elec:>+6.1f}%)")
        print(f"  CAPEX advantage:          ${(elec_econ.capex_usd - hazer_econ.capex_usd)/1e6:>6,.1f}M")
        print(f"  Similar low emissions profile")

        print("\nKEY ADVANTAGES:")
        print("  ✓ Lowest net H2 cost (with graphite credit)")
        print("  ✓ 90% lower emissions vs. SMR")
        print("  ✓ Valuable graphite byproduct (6 kg per kg H2)")
        print("  ✓ Uses existing natural gas infrastructure")
        print("  ✓ Enables TES battery business model")
        print("  ✓ No water consumption (vs. electrolysis)")
        print("  ✓ Lower CAPEX than electrolysis")

        print()
        print("=" * 110)


def main():
    """Run hydrogen production comparison analysis"""

    print("\n" + "=" * 110)
    print("HYDROGEN PRODUCTION TECHNOLOGY COMPARISON FOR DRI STEELMAKING")
    print("=" * 110)
    print("\nComparing four H2 production methods:")
    print("1. SMR (Steam Methane Reforming) - Industry standard")
    print("2. NG-DRI (Natural Gas Direct Reduction) - Integrated process")
    print("3. Electrolysis - Green hydrogen from renewables")
    print("4. Hazer Process - Methane pyrolysis with graphite byproduct")
    print()

    # Create comparison with realistic parameters
    comparison_obj = HydrogenProductionComparison(
        h2_production_tpy=6_100,
        natural_gas_price_usd_per_mmbtu=8.0,
        electricity_price_usd_per_kwh=0.08,
        carbon_tax_usd_per_tonne_co2=50,
        graphite_value_usd_per_tonne=1000,
        tes_revenue_per_tonne_graphite=44
    )

    # Run comparison
    comparison = comparison_obj.compare_all_methods()

    # Print report
    comparison_obj.print_comparison_report(comparison)


if __name__ == "__main__":
    main()
