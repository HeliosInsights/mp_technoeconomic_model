"""Utility functions"""
import numpy as np
import json
from pathlib import Path

def load_config(config_path):
    """Load configuration file"""
    with open(config_path, 'r') as f:
        return json.load(f)

def save_results(results, filepath):
    """Save results to JSON"""
    # Convert numpy arrays to lists
    results_serializable = {}
    for key, val in results.items():
        if isinstance(val, np.ndarray):
            results_serializable[key] = val.tolist()
        else:
            results_serializable[key] = val
    
    with open(filepath, 'w') as f:
        json.dump(results_serializable, f, indent=2)

def unit_conversions():
    """Common unit conversions"""
    return {
        'bar_to_Pa': 1e5,
        'kg_to_mol_H2': 1000 / 2.016,
        'kg_to_mol_CH4': 1000 / 16.04,
        'kg_to_mol_C': 1000 / 12.01
    }

def hydrogen_purity(n_H2, n_CH4):
    """Calculate H2 mole fraction"""
    total = n_H2 + n_CH4
    return (n_H2 / total * 100) if total > 0 else 0

def carbon_yield(n_C, m_catalyst):
    """Calculate carbon yield (g_C/g_catalyst)"""
    MW_C = 12.01
    return (n_C * MW_C) / (m_catalyst * 1000)

if __name__ == "__main__":
    print("Utils module test")
    conv = unit_conversions()
    print(f"1 bar = {conv['bar_to_Pa']} Pa")
