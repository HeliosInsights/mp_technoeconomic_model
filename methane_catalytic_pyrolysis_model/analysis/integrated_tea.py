"""
Integrated Techno-Economic Analysis (TEA) for Hazer + DRI + EAF + TES System

Generates 10 charts covering:
1.  System overview (mass flow)
2.  LCOP steel vs BF-BOF baseline
3.  Graphite allocation pie + revenue bar
4.  Thermal efficiency breakdown
5.  Renewable dispatch (168-hour window)
6.  LCOP steel vs renewable fraction (SA/NSW)
7.  Graphite revenue sensitivity ($0-$1500/t)
8.  Annual energy balance
9.  CAPEX waterfall
10. Scale comparison (100k vs 500k t steel/yr)
"""

import sys
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)
from methane_catalytic_pyrolysis_model.energy.renewable_btm import RenewableBTMSystem, RenewableBTMConfig

# ── Global chart style ────────────────────────────────────────────────────────
plt.rcParams.update({
    'font.family': 'sans-serif',
    'axes.spines.top': False,
    'axes.spines.right': False,
    'figure.dpi': 130,
    'font.size': 10,
    'axes.titlesize': 12,
    'axes.labelsize': 10,
})

OUTDIR = Path(__file__).parent / 'outputs' / 'integrated'
OUTDIR.mkdir(parents=True, exist_ok=True)

# Colour palette
C_BLUE = '#2B6CB0'
C_GREEN = '#276749'
C_ORANGE = '#C05621'
C_PURPLE = '#553C9A'
C_TEAL = '#2C7A7B'
C_RED = '#C53030'
C_GREY = '#718096'
C_YELLOW = '#D69E2E'

GRAPHITE_SCENARIOS = {
    'Commodity\n($300/t)': {
        'graphite_price_tes_usd_per_t': 300,
        'graphite_price_eaf_usd_per_t': 300,
        'graphite_price_battery_usd_per_t': 300,
        'graphite_price_commodity_usd_per_t': 300,
    },
    'Mixed\n($600/t)': {
        'graphite_price_tes_usd_per_t': 400,
        'graphite_price_eaf_usd_per_t': 500,
        'graphite_price_battery_usd_per_t': 1500,
        'graphite_price_commodity_usd_per_t': 300,
    },
    'Battery\nPremium ($1000/t)': {
        'graphite_price_tes_usd_per_t': 400,
        'graphite_price_eaf_usd_per_t': 500,
        'graphite_price_battery_usd_per_t': 3000,
        'graphite_price_commodity_usd_per_t': 400,
    },
}

RENEWABLE_FRACTIONS = [0.50, 0.80, 1.00]
SCALES = [100_000, 500_000]


def run_scenario(
    steel_tpy: float = 100_000,
    renewable_fraction: float = 0.80,
    graphite_overrides: dict = None,
) -> dict:
    """Run one integrated system scenario."""
    kwargs = dict(
        steel_tpy=steel_tpy,
        renewable_fraction=renewable_fraction,
    )
    if graphite_overrides:
        kwargs.update(graphite_overrides)
    cfg = IntegratedSystemConfig(**kwargs)
    controller = IntegratedSystemController(cfg)
    return controller.run()


# ─────────────────────────────────────────────────────────────────────────────
# BASE CASE
# ─────────────────────────────────────────────────────────────────────────────
print("Running base case scenario...")
base = run_scenario()


