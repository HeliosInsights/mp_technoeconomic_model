"""
Physical and Chemical Constants

Universal constants, molecular weights, physical properties, unit conversion factors,
and numerical tolerances. All values in SI units unless otherwise noted.
"""

# ============================================================================
# Universal Constants
# ============================================================================

R = 8.314          # J/(mol·K) - Universal gas constant
AVOGADRO = 6.02214076e23  # molecules/mol

# Standard conditions
T_STD = 273.15     # K (0°C)
P_STD = 101325     # Pa (1 atm)

T_ABS_ZERO = 0.0   # K


# ============================================================================
# Molecular Weights (g/mol)
# ============================================================================

# Elements
MW_H = 1.008
MW_C = 12.011
MW_O = 15.999
MW_N = 14.007
MW_FE = 55.845
MW_SI = 28.085
MW_AL = 26.982

# Gases
MW_H2 = 2.016
MW_O2 = 31.998
MW_N2 = 28.014
MW_CH4 = 16.043
MW_CO = 28.010
MW_CO2 = 44.009
MW_H2O = 18.015

# Iron compounds
MW_FE2O3 = 159.687  # Hematite
MW_FE3O4 = 231.533  # Magnetite
MW_FEO = 71.844     # Wüstite
MW_FE3C = 179.546   # Cementite

# Other compounds
MW_SIO2 = 60.084    # Silica
MW_AL2O3 = 101.961  # Alumina


# ============================================================================
# Heating values (CH₄)
# ============================================================================
# Higher Heating Value (HHV) of methane. Industry-standard reference value
# from NIST/ISO 6976. Used for NG cost and energy-input bookkeeping.
CH4_HHV_MJ_PER_KG  = 55.5                                      # MJ / kg
CH4_HHV_GJ_PER_KG  = CH4_HHV_MJ_PER_KG / 1000                  # 0.0555 GJ/kg
CH4_HHV_MWH_PER_KG = CH4_HHV_MJ_PER_KG / 3600  

# ============================================================================
# Heating values (H2)
# ============================================================================
H2_HHV_MJ_PER_KG  = 142.0 # 142 MJ/kg
H2_HHV_MWH_PER_KG = H2_HHV_MJ_PER_KG / 3600  # 0.040 MWh/kg
# ============================================================================
# Physical Properties
# ============================================================================

# Densities (kg/m³)
DENSITY_GRAPHITE = 2260
DENSITY_HEMATITE = 5000
DENSITY_MAGNETITE = 5170
DENSITY_DRI = 3000
DENSITY_STEEL = 7850

# Heat capacities (J/kg·K, approximate)
CP_H2 = 14300
CP_CH4 = 2200
CP_H2O = 4180          # LIQUID water. For steam use CP_STEAM.
CP_STEAM = 2000        # water vapour, mean 25-450 °C (≈1.87 at 25, 2.05 at 450 °C)
CP_GRAPHITE = 710
CP_IRON = 450
CP_STEEL = 490


# ============================================================================
# Unit Conversion Factors
# ============================================================================

# Temperature
CELSIUS_TO_KELVIN = 273.15

# Pressure
BAR_TO_PA = 1e5
ATM_TO_PA = 101325
PSI_TO_PA = 6894.76

# Energy
KWH_TO_J = 3.6e6
MWH_TO_J = 3.6e9
BTU_TO_J = 1055.06

# Mass
TONNE_TO_KG = 1000
LB_TO_KG = 0.453592

# Time
HOUR_TO_S = 3600
DAY_TO_S = 86400
YEAR_TO_S = 31557600  # 365.25 days


# ============================================================================
# Numerical Tolerances
# ============================================================================

CONVERGENCE_TOL = 1e-4
MASS_BALANCE_TOL = 0.01   # 1% mass balance error allowed
ENERGY_BALANCE_TOL = 0.01  # 1% energy balance error allowed
MAX_ITERATIONS = 100


# ============================================================================
# Helper Functions
# ============================================================================

def celsius_to_kelvin(temp_c: float) -> float:
    """Convert Celsius to Kelvin"""
    return temp_c + CELSIUS_TO_KELVIN


def kelvin_to_celsius(temp_k: float) -> float:
    """Convert Kelvin to Celsius"""
    return temp_k - CELSIUS_TO_KELVIN


def bar_to_pa(pressure_bar: float) -> float:
    """Convert bar to Pascals"""
    return pressure_bar * BAR_TO_PA


def pa_to_bar(pressure_pa: float) -> float:
    """Convert Pascals to bar"""
    return pressure_pa / BAR_TO_PA


def tpy_to_kg_per_s(mass_tpy: float, operating_hours: float = 8000) -> float:
    """
    Convert tonnes/year to kg/s

    Args:
        mass_tpy: Mass flow in tonnes per year
        operating_hours: Annual operating hours (default 8000)

    Returns:
        Mass flow in kg/s
    """
    return (mass_tpy * TONNE_TO_KG) / (operating_hours * HOUR_TO_S)


def kg_per_s_to_tpy(mass_kg_s: float, operating_hours: float = 8000) -> float:
    """
    Convert kg/s to tonnes/year

    Args:
        mass_kg_s: Mass flow in kg/s
        operating_hours: Annual operating hours (default 8000)

    Returns:
        Mass flow in tonnes per year
    """
    return (mass_kg_s * operating_hours * HOUR_TO_S) / TONNE_TO_KG
