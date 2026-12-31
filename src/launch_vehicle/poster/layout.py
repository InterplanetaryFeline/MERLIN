"""Arrange the vehicle poster on an A4 portrait page.

The page is laid out in millimetres. Every block draws into axes of its own, each tagged with the rectangle it
owns on the page, so `export.check_layout` can prove afterwards that no lettering left its block or the page.

    header band     the name, what the vehicle is, the headline numbers
    mission         a paragraph built from the configuration (or the user's own text)
    body            left: the side elevation, to scale.  right: characteristics, propulsion, capability, ascent
    bottom strip    the lift-off mass by part, and the ascent and orbit figures
    footer          version, design file, configuration identifier, date, units, the conceptual-result caveat
"""
from __future__ import annotations

import datetime as _dt

from matplotlib.figure import Figure

from . import illustration, plots
from .text import DASH, entered, fit, fixed, kg, kn, latitude, mission_paragraph, orbit_short, sig, subtitle, \
    text_width_mm, wrap

PAGE_SIZES = {"A4": (210.0, 297.0)}
MARGIN = 10.0

THEMES = {
    "navy": {"label": "Blueprint navy", "header_bg": "#13294b", "header_fg": "#ffffff", "header_sub": "#b9c8dd",
             "accent": "#1f3864", "accent2": "#2b6cb0", "highlight": "#b42318", "ink": "#16202b",
             "muted": "#5f6e7d", "rule": "#c5d0dc", "panel": "#f2f5f9"},
    "graphite": {"label": "Graphite and amber", "header_bg": "#24272c", "header_fg": "#ffffff",
                 "header_sub": "#c9ccd1", "accent": "#2f3338", "accent2": "#c4561d", "highlight": "#b42318",
                 "ink": "#1d2024", "muted": "#62676e", "rule": "#cfd2d6", "panel": "#f4f4f5"},
    "light": {"label": "Print (light header)", "header_bg": "#ffffff", "header_fg": "#13294b",
              "header_sub": "#4a5b70", "accent": "#13294b", "accent2": "#2b6cb0", "highlight": "#b42318",
              "ink": "#16202b", "muted": "#5f6e7d", "rule": "#c5d0dc", "panel": "#f2f5f9"},
}
BLOCKS = {"specs": "Vehicle characteristics", "propulsion": "Propulsion", "capability": "Payload capability",
          "trajectory": "Ascent trajectory", "mass": "Mass at lift-off", "flight": "Ascent and orbit figures"}
DEFAULTS = {"title": "", "description": "", "theme": "navy", "capability": "altitude", "trajectory": "downrange",
            "annotations": True, "blocks": {k: True for k in BLOCKS}, "page": "A4"}


def options(given: dict | None) -> dict:
    """The poster options with every gap filled and every unknown value replaced by its default."""
    g = dict(given or {})
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    for k in ("title", "description"):
        if isinstance(g.get(k), str):
            out[k] = g[k].strip()
    if g.get("theme") in THEMES:
        out["theme"] = g["theme"]
    if g.get("capability") in plots.CAPABILITY_KINDS:
        out["capability"] = g["capability"]
    if g.get("trajectory") in plots.TRAJECTORY_KINDS:
        out["trajectory"] = g["trajectory"]
    if "annotations" in g:
        out["annotations"] = bool(g["annotations"])
    for k, v in (g.get("blocks") or {}).items():
        if k in BLOCKS:
            out["blocks"][k] = bool(v)
    if g.get("page") in PAGE_SIZES:
        out["page"] = g["page"]
    return out


def unknown(given: dict | None) -> str | None:
    """What in the poster options sent is not a poster option, in words, or None. options() fills such gaps with the
    defaults, which the API answered with a default poster and no word: theme 'neon' and page 'A9' (review round 42,
    N3). The page offers only the listed values, so this speaks to an API caller."""
    g = dict(given or {})
    allowed = {"theme": THEMES, "capability": plots.CAPABILITY_KINDS, "trajectory": plots.TRAJECTORY_KINDS, "page": PAGE_SIZES}
    for k, v in g.items():
        if k in allowed:
            if v not in allowed[k]:
                return f"poster option {k} is {v!r}: it is one of {', '.join(map(str, allowed[k]))}"
        elif k == "blocks":
            bad = [b for b in (v or {}) if b not in BLOCKS] if isinstance(v, dict) else ["(not a table of blocks)"]
            if bad:
                return f"poster block {bad[0]} is not one: the blocks are {', '.join(BLOCKS)}"
        elif k not in DEFAULTS:
            return f"{k!r} is not a poster option: they are {', '.join(DEFAULTS)}"
    return None