# ─────────────────────────────────────────────────────────────────────────────
# Chart 1: System overview (mass flow bar/arrow diagram)
# ─────────────────────────────────────────────────────────────────────────────
def chart_01_system_overview(result: dict):
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6)
    ax.axis('off')
    ax.set_title('Integrated Hazer-DRI-EAF System: Annual Mass Flows', pad=15, fontweight='bold')

    mf = result['mass_flows']
    ga = result['graphite_allocation']

    # Boxes and arrows representing mass flow chain
    boxes = [
        (0.3, 2.5, 1.4, 1.0, 'Natural Gas\nFeed\n{:.0f} kt/yr'.format(mf['ch4_feed_tpy'] / 1000), C_ORANGE),
        (2.2, 2.5, 1.4, 1.0, 'Hazer\nReactor\n(CH₄→C+2H₂)', C_BLUE),
        (4.1, 3.8, 1.4, 0.8, 'Graphite\n{:.0f} kt/yr'.format(mf['graphite_total_tpy'] / 1000), C_GREEN),
        (4.1, 1.7, 1.4, 0.8, 'H₂\n{:.0f} kt/yr'.format(mf['h2_for_dri_tpy'] / 1000), C_TEAL),
        (0.3, 4.5, 1.4, 0.8, 'Iron Ore\n{:.0f} kt/yr'.format(mf['iron_ore_tpy'] / 1000), C_GREY),
        (6.0, 2.5, 1.4, 1.0, 'DRI\nReactor\n{:.0f} kt/yr DRI'.format(mf['dri_tpy'] / 1000), C_PURPLE),
        (8.0, 2.5, 1.4, 1.0, 'EAF\n(Steelmaking)\n{:.0f} kt/yr'.format(mf['steel_tpy'] / 1000), C_RED),
        (10.0, 2.5, 1.6, 1.0, 'Green\nSteel\n{:.0f} kt/yr'.format(mf['steel_tpy'] / 1000), C_GREEN),
    ]

    for x, y, w, h, label, color in boxes:
        rect = mpatches.FancyBboxPatch(
            (x, y - h / 2), w, h,
            boxstyle='round,pad=0.05',
            facecolor=color, edgecolor='white', alpha=0.85, linewidth=1.5
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y, label, ha='center', va='center',
                fontsize=7.5, color='white', fontweight='bold')

    # Arrows
    arrow_kw = dict(arrowstyle='->', color='#4A5568', lw=1.5)
    arrows = [
        (1.7, 3.0, 2.2, 3.0),      # NG → Hazer
        (3.6, 3.2, 4.1, 4.2),      # Hazer → Graphite
        (3.6, 2.8, 4.1, 2.1),      # Hazer → H2
        (5.5, 2.1, 6.0, 2.8),      # H2 → DRI
        (1.7, 4.9, 5.9, 3.1),      # Ore → DRI
        (7.4, 3.0, 8.0, 3.0),      # DRI → EAF
        (9.4, 3.0, 10.0, 3.0),     # EAF → Steel
    ]
    for x1, y1, x2, y2 in arrows:
        ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=arrow_kw)

    # Graphite allocation breakdown
    alloc_labels = [
        f"TES: {ga['tes_tpy'] / 1000:.1f} kt ({cfg_frac(ga['tes_tpy'], ga['total_tpy'])})",
        f"EAF carbon: {ga['eaf_carbon_tpy'] / 1000:.1f} kt ({cfg_frac(ga['eaf_carbon_tpy'], ga['total_tpy'])})",
        f"Battery: {ga['battery_tpy'] / 1000:.1f} kt ({cfg_frac(ga['battery_tpy'], ga['total_tpy'])})",
        f"Commodity: {ga['commodity_tpy'] / 1000:.1f} kt ({cfg_frac(ga['commodity_tpy'], ga['total_tpy'])})",
    ]
    ax.text(4.82, 4.8, '\n'.join(alloc_labels), fontsize=7, va='top',
            bbox=dict(boxstyle='round', facecolor='#EDF2F7', alpha=0.8, edgecolor='#CBD5E0'))

    plt.tight_layout()
    path = OUTDIR / '01_system_overview.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


def cfg_frac(part, total):
    if total > 0:
        return f"{part / total * 100:.0f}%"
    return "0%"


# ─────────────────────────────────────────────────────────────────────────────
# Chart 2: LCOP steel vs BF-BOF baseline
# ─────────────────────────────────────────────────────────────────────────────
def chart_02_lcop_steel(base_result: dict):
    fig, ax = plt.subplots(figsize=(9, 5))

    scenarios = list(GRAPHITE_SCENARIOS.keys())
    lcop_vals = []
    for label, overrides in GRAPHITE_SCENARIOS.items():
        r = run_scenario(graphite_overrides=overrides)
        lcop_vals.append(r['economics']['LCOP_steel_usd_per_t'])

    x = np.arange(len(scenarios))
    bars = ax.bar(x, lcop_vals, color=[C_BLUE, C_GREEN, C_PURPLE], width=0.5, alpha=0.85)

    bfbof = 450.0
    ax.axhline(bfbof, color=C_RED, linestyle='--', lw=2, label=f'BF-BOF baseline ${bfbof:.0f}/t')

    for bar, val in zip(bars, lcop_vals):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 5, f'${val:,.0f}',
                ha='center', va='bottom', fontsize=9, fontweight='bold')

    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, fontsize=9)
    ax.set_ylabel('LCOP Steel (USD/tonne)')
    ax.set_title('Green Steel LCOP vs BF-BOF Baseline by Graphite Market Scenario\n(100kt steel/yr, 80% renewables)', fontweight='bold')
    ax.legend(fontsize=9)
    ax.set_ylim(0, max(lcop_vals) * 1.25)

    plt.tight_layout()
    path = OUTDIR / '02_lcop_steel.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 3: Graphite allocation pie + revenue by market
