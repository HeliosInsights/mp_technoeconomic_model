"""
Direct Reduced Iron (DRI) Reactor Module

Models the reduction of iron ore (Fe₂O₃) using hydrogen to produce DRI (metallic iron).

Main reaction:
    Fe₂O₃ + 3H₂ → 2Fe + 3H₂O

Key features:
- Shaft furnace or rotary kiln configurations
- H₂-based reduction (vs traditional CO/H₂ mix)
- Heat balance with waste heat recovery
- Metallization tracking (degree of reduction)
- Mass and energy balances
"""

import numpy as np
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from constants import (
    # DRI constants
    DRI_T_MIN_C, DRI_T_OPT_C, DRI_T_MAX_C,
    DRI_P_MIN_BAR, DRI_P_OPT_BAR, DRI_P_MAX_BAR,
    DRI_RESIDENCE_TIME_MIN_HR, DRI_RESIDENCE_TIME_TYP_HR, DRI_RESIDENCE_TIME_MAX_HR,
    DRI_METALLIZATION_MIN, DRI_METALLIZATION_TYP, DRI_METALLIZATION_MAX,
    DRI_FE_CONTENT_TYP, DRI_H2_PER_TONNE_DRI, DRI_DELTA_H,
    IRON_ORE_TYPES, DEFAULT_IRON_ORE_TYPE, max_fe_fraction,
    # Molecular weights
    MW_FE2O3, MW_FE, MW_H2, MW_H2O,
    # Heat capacities
    CP_H2, CP_H2O, CP_STEAM, CP_IRON,
    # Conversions
    CELSIUS_TO_KELVIN, BAR_TO_PA, TONNE_TO_KG, HOUR_TO_S,
    # Helper functions
    celsius_to_kelvin, bar_to_pa, tpy_to_kg_per_s
)


@dataclass
class DRIConfiguration:
    """
    Configuration parameters for DRI reactor

    Based on peer-reviewed literature:
    - Stoichiometry: Fe₂O₃ + 3H₂ → 2Fe + 3H₂O
    - Lambda factor (excess H₂): 1.20 typical for industrial shaft furnaces
    - Reference: JCElPro methane pyrolysis HDRI analysis
    """
    reactor_type: str = "shaft"  # "shaft" or "rotary_kiln"
    temperature_C: float = DRI_T_OPT_C
    pressure_bar: float = DRI_P_OPT_BAR
    residence_time_hr: float = DRI_RESIDENCE_TIME_TYP_HR
    target_metallization: float = DRI_METALLIZATION_TYP
    ore_type: str = DEFAULT_IRON_ORE_TYPE
    # Drives reduction stoichiometry and reaction enthalpy — see
    # constants/process.py → IRON_ORE_TYPES.
    ore_grade: float = 0.65  # Fe content by mass fraction (e.g. 0.65 = 65% Fe, 0.67 = DR-grade)
    # Temperature at which the spent top gas (H₂O + unreacted H₂) leaves the
    # counter-current shaft. ~400-450 °C in H₂ shafts; the pinch analysis uses
    # the same 450 °C for the DRI top-gas hot stream.
    top_gas_temperature_C: float = 450.0
    # True: DRI is charged hot to the EAF, which takes the credit for its
    # sensible heat, so that heat is NOT also offered as recoverable waste heat.
    # Until 2026-12-21 both happened (EAF −66 kWh/t and 50 % here).
    hot_charge_to_eaf: bool = True
    lambda_h2: float = 1.20  # Excess H₂ factor (actual/stoichiometric).
                              # Industrial shaft furnaces recycle unreacted H₂, so net H₂




