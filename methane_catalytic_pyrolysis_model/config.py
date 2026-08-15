"""
Configuration System for Methane Pyrolysis Integrated Model

Supports loading configuration from YAML files and programmatic configuration.
"""

import yaml
import logging
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass, field, asdict

# Import constants for defaults
from methane_catalytic_pyrolysis_model.constants import *

logger = logging.getLogger(__name__)


@dataclass
class SystemConfig:
    """System-level configuration"""
    name: str = "Methane Pyrolysis Integrated System"
    version: str = "0.1.0-dev"
    modules: Dict[str, bool] = field(default_factory=lambda: {
        'methane_pyrolysis': True,
        'dri': False,
        'eaf': False,
        'tes': False,
        'renewables': False
    })


@dataclass
class ProductionConfig:
    """Production targets and operating parameters"""
    steel_target_tpy: float = 100_000
    operating_hours_per_year: float = 8000
    availability: float = 0.91


@dataclass
class MethanePyrolysisConfig:
    """Methane pyrolysis reactor configuration"""
    reactor_type: str = "CounterCurrentMPR"  # or "FluidizedBedReactor"
    num_stages: int = 3
    temperature_C: float = MP_T_OPT_C
    pressure_bar: list = field(default_factory=lambda: [1, 4, 12])
    catalyst_type: str = "hematite"
    particle_diameter_mm: float = CATALYST_PARTICLE_SIZE_TYP_MM
    target_conversion: float = MP_CONVERSION_CCMPR


@dataclass
class DRIConfig:
    """DRI reactor configuration"""
    reactor_type: str = "shaft"  # or "rotary_kiln"
    temperature_C: float = DRI_T_OPT_C
    pressure_bar: float = DRI_P_OPT_BAR
    residence_time_hr: float = DRI_RESIDENCE_TIME_TYP_HR
    ore_type: str = "hematite"
    ore_grade: float = 0.65
    target_metallization: float = DRI_METALLIZATION_TYP


@dataclass
class EAFConfig:
    """EAF configuration"""
    capacity_tpy: float = 100_000
    temperature_C: float = EAF_T_OPT_C
    power_MW: float = 75
    energy_consumption_kwh_per_tonne: float = EAF_ENERGY_KWH_PER_TONNE_TYP
    carbon_injection_kg_per_tonne: float = EAF_CARBON_PER_TONNE_STEEL
    tap_to_tap_time_min: float = EAF_TAP_TO_TAP_TYP_MIN


@dataclass
class TESConfig:
    """TES battery configuration"""
    enabled: bool = False
    capacity_MWh: float = 2000
    max_charge_power_MW: float = 50
    max_discharge_power_MW: float = 50
    energy_density_kwh_per_kg: float = TES_ENERGY_DENSITY_KWH_PER_KG
    discharge_efficiency_heat: float = TES_EFFICIENCY_HEAT
    discharge_efficiency_elec: float = TES_EFFICIENCY_ELECTRICITY
    build_years: int = 2


@dataclass
class HeatRecoveryConfig:
    """Heat recovery configuration"""
    enabled: bool = True
    heat_exchanger_efficiency: float = HX_EFFICIENCY_TYP
    minimum_temperature_difference_C: float = HX_DELTA_T_MIN_C


@dataclass
class GraphiteAllocationConfig:
    """Graphite allocation strategy"""
    allocation_strategy: str = "priority"  # or "optimized", "manual"
    priorities: list = field(default_factory=lambda: GRAPHITE_ALLOCATION_PRIORITY)
    market_sales_enabled: bool = True