# ─────────────────────────────────────────────────────────────────────────────
def chart_03_graphite_allocation(result: dict):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 5))
    fig.suptitle('Graphite Allocation and Revenue by Market', fontsize=12, fontweight='bold')

    ga = result['graphite_allocation']
    gr = result['graphite_revenue']

    labels = ['TES Medium', 'EAF Carbon\nInjection', 'Battery Anode', 'Commodity']
    sizes = [ga['tes_tpy'], ga['eaf_carbon_tpy'], ga['battery_tpy'], ga['commodity_tpy']]
    colors = [C_BLUE, C_ORANGE, C_GREEN, C_GREY]
    explode = [0.03] * 4

    wedges, texts, autotexts = ax1.pie(
        sizes, labels=labels, colors=colors, explode=explode,
        autopct=lambda p: f'{p:.1f}%\n({p * ga["total_tpy"] / 100 / 1000:.1f}kt)',
        pctdistance=0.75, startangle=90,
        textprops={'fontsize': 8}
    )
    for at in autotexts:
        at.set_fontsize(7.5)
    ax1.set_title(f'Mass Allocation\n(Total: {ga["total_tpy"]/1000:.0f} kt/yr)', fontsize=10)

    # Revenue bar chart
    rev_vals = [
        gr['tes_usd_m_yr'],
        gr['eaf_usd_m_yr'],
        gr['battery_usd_m_yr'],
        gr['commodity_usd_m_yr'],
    ]
    rev_labels = ['TES', 'EAF Carbon', 'Battery', 'Commodity']
    bars = ax2.bar(rev_labels, rev_vals, color=colors, alpha=0.85, width=0.5)
    for bar, val in zip(bars, rev_vals):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 0.1,
                 f'${val:.1f}M', ha='center', va='bottom', fontsize=8.5)
    ax2.set_ylabel('Annual Revenue (USD M/yr)')
    ax2.set_title(f'Revenue by Market\n(Total: ${gr["total_usd_m_yr"]:.1f}M/yr)', fontsize=10)
    ax2.set_ylim(0, max(rev_vals) * 1.3 if rev_vals else 1)

    plt.tight_layout()
    path = OUTDIR / '03_graphite_allocation.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 4: Thermal efficiency breakdown (stacked bars)
# ─────────────────────────────────────────────────────────────────────────────
def chart_04_thermal_efficiency(result: dict):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 5))
    fig.suptitle('System Thermal Efficiency Analysis', fontsize=12, fontweight='bold')

    te = result['thermal_efficiency']
    ef = result['energy_flows']

    # Left: Energy inputs vs outputs stacked bar
    inputs = {
        'Natural Gas\n(Chemical)': ef['ng_energy_mwh_yr'] / 1e6,
        'Renewable\nElectricity': ef['renewable_mwh_yr'] / 1e6,
        'Grid\nElectricity': ef['grid_mwh_yr'] / 1e6,
    }
    outputs = {
        'Steel\n(Chemical/Thermal)': te['steel_energy_out_mwh_yr'] / 1e6,
        'H₂\n(Chemical)': te['h2_energy_out_mwh_yr'] / 1e6,
        'Losses': (te['total_input_mwh_yr'] - te['total_useful_out_mwh_yr']) / 1e6,
    }

    in_vals = list(inputs.values())
    in_labels = list(inputs.keys())
    out_vals = list(outputs.values())
    out_labels = list(outputs.keys())

    # Input stacked bar
    bottom = 0
    in_colors = [C_ORANGE, C_GREEN, C_GREY]
    for val, label, color in zip(in_vals, in_labels, in_colors):
        ax1.bar(['Energy\nInputs'], val, bottom=bottom, color=color, alpha=0.85, label=label)
        if val > 0.05:
            ax1.text(0, bottom + val / 2, f'{label}\n{val:.2f} TWh', ha='center', va='center',
                     fontsize=7.5, color='white', fontweight='bold')
        bottom += val

    # Output stacked bar
    bottom = 0
    out_colors = [C_BLUE, C_TEAL, C_RED]
    for val, label, color in zip(out_vals, out_labels, out_colors):
        ax1.bar(['Energy\nOutputs'], val, bottom=bottom, color=color, alpha=0.85, label=label)
        if val > 0.05:
            ax1.text(1, bottom + val / 2, f'{label}\n{val:.2f} TWh', ha='center', va='center',
                     fontsize=7.5, color='white', fontweight='bold')
        bottom += val

    ax1.set_ylabel('Annual Energy (TWh/yr)')
    ax1.set_title('Annual Energy Flows')
    ax1.legend(loc='upper right', fontsize=7)

    # Right: efficiency gauge
    eff = te['system_thermal_efficiency_pct']
    categories = ['System\nThermal\nEfficiency']
    vals = [eff]
    bars = ax2.barh(categories, vals, color=C_BLUE, alpha=0.85, height=0.4)
    ax2.axvline(eff, color=C_GREEN, linestyle='--', lw=1.5)
    ax2.set_xlim(0, 100)
    ax2.set_xlabel('Efficiency (%)')
    ax2.set_title(f'Thermal Efficiency = {eff:.1f}%')
    ax2.text(eff + 1, 0, f'{eff:.1f}%', va='center', fontsize=12, fontweight='bold', color=C_BLUE)

    # Add efficiency breakdown bars
    components = {
        'EAF electrical\nefficiency': 65,
        'Hazer thermal\nefficiency': 70,
        'TES heat\nefficiency': 90,
        'DRI reactor': 75,
    }
    y_pos = np.arange(len(components)) + 1
    ax2.barh(y_pos, list(components.values()), color=[C_PURPLE, C_TEAL, C_GREEN, C_ORANGE],
             alpha=0.75, height=0.4)
    ax2.set_yticks(list(range(len(components) + 1)))
    ax2.set_yticklabels(['System\nOverall'] + list(components.keys()), fontsize=8)

    plt.tight_layout()
    path = OUTDIR / '04_thermal_efficiency.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 5: 168-hour renewable dispatch profile