class Page:
    """Millimetre coordinates on the figure, measured from the top-left corner of the page."""

    def __init__(self, fig, w_mm, h_mm, theme):
        self.fig, self.W, self.H, self.t = fig, w_mm, h_mm, theme
        self.blocks = []

    def _rect(self, x, y, w, h):
        return [x / self.W, 1.0 - (y + h) / self.H, w / self.W, h / self.H]

    def axes(self, x, y, w, h, block, owner=None, **kw):
        """Plot axes at a rectangle. `owner` is the block rectangle its lettering must stay inside."""
        ax = self.fig.add_axes(self._rect(x, y, w, h), **kw)
        ax._poster_block = (block, owner or (x, y, w, h))
        return ax

    def frame(self, x, y, w, h, block):
        """Invisible axes over a block, in millimetres with y running down, for its text and rules."""
        ax = self.axes(x, y, w, h, block)
        ax.set_xlim(0, w)
        ax.set_ylim(h, 0)
        ax.axis("off")
        ax.patch.set_alpha(0)
        self.blocks.append({"name": block, "rect": (x, y, w, h)})
        return ax

    def heading(self, ax, text, w):
        ax.text(0, 0.3, text.upper(), fontsize=6.4, fontweight="bold", color=self.t["accent2"], va="top")
        ax.plot([0, w], [4.1, 4.1], color=self.t["rule"], lw=0.5)

    def note(self, ax, x, y, text, w, size=5.4):
        """A muted note, wrapped to the width it is given. Returns the height it took [mm]."""
        lines = wrap(text, w, size)
        for i, ln in enumerate(lines):
            ax.text(x, y + i * size * 0.3528 * 1.35, ln, fontsize=size, color=self.t["muted"], va="top",
                    style="italic")
        return len(lines) * size * 0.3528 * 1.35


def build(d, res, opts: dict | None = None, generated: _dt.date | None = None):
    """Lay the poster out. `d` is `data.collect(...)`; `res` the sized result the illustration is drawn from.
    Returns the matplotlib Figure (not attached to pyplot, so nothing accumulates between requests)."""
    o = options(opts)
    t = THEMES[o["theme"]]
    W, H = PAGE_SIZES[o["page"]]
    fig = Figure(figsize=(W / 25.4, H / 25.4))
    fig.patch.set_facecolor("white")
    pg = Page(fig, W, H, t)
    on = o["blocks"]

    _header(pg, d, o)
    y = 37.0
    y += _mission(pg, d, o, y) + 3.5

    foot_top = H - 11.0
    strip = on["mass"] or on["flight"]
    strip_h = 43.0
    body_bottom = foot_top - 3.0 - (strip_h + 4.0 if strip else 0.0)
    xl, wl = MARGIN, 63.0
    xr = MARGIN + wl + 6.0
    wr = W - MARGIN - xr
    _vehicle(pg, res, xl, y, wl, body_bottom - y, o)
    _right_column(pg, d, xr, y, wr, body_bottom - y, o)
    if strip:
        ys = body_bottom + 4.0
        if on["mass"] and on["flight"]:
            wm = 88.0
            _mass(pg, d, MARGIN, ys, wm, strip_h)
            _flight(pg, d, MARGIN + wm + 6.0, ys, W - 2 * MARGIN - wm - 6.0, strip_h)
        elif on["mass"]:
            _mass(pg, d, MARGIN, ys, W - 2 * MARGIN, strip_h)
        else:
            _flight(pg, d, MARGIN, ys, W - 2 * MARGIN, strip_h)
    _footer(pg, d, foot_top, generated or _dt.date.today())
    fig._poster_blocks = pg.blocks
    fig._poster_options = o
    return fig


