"""
Reactor models for Methane Pyrolysis catalytic process

Includes:
- Fluidized Bed Reactor (FBR)
- Counter-Current Multiple Pressure Reactor (CC-MPR)
- Parallel MPR

Rate-unit convention
--------------------
Heterogeneous catalytic rates are expressed in mol/(kg_cat·s). The
apparent rate constant k therefore has units of m^3/(kg_cat·s) so that
r = k · C · activity gives mol/(kg_cat·s) when C is in mol/m^3. CSTR
balances multiply r by m_cat [kg] to recover mol/s, matching the molar
flow basis of F_in.
"""

import numpy as np
from scipy.integrate import odeint, solve_ivp
from typing import Dict, List, Optional, Tuple
import warnings

from .thermodynamics import MP_catalytic_Thermodynamics, equilibrium_conversion
from .kinetics import MP_catalytic_Kinetics
from .catalyst import CatalystProperties, CarbonDeposition, CatalystDeactivation
from methane_catalytic_pyrolysis_model.constants.physical import R


def _inhibited_equilibrium_conversion(T: float, P_Pa: float, r_H2: float) -> float:
    """
    Equilibrium conversion cap for CH4 → C + 2H2 with H2 already in the feed.

    Derivation: Kp = (2X + r)² · P_bar / [(1−X)(1+r+X)] where r = n_H2/n_CH4.
    Setting equal to the Kp back-computed from the pure-CH4 TEL gives the quadratic
        (4P + Kp)X² + r(4P + Kp)X + (r²P − Kp(1+r)) = 0
    which has a closed-form solution. No changes to thermodynamics.py are needed.

    Args:
        T:    Temperature (K)
        P_Pa: Pressure (Pa) — same units as equilibrium_conversion()
        r_H2: Molar H2/CH4 ratio in the feed entering this stage

    Returns:
        Inhibited equilibrium conversion (0–1). Equal to pure-CH4 TEL when r_H2=0.
    """
    if r_H2 <= 0.0:
        return float(equilibrium_conversion(T, P_Pa))

    P_bar = P_Pa / 1e5

    # Back-compute Kp from the existing pure-CH4 equilibrium function
    X0 = float(np.clip(equilibrium_conversion(T, P_Pa), 1e-6, 1.0 - 1e-6))
    Kp = 4.0 * X0 ** 2 * P_bar / (1.0 - X0 ** 2)

    # Solve (4P + Kp)X² + r(4P + Kp)X + (r²P − Kp(1+r)) = 0
    r = r_H2
    A = 4.0 * P_bar + Kp
    c = r ** 2 * P_bar - Kp * (1.0 + r)
    disc = (r * A) ** 2 - 4.0 * A * c
    if disc < 0.0:
        return 0.0

    X1 = (-r * A + np.sqrt(disc)) / (2.0 * A)
    X2 = (-r * A - np.sqrt(disc)) / (2.0 * A)

    for X in sorted([X1, X2], reverse=True):
        if 0.0 <= X <= 1.0:
            return float(X)
    return 0.0



