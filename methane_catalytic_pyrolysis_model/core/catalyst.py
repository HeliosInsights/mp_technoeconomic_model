"""
Catalyst properties and models for a Methane Pyrolysis catalytic (Hazer) process

Includes:
- Catalyst properties (iron ore types)
- Carbon deposition models
- Catalyst deactivation
- Beneficiation analysis
"""

import numpy as np
from typing import Dict, Optional, Tuple
from dataclasses import dataclass


@dataclass
class CatalystComposition:
    """Chemical composition of catalyst"""
    Fe2O3: float = 0.0  # Hematite
    Fe3O4: float = 0.0  # Magnetite
    FeO: float = 0.0    # Wüstite
    Fe: float = 0.0      # Metallic iron
    Fe3C: float = 0.0    # Iron carbide (cementite)
    SiO2: float = 0.0    # Silica (gangue)
    Al2O3: float = 0.0   # Alumina (gangue)
    other: float = 0.0   # Other impurities
    
    def iron_content(self) -> float:
        """Calculate total iron content (wt%)"""
        # Molecular weights
        MW_Fe = 55.845
        MW_Fe2O3 = 159.69
        MW_Fe3O4 = 231.53
        MW_FeO = 71.844
        MW_Fe3C = 179.55
        
        Fe_from_Fe2O3 = self.Fe2O3 * (2 * MW_Fe / MW_Fe2O3)
        Fe_from_Fe3O4 = self.Fe3O4 * (3 * MW_Fe / MW_Fe3O4)
        Fe_from_FeO = self.FeO * (MW_Fe / MW_FeO)
        Fe_from_Fe3C = self.Fe3C * (3 * MW_Fe / MW_Fe3C)
        
        total_Fe = Fe_from_Fe2O3 + Fe_from_Fe3O4 + Fe_from_FeO + self.Fe + Fe_from_Fe3C
        
        return total_Fe
    
    def purity(self) -> float:
        """Calculate catalyst purity (Fe-containing species / total)"""
        Fe_species = self.Fe2O3 + self.Fe3O4 + self.FeO + self.Fe + self.Fe3C
        total = Fe_species + self.SiO2 + self.Al2O3 + self.other
        
        if total == 0:
            return 0.0
        
        return Fe_species / total


