"""Unit tests for reactor models.

These cover the analytic CSTR solver (post BUG-1/BUG-2 fix) and the
CC-MPR H2 accumulation path (post BUG-3 fix).
"""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.reactors import FluidizedBedReactor, CounterCurrentMPR
from core.catalyst import CatalystProperties


def _make_fbr(T_C=850, P_bar=5, m_cat=1.0):
    catalyst = CatalystProperties(catalyst_type='hematite')
    return FluidizedBedReactor(
        diameter=0.1,
        height=1.0,
        T=T_C + 273.15,
        P=P_bar * 1e5,
        catalyst_properties=catalyst,
        catalyst_mass=m_cat,
    )


def test_reactor_initialization():
    r = _make_fbr()
    assert r.V_reactor > 0


def test_cstr_atom_balance():
    """Atom balance must close to machine precision."""
    r = _make_fbr()
    F_in = 0.01
    res = r.solve_steady_state(Q_CH4_in=F_in)

    # Carbon balance: CH4_in = CH4_out + C_out
    C_in = F_in
    C_out = res['n_CH4'] + res['n_C']
    assert abs(C_out - C_in) / C_in < 1e-9

    # Hydrogen balance: 4·CH4_in = 4·CH4_out + 2·H2_out
    H_in = 4 * F_in
    H_out = 4 * res['n_CH4'] + 2 * res['n_H2']
    assert abs(H_out - H_in) / H_in < 1e-9


def test_cstr_conversion_increases_with_temperature():
    """Kinetics are Arrhenius — hotter reactor should convert more."""
    x_lo = _make_fbr(T_C=800).solve_steady_state(Q_CH4_in=0.01)['conversion']
    x_hi = _make_fbr(T_C=950).solve_steady_state(Q_CH4_in=0.01)['conversion']
    assert x_hi > x_lo


def test_cstr_conversion_decreases_with_pressure():
    """Le Chatelier for 1 mol -> 3 mol: raising P suppresses equilibrium."""
    x_lo_p = _make_fbr(P_bar=1).solve_steady_state(Q_CH4_in=0.01)['conversion']
    x_hi_p = _make_fbr(P_bar=20).solve_steady_state(Q_CH4_in=0.01)['conversion']
    assert x_hi_p < x_lo_p


def test_cstr_equilibrium_cap():
    """Even with infinite catalyst, conversion cannot exceed equilibrium."""
    r = _make_fbr(T_C=850, P_bar=5, m_cat=1e6)
    X = r.solve_steady_state(Q_CH4_in=0.01)['conversion']
    # At 850 C, 5 bar, X_eq ~= 60%
    assert X <= 62.0


def test_cstr_zero_feed():
    r = _make_fbr()
    res = r.solve_steady_state(Q_CH4_in=0.0)
    assert res['n_H2'] == 0.0
    assert res['conversion'] == 0.0


def test_ccmpr_h2_accumulation():
    """BUG-3 regression: H2 from final stage must not be lost."""
    catalyst = CatalystProperties(catalyst_type='hematite')
    cc = CounterCurrentMPR(
        n_reactors=3,
        pressure_profile=[1e5, 4e5, 12e5],
        temperature=850 + 273.15,
        reactor_params={
            'diameter': 0.1,
            'height': 1.0,
            'catalyst': catalyst,
            'catalyst_mass': 1.0,
        },
    )
    F_in = 0.01
    res = cc.solve_system(Q_CH4_feed=F_in, M_catalyst_circ=0.1)

    # H2_production = 2 * CH4_converted (stoichiometry)
    CH4_converted = F_in - res['n_CH4_out'][-1]
    assert abs(res['H2_production'] - 2 * CH4_converted) / (2 * CH4_converted) < 1e-6

    # Every stage must contribute some H2 (including the last)
    assert (res['n_H2_stage'] > 0).all()


def test_ccmpr_beats_single_stage():
    """Product extraction between stages should beat a single-pass FBR."""
    catalyst = CatalystProperties(catalyst_type='hematite')
    fbr = _make_fbr(P_bar=5)
    x_single = fbr.solve_steady_state(Q_CH4_in=0.01)['conversion']
    cc = CounterCurrentMPR(
        n_reactors=3,
        pressure_profile=[1e5, 4e5, 12e5],
        temperature=850 + 273.15,
        reactor_params={
            'diameter': 0.1,
            'height': 1.0,
            'catalyst': catalyst,
            'catalyst_mass': 1.0,
        },
    )
    x_multi = cc.solve_system(Q_CH4_feed=0.01, M_catalyst_circ=0.1)['total_conversion']
    assert x_multi > x_single


if __name__ == "__main__":
    pytest.main([__file__, '-v'])
