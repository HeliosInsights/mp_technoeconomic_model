"""
Block flow diagram (BFD) for the integrated system's delivered energy.

Deliberately NOT a Sankey, and no longer a ribbon diagram either. Two reasons:

1. **The system has a cycle.** DRI top-gas and EAF off-gas are recovered and
   returned to process preheat. A Sankey is a DAG and has to cut that loop and
   redraw recovered heat as an origin-less source, which hides the most
   interesting feature of the plant.
2. **The model does not resolve who-serves-whom.** It knows supply mix and demand
   mix, but there is no metered "renewable → DRI aux" stream. An earlier ribbon
   version manufactured 12 of its 16 links by pro-rata splitting, so it drew
   crisp ribbons asserting a structure the model does not have.

This layout routes supply into a **process hub** rather than into individual
units, which is how the plant is actually built (an electrical busbar and a heat
header) and means every value on the diagram traces to a model output. Magnitude
is carried by the printed value plus three coarse line-weight bands — bands, not
continuous width, so the drawing never implies more precision than exists.

All physics comes from `enhanced_analysis.build_energy_balance`. This module does
layout and paint only — it must never compute or adjust a flow value.

Palette validated with the dataviz skill's `validate_palette.js` against the app's
white surface, all-pairs: worst CVD ΔE 9.1 (protan, ≥8 target), worst
normal-vision ΔE 16.3 (≥15 floor). Aqua and amber sit below 3:1 contrast on
white, so the relief rule applies — every line carries a visible value and the
page ships a table view. Do not re-hue without re-running the validator.
"""
from __future__ import annotations

import re
from typing import Dict, Any, List, NamedTuple, Sequence, Tuple

# ── Carrier palette (validated — see module docstring) ────────────────────────
C_RENEWABLE = "#1baf7a"   # renewable electricity
C_GRID = "#2a78d6"        # grid electricity
C_TES = "#4a3aa7"         # heat discharged from storage
C_WASTE = "#eda100"       # recovered waste heat (the recycle)
C_EHEAT = "#c2410c"       # electric resistive process heat — a costed carrier
C_LOSS = "#898781"        # losses (de-emphasis, outside the categorical set)

# Status-critical, used ONLY when `electrify_process_heat` is off and the duty is
# genuinely unattributed and uncosted. A status colour must mean something is
# wrong; once the load is costed it becomes the categorical C_EHEAT instead.
C_UNATTRIBUTED = "#d03b3b"

INK = "#13293d"
INK_2 = "#52514e"
INK_MUTED = "#898781"
SURFACE = "#ffffff"
HUB_BORDER = "#9aa4b0"
UNIT_FILL = "#13293d"

# ── Geometry ──────────────────────────────────────────────────────────────────
CANVAS_W = 1220
CANVAS_H = 800

RAIL_RETURN_Y = 64        # top rail the recovery loop travels along
RAIL_LOSS_Y = 92          # rail for the TES loss line
CORNER_R = 13             # rounded corner radius on orthogonal runs

# Column 1 = true sources; column 2 = converters (storage, resistive heating);
# column 3 = the process hub. Electric heating sits in column 2 because it is fed
# from the busbar like any other load — it is not a source.
BLK = {                                     # x, y, w, h
    "renewable":  (72, 148, 186, 82),
    "grid":       (72, 296, 186, 64),
    "suppl":      (336, 306, 176, 96),
    "tes":        (336, 132, 176, 96),
    "loss":       (1090, 140, 100, 54),
    "hub":        (590, 124, 450, 392),
    "eaf":        (630, 160, 250, 84),
    "mp":         (630, 270, 250, 84),
    "dri":        (630, 380, 250, 84),
    "recovery":   (520, 650, 320, 70),
}

# Line-weight bands. Coarse on purpose — see module docstring.
def _weight(gwh: float) -> float:
    if gwh >= 40:
        return 6.5
    if gwh >= 10:
        return 4.0
    return 2.2