class CatalystProperties:
    """
    Physical and chemical properties of catalyst
    """
    
    def __init__(
        self,
        catalyst_type: str = 'hematite',
        particle_diameter: float = 0.001,  # m
        density: float = 5000.0,  # kg/m³
        porosity: float = 0.4,  # -
        surface_area: float = 10.0  # m²/g
    ):
        """
        Initialize catalyst properties
        
        Args:
            catalyst_type: Type of iron ore ('hematite', 'magnetite', 'goethite', 'low_grade')
            particle_diameter: Average particle diameter (m)
            density: Particle density (kg/m³)
            porosity: Particle porosity (-)
            surface_area: Specific surface area (m²/g)
        """
        self.catalyst_type = catalyst_type
        self.d_particle = particle_diameter
        self.density = density
        self.porosity = porosity
        self.surface_area = surface_area
        
        # Set composition based on type
        self.composition = self._get_composition()
        
    def _get_composition(self) -> CatalystComposition:
        """Get typical composition for catalyst type"""
        compositions = {
            'hematite': CatalystComposition(
                Fe2O3=99.0, SiO2=0.5, Al2O3=0.3, other=0.2
            ),
            'magnetite': CatalystComposition(
                Fe3O4=95.0, Fe2O3=3.0, SiO2=1.0, Al2O3=0.5, other=0.5
            ),
            'goethite': CatalystComposition(
                FeO=88.0, Fe2O3=10.0, SiO2=1.0, Al2O3=0.5, other=0.5
            ),
            'low_grade': CatalystComposition(
                Fe2O3=12.9, SiO2=84.1, Al2O3=0.14, other=2.86
            ),
            'high_grade': CatalystComposition(
                Fe2O3=88.8, SiO2=10.62, Al2O3=0.11, other=0.47
            )
        }
        
        return compositions.get(self.catalyst_type, CatalystComposition())
    
    def iron_content_wt(self) -> float:
        """Get iron content (wt%)"""
        return self.composition.iron_content()
    
    def catalyst_purity(self) -> float:
        """Get catalyst purity (Fe-species fraction)"""
        return self.composition.purity()
    
    def specific_surface_area_volumetric(self) -> float:
        """
        Calculate specific surface area per unit volume (m²/m³)
        
        For spherical particles: A_v = 6 / d_p
        """
        return 6.0 / self.d_particle
    
    def minimum_fluidization_velocity(self, T: float, P: float, h2_fraction: float = 0.0) -> float:
        """
        Calculate minimum fluidization velocity using Ergun equation

        Args:
            T: Temperature (K)
            P: Pressure (Pa)
            h2_fraction: Mole fraction of H2 in gas (0=pure CH4, 1=pure H2)

        Returns:
            U_mf (m/s)
        """
        mw_ch4 = 16.04e-3
        mw_h2 = 2.016e-3
        MW = (h2_fraction * mw_h2) + ((1 - h2_fraction) * mw_ch4)
        
        rho_g = (P * MW) / (8.314 * T)
        mu_g = self._gas_viscosity(T) # Consider mixing rules if high accuracy is needed
        
        # 2. Solid properties
        rho_p = self.density
        d_p = self.d_particle
        epsilon = self.porosity  # Use this!
        phi = 0.8               # Use this!
        g = 9.81
        
        # 3. Archimedes Number
        Ar = (d_p**3 * rho_g * (rho_p - rho_g) * g) / (mu_g**2)
        
        # 4. Ergun Equation (Uses your specific phi and epsilon)
        # Solve: 1.75/phi/eps^3 * Re^2 + 150(1-eps)/phi^2/eps^3 * Re - Ar = 0
        a = 1.75 / (phi * epsilon**3)
        b = (150 * (1 - epsilon)) / (phi**2 * epsilon**3)
        c = -Ar
        
        # Quadratic formula: Re = (-b + sqrt(b^2 - 4ac)) / 2a
        Re_mf = (-b + (b**2 - 4 * a * c)**0.5) / (2 * a)
        
        return (Re_mf * mu_g) / (rho_g * d_p)
    
    def _gas_density(self, T: float, P: float) -> float:
        """Calculate gas density (kg/m³)"""
        # Ideal gas law: ρ = PM / RT
        MW = 10e-3  # kg/mol (methane/hydrogen mixture, approximate)
        R = 8.314  # J/mol/K
        
        return P * MW / (R * T)
    
    def _gas_viscosity(self, T: float) -> float:
        """Calculate gas viscosity (Pa·s) using Sutherland's formula"""
        # For methane at reference conditions
        mu_0 = 1.087e-5  # Pa·s at 300 K
        T_0 = 300.0  # K
        S = 164.0  # Sutherland constant for CH4
        
        mu = mu_0 * (T / T_0)**1.5 * (T_0 + S) / (T + S)
        
        return mu