class FluidizedBedReactor:
    """
    Fluidized bed reactor model for Hazer process
    """
    
    def __init__(
        self,
        diameter: float,
        height: float,
        T: float,
        P: float,
        catalyst_properties: CatalystProperties,
        catalyst_mass: float
    ):
        """
        Initialize reactor
        
        Args:
            diameter: Reactor diameter (m)
            height: Reactor height (m)
            T: Operating temperature (K)
            P: Operating pressure (Pa)
            catalyst_properties: CatalystProperties object
            catalyst_mass: Mass of catalyst in reactor (kg)
        """
        self.D = diameter
        self.H = height
        self.T = T
        self.P = P
        self.catalyst_props = catalyst_properties
        self.m_cat = catalyst_mass
        
        # Reactor geometry
        self.V_reactor = np.pi * (self.D / 2)**2 * self.H
        self.A_cross = np.pi * (self.D / 2)**2
        
        # Initialize models
        self.thermo = MP_catalytic_Thermodynamics(T, P)
        self.kinetics = MP_catalytic_Kinetics(T, P, catalyst_mass, catalyst_properties.d_particle)
        self.carbon_dep = CarbonDeposition(catalyst_properties)
        self.deactivation = CatalystDeactivation(catalyst_properties)
        
        # State variables
        self.state = {
            'n_CH4': 0.0,
            'n_H2': 0.0,
            'n_C': 0.0,
            'T': T,
            'carbon_loading': 0.0,
            'activity': 1.0
        }
        
    def mass_balance_ode(self, t: float, y: np.ndarray, Q_CH4_in: float) -> np.ndarray:
        """
        ODE system for mass balance
        
        dy/dt = f(t, y)
        
        y = [n_CH4, n_H2, n_C, carbon_loading]
        
        Args:
            t: Time (s)
            y: State vector
            Q_CH4_in: Methane inlet flow rate (mol/s)
            
        Returns:
            dy/dt
        """
        n_CH4, n_H2, n_C, carbon_loading = y
        
        # Calculate concentrations
        C_CH4 = n_CH4 / self.V_reactor if n_CH4 > 0 else 0.0
    
        
        # Update catalyst activity
        coverage = carbon_loading / 75.0  # Normalize by max loading
        activity = self.deactivation.update_activity(carbon_loading, 0.1, self.T)
        
        # Reaction rates
        rates = self.kinetics.overall_rate(C_CH4, activity, coverage)
    

        
        # Mass balances
        dn_CH4_dt = Q_CH4_in + rates['r_CH4'] * self.m_cat
        dn_H2_dt = rates['r_H2'] * self.m_cat
        dn_C_dt = rates['r_C'] * self.m_cat
        dcarbon_loading_dt = rates['r_C']
        
        return np.array([dn_CH4_dt, dn_H2_dt, dn_C_dt, dcarbon_loading_dt])
    
    def solve_transient(
        self,
        Q_CH4_in: float,
        t_final: float = 3600.0,
        n_points: int = 100
    ) -> Dict[str, np.ndarray]:
        """
        Solve transient mass balance
        
        Args:
            Q_CH4_in: Methane inlet flow rate (mol/s)
            t_final: Simulation time (s)
            n_points: Number of time points
            
        Returns:
            Dictionary of time series
        """
        # Initial conditions
        y0 = np.array([0.0, 0.0, 0.0, 0.0])  # [n_CH4, n_H2, n_C, carbon_loading]
        
        # Time points
        t_eval = np.linspace(0, t_final, n_points)
        
        # Solve ODE
        sol = solve_ivp(
            fun=lambda t, y: self.mass_balance_ode(t, y, Q_CH4_in),
            t_span=(0, t_final),
            y0=y0,
            t_eval=t_eval,
            method='LSODA'
        )
        
        # Extract solution
        results = {
            'time': sol.t,
            'n_CH4': sol.y[0],
            'n_H2': sol.y[1],
            'n_C': sol.y[2],
            'carbon_loading': sol.y[3],
            'T': np.ones_like(sol.t) * self.T
        }
        
        # Calculate derived quantities
        results['conversion'] = self._calculate_conversion(results, Q_CH4_in, t_final)
        results['H2_purity'] = self._calculate_H2_purity(results)
        results['activity'] = self._calculate_activity(results)
        
        return results
    
    def solve_steady_state(
        self,
        Q_CH4_in: float,
        residence_time: float = 3600.0, #Not called in the current implementation, to review
        activity: float = 1.0,
        carbon_coverage: float = 0.0
    ) -> Dict[str, float]:
        """
        Analytic CSTR steady-state solution for methane pyrolysis.

        The Methane Pyrolysis catalytic process is modelled as Hazer FBR which is as a continuous-stirred-tank reactor
        with first-order kinetics in CH4 and mole expansion 1 -> 3.

        Balance:
            F_in · X = r_consumption(X) · m_cat
        with outlet concentration (isothermal, isobaric):
            C_CH4 = P(1-X) / ((1+2X)·R·T)
        and rate r = k_eff · C_CH4  [mol/(kg_cat·s)].

        Substituting and defining
            Da = k_eff · m_cat · P / (F_in · R · T)
        gives the quadratic
            2·X² + (1 + Da)·X − Da = 0
            X = ( -(1+Da) + sqrt((1+Da)² + 8·Da) ) / 4

        Args:
            Q_CH4_in: Methane inlet molar flow (mol/s)
            residence_time: Legacy arg, retained for signature compatibility
            activity: Catalyst activity 0-1 (multiplies k)
            carbon_coverage: Surface coverage 0-1 (affects carbon rate only)

        Returns:
            Dict with conversion (%), outlet molar flows (mol/s), concentrations
            and derived diagnostics. Numerical values are per-second flows unless
            otherwise noted.
        """
        if Q_CH4_in <= 0:
            return {
                'n_CH4': 0.0, 'n_H2': 0.0, 'n_C': 0.0,
                'carbon_loading': 0.0, 'conversion': 0.0,
                'H2_purity': 0.0, 'activity': activity,
                'T': self.T, 'P': self.P, 'Da': 0.0, 'solver': 'cstr'
            }

        # Effective rate constant at reactor T, including pressure enhancement
        # and catalyst activity. Units: m^3/(kg_cat·s).
        k_base = self.kinetics.k_decomp
        P_bar = self.P / 1e5
        enhancement = self.kinetics.pressure_enhanced_rate(1.0, P_bar)
        k_eff = k_base * activity * enhancement

        # Damkohler number (dimensionless)
        Da = k_eff * self.m_cat * self.P / (Q_CH4_in * R * self.T)

        # Solve 2X^2 + (1+Da)X - Da = 0 for X in [0,1]
        a = 2.0
        b = 1.0 + Da
        c = -Da
        disc = b * b - 4.0 * a * c
        X = (-b + np.sqrt(disc)) / (2.0 * a)
        X = float(np.clip(X, 0.0, 1.0))

        # Cap by thermodynamic equilibrium conversion. equilibrium_conversion
        # returns a fraction in [0, 1] that already accounts for mole expansion
        # and the pressure term (Keq = 4·P·X^3 / ((1-X)(1+2X)^2)).
        try:
            X_eq = float(equilibrium_conversion(self.T, self.P))
            X_eq = max(0.0, min(1.0, X_eq))
            if X_eq > 0:
                X = min(X, X_eq)
        except Exception:
            pass

        # Outlet molar flows (mol/s)
        n_CH4_out = Q_CH4_in * (1.0 - X)
        n_H2_out = 2.0 * Q_CH4_in * X
        n_C_out = Q_CH4_in * X

        # Outlet concentration and H2 mole fraction
        y_H2 = (2.0 * X) / (1.0 + 2.0 * X) if X > 0 else 0.0
        H2_purity = y_H2 * 100.0

        # Carbon loading estimate (mol_C per kg_cat at this operating point,
        # per hour of residence). The CSTR solution has no inherent timescale
        # for catalyst loading, so we report instantaneous deposition rate.
        r_C_per_kg = (n_C_out * (1.0 - carbon_coverage)) / max(self.m_cat, 1e-9)

        return {
            'n_CH4': n_CH4_out,
            'n_H2': n_H2_out,
            'n_C': n_C_out,
            'carbon_loading': r_C_per_kg,  # mol_C / (kg_cat · s)
            'conversion': X * 100.0,
            'H2_purity': H2_purity,
            'activity': activity,
            'T': self.T,
            'P': self.P,
            'Da': Da,
            'solver': 'cstr'
        }
    
    def _calculate_conversion(self, results: Dict, Q_CH4_in: float, t_final: float) -> float:
        """Calculate methane conversion"""
        CH4_in_total = Q_CH4_in * t_final
        CH4_converted = results['n_C'][-1]
        
        if CH4_in_total > 0:
            return (CH4_converted / CH4_in_total) * 100
        return 0.0
    
    def _calculate_H2_purity(self, results: Dict) -> np.ndarray:
        """Calculate H2 purity in product gas"""
        n_H2 = results['n_H2']
        n_CH4 = results['n_CH4']
        
        total_gas = n_H2 + n_CH4
        purity = np.zeros_like(n_H2)
        
        mask = total_gas > 0
        purity[mask] = (n_H2[mask] / total_gas[mask]) * 100
        
        return purity
    
    def _calculate_activity(self, results: Dict) -> np.ndarray:
        """Calculate catalyst activity over time"""
        carbon_loading = results['carbon_loading']
        max_loading = 75.0
        
        coverage = carbon_loading / max_loading
        activity = np.ones_like(coverage)
        
        mask = coverage < 0.8
        activity[mask] = 1.0 - 0.6 * coverage[mask]
        activity[~mask] = 0.4
        
        return activity