def _esc(t: Any) -> str:
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _ortho(points: Sequence[Tuple[float, float]], r: float = CORNER_R) -> str:
    """Right-angled polyline through `points`, with rounded corners."""
    if len(points) < 2:
        return ""
    d = [f"M{points[0][0]:.1f},{points[0][1]:.1f}"]
    for i in range(1, len(points) - 1):
        (x0, y0), (x1, y1), (x2, y2) = points[i - 1], points[i], points[i + 1]
        # Trim the corner by r along each leg, then arc between the trim points.
        dx0, dy0 = x1 - x0, y1 - y0
        dx1, dy1 = x2 - x1, y2 - y1
        l0 = max((dx0 ** 2 + dy0 ** 2) ** 0.5, 1e-6)
        l1 = max((dx1 ** 2 + dy1 ** 2) ** 0.5, 1e-6)
        rr = min(r, l0 / 2, l1 / 2)
        ax, ay = x1 - dx0 / l0 * rr, y1 - dy0 / l0 * rr
        bx, by = x1 + dx1 / l1 * rr, y1 + dy1 / l1 * rr
        d.append(f"L{ax:.1f},{ay:.1f}")
        d.append(f"Q{x1:.1f},{y1:.1f} {bx:.1f},{by:.1f}")
    d.append(f"L{points[-1][0]:.1f},{points[-1][1]:.1f}")
    return " ".join(d)


def _arrow(points: Sequence[Tuple[float, float]], color: str, size: float = 8.0) -> str:
    """Filled triangle at the final point, oriented by the last segment."""
    (xa, ya), (xb, yb) = points[-2], points[-1]
    dx, dy = xb - xa, yb - ya
    n = max((dx ** 2 + dy ** 2) ** 0.5, 1e-6)
    ux, uy = dx / n, dy / n
    px, py = -uy, ux
    p1 = (xb, yb)
    p2 = (xb - ux * size + px * size * 0.58, yb - uy * size + py * size * 0.58)
    p3 = (xb - ux * size - px * size * 0.58, yb - uy * size - py * size * 0.58)
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (p1, p2, p3))
    return f'<polygon points="{pts}" fill="{color}"/>'


def _longest_run(points: Sequence[Tuple[float, float]]) -> Tuple[float, float, bool]:
    """Midpoint of the longest straight segment, and whether it is horizontal."""
    best, mid, horiz = -1.0, (0.0, 0.0), True
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        ln = abs(x1 - x0) + abs(y1 - y0)
        if ln > best:
            best, mid, horiz = ln, ((x0 + x1) / 2, (y0 + y1) / 2), abs(x1 - x0) >= abs(y1 - y0)
    return mid[0], mid[1], horiz


class FlowFigure(NamedTuple):
    svg: str
    document: str
    height: int


