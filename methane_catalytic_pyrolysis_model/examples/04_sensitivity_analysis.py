"""
Example: Sensitivity Analysis

Analyze how key parameters affect process performance
"""

import sys
sys.path.append('..')

from core.reactors import FluidizedBedReactor
from core.catalyst import CatalystProperties
import matplotlib.pyplot as plt
import numpy as np

def sensitivity_analysis():
    print("="*70)
    print("SENSITIVITY ANALYSIS EXAMPLE")
    print("="*70)
    
    # Base case
    base_params = {
        'T': 850 + 273.15,
        'P': 5e5,
        'particle_size': 0.001,
        'catalyst_mass': 2.0
    }
    
    # Parameters to vary
    param_ranges = {
        'Temperature': (750, 950, 'T', lambda x: x + 273.15),
        'Pressure': (1, 15, 'P', lambda x: x * 1e5),
        'Particle Size': (0.5, 5.0, 'particle_size', lambda x: x / 1000),
        'Catalyst Mass': (1.0, 5.0, 'catalyst_mass', lambda x: x)
    }
    
    results = {}
    
    for param_name, (low, high, key, transform) in param_ranges.items():
        print(f"\nAnalyzing {param_name}...")
        
        values = np.linspace(low, high, 20)
        conversions = []
        h2_purities = []
        
        for val in values:
            params = base_params.copy()
            params[key] = transform(val)
            
            catalyst = CatalystProperties(
                catalyst_type='hematite',
                particle_diameter=params.get('particle_size', 0.001)
            )
            
            reactor = FluidizedBedReactor(
                diameter=0.15,
                height=1.0,
                T=params['T'],
                P=params['P'],
                catalyst_properties=catalyst,
                catalyst_mass=params['catalyst_mass']
            )
            
            result = reactor.solve_steady_state(Q_CH4_in=0.01)
            conversions.append(result['conversion'])
            h2_purities.append(result['H2_purity'])
        
        results[param_name] = {
            'values': values,
            'conversions': conversions,
            'h2_purities': h2_purities
        }
    
    # Plot results
    plot_sensitivity(results)
    print("\n✓ Sensitivity analysis complete! Check 'sensitivity_results.png'")

def plot_sensitivity(results):
    """Plot sensitivity results"""
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    axes = axes.ravel()
    
    for i, (param_name, data) in enumerate(results.items()):
        ax = axes[i]
        
        ax1 = ax
        ax2 = ax.twinx()
        
        line1 = ax1.plot(data['values'], data['conversions'], 
                        'b-o', label='Conversion', linewidth=2, markersize=6)
        line2 = ax2.plot(data['values'], data['h2_purities'], 
                        'r-s', label='H₂ Purity', linewidth=2, markersize=6)
        
        ax1.set_xlabel(param_name, fontsize=11)
        ax1.set_ylabel('Conversion (%)', color='b', fontsize=11)
        ax2.set_ylabel('H₂ Purity (%)', color='r', fontsize=11)
        ax1.tick_params(axis='y', labelcolor='b')
        ax2.tick_params(axis='y', labelcolor='r')
        ax1.grid(True, alpha=0.3)
        
        # Legend
        lines = line1 + line2
        labels = [l.get_label() for l in lines]
        ax1.legend(lines, labels, loc='best', fontsize=9)
    
    plt.tight_layout()
    plt.savefig('sensitivity_results.png', dpi=300)

if __name__ == "__main__":
    sensitivity_analysis()
