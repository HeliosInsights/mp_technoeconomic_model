"""
Cashflow Analysis Module

Detailed project cashflow modeling including:
- Annual cashflow projections
- Depreciation schedules
- Tax calculations
- Working capital
- Sensitivity analysis
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import matplotlib.pyplot as plt
try:
    import seaborn as sns
    _HAS_SEABORN = True
except ImportError:
    _HAS_SEABORN = False


@dataclass
class CashflowParameters:
    """Parameters for cashflow analysis"""
    project_life_years: int = 20
    construction_years: int = 2
    discount_rate: float = 0.08
    tax_rate: float = 0.30
    depreciation_method: str = 'straight_line'  # 'straight_line' or 'declining_balance'
    depreciation_years: int = 10
    working_capital_percent: float = 0.10  # % of annual revenue
    inflation_rate: float = 0.02
    escalation_rates: Optional[Dict[str, float]] = None  # Custom escalation by category


class CashflowAnalysis:
    """
    Comprehensive cashflow modeling for techno-economic analysis
    """

    def __init__(self, params: Optional[CashflowParameters] = None):
        self.params = params or CashflowParameters()
        self.cashflow_df = None

    def generate_cashflow(self,
                         capex: float,
                         annual_revenue: float,
                         annual_opex: float,
                         annual_production: float,
                         byproduct_revenue: float = 0,
                         salvage_value_percent: float = 0.10) -> pd.DataFrame:
        """
        Generate detailed project cashflow

        Args:
            capex: Total capital expenditure (USD)
            annual_revenue: Annual revenue from primary product (USD/year)
            annual_opex: Annual operating expenses (USD/year)
            annual_production: Annual production quantity
            byproduct_revenue: Annual byproduct revenue (USD/year)
            salvage_value_percent: Salvage value as % of CAPEX at end of life

        Returns:
            DataFrame with annual cashflow breakdown
        """
        years = list(range(self.params.project_life_years + 1))
        construction_capex_schedule = self._capex_schedule(capex)

        cashflow_data = []

        # Working capital
        working_capital = (annual_revenue + byproduct_revenue) * self.params.working_capital_percent

        for year in years:
            row = {'Year': year}

            # CAPEX (during construction)
            if year < self.params.construction_years:
                row['CAPEX'] = -construction_capex_schedule[year]
            else:
                row['CAPEX'] = 0

            # Salvage value (end of life)
            if year == self.params.project_life_years:
                row['Salvage_Value'] = capex * salvage_value_percent
            else:
                row['Salvage_Value'] = 0

            # Operating period
            if year >= self.params.construction_years:
                operating_year = year - self.params.construction_years + 1

                # Apply escalation
                escalation_factor = (1 + self.params.inflation_rate) ** operating_year

                # Revenue
                row['Primary_Revenue'] = annual_revenue * escalation_factor
                row['Byproduct_Revenue'] = byproduct_revenue * escalation_factor
                row['Total_Revenue'] = row['Primary_Revenue'] + row['Byproduct_Revenue']

                # OPEX
                row['OPEX'] = -annual_opex * escalation_factor

                # Production
                row['Production'] = annual_production

                # Working capital changes
                if operating_year == 1:
                    row['Working_Capital'] = -working_capital
                elif year == self.params.project_life_years:
                    row['Working_Capital'] = working_capital  # Recovered at end
                else:
                    row['Working_Capital'] = 0

                # Depreciation
                row['Depreciation'] = self._calculate_depreciation(capex, operating_year)

                # EBITDA
                row['EBITDA'] = row['Total_Revenue'] + row['OPEX']

                # EBIT
                row['EBIT'] = row['EBITDA'] - row['Depreciation']

                # Tax
                if row['EBIT'] > 0:
                    row['Tax'] = -row['EBIT'] * self.params.tax_rate
                else:
                    row['Tax'] = 0  # No tax on losses (simplified)

                # Net Income
                row['Net_Income'] = row['EBIT'] + row['Tax']

            else:
                # Construction period
                row['Primary_Revenue'] = 0
                row['Byproduct_Revenue'] = 0
                row['Total_Revenue'] = 0
                row['OPEX'] = 0
                row['Production'] = 0
                row['Working_Capital'] = 0
                row['Depreciation'] = 0
                row['EBITDA'] = 0
                row['EBIT'] = 0
                row['Tax'] = 0
                row['Net_Income'] = 0

            # Free Cash Flow
            row['Free_Cash_Flow'] = (row['CAPEX'] +
                                    row['Salvage_Value'] +
                                    row.get('Net_Income', 0) +
                                    row['Depreciation'] +  # Add back non-cash expense
                                    row['Working_Capital'])

            # Discounted Cash Flow
            row['Discount_Factor'] = 1 / (1 + self.params.discount_rate) ** year
            row['Discounted_Cash_Flow'] = row['Free_Cash_Flow'] * row['Discount_Factor']

            # Cumulative
            if year == 0:
                row['Cumulative_Cash_Flow'] = row['Free_Cash_Flow']
                row['Cumulative_Discounted_CF'] = row['Discounted_Cash_Flow']
            else:
                row['Cumulative_Cash_Flow'] = (cashflow_data[-1]['Cumulative_Cash_Flow'] +
                                               row['Free_Cash_Flow'])
                row['Cumulative_Discounted_CF'] = (cashflow_data[-1]['Cumulative_Discounted_CF'] +
                                                   row['Discounted_Cash_Flow'])

            cashflow_data.append(row)

        self.cashflow_df = pd.DataFrame(cashflow_data)
        return self.cashflow_df

    def _capex_schedule(self, total_capex: float) -> Dict[int, float]:
        """
        Distribute CAPEX over construction period

        Typically: 40% year 1, 60% year 2 for 2-year construction
        """
        schedule = {}
        if self.params.construction_years == 1:
            schedule[0] = total_capex
        elif self.params.construction_years == 2:
            schedule[0] = total_capex * 0.40
            schedule[1] = total_capex * 0.60
        else:
            # Equal distribution
            annual_capex = total_capex / self.params.construction_years
            for year in range(self.params.construction_years):
                schedule[year] = annual_capex

        return schedule

    def _calculate_depreciation(self, capex: float, operating_year: int) -> float:
        """Calculate annual depreciation"""
        if operating_year > self.params.depreciation_years:
            return 0

        if self.params.depreciation_method == 'straight_line':
            return capex / self.params.depreciation_years

        elif self.params.depreciation_method == 'declining_balance':
            # Double declining balance
            rate = 2 / self.params.depreciation_years
            book_value = capex
            for _ in range(operating_year - 1):
                book_value -= book_value * rate
            depreciation = book_value * rate
            return min(depreciation, book_value)  # Don't depreciate below zero

        return 0

    def get_npv(self) -> float:
        """Get Net Present Value from cashflow"""
        if self.cashflow_df is None:
            raise ValueError("Generate cashflow first using generate_cashflow()")

        return self.cashflow_df['Discounted_Cash_Flow'].sum()

    def get_irr(self) -> float:
        """Get Internal Rate of Return"""
        if self.cashflow_df is None:
            raise ValueError("Generate cashflow first using generate_cashflow()")

        cashflows = self.cashflow_df['Free_Cash_Flow'].tolist()
        return self._irr_calculation(cashflows)

    def _irr_calculation(self, cashflows: List[float], guess: float = 0.1) -> float:
        """IRR by bracketed root search; NaN when no IRR exists.

        Replaced an unbracketed Newton-Raphson (2026-12-21) that diverged on
        weak projects and returned whatever iterate it reached — e.g. 9e13 %
        for a project whose operating cash flow barely covers OPEX. Here NPV(r)
        is scanned on (-0.99, 10] for a sign change and the root refined with
        Brent's method, so a genuinely negative IRR is returned as such.
        `guess` is kept for call-site compatibility and is unused.
        """
        from scipy.optimize import brentq

        cfs = [float(c) for c in cashflows]
        if not (any(c > 0 for c in cfs) and any(c < 0 for c in cfs)):
            return float('nan')     # no sign change: no IRR

        def npv(r: float) -> float:
            return sum(cf / (1.0 + r) ** t for t, cf in enumerate(cfs))

        grid = np.concatenate([np.linspace(-0.99, 0.0, 100, endpoint=False),
                               np.linspace(0.0, 10.0, 400)])
        values = [npv(r) for r in grid]
        for (a, fa), (b, fb) in zip(zip(grid, values), zip(grid[1:], values[1:])):
            if fa == 0.0:
                return float(a)
            if fa * fb < 0:
                return float(brentq(npv, a, b, xtol=1e-10))
        return float('nan')

    def get_payback_period(self, discounted: bool = False) -> float:
        """Get payback period"""
        if self.cashflow_df is None:
            raise ValueError("Generate cashflow first using generate_cashflow()")

        cf_col = 'Cumulative_Discounted_CF' if discounted else 'Cumulative_Cash_Flow'

        for idx, row in self.cashflow_df.iterrows():
            if row[cf_col] >= 0:
                if idx == 0:
                    return 0

                # Linear interpolation within the crossing year. The cumulative
                # balance stands at `prev_cumulative` (negative) at the END of the
                # previous year, and this year contributes `current_cf`, so the
                # balance reaches zero a `fraction` of the way through this year.
                #
                # Payback is therefore (previous year) + fraction, i.e.
                # `Year - 1 + fraction`. It was `Year - fraction` before
                # 2026-07-29, which reflects the crossing back off the wrong end
                # of the year: it understated payback when the crossing fell late
                # in the year and overstated it when early, with the error equal
                # to (2 * fraction - 1).
                prev_cumulative = self.cashflow_df.loc[idx - 1, cf_col]
                current_cf = row['Discounted_Cash_Flow'] if discounted else row['Free_Cash_Flow']
                if current_cf <= 0:
                    # Cumulative turned positive without a positive flow this year
                    # (only reachable via a data anomaly) — no sane interpolation.
                    return float(row['Year'])
                fraction = min(abs(prev_cumulative) / current_cf, 1.0)
                return row['Year'] - 1 + fraction

        return float('inf')

    def sensitivity_analysis(self,
                            base_params: Dict[str, float],
                            sensitivity_ranges: Dict[str, Tuple[float, float]],
                            n_points: int = 10) -> pd.DataFrame:
        """
        Perform one-at-a-time sensitivity analysis

        Args:
            base_params: Base case parameters (capex, revenue, opex, etc.)
            sensitivity_ranges: Dict of {param_name: (min_multiplier, max_multiplier)}
            n_points: Number of points for each parameter

        Returns:
            DataFrame with sensitivity results
        """
        results = []

        for param_name, (min_mult, max_mult) in sensitivity_ranges.items():
            multipliers = np.linspace(min_mult, max_mult, n_points)

            for mult in multipliers:
                # Create modified parameters
                modified_params = base_params.copy()
                modified_params[param_name] = base_params[param_name] * mult

                # Generate cashflow
                cf = self.generate_cashflow(**modified_params)

                npv = self.get_npv()
                irr = self.get_irr()

                results.append({
                    'Parameter': param_name,
                    'Multiplier': mult,
                    'Percentage': (mult - 1) * 100,
                    f'{param_name}_Value': modified_params[param_name],
                    'NPV': npv,
                    'IRR': irr
                })

        return pd.DataFrame(results)

    def plot_cashflow(self, save_path: Optional[str] = None):
        """Plot cashflow waterfall and cumulative"""
        if self.cashflow_df is None:
            raise ValueError("Generate cashflow first using generate_cashflow()")

        fig, axes = plt.subplots(2, 1, figsize=(14, 10))

        # Plot 1: Annual Cashflow Components
        df = self.cashflow_df[self.cashflow_df['Year'] >= self.params.construction_years].copy()

        ax1 = axes[0]
        width = 0.35
        years = df['Year']

        ax1.bar(years, df['Total_Revenue'], width, label='Revenue', color='green', alpha=0.7)
        ax1.bar(years, df['OPEX'], width, label='OPEX', color='red', alpha=0.7)
        ax1.bar(years, df['Tax'], width, bottom=df['OPEX'], label='Tax', color='orange', alpha=0.7)
        ax1.plot(years, df['Free_Cash_Flow'], color='blue', marker='o', linewidth=2, label='Free Cash Flow')

        ax1.set_xlabel('Year')
        ax1.set_ylabel('USD')
        ax1.set_title('Annual Cashflow Components')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        ax1.axhline(y=0, color='black', linestyle='-', linewidth=0.5)

        # Plot 2: Cumulative Cashflow
        ax2 = axes[1]
        ax2.plot(self.cashflow_df['Year'], self.cashflow_df['Cumulative_Cash_Flow'],
                marker='o', linewidth=2, label='Cumulative Cash Flow', color='blue')
        ax2.plot(self.cashflow_df['Year'], self.cashflow_df['Cumulative_Discounted_CF'],
                marker='s', linewidth=2, label='Cumulative Discounted CF (NPV)', color='purple')

        ax2.set_xlabel('Year')
        ax2.set_ylabel('USD')
        ax2.set_title('Cumulative Cashflow')
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        ax2.axhline(y=0, color='black', linestyle='-', linewidth=0.5)

        # Add payback period markers
        payback = self.get_payback_period(discounted=False)
        payback_disc = self.get_payback_period(discounted=True)

        if payback != float('inf'):
            ax2.axvline(x=payback, color='blue', linestyle='--', alpha=0.5)
            ax2.text(payback, ax2.get_ylim()[1] * 0.9, f'Payback: {payback:.1f}y',
                    rotation=90, va='top')

        if payback_disc != float('inf'):
            ax2.axvline(x=payback_disc, color='purple', linestyle='--', alpha=0.5)
            ax2.text(payback_disc, ax2.get_ylim()[1] * 0.8, f'Disc. Payback: {payback_disc:.1f}y',
                    rotation=90, va='top')

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')

        plt.show()

    def export_summary(self) -> Dict[str, float]:
        """Export key financial metrics"""
        if self.cashflow_df is None:
            raise ValueError("Generate cashflow first using generate_cashflow()")

        total_capex = abs(self.cashflow_df['CAPEX'].sum())
        total_revenue = self.cashflow_df['Total_Revenue'].sum()
        total_opex = abs(self.cashflow_df['OPEX'].sum())
        total_production = self.cashflow_df['Production'].sum()

        return {
            'NPV (USD)': self.get_npv(),
            'IRR (%)': self.get_irr() * 100,
            'Payback Period (years)': self.get_payback_period(discounted=False),
            'Discounted Payback (years)': self.get_payback_period(discounted=True),
            'Total CAPEX (USD)': total_capex,
            'Total Revenue (USD)': total_revenue,
            'Total OPEX (USD)': total_opex,
            'Total Production': total_production,
            'Average Annual Revenue (USD)': total_revenue / self.params.project_life_years,
            'Average Annual OPEX (USD)': total_opex / self.params.project_life_years
        }


if __name__ == "__main__":
    from methane_catalytic_pyrolysis_model.constants.process import MP_CH4_PER_KG_H2, MP_C_PER_KG_H2

    print("=" * 70)
    print("Cashflow Analysis - Example: Hazer Methane Pyrolysis Plant")
    print("=" * 70)

    # Example parameters for 7.6 t/h H2 plant
    h2_capacity_tph = 7.6
    h2_capacity_annual = h2_capacity_tph * 8760  # kg/year
    h2_price = 2.50  # USD/kg (market price)
    graphite_production_annual = h2_capacity_annual * MP_C_PER_KG_H2
    graphite_price = 0.50  # USD/kg

    capex = 12e6 * h2_capacity_tph * 24  # USD 12M per tpd
    annual_revenue = h2_capacity_annual * h2_price
    byproduct_revenue = graphite_production_annual * graphite_price
    annual_opex = capex * 0.04 + (  # 4% fixed OPEX
                  h2_capacity_annual * (
                      MP_CH4_PER_KG_H2 * 3.5 / 1e6 * 3600 +  # Natural gas
                      0.10 / 1000 * 60 +  # Electricity
                      0.8 * MP_C_PER_KG_H2 * 0.20  # Iron catalyst
                  ))

    print(f"\nPlant Parameters:")
    print(f"  Capacity: {h2_capacity_tph} t/h H2 ({h2_capacity_annual/1e6:.2f} million kg/year)")
    print(f"  Total CAPEX: ${capex/1e6:.1f} million")
    print(f"  Annual Revenue (H2): ${annual_revenue/1e6:.1f} million")
    print(f"  Annual Revenue (Graphite): ${byproduct_revenue/1e6:.1f} million")
    print(f"  Annual OPEX: ${annual_opex/1e6:.1f} million")

    # Create cashflow analysis
    cf_analysis = CashflowAnalysis(CashflowParameters(
        project_life_years=20,
        construction_years=2,
        discount_rate=0.08,
        tax_rate=0.30
    ))

    # Generate cashflow
    cashflow_df = cf_analysis.generate_cashflow(
        capex=capex,
        annual_revenue=annual_revenue,
        annual_opex=annual_opex,
        annual_production=h2_capacity_annual,
        byproduct_revenue=byproduct_revenue
    )

    # Display summary
    print("\n" + "=" * 70)
    print("Financial Metrics Summary")
    print("=" * 70)
    summary = cf_analysis.export_summary()
    for metric, value in summary.items():
        if 'USD' in metric or 'Revenue' in metric or 'OPEX' in metric or 'CAPEX' in metric:
            print(f"{metric}: ${value/1e6:.2f} million")
        elif '%' in metric or 'IRR' in metric:
            print(f"{metric}: {value:.2f}%")
        elif 'years' in metric.lower():
            print(f"{metric}: {value:.2f} years")
        else:
            print(f"{metric}: {value:,.0f}")

    print("\n" + "=" * 70)
    print("First 5 Years of Cashflow:")
    print("=" * 70)
    print(cashflow_df.head(7)[['Year', 'CAPEX', 'Total_Revenue', 'OPEX', 'Free_Cash_Flow',
                                'Cumulative_Cash_Flow']].to_string(index=False))

    print("\n[Run cf_analysis.plot_cashflow() to visualize]")