def _totals(eb: Dict[str, Any]) -> Dict[str, float]:
    """Pull unambiguous scalars off the balance.

    Driven by the summary fields rather than by summing links: a link key of
    (source, target) is NOT unique — TES emits both a heat link and a TPV
    electricity link to the same consumer once `tes_oversize_factor` > 1.

    Where links ARE summed, sum over the whole set filtered by node id — never
    look up one hard-coded (source, target) pair. A named lookup goes stale
    silently the moment the balance grows a leg: nothing raises, the SVG just
    under-draws. `test_energy_flow_render.py` pins per-source conservation to
    catch exactly that.
    """
    g = 1e3
    ids = {n["index"]: n["id"] for n in eb["nodes"]}
    link = {}
    for lk in eb["links"]:
        key = (ids[lk["source"]], ids[lk["target"]])
        link[key] = link.get(key, 0.0) + lk["value_mwh_yr"] / g

    unit_in: Dict[str, float] = {}
    for (s, t), v in link.items():
        unit_in[t] = unit_in.get(t, 0.0) + v

    # Sum EVERY inbound leg of the store rather than naming one. This read
    # `link[("renewable", "tes")]` alone until 2026-08-09; the balance now also
    # emits a grid leg, and a named lookup would have dropped it from the diagram
    # silently while `re_direct` was derived from a total that no longer matched
    # the links. Derive from the link set so any future source is picked up.
    tes_charge_by_src = {s: v for (s, t), v in link.items() if t == "tes"}
    tes_charge_re = tes_charge_by_src.get("renewable", 0.0)
    tes_charge_grid = tes_charge_by_src.get("grid", 0.0)
    tes_charge = sum(tes_charge_by_src.values())

    # `re_generation_mwh_yr` / `grid_mwh_yr` are GROSS busbar totals — each
    # already contains whatever share of TES charging it supplies. Net it off to
    # get the part serving process units.
    re_direct = eb["re_generation_mwh_yr"] / g - tes_charge_re
    grid = eb["grid_mwh_yr"] / g - tes_charge_grid
    electrified = bool(eb.get("process_heat_electrified"))
    e_heat = eb["supplementary_heat_mwh_yr"] / g

    # Split each electricity supply between the resistive heater and the process
    # units. Both legs come straight off the RE/grid ratio the slider sets — no
    # per-unit allocation is invented here.
    heat_frac = 0.0
    if electrified:
        _elec_total = re_direct + grid
        heat_frac = min(e_heat / _elec_total, 1.0) if _elec_total > 0 else 0.0

    return {
        "re_gen": eb["re_generation_mwh_yr"] / g,
        "grid_gen": eb["grid_mwh_yr"] / g,
        "tes_charge": tes_charge,
        "tes_charge_re": tes_charge_re,
        "tes_charge_grid": tes_charge_grid,
        "re_direct": re_direct,
        "grid": grid,
        "re_to_heat": re_direct * heat_frac,
        "grid_to_heat": grid * heat_frac,
        "re_to_units": re_direct * (1.0 - heat_frac),
        "grid_to_units": grid * (1.0 - heat_frac),
        "suppl": e_heat,
        "electrified": 1.0 if electrified else 0.0,
        "tes_heat": eb["tes_heat_delivered_mwh_yr"] / g,
        "tes_elec": eb["tes_elec_delivered_mwh_yr"] / g,
        "tes_loss": eb["tes_loss_mwh_yr"] / g,
        "waste": eb["waste_heat_recovered_mwh_yr"] / g,
        "dri_topgas": link.get(("dri", "waste_heat"), 0.0),
        "eaf_offgas": link.get(("eaf", "waste_heat"), 0.0),
        "eaf": unit_in.get("eaf", 0.0),
        "mp": unit_in.get("mp", 0.0),
        "dri": unit_in.get("dri", 0.0),
        "feedstock": eb["feedstock_ch4_mwh_yr"] / g,
        "closure": eb["closure_error_pct"],
    }


