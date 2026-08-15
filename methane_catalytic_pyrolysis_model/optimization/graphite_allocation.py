"""
Graphite Allocation Optimizer

Optimizes the allocation of graphite produced by the Hazer process between:
1. EAF (Electric Arc Furnace) - carbon injection for steelmaking
2. TES (Thermal Energy Storage) - energy arbitrage and grid services

Uses Linear Programming (LP) to maximize total revenue from graphite utilization.

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import numpy as np
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum

try:
    from pulp import *
    PULP_AVAILABLE = True
except ImportError:
    PULP_AVAILABLE = False
    print("WARNING: PuLP not installed. Install with: pip install pulp")

try:
    from scipy.optimize import linprog
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False


class OptimizationMethod(Enum):
    """Optimization solver methods"""
    PULP = "pulp"  # PuLP LP solver (preferred)
    SCIPY = "scipy"  # SciPy linprog
    HEURISTIC = "heuristic"  # Simple rule-based allocation


@dataclass
class AllocationResult:
    """Results from graphite allocation optimization"""
    graphite_to_eaf_tonnes: float
    graphite_to_tes_tonnes: float
    revenue_from_eaf_usd: float
    revenue_from_tes_usd: float
    total_revenue_usd: float
    allocation_fraction_eaf: float
    allocation_fraction_tes: float
    method: str
    status: str
    solver_time_sec: float = 0.0
    constraints_satisfied: bool = True


class GraphiteAllocator:
    """
    Optimizes graphite allocation between EAF and TES to maximize revenue.

    Decision Variables:
        - x_eaf: Graphite allocated to EAF [tonnes]
        - x_tes: Graphite allocated to TES [tonnes]

    Objective Function:
        Maximize: Total_Revenue = Revenue_EAF(x_eaf) + Revenue_TES(x_tes)

    Constraints:
        - x_eaf + x_tes = Total_Graphite_Available
        - x_eaf >= Min_Carbon_Required (steel production requirement)
        - x_eaf, x_tes >= 0

    Revenue Calculations:
        - Revenue_EAF: From steel production enabled by carbon injection
        - Revenue_TES: From energy arbitrage and grid services
    """

    def __init__(self, method: OptimizationMethod = OptimizationMethod.PULP):
        """
        Initialize graphite allocator.

        Args:
            method: Optimization method to use
        """
        self.method = method

        # Check solver availability
        if method == OptimizationMethod.PULP and not PULP_AVAILABLE:
            print("PuLP not available, falling back to scipy")
            self.method = OptimizationMethod.SCIPY if SCIPY_AVAILABLE else OptimizationMethod.HEURISTIC

        if method == OptimizationMethod.SCIPY and not SCIPY_AVAILABLE:
            print("SciPy not available, falling back to heuristic")
            self.method = OptimizationMethod.HEURISTIC

    def optimize(self,
                graphite_available_tonnes: float,
                steel_production_tpy: float,
                carbon_per_tonne_steel: float,
                revenue_per_tonne_steel_usd: float,
                tes_energy_density_mwh_per_tonne: float,
                tes_utilization: float,
                tes_revenue_per_mwh_usd: float,
                min_carbon_buffer: float = 1.0) -> AllocationResult:
        """
        Optimize graphite allocation to maximize revenue.

        Args:
            graphite_available_tonnes: Total graphite available from Hazer process
            steel_production_tpy: Annual steel production target [tonnes/year]
            carbon_per_tonne_steel: Carbon injection requirement [kg/tonne steel]
            revenue_per_tonne_steel_usd: Revenue per tonne of steel produced
            tes_energy_density_mwh_per_tonne: TES energy density [MWh/tonne graphite]
            tes_utilization: TES capacity utilization factor (0-1)
            tes_revenue_per_mwh_usd: TES revenue per MWh throughput
            min_carbon_buffer: Minimum buffer multiplier for carbon requirement (default 1.0)

        Returns:
            AllocationResult with optimal allocation and revenues
        """
        # Calculate minimum carbon requirement for steel production
        min_carbon_tonnes = (steel_production_tpy * carbon_per_tonne_steel / 1000.0) * min_carbon_buffer

        # Revenue coefficients
        # EAF: Revenue comes from steel production enabled by carbon
        revenue_per_tonne_graphite_eaf = (revenue_per_tonne_steel_usd * steel_production_tpy) / max(min_carbon_tonnes, 1e-6)

        # TES: Revenue comes from energy arbitrage
        annual_mwh_per_tonne_graphite = tes_energy_density_mwh_per_tonne * tes_utilization * 365
        revenue_per_tonne_graphite_tes = annual_mwh_per_tonne_graphite * tes_revenue_per_mwh_usd

        # Select optimization method
        if self.method == OptimizationMethod.PULP:
            return self._optimize_pulp(
                graphite_available_tonnes,
                min_carbon_tonnes,
                revenue_per_tonne_graphite_eaf,
                revenue_per_tonne_graphite_tes
            )
        elif self.method == OptimizationMethod.SCIPY:
            return self._optimize_scipy(
                graphite_available_tonnes,
                min_carbon_tonnes,
                revenue_per_tonne_graphite_eaf,
                revenue_per_tonne_graphite_tes
            )
        else:
            return self._optimize_heuristic(
                graphite_available_tonnes,
                min_carbon_tonnes,
                revenue_per_tonne_graphite_eaf,
                revenue_per_tonne_graphite_tes
            )

    def _optimize_pulp(self,
                      graphite_available: float,
                      min_carbon: float,
                      revenue_eaf: float,
                      revenue_tes: float) -> AllocationResult:
        """
        Optimize using PuLP LP solver.

        Args:
            graphite_available: Total graphite available [tonnes]
            min_carbon: Minimum carbon required for EAF [tonnes]
            revenue_eaf: Revenue per tonne graphite to EAF [$/tonne]
            revenue_tes: Revenue per tonne graphite to TES [$/tonne]

        Returns:
            AllocationResult
        """
        import time
        start_time = time.time()

        # Create LP problem
        prob = LpProblem("Graphite_Allocation", LpMaximize)

        # Decision variables
        x_eaf = LpVariable("graphite_to_eaf", lowBound=min_carbon, cat='Continuous')
        x_tes = LpVariable("graphite_to_tes", lowBound=0, cat='Continuous')

        # Objective function: Maximize total revenue
        prob += revenue_eaf * x_eaf + revenue_tes * x_tes, "Total_Revenue"

        # Constraints
        # 1. Total graphite constraint
        prob += x_eaf + x_tes == graphite_available, "Graphite_Balance"

        # 2. Minimum carbon for steel production (already in lowBound)

        # Solve
        prob.solve(PULP_CBC_CMD(msg=0))

        solve_time = time.time() - start_time

        # Extract results
        if LpStatus[prob.status] == 'Optimal':
            x_eaf_opt = value(x_eaf)
            x_tes_opt = value(x_tes)
            rev_eaf = revenue_eaf * x_eaf_opt
            rev_tes = revenue_tes * x_tes_opt
            total_rev = value(prob.objective)

            return AllocationResult(
                graphite_to_eaf_tonnes=x_eaf_opt,
                graphite_to_tes_tonnes=x_tes_opt,
                revenue_from_eaf_usd=rev_eaf,
                revenue_from_tes_usd=rev_tes,
                total_revenue_usd=total_rev,
                allocation_fraction_eaf=x_eaf_opt / graphite_available,
                allocation_fraction_tes=x_tes_opt / graphite_available,
                method="PuLP",
                status="Optimal",
                solver_time_sec=solve_time,
                constraints_satisfied=True
            )
        else:
            # Fallback to heuristic if optimization fails
            return self._optimize_heuristic(graphite_available, min_carbon, revenue_eaf, revenue_tes)

    def _optimize_scipy(self,
                       graphite_available: float,
                       min_carbon: float,
                       revenue_eaf: float,
                       revenue_tes: float) -> AllocationResult:
        """
        Optimize using SciPy linprog.

        Args:
            graphite_available: Total graphite available [tonnes]
            min_carbon: Minimum carbon required for EAF [tonnes]
            revenue_eaf: Revenue per tonne graphite to EAF [$/tonne]
            revenue_tes: Revenue per tonne graphite to TES [$/tonne]

        Returns:
            AllocationResult
        """
        import time
        start_time = time.time()

        # linprog minimizes, so negate objective
        c = np.array([-revenue_eaf, -revenue_tes])

        # Equality constraint: x_eaf + x_tes = graphite_available
        A_eq = np.array([[1, 1]])
        b_eq = np.array([graphite_available])

        # Inequality constraints (scipy uses >=, we convert to <=)
        # x_eaf >= min_carbon  =>  -x_eaf <= -min_carbon
        A_ub = np.array([[-1, 0]])
        b_ub = np.array([-min_carbon])

        # Bounds
        bounds = [(min_carbon, graphite_available), (0, graphite_available)]

        # Solve
        result = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method='highs')

        solve_time = time.time() - start_time

        if result.success:
            x_eaf_opt = result.x[0]
            x_tes_opt = result.x[1]
            rev_eaf = revenue_eaf * x_eaf_opt
            rev_tes = revenue_tes * x_tes_opt
            total_rev = -result.fun  # Negate back

            return AllocationResult(
                graphite_to_eaf_tonnes=x_eaf_opt,
                graphite_to_tes_tonnes=x_tes_opt,
                revenue_from_eaf_usd=rev_eaf,
                revenue_from_tes_usd=rev_tes,
                total_revenue_usd=total_rev,
                allocation_fraction_eaf=x_eaf_opt / graphite_available,
                allocation_fraction_tes=x_tes_opt / graphite_available,
                method="SciPy linprog",
                status="Optimal",
                solver_time_sec=solve_time,
                constraints_satisfied=True
            )
        else:
            # Fallback to heuristic
            return self._optimize_heuristic(graphite_available, min_carbon, revenue_eaf, revenue_tes)

    def _optimize_heuristic(self,
                           graphite_available: float,
                           min_carbon: float,
                           revenue_eaf: float,
                           revenue_tes: float) -> AllocationResult:
        """
        Simple heuristic allocation (greedy approach).

        Allocates minimum to EAF, then compares marginal revenue for remaining graphite.

        Args:
            graphite_available: Total graphite available [tonnes]
            min_carbon: Minimum carbon required for EAF [tonnes]
            revenue_eaf: Revenue per tonne graphite to EAF [$/tonne]
            revenue_tes: Revenue per tonne graphite to TES [$/tonne]

        Returns:
            AllocationResult
        """
        import time
        start_time = time.time()

        # Check feasibility
        if min_carbon > graphite_available:
            # Infeasible: not enough graphite for minimum steel requirement
            return AllocationResult(
                graphite_to_eaf_tonnes=graphite_available,
                graphite_to_tes_tonnes=0,
                revenue_from_eaf_usd=revenue_eaf * graphite_available,
                revenue_from_tes_usd=0,
                total_revenue_usd=revenue_eaf * graphite_available,
                allocation_fraction_eaf=1.0,
                allocation_fraction_tes=0.0,
                method="Heuristic",
                status="Infeasible (min carbon exceeded)",
                solver_time_sec=time.time() - start_time,
                constraints_satisfied=False
            )

        # Allocate minimum to EAF
        x_eaf = min_carbon
        remaining = graphite_available - min_carbon

        # Compare marginal revenues
        if revenue_eaf > revenue_tes:
            # EAF more valuable: allocate all remaining to EAF
            x_eaf += remaining
            x_tes = 0
        else:
            # TES more valuable: allocate all remaining to TES
            x_tes = remaining

        rev_eaf = revenue_eaf * x_eaf
        rev_tes = revenue_tes * x_tes if x_tes > 0 else 0
        total_rev = rev_eaf + rev_tes

        solve_time = time.time() - start_time

        return AllocationResult(
            graphite_to_eaf_tonnes=x_eaf,
            graphite_to_tes_tonnes=x_tes,
            revenue_from_eaf_usd=rev_eaf,
            revenue_from_tes_usd=rev_tes,
            total_revenue_usd=total_rev,
            allocation_fraction_eaf=x_eaf / graphite_available,
            allocation_fraction_tes=x_tes / graphite_available,
            method="Heuristic",
            status="Optimal (greedy)",
            solver_time_sec=solve_time,
            constraints_satisfied=True
        )

    def sensitivity_analysis(self,
                            graphite_available_tonnes: float,
                            steel_production_tpy: float,
                            carbon_per_tonne_steel: float,
                            revenue_per_tonne_steel_usd: float,
                            tes_energy_density_mwh_per_tonne: float,
                            tes_utilization_range: List[float],
                            tes_revenue_per_mwh_usd: float) -> List[AllocationResult]:
        """
        Perform sensitivity analysis on TES utilization.

        Args:
            graphite_available_tonnes: Total graphite available
            steel_production_tpy: Annual steel production
            carbon_per_tonne_steel: Carbon injection requirement
            revenue_per_tonne_steel_usd: Revenue per tonne steel
            tes_energy_density_mwh_per_tonne: TES energy density
            tes_utilization_range: Range of TES utilization factors to test
            tes_revenue_per_mwh_usd: TES revenue per MWh

        Returns:
            List of AllocationResult for each utilization level
        """
        results = []

        for utilization in tes_utilization_range:
            result = self.optimize(
                graphite_available_tonnes=graphite_available_tonnes,
                steel_production_tpy=steel_production_tpy,
                carbon_per_tonne_steel=carbon_per_tonne_steel,
                revenue_per_tonne_steel_usd=revenue_per_tonne_steel_usd,
                tes_energy_density_mwh_per_tonne=tes_energy_density_mwh_per_tonne,
                tes_utilization=utilization,
                tes_revenue_per_mwh_usd=tes_revenue_per_mwh_usd
            )
            results.append(result)

        return results

    def compare_scenarios(self,
                         base_params: Dict,
                         scenarios: Dict[str, Dict]) -> Dict[str, AllocationResult]:
        """
        Compare multiple allocation scenarios.

        Args:
            base_params: Base parameter dictionary
            scenarios: Dictionary of scenario name -> parameter overrides

        Returns:
            Dictionary of scenario name -> AllocationResult
        """
        results = {}

        for scenario_name, overrides in scenarios.items():
            params = base_params.copy()
            params.update(overrides)

            result = self.optimize(**params)
            results[scenario_name] = result

        return results