# ─────────────────────────────────────────────────────────────────────────────
def chart_05_renewable_dispatch(base_result: dict):
    # Build a BTM system sized to match the base case demand
    total_demand_mw = base_result['energy_flows']['total_elec_demand_kw'] / 1000

    btm_cfg = RenewableBTMConfig(
        solar_capacity_mw=total_demand_mw * 0.50,
        wind_capacity_mw=total_demand_mw * 1.20,
        tes_capacity_mwh=total_demand_mw * 8.0,
        tes_power_mw=total_demand_mw * 0.40,
        facility_baseload_mw=total_demand_mw,
        location='SA',
    )
    btm = RenewableBTMSystem(btm_cfg)
    dispatch = btm.simulate_annual_dispatch()

    # Show a representative week (mid-summer, hour 0-168)
    start = 0
    hours = np.arange(start, start + 168)

    solar = dispatch['solar_gen_mwh_per_h'][start:start + 168]
    wind = dispatch['wind_gen_mwh_per_h'][start:start + 168]
    tes_dis = dispatch['tes_discharge_mwh_per_h'][start:start + 168]
    grid = dispatch['grid_import_mwh_per_h'][start:start + 168]
    demand = dispatch['demand_mwh_per_h'][start:start + 168]
    tes_soc = dispatch['tes_soc_mwh'][start:start + 168]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7), sharex=True)
    fig.suptitle('168-Hour Behind-the-Meter Renewable Dispatch Profile (SA)', fontsize=12, fontweight='bold')

    h = np.arange(168)
    ax1.stackplot(h, solar, wind, tes_dis, grid,
                  labels=['Solar', 'Wind', 'TES Discharge', 'Grid Import'],
                  colors=[C_YELLOW, C_BLUE, C_GREEN, C_RED],
                  alpha=0.85)
    ax1.plot(h, demand, 'k--', lw=1.5, label='Demand')
    ax1.set_ylabel('Power (MW)')
    ax1.set_title('Generation & Dispatch')
    ax1.legend(loc='upper right', fontsize=8, ncol=5)
    ax1.set_ylim(0, None)

    ax2.plot(h, tes_soc, color=C_GREEN, lw=1.5)
    ax2.fill_between(h, tes_soc, alpha=0.2, color=C_GREEN)
    ax2.set_ylabel('TES State of Charge (MWh)')
    ax2.set_xlabel('Hour of Year')
    ax2.set_title('TES State of Charge')

    # Day markers
    for day in range(0, 168, 24):
        ax1.axvline(day, color='grey', alpha=0.3, lw=0.8)
        ax2.axvline(day, color='grey', alpha=0.3, lw=0.8)

    # X-axis: day labels
    ax2.set_xticks(np.arange(0, 169, 24))
    ax2.set_xticklabels([f'Day {i+1}' for i in range(8)], fontsize=8)

    plt.tight_layout()
    path = OUTDIR / '05_renewable_dispatch.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 6: LCOP steel vs renewable fraction (SA and NSW)
