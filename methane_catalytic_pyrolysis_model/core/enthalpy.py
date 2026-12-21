"""
Thermodynamic Enthalpy Calculations Module

Based on NASA 7-term Cp polynomials for accurate enthalpy calculations
Reference: JANAF Thermochemical Tables
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass

# Show all columns
pd.set_option('display.max_columns', None)

# Show all rows
pd.set_option('display.max_rows', None)

# Disable the width limit so it doesn't wrap to a new line
pd.set_option('display.width', None)

# Optional: Clean up decimals to 2 places so the table stays narrow
pd.set_option('display.precision', 2)

# NASA 7-coefficient polynomial format: Cp/R = a1 + a2*T + a3*T^2 + a4*T^3 + a5*T^4
# H/RT = a1 + a2*T/2 + a3*T^2/3 + a4*T^3/4 + a5*T^4/5 + a6/T

@dataclass
class NASACoefficients:
    """NASA 7-term polynomial coefficients for species"""
    name: str
    temp_range: Tuple[float, float]  # (T_low, T_high) in Kelvin
    a1: float
    a2: float
    a3: float
    a4: float
    a5: float
    a6: float  # Integration constant for enthalpy
    a7: float  # Integration constant for entropy


class ThermoDatabase:
    """Database of NASA polynomial coefficients for common species"""

    # NASA coefficients for key species (mid-temperature range: 300-1000K and high: 1000-5000K)
    SPECIES = {
        'CH4': {
            'low': NASACoefficients(
                name='CH4', temp_range=(300, 1000),
                a1=5.14987613, a2=-0.0136709788, a3=4.91800599e-05,
                a4=-4.84743026e-08, a5=1.66693956e-11,
                a6=-1.02466476e+04, a7=-4.64130376
            ),
            'high': NASACoefficients(
                name='CH4', temp_range=(1000, 5000),
                a1=0.074851495, a2=0.0133909467, a3=-5.73285809e-06,
                a4=1.22292535e-09, a5=-1.0181523e-13,
                a6=-9468.34459, a7=18.437318
            )
        },
        'H2': {
            'low': NASACoefficients(
                name='H2', temp_range=(300, 1000),
                a1=2.34433112, a2=0.00798052075, a3=-1.9478151e-05,
                a4=2.01572094e-08, a5=-7.37611761e-12,
                a6=-917.935173, a7=0.683010238
            ),
            'high': NASACoefficients(
                name='H2', temp_range=(1000, 5000),
                a1=3.3372792, a2=-4.94024731e-05, a3=4.99456778e-07,
                a4=-1.79566394e-10, a5=2.00255376e-14,
                a6=-950.158922, a7=-3.20502331
            )
        },
        'C': {  # Graphite, C(gr) reference element — Burcat & Ruscic thermochemical
                # database 7-coefficient fit. Reproduces NIST-JANAF Cp, H − H298 and S
                # at 298, 500, 1000 and 2000 K (tests/test_core/test_nasa_thermo.py).
                # The previous set was wrong in both ranges: H − H298 at 1000 K came
                # out 34 % low (7.8 vs 11.8 kJ/mol).
            'low': NASACoefficients(
                name='C_graphite', temp_range=(300, 1000),
                a1=-0.310872072, a2=0.00440353686, a3=1.90394118e-06,
                a4=-6.38546966e-09, a5=2.98964248e-12,
                a6=-108.650794, a7=1.11382953
            ),
            'high': NASACoefficients(
                name='C_graphite', temp_range=(1000, 5000),
                a1=1.45571829, a2=0.00171702216, a3=-6.97562786e-07,
                a4=1.35277032e-10, a5=-9.67590652e-15,
                a6=-695.138814, a7=-8.52583033
            )
        },
        'N2': {
            'low': NASACoefficients(
                name='N2', temp_range=(300, 1000),
                a1=3.298677, a2=0.0014082404, a3=-3.963222e-06,
                a4=5.641515e-09, a5=-2.444854e-12,
                a6=-1020.8999, a7=3.950372
            ),
            'high': NASACoefficients(
                name='N2', temp_range=(1000, 5000),
                a1=2.92664, a2=0.0014879768, a3=-5.68476e-07,
                a4=1.0097038e-10, a5=-6.753351e-15,
                a6=-922.7977, a7=5.980528
            )
        },
        'CO2': {
            'low': NASACoefficients(
                name='CO2', temp_range=(300, 1000),
                a1=2.35677352, a2=0.00898459677, a3=-7.12356269e-06,
                a4=2.45919022e-09, a5=-1.43699548e-13,
                a6=-48371.9697, a7=9.90105222
            ),
            'high': NASACoefficients(
                name='CO2', temp_range=(1000, 5000),
                a1=3.85746029, a2=0.00441437026, a3=-2.21481404e-06,
                a4=5.23490188e-10, a5=-4.72084164e-14,
                a6=-48759.166, a7=2.27163806
            )
        }
    }

    @classmethod
    def get_coefficients(cls, species: str, temperature: float) -> NASACoefficients:
        """Get appropriate NASA coefficients for species at given temperature"""
        if species not in cls.SPECIES:
            raise ValueError(f"Species {species} not found in database. Available: {list(cls.SPECIES.keys())}")

        species_data = cls.SPECIES[species]

        # Select appropriate temperature range
        if temperature < 1000:
            return species_data['low']
        else:
            return species_data['high']


class Stream:
    """Represents a material stream with thermodynamic properties"""

    def __init__(self,
                 name: str,
                 species: str,
                 mass_flow: float,  # kg/h
                 temperature: float = 298.15,  # K
                 pressure: float = 101325):  # Pa
        self.name = name
        self.species = species
        self.mass_flow = mass_flow
        self.temperature = temperature
        self.pressure = pressure
        self._enthalpy = None

    def calculate_enthalpy(self, T_ref: float = 298.15) -> float:
        """
        Calculate specific enthalpy relative to reference temperature

        Args:
            T_ref: Reference temperature in Kelvin (default 298.15K = 25°C)

        Returns:
            Specific enthalpy in kJ/kg
        """
        R = 8.314  # J/(mol·K)

        # Get NASA coefficients
        coef = ThermoDatabase.get_coefficients(self.species, self.temperature)

        T = self.temperature

        # Calculate H/RT using NASA polynomial
        H_over_RT = (coef.a1 +
                     coef.a2 * T / 2 +
                     coef.a3 * T**2 / 3 +
                     coef.a4 * T**3 / 4 +
                     coef.a5 * T**4 / 5 +
                     coef.a6 / T)

        # H in J/mol
        H_molar = H_over_RT * R * T

        # Reference enthalpy at T_ref
        coef_ref = ThermoDatabase.get_coefficients(self.species, T_ref)
        H_over_RT_ref = (coef_ref.a1 +
                        coef_ref.a2 * T_ref / 2 +
                        coef_ref.a3 * T_ref**2 / 3 +
                        coef_ref.a4 * T_ref**3 / 4 +
                        coef_ref.a5 * T_ref**4 / 5 +
                        coef_ref.a6 / T_ref)
        H_molar_ref = H_over_RT_ref * R * T_ref

        # Delta H in J/mol
        delta_H_molar = H_molar - H_molar_ref

        # Convert to kJ/kg
        molecular_weights = {
            'CH4': 16.042,
            'H2': 2.016,
            'C': 12.011,
            'N2': 28.014,
            'CO2': 44.01
        }

        MW = molecular_weights.get(self.species, 1.0)
        delta_H_specific = delta_H_molar / MW / 1000  # kJ/kg

        self._enthalpy = delta_H_specific
        return delta_H_specific

    def get_enthalpy_flow(self, T_ref: float = 298.15) -> float:
        """
        Get total enthalpy flow rate in kW

        Returns:
            Enthalpy flow rate in kW
        """
        h_specific = self.calculate_enthalpy(T_ref)
        # mass_flow in kg/h, h_specific in kJ/kg
        # Convert to kW: (kg/h * kJ/kg) / 3600 s/h
        return self.mass_flow * h_specific / 3.6

    def __repr__(self):
        return f"Stream(name='{self.name}', species='{self.species}', m={self.mass_flow:.2f} kg/h, T={self.temperature:.1f}K)"


class EnthalpyCalculator:
    """
    Calculate process energy requirements and heat integration
    """

    def __init__(self):
        self.streams: Dict[str, Stream] = {}

    def add_stream(self, stream: Stream) -> None:
        """Add a stream to the calculator"""
        self.streams[stream.name] = stream

    def reaction_enthalpy_ch4_pyrolysis(self, temperature: float = 298.15) -> float:
        """
        Calculate reaction enthalpy for CH4 → C + 2H2

        Args:
            temperature: Reaction temperature in K

        Returns:
            Reaction enthalpy in kJ/mol CH4 (positive = endothermic)
        """
        # Standard enthalpy of formation at 298.15K (kJ/mol)
        Hf_298 = {
            'CH4': -74.87,
            'C': 0.0,  # Graphite is reference state
            'H2': 0.0   # H2 is reference state
        }

        # ΔH_rxn = Σ(products) - Σ(reactants)
        delta_H_298 = (1 * Hf_298['C'] + 2 * Hf_298['H2']) - (1 * Hf_298['CH4'])

        if abs(temperature - 298.15) < 1:
            return delta_H_298

        # For elevated temperatures, need to integrate Cp
        # Simplified: use average Cp correction
        # More accurate would integrate NASA polynomials

        return delta_H_298  # Simplified for now (~75 kJ/mol CH4)

    def calculate_reactor_duty(self,
                              ch4_flow: float,  # kg/h
                              reactor_temp: float = 1223.15,  # K (950°C)
                              feed_temp: float = 673.15) -> Dict[str, float]:  # K (400°C)
        """
        Calculate total thermal duty for methane pyrolysis reactor

        Args:
            ch4_flow: Methane feed rate in kg/h
            reactor_temp: Reaction temperature in K
            feed_temp: Feed preheat temperature in K

        Returns:
            Dictionary with duty breakdown in kW
        """
        R = 8.314  # J/(mol·K)
        MW_CH4 = 16.042  # g/mol

        # Molar flow
        n_ch4 = ch4_flow * 1000 / MW_CH4  # mol/h

        # 1. Sensible heat to bring CH4 from 298K to reaction temperature
        feed_stream = Stream('CH4_feed', 'CH4', ch4_flow, feed_temp)
        reactor_stream = Stream('CH4_reactor', 'CH4', ch4_flow, reactor_temp)

        Q_sensible = (reactor_stream.get_enthalpy_flow() -
                     feed_stream.get_enthalpy_flow())

        # 2. Reaction enthalpy — mol/h × kJ/mol / 3600 s/h = kW
        delta_H_rxn = self.reaction_enthalpy_ch4_pyrolysis(reactor_temp)  # kJ/mol
        Q_reaction = n_ch4 * delta_H_rxn / 3600.0  # kW

        # 3. Total duty
        Q_total = Q_sensible + Q_reaction

        return {
            'sensible_heat_kw': Q_sensible,
            'reaction_heat_kw': Q_reaction,
            'total_duty_kw': Q_total,
            'total_duty_mw': Q_total / 1000
        }

    def heat_recovery_potential(self,
                                product_streams: List[Stream],
                                cool_to_temp: float = 343.15) -> float:  # 70°C
        """
        Calculate heat recovery potential from hot product streams

        Args:
            product_streams: List of hot product streams
            cool_to_temp: Target cooling temperature in K

        Returns:
            Recoverable heat in kW
        """
        Q_recovery = 0

        for stream in product_streams:
            # Current enthalpy
            Q_hot = stream.get_enthalpy_flow()

            # Enthalpy at cooled temperature
            cooled_stream = Stream(
                f"{stream.name}_cold",
                stream.species,
                stream.mass_flow,
                cool_to_temp
            )
            Q_cold = cooled_stream.get_enthalpy_flow()

            Q_recovery += (Q_hot - Q_cold)

        return Q_recovery

    def create_enthalpy_table(self, T_ref: float = 298.15) -> pd.DataFrame:
        """
        Generate comprehensive enthalpy table for all streams

        Returns:
            DataFrame with stream properties and enthalpies
        """
        data = []

        for name, stream in self.streams.items():
            h_specific = stream.calculate_enthalpy(T_ref)
            h_flow = stream.get_enthalpy_flow(T_ref)

            data.append({
                'Stream': name,
                'Species': stream.species,
                'Mass Flow (kg/h)': stream.mass_flow,
                'Temperature (°C)': stream.temperature - 273.15,
                'Temperature (K)': stream.temperature,
                'Specific Enthalpy (kJ/kg)': h_specific,
                'Enthalpy Flow (kW)': h_flow,
                'Enthalpy Flow (MW)': h_flow / 1000
            })

        return pd.DataFrame(data)


if __name__ == "__main__":
    # Example usage
    print("=" * 60)
    print("Methane Pyrolysis - Enthalpy Calculations")
    print("=" * 60)

    calc = EnthalpyCalculator()

    # Example: 7.6 t/h H2 production
    h2_production = 7.6  # t/h
    ch4_required = h2_production * 3.8  # kg CH4 per kg H2
    c_produced = h2_production * 2.9  # kg C per kg H2

    print(f"\nPlant Capacity: {h2_production} t H2/h")
    print(f"CH4 Required: {ch4_required:.2f} t/h")
    print(f"Graphite Produced: {c_produced:.2f} t/h")

    # Calculate reactor duty
    duty = calc.calculate_reactor_duty(
        ch4_flow=ch4_required * 1000,  # Convert to kg/h
        reactor_temp=1223.15,  # 950°C
        feed_temp=673.15  # 400°C preheat
    )

    print(f"\nReactor Thermal Duty:")
    print(f"  Sensible Heat: {duty['sensible_heat_kw']:.0f} kW ({duty['sensible_heat_kw']/1000:.2f} MW)")
    print(f"  Reaction Heat: {duty['reaction_heat_kw']:.0f} kW ({duty['reaction_heat_kw']/1000:.2f} MW)")
    print(f"  Total Duty: {duty['total_duty_kw']:.0f} kW ({duty['total_duty_mw']:.2f} MW)")

    # Create streams
    feed_ch4 = Stream('CH4_feed', 'CH4', ch4_required*1000, 673.15)
    product_h2 = Stream('H2_product', 'H2', h2_production*1000, 1223.15)
    product_c = Stream('C_product', 'C', c_produced*1000, 1223.15)

    calc.add_stream(feed_ch4)
    calc.add_stream(product_h2)
    calc.add_stream(product_c)

    # Heat recovery
    Q_recovery = calc.heat_recovery_potential([product_h2, product_c], cool_to_temp=343.15)
    print(f"\nHeat Recovery Potential (cooling to 70°C): {Q_recovery:.0f} kW ({Q_recovery/1000:.2f} MW)")

    # Enthalpy table
    print("\nStream Enthalpy Table:")
    print(calc.create_enthalpy_table())