class CarbonDeposition:
    """
    Model carbon deposition on catalyst surface
    """
    
    def __init__(self, catalyst_properties: CatalystProperties):
        """
        Initialize carbon deposition model
        
        Args:
            catalyst_properties: CatalystProperties object
        """
        self.catalyst = catalyst_properties
        
        # Carbon deposition state
        self.carbon_loading = 0.0  # mol_C / kg_cat
        self.graphite_thickness = 0.0  # m
        self.surface_coverage = 0.0  # fraction
        
    def deposit_carbon(self, rate: float, dt: float) -> None:
        """
        Update carbon deposition
        
        Args:
            rate: Carbon deposition rate (mol_C/kg_cat/s)
            dt: Time step (s)
        """
        # Increment carbon loading
        dC = rate * dt
        self.carbon_loading += dC
        
        # Update surface coverage
        max_loading = 75.0  # mol_C/kg_cat (from patent: ~9 g_C/g_Fe)
        self.surface_coverage = min(self.carbon_loading / max_loading, 1.0)
        
        # Update graphite layer thickness
        # Assuming carbon deposits as graphite with density 2.26 g/cm³
        MW_C = 12.01  # g/mol
        rho_graphite = 2.26e6  # g/m³
        
        # Volume of carbon per kg catalyst
        V_carbon = (self.carbon_loading * MW_C) / rho_graphite  # m³/kg_cat
        
        # Surface area per kg catalyst
        A_specific = self.catalyst.surface_area * 1e3  # m²/kg
        
        # Average thickness
        if A_specific > 0:
            self.graphite_thickness = V_carbon / A_specific
        
    def fracture_probability(self) -> float:
        """
        Calculate probability of graphite layer fracturing
        
        Returns:
            Probability (0-1)
        """
        # Fracturing occurs when:
        # 1. Graphite layers are thick enough
        # 2. Stress from carbon precipitation exceeds cohesive strength
        
        critical_thickness = 50e-9  # 50 nm (typical)
        
        if self.graphite_thickness < critical_thickness:
            return 0.0
        else:
            # Probability increases with thickness
            prob = min((self.graphite_thickness / critical_thickness - 1.0) * 0.5, 0.9)
            return prob
    
    def fracture_layer(self) -> float:
        """
        Simulate graphite layer fracturing
        
        Returns:
            Mass of graphite released (kg/kg_cat)
        """
        if np.random.random() < self.fracture_probability():
            # Layer fractures and separates
            # Assume 70% of graphite layer detaches
            fraction_released = 0.7
            
            MW_C = 12.01  # g/mol
            mass_released = self.carbon_loading * MW_C * fraction_released / 1000.0  # kg/kg_cat
            
            # Reduce carbon loading
            self.carbon_loading *= (1 - fraction_released)
            self.surface_coverage *= (1 - fraction_released)
            self.graphite_thickness *= (1 - fraction_released)
            
            return mass_released
        else:
            return 0.0
    
    def carbon_purity(self) -> float:
        """
        Estimate purity of deposited carbon
        
        Higher temperature and pressure → better graphitization
        
        Returns:
            Carbon purity (wt%)
        """
        # Based on patent Figure 6: ~90% purity for most conditions
        # Slightly higher at elevated temperatures
        
        base_purity = 89.0  # wt%
        
        # Small improvement with loading (better crystallization)
        if self.carbon_loading > 50:
            base_purity += 1.0
        
        return min(base_purity, 95.0)


