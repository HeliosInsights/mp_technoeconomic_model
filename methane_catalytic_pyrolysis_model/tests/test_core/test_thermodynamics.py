"""Unit tests for thermodynamics module"""
import pytest
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.thermodynamics import (
    gibbs_methane_decomposition,
    equilibrium_constant,
    calculate_tel
)

def test_gibbs_negative_at_high_temp():
    """Test that ΔG is negative at high temperatures"""
    T = 1000 + 273.15  # 1000°C
    DeltaG = gibbs_methane_decomposition(T)
    assert DeltaG < 0, "ΔG should be negative at 1000°C"

def test_equilibrium_conversion():
    """Test equilibrium conversion calculation"""
    T = 850 + 273.15
    P = 5e5
    K, alpha = equilibrium_constant(T, P)
    assert 0 <= alpha <= 1, "Conversion must be between 0 and 1"
    assert K > 0, "Equilibrium constant must be positive"

def test_tel_calculation():
    """Test TEL calculation matches patent data"""
    # Patent data: ~75% conversion at 850°C, 4 bar
    tel = calculate_tel(850, 4)
    assert 70 < tel < 80, f"TEL should be ~75% at 850°C, 4 bar, got {tel:.1f}%"

def test_pressure_effect():
    """Test that higher pressure reduces TEL (thermodynamics)"""
    T_celsius = 850
    tel_1bar = calculate_tel(T_celsius, 1)
    tel_10bar = calculate_tel(T_celsius, 10)
    assert tel_1bar > tel_10bar, "TEL should decrease with pressure"

if __name__ == "__main__":
    pytest.main([__file__, '-v'])