class CounterCurrentMPR:
    """
    Counter-current multiple pressure reactor system
    """
    
    def __init__(
        self,
        n_reactors: int,
        pressure_profile: List[float],
        temperature: float,
        reactor_params: Dict
    ):
        """
        Initialize CC-MPR system
        
        Args:
            n_reactors: Number of reactors in series
            pressure_profile: List of pressures for each reactor (Pa)
            temperature: Operating temperature (K)
            reactor_params: Dictionary with reactor configuration
        """
        self.n_reactors = n_reactors
        self.P_profile = pressure_profile
        self.T = temperature
        
        # Create individual reactors
        self.reactors = []
        for i in range(n_reactors):
            reactor = FluidizedBedReactor(
                diameter=reactor_params['diameter'],
                height=reactor_params['height'],
                T=temperature,
                P=pressure_profile[i],
                catalyst_properties=reactor_params['catalyst'],
                catalyst_mass=reactor_params['catalyst_mass']
            )
            self.reactors.append(reactor)
        
    def solve_system(
        self,
        Q_CH4_feed: float,
        M_catalyst_circ: float,
        max_iter: int = 50,
        tol: float = 1e-4
    ) -> Dict:
        """
        Solve steady-state CC-MPR system with counter-current flows.

        Per patent US 2024/0327212 A1 (§[0061], Fig. 1, Fig. 8):
          Gas:      stage 0 (high P) → stage 1 → stage n-1 (low P)
          Catalyst: stage n-1 (low P, fresh) → stage 1 → stage 0 (high P, spent)

        pressure_profile must therefore be ordered HIGH→LOW
        (e.g. [12e5, 4e5, 1e5] Pa).

        Args:
            Q_CH4_feed: Total methane feed rate (mol/s)
            M_catalyst_circ: Catalyst circulation rate (kg/s)
            max_iter: Maximum iterations
            tol: Convergence tolerance

        Returns:
            Dictionary of system performance
        """
        # Per-reactor state arrays
        n_CH4_in = np.zeros(self.n_reactors)   # CH4 entering stage i
        n_CH4_out = np.zeros(self.n_reactors)  # CH4 leaving stage i
        n_H2_stage = np.zeros(self.n_reactors)  # H2 produced in stage i
        n_H2_in  = np.zeros(self.n_reactors)   # H2 co-feed entering stage i
        n_C = np.zeros(self.n_reactors)
        catalyst_loading = np.zeros(self.n_reactors)
        catalyst_activity = np.ones(self.n_reactors)

        # Gas feed enters stage 0 (high-pressure stage per patent)
        n_CH4_in[0] = Q_CH4_feed
        # n_H2_in[0] = 0 (fresh feed, no H2)
        catalyst_loading[-1] = 0.0  # Fresh catalyst enters at last (low-P) stage per patent

        iteration = 0
        for iteration in range(max_iter):
            n_CH4_out_old = n_CH4_out.copy()

            # Forward pass (gas flow: stage 0 -> stage n-1)
            for i in range(self.n_reactors):
                result = self.reactors[i].solve_steady_state(
                    n_CH4_in[i],
                    residence_time=3600,
                    activity=catalyst_activity[i]
                )

                # Apply H2-inhibited equilibrium cap (product inhibition).
                # solve_steady_state() caps at the pure-CH4 TEL; here we tighten
                # that cap to account for H2 already present in the stage feed.
                X_raw = result['conversion'] / 100.0
                if n_CH4_in[i] > 1e-12:
                    r_h2 = n_H2_in[i] / n_CH4_in[i]
                    X_eq_inh = _inhibited_equilibrium_conversion(
                        self.T, self.P_profile[i], r_h2
                    )
                    X_capped = min(X_raw, X_eq_inh)
                else:
                    X_capped = X_raw

                n_CH4_out[i] = n_CH4_in[i] * (1.0 - X_capped)
                n_H2_stage[i] = 2.0 * n_CH4_in[i] * X_capped
                n_C[i] = n_CH4_in[i] * X_capped

                # Feed unreacted CH4 and accumulated H2 to next stage
                if i < self.n_reactors - 1:
                    n_CH4_in[i + 1] = n_CH4_out[i]
                    n_H2_in[i + 1]  = n_H2_in[i] + n_H2_stage[i]

            # Backward pass (catalyst flow: last -> first stage)
            for i in range(self.n_reactors - 2, -1, -1):
                catalyst_loading[i] = (
                    catalyst_loading[i + 1] + n_C[i + 1] / max(M_catalyst_circ, 1e-12)
                )
                deactivation = CatalystDeactivation(self.reactors[i].catalyst_props)
                catalyst_activity[i] = deactivation.update_activity(
                    catalyst_loading[i], 3600, self.T
                )

            # Convergence on CH4 outlet profile
            denom = np.maximum(np.abs(n_CH4_out_old), 1e-10)
            error = float(np.max(np.abs(n_CH4_out - n_CH4_out_old) / denom))
            if error < tol and iteration > 0:
                break

        # Total H2 leaving the system = sum of H2 produced in every stage.
        # (Previously the last stage's H2 was lost because accumulation only
        # ran while i < n-1.)
        H2_total = float(n_H2_stage.sum())

        # Cumulative H2 profile along gas flow for diagnostics
        n_H2_cumulative = np.cumsum(n_H2_stage)

        # Per-stage conversion (based on CH4 entering that stage)
        conversions = []
        for i in range(self.n_reactors):
            feed = n_CH4_in[i]
            conv = ((feed - n_CH4_out[i]) / feed * 100.0) if feed > 0 else 0.0
            conversions.append(conv)

        total_conversion = (
            (Q_CH4_feed - n_CH4_out[-1]) / Q_CH4_feed * 100.0
            if Q_CH4_feed > 0 else 0.0
        )

        return {
            'n_CH4_in': n_CH4_in,
            'n_CH4_out': n_CH4_out,
            'n_CH4': n_CH4_out,            # backward compat
            'n_H2_stage': n_H2_stage,
            'n_H2': n_H2_cumulative,
            'n_C': n_C,
            'conversions': conversions,
            'catalyst_loading': catalyst_loading,
            'catalyst_activity': catalyst_activity,
            'total_conversion': total_conversion,
            'H2_production': H2_total,
            'C_production': float(n_C.sum()),
            'iterations': iteration + 1
        }


