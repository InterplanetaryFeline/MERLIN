"""The poster's side elevation of the vehicle: the general arrangement, to scale, with a few dimensions.

The hardware is drawn by `schematic_2d.draw_hardware` - the same outline the Drawings tab shows - so the poster
cannot show a different vehicle. What this module adds is the poster's own, sparser annotation: the overall
height, the length of each stage, a bracket per stage naming its diameter, the separation planes, the span or
maximum diameter, a scale bar and a drawing key. Everything is placed in millimetres on the printed page, so the
lettering is the same size whatever the size of the vehicle.
"""
from __future__ import annotations

import math

from matplotlib.patches import Patch, Rectangle

from .. import schematic_2d as s2
from .text import fixed, text_width_mm

FS = 5.6            # annotation size [pt]
MM_PER_PT = 25.4 / 72.0


def z_extent(res):
    """The lowest and highest point of the hardware [m]: the nozzle exits (strap-ons included) and the nose tip."""
    g = res.geometry
    lo = 0.0
    if res.boosters is not None and res.spec.boosters is not None and g.booster_segments:
        lo = min(lo, res.spec.boosters.base_z_offset_m)
        lo = min([lo] + [s.z0 for s in g.booster_segments])
    lo = min([lo] + [s.z0 for s in g.segments])
    return lo, g.total_length


def half_width(res):
    """Half the widest point of the vehicle [m], strap-ons included."""
    g = res.geometry
    return 0.5 * max(g.max_diameter, g.max_span_m or 0.0)


def draw(ax, res, w_mm: float, h_mm: float, theme: dict, annotate: bool = True, key: bool = True) -> dict:
    """Draw the vehicle filling an axes of `w_mm` x `h_mm`. Returns the drawn scale and where the vehicle sits.

    The axes limits are set so one metre is the same number of millimetres in both directions: the vehicle is
    to scale, and its proportions are the model's.
    """
    spec, geom = res.spec, res.geometry
    z_lo, z_hi = z_extent(res)
    xh = half_width(res)
    gut_l, gut_r = (17.0, 17.0) if annotate else (3.0, 3.0)
    top_pad = 3.0
    bot_pad = (17.0 if key else 9.0) if annotate else (10.0 if key else 2.0)
    s = min((h_mm - top_pad - bot_pad) / max(z_hi - z_lo, 1e-6),
            (w_mm - gut_l - gut_r) / max(2 * xh, 1e-6))          # mm per metre
    used_w = gut_l + gut_r + 2 * xh * s
    cx = (w_mm - used_w) / 2 + gut_l + xh * s                       # centreline, mm from the axes' left edge
    used_h = top_pad + bot_pad + (z_hi - z_lo) * s
    base_mm = bot_pad + max(0.0, (h_mm - used_h) / 2)               # nozzle exits, mm above the axes' bottom
    ax.set_xlim(-cx / s, (w_mm - cx) / s)
    ax.set_ylim(z_lo - base_mm / s, z_lo + (h_mm - base_mm) / s)
    ax.set_aspect("auto")
    ax.axis("off")
    m = 1.0 / s                                                     # metres per printed millimetre

    s2.draw_hardware(ax, res, envelope=True)
    # thinner outlines than the screen drawing: at poster scale the 0.8 pt edges fill a narrow upper stage
    for p in ax.patches:
        if p.get_linewidth() > 0.55:
            p.set_linewidth(0.45 if s < 4 else 0.6)
    for ln in ax.lines:
        if ln.get_linewidth() > 0.55:
            ln.set_linewidth(0.45 if s < 4 else 0.6)

    ink, acc = theme["ink"], theme["accent2"]
    if annotate:
        _annotations(ax, res, s, m, xh, z_lo, z_hi, ink, acc, theme)
    if key:
        _key_and_scale(ax, res, s, m, z_lo, base_mm, theme, annotate)
    ax.plot([-xh - 4 * m, xh + 4 * m], [z_lo, z_lo], color=theme["muted"], lw=0.4, ls=(0, (2, 1.5)), zorder=1)
    return {"mm_per_m": s, "centre_mm": cx, "base_mm": base_mm}


def _vtext(ax, x, z0, z1, s, label, short, color, fs=FS, side="center"):
    """A label written along a vertical span, shortened (or left out) if the span is too short to hold it."""
    room = (z1 - z0) * s - 1.0
    for t in (label, short):
        if t and text_width_mm(t, fs) <= room:
            ax.text(x, 0.5 * (z0 + z1), t, rotation=90, ha=side, va="center", fontsize=fs, color=color,
                    zorder=9, bbox=dict(fc="white", ec="none", pad=0.4) if side == "center" else None)
            return True
    return False


def _dim(ax, x, z0, z1, color, lw=0.45, m=0.0):
    """A vertical dimension line with end ticks."""
    ax.plot([x, x], [z0, z1], color=color, lw=lw, zorder=7, solid_capstyle="butt")
    for z in (z0, z1):
        ax.plot([x - 0.9 * m, x + 0.9 * m], [z, z], color=color, lw=lw, zorder=7)