# ─────────────────────────────────────────────────────────────────────────────
def chart_06_renewable_scenarios():
    fig, ax = plt.subplots(figsize=(9, 5))

    rf_pct = [50, 80, 100]

    # SA: higher elec price (more grid exposure at low renewable fraction)
    sa_lcops = []
    nsw_lcops = []
    for rf in RENEWABLE_FRACTIONS:
        # SA: grid price $80/MWh, grid emission 150 kg/MWh
        r_sa = run_scenario(renewable_fraction=rf)
        sa_lcops.append(r_sa['economics']['LCOP_steel_usd_per_t'])
        # NSW: grid price $100/MWh (higher grid cost), emission 300 kg/MWh
        r_nsw = run_scenario(
            renewable_fraction=rf,
            graphite_overrides={
                'electricity_price_usd_per_mwh': 100.0,
                'grid_emissions_kg_co2_per_mwh': 300.0,
            }
        )
        nsw_lcops.append(r_nsw['economics']['LCOP_steel_usd_per_t'])

    ax.plot(rf_pct, sa_lcops, 'o-', color=C_BLUE, lw=2, markersize=8, label='SA (grid $80/MWh)')
    ax.plot(rf_pct, nsw_lcops, 's--', color=C_ORANGE, lw=2, markersize=8, label='NSW (grid $100/MWh)')

    bfbof = 450.0
    ax.axhline(bfbof, color=C_RED, linestyle=':', lw=2, label=f'BF-BOF baseline ${bfbof:.0f}/t')

    for x, y in zip(rf_pct, sa_lcops):
        ax.annotate(f'${y:,.0f}', (x, y), textcoords='offset points',
                    xytext=(5, 5), fontsize=8, color=C_BLUE)
    for x, y in zip(rf_pct, nsw_lcops):
        ax.annotate(f'${y:,.0f}', (x, y), textcoords='offset points',
                    xytext=(5, -12), fontsize=8, color=C_ORANGE)

    ax.set_xlabel('Renewable Fraction (%)')
    ax.set_ylabel('LCOP Steel (USD/tonne)')
    ax.set_title('LCOP Steel vs Renewable Fraction: SA vs NSW\n(100kt steel/yr, mixed graphite scenario)', fontweight='bold')
    ax.set_xticks(rf_pct)
    ax.set_xticklabels(['50%', '80%', '100%'])
    ax.legend(fontsize=9)
    ax.set_ylim(0, max(max(sa_lcops), max(nsw_lcops)) * 1.3)

    plt.tight_layout()
    path = OUTDIR / '06_renewable_scenarios.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 7: LCOP steel sensitivity to graphite price ($0 to $1500/t)
# ─────────────────────────────────────────────────────────────────────────────
def chart_07_graphite_revenue_impact():
    graphite_prices = np.arange(0, 1600, 100)
    lcop_vals = []

    for gp in graphite_prices:
        r = run_scenario(
            graphite_overrides={
                'graphite_price_tes_usd_per_t': gp,
                'graphite_price_eaf_usd_per_t': gp,
                'graphite_price_battery_usd_per_t': gp,
                'graphite_price_commodity_usd_per_t': gp,
            }
        )
        lcop_vals.append(r['economics']['LCOP_steel_usd_per_t'])

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(graphite_prices, lcop_vals, '-', color=C_BLUE, lw=2)
    ax.fill_between(graphite_prices, lcop_vals,
                    alpha=0.15, color=C_BLUE)

    bfbof = 450.0
    ax.axhline(bfbof, color=C_RED, linestyle='--', lw=2, label=f'BF-BOF baseline ${bfbof}/t')

    # Mark break-even
    break_even_price = None
    for i in range(len(lcop_vals) - 1):
        if lcop_vals[i] > bfbof >= lcop_vals[i + 1]:
            break_even_price = graphite_prices[i]
            ax.axvline(break_even_price, color=C_GREEN, linestyle=':', lw=1.5,
                       label=f'Break-even ~${break_even_price}/t')
            break

    # Mark key market prices
    key_prices = {'Commodity\n$300/t': 300, 'Mixed\n$600/t': 600, 'Battery\n$1500/t': 1500}
    for label, price in key_prices.items():
        if price <= max(graphite_prices):
            ax.axvline(price, color=C_GREY, linestyle=':', lw=1, alpha=0.6)
            ax.text(price, max(lcop_vals) * 1.02, label, ha='center', fontsize=7.5, color=C_GREY)

    ax.set_xlabel('Graphite Price (USD/tonne, blended across all markets)')
    ax.set_ylabel('LCOP Steel (USD/tonne)')
    ax.set_title('Green Steel LCOP Sensitivity to Graphite Price\n(100kt steel/yr, 80% renewables)', fontweight='bold')
    ax.legend(fontsize=9)
    ax.set_xlim(0, 1500)

    plt.tight_layout()
    path = OUTDIR / '07_graphite_revenue_impact.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 8: Annual energy balance (sankey-style stacked bar)