class ParallelMPR:
    """
    Parallel multiple pressure reactor system
    """
    
    def __init__(self, n_reactors: int, pressure_profile: List[float], temperature: float, reactor_params: Dict):
        self.n_reactors = n_reactors
        self.P_profile = pressure_profile
        self.T = temperature
        self.reactors = [
            FluidizedBedReactor(
                diameter=reactor_params['diameter'],
                height=reactor_params['height'],
                T=temperature,
                P=P,
                catalyst_properties=reactor_params['catalyst'],
                catalyst_mass=reactor_params['catalyst_mass']
            )
            for P in pressure_profile
        ]
    
    def solve_system(self, Q_CH4_feed: float) -> Dict:
        """Solve parallel MPR system"""
        # Split feed equally among reactors
        Q_CH4_per_reactor = Q_CH4_feed / self.n_reactors
        
        results = []
        for reactor in self.reactors:
            result = reactor.solve_steady_state(Q_CH4_per_reactor)
            results.append(result)
        
        # Aggregate results
        total_conversion = sum(r['conversion'] for r in results) / self.n_reactors
        total_H2 = sum(r['n_H2'] for r in results)
        total_C = sum(r['n_C'] for r in results)
        
        return {
            'reactor_results': results,
            'total_conversion': total_conversion,
            'H2_production': total_H2,
            'C_production': total_C
        }


