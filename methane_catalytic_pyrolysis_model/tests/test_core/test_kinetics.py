"""Unit tests for kinetics module"""
import pytest
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.kinetics import arrhenius_rate, temperature_sensitivity

def test_arrhenius_rate():
    """Test Arrhenius rate calculation"""
    T = 850 + 273.15
    k = arrhenius_rate(T)
    assert k > 0, "Rate constant must be positive"

def test_temperature_sensitivity():
    """Test rate increases with temperature"""
    T_base = 800 + 273.15
    T_high = 900 + 273.15
    ratio = temperature_sensitivity(T_base, T_high)
    assert ratio > 1, "Rate should increase with temperature"

if __name__ == "__main__":
    pytest.main([__file__, '-v'])