# ─────────────────────────────────────────────────────────────────────────────
def chart_08_energy_balance(result: dict):
    fig, ax = plt.subplots(figsize=(10, 6))
    fig.suptitle('Annual System Energy Balance', fontsize=12, fontweight='bold')

    ef = result['energy_flows']
    te = result['thermal_efficiency']

    # Inputs (MWh/yr → TWh for readability)
    inp_labels = ['Natural Gas\n(Chemical Energy)', 'Renewable\nElectricity', 'Grid\nElectricity']
    inp_vals = [
        ef['ng_energy_mwh_yr'] / 1e6,
        ef['renewable_mwh_yr'] / 1e6,
        ef['grid_mwh_yr'] / 1e6,
    ]
    inp_colors = [C_ORANGE, C_GREEN, C_GREY]

    # Outputs
    losses = (te['total_input_mwh_yr'] - te['total_useful_out_mwh_yr']) / 1e6
    out_labels = ['Steel Product\n(Chemical/Thermal)', 'H₂ In DRI\n(Chemical)', 'System\nLosses']
    out_vals = [
        te['steel_energy_out_mwh_yr'] / 1e6,
        te['h2_energy_out_mwh_yr'] / 1e6,
        max(0, losses),
    ]
    out_colors = [C_BLUE, C_TEAL, C_RED]

    x = np.arange(2)
    width = 0.6

    # Plot inputs (x=0) and outputs (x=1) as stacked bars
    bottom = 0
    for val, label, color in zip(inp_vals, inp_labels, inp_colors):
        ax.bar(0, val, bottom=bottom, width=width, color=color, alpha=0.85, label=label)
        if val > 0.02:
            ax.text(0, bottom + val / 2, f'{val:.2f} TWh', ha='center', va='center',
                    fontsize=8, color='white', fontweight='bold')
        bottom += val
    total_in = bottom
    ax.text(0, total_in + 0.05, f'Total In:\n{total_in:.2f} TWh', ha='center',
            va='bottom', fontsize=9, fontweight='bold')

    bottom = 0
    for val, label, color in zip(out_vals, out_labels, out_colors):
        ax.bar(1, val, bottom=bottom, width=width, color=color, alpha=0.85, label=label)
        if val > 0.02:
            ax.text(1, bottom + val / 2, f'{val:.2f} TWh', ha='center', va='center',
                    fontsize=8, color='white', fontweight='bold')
        bottom += val
    total_out = bottom
    ax.text(1, total_out + 0.05, f'Total Out:\n{total_out:.2f} TWh', ha='center',
            va='bottom', fontsize=9, fontweight='bold')

    # Efficiency annotation
    eff = te['system_thermal_efficiency_pct']
    ax.text(0.5, max(total_in, total_out) * 0.5,
            f'Thermal\nEfficiency\n{eff:.1f}%',
            ha='center', va='center', fontsize=11, fontweight='bold',
            bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.8))

    ax.set_xticks([0, 1])
    ax.set_xticklabels(['Energy Inputs', 'Energy Outputs'], fontsize=10)
    ax.set_ylabel('Annual Energy (TWh/yr)')
    ax.legend(loc='upper right', fontsize=8, ncol=2)
    ax.set_xlim(-0.5, 1.5)

    plt.tight_layout()
    path = OUTDIR / '08_energy_balance.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 9: CAPEX waterfall
# ─────────────────────────────────────────────────────────────────────────────
def chart_09_capex_breakdown(result: dict):
    eco = result['economics']

    components = {
        'Hazer\nReactor': eco['capex_mp_reactor_usd_m'],
        'DRI\nReactor': eco['capex_dri_usd_m'],
        'EAF': eco['capex_eaf_usd_m'],
        'TES\nStorage': eco['capex_tes_usd_m'],
        'Renewable\nGeneration': eco['capex_renewable_usd_m'],
    }

    labels = list(components.keys())
    values = list(components.values())
    total = sum(values)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    fig.suptitle(f'CAPEX Breakdown — Total: ${total:.0f}M (100kt steel/yr)', fontsize=12, fontweight='bold')

    colors = [C_BLUE, C_PURPLE, C_RED, C_GREEN, C_ORANGE]

    # Waterfall chart
    running = 0
    for i, (label, val) in enumerate(zip(labels, values)):
        ax1.bar(i, val, bottom=running, color=colors[i], alpha=0.85, width=0.6)
        ax1.text(i, running + val / 2, f'${val:.0f}M', ha='center', va='center',
                 fontsize=8.5, color='white', fontweight='bold')
        running += val

    ax1.axhline(total, color='black', linestyle='--', lw=1.5, alpha=0.5)
    ax1.text(len(labels) - 0.5, total + 5, f'Total: ${total:.0f}M', fontsize=9,
             fontweight='bold', ha='right')
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, fontsize=9)
    ax1.set_ylabel('CAPEX (USD M)')
    ax1.set_title('CAPEX Waterfall')

    # Pie chart
    wedges, texts, autotexts = ax2.pie(
        values, labels=labels, colors=colors,
        autopct=lambda p: f'{p:.1f}%\n(${p * total / 100:.0f}M)',
        startangle=90, pctdistance=0.75,
        textprops={'fontsize': 8.5}
    )
    for at in autotexts:
        at.set_fontsize(7.5)
    ax2.set_title('CAPEX Distribution')

    plt.tight_layout()
    path = OUTDIR / '09_capex_breakdown.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 10: Scale comparison 100k vs 500k t/yr
