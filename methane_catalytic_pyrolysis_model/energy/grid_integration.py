"""
Grid Integration Module
Handles electricity pricing, demand profiles, and grid interaction for industrial facilities.

Key Features:
- Time-series electricity pricing (spot market, time-of-use)
- Industrial demand profiles (EAF, DRI reactor scheduling)
- Peak/off-peak arbitrage for TES battery dispatch
- Grid constraints and curtailment modeling
- Renewable energy integration (solar/wind intermittency)
- NEMOSIS integration for Australian NEM historical pricing data

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum
# nemosis and nemed are optional — imported lazily inside load_nemosis_data()
# pip install nemosis nemed  (requires internet access to AEMO data)

class PricingModel(Enum):
    """Electricity pricing models"""
    FLAT = "flat"  # Single price all hours
    TIME_OF_USE = "time_of_use"  # Peak/off-peak/shoulder
    REAL_TIME = "real_time"  # Spot market pricing
    SEASONAL = "seasonal"  # Varies by season
    NEMOSIS = "nemosis"  # Australian NEM historical data


@dataclass
class TimeOfUsePeriod:
    """Time-of-use pricing period definition"""
    name: str
    hours: List[int]  # Hours of day (0-23)
    months: List[int]  # Months (1-12)
    price_usd_per_kwh: float


class ElectricityPricing:
    """
    Models electricity pricing for industrial facilities.

    Supports multiple pricing structures:
    - Flat rate
    - Time-of-use (TOU) with peak/off-peak/shoulder periods
    - Real-time pricing (RTP) with hourly spot prices
    - Seasonal variations
    - NEMOSIS: Australian NEM historical spot prices
    """

    def __init__(self,
                 model: PricingModel = PricingModel.TIME_OF_USE,
                 base_price_usd_per_kwh: float = 0.08):
        """
        Initialize electricity pricing model.

        Args:
            model: Pricing model type
            base_price_usd_per_kwh: Base electricity price ($/kWh)
        """
        self.model = model
        self.base_price = base_price_usd_per_kwh
        self.tou_periods: List[TimeOfUsePeriod] = []
        self.spot_prices: Optional[np.ndarray] = None  # 8760 hourly prices

    def add_tou_period(self,
                       name: str,
                       hours: List[int],
                       months: List[int],
                       price_usd_per_kwh: float):
        """
        Add a time-of-use pricing period.

        Args:
            name: Period name (e.g., "peak", "off-peak")
            hours: Hours of day (0-23) when this period applies
            months: Months (1-12) when this period applies
            price_usd_per_kwh: Electricity price during this period
        """
        period = TimeOfUsePeriod(
            name=name,
            hours=hours,
            months=months,
            price_usd_per_kwh=price_usd_per_kwh
        )
        self.tou_periods.append(period)

    def set_default_tou_structure(self):
        """
        Set default time-of-use structure (Australian NEM-like).

        Peak: 7am-10pm weekdays, high price
        Off-peak: 10pm-7am all days, low price
        Shoulder: 7am-10pm weekends, medium price
        """
        # Off-peak: 10pm to 7am all days (lowest price)
        self.add_tou_period(
            name="off_peak",
            hours=list(range(0, 7)) + list(range(22, 24)),
            months=list(range(1, 13)),
            price_usd_per_kwh=self.base_price * 0.6  # 40% discount
        )

        # Peak: 7am to 10pm weekdays (highest price)
        self.add_tou_period(
            name="peak",
            hours=list(range(7, 22)),
            months=list(range(1, 13)),
            price_usd_per_kwh=self.base_price * 1.5  # 50% premium
        )

        # Shoulder: 7am to 10pm weekends (medium price)
        self.add_tou_period(
            name="shoulder",
            hours=list(range(7, 22)),
            months=list(range(1, 13)),
            price_usd_per_kwh=self.base_price  # Base price
        )

    def load_nemosis_data(self,
                         region: str = "SA1",
                         start_date: str = "2024-01-01",
                         end_date: str = "2024-12-31",
                         use_synthetic: bool = True):
        """
        Load Australian NEM spot price data using NEMOSIS.

        NEMOSIS (National Electricity Market Open Source Information System)
        provides historical dispatch, trading, and pricing data from AEMO.

        Args:
            region: NEM region (NSW1, QLD1, SA1, TAS1, VIC1)
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            use_synthetic: If True, generate synthetic NEM-like prices (default)
                          If False, attempt to load real NEMOSIS data (requires nemosis package)

        Notes:
            - Real NEMOSIS data requires: pip install nemosis
            - Real data provides 5-minute dispatch intervals
            - Prices in AUD/MWh (converted to USD/kWh)
            - Includes price spikes, negative pricing, and volatility
        """
        if use_synthetic:
            # Generate synthetic NEM-like price profile
            self.spot_prices = self._generate_synthetic_nem_prices()
            self.model = PricingModel.REAL_TIME
        else:
            try:
                # Attempt to import nemosis
                from nemosis import dynamic_data_compiler

                # Fetch spot price data
                data = dynamic_data_compiler(
                    start_time=start_date,
                    end_time=end_date,
                    table_name='TRADINGPRICE',
                    raw_data_location='nemosis_cache',
                    select_columns=['REGIONID', 'SETTLEMENTDATE', 'RRP'],
                    filter_cols=['REGIONID'],
                    filter_values=[[region]]
                )

                # Convert to hourly USD/kWh
                # NEMOSIS provides 5-min intervals in AUD/MWh
                # Group by hour, convert currency
                aud_to_usd = 0.67  # Approximate conversion rate
                prices_aud_per_mwh = data['RRP'].values
                prices_usd_per_kwh = prices_aud_per_mwh * aud_to_usd / 1000.0

                # Resample to hourly (average 12 x 5-min intervals)
                hourly_prices = prices_usd_per_kwh.reshape(-1, 12).mean(axis=1)

                self.spot_prices = hourly_prices
                self.model = PricingModel.NEMOSIS

            except ImportError:
                print("WARNING: nemosis package not installed. Using synthetic NEM prices.")
                print("To use real data: pip install nemosis")
                self.spot_prices = self._generate_synthetic_nem_prices()
                self.model = PricingModel.REAL_TIME

            except Exception as e:
                print(f"WARNING: Failed to load NEMOSIS data: {e}")
                print("Using synthetic NEM prices instead.")
                self.spot_prices = self._generate_synthetic_nem_prices()
                self.model = PricingModel.REAL_TIME

    def _generate_synthetic_nem_prices(self, hours: int = 8760) -> np.ndarray:
        """
        Generate synthetic Australian NEM-like spot prices.

        Characteristics:
        - Base price: ~$80/MWh ($0.08/kWh)
        - Diurnal pattern: higher during 7am-10pm
        - Seasonal pattern: higher in summer (Dec-Feb)
        - Volatility: occasional price spikes to $300/MWh
        - Negative pricing: occasional negative prices during high renewables

        Args:
            hours: Number of hours to generate

        Returns:
            Synthetic spot prices (USD/kWh)
        """
        np.random.seed(42)  # Reproducible

        prices = np.zeros(hours)

        for i in range(hours):
            hour_of_day = i % 24
            day_of_year = i // 24

            # Base price
            base = 0.08  # $0.08/kWh = $80/MWh

            # Diurnal pattern
            if 7 <= hour_of_day <= 22:
                diurnal = 1.3  # 30% higher during day
            else:
                diurnal = 0.7  # 30% lower at night

            # Seasonal pattern (summer peak)
            month = int(day_of_year / 30.44) + 1
            if month in [12, 1, 2]:  # Summer (Australia)
                seasonal = 1.4
            elif month in [6, 7, 8]:  # Winter
                seasonal = 1.1
            else:
                seasonal = 1.0

            # Volatility and spikes
            if np.random.random() < 0.02:  # 2% chance of spike
                spike = np.random.uniform(2.0, 4.0)  # 2-4x base price
            else:
                spike = 1.0

            # Negative pricing (rare, during high renewables)
            if np.random.random() < 0.005:  # 0.5% chance
                prices[i] = np.random.uniform(-0.02, 0.0)  # Negative price
            else:
                # Normal pricing
                price = base * diurnal * seasonal * spike
                # Add noise
                noise = np.random.normal(1.0, 0.1)
                prices[i] = max(0.0, price * noise)

        return prices

    def get_price(self, hour: int, day_of_year: int = 1) -> float:
        """
        Get electricity price for a specific hour.

        Args:
            hour: Hour of day (0-23)
            day_of_year: Day of year (1-365)

        Returns:
            Electricity price ($/kWh)
        """
        if self.model == PricingModel.FLAT:
            return self.base_price

        elif self.model == PricingModel.TIME_OF_USE:
            # Determine month from day of year
            month = int((day_of_year - 1) / 30.44) + 1
            month = min(12, max(1, month))

            # Find matching TOU period
            for period in self.tou_periods:
                if hour in period.hours and month in period.months:
                    return period.price_usd_per_kwh

            # Default to base price if no match
            return self.base_price

        elif self.model in [PricingModel.REAL_TIME, PricingModel.NEMOSIS]:
            if self.spot_prices is not None:
                idx = (day_of_year - 1) * 24 + hour
                idx = min(len(self.spot_prices) - 1, max(0, idx))
                return self.spot_prices[idx]
            return self.base_price

        else:
            return self.base_price

    def get_annual_profile(self, hours_per_year: int = 8760) -> np.ndarray:
        """
        Get full annual hourly price profile.

        Args:
            hours_per_year: Number of hours to generate (default 8760)

        Returns:
            Array of hourly prices ($/kWh)
        """
        prices = np.zeros(hours_per_year)

        for i in range(hours_per_year):
            hour_of_day = i % 24
            day_of_year = i // 24 + 1
            prices[i] = self.get_price(hour_of_day, day_of_year)

        return prices

    def calculate_annual_cost(self, demand_profile_kw: np.ndarray) -> Dict:
        """
        Calculate annual electricity cost for a given demand profile.

        Args:
            demand_profile_kw: Hourly demand profile (kW)

        Returns:
            Dictionary with cost breakdown
        """
        hours = len(demand_profile_kw)
        prices = self.get_annual_profile(hours)

        # Calculate hourly costs
        hourly_energy_kwh = demand_profile_kw  # kW * 1 hour
        hourly_cost_usd = hourly_energy_kwh * prices

        # Aggregate costs
        total_cost_usd = np.sum(hourly_cost_usd)
        total_energy_kwh = np.sum(hourly_energy_kwh)
        average_price_usd_per_kwh = total_cost_usd / total_energy_kwh if total_energy_kwh > 0 else 0

        # Peak vs off-peak breakdown (if TOU)
        peak_cost = 0
        off_peak_cost = 0
        peak_energy = 0
        off_peak_energy = 0

        if self.model == PricingModel.TIME_OF_USE:
            for i in range(hours):
                hour_of_day = i % 24
                price = prices[i]

                if price > self.base_price * 1.2:  # Peak
                    peak_cost += hourly_cost_usd[i]
                    peak_energy += hourly_energy_kwh[i]
                else:  # Off-peak
                    off_peak_cost += hourly_cost_usd[i]
                    off_peak_energy += hourly_energy_kwh[i]

        return {
            'total_cost_usd': total_cost_usd,
            'total_energy_kwh': total_energy_kwh,
            'average_price_usd_per_kwh': average_price_usd_per_kwh,
            'peak_cost_usd': peak_cost,
            'off_peak_cost_usd': off_peak_cost,
            'peak_energy_kwh': peak_energy,
            'off_peak_energy_kwh': off_peak_energy,
            'peak_fraction': peak_energy / total_energy_kwh if total_energy_kwh > 0 else 0
        }

    def get_price_statistics(self) -> Dict:
        """
        Calculate statistics for the price profile.

        Returns:
            Price statistics (min, max, mean, std, percentiles)
        """
        if self.spot_prices is not None:
            prices = self.spot_prices
        else:
            prices = self.get_annual_profile()

        return {
            'min_price_usd_per_kwh': np.min(prices),
            'max_price_usd_per_kwh': np.max(prices),
            'mean_price_usd_per_kwh': np.mean(prices),
            'std_price_usd_per_kwh': np.std(prices),
            'p10_price_usd_per_kwh': np.percentile(prices, 10),
            'p50_price_usd_per_kwh': np.percentile(prices, 50),
            'p90_price_usd_per_kwh': np.percentile(prices, 90),
            'negative_price_hours': np.sum(prices < 0),
            'spike_hours': np.sum(prices > self.base_price * 3)
        }


class IndustrialDemandProfile:
    """
    Models electricity demand profiles for industrial facilities.

    Supports:
    - Continuous operation (24/7)
    - Shift-based operation (8h, 16h schedules)
    - Flexible operation (responsive to price signals)
    """

    def __init__(self,
                 base_load_kw: float = 0,
                 operating_hours_per_year: int = 8760):
        """
        Initialize demand profile.

        Args:
            base_load_kw: Continuous base load (kW)
            operating_hours_per_year: Annual operating hours
        """
        self.base_load_kw = base_load_kw
        self.operating_hours = operating_hours_per_year
        self.profile_kw: Optional[np.ndarray] = None

    def create_continuous_profile(self, load_kw: float, hours: int = 8760) -> np.ndarray:
        """
        Create continuous 24/7 operation profile.

        Args:
            load_kw: Constant load (kW)
            hours: Number of hours

        Returns:
            Hourly demand profile (kW)
        """
        self.profile_kw = np.full(hours, load_kw)
        return self.profile_kw

    def create_shift_profile(self,
                            load_kw: float,
                            shifts_per_day: int = 3,
                            hours_per_shift: int = 8,
                            days_per_week: int = 7,
                            hours: int = 8760) -> np.ndarray:
        """
        Create shift-based operation profile.

        Args:
            load_kw: Load during operating shifts (kW)
            shifts_per_day: Number of shifts per day
            hours_per_shift: Hours per shift
            days_per_week: Days per week (5 or 7)
            hours: Total hours to generate

        Returns:
            Hourly demand profile (kW)
        """
        profile = np.zeros(hours)

        for i in range(hours):
            day_of_week = (i // 24) % 7
            hour_of_day = i % 24

            # Check if operating day
            if day_of_week < days_per_week:
                # Check if within shift hours
                operating_hours_per_day = shifts_per_day * hours_per_shift
                if hour_of_day < operating_hours_per_day:
                    profile[i] = load_kw

        self.profile_kw = profile
        return profile

    def create_flexible_profile(self,
                               load_kw: float,
                               pricing: ElectricityPricing,
                               price_threshold_usd_per_kwh: float,
                               hours: int = 8760) -> np.ndarray:
        """
        Create price-responsive flexible operation profile.

        Operates only when electricity price is below threshold.

        Args:
            load_kw: Load during operation (kW)
            pricing: ElectricityPricing object
            price_threshold_usd_per_kwh: Maximum acceptable price
            hours: Total hours to generate

        Returns:
            Hourly demand profile (kW)
        """
        profile = np.zeros(hours)
        prices = pricing.get_annual_profile(hours)

        for i in range(hours):
            if prices[i] <= price_threshold_usd_per_kwh:
                profile[i] = load_kw

        self.profile_kw = profile
        return profile

    def get_profile(self) -> np.ndarray:
        """Get the demand profile."""
        if self.profile_kw is None:
            raise ValueError("No profile created yet. Call create_*_profile() first.")
        return self.profile_kw

    def calculate_utilization(self) -> float:
        """Calculate capacity utilization factor."""
        if self.profile_kw is None:
            return 0.0
        return np.mean(self.profile_kw > 0)


class GridIntegration:
    """
    Integrated grid modeling for Hazer facility.

    Combines pricing, demand profiles, and TES battery dispatch optimization.
    """

    def __init__(self,
                 pricing: ElectricityPricing,
                 tes_capacity_mwh: float = 0,
                 tes_power_mw: float = 0):
        """
        Initialize grid integration model.

        Args:
            pricing: ElectricityPricing object
            tes_capacity_mwh: TES battery energy capacity (MWh)
            tes_power_mw: TES battery power rating (MW)
        """
        self.pricing = pricing
        self.tes_capacity_mwh = tes_capacity_mwh
        self.tes_power_mw = tes_power_mw

        # Demand profiles for different loads
        self.eaf_profile: Optional[np.ndarray] = None
        self.dri_profile: Optional[np.ndarray] = None
        self.auxiliary_profile: Optional[np.ndarray] = None

        # TES dispatch schedule
        self.tes_charge_schedule: Optional[np.ndarray] = None
        self.tes_discharge_schedule: Optional[np.ndarray] = None

    def optimize_tes_dispatch(self,
                             hours: int = 8760,
                             charge_efficiency: float = 0.775,
                             discharge_efficiency: float = 0.90) -> Dict:
        """
        Optimize TES battery charge/discharge schedule for price arbitrage.

        Simple heuristic:
        - Charge during lowest price hours (bottom 30%)
        - Discharge during highest price hours (top 30%)
        - Respect power and energy constraints

        Args:
            hours: Number of hours to optimize
            charge_efficiency: TES charging efficiency
            discharge_efficiency: TES discharging efficiency

        Returns:
            Optimization results with charge/discharge schedules
        """
        # Get price profile
        prices = self.pricing.get_annual_profile(hours)

        # Initialize schedules
        charge_mw = np.zeros(hours)
        discharge_mw = np.zeros(hours)
        soc_mwh = np.zeros(hours)  # State of charge

        # Find price thresholds
        price_low = np.percentile(prices, 30)  # Bottom 30%
        price_high = np.percentile(prices, 70)  # Top 30%

        # Simple dispatch heuristic
        current_soc = self.tes_capacity_mwh * 0.5  # Start at 50% SOC

        for i in range(hours):
            price = prices[i]

            # Charge during low-price hours
            if price <= price_low and current_soc < self.tes_capacity_mwh:
                charge_power = min(self.tes_power_mw,
                                  (self.tes_capacity_mwh - current_soc) / charge_efficiency)
                charge_mw[i] = charge_power
                current_soc += charge_power * charge_efficiency

            # Discharge during high-price hours
            elif price >= price_high and current_soc > 0:
                discharge_power = min(self.tes_power_mw,
                                     current_soc * discharge_efficiency)
                discharge_mw[i] = discharge_power
                current_soc -= discharge_power / discharge_efficiency

            # Record SOC
            soc_mwh[i] = current_soc

        # Calculate economics
        charge_cost = np.sum(charge_mw * prices)
        discharge_revenue = np.sum(discharge_mw * prices)
        net_revenue = discharge_revenue - charge_cost

        # Round-trip efficiency
        total_charged = np.sum(charge_mw)
        total_discharged = np.sum(discharge_mw)
        actual_efficiency = total_discharged / total_charged if total_charged > 0 else 0

        # Store schedules
        self.tes_charge_schedule = charge_mw
        self.tes_discharge_schedule = discharge_mw

        return {
            'charge_schedule_mw': charge_mw,
            'discharge_schedule_mw': discharge_mw,
            'soc_schedule_mwh': soc_mwh,
            'charge_cost_usd': charge_cost,
            'discharge_revenue_usd': discharge_revenue,
            'net_arbitrage_revenue_usd': net_revenue,
            'total_energy_charged_mwh': total_charged,
            'total_energy_discharged_mwh': total_discharged,
            'actual_roundtrip_efficiency': actual_efficiency,
            'capacity_utilization': total_charged / (self.tes_capacity_mwh * 365) if self.tes_capacity_mwh > 0 else 0
        }

    def calculate_total_grid_interaction(self,
                                        eaf_profile_kw: np.ndarray,
                                        dri_profile_kw: np.ndarray,
                                        auxiliary_profile_kw: np.ndarray) -> Dict:
        """
        Calculate total facility grid interaction including TES dispatch.

        Args:
            eaf_profile_kw: EAF demand profile (kW)
            dri_profile_kw: DRI reactor demand profile (kW)
            auxiliary_profile_kw: Auxiliary loads profile (kW)

        Returns:
            Grid interaction summary with costs and revenues
        """
        hours = len(eaf_profile_kw)

        # Total facility demand
        total_demand_kw = eaf_profile_kw + dri_profile_kw + auxiliary_profile_kw

        # Add TES charging load, subtract TES discharging supply
        if self.tes_charge_schedule is not None and self.tes_discharge_schedule is not None:
            tes_charge_kw = self.tes_charge_schedule * 1000  # MW to kW
            tes_discharge_kw = self.tes_discharge_schedule * 1000  # MW to kW
            net_grid_demand_kw = total_demand_kw + tes_charge_kw - tes_discharge_kw
        else:
            net_grid_demand_kw = total_demand_kw

        # Calculate costs
        facility_cost = self.pricing.calculate_annual_cost(total_demand_kw)
        net_cost = self.pricing.calculate_annual_cost(net_grid_demand_kw)

        # TES benefit
        tes_benefit = facility_cost['total_cost_usd'] - net_cost['total_cost_usd']

        return {
            'facility_demand_kwh': np.sum(total_demand_kw),
            'facility_cost_usd': facility_cost['total_cost_usd'],
            'net_grid_demand_kwh': np.sum(net_grid_demand_kw),
            'net_grid_cost_usd': net_cost['total_cost_usd'],
            'tes_arbitrage_benefit_usd': tes_benefit,
            'average_facility_price_usd_per_kwh': facility_cost['average_price_usd_per_kwh'],
            'average_net_price_usd_per_kwh': net_cost['average_price_usd_per_kwh'],
            'demand_profile_kw': total_demand_kw,
            'net_grid_profile_kw': net_grid_demand_kw
        }


# ============================================================================
# NEMOSIS Integration Notes
# ============================================================================
# NEMOSIS (National Electricity Market Open Source Information System)
# Provides access to AEMO's historical dispatch, pricing, and trading data.
#
# Installation:
#     pip install nemosis
#
# Usage Example:
#     from nemosis import dynamic_data_compiler
#
#     # Fetch SA1 spot prices for 2024
#     data = dynamic_data_compiler(
#         start_time='2024-01-01 00:00:00',
#         end_time='2024-12-31 23:59:59',
#         table_name='TRADINGPRICE',
#         raw_data_location='nemosis_cache',
#         select_columns=['REGIONID', 'SETTLEMENTDATE', 'RRP'],
#         filter_cols=['REGIONID'],
#         filter_values=[['SA1']]
#     )
#
# NEM Regions:
#     - NSW1: New South Wales
#     - QLD1: Queensland
#     - SA1: South Australia (Hazer location)
#     - TAS1: Tasmania
#     - VIC1: Victoria
#
# Data Available:
#     - 5-minute dispatch intervals
#     - Spot prices (RRP: Regional Reference Price)
#     - Demand data
#     - Generator dispatch
#     - Interconnector flows
#     - FCAS prices
#     - Network constraints
#
# Price Characteristics (SA1):
#     - Average: $80-120/MWh ($0.08-0.12/kWh)
#     - Volatility: High, with frequent spikes
#     - Price cap: $16,600/MWh ($16.60/kWh)
#     - Floor price: -$1,000/MWh (-$1.00/kWh)
#     - High renewables penetration (wind, solar)
#     - Occasional negative pricing during oversupply
#     - Summer peaks during heatwaves
#
# For Real Implementation:
#     1. Install nemosis package
#     2. Set use_synthetic=False in load_nemosis_data()
#     3. Specify date range and region
#     4. Cache data locally for repeated analysis
#     5. Convert AUD/MWh to USD/kWh
#     6. Handle 5-min intervals (resample to hourly if needed)
#
# Current Implementation:
#     - Uses synthetic NEM-like prices by default
#     - Captures key characteristics: diurnal, seasonal, spikes, negative pricing
#     - No external dependencies required
#     - Switch to real data when nemosis is available