# ------------------------------------------------------------------------------------------------ header
def _header(pg, d, o):
    t, W = pg.t, pg.W
    hb = 33.0
    ax = pg.frame(0, 0, W, hb, "header")
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((0, 0), W, hb, fc=t["header_bg"], ec="none", zorder=0))
    ax.add_patch(Rectangle((0, hb - 1.0), W, 1.0, fc=t["accent2"], ec="none", zorder=1))
    ax.text(MARGIN, 5.0, "MERLIN   ·   LAUNCH VEHICLE DESIGN SHEET", fontsize=5.8, fontweight="bold",
            color=t["header_sub"], va="top")
    title = o["title"] or d.name
    size = 24.0
    while size > 11 and text_width_mm(title, size, "bold") > 128:
        size -= 0.5
    ax.text(MARGIN, 10.0, fit(title, 128, size, "bold"), fontsize=size, fontweight="bold", color=t["header_fg"],
            va="top")
    ax.text(MARGIN, 21.2, fit(subtitle(d), 128, 7.2), fontsize=7.2, color=t["header_fg"], va="top")
    if d.yaml_description:
        ax.text(MARGIN, 25.6, fit(d.yaml_description, 128, 6.0), fontsize=6.0, color=t["header_sub"], va="top",
                style="italic")
    # the three numbers someone asks first
    o_ = d.mission["orbit"]
    kp = [("PAYLOAD", f"{entered(d.mission['payload_kg'])} kg", orbit_short(o_)),
          ("LIFT-OFF MASS", kg(d.masses["glom_kg"]), f"T/W {d.masses['liftoff_tw']:.2f} at lift-off"),
          ("HEIGHT", f"{fixed(d.geometry['height_m'], 2)} m",
           f"Ø {fixed(d.geometry['max_diameter_m'], 2)} m max diameter")]
    x0 = 146.0
    ax.plot([x0 - 3.0, x0 - 3.0], [5.0, hb - 4.0], color=t["header_sub"], lw=0.35, alpha=0.7)
    for i, (lab, val, sub) in enumerate(kp):
        yy = 4.6 + i * 9.0
        ax.text(x0, yy, lab, fontsize=4.9, fontweight="bold", color=t["header_sub"], va="top")
        ax.text(x0, yy + 2.3, val, fontsize=9.0, fontweight="bold", color=t["header_fg"], va="top")
        ax.text(W - MARGIN, yy + 3.3, fit(sub, 26, 4.9), fontsize=4.9, color=t["header_sub"], va="top",
                ha="right")
    if not d.converged:
        ax.text(W - MARGIN, 1.3, "SIZING DID NOT CONVERGE", fontsize=5.6, fontweight="bold", color="white",
                va="top", ha="right", bbox=dict(fc=t["highlight"], ec="none", pad=1.2))


def _mission(pg, d, o, y):
    t, W = pg.t, pg.W
    text = o["description"] or mission_paragraph(d)
    size = 6.9
    xw = W - 2 * MARGIN - 22.0
    lines = wrap(text, xw, size)
    while len(lines) > 5 and size > 5.6:
        size -= 0.3
        lines = wrap(text, xw, size)
    lines = lines[:6]
    lh = size * 0.3528 * 1.42
    h = max(8.0, len(lines) * lh + 1.0)
    ax = pg.frame(MARGIN, y, W - 2 * MARGIN, h, "mission")
    ax.text(0, 0.2, "MISSION", fontsize=6.4, fontweight="bold", color=t["accent2"], va="top")
    ax.plot([19.0, 19.0], [0.2, h - 0.6], color=t["accent2"], lw=0.8)
    for i, ln in enumerate(lines):
        ax.text(22.0, i * lh, ln, fontsize=size, color=t["ink"], va="top")
    return h


