"""
Example: Process Optimization

Find optimal operating conditions for maximum H2 production
"""

import sys
sys.path.append('..')

from core.reactors import FluidizedBedReactor
from core.catalyst import CatalystProperties
from scipy.optimize import differential_evolution
import numpy as np

def objective_function(params):
    """
    Objective: Maximize H2 production rate
    
    params: [T_celsius, P_bar, residence_time_hours]
    """
    T_celsius, P_bar, res_time_hrs = params
    
    # Convert to SI units
    T = T_celsius + 273.15
    P = P_bar * 1e5
    res_time = res_time_hrs * 3600
    
    # Create catalyst and reactor
    catalyst = CatalystProperties(catalyst_type='hematite', particle_diameter=0.001)
    
    try:
        reactor = FluidizedBedReactor(
            diameter=0.15,
            height=1.0,
            T=T,
            P=P,
            catalyst_properties=catalyst,
            catalyst_mass=2.0
        )
        
        result = reactor.solve_steady_state(Q_CH4_in=0.01, residence_time=res_time)
        
        # H2 production rate (mol/hr)
        H2_rate = result['n_H2'] / res_time * 3600
        
        # Maximize H2 production (minimize negative)
        return -H2_rate
        
    except Exception as e:
        return 1e10  # Penalty for infeasible solutions

def main():
    print("="*70)
    print("PROCESS OPTIMIZATION EXAMPLE")
    print("="*70)
    
    print("\nOptimizing for maximum H2 production rate...")
    print("Decision variables:")
    print("  - Temperature (600-1000°C)")
    print("  - Pressure (1-20 bar)")
    print("  - Residence time (1-24 hours)")
    
    # Define bounds
    bounds = [
        (600, 1000),  # Temperature (°C)
        (1, 20),      # Pressure (bar)
        (1, 24)       # Residence time (hours)
    ]
    
    # Run optimization
    result = differential_evolution(
        objective_function,
        bounds,
        maxiter=50,
        popsize=10,
        disp=True,
        seed=42
    )
    
    # Extract optimal conditions
    T_opt, P_opt, res_time_opt = result.x
    H2_rate_opt = -result.fun
    
    print("\n" + "="*70)
    print("OPTIMAL CONDITIONS")
    print("="*70)
    print(f"Temperature: {T_opt:.1f}°C")
    print(f"Pressure: {P_opt:.1f} bar")
    print(f"Residence time: {res_time_opt:.1f} hours")
    print(f"\nMaximum H2 production rate: {H2_rate_opt:.4f} mol/hr")
    
    # Compare with baseline
    baseline_rate = -objective_function([850, 5, 10])
    improvement = ((H2_rate_opt - baseline_rate) / baseline_rate) * 100
    
    print(f"\nComparison with baseline (850°C, 5 bar, 10 hrs):")
    print(f"  Baseline: {baseline_rate:.4f} mol/hr")
    print(f"  Optimized: {H2_rate_opt:.4f} mol/hr")
    print(f"  Improvement: {improvement:+.1f}%")

if __name__ == "__main__":
    main()