@dataclass
class EconomicsConfig:
    """Economic parameters"""
    discount_rate: float = DISCOUNT_RATE
    project_lifetime_years: int = PROJECT_LIFETIME_YEARS

    prices: Dict[str, float] = field(default_factory=lambda: {
        'natural_gas_usd_per_kg': PRICE_NATURAL_GAS_USD_PER_KG,
        'electricity_usd_per_kwh': PRICE_ELECTRICITY_USD_PER_KWH,
        'iron_ore_usd_per_tonne': PRICE_IRON_ORE_USD_PER_TONNE,
        'steel_usd_per_tonne': PRICE_STEEL_USD_PER_TONNE,
        'graphite_usd_per_tonne': PRICE_GRAPHITE_USD_PER_TONNE,
        'hydrogen_usd_per_kg': PRICE_HYDROGEN_USD_PER_KG
    })

    capex_multipliers: Dict[str, float] = field(default_factory=lambda: {
        'installation': CAPEX_INSTALLATION_MULTIPLIER,
        'contingency': CAPEX_CONTINGENCY_MULTIPLIER
    })

    opex: Dict[str, Any] = field(default_factory=lambda: {
        'labor_usd_per_year': OPEX_LABOR_USD_PER_YEAR,
        'maintenance_fraction_of_capex': OPEX_MAINTENANCE_FRACTION
    })


@dataclass
class OutputConfig:
    """Output configuration"""
    results_dir: str = "results/"
    save_timeseries: bool = True
    save_plots: bool = True
    plot_formats: list = field(default_factory=lambda: ["png", "pdf"])
    verbosity: str = "INFO"  # DEBUG, INFO, WARNING, ERROR