# ------------------------------------------------------------------------------------------------ vehicle
def _vehicle(pg, res, x, y, w, h, o):
    ax = pg.frame(x, y, w, h, "vehicle")
    pg.heading(ax, "General arrangement · to scale", w)
    ax.add_patch(__import__("matplotlib.patches", fromlist=["Rectangle"]).Rectangle(
        (0, 5.5), w, h - 5.5, fc=pg.t["panel"], ec="none", zorder=0))
    vax = pg.axes(x, y + 6.0, w, h - 6.0, "vehicle", owner=(x, y, w, h))
    vax.patch.set_alpha(0)
    illustration.draw(vax, res, w, h - 6.0, pg.t, annotate=o["annotations"], key=True)


# ------------------------------------------------------------------------------------------------ right column
def _spec_rows(d):
    g, m, ms, perf = d.geometry, d.mission, d.masses, d.performance
    nst = len(g["stages"])
    b = next((r for r in d.propulsion if r["label"] == "Boosters"), None)
    general = [("Overall height", f"{fixed(g['height_m'], 2)} m"),
               ("Maximum diameter", f"Ø {fixed(g['max_diameter_m'], 2)} m")]
    if g.get("span_m"):
        general.append(("Span over strap-ons", f"{fixed(g['span_m'], 2)} m"))
    general += [("Stages", f"{nst}" + (f" + {b['n']} strap-on boosters" if b else "")),
                ("Gross lift-off mass", kg(ms["glom_kg"])),
                ("Dry mass, all stages" + (" and boosters" if b else ""), kg(ms["dry_kg"])),
                ("Propellant loaded", kg(ms["propellant_kg"]))]
    if g.get("fairing_length_m"):
        general.append(("Payload fairing", f"Ø {fixed(g['fairing_diameter_m'], 2)} × "
                                           f"{fixed(g['fairing_length_m'], 2)} m"))
    general.append(("Fairing mass", kg(ms["fairing_kg"])))
    site = ("air launch" if m.get("air_launch") else
            f"{m['site']} ({latitude(m.get('site_latitude_deg'))})" if m.get("site") else
            f"latitude {latitude(m.get('site_latitude_deg'))}")
    perf_rows = [("Nominal payload", f"{entered(m['payload_kg'])} kg"),
                 ("Target orbit", orbit_short(m["orbit"])),
                 ("Launch site", site)]
    if perf.get("gto") and m["orbit"].get("type") != "GTO":
        gt = perf["gto"]
        perf_rows.append((f"To GTO {fixed(gt['perigee_km'], 0)} × {fixed(gt['apogee_km'], 0)} km",
                          kg(gt["payload_kg"])))
    perf_rows += [("Δv required (mission budget)", f"{sig(m['dv_required_mps'])} m/s"),
                  ("Δv provided (ideal, all stages)", f"{sig(m['dv_achieved_mps'])} m/s"),
                  ("Payload fraction", f"{100 * ms['payload_fraction']:.2f} %" if ms["payload_fraction"] else DASH),
                  ("Lift-off thrust", f"{kn(ms['liftoff_thrust_N'])} kN"),
                  ("Lift-off thrust-to-weight", f"{ms['liftoff_tw']:.2f}")]
    f = d.flight
    if f.get("margin_mps") is not None:
        perf_rows.append(("Speed margin at orbit (flown)", f"{f['margin_mps']:+,.0f} m/s"))
    return general, perf_rows


def _specs_height(d):
    g, p = _spec_rows(d)
    return 5.2 + 3.6 + max(len(g), len(p)) * 3.35 + 0.6


def _specs(pg, d, x, y, w, h):
    t = pg.t
    ax = pg.frame(x, y, w, h, "specs")
    pg.heading(ax, "Vehicle characteristics", w)
    general, perf = _spec_rows(d)
    cw = (w - 6.0) / 2
    for k, (title, rows) in enumerate((("General", general), ("Performance", perf))):
        x0 = k * (cw + 6.0)
        ax.text(x0, 5.6, title.upper(), fontsize=5.0, fontweight="bold", color=t["muted"], va="top")
        for i, (lab, val) in enumerate(rows):
            yy = 9.0 + i * 3.35
            # the label keeps its words; a long value (a launch site's full name) gives way instead
            lw = min(text_width_mm(lab, 5.6), 0.62 * cw)
            val = fit(val, cw - lw - 2.0, 5.9, "bold")
            vw = text_width_mm(val, 5.9, "bold")
            ax.text(x0, yy, fit(lab, cw - vw - 2.0, 5.6), fontsize=5.6, color=t["muted"], va="top")
            ax.text(x0 + cw, yy, val, fontsize=5.9, fontweight="bold", color=t["ink"], va="top", ha="right")
            ax.plot([x0, x0 + cw], [yy + 2.95, yy + 2.95], color=t["rule"], lw=0.25)


