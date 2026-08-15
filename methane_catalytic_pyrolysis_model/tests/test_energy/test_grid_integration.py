"""
Test suite for grid integration module.

Tests electricity pricing models, demand profiles, and TES dispatch optimization.

Author: Hazer Technoeconomic Model
Date: 2025-01-07
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from energy.grid_integration import (
    ElectricityPricing,
    PricingModel,
    IndustrialDemandProfile,
    GridIntegration
)


class TestElectricityPricing:
    """Test electricity pricing models"""

    def test_flat_pricing(self):
        """Test flat rate pricing"""
        pricing = ElectricityPricing(
            model=PricingModel.FLAT,
            base_price_usd_per_kwh=0.10
        )

        # All hours should have same price
        assert pricing.get_price(0, 1) == 0.10
        assert pricing.get_price(12, 1) == 0.10
        assert pricing.get_price(23, 365) == 0.10

        # Annual profile should be constant
        profile = pricing.get_annual_profile(24)
        assert np.all(profile == 0.10)
        assert len(profile) == 24

    def test_time_of_use_pricing(self):
        """Test time-of-use pricing with peak/off-peak"""
        pricing = ElectricityPricing(
            model=PricingModel.TIME_OF_USE,
            base_price_usd_per_kwh=0.10
        )
        pricing.set_default_tou_structure()

        # Off-peak (10pm-7am): 40% discount
        assert pricing.get_price(0, 1) == pytest.approx(0.06)  # Midnight
        assert pricing.get_price(6, 1) == pytest.approx(0.06)  # 6am

        # Peak (7am-10pm): 50% premium
        assert pricing.get_price(12, 1) == pytest.approx(0.15)  # Noon
        assert pricing.get_price(18, 1) == pytest.approx(0.15)  # 6pm

        # Off-peak night
        assert pricing.get_price(22, 1) == pytest.approx(0.06)  # 10pm

    def test_add_custom_tou_period(self):
        """Test adding custom TOU periods"""
        pricing = ElectricityPricing(model=PricingModel.TIME_OF_USE)

        # Add super off-peak period
        pricing.add_tou_period(
            name="super_off_peak",
            hours=[2, 3, 4],
            months=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
            price_usd_per_kwh=0.04
        )

        assert pricing.get_price(3, 1) == 0.04

    def test_annual_profile_length(self):
        """Test annual profile generation"""
        pricing = ElectricityPricing(model=PricingModel.FLAT, base_price_usd_per_kwh=0.10)

        profile_8760 = pricing.get_annual_profile(8760)
        assert len(profile_8760) == 8760

        profile_24 = pricing.get_annual_profile(24)
        assert len(profile_24) == 24

    def test_calculate_annual_cost_flat(self):
        """Test annual cost calculation with flat pricing"""
        pricing = ElectricityPricing(
            model=PricingModel.FLAT,
            base_price_usd_per_kwh=0.10
        )

        # Constant 1000 kW load for 100 hours
        demand = np.full(100, 1000.0)

        result = pricing.calculate_annual_cost(demand)

        assert result['total_energy_kwh'] == 100_000  # 1000 kW * 100 hours
        assert result['total_cost_usd'] == 10_000  # 100,000 kWh * $0.10/kWh
        assert result['average_price_usd_per_kwh'] == 0.10

    def test_calculate_annual_cost_tou(self):
        """Test annual cost calculation with TOU pricing"""
        pricing = ElectricityPricing(
            model=PricingModel.TIME_OF_USE,
            base_price_usd_per_kwh=0.10
        )
        pricing.set_default_tou_structure()

        # 24-hour constant load
        demand = np.full(24, 1000.0)

        result = pricing.calculate_annual_cost(demand)

        # Should have both peak and off-peak costs
        assert result['total_cost_usd'] > 0
        assert result['peak_cost_usd'] > 0
        assert result['off_peak_cost_usd'] > 0
        assert result['total_cost_usd'] == pytest.approx(result['peak_cost_usd'] + result['off_peak_cost_usd'])

    def test_synthetic_nem_prices(self):
        """Test synthetic NEM price generation"""
        pricing = ElectricityPricing()
        pricing.load_nemosis_data(use_synthetic=True)

        # Should generate 8760 hourly prices
        assert pricing.spot_prices is not None
        assert len(pricing.spot_prices) == 8760

        # Should have some price variation
        assert np.std(pricing.spot_prices) > 0

        # Check for price spikes (should have some high prices)
        assert np.max(pricing.spot_prices) > 0.15  # Some spikes above $0.15/kWh

        # Check for negative pricing (should have some)
        assert np.min(pricing.spot_prices) < 0

    def test_price_statistics(self):
        """Test price statistics calculation"""
        pricing = ElectricityPricing()
        pricing.load_nemosis_data(use_synthetic=True)

        stats = pricing.get_price_statistics()

        assert 'min_price_usd_per_kwh' in stats
        assert 'max_price_usd_per_kwh' in stats
        assert 'mean_price_usd_per_kwh' in stats
        assert 'std_price_usd_per_kwh' in stats
        assert 'p50_price_usd_per_kwh' in stats
        assert 'negative_price_hours' in stats
        assert 'spike_hours' in stats

        # Statistics should be reasonable
        assert stats['max_price_usd_per_kwh'] > stats['mean_price_usd_per_kwh']
        assert stats['mean_price_usd_per_kwh'] > stats['min_price_usd_per_kwh']


class TestIndustrialDemandProfile:
    """Test industrial demand profile generation"""

    def test_continuous_profile(self):
        """Test 24/7 continuous operation"""
        demand = IndustrialDemandProfile()
        profile = demand.create_continuous_profile(load_kw=5000, hours=24)

        assert len(profile) == 24
        assert np.all(profile == 5000)
        assert demand.calculate_utilization() == 1.0

    def test_shift_profile_three_shifts(self):
        """Test 3-shift operation (24/7)"""
        demand = IndustrialDemandProfile()
        profile = demand.create_shift_profile(
            load_kw=5000,
            shifts_per_day=3,
            hours_per_shift=8,
            days_per_week=7,
            hours=168  # 1 week
        )

        assert len(profile) == 168
        # 3 shifts * 8 hours = 24 hours/day operation
        assert np.sum(profile > 0) == 168  # All hours operating

    def test_shift_profile_one_shift(self):
        """Test single shift operation (8h/day)"""
        demand = IndustrialDemandProfile()
        profile = demand.create_shift_profile(
            load_kw=5000,
            shifts_per_day=1,
            hours_per_shift=8,
            days_per_week=5,  # Weekdays only
            hours=168  # 1 week
        )

        # Should operate 8 hours/day * 5 days = 40 hours
        assert np.sum(profile > 0) == 40
        assert demand.calculate_utilization() == pytest.approx(40 / 168, rel=0.01)

    def test_flexible_profile(self):
        """Test price-responsive flexible operation"""
        pricing = ElectricityPricing(
            model=PricingModel.TIME_OF_USE,
            base_price_usd_per_kwh=0.10
        )
        pricing.set_default_tou_structure()

        demand = IndustrialDemandProfile()
        profile = demand.create_flexible_profile(
            load_kw=5000,
            pricing=pricing,
            price_threshold_usd_per_kwh=0.08,  # Only operate when price < $0.08/kWh
            hours=24
        )

        # Should only operate during off-peak hours (price = $0.06/kWh)
        off_peak_hours = list(range(0, 7)) + list(range(22, 24))
        for i in range(24):
            if i in off_peak_hours:
                assert profile[i] == 5000
            else:
                assert profile[i] == 0

    def test_get_profile_before_creation(self):
        """Test getting profile before creating one raises error"""
        demand = IndustrialDemandProfile()
        with pytest.raises(ValueError):
            demand.get_profile()


class TestGridIntegration:
    """Test integrated grid modeling"""

    def test_initialization(self):
        """Test GridIntegration initialization"""
        pricing = ElectricityPricing(model=PricingModel.FLAT)

        grid = GridIntegration(
            pricing=pricing,
            tes_capacity_mwh=100,
            tes_power_mw=10
        )

        assert grid.tes_capacity_mwh == 100
        assert grid.tes_power_mw == 10
        assert grid.tes_charge_schedule is None
        assert grid.tes_discharge_schedule is None

    def test_tes_dispatch_optimization(self):
        """Test TES battery dispatch optimization"""
        # Create time-of-use pricing
        pricing = ElectricityPricing(
            model=PricingModel.TIME_OF_USE,
            base_price_usd_per_kwh=0.10
        )
        pricing.set_default_tou_structure()

        # Small TES battery
        grid = GridIntegration(
            pricing=pricing,
            tes_capacity_mwh=10,
            tes_power_mw=2
        )

        # Optimize for 1 week
        result = grid.optimize_tes_dispatch(hours=168)

        # Check schedules were created
        assert result['charge_schedule_mw'] is not None
        assert result['discharge_schedule_mw'] is not None
        assert result['soc_schedule_mwh'] is not None

        # Check economics
        assert 'charge_cost_usd' in result
        assert 'discharge_revenue_usd' in result
        assert 'net_arbitrage_revenue_usd' in result

        # Arbitrage should be profitable (buy low, sell high)
        assert result['net_arbitrage_revenue_usd'] > 0

        # Check efficiency
        assert 0 < result['actual_roundtrip_efficiency'] <= 1.0

        # SOC should stay within bounds
        assert np.all(result['soc_schedule_mwh'] >= 0)
        assert np.all(result['soc_schedule_mwh'] <= grid.tes_capacity_mwh)

    def test_tes_dispatch_with_spot_prices(self):
        """Test TES dispatch with spot pricing (NEMOSIS-like)"""
        pricing = ElectricityPricing()
        pricing.load_nemosis_data(use_synthetic=True)

        grid = GridIntegration(
            pricing=pricing,
            tes_capacity_mwh=50,
            tes_power_mw=10
        )

        result = grid.optimize_tes_dispatch(hours=8760)

        # Should generate positive arbitrage revenue
        assert result['net_arbitrage_revenue_usd'] > 0

        # Should use significant capacity
        assert result['capacity_utilization'] > 0.1

        # Should charge and discharge
        assert result['total_energy_charged_mwh'] > 0
        assert result['total_energy_discharged_mwh'] > 0

    def test_total_grid_interaction(self):
        """Test total facility grid interaction calculation"""
        pricing = ElectricityPricing(
            model=PricingModel.FLAT,
            base_price_usd_per_kwh=0.10
        )

        grid = GridIntegration(
            pricing=pricing,
            tes_capacity_mwh=10,
            tes_power_mw=2
        )

        # Create demand profiles (24 hours)
        eaf_profile = np.full(24, 5000.0)  # 5 MW EAF
        dri_profile = np.full(24, 3000.0)  # 3 MW DRI
        aux_profile = np.full(24, 1000.0)  # 1 MW auxiliary

        # No TES dispatch
        result = grid.calculate_total_grid_interaction(
            eaf_profile_kw=eaf_profile,
            dri_profile_kw=dri_profile,
            auxiliary_profile_kw=aux_profile
        )

        # Check totals
        expected_demand = 9000 * 24  # 9 MW * 24 hours = 216 MWh
        assert result['facility_demand_kwh'] == expected_demand
        assert result['net_grid_demand_kwh'] == expected_demand  # No TES
        assert result['tes_arbitrage_benefit_usd'] == 0  # No TES dispatch

        # Check costs
        expected_cost = 216_000 * 0.10  # 216 MWh * $0.10/kWh
        assert result['facility_cost_usd'] == pytest.approx(expected_cost, rel=0.01)

    def test_grid_interaction_with_tes(self):
        """Test grid interaction with TES dispatch"""
        pricing = ElectricityPricing(
            model=PricingModel.TIME_OF_USE,
            base_price_usd_per_kwh=0.10
        )
        pricing.set_default_tou_structure()

        grid = GridIntegration(
            pricing=pricing,
            tes_capacity_mwh=10,
            tes_power_mw=2
        )

        # Optimize TES dispatch first
        grid.optimize_tes_dispatch(hours=24)

        # Create demand profiles
        eaf_profile = np.full(24, 5000.0)
        dri_profile = np.full(24, 3000.0)
        aux_profile = np.full(24, 1000.0)

        result = grid.calculate_total_grid_interaction(
            eaf_profile_kw=eaf_profile,
            dri_profile_kw=dri_profile,
            auxiliary_profile_kw=aux_profile
        )

        # TES should provide some benefit
        assert result['tes_arbitrage_benefit_usd'] > 0

        # Net cost should be less than facility cost
        assert result['net_grid_cost_usd'] < result['facility_cost_usd']


class TestIntegrationScenarios:
    """Test realistic integration scenarios"""

    def test_steel_facility_with_tes(self):
        """Test integrated steel facility with TES battery"""
        # Time-of-use pricing
        pricing = ElectricityPricing(
            model=PricingModel.TIME_OF_USE,
            base_price_usd_per_kwh=0.08
        )
        pricing.set_default_tou_structure()

        # Large TES battery (from 34,000 tonnes graphite)
        grid = GridIntegration(
            pricing=pricing,
            tes_capacity_mwh=34_000,
            tes_power_mw=1000
        )

        # Optimize annual dispatch
        dispatch = grid.optimize_tes_dispatch(hours=8760)

        # Should generate positive arbitrage revenue (note: simple heuristic, not LP optimization)
        # With TOU pricing, spread is only 0.06->0.15, so margins are modest
        assert dispatch['net_arbitrage_revenue_usd'] > 0  # Positive arbitrage

        # Should utilize some capacity
        assert dispatch['capacity_utilization'] > 0

        # Check efficiency
        assert dispatch['actual_roundtrip_efficiency'] > 0.5

    def test_continuous_dri_flexible_eaf(self):
        """Test DRI continuous + EAF flexible operation"""
        pricing = ElectricityPricing(
            model=PricingModel.TIME_OF_USE,
            base_price_usd_per_kwh=0.10
        )
        pricing.set_default_tou_structure()

        # DRI: Continuous 24/7 (cannot stop)
        dri_demand = IndustrialDemandProfile()
        dri_profile = dri_demand.create_continuous_profile(load_kw=3000, hours=168)

        # EAF: Flexible, only during low prices
        eaf_demand = IndustrialDemandProfile()
        eaf_profile = eaf_demand.create_flexible_profile(
            load_kw=5000,
            pricing=pricing,
            price_threshold_usd_per_kwh=0.08,
            hours=168
        )

        # Auxiliary: Continuous
        aux_profile = np.full(168, 1000.0)

        grid = GridIntegration(pricing=pricing, tes_capacity_mwh=0, tes_power_mw=0)

        result = grid.calculate_total_grid_interaction(
            eaf_profile_kw=eaf_profile,
            dri_profile_kw=dri_profile,
            auxiliary_profile_kw=aux_profile
        )

        # DRI should operate all hours
        assert np.sum(dri_profile > 0) == 168

        # EAF should operate less (only during low prices)
        assert np.sum(eaf_profile > 0) < 168

        # Should have lower average price due to flexible EAF
        assert result['average_facility_price_usd_per_kwh'] < 0.10


def test_end_to_end_grid_integration():
    """End-to-end test of grid integration workflow"""
    # 1. Set up pricing
    pricing = ElectricityPricing(model=PricingModel.TIME_OF_USE, base_price_usd_per_kwh=0.10)
    pricing.set_default_tou_structure()

    # 2. Create demand profiles
    eaf = IndustrialDemandProfile()
    eaf_profile = eaf.create_shift_profile(load_kw=5000, shifts_per_day=3, hours_per_shift=8, hours=8760)

    dri = IndustrialDemandProfile()
    dri_profile = dri.create_continuous_profile(load_kw=3000, hours=8760)

    aux_profile = np.full(8760, 1000.0)

    # 3. Create grid integration with TES
    grid = GridIntegration(pricing=pricing, tes_capacity_mwh=100, tes_power_mw=20)

    # 4. Optimize TES dispatch
    dispatch = grid.optimize_tes_dispatch(hours=8760)
    assert dispatch['net_arbitrage_revenue_usd'] > 0

    # 5. Calculate total grid interaction
    result = grid.calculate_total_grid_interaction(
        eaf_profile_kw=eaf_profile,
        dri_profile_kw=dri_profile,
        auxiliary_profile_kw=aux_profile
    )

    # Verify results
    assert result['facility_demand_kwh'] > 0
    assert result['facility_cost_usd'] > 0
    assert result['tes_arbitrage_benefit_usd'] > 0
    assert result['net_grid_cost_usd'] < result['facility_cost_usd']
