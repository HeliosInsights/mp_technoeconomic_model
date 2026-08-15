"""
Economic Analysis Module

Calculates:
- LCOH (Levelized Cost of Hydrogen)
- LCOP (Levelized Cost of Product - e.g., steel)
- NPV, IRR, payback period
- Annualized costs
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Union
from dataclasses import dataclass

try:
    import numpy_financial as npf
    _HAS_NPF = True
except ImportError:
    npf = None
    _HAS_NPF = False


@dataclass
class FinancialParameters:
    """Standard financial parameters for TEA"""
    discount_rate: float = 0.08  # WACC / discount rate (8%)
    project_life_years: int = 20
    depreciation_years: int = 10
    tax_rate: float = 0.30
    inflation_rate: float = 0.02


class Economics:
    """
    General economics calculator for techno-economic analysis
    """

    def __init__(self, financial_params: Optional[FinancialParameters] = None):
        self.params = financial_params or FinancialParameters()

    def annuity_factor(self, discount_rate: Optional[float] = None,
                      years: Optional[int] = None) -> float:
        """
        Calculate capital recovery factor (annuity factor)

        CRF = r(1+r)^n / ((1+r)^n - 1)

        Args:
            discount_rate: Override default discount rate
            years: Override default project life

        Returns:
            Annuity factor
        """
        r = discount_rate if discount_rate is not None else self.params.discount_rate
        n = years if years is not None else self.params.project_life_years

        if r == 0:
            return 1 / n

        return r * (1 + r)**n / ((1 + r)**n - 1)

    def annualized_capex(self, total_capex: float,
                        discount_rate: Optional[float] = None,
                        years: Optional[int] = None) -> float:
        """
        Convert total CAPEX to annualized cost

        Args:
            total_capex: Total capital expenditure (USD)
            discount_rate: Override default discount rate
            years: Override default project life

        Returns:
            Annualized CAPEX (USD/year)
        """
        crf = self.annuity_factor(discount_rate, years)
        return total_capex * crf

    def npv(self, cashflows: List[float], discount_rate: Optional[float] = None) -> float:
        """
        Calculate Net Present Value

        Args:
            cashflows: List of annual cashflows (year 0 = initial investment, typically negative)
            discount_rate: Override default discount rate

        Returns:
            NPV in USD
        """
        r = discount_rate if discount_rate is not None else self.params.discount_rate

        npv = 0
        for t, cf in enumerate(cashflows):
            npv += cf / (1 + r)**t

        return npv

    def irr(self, cashflows: List[float], guess: float = 0.1) -> float:
        """
        Calculate Internal Rate of Return

        Uses Newton-Raphson method to find IRR

        Args:
            cashflows: List of annual cashflows
            guess: Initial guess for IRR

        Returns:
            IRR as decimal (e.g., 0.12 = 12%). May return NaN if the
            cashflow stream has no valid IRR.
        """
        if _HAS_NPF:
            result = npf.irr(cashflows)
            if result is None or (isinstance(result, float) and np.isnan(result)):
                return self._irr_newton(cashflows, guess)
            return float(result)
        return self._irr_newton(cashflows, guess)

    def _irr_newton(self, cashflows: List[float], guess: float = 0.1, tol: float = 1e-6, max_iter: int = 100) -> float:
        """Newton-Raphson IRR calculation (fallback)"""
        r = guess

        for i in range(max_iter):
            # NPV
            npv = sum(cf / (1 + r)**t for t, cf in enumerate(cashflows))

            # Derivative of NPV
            dnpv = sum(-t * cf / (1 + r)**(t + 1) for t, cf in enumerate(cashflows))

            if abs(dnpv) < 1e-10:
                break

            r_new = r - npv / dnpv

            if abs(r_new - r) < tol:
                return r_new

            r = r_new

        return r

    def payback_period(self, cashflows: List[float]) -> float:
        """
        Calculate simple payback period

        Args:
            cashflows: List of annual cashflows

        Returns:
            Payback period in years (fractional)
        """
        cumulative = 0
        initial_investment = abs(cashflows[0])

        for t, cf in enumerate(cashflows[1:], start=1):
            cumulative += cf
            if cumulative >= initial_investment:
                # Interpolate for fractional year
                prev_cumulative = cumulative - cf
                fraction = (initial_investment - prev_cumulative) / cf
                return t - 1 + fraction

        return float('inf')  # Never pays back

    def discounted_payback_period(self, cashflows: List[float],
                                 discount_rate: Optional[float] = None) -> float:
        """
        Calculate discounted payback period

        Args:
            cashflows: List of annual cashflows
            discount_rate: Override default discount rate

        Returns:
            Discounted payback period in years
        """
        r = discount_rate if discount_rate is not None else self.params.discount_rate
        cumulative = 0
        initial_investment = abs(cashflows[0])

        for t, cf in enumerate(cashflows[1:], start=1):
            discounted_cf = cf / (1 + r)**t
            cumulative += discounted_cf

            if cumulative >= initial_investment:
                prev_cumulative = cumulative - discounted_cf
                fraction = (initial_investment - prev_cumulative) / discounted_cf
                return t - 1 + fraction

        return float('inf')


class LCOH:
    """
    Levelized Cost of Hydrogen Calculator

    Following methodology from Lumbers et al. and industry standard practices
    """

    def __init__(self, financial_params: Optional[FinancialParameters] = None):
        self.params = financial_params or FinancialParameters()
        self.econ = Economics(self.params)

    def calculate(self,
                 capex: float,  # Total CAPEX (USD)
                 fixed_opex_annual: float,  # Fixed OPEX (USD/year)
                 variable_opex_per_kg: float,  # Variable OPEX (USD/kg H2)
                 h2_production_annual: float,  # H2 production (kg/year)
                 byproduct_revenue_annual: float = 0,  # Revenue from byproducts (USD/year)
                 carbon_credit_annual: float = 0,  # Carbon credits (USD/year)
                 discount_rate: Optional[float] = None) -> Dict[str, float]:
        """
        Calculate LCOH with detailed breakdown

        Args:
            capex: Total capital expenditure
            fixed_opex_annual: Annual fixed operating costs
            variable_opex_per_kg: Variable costs per kg H2
            h2_production_annual: Annual H2 production in kg
            byproduct_revenue_annual: Annual revenue from byproducts (e.g., graphite)
            carbon_credit_annual: Annual carbon credit revenue
            discount_rate: Override default discount rate

        Returns:
            Dictionary with LCOH breakdown
        """
        r = discount_rate if discount_rate is not None else self.params.discount_rate

        # Annualized CAPEX
        annualized_capex = self.econ.annualized_capex(capex, r)

        # Total annual costs
        total_annual_cost = (annualized_capex +
                            fixed_opex_annual +
                            variable_opex_per_kg * h2_production_annual)

        # Net cost (after revenues)
        net_annual_cost = (total_annual_cost -
                          byproduct_revenue_annual -
                          carbon_credit_annual)

        # LCOH — floored at 0: credits can never make H2 a liability to sell
        lcoh = max(0.0, net_annual_cost / h2_production_annual)

        # Breakdown (individual components kept raw — negative credits are valid for display)
        lcoh_capex = annualized_capex / h2_production_annual
        lcoh_fixed_opex = fixed_opex_annual / h2_production_annual
        lcoh_variable_opex = variable_opex_per_kg
        lcoh_byproduct_credit = -byproduct_revenue_annual / h2_production_annual
        lcoh_carbon_credit = -carbon_credit_annual / h2_production_annual

        return {
            'lcoh_total_usd_per_kg': lcoh,
            'lcoh_capex_component': lcoh_capex,
            'lcoh_fixed_opex_component': lcoh_fixed_opex,
            'lcoh_variable_opex_component': lcoh_variable_opex,
            'lcoh_byproduct_credit': lcoh_byproduct_credit,
            'lcoh_carbon_credit': lcoh_carbon_credit,
            'annualized_capex_usd': annualized_capex,
            'total_annual_cost_usd': total_annual_cost,
            'net_annual_cost_usd': net_annual_cost,
            'annual_h2_production_kg': h2_production_annual
        }


class LCOP:
    """
    Levelized Cost of Product Calculator
    (e.g., steel, ammonia, methanol)
    """

    def __init__(self, financial_params: Optional[FinancialParameters] = None):
        self.params = financial_params or FinancialParameters()
        self.econ = Economics(self.params)

    def calculate_steel(self,
                       h2_supply_cost: float,  # USD/kg H2
                       h2_per_tonne_steel: float,  # kg H2/t steel
                       plant_capex: float,  # Total plant CAPEX (USD)
                       plant_capacity_annual: float,  # tonnes steel/year
                       fixed_opex_annual: float,  # Fixed OPEX (USD/year)
                       variable_opex_per_tonne: float,  # Variable OPEX (USD/t steel)
                       iron_ore_cost: float,  # USD/t ore
                       ore_per_tonne_steel: float,  # tonnes ore/t steel
                       electricity_cost: float,  # USD/MWh
                       electricity_per_tonne: float,  # MWh/t steel
                       carbon_fines_cost: float = 0,  # USD/kg
                       carbon_fines_per_tonne: float = 0,  # kg/t steel (typically 20)
                       graphite_credit: float = 0,  # USD/t steel (if internal supply)
                       discount_rate: Optional[float] = None) -> Dict[str, float]:
        """
        Calculate LCOP for steel production

        Args:
            h2_supply_cost: Cost of hydrogen supply
            h2_per_tonne_steel: H2 requirement per tonne of steel
            plant_capex: Total steel plant CAPEX
            plant_capacity_annual: Annual steel production capacity
            fixed_opex_annual: Annual fixed operating costs
            variable_opex_per_tonne: Variable costs per tonne steel
            iron_ore_cost: Iron ore price
            ore_per_tonne_steel: Ore consumption per tonne steel
            electricity_cost: Electricity price
            electricity_per_tonne: Electricity consumption per tonne steel
            carbon_fines_cost: Carbon fines price (if not supplied internally)
            carbon_fines_per_tonne: Carbon fines requirement
            graphite_credit: Credit from internal graphite supply
            discount_rate: Override default discount rate

        Returns:
            Dictionary with LCOP breakdown
        """
        r = discount_rate if discount_rate is not None else self.params.discount_rate

        # Annualized CAPEX
        annualized_capex = self.econ.annualized_capex(plant_capex, r)

        # Cost components per tonne
        h2_cost_per_tonne = h2_supply_cost * h2_per_tonne_steel
        ore_cost_per_tonne = iron_ore_cost * ore_per_tonne_steel
        electricity_cost_per_tonne = electricity_cost * electricity_per_tonne
        carbon_cost_per_tonne = carbon_fines_cost * carbon_fines_per_tonne

        # Total variable cost per tonne
        variable_cost_per_tonne = (h2_cost_per_tonne +
                                  ore_cost_per_tonne +
                                  electricity_cost_per_tonne +
                                  carbon_cost_per_tonne +
                                  variable_opex_per_tonne -
                                  graphite_credit)

        # Fixed cost per tonne
        fixed_cost_per_tonne = (annualized_capex + fixed_opex_annual) / plant_capacity_annual

        # Total LCOP
        lcop = fixed_cost_per_tonne + variable_cost_per_tonne

        return {
            'lcop_total_usd_per_tonne': lcop,
            'lcop_capex_component': annualized_capex / plant_capacity_annual,
            'lcop_fixed_opex_component': fixed_opex_annual / plant_capacity_annual,
            'lcop_h2_component': h2_cost_per_tonne,
            'lcop_ore_component': ore_cost_per_tonne,
            'lcop_electricity_component': electricity_cost_per_tonne,
            'lcop_carbon_component': carbon_cost_per_tonne,
            'lcop_variable_opex_component': variable_opex_per_tonne,
            'lcop_graphite_credit': -graphite_credit,
            'annual_production_tonnes': plant_capacity_annual,
            'annualized_capex_usd': annualized_capex
        }


class GraphiteLedger:
    """
    Tracks graphite allocation and valuation across different uses

    Based on the conversation: graphite can be used for:
    1. EAF slag foaming (~20 kg/t steel)
    2. Electrode replacement (~1.8 kg/t steel)
    3. Thermal battery storage
    4. Market sale (battery-grade, commodity, specialty)
    """

    def __init__(self, total_graphite_flow_kg_per_h: float):
        """
        Initialize graphite ledger

        Args:
            total_graphite_flow_kg_per_h: Total graphite production rate (kg/h)
        """
        self.total_flow = total_graphite_flow_kg_per_h
        self.allocations = {}
        self.remaining = total_graphite_flow_kg_per_h

    def allocate(self,
                use: str,
                quantity_kg_per_h: float,
                unit_value: float = 0,  # USD/kg
                description: str = "") -> None:
        """
        Allocate graphite to a specific use

        Args:
            use: Name of the use case
            quantity_kg_per_h: Amount allocated (kg/h)
            unit_value: Value per kg (USD/kg)
            description: Optional description
        """
        if quantity_kg_per_h > self.remaining:
            raise ValueError(f"Insufficient graphite. Requested: {quantity_kg_per_h:.2f} kg/h, Remaining: {self.remaining:.2f} kg/h")

        self.allocations[use] = {
            'quantity_kg_h': quantity_kg_per_h,
            'quantity_tonne_year': quantity_kg_per_h * 8760 / 1000,  # Assuming 8760 h/year
            'unit_value_usd_kg': unit_value,
            'total_value_usd_year': quantity_kg_per_h * 8760 * unit_value,
            'description': description
        }

        self.remaining -= quantity_kg_per_h

    def get_summary(self) -> pd.DataFrame:
        """
        Get summary of graphite allocations

        Returns:
            DataFrame with allocation details
        """
        data = []

        for use, alloc in self.allocations.items():
            data.append({
                'Use': use,
                'Description': alloc['description'],
                'Flow (kg/h)': alloc['quantity_kg_h'],
                'Annual (tonne/year)': alloc['quantity_tonne_year'],
                'Unit Value ($/kg)': alloc['unit_value_usd_kg'],
                'Annual Value ($)': alloc['total_value_usd_year'],
                'Fraction of Total (%)': alloc['quantity_kg_h'] / self.total_flow * 100
            })

        # Add remaining
        data.append({
            'Use': 'Unallocated',
            'Description': 'Available for additional uses',
            'Flow (kg/h)': self.remaining,
            'Annual (tonne/year)': self.remaining * 8760 / 1000,
            'Unit Value ($/kg)': 0,
            'Annual Value ($)': 0,
            'Fraction of Total (%)': self.remaining / self.total_flow * 100
        })

        return pd.DataFrame(data)

    def get_total_revenue(self) -> float:
        """Get total annual revenue from graphite"""
        return sum(alloc['total_value_usd_year'] for alloc in self.allocations.values())

    def get_total_credit_per_unit(self, units_per_year: float, unit_name: str = "kg H2") -> float:
        """
        Calculate graphite credit per unit of production

        Args:
            units_per_year: Annual production (e.g., kg H2/year or tonnes steel/year)
            unit_name: Name of the unit for display

        Returns:
            Credit per unit (USD/unit)
        """
        total_revenue = self.get_total_revenue()
        return total_revenue / units_per_year if units_per_year > 0 else 0


if __name__ == "__main__":
    from methane_catalytic_pyrolysis_model.constants.process import MP_CH4_PER_KG_H2, MP_C_PER_KG_H2

    print("=" * 70)
    print("Economic Analysis Module - Example Calculations")
    print("=" * 70)

    # Example 1: LCOH Calculation for Hazer Plant
    print("\n" + "=" * 70)
    print("Example 1: Hazer Methane Pyrolysis LCOH")
    print("=" * 70)

    lcoh_calc = LCOH()

    # Plant parameters (7.6 t/h H2, based on conversation)
    h2_capacity_annual = 7.6 * 8760  # kg/year (assuming 100% uptime for simplicity)
    capex = 12e6 * 7.6 * 24  # USD 12M per tpd, 7.6 t/h = 182.4 tpd
    fixed_opex = 0.04 * capex  # 4% of CAPEX
    ng_price = 3.5 / 1e6 * 3600  # USD/kg from USD/GJ
    ch4_per_kg_h2 = MP_CH4_PER_KG_H2
    electricity_per_kg_h2 = 0.10  # MWh/t H2 = 0.0001 MWh/kg
    electricity_price = 60  # USD/MWh
    graphite_per_kg_h2 = MP_C_PER_KG_H2
    fe_catalyst_per_kg_h2 = 0.8 * graphite_per_kg_h2  # kg Fe per kg H2 (via graphite)
    fe_price = 0.20  # USD/kg
    graphite_price = 0.50  # USD/kg (conservative commodity grade)

    variable_opex = (ng_price * ch4_per_kg_h2 +
                    electricity_price * electricity_per_kg_h2 / 1000 +
                    fe_price * fe_catalyst_per_kg_h2)

    byproduct_revenue = graphite_per_kg_h2 * graphite_price * h2_capacity_annual

    result = lcoh_calc.calculate(
        capex=capex,
        fixed_opex_annual=fixed_opex,
        variable_opex_per_kg=variable_opex,
        h2_production_annual=h2_capacity_annual,
        byproduct_revenue_annual=byproduct_revenue
    )

    print(f"\nPlant Capacity: {h2_capacity_annual/1e6:.2f} million kg H2/year")
    print(f"Total CAPEX: ${capex/1e6:.1f} million")
    print(f"\nLCOH Breakdown:")
    print(f"  Total LCOH: ${result['lcoh_total_usd_per_kg']:.3f}/kg H2")
    print(f"    - CAPEX component: ${result['lcoh_capex_component']:.3f}/kg")
    print(f"    - Fixed OPEX: ${result['lcoh_fixed_opex_component']:.3f}/kg")
    print(f"    - Variable OPEX: ${result['lcoh_variable_opex_component']:.3f}/kg")
    print(f"    - Graphite credit: ${result['lcoh_byproduct_credit']:.3f}/kg")

    # Example 2: Graphite Ledger
    print("\n" + "=" * 70)
    print("Example 2: Graphite Allocation Ledger")
    print("=" * 70)

    graphite_flow = 7.6 * MP_C_PER_KG_H2  # kg/h (from H2 production)
    ledger = GraphiteLedger(graphite_flow)

    # Allocations (assuming integration with 1 Mt/year steel plant)
    steel_production_annual = 1e6  # tonnes/year
    steel_production_hourly = steel_production_annual / 8760  # t/h

    # EAF slag foaming
    slag_foaming_per_tonne = 20  # kg C/t steel
    ledger.allocate(
        'EAF_slag_foaming',
        steel_production_hourly * slag_foaming_per_tonne,
        unit_value=0.18,  # Avoided cost of carbon fines
        description='Internal use for slag foaming'
    )

    # Electrode replacement
    electrode_per_tonne = 1.8  # kg/t steel
    ledger.allocate(
        'EAF_electrodes',
        steel_production_hourly * electrode_per_tonne,
        unit_value=3.0,  # Avoided cost of UHP electrodes
        description='Internal electrode replacement'
    )

    # Thermal battery (example: 50% of remaining)
    thermal_battery_qty = ledger.remaining * 0.5
    ledger.allocate(
        'Thermal_battery',
        thermal_battery_qty,
        unit_value=1.0,  # USD/kWh_th equivalent
        description='Antora-style thermal energy storage'
    )

    # Market sale (remaining)
    ledger.allocate(
        'Market_sale',
        ledger.remaining,
        unit_value=0.50,  # Commodity graphite price
        description='Battery-grade / commodity market'
    )

    print("\nGraphite Allocation Summary:")
    print(ledger.get_summary().to_string(index=False))
    print(f"\nTotal Annual Graphite Revenue: ${ledger.get_total_revenue()/1e6:.2f} million")
    print(f"Graphite Credit per kg H2: ${ledger.get_total_credit_per_unit(h2_capacity_annual):.3f}/kg H2")