PROP_COLS = [("Stage", 13.0, "left"), ("Propellant", 16.0, "left"), ("Engine", 31.0, "left"),
             ("Thrust [kN]\nSL / vac", 19.0, "right"), ("Isp [s]\nSL / vac", 14.0, "right"),
             ("O/F", 7.0, "right"), ("Pc [bar]", 9.0, "right"), ("Burn [s]", 9.0, "right")]


def _propulsion_height(d):
    return 5.2 + 6.0 + len(d.propulsion) * 6.0 + 4.0


def _propulsion(pg, d, x, y, w, h):
    t = pg.t
    ax = pg.frame(x, y, w, h, "propulsion")
    pg.heading(ax, "Propulsion", w)
    scale = w / sum(c[1] for c in PROP_COLS)
    xs, cx = [], 0.0
    for _name, cw, al in PROP_COLS:
        xs.append((cx, cw * scale, al))
        cx += cw * scale
    for (name, _cw, _al), (x0, cw, al) in zip(PROP_COLS, xs):
        ax.text(x0 + (cw - 0.8 if al == "right" else 0), 5.5, name, fontsize=4.9, fontweight="bold",
                color=t["muted"], va="top", ha=al, linespacing=1.15)
    ax.plot([0, w], [10.6, 10.6], color=t["ink"], lw=0.4)
    for i, r in enumerate(d.propulsion):
        yy = 11.4 + i * 6.0
        if i % 2 == 0:
            from matplotlib.patches import Rectangle
            ax.add_patch(Rectangle((0, yy - 0.6), w, 6.0, fc=t["panel"], ec="none", zorder=0))
        unit = "motor" if r["kind"] == "solid" else "engine"
        detail = f"{r['n']} × " + (f"{kn(r['thrust_vac_each_N'])} kN vac" if r["thrust_vac_each_N"] else unit)
        if r["label"] == "Boosters":
            detail = f"{r['n']} strap-ons, {kn(r['thrust_vac_each_N'])} kN vac each"
        elif r.get("cycle"):
            detail += f" · {r['cycle']}"
        sl = kn(r["thrust_sl_N"]) if r["thrust_sl_N"] else DASH
        isl = fixed(r["isp_sl_s"], 0) if r["isp_sl_s"] else DASH
        cells = [(r["label"], None), (r["propellant"], r["kind"]), (r["engine"], detail),
                 (f"{sl} / {kn(r['thrust_vac_N'])}", None), (f"{isl} / {fixed(r['isp_vac_s'], 0)}", None),
                 (fixed(r["of_ratio"], 2) if r["of_ratio"] else DASH, None),
                 (fixed(r["pc_bar"], 0) if r["pc_bar"] else DASH, None), (fixed(r["burn_s"], 0), None)]
        for (main, sub), (x0, cw, al) in zip(cells, xs):
            xa = x0 + (cw - 0.8 if al == "right" else 0)
            bold = "bold" if main == r["label"] else "normal"
            ax.text(xa, yy, fit(str(main), cw - 1.2, 5.7, bold), fontsize=5.7, fontweight=bold, color=t["ink"],
                    va="top", ha=al)
            if sub:
                ax.text(xa, yy + 2.5, fit(str(sub), cw - 1.2, 4.7), fontsize=4.7, color=t["muted"], va="top",
                        ha=al)
    yb = 11.4 + len(d.propulsion) * 6.0
    ax.plot([0, w], [yb - 0.6, yb - 0.6], color=t["ink"], lw=0.4)
    eff = ", ".join(f"{r['label'].replace('Stage ', 'S')} {fixed(r['isp_eff_s'], 0)} s" for r in d.propulsion)
    ax.text(0, yb + 0.2, fit(f"Thrust is the stage total. SL = sea level, vac = vacuum. Effective Isp used in the "
                             f"sizing: {eff}.", w, 4.8), fontsize=4.8, color=t["muted"], va="top", style="italic")