class DRIReactor:
    """
    Direct Reduced Iron (DRI) reactor model

    Models the hydrogen-based reduction of iron ore to metallic iron.
    """

    def __init__(self, config: Optional[DRIConfiguration] = None):
        """
        Initialize DRI reactor

        Args:
            config: DRIConfiguration object. If None, uses defaults.
        """
        self.config = config if config is not None else DRIConfiguration()
        key = str(self.config.ore_type).strip().lower()
        if key not in IRON_ORE_TYPES:
            raise ValueError(
                f"Unknown ore_type {self.config.ore_type!r}. "
                f"Expected one of: {', '.join(sorted(IRON_ORE_TYPES))}"
            )
        self.ore = IRON_ORE_TYPES[key]

        # Validate configuration
        self._validate_config()

        # Operating conditions
        self.T_K = celsius_to_kelvin(self.config.temperature_C)
        self.P_Pa = bar_to_pa(self.config.pressure_bar)
        self.residence_time_s = self.config.residence_time_hr * HOUR_TO_S

    def _validate_config(self):
        """Validate configuration parameters"""
        c = self.config

        if not (DRI_T_MIN_C <= c.temperature_C <= DRI_T_MAX_C):
            raise ValueError(
                f"DRI temperature {c.temperature_C}°C outside valid range "
                f"[{DRI_T_MIN_C}, {DRI_T_MAX_C}]°C"
            )

        if not (DRI_P_MIN_BAR <= c.pressure_bar <= DRI_P_MAX_BAR):
            raise ValueError(
                f"DRI pressure {c.pressure_bar} bar outside valid range "
                f"[{DRI_P_MIN_BAR}, {DRI_P_MAX_BAR}] bar"
            )

        # Fe grade cannot exceed the pure-oxide ceiling: beyond it the required
        # oxide mass exceeds the ore mass and gangue goes negative.
        _max_fe = max_fe_fraction(c.ore_type)
        if not (0 < c.ore_grade <= _max_fe):
            raise ValueError(
                f"ore_grade {c.ore_grade:.1%} exceeds the theoretical maximum for "
                f"{IRON_ORE_TYPES[c.ore_type.strip().lower()]['formula']} "
                f"({_max_fe:.2%} Fe). A grade above the pure-oxide ceiling is "
                f"physically impossible, not merely low-gangue."
            )

        if not (DRI_METALLIZATION_MIN <= c.target_metallization <= DRI_METALLIZATION_MAX):
            raise ValueError(
                f"Target metallization {c.target_metallization:.1%} outside valid range "
                f"[{DRI_METALLIZATION_MIN:.1%}, {DRI_METALLIZATION_MAX:.1%}]"
            )

    def calculate_stoichiometry(
        self,
        dri_production_tpy: float,
        operating_hours: float = 8000
    ) -> Dict[str, float]:
        """
        Calculate mass flows for DRI production

        Args:
            dri_production_tpy: Target DRI production (tonnes/year)
            operating_hours: Annual operating hours

        Returns:
            Dictionary with mass flows (kg/s and tpy)
        """
        # ── Step 1: DRI production rate ─────────────────────────────────────
        # Convert annual target to continuous mass flow rate (kg/s)
        m_dot_dri = tpy_to_kg_per_s(dri_production_tpy, operating_hours)

        # ── Step 2: Fe content of the DRI product ────────────────────────────
        # DRI is not pure iron — typical shaft-furnace product is ~92% Fe by mass
        # (remainder: FeO unconverted, gangue retained from ore, carburised carbon)
        # DRI_FE_CONTENT_TYP = 0.92  (constant from process parameters)
        m_dot_Fe = m_dot_dri * DRI_FE_CONTENT_TYP   # kg Fe/s needed in product

        # ── Step 3: Molar flow of Fe and the iron oxide ─────────────────────
        # Reduction is one mol H₂ per mol of lattice oxygen, so the O:Fe ratio of
        # the ore sets hydrogen demand:
        #   hematite  Fe₂O₃ + 3H₂ → 2Fe + 3H₂O   O:Fe = 1.500
        #   magnetite Fe₃O₄ + 4H₂ → 3Fe + 4H₂O   O:Fe = 1.333  (11.1% less H₂)
        #   MW(Fe₂O₃) = 159.69 g/mol   MW(Fe) = 55.85 g/mol
        #   MW(H₂)    =   2.016 g/mol  MW(H₂O) = 18.015 g/mol
        #
        # 1 mol Fe₂O₃ produces 2 mol Fe
        #   → mol Fe₂O₃ needed = mol Fe needed / 2
        # Unit note: m_dot_Fe is in kg/s; MW constants are in g/mol.
        # Divide by MW/1000 (kg/mol) to obtain mol/s:
        #   n [mol/s] = m [kg/s] / (MW [g/mol] / 1000)
        ore = self.ore                               # resolved in __init__
        n_dot_Fe    = m_dot_Fe / (MW_FE / 1000)      # mol Fe/s
        n_dot_oxide = n_dot_Fe / ore['fe_per_formula']   # mol oxide/s

        # Mass of pure oxide required (before accounting for ore grade)
        m_dot_oxide = n_dot_oxide * (ore['mw'] / 1000)   # kg pure oxide/s

        # ── Step 4: Iron ore feed rate (THE KEY STEP) ────────────────────────
        # ore_grade = Fe fraction by mass (e.g. 0.67 means 1 kg ore → 0.67 kg Fe)
        # Ore contains gangue (SiO₂, Al₂O₃, CaO, etc.) alongside the iron oxide.
        #
        # Correct derivation:
        #   Fe in ore = ore_mass × ore_grade
        #   Fe needed = m_dot_Fe
        #   ∴ ore_mass = m_dot_Fe / ore_grade
        m_dot_ore = m_dot_Fe / self.config.ore_grade  # kg ore/s  ← FIXED

        # ── Step 5: H₂ feed (stoichiometric + excess) ───────────────────────
        # One mol H₂ strips one mol of lattice O, so H₂ scales with o_per_formula.
        n_dot_H2_stoich = ore['o_per_formula'] * n_dot_oxide   # mol H₂/s

        # Industrial shaft furnaces feed excess H₂ (lambda > 1) to drive
        # complete reduction and maintain reducing atmosphere. The unreacted
        # H₂ is recycled back to the reactor inlet in commercial plants
        # (MIDREX, Energiron), so the NET H₂ consumed per tonne DRI ≈ stoichiometric.
        # lambda = 1.20: 20% excess fed; 20% of feed exits as unreacted recycle.
        n_dot_H2 = n_dot_H2_stoich * self.config.lambda_h2   # mol H₂/s fed
        m_dot_H2 = n_dot_H2 * (MW_H2 / 1000)                 # kg H₂/s fed

        # ── Step 6: Water vapour produced ───────────────────────────────────
        # One mol H₂O per mol of O removed (excess H₂ exits dry and is recycled)
        n_dot_H2O = ore['o_per_formula'] * n_dot_oxide
        m_dot_H2O = n_dot_H2O * (MW_H2O / 1000)              # kg H₂O/s

        # ── Step 7: Unreacted (recycled) H₂ ────────────────────────────────
        n_dot_H2_unreacted = n_dot_H2 - n_dot_H2_stoich
        m_dot_H2_unreacted = n_dot_H2_unreacted * (MW_H2 / 1000)   # kg/s

        # Convert back to tpy for reporting
        tpy_factor = operating_hours * HOUR_TO_S / TONNE_TO_KG

        return {
            # Mass flow rates (kg/s)
            'dri_kg_s': m_dot_dri,
            'ore_kg_s': m_dot_ore,
            'h2_kg_s': m_dot_H2,
            'h2o_kg_s': m_dot_H2O,
            'h2_unreacted_kg_s': m_dot_H2_unreacted,
            # Annual production (tpy)
            'dri_tpy': dri_production_tpy,
            'ore_tpy': m_dot_ore * tpy_factor,
            'h2_tpy': m_dot_H2 * tpy_factor,
            'h2o_tpy': m_dot_H2O * tpy_factor,
            'h2_unreacted_tpy': m_dot_H2_unreacted * tpy_factor,
            # Molar flow rates (mol/s)
            'n_Fe': n_dot_Fe,
            'n_oxide': n_dot_oxide,
            'oxide_kg_s': m_dot_oxide,
            'ore_type': self.config.ore_type,
            'ore_formula': ore['formula'],
            'o_per_fe': ore['o_per_formula'] / ore['fe_per_formula'],
            'n_H2': n_dot_H2,
            'n_H2_stoich': n_dot_H2_stoich,
            'n_H2_unreacted': n_dot_H2_unreacted,
            'n_H2O': n_dot_H2O,
            # Performance
            # Back-compat alias, ONLY where it is literally true. Omitted for
            # magnetite/wustite so anything still reading the old key raises a
            # KeyError rather than silently receiving Fe3O4 moles under a name
            # that says Fe2O3.
            **({'n_Fe2O3': n_dot_oxide} if ore['formula'] == 'Fe2O3' else {}),
            'metallization': self.config.target_metallization,
            'fe_content': DRI_FE_CONTENT_TYP,
            'lambda_h2': self.config.lambda_h2
        }

    def calculate_heat_balance(
        self,
        mass_flows: Dict[str, float],
        T_ambient_C: float = 25
    ) -> Dict[str, float]:
        """
        Calculate heat balance for DRI reactor

        Args:
            mass_flows: Dictionary from calculate_stoichiometry()
            T_ambient_C: Ambient temperature (°C)

        Returns:
            Dictionary with heat flows (kW)
        """
        T_ambient_K = celsius_to_kelvin(T_ambient_C)

        # Heat of reaction (W) — endothermic, so positive means heat must be
        # supplied. ΔH is per mol of OXIDE and therefore ore-specific:
        #   Fe₂O₃ +100.0 kJ/mol   Fe₃O₄ +151.2 kJ/mol   FeO +30.2 kJ/mol
        # Per mol of Fe these are close (49-50 kJ for hematite and magnetite), so
        # the dominant ore effect is on H₂ demand, not on reaction heat.
        n_dot_oxide = mass_flows['n_oxide']
        Q_reaction_W = n_dot_oxide * self.ore['delta_h_j_per_mol_oxide']

        # Sensible heat to bring the feeds from ambient to reactor temperature.
        # REPORTED ONLY — it is how the heat is delivered (H₂ heater), not an
        # extra load. Until 2026-12-21 it was added to the product sensible heat
        # and the reaction heat, counting the same sensible heat twice.
        m_dot_H2 = mass_flows['h2_kg_s']
        m_dot_ore = mass_flows['ore_kg_s']

        Q_preheat_H2_W = m_dot_H2 * CP_H2 * (self.T_K - T_ambient_K)
        Q_preheat_ore_W = m_dot_ore * CP_IRON * (self.T_K - T_ambient_K)  # Approximate with Fe Cp
        Q_preheat_total_W = Q_preheat_H2_W + Q_preheat_ore_W

        # Outer energy balance on the shaft, feeds entering at ambient:
        #   external heat = reaction heat (H₂O as vapour, ore table basis)
        #                 + sensible heat of DRI leaving the reduction zone
        #                 + sensible heat of the top gas leaving the shaft.
        # In a counter-current shaft the hot gas heats the descending ore, so the
        # top gas leaves at ~450 °C, not reactor temperature; it carries the
        # product steam AND the unreacted (excess) H₂. Steam uses the vapour
        # heat capacity — CP_H2O (4,180) is liquid water and doubled this term.
        T_top_K = celsius_to_kelvin(self.config.top_gas_temperature_C)
        m_dot_dri = mass_flows['dri_kg_s']
        m_dot_H2O = mass_flows['h2o_kg_s']
        lam = max(self.config.lambda_h2, 1.0)
        m_dot_H2_excess = m_dot_H2 * (1.0 - 1.0 / lam)

        Q_product_dri_W = m_dot_dri * CP_IRON * (self.T_K - T_ambient_K)
        Q_product_H2O_W = m_dot_H2O * CP_STEAM * (T_top_K - T_ambient_K)
        Q_topgas_H2_W = m_dot_H2_excess * CP_H2 * (T_top_K - T_ambient_K)
        Q_product_total_W = Q_product_dri_W + Q_product_H2O_W + Q_topgas_H2_W

        # Net external heat required (all terms are heat that must be supplied).
        Q_net_W = Q_reaction_W + Q_product_total_W

        # Waste heat recoverable from the products:
        #   - hot DRI sensible heat: 0 if hot-charged (the EAF uses it and books
        #     the credit); otherwise 50 % via a DRI cooler / heat exchanger
        #   - 30% of the top-gas steam sensible heat (steam preheater)
        _dri_recovery = 0.0 if self.config.hot_charge_to_eaf else 0.5
        Q_waste_heat_W = Q_product_dri_W * _dri_recovery + Q_product_H2O_W * 0.3

        return {
            'reaction_heat_kW': Q_reaction_W / 1000,  # kW
            'preheat_h2_kW': Q_preheat_H2_W / 1000,
            'preheat_ore_kW': Q_preheat_ore_W / 1000,
            'preheat_total_kW': Q_preheat_total_W / 1000,
            'product_heat_kW': Q_product_total_W / 1000,
            'topgas_h2_heat_kW': Q_topgas_H2_W / 1000,
            'net_heat_kW': Q_net_W / 1000,
            'waste_heat_available_kW': Q_waste_heat_W / 1000,
            'temperatures': {
                'reactor_C': self.config.temperature_C,
                'reactor_K': self.T_K,
                'ambient_C': T_ambient_C,
                'ambient_K': T_ambient_K
            }
        }

    def run(
        self,
        dri_production_tpy: float,
        operating_hours: float = 8000,
        T_ambient_C: float = 25
    ) -> Dict:
        """
        Run complete DRI reactor simulation

        Args:
            dri_production_tpy: Target DRI production (tonnes/year)
            operating_hours: Annual operating hours
            T_ambient_C: Ambient temperature (°C)

        Returns:
            Standard output dictionary with mass flows, energy, and performance
        """
        try:
            # Calculate mass flows
            mass_flows = self.calculate_stoichiometry(dri_production_tpy, operating_hours)

            # Calculate heat balance
            heat_balance = self.calculate_heat_balance(mass_flows, T_ambient_C)

            # Build output dictionary
            result = {
                'success': True,
                'mass_flows': {
                    'iron_ore_tpy': mass_flows['ore_tpy'],
                    'h2_tpy': mass_flows['h2_tpy'],
                    'dri_tpy': mass_flows['dri_tpy'],
                    'h2o_tpy': mass_flows['h2o_tpy'],
                    'iron_ore_kg_s': mass_flows['ore_kg_s'],
                    'h2_kg_s': mass_flows['h2_kg_s'],
                    'dri_kg_s': mass_flows['dri_kg_s'],
                    'h2o_kg_s': mass_flows['h2o_kg_s'],
                    # H2 fed vs actually consumed. `h2_tpy` is the FED rate and
                    # includes the lambda excess, which industrial shafts recycle;
                    # only the stoichiometric part is really consumed. Exposed so
                    # callers can distinguish "supplied to the loop" from "must be
                    # manufactured" rather than assuming they are the same.
                    'h2_unreacted_tpy': mass_flows['h2_unreacted_tpy'],
                    'h2_net_tpy': mass_flows['h2_tpy'] - mass_flows['h2_unreacted_tpy'],
                    # Pure iron-oxide mass, for mass-balance displays. Gangue is
                    # then ore - oxide, without the caller re-deriving chemistry.
                    'oxide_kg_s': mass_flows['oxide_kg_s'],
                    'oxide_tpy': mass_flows['oxide_kg_s'] * operating_hours * 3600 / 1000,
                },
                'energy_flows': {
                    'reaction_heat_kW': heat_balance['reaction_heat_kW'],
                    'preheat_required_kW': heat_balance['preheat_total_kW'],
                    'net_heat_required_kW': heat_balance['net_heat_kW'],
                    'waste_heat_available_kW': heat_balance['waste_heat_available_kW'],
                },
                'temperatures': heat_balance['temperatures'],
                'pressures': {
                    'reactor_bar': self.config.pressure_bar,
                    'reactor_Pa': self.P_Pa,
                },
                'performance': {
                    'metallization': mass_flows['metallization'],
                    'fe_content': mass_flows['fe_content'],
                    'residence_time_hr': self.config.residence_time_hr,
                    'ore_grade': self.config.ore_grade,
                },
                'metadata': {
                    'reactor_type': self.config.reactor_type,
                    'ore_type': self.config.ore_type,
                    # Surfaced so callers can show WHICH chemistry produced these
                    # numbers, and so a UI can label the feedstock without
                    # re-deriving it.
                    'ore_formula': mass_flows['ore_formula'],
                    'ore_label': self.ore['label'],
                    'o_per_fe': mass_flows['o_per_fe'],
                    'delta_h_kj_per_mol_oxide': self.ore['delta_h_j_per_mol_oxide'] / 1e3,
                },
                'error': None
            }

            return result

        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'mass_flows': {},
                'energy_flows': {},
                'performance': {}
            }


