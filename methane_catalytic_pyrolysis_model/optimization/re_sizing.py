"""
Renewable + Storage Sizing Optimiser (Phase 1)

Co-optimises generation and storage capacity to serve a continuous industrial
load at minimum annualised cost. Replaces the flat-capacity-factor arithmetic in
`system_controller.py` Step 8, which credits generation with perfect coincidence
to load and sizes storage exogenously.

See `docs/scope/SCOPE_re_sizing_optimiser.md` for the full formulation and rationale.

WHY THIS IS NOT A GENERIC RE+BATTERY SIZING TOOL
------------------------------------------------
~57% of this load is high-temperature process heat (900-950 C), and thermal
storage is roughly an order of magnitude cheaper per unit energy than batteries
($15/kWh_th vs ~$300/kWh_e). Three consequences a generic tool gets wrong:

1. Heat should be served from TES directly (~90% round-trip), never routed
   through thermophotovoltaics (~35%). This model never offers the TPV path, so
   it cannot accidentally choose it.
2. Curtailment is not waste when a resistive heater is available — surplus
   generation converts to heat at ~100% into cheap storage. Curtailment is
   therefore NOT penalised in the objective; it falls out as `available - used`.
   Penalising it would systematically undersize the plant.
3. Battery is only ever needed for the electric block, part of which (the EAF)
   is a shiftable batch load and may be cheaper to move than to firm.

FORMULATION
-----------
Pure LP — all variables continuous, no binaries, so an 8760-hour year solves in
seconds under HiGHS. Curtailment is implicit (generation "used" is bounded by
availability) which removes a variable block and keeps the problem tight.

Known artefact: simultaneous charge/discharge can appear in negative-price hours.
`SizingResult.simultaneous_flow_mwh` reports it. Do not fix with binaries — that
turns seconds into hours.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

# ── Cost placeholders ────────────────────────────────────────────────────────
# Order-of-magnitude only. Replace with CSIRO GenCost before any published run —
# see docs/scope/SCOPE_re_sizing_optimiser.md § Data requirements.
DEFAULT_COSTS: Dict[str, float] = {
    "solar_usd_m_per_mw":     1.10,   # utility single-axis tracking
    "wind_usd_m_per_mw":      2.50,   # onshore
    "battery_usd_m_per_mwh":  0.30,   # energy component
    "battery_usd_m_per_mw":   0.20,   # power component
    "tes_usd_m_per_mwh":      0.015,  # $15/kWh_th — solid graphite, from the TEA
    "tes_charge_usd_m_per_mw": 0.06,  # resistive charging elements
    "tes_dis_usd_m_per_mw":   0.10,   # heat extraction / gas loop
    "resistive_usd_m_per_mw": 0.06,   # direct process heaters
    "grid_usd_m_per_mw":      0.15,   # connection + augmentation
}
DEFAULT_FOM_FRACTION = 0.02   # fixed O&M as fraction of capex per year

# Technology performance. The two TES efficiencies are imported rather than
# restated so this LP and the annual model in `integration/system_controller.py`
# provably cannot disagree about the charge/discharge convention.
from methane_catalytic_pyrolysis_model.constants.process import (  # noqa: E402
    TES_EFFICIENCY_CHARGE, TES_EFFICIENCY_HEAT,
)

ETA_RESISTIVE = 0.99                        # electricity -> process heat, direct
ETA_TES_CHARGE = TES_EFFICIENCY_CHARGE      # electricity -> stored heat (resistive)
ETA_TES_DISCHARGE = TES_EFFICIENCY_HEAT     # stored heat -> process heat
ETA_BATTERY_CHARGE = 0.94
ETA_BATTERY_DISCHARGE = 0.94
TES_SELF_DISCHARGE_PER_H = 0.001    # 0.1%/h — 2000 C store, well insulated
BATTERY_SELF_DISCHARGE_PER_H = 0.00002

VOLL_USD_PER_MWH = 50_000.0   # value of lost load — a DRI shaft restart, not a per-MWh cost


@dataclass
class SizingConfig:
    """Inputs for one sizing run."""
    # Load — all arrays are hourly, MW, same length
    elec_load_mw: np.ndarray          # continuous electric (MP aux, DRI aux)
    heat_load_mw: np.ndarray          # high-temperature process heat
    eaf_load_mw: np.ndarray           # shiftable batch block (energy conserved daily)

    # Resource — hourly capacity factors, 0..1
    solar_cf: np.ndarray
    wind_cf: np.ndarray

    # Economics
    discount_rate: float = 0.08
    project_life_years: int = 20
    grid_import_usd_per_mwh: float = 80.0
    grid_export_usd_per_mwh: float = 0.0      # conservative: no export revenue
    costs: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_COSTS))
    fom_fraction: float = DEFAULT_FOM_FRACTION

    # Policy / configuration
    allow_grid: bool = True
    min_renewable_fraction: Optional[float] = None   # e.g. 0.8 caps grid at 20%
    allow_battery: bool = True
    eaf_shift_window_h: int = 24                     # energy conserved over this window
    eaf_max_mw: Optional[float] = None               # per-hour cap; default 2x mean
    firm: bool = True                                # if True, no unserved heat allowed

    # Hours represented by each timestep. 1.0 = hourly (8760 steps). Coarser steps
    # solve much faster and are fine for screening sweeps, but they smooth over
    # short lulls and so UNDERSTATE storage needs — always confirm a final answer
    # at hourly resolution. Use `downsample()` to build the coarse profiles.
    timestep_h: float = 1.0

    def __post_init__(self) -> None:
        n = len(self.elec_load_mw)
        for name in ("heat_load_mw", "eaf_load_mw", "solar_cf", "wind_cf"):
            if len(getattr(self, name)) != n:
                raise ValueError(f"{name} length {len(getattr(self, name))} != {n}")
        w = self.eaf_window_steps
        if w < 1 or n % w:
            raise ValueError(
                f"horizon {n} steps is not a whole number of {self.eaf_shift_window_h} h "
                f"windows at timestep {self.timestep_h} h"
            )

    @property
    def n_hours(self) -> int:
        """Number of timesteps (not necessarily hours — see `timestep_h`)."""
        return len(self.elec_load_mw)

    @property
    def eaf_window_steps(self) -> int:
        return int(round(self.eaf_shift_window_h / self.timestep_h))

    @property
    def horizon_hours(self) -> float:
        return self.n_hours * self.timestep_h


@dataclass
class SizingResult:
    capacity_mw: Dict[str, float]
    storage_mwh: Dict[str, float]
    annualised_cost_usd_m: float
    cost_breakdown_usd_m: Dict[str, float]
    lcoe_usd_per_mwh: float
    served_mwh: float
    curtailed_mwh: float
    curtailment_pct: float
    grid_import_mwh: float
    renewable_fraction: float
    unserved_mwh: float
    simultaneous_flow_mwh: float
    dispatch: Dict[str, np.ndarray]
    status: str
    solve_seconds: float

    def summary(self) -> str:
        c, s = self.capacity_mw, self.storage_mwh
        return (
            f"solar {c['solar']:,.0f} MW | wind {c['wind']:,.0f} MW | "
            f"TES {s['tes']:,.0f} MWh_th | battery {s['battery']:,.0f} MWh | "
            f"grid {c['grid']:,.0f} MW\n"
            f"LCOE ${self.lcoe_usd_per_mwh:,.1f}/MWh | "
            f"curtailment {self.curtailment_pct:.1f}% | "
            f"RE share {100 * self.renewable_fraction:.1f}%"
        )


def crf(rate: float, years: int) -> float:
    """Capital recovery factor — same convention as the TEA."""
    if rate <= 0:
        return 1.0 / years
    return rate * (1 + rate) ** years / ((1 + rate) ** years - 1)


# Variable layout: 9 capacity variables, then 13 hourly blocks of length T.
_CAP = ["solar", "wind", "bat_e", "bat_p", "tes_e", "tes_pch", "tes_pdis", "res_p", "grid_p"]
_HOURLY = ["g_sol", "g_wind", "b_ch", "b_dis", "s_bat",
           "q_ch", "q_dis", "s_tes", "h_res", "imp", "exp", "d_eaf", "u"]


def _idx(name: str, T: int) -> slice:
    """Column slice for an hourly variable block."""
    return slice(len(_CAP) + _HOURLY.index(name) * T, len(_CAP) + (_HOURLY.index(name) + 1) * T)


def size_energy_block(cfg: SizingConfig) -> SizingResult:
    """Solve the sizing LP. Returns capacities, cost breakdown and hourly dispatch."""
    import time
    t0 = time.time()

    T = cfg.n_hours
    nC = len(_CAP)
    n = nC + len(_HOURLY) * T
    C = {name: i for i, name in enumerate(_CAP)}

    # ── Objective ────────────────────────────────────────────────────────────
    k = cfg.costs
    f = crf(cfg.discount_rate, cfg.project_life_years) + cfg.fom_fraction
    c = np.zeros(n)
    c[C["solar"]]    = k["solar_usd_m_per_mw"] * f
    c[C["wind"]]     = k["wind_usd_m_per_mw"] * f
    c[C["bat_e"]]    = k["battery_usd_m_per_mwh"] * f
    c[C["bat_p"]]    = k["battery_usd_m_per_mw"] * f
    c[C["tes_e"]]    = k["tes_usd_m_per_mwh"] * f
    c[C["tes_pch"]]  = k["tes_charge_usd_m_per_mw"] * f
    c[C["tes_pdis"]] = k["tes_dis_usd_m_per_mw"] * f
    c[C["res_p"]]    = k["resistive_usd_m_per_mw"] * f
    c[C["grid_p"]]   = k["grid_usd_m_per_mw"] * f
    # Operating terms, converted to $M so the objective is uniformly $M/yr
    dt = cfg.timestep_h
    c[_idx("imp", T)] = cfg.grid_import_usd_per_mwh * dt / 1e6
    c[_idx("exp", T)] = -cfg.grid_export_usd_per_mwh * dt / 1e6
    c[_idx("u", T)]   = VOLL_USD_PER_MWH * dt / 1e6

    rows: List[sparse.spmatrix] = []
    rhs: List[np.ndarray] = []
    I = sparse.identity(T, format="csr")
    Z = sparse.csr_matrix((T, T))

    def block(**cols) -> sparse.spmatrix:
        """Assemble a (T, n) sparse row block from named hourly/capacity terms."""
        mats = [sparse.csr_matrix((T, nC))]
        cap = mats[0].tolil()
        for name, coef in cols.items():
            if name in C:
                cap[:, C[name]] = coef
        mats[0] = cap.tocsr()
        for name in _HOURLY:
            mats.append(cols.get(name, Z) if not np.isscalar(cols.get(name, 0))
                        else (I * cols[name] if name in cols else Z))
        return sparse.hstack(mats, format="csr")

    # ── Equality constraints ─────────────────────────────────────────────────
    # 1. Electricity balance
    A_eq = [block(g_sol=1, g_wind=1, b_dis=1, imp=1,
                  b_ch=-1, h_res=-1, q_ch=-1, exp=-1, d_eaf=-1)]
    b_eq = [cfg.elec_load_mw.copy()]

    # 2. Heat balance: direct resistive + TES discharge (+ unserved) = demand
    A_eq.append(block(h_res=ETA_RESISTIVE, q_dis=1, u=1))
    b_eq.append(cfg.heat_load_mw.copy())

    # 3-4. Storage dynamics, cyclic (s[t] - (1-λ)s[t-1] - η_ch·ch[t] + dis[t]/η_dis = 0)
    shift = sparse.csr_matrix((np.ones(T), (np.arange(T), (np.arange(T) - 1) % T)), shape=(T, T))
    for soc, ch, dis, lam, e_ch, e_dis in (
        ("s_bat", "b_ch", "b_dis", BATTERY_SELF_DISCHARGE_PER_H,
         ETA_BATTERY_CHARGE, ETA_BATTERY_DISCHARGE),
        ("s_tes", "q_ch", "q_dis", TES_SELF_DISCHARGE_PER_H,
         ETA_TES_CHARGE, ETA_TES_DISCHARGE),
    ):
        mats = [sparse.csr_matrix((T, nC))]
        for name in _HOURLY:
            if name == soc:
                mats.append(I - ((1 - lam) ** dt) * shift)
            elif name == ch:
                mats.append(-e_ch * dt * I)
            elif name == dis:
                mats.append((dt / e_dis) * I)
            else:
                mats.append(Z)
        A_eq.append(sparse.hstack(mats, format="csr"))
        b_eq.append(np.zeros(T))

    # 5. EAF energy conserved within each shift window
    W = cfg.eaf_window_steps
    nW = T // W
    win = sparse.csr_matrix(
        (np.ones(T), (np.repeat(np.arange(nW), W), np.arange(T))), shape=(nW, T)
    )
    mats = [sparse.csr_matrix((nW, nC))]
    for name in _HOURLY:
        mats.append(win if name == "d_eaf" else sparse.csr_matrix((nW, T)))
    A_eq.append(sparse.hstack(mats, format="csr"))
    b_eq.append(win @ cfg.eaf_load_mw)

    # ── Inequality constraints (capacity coupling) ───────────────────────────
    A_ub, b_ub = [], []

    def cap_limit(hourly: str, capvar: str, profile: Optional[np.ndarray] = None,
                  coef: float = 1.0) -> None:
        """hourly[t] - profile[t]*capvar <= 0"""
        mats = [sparse.csr_matrix((T, nC)).tolil()]
        mats[0][:, C[capvar]] = -(profile if profile is not None else np.full(T, coef))[:, None]
        mats[0] = mats[0].tocsr()
        for name in _HOURLY:
            mats.append(I if name == hourly else Z)
        A_ub.append(sparse.hstack(mats, format="csr"))
        b_ub.append(np.zeros(T))

    cap_limit("g_sol",  "solar",    cfg.solar_cf)
    cap_limit("g_wind", "wind",     cfg.wind_cf)
    cap_limit("b_ch",   "bat_p")
    cap_limit("b_dis",  "bat_p")
    cap_limit("s_bat",  "bat_e")
    cap_limit("q_ch",   "tes_pch")
    cap_limit("q_dis",  "tes_pdis")
    cap_limit("s_tes",  "tes_e")
    cap_limit("h_res",  "res_p")
    cap_limit("imp",    "grid_p")
    cap_limit("exp",    "grid_p")

    # Optional renewable-fraction floor: total grid import <= (1-φ)·total load
    if cfg.min_renewable_fraction is not None:
        row = np.zeros(n)
        row[_idx("imp", T)] = dt
        total_load = float(
            cfg.elec_load_mw.sum() + cfg.eaf_load_mw.sum() + cfg.heat_load_mw.sum()
        ) * dt
        A_ub.append(sparse.csr_matrix(row))
        b_ub.append(np.array([(1 - cfg.min_renewable_fraction) * total_load]))

    # ── Bounds ───────────────────────────────────────────────────────────────
    lo = np.zeros(n)
    hi = np.full(n, np.inf)
    if not cfg.allow_grid:
        hi[C["grid_p"]] = 0.0
    if not cfg.allow_battery:
        hi[C["bat_e"]] = hi[C["bat_p"]] = 0.0
    if cfg.firm:
        hi[_idx("u", T)] = 0.0
    if cfg.eaf_max_mw is not None:
        hi[_idx("d_eaf", T)] = cfg.eaf_max_mw
    elif cfg.eaf_load_mw.max() > 0:
        hi[_idx("d_eaf", T)] = 2.0 * cfg.eaf_load_mw.mean()

    res = linprog(
        c,
        A_ub=sparse.vstack(A_ub, format="csr"), b_ub=np.concatenate(b_ub),
        A_eq=sparse.vstack(A_eq, format="csr"), b_eq=np.concatenate(b_eq),
        bounds=np.column_stack([lo, hi]),
        method="highs",
    )
    if not res.success:
        raise RuntimeError(f"LP did not solve: {res.message}")

    x = res.x
    d = {name: x[_idx(name, T)] for name in _HOURLY}
    cap = {name: float(x[C[name]]) for name in _CAP}

    available = (cfg.solar_cf * cap["solar"] + cfg.wind_cf * cap["wind"]) * dt
    used = (d["g_sol"] + d["g_wind"]) * dt
    curtailed = float((available - used).sum())
    total_load = float(
        cfg.elec_load_mw.sum() + cfg.eaf_load_mw.sum() + cfg.heat_load_mw.sum()
    ) * dt
    imports = float(d["imp"].sum()) * dt

    breakdown = {
        "solar":      cap["solar"] * k["solar_usd_m_per_mw"] * f,
        "wind":       cap["wind"] * k["wind_usd_m_per_mw"] * f,
        "battery":    (cap["bat_e"] * k["battery_usd_m_per_mwh"]
                       + cap["bat_p"] * k["battery_usd_m_per_mw"]) * f,
        "tes":        (cap["tes_e"] * k["tes_usd_m_per_mwh"]
                       + cap["tes_pch"] * k["tes_charge_usd_m_per_mw"]
                       + cap["tes_pdis"] * k["tes_dis_usd_m_per_mw"]) * f,
        "resistive":  cap["res_p"] * k["resistive_usd_m_per_mw"] * f,
        "grid_capex": cap["grid_p"] * k["grid_usd_m_per_mw"] * f,
        "grid_energy": imports * cfg.grid_import_usd_per_mwh / 1e6
                       - float(d["exp"].sum()) * dt * cfg.grid_export_usd_per_mwh / 1e6,
    }

    return SizingResult(
        capacity_mw={"solar": cap["solar"], "wind": cap["wind"], "battery": cap["bat_p"],
                     "tes_charge": cap["tes_pch"], "tes_discharge": cap["tes_pdis"],
                     "resistive": cap["res_p"], "grid": cap["grid_p"]},
        storage_mwh={"battery": cap["bat_e"], "tes": cap["tes_e"]},
        annualised_cost_usd_m=float(res.fun),
        cost_breakdown_usd_m=breakdown,
        lcoe_usd_per_mwh=float(res.fun) * 1e6 / total_load,
        served_mwh=total_load,
        curtailed_mwh=curtailed,
        curtailment_pct=100.0 * curtailed / max(available.sum(), 1e-9),
        grid_import_mwh=imports,
        renewable_fraction=1.0 - imports / total_load,
        unserved_mwh=float(d["u"].sum()) * dt,
        simultaneous_flow_mwh=float(
            np.minimum(d["b_ch"], d["b_dis"]).sum() + np.minimum(d["q_ch"], d["q_dis"]).sum()
        ) * dt,
        dispatch=d,
        status=res.message,
        solve_seconds=time.time() - t0,
    )