def _right_column(pg, d, x, y, w, h, o):
    on = o["blocks"]
    cur = y
    if on["specs"]:
        hs = _specs_height(d)
        _specs(pg, d, x, cur, w, hs)
        cur += hs + 3.0
    if on["propulsion"]:
        hp = _propulsion_height(d)
        _propulsion(pg, d, x, cur, w, hp)
        cur += hp + 3.0
    plots_on = [k for k in ("capability", "trajectory") if on[k]]
    if not plots_on:
        return
    room = y + h - cur - 3.0 * (len(plots_on) - 1)
    # a plot with nothing to draw keeps only the room its note needs; the other plot takes the rest
    empty = {"capability": not d.capability, "trajectory": d.trajectory is None}
    small = 17.0
    n_full = sum(1 for k in plots_on if not empty[k])
    full = (room - small * (len(plots_on) - n_full)) / n_full if n_full else small
    for k in plots_on:
        hh = small if empty[k] else full
        (_capability if k == "capability" else _trajectory)(pg, d, x, cur, w, hh, o)
        cur += hh + 3.0


def _plot_axes(pg, x, y, w, h, block, n, right=2.0):
    """`n` plot axes side by side inside a block, leaving room for the heading, the tick labels and a caption."""
    left, top, bottom, gap = 10.5, 9.4, 10.5, 12.0 + right
    pw = (w - left - right - gap * (n - 1)) / n
    return [pg.axes(x + left + i * (pw + gap), y + top, pw, h - top - bottom, block, owner=(x, y, w, h))
            for i in range(n)]


def _capability(pg, d, x, y, w, h, o):
    ax = pg.frame(x, y, w, h, "capability")
    pg.heading(ax, "Payload capability", w)
    if not d.capability:
        pg.note(ax, 0, 6.0, f"Not available. {d.capability_note} 'Run missing analyses' on the Vehicle Poster "
                            f"tab adds it.", w)
        return
    kinds = ["altitude", "inclination"] if o["capability"] == "both" else [o["capability"]]
    kinds = [k for k in kinds if d.capability.get("vs_" + k)]
    if not kinds:
        pg.note(ax, 0, 6.0, "Not available: the capability analysis has no curve of this kind.", w)
        return
    for a, k in zip(_plot_axes(pg, x, y, w, h, "capability", len(kinds)), kinds):
        plots.capability(a, d.capability, k, pg.t)
    pt = d.performance.get("design_point_kg")
    cap = "★ design point. The sized vehicle with its stages held fixed; orbits it cannot reach are left out."
    if pt is not None:
        cap += f" At the design orbit: {sig(pt)} kg."
    pg.note(ax, 0, h - 4.2, fit(cap, w, 4.8), w, size=4.8)


def _trajectory(pg, d, x, y, w, h, o):
    ax = pg.frame(x, y, w, h, "trajectory")
    pg.heading(ax, "Ascent trajectory", w)
    tr = d.trajectory
    if tr is None:
        pg.note(ax, 0, 6.0, f"Not available. {d.trajectory_note} 'Run missing analyses' on the Vehicle Poster "
                            f"tab adds it.", w)
        return
    kinds = ["downrange", "time"] if o["trajectory"] == "both" else [o["trajectory"]]
    right = 9.0 if "time" in kinds else 2.0
    for a, k in zip(_plot_axes(pg, x, y, w, h, "trajectory", len(kinds), right=right), kinds):
        if k == "time":
            b = plots.trajectory_time(a, tr, pg.t)
            b._poster_block = ("trajectory", (x, y, w, h))
        else:
            plots.trajectory_downrange(a, tr, pg.t)
    f = d.flight
    cap = ("" if tr.converged else "The ascent does not close; the closest attempt is shown. ")
    cap += ("◆ max q. " if "downrange" in kinds else "")
    cap += (f"First cutoff at t = {fixed(f['cutoff_t_s'], 0)} s, {fixed(f['cutoff_h_km'], 0)} km, "
            f"{sig(f['cutoff_v_mps'])} m/s.")
    if tr.second_burn_dv_mps:
        cap += (f" Coast and a second burn of {sig(tr.second_burn_dv_mps, 3)} m/s, ending "
                f"{fixed(f['end_t_s'] / 60.0, 0)} min after lift-off.")
    pg.note(ax, 0, h - 4.2, fit(cap, w, 4.8), w, size=4.8)