class Config:
    """Main configuration manager"""

    def __init__(self):
        """Initialize with default configuration"""
        self.system = SystemConfig()
        self.production = ProductionConfig()
        self.methane_pyrolysis = MethanePyrolysisConfig()
        self.dri = DRIConfig()
        self.eaf = EAFConfig()
        self.tes = TESConfig()
        self.heat_recovery = HeatRecoveryConfig()
        self.graphite = GraphiteAllocationConfig()
        self.economics = EconomicsConfig()
        self.output = OutputConfig()

    @classmethod
    def from_yaml(cls, yaml_path: str) -> 'Config':
        """
        Load configuration from YAML file

        Args:
            yaml_path: Path to YAML configuration file

        Returns:
            Config object
        """
        config = cls()

        yaml_path = Path(yaml_path)
        if not yaml_path.exists():
            logger.warning(f"Config file {yaml_path} not found, using defaults")
            return config

        with open(yaml_path, 'r') as f:
            data = yaml.safe_load(f)

        if data is None:
            logger.warning(f"Empty config file {yaml_path}, using defaults")
            return config

        # Update configuration sections
        if 'system' in data:
            config.update_section('system', data['system'])
        if 'production' in data:
            config.update_section('production', data['production'])
        if 'methane_pyrolysis' in data:
            config.update_section('methane_pyrolysis', data['methane_pyrolysis'])
        if 'dri' in data:
            config.update_section('dri', data['dri'])
        if 'eaf' in data:
            config.update_section('eaf', data['eaf'])
        if 'tes' in data:
            config.update_section('tes', data['tes'])
        if 'heat_recovery' in data:
            config.update_section('heat_recovery', data['heat_recovery'])
        if 'graphite' in data:
            config.update_section('graphite', data['graphite'])
        if 'economics' in data:
            config.update_section('economics', data['economics'])
        if 'output' in data:
            config.update_section('output', data['output'])

        logger.info(f"Loaded configuration from {yaml_path}")
        return config

    def update_section(self, section: str, values: Dict[str, Any]):
        """Update a configuration section with values from dict"""
        if not hasattr(self, section):
            logger.warning(f"Unknown configuration section: {section}")
            return

        section_obj = getattr(self, section)
        for key, value in values.items():
            if hasattr(section_obj, key):
                setattr(section_obj, key, value)
            else:
                logger.warning(f"Unknown parameter {key} in section {section}")

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary"""
        return {
            'system': asdict(self.system),
            'production': asdict(self.production),
            'methane_pyrolysis': asdict(self.methane_pyrolysis),
            'dri': asdict(self.dri),
            'eaf': asdict(self.eaf),
            'tes': asdict(self.tes),
            'heat_recovery': asdict(self.heat_recovery),
            'graphite': asdict(self.graphite),
            'economics': asdict(self.economics),
            'output': asdict(self.output)
        }

    def to_yaml(self, yaml_path: str):
        """
        Save configuration to YAML file

        Args:
            yaml_path: Path to save YAML configuration
        """
        yaml_path = Path(yaml_path)
        yaml_path.parent.mkdir(parents=True, exist_ok=True)

        with open(yaml_path, 'w') as f:
            yaml.dump(self.to_dict(), f, default_flow_style=False, sort_keys=False)

        logger.info(f"Saved configuration to {yaml_path}")

    def validate(self) -> bool:
        """
        Validate configuration for physical consistency

        Returns:
            True if valid, False otherwise
        """
        valid = True

        # Temperature checks
        if self.methane_pyrolysis.temperature_C < MP_T_MIN_C or self.methane_pyrolysis.temperature_C > MP_T_MAX_C:
            logger.error(f"Methane pyrolysis temperature {self.methane_pyrolysis.temperature_C}°C outside valid range "
                        f"[{MP_T_MIN_C}, {MP_T_MAX_C}]")
            valid = False

        if self.system.modules['dri']:
            if self.dri.temperature_C < DRI_T_MIN_C or self.dri.temperature_C > DRI_T_MAX_C:
                logger.error(f"DRI temperature {self.dri.temperature_C}°C outside valid range "
                            f"[{DRI_T_MIN_C}, {DRI_T_MAX_C}]")
                valid = False

        # Pressure checks
        if isinstance(self.methane_pyrolysis.pressure_bar, list):
            for p in self.methane_pyrolysis.pressure_bar:
                if p < MP_P_MIN_BAR or p > MP_P_MAX_BAR:
                    logger.error(f"Methane pyrolysis pressure {p} bar outside valid range "
                                f"[{MP_P_MIN_BAR}, {MP_P_MAX_BAR}]")
                    valid = False

        # Production targets
        if self.production.steel_target_tpy <= 0:
            logger.error("Steel target must be positive")
            valid = False

        # Economic parameters
        if self.economics.discount_rate < 0 or self.economics.discount_rate > 1:
            logger.error(f"Discount rate {self.economics.discount_rate} must be between 0 and 1")
            valid = False

        return valid

    def __repr__(self) -> str:
        """String representation"""
        enabled_modules = [k for k, v in self.system.modules.items() if v]
        return (f"Config(name='{self.system.name}', "
                f"modules={enabled_modules}, "
                f"steel_target={self.production.steel_target_tpy:.0f} tpy)")


def load_config(yaml_path: Optional[str] = None) -> Config:
    """
    Convenience function to load configuration

    Args:
        yaml_path: Path to YAML file, or None for defaults

    Returns:
        Config object
    """
    if yaml_path is None:
        return Config()
    else:
        return Config.from_yaml(yaml_path)


if __name__ == "__main__":
    # Test configuration system
    print("=" * 70)
    print("Configuration System Test")
    print("=" * 70)

    # Create default config
    config = Config()
    print(f"\nDefault config: {config}")
    print(f"Valid: {config.validate()}")

    # Show some values
    print(f"\nMethane pyrolysis temperature: {config.methane_pyrolysis.temperature_C}°C")
    print(f"Steel target: {config.production.steel_target_tpy:,} tpy")
    print(f"Discount rate: {config.economics.discount_rate:.1%}")
    print(f"TES enabled: {config.tes.enabled}")

    # Save example config
    output_path = "data/configurations/example_config.yaml"
    try:
        config.to_yaml(output_path)
        print(f"\n✓ Saved example configuration to {output_path}")
    except Exception as e:
        print(f"\n✗ Could not save config: {e}")

    print("\n" + "=" * 70)