# ─────────────────────────────────────────────────────────────────────────────
def chart_10_scale_comparison():
    results_by_scale = {}
    for scale in SCALES:
        r = run_scenario(steel_tpy=scale)
        results_by_scale[scale] = r

    fig, axes = plt.subplots(1, 3, figsize=(13, 5))
    fig.suptitle('Scale Economics: 100kt vs 500kt Steel/yr', fontsize=12, fontweight='bold')

    scale_labels = [f'{s/1000:.0f}kt/yr' for s in SCALES]
    colors = [C_BLUE, C_GREEN]

    # Panel 1: Total CAPEX
    capex_vals = [results_by_scale[s]['economics']['total_capex_usd_m'] for s in SCALES]
    axes[0].bar(scale_labels, capex_vals, color=colors, alpha=0.85, width=0.5)
    for ax_i, (bar, val) in enumerate(zip(axes[0].patches, capex_vals)):
        axes[0].text(bar.get_x() + bar.get_width() / 2, val + capex_vals[0] * 0.02,
                     f'${val:.0f}M', ha='center', va='bottom', fontsize=9, fontweight='bold')
    axes[0].set_ylabel('CAPEX (USD M)')
    axes[0].set_title('Total CAPEX')

    # Panel 2: LCOP steel
    lcop_vals = [results_by_scale[s]['economics']['LCOP_steel_usd_per_t'] for s in SCALES]
    axes[1].bar(scale_labels, lcop_vals, color=colors, alpha=0.85, width=0.5)
    axes[1].axhline(450, color=C_RED, linestyle='--', lw=1.5, label='BF-BOF $450/t')
    for bar, val in zip(axes[1].patches, lcop_vals):
        axes[1].text(bar.get_x() + bar.get_width() / 2, val + 5,
                     f'${val:,.0f}/t', ha='center', va='bottom', fontsize=9, fontweight='bold')
    axes[1].set_ylabel('LCOP Steel (USD/tonne)')
    axes[1].set_title('LCOP Steel')
    axes[1].legend(fontsize=8)
    axes[1].set_ylim(0, max(lcop_vals) * 1.3)

    # Panel 3: Graphite revenue
    graphite_rev_vals = [
        results_by_scale[s]['graphite_revenue']['total_usd_m_yr'] for s in SCALES
    ]
    axes[2].bar(scale_labels, graphite_rev_vals, color=colors, alpha=0.85, width=0.5)
    for bar, val in zip(axes[2].patches, graphite_rev_vals):
        axes[2].text(bar.get_x() + bar.get_width() / 2, val + graphite_rev_vals[0] * 0.02,
                     f'${val:.0f}M/yr', ha='center', va='bottom', fontsize=9, fontweight='bold')
    axes[2].set_ylabel('Graphite Revenue (USD M/yr)')
    axes[2].set_title('Annual Graphite Revenue')

    for ax in axes:
        ax.set_ylim(0, None)

    plt.tight_layout()
    path = OUTDIR / '10_scale_comparison.png'
    plt.savefig(path, bbox_inches='tight')
    plt.close()
    print(f"  Saved {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# Summary table
# ─────────────────────────────────────────────────────────────────────────────
def print_summary_table(base_result: dict):
    eco = base_result['economics']
    mf = base_result['mass_flows']
    gr = base_result['graphite_revenue']
    em = base_result['emissions']
    te = base_result['thermal_efficiency']
    rn = base_result['renewable_metrics']
    gp = base_result['green_premium']

    header = "=" * 72
    row = "{:<42} {:>14} {:>12}"
    sep = "-" * 72

    print(f"\n{header}")
    print("  INTEGRATED HAZER-DRI-EAF SYSTEM  |  TECHNO-ECONOMIC SUMMARY")
    print(header)
    print(row.format("Parameter", "Value", "Unit"))
    print(sep)

    rows = [
        ("SCALE & PRODUCTION", "", ""),
        ("  Steel production", f"{mf['steel_tpy']/1000:.0f}", "kt/yr"),
        ("  DRI production", f"{mf['dri_tpy']/1000:.1f}", "kt/yr"),
        ("  H2 for DRI", f"{mf['h2_for_dri_tpy']/1000:.1f}", "kt/yr"),
        ("  Graphite (total)", f"{mf['graphite_total_tpy']/1000:.1f}", "kt/yr"),
        ("  H2 intensity (DRI)", f"{mf['h2_kg_per_t_dri']:.1f}", "kg H2/t DRI"),
        ("", "", ""),
        ("ECONOMICS — CAPEX", "", ""),
        ("  Hazer reactor", f"${eco['capex_mp_reactor_usd_m']:.0f}", "M USD"),
        ("  DRI reactor", f"${eco['capex_dri_usd_m']:.0f}", "M USD"),
        ("  EAF", f"${eco['capex_eaf_usd_m']:.0f}", "M USD"),
        ("  TES storage", f"${eco['capex_tes_usd_m']:.0f}", "M USD"),
        ("  Renewable generation", f"${eco['capex_renewable_usd_m']:.0f}", "M USD"),
        ("  TOTAL CAPEX", f"${eco['total_capex_usd_m']:.0f}", "M USD"),
        ("", "", ""),
        ("ECONOMICS — OPEX & REVENUE", "", ""),
        ("  NG feedstock cost", f"${eco['ng_cost_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Iron ore cost", f"${eco['iron_ore_cost_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Electricity cost (grid)", f"${eco['elec_cost_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Fixed O&M", f"${eco['fixed_om_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Total OPEX", f"${eco['total_opex_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Steel revenue", f"${eco['steel_revenue_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Graphite revenue", f"${eco['graphite_revenue_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Carbon credit revenue", f"${eco['carbon_credit_revenue_usd_m_yr']:.1f}", "M USD/yr"),
        ("  Total revenue", f"${eco['total_revenue_usd_m_yr']:.1f}", "M USD/yr"),
        ("  EBITDA", f"${eco['ebitda_usd_m_yr']:.1f}", "M USD/yr"),
        ("", "", ""),
        ("KEY METRICS", "", ""),
        ("  LCOP Green Steel", f"${eco['LCOP_steel_usd_per_t']:,.0f}", "USD/t steel"),
        ("  BF-BOF Baseline", f"${gp['bfbof_baseline_usd_per_t']:.0f}", "USD/t steel"),
        ("  Green Premium", f"${gp['green_premium_usd_per_t']:+,.0f}", "USD/t steel"),
        ("  LCOH (Hazer, no credit)", f"${eco.get('lcoh_no_credit_usd_per_kg', 0):.2f}", "USD/kg H2"),
        ("  Graphite blended price", f"${gr['blended_price_usd_per_t']:.0f}", "USD/t"),
        ("  Graphite total revenue", f"${gr['total_usd_m_yr']:.1f}", "M USD/yr"),
        ("", "", ""),
        ("ENERGY & EMISSIONS", "", ""),
        ("  Thermal efficiency", f"{te['system_thermal_efficiency_pct']:.1f}", "%"),
        ("  Renewable penetration", f"{rn['renewable_penetration_pct']:.0f}", "%"),
        ("  Renewable capacity needed", f"{rn['renewable_mw_needed']:.0f}", "MW"),
        ("  TES capacity", f"{rn['tes_capacity_mwh']:.0f}", "MWh"),
        ("  Grid CO2 emissions", f"{em['grid_emissions_tpy']/1000:.1f}", "kt CO2/yr"),
        ("  Emission reduction vs BF-BOF", f"{em['emission_reduction_tpy']/1000:.0f}", "kt CO2/yr"),
        ("  CO2 intensity", f"{em['emissions_intensity_kg_co2_per_t_steel']:.0f}", "kg CO2/t steel"),
    ]

    for r in rows:
        print(row.format(*r))

    print(header)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("  INTEGRATED TEA — HAZER + DRI + EAF + TES SYSTEM")
    print("=" * 60)
    print(f"Output directory: {OUTDIR}")
    print()

    print("Generating charts...")

    print("  [1/10] System overview...")
    chart_01_system_overview(base)

    print("  [2/10] LCOP steel comparison...")
    chart_02_lcop_steel(base)

    print("  [3/10] Graphite allocation...")
    chart_03_graphite_allocation(base)

    print("  [4/10] Thermal efficiency...")
    chart_04_thermal_efficiency(base)

    print("  [5/10] Renewable dispatch...")
    chart_05_renewable_dispatch(base)

    print("  [6/10] Renewable scenarios (SA vs NSW)...")
    chart_06_renewable_scenarios()

    print("  [7/10] Graphite price sensitivity...")
    chart_07_graphite_revenue_impact()

    print("  [8/10] Energy balance...")
    chart_08_energy_balance(base)

    print("  [9/10] CAPEX breakdown...")
    chart_09_capex_breakdown(base)

    print("  [10/10] Scale comparison...")
    chart_10_scale_comparison()

    print("\nAll charts saved.")

    # Print summary table
    print_summary_table(base)