# ------------------------------------------------------------------------------------------------ bottom strip
def _mass(pg, d, x, y, w, h):
    t = pg.t
    ax = pg.frame(x, y, w, h, "mass")
    pg.heading(ax, "Mass at lift-off", w)
    rows = list(reversed(d.mass_rows))
    a = pg.axes(x + 21.0, y + 6.0, w - 21.0 - 27.0, h - 6.0 - 6.5, "mass", owner=(x, y, w, h))
    a.patch.set_alpha(0)
    ys = list(range(len(rows)))
    a.barh(ys, [r["prop_kg"] for r in rows], color=t["accent2"], height=0.62, lw=0)
    a.barh(ys, [r["dry_kg"] for r in rows], left=[r["prop_kg"] for r in rows], height=0.62, lw=0,
           color=[t["highlight"] if r.get("payload") else "#9aa5b1" for r in rows])
    top = max(r["total_kg"] for r in rows) or 1.0
    a.set_xlim(0, top * 1.02)
    a.set_ylim(-0.6, len(rows) - 0.4)
    a.set_yticks(ys)
    a.set_yticklabels([r["label"] for r in rows], fontsize=5.4, color=t["ink"])
    a.set_xticks([])
    for side in ("top", "right", "bottom"):
        a.spines[side].set_visible(False)
    a.spines["left"].set_linewidth(0.4)
    a.spines["left"].set_color(t["muted"])
    a.tick_params(axis="y", length=0, pad=2)
    g = d.masses["glom_kg"]
    for yy, r in zip(ys, rows):
        a.annotate(f"{kg(r['total_kg'])}  {100 * r['total_kg'] / g:4.1f} %", (r["total_kg"], yy),
                   textcoords="offset points", xytext=(2.5, 0), va="center", fontsize=5.0, color=t["ink"],
                   annotation_clip=False)
    ms = d.masses
    stg = [r for r in d.mass_rows if r.get("s") is not None]
    line = (f"Blue: propellant, grey: dry mass. Payload fraction {100 * ms['payload_fraction']:.2f} %. Structural "
            f"factor s (S1" + (f"–S{len(stg)}" if len(stg) > 1 else "") + "): "
            + ", ".join(f"{r['s']:.3f}" for r in stg) + ".")
    ax.text(0, h - 4.3, fit(line, w, 4.8), fontsize=4.8, color=t["muted"], va="top")


def _tile(ax, t, x, y, w, label, value, sub):
    ax.text(x, y, fit(label.upper(), w - 1.0, 4.6, "bold"), fontsize=4.6, fontweight="bold", color=t["muted"],
            va="top")
    size = 8.6
    while size > 6.0 and text_width_mm(value, size, "bold") > w - 1.5:
        size -= 0.2
    ax.text(x, y + 2.4, fit(value, w - 1.5, size, "bold"), fontsize=size, fontweight="bold", color=t["accent"],
            va="top")
    for i, ln in enumerate(wrap(sub, w - 1.8, 4.7)[:2] if sub else []):
        ax.text(x, y + 6.5 + i * 2.1, ln, fontsize=4.7, color=t["muted"], va="top")