if __name__ == "__main__":
    print("="*70)
    print("METHANE PYROLYSIS CATALYTIC REACTORS MODULE TEST")
    print("="*70)
    
    # Test single FBR
    from core.catalyst import CatalystProperties
    
    cat_props = CatalystProperties(catalyst_type='hematite', particle_diameter=0.001)
    
    reactor = FluidizedBedReactor(
        diameter=0.1,
        height=1.0,
        T=850 + 273.15,
        P=5e5,
        catalyst_properties=cat_props,
        catalyst_mass=1.0
    )
    
    print("\nSINGLE FLUIDIZED BED REACTOR")
    print("-"*70)
    result = reactor.solve_steady_state(Q_CH4_in=0.01, residence_time=3600)
    
    print(f"Conversion: {result['conversion']:.1f}%")
    print(f"H2 purity: {result['H2_purity']:.1f}%")
    print(f"Carbon produced: {result['n_C']:.3f} mol")
    print(f"Hydrogen produced: {result['n_H2']:.3f} mol")
    
    # Test CC-MPR
    print("\n\nCOUNTER-CURRENT MPR")
    print("-"*70)
    
    reactor_params = {
        'diameter': 0.1,
        'height': 1.0,
        'catalyst': cat_props,
        'catalyst_mass': 1.0
    }
    
    cc_mpr = CounterCurrentMPR(
        n_reactors=3,
        pressure_profile=[12e5, 4e5, 1e5],  # HIGH→LOW per patent
        temperature=850 + 273.15,
        reactor_params=reactor_params
    )
    
    result = cc_mpr.solve_system(Q_CH4_feed=0.01, M_catalyst_circ=0.1)
    
    print(f"Total conversion: {result['total_conversion']:.1f}%")
    print(f"Total H2 production: {result['H2_production']:.3f} mol")
    print(f"Total C production: {result['C_production']:.3f} mol")
    print(f"\nPer reactor:")
    for i, conv in enumerate(result['conversions']):
        print(f"  R{i+1}: {conv:.1f}% conversion")
