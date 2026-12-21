"""
Synthetic hourly solar and wind traces — FOR TESTING ONLY.

These exist so the sizing LP can be exercised and regression-tested without a
network dependency. They are statistically plausible for the Upper Spencer Gulf
but they are NOT a substitute for measured or reanalysis data:

- no inter-annual variability (the binding constraint for a firm industrial load
  is the worst multi-day lull in a 10+ year record, which a single synthetic year
  cannot contain);
- wind is an AR(1) process, not a real weather system, so lull *duration*
  statistics are wrong — and lull duration is precisely what sizes the storage;
- no solar/wind spatial correlation structure.

Any published sizing must use real traces. See
`docs/scope/SCOPE_re_sizing_optimiser.md` § Data requirements.
"""
from __future__ import annotations

import numpy as np

HOURS_PER_YEAR = 8760


def solar_cf(
    n_hours: int = HOURS_PER_YEAR,
    annual_cf: float = 0.28,
    latitude_deg: float = -33.0,
    seed: int = 0,
) -> np.ndarray:
    """Diurnal + seasonal solar profile, single-axis tracking, with cloud noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(n_hours)
    hour = t % 24
    day = t // 24

    # Seasonal daylight envelope (southern hemisphere: peak in December)
    decl = np.deg2rad(23.45) * np.sin(2 * np.pi * (day - 81) / 365.25)
    lat = np.deg2rad(latitude_deg)
    cos_hss = np.clip(-np.tan(lat) * np.tan(decl), -1, 1)
    half_day_h = np.degrees(np.arccos(cos_hss)) / 15.0

    # Clear-sky output: half-sine across the daylight window
    offset = (hour - 12.0) / np.maximum(half_day_h, 1e-6)
    # Clip before the fractional power: np.where evaluates both branches, and a
    # negative base to a fractional exponent is a NaN.
    daylight = np.abs(offset) < 1.0
    clear = np.where(daylight, np.cos(np.clip(offset, -1, 1) * np.pi / 2) ** 1.1, 0.0)

    # Cloud: persistent daily factor plus hourly noise
    daily_clear = np.repeat(rng.beta(6.0, 1.6, size=day.max() + 1), 24)[:n_hours]
    cf = clear * daily_clear * rng.uniform(0.9, 1.0, n_hours)

    return _rescale(np.clip(cf, 0, 1), annual_cf)


def wind_cf(
    n_hours: int = HOURS_PER_YEAR,
    annual_cf: float = 0.42,
    persistence: float = 0.94,
    seed: int = 1,
) -> np.ndarray:
    """AR(1) wind with a weak seasonal signal, mapped through a turbine curve.

    `persistence` sets autocorrelation. 0.94 gives a ~16 h e-folding time, which
    produces multi-day lulls of roughly the right order — but see the module
    docstring: the tail behaviour is not trustworthy.
    """
    rng = np.random.default_rng(seed)
    z = np.zeros(n_hours)
    for i in range(1, n_hours):
        z[i] = persistence * z[i - 1] + np.sqrt(1 - persistence ** 2) * rng.standard_normal()

    day = np.arange(n_hours) / 24.0
    z += 0.35 * np.sin(2 * np.pi * (day - 200) / 365.25)          # windier in winter
    z += 0.15 * np.sin(2 * np.pi * (np.arange(n_hours) % 24 - 15) / 24.0)  # afternoon peak

    # Normal -> wind speed -> power curve (cut-in 3, rated 12, cut-out 25 m/s)
    from math import erf
    u = np.array([0.5 * (1 + erf(v / np.sqrt(2))) for v in z])
    speed = 11.0 * (-np.log(1 - np.clip(u, 1e-9, 1 - 1e-9))) ** (1 / 2.1)
    p = np.clip((speed ** 3 - 3.0 ** 3) / (12.0 ** 3 - 3.0 ** 3), 0, 1)
    p[speed < 3.0] = 0.0
    p[speed > 25.0] = 0.0

    return _rescale(p, annual_cf)


def _rescale(profile: np.ndarray, target_cf: float) -> np.ndarray:
    """Scale to hit a target annual capacity factor without clipping the peak."""
    for _ in range(60):
        mean = profile.mean()
        if mean <= 0:
            return profile
        profile = np.clip(profile * (target_cf / mean), 0, 1)
        if abs(profile.mean() - target_cf) < 1e-4:
            break
    return profile


def downsample(profile: np.ndarray, factor: int) -> np.ndarray:
    """Average a profile into coarser timesteps (energy-preserving for MW series).

    Screening only. Averaging removes short lulls, so a coarse run will size
    storage LOW — confirm any final answer at hourly resolution.
    """
    n = (len(profile) // factor) * factor
    return profile[:n].reshape(-1, factor).mean(axis=1)


def flat_load(n_hours: int, mw: float) -> np.ndarray:
    return np.full(n_hours, float(mw))


def batch_load(n_hours: int, daily_mwh: float, hours_per_day: int = 16,
               start_hour: int = 6) -> np.ndarray:
    """A batch block (e.g. EAF) run over part of each day before optimisation."""
    profile = np.zeros(n_hours)
    hour = np.arange(n_hours) % 24
    mask = (hour >= start_hour) & (hour < start_hour + hours_per_day)
    profile[mask] = daily_mwh / hours_per_day
    return profile