def energy_flow_svg(eb: Dict[str, Any]) -> str:
    """Render `result['energy_balance']` as a self-contained BFD SVG string."""
    if not eb or not eb.get("links"):
        return ""
    t = _totals(eb)
    P: List[str] = []

    def block(key: str, label: str, value: float | None, fill: str,
              text: str = "#ffffff", sub: str | None = None) -> None:
        x, y, w, h = BLK[key]
        P.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}"/>'
        )
        cy = y + h / 2
        if value is None:
            P.append(
                f'<text x="{x + w / 2}" y="{cy}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="13.5" font-weight="600" fill="{text}">{_esc(label)}</text>'
            )
        else:
            P.append(
                f'<text x="{x + w / 2}" y="{cy - 11}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="13.5" font-weight="600" fill="{text}">{_esc(label)}</text>'
                f'<text x="{x + w / 2}" y="{cy + 9}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="14" font-weight="700" fill="{text}" fill-opacity="0.92" '
                f'style="font-variant-numeric:tabular-nums">{value:,.1f} GWh/yr</text>'
            )
        if sub:
            P.append(
                f'<text x="{x + w / 2}" y="{y + h + 15}" text-anchor="middle" font-size="11" '
                f'fill="{INK_MUTED}">{_esc(sub)}</text>'
            )

    def conn(points: Sequence[Tuple[float, float]], value: float, color: str,
             label: str | None = None, dash: bool = False) -> None:
        w = _weight(value)
        da = ' stroke-dasharray="7 5"' if dash else ""
        P.append(
            f'<path d="{_ortho(points)}" fill="none" stroke="{color}" stroke-width="{w}" '
            f'stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.9"{da}>'
            f"<title>{_esc(label or '')} {value:,.1f} GWh/yr</title></path>"
        )
        P.append(_arrow(points, color))
        mx, my, horiz = _longest_run(points)
        txt = f"{value:,.1f}"
        if horiz:
            tx, ty, anchor = mx, my - w / 2 - 7, "middle"
        else:
            tx, ty, anchor = mx + w / 2 + 7, my, "start"
        P.append(
            f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}" dominant-baseline="central" '
            f'font-size="12" font-weight="600" fill="{INK_2}" '
            f'style="font-variant-numeric:tabular-nums" paint-order="stroke" stroke="{SURFACE}" '
            f'stroke-width="3.5" stroke-linejoin="round">{txt}</text>'
        )

    # ── Canvas ────────────────────────────────────────────────────────────────
    P.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CANVAS_W} {CANVAS_H}" '
        f'width="{CANVAS_W}" height="{CANVAS_H}" role="img" '
        f'aria-label="Integrated system energy block flow diagram" '
        f'style="font-family:system-ui,-apple-system,\'Segoe UI\',sans-serif">'
    )
    P.append(f'<rect width="{CANVAS_W}" height="{CANVAS_H}" fill="{SURFACE}"/>')
    P.append(
        f'<text x="72" y="24" font-size="15" font-weight="700" fill="{INK}">'
        f"Integrated system — delivered energy, GWh/yr</text>"
        f'<text x="72" y="41" font-size="11.5" fill="{INK_MUTED}">'
        f"every internal node balances to within {t['closure']:.2f}% · "
        f"excluding feedstock CH₄ ({t['feedstock']:,.0f} GWh/yr HHV)</text>"
    )

    # ── Process hub (dashed) ──────────────────────────────────────────────────
    hx, hy, hw, hh = BLK["hub"]
    P.append(
        f'<rect x="{hx}" y="{hy}" width="{hw}" height="{hh}" rx="12" fill="#f7f8fa" '
        f'stroke="{HUB_BORDER}" stroke-width="1.5" stroke-dasharray="8 6"/>'
        f'<text x="{hx + 14}" y="{hy + 20}" font-size="11" font-weight="700" '
        f'fill="{INK_MUTED}" letter-spacing="0.7">PROCESS HUB</text>'
        f'<text x="{hx + hw - 14}" y="{hy + 20}" text-anchor="end" font-size="11" '
        f'fill="{INK_MUTED}">Preheat integration &amp; process core</text>'
    )

    # ── Blocks ────────────────────────────────────────────────────────────────
    # Both source blocks show the GROSS meter reading — everything they supply,
    # TES charging included. The netted `re_direct`/`grid` figures drive the
    # connectors below, not the block labels.
    block("renewable", "Renewable generation", t["re_gen"], C_RENEWABLE)
    block("grid", "Grid import", t["grid_gen"], C_GRID)
    # Electric resistive heating is a costed load fed from the same busbar as
    # every other consumer; when the flag is off it reverts to an unattributed,
    # uncosted duty and wears the status colour to say so.
    _electrified = t["electrified"] > 0.5
    _heat_color = C_EHEAT if _electrified else C_UNATTRIBUTED
    block("suppl",
          "Electric process heating" if _electrified else "Supplementary heat",
          t["suppl"], _heat_color,
          sub="resistive · from busbar" if _electrified else "unattributed · uncosted")
    _tes_src = (f"{t['tes_charge_re']:,.1f} RE + {t['tes_charge_grid']:,.1f} grid"
                if t["tes_charge_grid"] > 0 else "all renewable")
    block("tes", "TES (solid graphite)", t["tes_charge"], C_TES,
          sub=f"charged {t['tes_charge']:,.1f} ({_tes_src}) → "
              f"{t['tes_heat']:,.1f} heat + {t['tes_loss']:,.1f} loss")
    block("loss", "TES losses", t["tes_loss"], C_LOSS)
    block("eaf", "EAF", t["eaf"], UNIT_FILL)
    block("mp", "Methane pyrolysis", t["mp"], UNIT_FILL)
    block("dri", "DRI shaft", t["dri"], UNIT_FILL)
    block("recovery", "Recovered waste heat", t["waste"], C_WASTE, text=INK)

    rx, ry, rw, rh = BLK["renewable"]
    gx, gy, gw, gh = BLK["grid"]
    sx, sy, sw, sh = BLK["suppl"]
    tx_, ty_, tw, th = BLK["tes"]
    lx, ly, lw, lh = BLK["loss"]
    ex, ey, ew, eh = BLK["eaf"]
    dx, dy, dw, dh = BLK["dri"]
    cx, cy_, cw, ch = BLK["recovery"]

    # ── Connections ───────────────────────────────────────────────────────────
    # TES charging. Renewable is the only source under the current basis (the
    # store absorbs surplus that would otherwise be curtailed), but the grid leg
    # is drawn whenever the balance emits one rather than assumed away — the
    # previous version hard-coded "renewable only" and would have hidden it.
    if t["tes_charge_re"] > 0:
        conn([(rx + rw, ry + 20), (tx_, ty_ + 24)], t["tes_charge_re"], C_RENEWABLE,
             "Renewable → TES charging")
    if t["tes_charge_grid"] > 0:
        conn([(gx + gw, gy + 10), (286, gy + 10), (286, ty_ + 72), (tx_, ty_ + 72)],
             t["tes_charge_grid"], C_GRID, "Grid → TES charging")

    # Renewable / grid → electric process heating. Split by renewable_fraction,
    # exactly like every other electrical load.
    if _electrified and t["suppl"] > 0:
        if t["re_to_heat"] > 0:
            conn([(rx + rw, ry + 62), (296, ry + 62), (296, sy + 30), (sx, sy + 30)],
                 t["re_to_heat"], C_RENEWABLE, "Renewable → electric process heating")
        if t["grid_to_heat"] > 0:
            conn([(gx + gw, gy + 22), (312, gy + 22), (312, sy + 64), (sx, sy + 64)],
                 t["grid_to_heat"], C_GRID, "Grid → electric process heating")

    # Renewable / grid → hub (electricity for the process units), threaded
    # through the gap between the two converter blocks.
    if t["re_to_units"] > 0:
        conn([(rx + rw, ry + 78), (274, ry + 78), (274, 268), (hx, 268)],
             t["re_to_units"], C_RENEWABLE, "Renewable → unit electricity")
    if t["grid_to_units"] > 0:
        conn([(gx + gw, gy + 50), (262, gy + 50), (262, 456), (hx, 456)],
             t["grid_to_units"], C_GRID, "Grid → unit electricity")

    # Electric process heating → hub (heat)
    if t["suppl"] > 0:
        conn([(sx + sw, sy + 48), (hx, sy + 48)], t["suppl"], _heat_color,
             ("Electric process heating → process preheat" if _electrified
              else "Supplementary heat (uncosted) → process preheat"))

    # TES → hub (process heat)
    if t["tes_heat"] > 0:
        conn([(tx_ + tw, ty_ + 48), (hx, ty_ + 48)], t["tes_heat"], C_TES,
             "TES → process heat")

    # TES → losses, routed over the hub on its own rail.
    if t["tes_loss"] > 0:
        conn([(tx_ + tw * 0.76, ty_), (tx_ + tw * 0.76, RAIL_LOSS_Y),
              (lx + lw / 2, RAIL_LOSS_Y), (lx + lw / 2, ly)],
             t["tes_loss"], C_LOSS, "TES round-trip loss & uncycled charge")

    # EAF off-gas and DRI top-gas down into recovery.
    if t["eaf_offgas"] > 0:
        conn([(ex + ew, ey + 42), (1000, ey + 42), (1000, cy_ + 50), (cx + cw, cy_ + 50)],
             t["eaf_offgas"], C_WASTE, "EAF off-gas → heat recovery")
    if t["dri_topgas"] > 0:
        conn([(dx + dw, dy + 42), (952, dy + 42), (952, cy_ + 22), (cx + cw, cy_ + 22)],
             t["dri_topgas"], C_WASTE, "DRI top-gas → heat recovery")

    # The return loop — the feature the whole layout exists to show.
    if t["waste"] > 0:
        pts = [(cx, cy_ + rh / 2), (30, cy_ + rh / 2), (30, RAIL_RETURN_Y),
               (610, RAIL_RETURN_Y), (610, hy)]
        P.append(
            f'<path d="{_ortho(pts, 22)}" fill="none" stroke="{C_WASTE}" stroke-width="8" '
            f'stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.92">'
            f"<title>Recovered waste heat returned to process preheat: "
            f"{t['waste']:,.1f} GWh/yr</title></path>"
        )
        P.append(_arrow(pts, C_WASTE, 11))
        P.append(
            f'<text x="{(30 + 610) / 2}" y="{RAIL_RETURN_Y - 11}" text-anchor="middle" '
            f'font-size="12.5" font-weight="700" fill="#8a6100" paint-order="stroke" '
            f'stroke="{SURFACE}" stroke-width="4" stroke-linejoin="round">'
            f"Returned to process preheat — {t['waste']:,.1f} GWh/yr</text>"
        )

    # ── Legend ────────────────────────────────────────────────────────────────
    legend = [
        (C_RENEWABLE, "Renewable electricity"), (C_GRID, "Grid electricity"),
        (C_TES, "Heat from storage"), (C_WASTE, "Recovered waste heat"),
        ((C_EHEAT, "Electric process heat") if _electrified
         else (C_UNATTRIBUTED, "Supplementary heat (uncosted)")), (C_LOSS, "Losses"),
    ]
    lgx = 72
    for color, name in legend:
        P.append(
            f'<rect x="{lgx}" y="{CANVAS_H - 40}" width="11" height="11" rx="2.5" fill="{color}"/>'
            f'<text x="{lgx + 17}" y="{CANVAS_H - 34}" font-size="11.5" fill="{INK_2}" '
            f'dominant-baseline="central">{name}</text>'
        )
        lgx += 28 + len(name) * 6.3
    P.append(
        f'<text x="72" y="{CANVAS_H - 14}" font-size="11" fill="{INK_MUTED}">'
        "Line weight is banded (major / medium / minor), not proportional — the model "
        "resolves supply mix and demand mix, not which source serves which unit.</text>"
    )

    P.append("</svg>")
    return "".join(P)


def energy_flow_figure(eb: Dict[str, Any]) -> FlowFigure:
    """Render the balance as a standalone document for `components.v1.html`.

    Must be embedded with `st.components.v1.html`, NOT `st.html`. Streamlit
    sanitises `st.html` through DOMPurify configured `USE_PROFILES: {html: true}`
    — the SVG profile is absent, so an inline `<svg>` subtree is dropped in full
    and the chart renders as nothing at all, with no error.
    """
    svg = energy_flow_svg(eb)
    if not svg:
        return FlowFigure("", "", 0)
    m = re.search(r'viewBox="0 0 [\d.]+ ([\d.]+)"', svg)
    height = int(float(m.group(1))) + 8 if m else CANVAS_H + 8
    document = (
        '<!doctype html><meta charset="utf-8">'
        f"<style>html,body{{margin:0;padding:0;background:{SURFACE};}}"
        f"svg{{display:block;width:100%;max-width:{CANVAS_W}px;height:auto;margin:0 auto}}"
        "</style>" + svg
    )
    return FlowFigure(svg, document, height)
