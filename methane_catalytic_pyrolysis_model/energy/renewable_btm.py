"""
Behind-the-Meter Renewable Energy Model

Models behind-the-meter renewable + TES dispatch for an industrial facility
in South Australia or New South Wales.

Simulates 8760-hour annual operation:
- Synthetic solar/wind capacity factor profiles for SA or NSW
- TES charge when generation > demand
- TES discharge when demand > generation
- Grid supplement for remainder

SA solar: annual CF ~22%, strong summer peaks
SA wind:  annual CF ~38%, good overnight generation
NSW solar: annual CF ~20%
NSW wind:  annual CF ~30%
"""

import sys
import numpy as np
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, Optional

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


@dataclass
class RenewableBTMConfig:
    solar_capacity_mw: float = 50.0
    wind_capacity_mw: float = 80.0
    tes_capacity_mwh: float = 200.0     # electrical storage equivalent
    tes_power_mw: float = 40.0
    facility_baseload_mw: float = 20.0  # constant electrical demand
    location: str = 'SA'                # 'SA' or 'NSW'
    year: int = 2024


class RenewableBTMSystem:
    """
    Behind-the-meter renewable + TES dispatch for industrial facility.

    Models 8760-hour annual operation:
    - Synthetic solar/wind capacity factor profiles for SA or NSW
    - TES charge when generation > demand
    - TES discharge when demand > generation
    - Grid supplement for remainder

    SA solar: annual CF ~22%, strong summer peaks
    SA wind:  annual CF ~38%, good overnight generation
    NSW solar: annual CF ~20%
    NSW wind:  annual CF ~30%
    """

    # Location-specific parameters
    LOCATION_PARAMS = {
        'SA': {
            'solar_annual_cf': 0.22,
            'wind_annual_cf': 0.38,
            'solar_peak_cf': 0.85,     # noon summer peak
            'wind_seasonal_amplitude': 0.08,  # stronger in winter
            'wind_diurnal_amplitude': 0.05,   # stronger overnight
        },
        'NSW': {
            'solar_annual_cf': 0.20,
            'wind_annual_cf': 0.30,
            'solar_peak_cf': 0.80,
            'wind_seasonal_amplitude': 0.06,
            'wind_diurnal_amplitude': 0.04,
        },
    }

    def __init__(self, config: RenewableBTMConfig = None):
        self.config = config or RenewableBTMConfig()
        loc = self.config.location if self.config.location in self.LOCATION_PARAMS else 'SA'
        self.loc_params = self.LOCATION_PARAMS[loc]

    def generate_solar_profile(self, hours: int = 8760) -> np.ndarray:
        """
        Generate synthetic hourly solar CF profile.
        Uses sinusoidal daily + seasonal pattern with noise.
        SA: peak CF 0.85 summer noon, 0 at night
        """
        np.random.seed(42)
        cf = np.zeros(hours)
        params = self.loc_params
        peak_cf = params['solar_peak_cf']
        annual_cf_target = params['solar_annual_cf']

        for h in range(hours):
            day = h // 24
            hour_of_day = h % 24

            # Seasonal factor: maximum in summer (day 355 = Dec 22 in Southern Hemisphere)
            # Southern hemisphere: summer = Dec/Jan, cos peaks at day 355
            day_of_year = day % 365
            seasonal = 1.0 + 0.25 * np.cos(2 * np.pi * (day_of_year - 355) / 365)

            # Daily: bell curve peaking at solar noon (hour 12)
            if 6 <= hour_of_day <= 18:
                daily = np.sin(np.pi * (hour_of_day - 6) / 12)
            else:
                daily = 0.0

            cf[h] = peak_cf * seasonal * daily

        # Add random noise (5%)
        noise = 1.0 + 0.05 * np.random.randn(hours)
        cf = cf * noise
        cf = np.clip(cf, 0.0, 1.0)

        # Rescale to match target annual CF
        actual_cf = cf.mean()
        if actual_cf > 0:
            scale = annual_cf_target / actual_cf
            cf = np.clip(cf * scale, 0.0, 1.0)

        return cf

    def generate_wind_profile(self, hours: int = 8760) -> np.ndarray:
        """
        Generate synthetic hourly wind CF profile.
        Weibull-inspired distribution with diurnal + seasonal variation.
        SA: mean CF ~38%, stronger overnight and winter
        """
        np.random.seed(42 + 1)
        params = self.loc_params
        annual_cf_target = params['wind_annual_cf']
        seasonal_amp = params['wind_seasonal_amplitude']
        diurnal_amp = params['wind_diurnal_amplitude']

        # Base Weibull-like noise (shape k=2, scale lambda=1)
        # Use Rayleigh distribution approximation (k=2 Weibull)
        base = np.random.rayleigh(scale=0.8, size=hours)
        # Rayleigh mean = scale * sqrt(pi/2) ≈ scale * 1.253
        # Normalize to mean ~1
        base = base / base.mean()

        cf = np.zeros(hours)
        for h in range(hours):
            day = h // 24
            hour_of_day = h % 24
            day_of_year = day % 365

            # Seasonal: stronger in winter (Southern hemisphere winter ≈ June-August, day 172)
            seasonal = 1.0 + seasonal_amp * np.cos(2 * np.pi * (day_of_year - 172 + 182) / 365)

            # Diurnal: stronger overnight (midnight = 1, noon = -1)
            diurnal = 1.0 - diurnal_amp * np.cos(2 * np.pi * hour_of_day / 24)

            cf[h] = annual_cf_target * seasonal * diurnal * base[h]

        cf = np.clip(cf, 0.0, 1.0)

        # Rescale to match target annual CF
        actual_cf = cf.mean()
        if actual_cf > 0:
            scale = annual_cf_target / actual_cf
            cf = np.clip(cf * scale, 0.0, 1.0)

        return cf

    def simulate_annual_dispatch(self) -> Dict:
        """
        Simulate 8760-hour dispatch: generation → demand → TES → grid.
        Returns: generation_mwh, demand_mwh, tes_charge_mwh, tes_discharge_mwh,
                 grid_mwh, curtailed_mwh, renewable_fraction, capacity_factors
        """
        hours = 8760
        cfg = self.config

        # Generate profiles
        solar_cf = self.generate_solar_profile(hours)
        wind_cf = self.generate_wind_profile(hours)

        # Hourly generation (MWh)
        solar_gen = solar_cf * cfg.solar_capacity_mw
        wind_gen = wind_cf * cfg.wind_capacity_mw
        total_gen = solar_gen + wind_gen

        # Constant demand (MWh/h)
        demand = np.full(hours, cfg.facility_baseload_mw)

        # TES state
        tes_soc_mwh = cfg.tes_capacity_mwh * 0.5  # start at 50%
        tes_charge = np.zeros(hours)
        tes_discharge = np.zeros(hours)
        grid_import = np.zeros(hours)
        curtailed = np.zeros(hours)
        tes_soc_history = np.zeros(hours + 1)
        tes_soc_history[0] = tes_soc_mwh

        tes_charge_efficiency = 0.90
        tes_discharge_efficiency = 0.90
        tes_power_mw = cfg.tes_power_mw

        for h in range(hours):
            gen_h = total_gen[h]
            dem_h = demand[h]
            surplus = gen_h - dem_h

            if surplus > 0:
                # Excess generation: charge TES
                available_charge_capacity = (
                    min(cfg.tes_capacity_mwh - tes_soc_mwh, tes_power_mw)
                )
                charge = min(surplus, available_charge_capacity)
                tes_soc_mwh = min(
                    cfg.tes_capacity_mwh,
                    tes_soc_mwh + charge * tes_charge_efficiency
                )
                tes_charge[h] = charge
                curtailed[h] = max(0.0, surplus - charge)
            else:
                # Deficit: discharge TES, then grid
                deficit = -surplus
                available_discharge = min(tes_soc_mwh * tes_discharge_efficiency, tes_power_mw)
                discharge = min(deficit, available_discharge)
                tes_soc_mwh = max(
                    0.0,
                    tes_soc_mwh - (discharge / tes_discharge_efficiency if tes_discharge_efficiency > 0 else discharge)
                )
                tes_discharge[h] = discharge
                unmet = deficit - discharge
                grid_import[h] = max(0.0, unmet)

            tes_soc_history[h + 1] = tes_soc_mwh

        # Summary statistics
        total_gen_mwh = total_gen.sum()
        total_demand_mwh = demand.sum()
        total_tes_charge_mwh = tes_charge.sum()
        total_tes_discharge_mwh = tes_discharge.sum()
        total_grid_mwh = grid_import.sum()
        total_curtailed_mwh = curtailed.sum()

        renewable_supplied_mwh = total_demand_mwh - total_grid_mwh
        renewable_fraction_actual = (
            renewable_supplied_mwh / total_demand_mwh if total_demand_mwh > 0 else 0.0
        )

        return {
            'hours': hours,
            'solar_gen_mwh_per_h': solar_gen,
            'wind_gen_mwh_per_h': wind_gen,
            'total_gen_mwh_per_h': total_gen,
            'demand_mwh_per_h': demand,
            'tes_charge_mwh_per_h': tes_charge,
            'tes_discharge_mwh_per_h': tes_discharge,
            'tes_soc_mwh': tes_soc_history,
            'grid_import_mwh_per_h': grid_import,
            'curtailed_mwh_per_h': curtailed,
            # Annual totals
            'total_solar_mwh': solar_gen.sum(),
            'total_wind_mwh': wind_gen.sum(),
            'total_generation_mwh': total_gen_mwh,
            'total_demand_mwh': total_demand_mwh,
            'total_tes_charge_mwh': total_tes_charge_mwh,
            'total_tes_discharge_mwh': total_tes_discharge_mwh,
            'total_grid_mwh': total_grid_mwh,
            'total_curtailed_mwh': total_curtailed_mwh,
            # Performance
            'renewable_fraction': renewable_fraction_actual,
            'renewable_pct': renewable_fraction_actual * 100,
            'capacity_factors': {
                'solar': solar_cf.mean(),
                'wind': wind_cf.mean(),
                'solar_cf_array': solar_cf,
                'wind_cf_array': wind_cf,
            },
            'config': {
                'solar_mw': cfg.solar_capacity_mw,
                'wind_mw': cfg.wind_capacity_mw,
                'tes_mwh': cfg.tes_capacity_mwh,
                'demand_mw': cfg.facility_baseload_mw,
                'location': cfg.location,
            }
        }

    def size_for_renewable_fraction(
        self,
        demand_mw: float,
        target_fraction: float,
        tes_hours: float = 8.0
    ) -> 'RenewableBTMConfig':
        """
        Auto-size solar + wind + TES capacity to achieve target renewable fraction.
        Uses heuristic: wind provides base, solar provides peak, TES bridges gap.
        Returns updated config with sized capacities.

        Heuristic sizing for SA:
        wind_capacity = demand_mw * target_fraction * 0.7 / 0.38  (0.38 CF)
        solar_capacity = demand_mw * target_fraction * 0.3 / 0.22 (0.22 CF)
        tes_capacity = demand_mw * tes_hours
        """
        loc = self.config.location
        params = self.LOCATION_PARAMS.get(loc, self.LOCATION_PARAMS['SA'])

        wind_cf = params['wind_annual_cf']
        solar_cf = params['solar_annual_cf']

        # Wind covers 70% of renewable generation, solar 30%
        wind_capacity_mw = demand_mw * target_fraction * 0.70 / wind_cf
        solar_capacity_mw = demand_mw * target_fraction * 0.30 / solar_cf

        tes_capacity_mwh = demand_mw * tes_hours
        tes_power_mw = demand_mw * 0.5  # 50% of peak demand

        new_config = RenewableBTMConfig(
            solar_capacity_mw=solar_capacity_mw,
            wind_capacity_mw=wind_capacity_mw,
            tes_capacity_mwh=tes_capacity_mwh,
            tes_power_mw=tes_power_mw,
            facility_baseload_mw=demand_mw,
            location=self.config.location,
            year=self.config.year,
        )
        return new_config


if __name__ == '__main__':
    system = RenewableBTMSystem()
    result = system.simulate_annual_dispatch()
    print(f"Renewable fraction: {result['renewable_pct']:.1f}%")
    print(f"Solar CF:           {result['capacity_factors']['solar']:.3f}")
    print(f"Wind CF:            {result['capacity_factors']['wind']:.3f}")
    print(f"Total generation:   {result['total_generation_mwh']:,.0f} MWh")
    print(f"Total demand:       {result['total_demand_mwh']:,.0f} MWh")
    print(f"Grid import:        {result['total_grid_mwh']:,.0f} MWh")
    print(f"Curtailed:          {result['total_curtailed_mwh']:,.0f} MWh")