class CatalystDeactivation:
    """
    Model catalyst deactivation mechanisms
    """
    
    def __init__(self, catalyst_properties: CatalystProperties):
        """
        Initialize deactivation model
        
        Args:
            catalyst_properties: CatalystProperties object
        """
        self.catalyst = catalyst_properties
        
        # Activity state
        self.activity = 1.0  # Initial activity (0-1)
        self.time_on_stream = 0.0  # s
        
        # Deactivation mechanisms
        self.carbon_coverage = 0.0  # Surface coverage by carbon
        self.sintering_factor = 1.0  # Thermal sintering
        self.poisoning_factor = 1.0  # Impurity poisoning
        
    def update_activity(
        self,
        carbon_loading: float,
        dt: float,
        T: float
    ) -> float:
        """
        Update catalyst activity
        
        Args:
            carbon_loading: Carbon loading (mol_C/kg_cat)
            dt: Time step (s)
            T: Temperature (K)
            
        Returns:
            Current activity (0-1)
        """
        self.time_on_stream += dt
        
        # 1. Carbon coverage deactivation
        max_loading = 75.0
        self.carbon_coverage = min(carbon_loading / max_loading, 1.0)
        
        if self.carbon_coverage < 0.8:
            # Before fracturing: gradual deactivation
            carbon_effect = 1.0 - 0.6 * self.carbon_coverage
        else:
            # After fracturing: partial regeneration
            carbon_effect = 0.4
        
        # 2. Thermal sintering
        if T > 1123:  # > 850°C
            k_sinter = 1e-6 * np.exp((T - 1123) / 50)  # Accelerated above 850°C
            self.sintering_factor *= np.exp(-k_sinter * dt)
        
        # 3. Poisoning by impurities (for low-grade ores)
        if self.catalyst.catalyst_purity() < 0.5:
            # Impurities (SiO2, Al2O3) partially block active sites
            self.poisoning_factor = 0.8
        else:
            self.poisoning_factor = 1.0
        
        # Combined activity
        self.activity = carbon_effect * self.sintering_factor * self.poisoning_factor
        self.activity = max(self.activity, 0.05)  # Minimum 5% activity
        
        return self.activity
    
    def regenerate(self, method: str = 'mechanical') -> float:
        """
        Regenerate catalyst
        
        Args:
            method: 'mechanical' (graphite separation), 'oxidation', 'hydrogen'
            
        Returns:
            Activity after regeneration (0-1)
        """
        if method == 'mechanical':
            # Separate graphite particles (patent method)
            # Restores most activity
            self.carbon_coverage = 0.0
            self.activity = 0.95 * self.sintering_factor * self.poisoning_factor
        
        elif method == 'oxidation':
            # Burn off carbon with air/oxygen
            # May partially oxidize iron
            self.carbon_coverage = 0.0
            self.activity = 0.85 * self.sintering_factor * self.poisoning_factor
        
        elif method == 'hydrogen':
            # Reduce with hydrogen
            self.carbon_coverage = 0.2  # Some carbon remains
            self.activity = 0.80 * self.sintering_factor * self.poisoning_factor
        
        self.time_on_stream = 0.0
        
        return self.activity


