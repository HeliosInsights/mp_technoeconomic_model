"""
Example: Counter-Current Multiple Pressure Reactor (CC-MPR)

This example demonstrates the CC-MPR configuration with 3 reactors
operating at increasing pressures (1, 4, 12 bar).
"""

import sys
sys.path.append('..')

from core.reactors import CounterCurrentMPR
from core.catalyst import CatalystProperties
import matplotlib.pyplot as plt

def main():
    print("="*70)
    print("COUNTER-CURRENT MPR EXAMPLE")
    print("="*70)
    
    # Create catalyst
    catalyst = CatalystProperties(catalyst_type='hematite', particle_diameter=0.001)
    
    # Reactor configuration
    reactor_params = {
        'diameter': 0.2,
        'height': 1.5,
        'catalyst': catalyst,
        'catalyst_mass': 3.0
    }
    
    # Create CC-MPR system
    cc_mpr = CounterCurrentMPR(
        n_reactors=3,
        pressure_profile=[1e5, 4e5, 12e5],  # 1, 4, 12 bar
        temperature=850 + 273.15,  # 850°C
        reactor_params=reactor_params
    )
    
    print("\nConfiguration:")
    print("  Reactors: 3")
    print("  Pressures: 1 bar (R1), 4 bar (R2), 12 bar (R3)")
    print("  Temperature: 850°C")
    print("  Gas flow: R1 → R2 → R3 (low to high pressure)")
    print("  Catalyst flow: R3 → R2 → R1 (high to low pressure)")
    
    # Solve system
    print("\nSolving system...")
    result = cc_mpr.solve_system(
        Q_CH4_feed=0.02,  # mol/s
        M_catalyst_circ=0.2  # kg/s
    )
    
    print("\nResults:")
    print(f"  Total conversion: {result['total_conversion']:.1f}%")
    print(f"  H2 production: {result['H2_production']:.3f} mol")
    print(f"  Carbon production: {result['C_production']:.3f} mol")
    print(f"  Iterations: {result['iterations']}")
    
    print("\n  Per reactor:")
    for i in range(3):
        print(f"    R{i+1}: {result['conversions'][i]:.1f}% conversion, "
              f"Activity: {result['catalyst_activity'][i]:.2f}")
    
    # Compare with patent data
    patent_data = [92, 75, 54]  # From Figure 8(a)
    print("\n  Comparison with patent:")
    for i in range(3):
        diff = result['conversions'][i] - patent_data[i]
        print(f"    R{i+1}: Model={result['conversions'][i]:.1f}%, "
              f"Patent={patent_data[i]}%, Diff={diff:+.1f}%")
    
    # Visualize
    visualize_system(result, patent_data)
    print("\n✓ Visualization saved as 'cc_mpr_results.png'")

def visualize_system(result, patent_data):
    """Visualize CC-MPR performance"""
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    reactors = ['R1', 'R2', 'R3']
    pressures = [1, 4, 12]
    
    # Conversions
    ax = axes[0, 0]
    x = range(3)
    ax.bar([i-0.2 for i in x], result['conversions'], 0.4, label='Model', alpha=0.8)
    ax.bar([i+0.2 for i in x], patent_data, 0.4, label='Patent', alpha=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(reactors)
    ax.set_ylabel('Conversion (%)')
    ax.set_title('Conversion per Reactor')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Catalyst activity
    ax = axes[0, 1]
    ax.plot(reactors, result['catalyst_activity'], 'o-', linewidth=2, markersize=10)
    ax.set_ylabel('Catalyst Activity')
    ax.set_title('Catalyst Activity Profile')
    ax.grid(True, alpha=0.3)
    
    # Carbon loading
    ax = axes[1, 0]
    ax.plot(reactors, result['catalyst_loading'], 's-', linewidth=2, markersize=10, color='green')
    ax.set_ylabel('Carbon Loading (mol_C/kg_cat)')
    ax.set_title('Catalyst Carbon Loading')
    ax.grid(True, alpha=0.3)
    
    # System schematic
    ax = axes[1, 1]
    ax.text(0.5, 0.9, 'CC-MPR System', ha='center', fontsize=14, weight='bold')
    ax.text(0.5, 0.7, 'Gas Flow: R1 → R2 → R3', ha='center', fontsize=11)
    ax.text(0.5, 0.6, '(1 bar → 4 bar → 12 bar)', ha='center', fontsize=10, style='italic')
    ax.text(0.5, 0.4, 'Catalyst Flow: R3 → R2 → R1', ha='center', fontsize=11)
    ax.text(0.5, 0.3, '(Counter-current)', ha='center', fontsize=10, style='italic')
    ax.text(0.5, 0.1, f'Total Conversion: {result["total_conversion"]:.1f}%', 
            ha='center', fontsize=12, weight='bold', color='blue')
    ax.axis('off')
    
    plt.tight_layout()
    plt.savefig('cc_mpr_results.png', dpi=300)

if __name__ == "__main__":
    main()