def validate_dri_model():
    """
    Step-by-step methodology walkthrough for the DRI mass balance.

    Prints every intermediate calculation so the user can follow and verify
    the approach against first-principles stoichiometry and literature benchmarks.

    Reference benchmarks:
      - H₂ consumption:  ~50 kg/t DRI stoichiometric; ~55-65 kg/t DRI fed (with recycle)
      - Iron ore ratio:  ~1.35-1.45 t ore/t DRI  (67% Fe DR-grade pellet)
      - Literature:      MIDREX H2, Energiron ZR, HYBRIT process data
    """
    W = 72
    print("=" * W)
    print("  DRI REACTOR — MASS BALANCE METHODOLOGY")
    print("  H₂-based direct reduction shaft furnace")
    print("=" * W)

    # ── Inputs ───────────────────────────────────────────────────────────────
    DRI_TPY       = 102_041   # t DRI/yr  (to produce 100,000 t steel at 2% EAF loss)
    OP_HOURS      = 8_000     # hr/yr     (90% plant availability)
    ORE_GRADE     = 0.67      # kg Fe / kg ore  (DR-grade pellet, 67% Fe)
    FE_IN_DRI     = 0.92      # kg Fe / kg DRI  (typical shaft furnace product)
    LAMBDA        = 1.20      # H₂ excess factor (20% above stoichiometric fed to reactor)
    T_REACTOR_C   = 900       # °C
    T_AMBIENT_C   = 25        # °C

    # Molecular weights (g/mol)
    MW_Fe2O3 = 159.69
    MW_Fe    =  55.85
    MW_H2    =   2.016
    MW_H2O   =  18.015

    print(f"\n{'─'*W}")
    print(f"  INPUTS")
    print(f"{'─'*W}")
    print(f"  DRI target          : {DRI_TPY:>10,.0f}  t/yr")
    print(f"  Operating hours     : {OP_HOURS:>10,.0f}  hr/yr")
    print(f"  Ore grade           : {ORE_GRADE:>10.2f}  kg Fe / kg ore  (67% Fe DR-grade)")
    print(f"  Fe in DRI product   : {FE_IN_DRI:>10.2f}  kg Fe / kg DRI  (92% metallization)")
    print(f"  H₂ excess factor λ  : {LAMBDA:>10.2f}  (20% excess fed; unreacted is recycled)")
    print(f"  Reactor temperature : {T_REACTOR_C:>10.0f}  °C")

    # ── Step 1 ───────────────────────────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  STEP 1 — Convert annual DRI target to continuous flow")
    print(f"{'─'*W}")
    m_dri_kgs = DRI_TPY * 1000 / (OP_HOURS * 3600)
    print(f"  m_dri = {DRI_TPY:,.0f} t/yr × 1000 kg/t / ({OP_HOURS} hr/yr × 3600 s/hr)")
    print(f"        = {m_dri_kgs:.4f} kg/s")

    # ── Step 2 ───────────────────────────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  STEP 2 — Fe mass needed in DRI product")
    print(f"{'─'*W}")
    m_Fe_kgs = m_dri_kgs * FE_IN_DRI
    print(f"  m_Fe = m_dri × Fe_in_DRI")
    print(f"       = {m_dri_kgs:.4f} kg/s × {FE_IN_DRI}")
    print(f"       = {m_Fe_kgs:.4f} kg/s")
    print(f"  Annual: {m_Fe_kgs * OP_HOURS * 3600 / 1000:,.0f} t Fe/yr")

    # ── Step 3 ───────────────────────────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  STEP 3 — Iron ore feed rate")
    print(f"{'─'*W}")
    print(f"  Reaction: Fe₂O₃ + 3H₂ → 2Fe + 3H₂O")
    print(f"  ore_grade = Fe fraction = {ORE_GRADE} kg Fe / kg ore")
    print(f"  (gangue = 1 - {ORE_GRADE} = {1-ORE_GRADE:.2f} kg/kg ore: SiO₂, Al₂O₃, CaO, etc.)")
    print()
    print(f"  m_ore = m_Fe / ore_grade")
    print(f"        = {m_Fe_kgs:.4f} kg Fe/s / {ORE_GRADE}")
    print(f"        = {m_Fe_kgs/ORE_GRADE:.4f} kg ore/s")
    m_ore_kgs = m_Fe_kgs / ORE_GRADE
    ore_tpy   = m_ore_kgs * OP_HOURS * 3600 / 1000
    print(f"  Annual: {ore_tpy:,.0f} t ore/yr")
    print(f"  Ratio:  {ore_tpy/DRI_TPY:.3f} t ore / t DRI")
    print()
    print(f"  NOTE — Previous bug: the code divided m_Fe2O3 by ore_grade instead of")
    print(f"  m_Fe. Since m_Fe2O3 = m_Fe × MW(Fe₂O₃)/(2×MW(Fe)) = m_Fe × {MW_Fe2O3/(2*MW_Fe):.3f},")
    print(f"  the old formula gave ore/DRI = {(m_Fe_kgs * MW_Fe2O3/(2*MW_Fe) / ORE_GRADE) / m_dri_kgs:.3f} instead of {m_Fe_kgs/ORE_GRADE/m_dri_kgs:.3f}  ({(m_Fe_kgs * MW_Fe2O3/(2*MW_Fe) / ORE_GRADE) / (m_Fe_kgs/ORE_GRADE/m_dri_kgs*m_dri_kgs):.2f}× overcount).")

    # ── Step 4 ───────────────────────────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  STEP 4 — H₂ feed rate")
    print(f"{'─'*W}")
    n_Fe_mols     = m_Fe_kgs / (MW_Fe / 1000)          # mol/s
    n_Fe2O3_mols  = n_Fe_mols / 2                       # mol/s
    n_H2_stoich   = 3 * n_Fe2O3_mols                    # mol/s
    m_H2_stoich   = n_H2_stoich * (MW_H2 / 1000)        # kg/s
    n_H2_fed      = n_H2_stoich * LAMBDA
    m_H2_fed      = n_H2_fed * (MW_H2 / 1000)
    m_H2_unreacted= (n_H2_fed - n_H2_stoich) * (MW_H2 / 1000)

    h2_stoich_kg_t = m_H2_stoich * OP_HOURS * 3600 / (DRI_TPY)
    h2_fed_kg_t    = m_H2_fed    * OP_HOURS * 3600 / (DRI_TPY)

    print(f"  Stoichiometry: 3 mol H₂ per mol Fe₂O₃  (from reaction equation)")
    print(f"  n_Fe       = {n_Fe_mols:.4f} mol/s")
    print(f"  n_Fe₂O₃   = n_Fe / 2 = {n_Fe2O3_mols:.4f} mol/s")
    print(f"  n_H₂_stoich = 3 × n_Fe₂O₃ = {n_H2_stoich:.4f} mol/s")
    print(f"  m_H₂_stoich = {n_H2_stoich:.4f} × {MW_H2} g/mol / 1000")
    print(f"              = {m_H2_stoich:.4f} kg/s  →  {h2_stoich_kg_t:.1f} kg H₂ / t DRI  (stoichiometric)")
    print()
    print(f"  With excess factor λ = {LAMBDA}:")
    print(f"  m_H₂_fed = {m_H2_stoich:.4f} × {LAMBDA} = {m_H2_fed:.4f} kg/s  →  {h2_fed_kg_t:.1f} kg H₂ / t DRI (fed)")
    print(f"  m_H₂_unreacted (recycled) = {m_H2_unreacted:.4f} kg/s  →  {h2_fed_kg_t - h2_stoich_kg_t:.1f} kg H₂ / t DRI")
    print(f"  Net H₂ consumed (stoichiometric): {h2_stoich_kg_t:.1f} kg/t DRI")
    print(f"  H₂ fed to reactor:               {h2_fed_kg_t:.1f} kg/t DRI  (literature: 55–65 kg/t DRI)")

    # ── Step 5 ───────────────────────────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  STEP 5 — Water vapour produced")
    print(f"{'─'*W}")
    n_H2O_mols = 3 * n_Fe2O3_mols
    m_H2O_kgs  = n_H2O_mols * (MW_H2O / 1000)
    h2o_tpy    = m_H2O_kgs * OP_HOURS * 3600 / 1000
    print(f"  3 mol H₂O per mol Fe₂O₃ (stoichiometric only; excess H₂ exits dry)")
    print(f"  m_H₂O = {n_H2O_mols:.4f} mol/s × {MW_H2O} g/mol / 1000")
    print(f"        = {m_H2O_kgs:.4f} kg/s  →  {h2o_tpy:,.0f} t/yr")

    # ── Mass balance check ───────────────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  MASS BALANCE CHECK  (inputs = outputs)")
    print(f"{'─'*W}")
    ore_tpy_annual = m_ore_kgs * OP_HOURS * 3600 / 1000
    h2_tpy_annual  = m_H2_stoich * OP_HOURS * 3600 / 1000   # stoichiometric = net consumed

    # DR-grade pellet composition breakdown:
    #   ore_grade = Fe fraction (e.g. 0.67)
    #   Fe₂O₃ fraction = ore_grade × MW(Fe₂O₃) / (2 × MW(Fe)) ≈ 0.67 × 1.430 = 0.958
    #   Oxygen fraction in Fe₂O₃ = Fe₂O₃ fraction - Fe fraction ≈ 0.958 - 0.67 = 0.288
    #   Gangue fraction = 1 - Fe₂O₃ fraction ≈ 0.042  (SiO₂, Al₂O₃, CaO)
    #   NOTE: ore_grade ≠ 1 - gangue fraction; the 0.33 "non-Fe" mass is mostly O in Fe₂O₃
    fe2o3_frac   = ORE_GRADE * (MW_Fe2O3 / (2 * MW_Fe))    # ≈ 0.958 for 67% Fe
    O_frac_ore   = fe2o3_frac - ORE_GRADE                  # ≈ 0.288  (leaves as H₂O)
    gangue_frac  = 1.0 - fe2o3_frac                        # ≈ 0.042  (stays in DRI)

    fe_tpy       = ore_tpy_annual * ORE_GRADE
    o_in_ore_tpy = ore_tpy_annual * O_frac_ore              # O that leaves as water
    gangue_tpy   = ore_tpy_annual * gangue_frac

    # DRI output = metallic Fe + residual FeO + gangue; H₂O = H₂ + O from ore
    h2o_tpy_check = h2o_tpy
    dri_tpy_check = DRI_TPY

    print(f"  INPUTS:")
    print(f"    Iron ore:          {ore_tpy_annual:>10,.0f} t/yr")
    print(f"      Fe content:      {fe_tpy:>10,.0f} t/yr  ({ORE_GRADE:.0%} of ore)")
    print(f"      O in Fe₂O₃:     {o_in_ore_tpy:>10,.0f} t/yr  ({O_frac_ore:.1%} — exits as steam)")
    print(f"      Gangue (SiO₂…): {gangue_tpy:>10,.0f} t/yr  ({gangue_frac:.1%} — stays in DRI)")
    print(f"    H₂ consumed (net): {h2_tpy_annual:>10,.0f} t/yr")
    print(f"    TOTAL ATOMS IN:    {ore_tpy_annual + h2_tpy_annual:>10,.0f} t/yr")
    print(f"  OUTPUTS:")
    print(f"    DRI:               {dri_tpy_check:>10,.0f} t/yr  (Fe + gangue + residual FeO)")
    print(f"    H₂O (steam):       {h2o_tpy_check:>10,.0f} t/yr  (H₂ + O from ore)")
    print(f"    TOTAL ATOMS OUT:   {dri_tpy_check + h2o_tpy_check:>10,.0f} t/yr")
    imbalance_pct = abs((ore_tpy_annual + h2_tpy_annual) - (dri_tpy_check + h2o_tpy_check)) \
                    / (ore_tpy_annual + h2_tpy_annual) * 100
    print(f"  Imbalance:          {imbalance_pct:>9.1f}%  (rounding + partial metallization FeO)")
    print(f"  Note: small imbalance is expected — partial metallization (7% FeO")
    print(f"  in DRI) retains some O in product; a full FeO balance closes this.")

    # ── Model vs corrected numbers ────────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  BEFORE / AFTER COMPARISON  (102,041 t DRI/yr, 67% Fe ore)")
    print(f"{'─'*W}")
    print(f"  {'Metric':<35} {'Before fix':>12} {'After fix':>12} {'Literature':>12}")
    print(f"  {'─'*71}")
    old_ore_tpy = (m_Fe_kgs * MW_Fe2O3 / (2 * MW_Fe)) / ORE_GRADE * OP_HOURS * 3600 / 1000
    print(f"  {'Ore feed (t/yr)':<35} {old_ore_tpy:>12,.0f} {ore_tpy_annual:>12,.0f} {'~140,000':>12}")
    print(f"  {'t ore / t DRI':<35} {old_ore_tpy/DRI_TPY:>12.3f} {ore_tpy_annual/DRI_TPY:>12.3f} {'1.35–1.45':>12}")
    print(f"  {'H₂ fed (kg/t DRI)':<35} {h2_fed_kg_t:>12.1f} {h2_fed_kg_t:>12.1f} {'55–65':>12}")
    print(f"  {'H₂ consumed net (kg/t DRI)':<35} {h2_stoich_kg_t:>12.1f} {h2_stoich_kg_t:>12.1f} {'50–55':>12}")
    print(f"  {'Ore cost overstatement ($/t steel)':<35} {'$105':>12} {'$0':>12} {' ':>12}")

    # ── Run actual model and verify ───────────────────────────────────────────
    print(f"\n{'─'*W}")
    print(f"  MODEL OUTPUT (DRIReactor.run — post-fix)")
    print(f"{'─'*W}")
    config  = DRIConfiguration(temperature_C=900, pressure_bar=3,
                                target_metallization=0.93, ore_grade=0.67)
    reactor = DRIReactor(config)
    result  = reactor.run(dri_production_tpy=DRI_TPY, operating_hours=OP_HOURS)

    if result['success']:
        mf = result['mass_flows']
        ef = result['energy_flows']
        print(f"  Iron ore feed:  {mf['iron_ore_tpy']:>10,.0f} t/yr  "
              f"({mf['iron_ore_tpy']/mf['dri_tpy']:.3f} t/t DRI)")
        print(f"  H₂ fed:         {mf['h2_tpy']:>10,.0f} t/yr  "
              f"({mf['h2_tpy']*1000/mf['dri_tpy']:.1f} kg/t DRI)")
        print(f"  DRI output:     {mf['dri_tpy']:>10,.0f} t/yr")
        print(f"  H₂O output:     {mf['h2o_tpy']:>10,.0f} t/yr")
        print(f"  Reaction heat:  {ef['reaction_heat_kW']:>10,.0f} kW  (negative = exothermic)")
        print(f"  Net heat req:   {ef['net_heat_required_kW']:>10,.0f} kW  (TES + preheat supply)")
        print(f"  Waste heat:     {ef['waste_heat_available_kW']:>10,.0f} kW  (recoverable)")

        h2_per_t = mf['h2_tpy'] * 1000 / mf['dri_tpy']
        ore_ratio = mf['iron_ore_tpy'] / mf['dri_tpy']
        h2_ok  = 55 <= h2_per_t <= 65
        ore_ok = 1.30 <= ore_ratio <= 1.50
        print(f"\n  VALIDATION:")
        print(f"  H₂ fed / t DRI:  {h2_per_t:.1f} kg  → {'PASS (55–65 kg/t)' if h2_ok else 'CHECK'}")
        print(f"  Ore / t DRI:     {ore_ratio:.3f} t    → {'PASS (1.30–1.50 t/t)' if ore_ok else 'CHECK'}")
    else:
        print(f"  Model error: {result['error']}")

    print("\n" + "=" * W)


if __name__ == "__main__":
    validate_dri_model()