class CatalystLifecycle:
    """
    Flow-through catalyst consumption model — pure mass-balance derivation.

    Physical picture
    ----------------
    In a methane pyrolysis catalytic process, such as the Hazer fluidised-bed reactor, fresh iron-ore particles enter, deposit
    graphite onto their surface, and the graphite precipitation force fractures
    the particle into micro/nano fragments that leave the reactor embedded in
    the graphite product stream.  The iron is therefore *consumed* at the
    utility limit ΔC_max [g_C/g_Fe], not indefinitely regenerated.

    Core mass balance
    -----------------
    Per unit time, the iron entering the bed must equal the iron leaving it
    (bed inventory is constant at steady state).  Each kg of Fe picks up
    ΔC_max kg of C before exit, so:

        makeup_Fe_kg_hr  =  C_production_kg_hr / ΔC_max        (primary)

    The associated mean residence time of a particle in the reactor is:

        τ_s  =  ΔC_max · f_Fe · 1000 / ( MW_C · r_C )
              where  r_C is mol_C / (kg_cat · s)
                     f_Fe is kg_Fe / kg_cat (from ore composition)

    Secondary term
    --------------
    A small additional irreversible-sintering loss is applied as a constant
    fraction of bed inventory per year.  It captures the fraction of catalyst
    that becomes inactive before reaching ΔC_max (e.g. sintered dead spots,
    fines lost to cyclone attrition at densities that can't be recovered).
    Default 2 %/yr — small relative to flow-through consumption at realistic
    utilities.
    """

    MW_C    = 12.011    # g/mol
    MW_CO2  = 44.010
    MW_H2O  = 18.015
    MW_O    = 16.000

    # Oxygen mass fractions for each iron oxide phase (O / total molecule)
    _O_FRACTION = {
        'Fe2O3': 48.0  / 159.69,   # 3 O per formula unit
        'Fe3O4': 64.0  / 231.53,   # 4 O per formula unit
        'FeO':   16.0  /  71.84,   # 1 O per formula unit
    }

    def __init__(
        self,
        catalyst_props: 'CatalystProperties',
        m_cat_inventory_kg: float,
        T_K: float,
        operating_hours_yr: float = 8000.0,
        carbon_utility_g_per_g_Fe: float = 9.0,    # ΔC_max — material property
        sintering_loss_fraction_yr: float = 0.02,  # 2 %/yr secondary irreversible loss
        catalyst_cost_usd_per_t: float = 20.0,     # low-grade iron ore
    ):
        self.props        = catalyst_props
        self.m_cat        = m_cat_inventory_kg
        self.T            = T_K
        self.op_hours     = operating_hours_yr
        self.dC_max       = carbon_utility_g_per_g_Fe
        self.f_sinter_yr  = sintering_loss_fraction_yr
        self.catalyst_cost = catalyst_cost_usd_per_t

        # Iron mass fraction of the ore (kg_Fe / kg_cat), derived from composition
        self.f_Fe = self.props.iron_content_wt() / 100.0

    # ── Public API ──────────────────────────────────────────────────────────

    def residence_time_h(self, r_C_mol_per_kg_s: float) -> float:
        """
        Mean catalyst residence time — time for a particle to reach ΔC_max utility.

            τ_s = ΔC_max [g_C/g_Fe] × f_Fe [g_Fe/g_cat] × 1000 [g/kg] / (MW_C × r_C)
        """
        if r_C_mol_per_kg_s <= 0 or self.f_Fe <= 0 or self.dC_max <= 0:
            return np.inf
        tau_s = 1000.0 * self.dC_max * self.f_Fe / (self.MW_C * r_C_mol_per_kg_s)
        return tau_s / 3600.0

    def makeup_analysis(
        self,
        r_C_mol_per_kg_s: float,
        c_production_kg_hr: float,
    ) -> dict:
        """
        Flow-through catalyst makeup analysis.

        Parameters
        ----------
        r_C_mol_per_kg_s    : reactor-derived carbon deposition rate (for τ diagnostics)
        c_production_kg_hr  : mass-balance carbon production rate — authoritative
                              source for makeup throughput

        Returns
        -------
        dict with keys:
            residence_time_h, carbon_utility_g_per_g_Fe, iron_mass_fraction,
            c_production_kg_hr, flow_through_loss_kg_yr, sintering_loss_kg_yr,
            catalyst_makeup_kg_yr, catalyst_makeup_tpy,
            fe_makeup_kg_yr, fe_makeup_tpy, catalyst_opex_usd_yr
        """
        tau_h = self.residence_time_h(r_C_mol_per_kg_s)

        # ── Primary: flow-through Fe consumption ────────────────────────
        if self.dC_max <= 0 or self.f_Fe <= 0:
            fe_makeup_kg_hr     = 0.0
            cat_makeup_kg_hr    = 0.0
        else:
            fe_makeup_kg_hr  = c_production_kg_hr / self.dC_max
            cat_makeup_kg_hr = fe_makeup_kg_hr / self.f_Fe

        flow_through_kg_yr = cat_makeup_kg_hr * self.op_hours

        # ── Secondary: irreversible sintering (% of inventory per year) ─
        sintering_kg_yr = self.m_cat * self.f_sinter_yr

        # ── Totals ──────────────────────────────────────────────────────
        cat_makeup_kg_yr = flow_through_kg_yr + sintering_kg_yr
        fe_makeup_kg_yr  = cat_makeup_kg_yr * self.f_Fe

        return {
            'residence_time_h':          tau_h,
            'carbon_utility_g_per_g_Fe': self.dC_max,
            'iron_mass_fraction':        self.f_Fe,
            'c_production_kg_hr':        c_production_kg_hr,
            'flow_through_loss_kg_yr':   flow_through_kg_yr,
            'sintering_loss_kg_yr':      sintering_kg_yr,
            'catalyst_makeup_kg_yr':     cat_makeup_kg_yr,
            'catalyst_makeup_tpy':       cat_makeup_kg_yr / 1000.0,
            'fe_makeup_kg_yr':           fe_makeup_kg_yr,
            'fe_makeup_tpy':             fe_makeup_kg_yr / 1000.0,
            'catalyst_opex_usd_yr':      cat_makeup_kg_yr / 1000.0 * self.catalyst_cost,
        }

    def fresh_reduction_emissions(
        self, makeup_kg_yr: float, h2_mole_fraction: float = 0.55
    ) -> dict:
        """
        CO₂ and H₂O produced when fresh iron-ore is reduced inside the reactor.

        Mechanism
        ---------
        Fresh Fe₂O₃ / Fe₃O₄ enters the inert-atmosphere reactor and is reduced
        by the H₂ and CH₄ already present:

            Fe₂O₃ + 3 H₂  →  2 Fe  +  3 H₂O      (dominant when y_H₂ > ~0.3)
            Fe₂O₃ + ¾ CH₄ →  2 Fe  +  ¾ CO₂ + 1½ H₂  (minor)

        CO₂ selectivity is zero once y_H₂ ≥ 0.3 because H₂ reduction is both
        thermodynamically favoured and kinetically faster at 850–1050 °C.
        Between y_H₂ = 0 and 0.3 it rises linearly to 1.

        Parameters
        ----------
        makeup_kg_yr      : fresh ore added per year (kg/yr)
        h2_mole_fraction  : H₂ mole fraction in the reactor gas phase

        Returns
        -------
        dict with co2_kg_yr, h2o_kg_yr, co2_kg_per_t_h2 (for downstream accounting)
        """
        # Total oxygen available in the fresh ore
        o_frac        = self._ore_oxygen_fraction()
        total_O_kg_yr = makeup_kg_yr * o_frac

        # CO₂ selectivity: approaches 0 above y_H₂ = 0.3
        H2_THRESHOLD = 0.30
        co2_sel = max(0.0, 1.0 - h2_mole_fraction / H2_THRESHOLD) if h2_mole_fraction < H2_THRESHOLD else 0.0

        O_to_co2 = total_O_kg_yr * co2_sel
        O_to_h2o = total_O_kg_yr * (1.0 - co2_sel)

        # Stoichiometry: CO₂ has 2 O atoms → kg CO₂ = kg O × MW_CO2 / (2 × MW_O)
        co2_kg_yr = O_to_co2 * (self.MW_CO2 / (2.0 * self.MW_O))
        # H₂O has 1 O atom → kg H₂O = kg O × MW_H2O / MW_O
        h2o_kg_yr = O_to_h2o * (self.MW_H2O / self.MW_O)

        return {
            'co2_kg_yr':                   co2_kg_yr,
            'h2o_kg_yr':                   h2o_kg_yr,
            'total_oxygen_transferred_kg': total_O_kg_yr,
            'co2_selectivity':             co2_sel,
            'ore_oxygen_fraction':         o_frac,
        }

    # ── Internal helpers ────────────────────────────────────────────────────

    def _ore_oxygen_fraction(self) -> float:
        """Mass fraction of transferable oxygen in the ore based on composition."""
        c = self.props.composition
        o_frac = (
            (c.Fe2O3 / 100.0) * self._O_FRACTION['Fe2O3'] +
            (c.Fe3O4 / 100.0) * self._O_FRACTION['Fe3O4'] +
            (c.FeO   / 100.0) * self._O_FRACTION['FeO']
        )
        return o_frac