def _flight(pg, d, x, y, w, h):
    t = pg.t
    ax = pg.frame(x, y, w, h, "flight")
    pg.heading(ax, "Ascent and orbit", w)
    f, ms = d.flight, d.masses
    tiles = []
    if f:
        done = f["converged"]
        tiles += [("Max q", f"{f['max_q_kPa']:.1f} kPa",
                   f"dynamic pressure, at t = {f['max_q_t_s']:.0f} s, Mach {f['max_q_mach']:.2f}, "
                   f"{f['max_q_h_km']:.1f} km"),
                  ("Max acceleration", f"{f['max_accel_g']:.2f} g", "flown ascent"),
                  ("First cutoff" if done else "End of the attempt", f"{fixed(f['cutoff_t_s'], 0)} s",
                   f"{fixed(f['cutoff_h_km'], 0)} km, {sig(f['cutoff_v_mps'])} m/s")]
        if done and f.get("orbit_perigee_km") is not None:
            tiles.append(("Orbit reached", f"{fixed(f['orbit_perigee_km'], 0)} × {fixed(f['orbit_apogee_km'], 0)} km",
                          "perigee × apogee altitude"))
        if done:
            tiles.append(("Time to orbit", f"{fixed(f['end_t_s'] / 60.0, 1)} min", "lift-off to the last cutoff"))
        tiles.append(("Ascent losses", f"{sig(f['losses_mps'], 3)} m/s",
                      f"gravity {sig(f['gravity_loss_mps'], 3)}, drag {sig(f['drag_loss_mps'], 2)}, "
                      f"steering {sig(f['steering_loss_mps'], 2)} m/s"))
        if done and f.get("propellant_left_kg") is not None:
            tiles.append(("Propellant left", kg(f["propellant_left_kg"], 3), "in the last stage, at orbit"))
    burn = sum(r["burn_s"] for r in d.propulsion if r["label"] != "Boosters")
    tiles.append(("Lift-off T/W", f"{ms['liftoff_tw']:.2f}", f"{kn(ms['liftoff_thrust_N'])} kN at lift-off"))
    if not f:
        tiles.append(("Burn time, all stages", f"{fixed(burn, 0)} s", "sum of the stage burn times (sizing)"))
    tiles = tiles[:8]
    cols = 4
    tw = w / cols
    for i, (lab, val, sub) in enumerate(tiles):
        r, c = divmod(i, cols)
        _tile(ax, t, c * tw, 6.2 + r * 13.6, tw, lab, val, sub)
    if f.get("headline"):
        ax.text(0, h - 4.3, fit(f["headline"], w, 4.8), fontsize=4.8, color=t["muted"], va="top", style="italic")
    elif not f:
        pg.note(ax, 0, h - 8.0, f"Ascent figures not available. {d.trajectory_note}", w, size=4.8)


# ------------------------------------------------------------------------------------------------ footer
def _footer(pg, d, y, date):
    t, W = pg.t, pg.W
    ax = pg.frame(MARGIN, y, W - 2 * MARGIN, 9.0, "footer")
    w = W - 2 * MARGIN
    ax.plot([0, w], [0.6, 0.6], color=t["rule"], lw=0.5)
    left1 = f"MERLIN v{d.version} · Mass Estimation Relationships for Launch vehicle Initial sizing"
    right1 = " · ".join(x for x in (f"design {d.design_file}" if d.design_file else None,
                                    f"configuration {d.config_id}" if d.config_id else None,
                                    f"generated {date.isoformat()}") if x)
    left2 = ("Conceptual sizing result. Not a flight, manufacturing or performance guarantee." +
             (f" {len(d.issues['errors'])} error(s) in the design checks." if d.issues.get("errors") else ""))
    right2 = "SI units: kg, m, s, kN · SL = sea level, vac = vacuum · masses at lift-off"
    ax.text(0, 2.0, fit(left1, w * 0.48, 5.0, "bold"), fontsize=5.0, fontweight="bold", color=t["ink"], va="top")
    ax.text(w, 2.0, fit(right1, w * 0.5, 5.0), fontsize=5.0, color=t["ink"], va="top", ha="right")
    ax.text(0, 5.2, fit(left2, w * 0.55, 4.8), fontsize=4.8,
            color=t["highlight"] if d.issues.get("errors") else t["muted"], va="top")
    ax.text(w, 5.2, fit(right2, w * 0.43, 4.8), fontsize=4.8, color=t["muted"], va="top", ha="right")