def _annotations(ax, res, s, m, xh, z_lo, z_hi, ink, acc, theme):
    spec, geom = res.spec, res.geometry
    L = geom.total_length
    muted = theme["muted"]
    # ---- left: the overall height and the length of each stage and of the fairing
    x_all = -xh - 13.5 * m
    _dim(ax, x_all, z_lo, L, ink, lw=0.6, m=m)
    _vtext(ax, x_all, z_lo, L, s, f"OVERALL HEIGHT  {fixed(L - z_lo, 2)} m", f"{fixed(L - z_lo, 2)} m", ink,
           fs=FS + 0.6)
    for x_w in (z_lo, L):                               # witness lines out to the body
        ax.plot([x_all, -xh - 1.0 * m], [x_w, x_w], color=muted, lw=0.25, zorder=6)
    x_st = -xh - 6.5 * m
    spans = [(geom.stage_base_z[sr.index], geom.stage_top_z[sr.index], sr.length_m, f"S{sr.index}")
             for sr in res.stages]
    if geom.fairing_base_z is not None:
        spans.append((geom.fairing_base_z, L, L - geom.fairing_base_z, "fairing"))
    for z0, z1, length, tag in spans:
        _dim(ax, x_st, z0, z1, acc, m=m)
        _vtext(ax, x_st, z0, z1, s, f"{tag}  {fixed(length, 2)} m", f"{fixed(length, 2)} m", acc)
    # ---- right: a bracket per stage, with its diameter, and the fairing's
    x_br = xh + 2.5 * m
    blocks = [(geom.stage_base_z[sr.index], geom.stage_top_z[sr.index],
               f"STAGE {sr.index}  Ø {fixed(spec.stages[sr.index - 1].diameter_m, 2)} m",
               f"S{sr.index}  Ø {fixed(spec.stages[sr.index - 1].diameter_m, 2)} m", f"S{sr.index}")
              for sr in res.stages]
    if geom.fairing_base_z is not None:
        d = spec.fairing.diameter_m
        blocks.append((geom.fairing_base_z, L, f"FAIRING  Ø {fixed(d, 2)} m", f"Ø {fixed(d, 2)} m", ""))
    for z0, z1, lab, short, tiny in blocks:
        g = 0.35 * m
        ax.plot([x_br, x_br + 1.2 * m, x_br + 1.2 * m, x_br], [z0 + g, z0 + g, z1 - g, z1 - g], color=ink, lw=0.45,
                zorder=7)
        if not _vtext(ax, x_br + 2.4 * m, z0, z1, s, lab, short, ink, side="left"):
            _vtext(ax, x_br + 2.4 * m, z0, z1, s, tiny, None, ink, side="left")
    # ---- separation planes
    for sr in res.stages[:-1]:
        z = geom.stage_top_z[sr.index]
        d = spec.stages[sr.index - 1].diameter_m
        ax.plot([-0.5 * d - 1.5 * m, 0.5 * d + 1.5 * m], [z, z], color=theme["highlight"], lw=0.5,
                ls=(0, (3, 1.5)), zorder=8)
    # ---- across the base: the span over the strap-ons, or the maximum diameter
    y = z_lo - 4.5 * m
    if res.boosters is not None and geom.max_span_m:
        half = 0.5 * geom.max_span_m
        label = f"SPAN  {fixed(geom.max_span_m, 2)} m   ·   {res.boosters.n_total} × {res.boosters.name}"
    else:
        half = 0.5 * geom.max_diameter
        label = f"MAX DIAMETER  Ø {fixed(geom.max_diameter, 2)} m"
    ax.plot([-half, half], [y, y], color=ink, lw=0.45, zorder=7)
    for x in (-half, half):
        ax.plot([x, x], [y - 0.9 * m, y + 0.9 * m], color=ink, lw=0.45, zorder=7)
    ax.text(0.0, y - 1.4 * m, label, ha="center", va="top", fontsize=FS, color=ink, zorder=9)


def _nice(x):
    """The largest of 1, 2, 5 x 10^k not above x."""
    if x <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(x))
    return max(f * e for f in (1, 2, 5) if f * e <= x)


def _key_and_scale(ax, res, s, m, z_lo, base_mm, theme, annotate):
    """A scale bar and a key to the fills, in the strip under the vehicle."""
    x0, x1 = ax.get_xlim()
    y = z_lo - (base_mm - 3.0) * m                      # 3 mm above the axes' bottom edge
    # scale bar, at the left
    bar = _nice(14.0 * m)
    xb = x0 + 2.0 * m
    for k in range(2):
        ax.add_patch(Rectangle((xb + k * bar / 2, y), bar / 2, 0.9 * m, fc=theme["ink"] if k == 0 else "white",
                               ec=theme["ink"], lw=0.35, zorder=9))
    ax.text(xb, y + 1.5 * m, "0", fontsize=FS - 0.6, ha="center", va="bottom", color=theme["ink"])
    ax.text(xb + bar, y + 1.5 * m, f"{bar:g} m", fontsize=FS - 0.6, ha="center", va="bottom", color=theme["ink"])
    # fills key, at the right
    kinds = []
    if any(sr.stage_type == "liquid" for sr in res.stages) or (res.boosters and res.boosters.kind == "liquid"):
        kinds += [("tank_fuel", "fuel"), ("tank_oxidizer", "oxidiser")]
    if any(sr.stage_type == "solid" for sr in res.stages) or (res.boosters and res.boosters.kind == "solid"):
        kinds += [("tank_grain" if any(sr.stage_type == "solid" for sr in res.stages) else "booster_case",
                   "solid motor")]
    kinds += [("interstage", "structure")]
    xk = x1 - 2.0 * m
    for col, lab in reversed(kinds):
        w = text_width_mm(lab, FS - 0.6) * m
        ax.text(xk, y + 0.45 * m, lab, fontsize=FS - 0.6, ha="right", va="center", color=theme["ink"], zorder=9)
        xk -= w + 0.6 * m
        ax.add_patch(Rectangle((xk - 1.8 * m, y), 1.8 * m, 0.9 * m, fc=s2.COL[col], ec=theme["ink"], lw=0.3,
                               zorder=9))
        xk -= 3.4 * m
