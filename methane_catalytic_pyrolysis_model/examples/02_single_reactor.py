"""
Example: Single Fluidized Bed Reactor Simulation

This example demonstrates how to model a single fluidized bed reactor
operating at different temperatures and pressures.
"""

import sys
sys.path.append('..')

from core.reactors import FluidizedBedReactor
from core.catalyst import CatalystProperties
import matplotlib.pyplot as plt
import numpy as np

def main():
    print("="*70)
    print("SINGLE FLUIDIZED BED REACTOR EXAMPLE")
    print("="*70)
    
    # Create catalyst properties
    catalyst = CatalystProperties(
        catalyst_type='hematite',
        particle_diameter=0.001,  # 1 mm
        density=5000,
        surface_area=10.0
    )
    
    # Define operating conditions
    temperatures = [800, 850, 900]  # °C
    pressures = [1, 5, 10]  # bar
    
    print("\nSimulating reactor performance...")
    print(f"{'T (°C)':<10} {'P (bar)':<10} {'Conversion':<15} {'H2 Purity':<15}")
    print("-"*70)
    
    results = []
    
    for T_c in temperatures:
        for P_bar in pressures:
            # Create reactor
            reactor = FluidizedBedReactor(
                diameter=0.15,  # 15 cm
                height=1.0,     # 1 m
                T=T_c + 273.15,
                P=P_bar * 1e5,
                catalyst_properties=catalyst,
                catalyst_mass=2.0  # 2 kg
            )
            
            # Solve
            result = reactor.solve_steady_state(
                Q_CH4_in=0.01,  # 0.01 mol/s
                residence_time=3600  # 1 hour
            )
            
            results.append({
                'T': T_c,
                'P': P_bar,
                'conversion': result['conversion'],
                'H2_purity': result['H2_purity']
            })
            
            print(f"{T_c:<10} {P_bar:<10} {result['conversion']:<15.1f} {result['H2_purity']:<15.1f}")
    
    # Plot results
    plot_results(results)
    
    print("\n✓ Simulation complete! Check the plots.")

def plot_results(results):
    """Plot performance vs temperature and pressure"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    
    # Group by pressure
    pressures = [1, 5, 10]
    for P in pressures:
        data = [r for r in results if r['P'] == P]
        temps = [d['T'] for d in data]
        convs = [d['conversion'] for d in data]
        purities = [d['H2_purity'] for d in data]
        
        ax1.plot(temps, convs, 'o-', label=f'{P} bar', linewidth=2, markersize=8)
        ax2.plot(temps, purities, 's-', label=f'{P} bar', linewidth=2, markersize=8)
    
    ax1.set_xlabel('Temperature (°C)', fontsize=12)
    ax1.set_ylabel('Methane Conversion (%)', fontsize=12)
    ax1.set_title('Conversion vs Temperature', fontsize=14)
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    
    ax2.set_xlabel('Temperature (°C)', fontsize=12)
    ax2.set_ylabel('H₂ Purity (%)', fontsize=12)
    ax2.set_title('H₂ Purity vs Temperature', fontsize=14)
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('single_reactor_results.png', dpi=300)
    print("\n✓ Plot saved as 'single_reactor_results.png'")

if __name__ == "__main__":
    main()