if __name__ == "__main__":
    print("="*70)
    print("METHANE PYROLYSIS CATALYST MODULE TEST")
    print("="*70)
    
    # Test different catalyst types
    catalyst_types = ['hematite', 'magnetite', 'low_grade', 'high_grade']
    
    print("\nCATALYST PROPERTIES")
    print("="*70)
    print(f"{'Type':<15} {'Fe Content':<15} {'Purity':<12} {'Surface Area'}")
    print(f"{'    ':<15} {'(wt%)':<15} {'(wt%)':<12} {'(m²/g)'}")
    print("-"*70)
    
    for cat_type in catalyst_types:
        cat = CatalystProperties(catalyst_type=cat_type)
        print(f"{cat_type:<15} {cat.iron_content_wt():<15.1f} "
              f"{cat.catalyst_purity()*100:<12.1f} {cat.surface_area:<12.1f}")
    
    # Test fluidization
    print("\n\nMINIMUM FLUIDIZATION VELOCITY")
    print("="*70)
    
    cat = CatalystProperties(catalyst_type='hematite', particle_diameter=0.001)
    
    print(f"{'Particle Size':<18} {'Temperature':<15} {'Pressure':<12} {'U_mf'}")
    print(f"{'(mm)':<18} {'(°C)':<15} {'(bar)':<12} {'(m/s)'}")
    print("-"*70)
    
    for d_mm in [0.5, 1.0, 2.0, 5.0]:
        cat.d_particle = d_mm / 1000.0
        for T_c in [800, 900]:
            for P_bar in [1, 5, 10]:
                T = T_c + 273.15
                P = P_bar * 1e5
                U_mf = cat.minimum_fluidization_velocity(T, P)
                print(f"{d_mm:<18.1f} {T_c:<15} {P_bar:<12} {U_mf:<12.4f}")
    
    # Test carbon deposition
    print("\n\nCARBON DEPOSITION DYNAMICS")
    print("="*70)
    
    cat = CatalystProperties(catalyst_type='hematite')
    carbon_dep = CarbonDeposition(cat)
    
    print(f"{'Time':<10} {'Loading':<18} {'Coverage':<12} {'Thickness':<15} {'Purity'}")
    print(f"{'(hrs)':<10} {'(mol_C/kg_cat)':<18} {'(%)':<12} {'(nm)':<15} {'(%)'}")
    print("-"*70)
    
    rate = 0.002  # mol_C/kg_cat/s
    for time_hrs in [0, 5, 10, 15, 20, 30]:
        time_s = time_hrs * 3600
        dt = 3600  # 1 hour steps
        
        if time_hrs > 0:
            carbon_dep.deposit_carbon(rate, dt)
        
        thickness_nm = carbon_dep.graphite_thickness * 1e9
        coverage_pct = carbon_dep.surface_coverage * 100
        purity = carbon_dep.carbon_purity()
        
        print(f"{time_hrs:<10} {carbon_dep.carbon_loading:<18.2f} "
              f"{coverage_pct:<12.1f} {thickness_nm:<15.1f} {purity:<12.1f}")
    
    # Test deactivation
    print("\n\nCATALYST DEACTIVATION")
    print("="*70)
    
    cat = CatalystProperties(catalyst_type='hematite')
    deactivation = CatalystDeactivation(cat)
    
    print(f"{'Time':<10} {'Carbon':<12} {'Activity':<12} {'Mechanism'}")
    print(f"{'(hrs)':<10} {'(mol/kg)':<12} {'(%)':<12}")
    print("-"*70)
    
    T = 850 + 273.15
    for time_hrs in range(0, 25, 5):
        carbon_loading = time_hrs * 3.0  # Accumulates over time
        dt = 3600
        
        activity = deactivation.update_activity(carbon_loading, dt, T)
        
        if carbon_loading < 60:
            mechanism = "Active"
        elif carbon_loading < 70:
            mechanism = "Deactivating"
        else:
            mechanism = "Near saturation"
        
        print(f"{time_hrs:<10} {carbon_loading:<12.1f} "
              f"{activity*100:<12.1f} {mechanism}")
    
    # Test regeneration
    print(f"\nAfter mechanical regeneration: {deactivation.regenerate('mechanical')*100:.1f}%")
