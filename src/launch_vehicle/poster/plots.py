"""The poster's plots: the payload capability and the ascent, drawn by the same functions as the result tabs.

`charts.plot_capability_vs_altitude`, `charts.plot_capability_vs_inclination` and `charts.plot_ground_track`
draw the Capability and Trajectory tabs' charts; the poster calls them on its own, smaller axes with the
lettering scaled down, so a curve on the poster is the curve on the tab. The one plot drawn here that the tabs do
not have in this form is altitude and speed against time, from the same flown history.
"""
from __future__ import annotations

import re

from .. import charts

K = 0.6             # lettering and marker scale against the tabs' charts (10 pt titles -> 6 pt)

CAPABILITY_KINDS = {"altitude": "Payload against orbit altitude",
                    "inclination": "Payload against inclination",
                    "both": "Altitude and inclination"}
TRAJECTORY_KINDS = {"downrange": "Altitude against downrange",
                    "time": "Altitude and speed against time",
                    "both": "Downrange and time"}


def style(ax, theme, title=None):
    """Thin, quiet axes in the poster's ink colour."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.45)
        ax.spines[side].set_color(theme["muted"])
    ax.tick_params(labelsize=5.4, width=0.4, length=2.2, pad=1.5, colors=theme["ink"])
    ax.xaxis.label.set_size(5.8)
    ax.yaxis.label.set_size(5.8)
    ax.xaxis.labelpad = 1.5
    ax.yaxis.labelpad = 1.5
    ax.grid(alpha=0.35, lw=0.3)
    if title is not None:
        ax.set_title("")                                   # the shared chart's own centred title
        ax.set_title(title, fontsize=6.2, color=theme["ink"], loc="left", pad=2.5)


def capability(ax, curves: dict, kind: str, theme: dict):
    """One capability plot: 'altitude' (payload against circular-orbit altitude, one curve per inclination) or
    'inclination' (payload against inclination at the design altitude)."""
    if kind == "inclination":
        vi = curves["vs_inclination"]
        charts.plot_capability_vs_inclination(ax, vi, k=K)
        style(ax, theme, f"Payload vs inclination at {vi['altitude_km']:.0f} km")
    else:
        va = curves["vs_altitude"]
        charts.plot_capability_vs_altitude(ax, va, k=K, legend=False)
        style(ax, theme, f"Payload vs circular-orbit altitude ({va['orbit_type']})")
        leg = ax.legend(fontsize=4.9, frameon=True, framealpha=0.9, borderpad=0.35, labelspacing=0.25,
                        handlelength=1.6, handletextpad=0.4, loc="best")
        leg.get_frame().set_linewidth(0.3)
    ax.yaxis.set_major_formatter(_thousands())


def event_label(name: str):
    """A flight event's name as short as the poster's plot needs, or None to leave it off.

    The strap-on phases carry their whole description ('stage 1 Parallel burn: core + 4 x P120C (ground-lit)
    burnout'); on a plot 115 mm wide that runs into the next label. The pitch kick is a detail of the guidance."""
    if "kick" in name or "steering" in name:
        return None
    m = re.match(r"stage (\d+) .*:.*burnout", name)
    if m:
        return "strap-on burnout"
    m = re.match(r"stage (\d+) .*alone burnout", name)
    if m:
        return f"stage {m.group(1)} burnout"
    return name.replace(" jettison", " jett.")


def trajectory_downrange(ax, tr, theme: dict):
    """Altitude against downrange to the first cutoff, with the flight events marked."""
    charts.plot_ground_track(ax, tr, k=K, color=theme["accent"], rename=event_label)
    n = charts.ascent_samples(tr)
    end = "first cutoff" if tr.converged else "end of the flight shown"
    style(ax, theme, f"Altitude vs downrange to the {end}")
    # max-q on the track as well: where the airframe is worked hardest
    i = min(range(n), key=lambda j: abs(tr.t_s[j] - tr.max_q_t_s))
    ax.plot([tr.x_m[i] / 1e3], [tr.h_m[i] / 1e3], marker="D", ms=2.6, color=theme["accent2"], zorder=6, ls="none")
    # the shared chart leaves wide margins for its labels on every side; the labels are written to the right of
    # their markers (to the left near the right edge), so the track can start at the origin here
    xmax = max(x / 1e3 for x in tr.x_m[:n])
    hmax = max(h / 1e3 for h in tr.h_m[:n])
    ax.set_xlim(left=-0.03 * xmax)
    ax.set_ylim(bottom=-0.04 * hmax)
    ax.xaxis.set_major_formatter(_thousands())


def trajectory_time(ax, tr, theme: dict):
    """Altitude and speed against time to the first cutoff, with the stage events as ticks along the top."""
    n = charts.ascent_samples(tr)
    t = tr.t_s[:n]
    ax.plot(t, [h / 1e3 for h in tr.h_m[:n]], color=theme["accent"], lw=1.0)
    ax.set_xlabel("time from lift-off [s]")
    ax.set_ylabel("altitude [km]", color=theme["accent"])
    b = ax.twinx()
    b.plot(t, [v / 1e3 for v in tr.v_mps[:n]], color=theme["accent2"], lw=1.0)
    b.set_ylabel("speed [km/s]", color=theme["accent2"])
    style(ax, theme, "Altitude and speed vs time")
    b.tick_params(labelsize=5.4, width=0.4, length=2.2, pad=1.5, colors=theme["accent2"])
    b.yaxis.label.set_size(5.8)
    b.yaxis.labelpad = 1.5
    for side in ("top", "left", "bottom"):
        b.spines[side].set_visible(False)
    b.spines["right"].set_linewidth(0.45)
    b.spines["right"].set_color(theme["muted"])
    ax.tick_params(axis="y", colors=theme["accent"])
    b.set_ylim(bottom=0)
    ax.set_ylim(bottom=0)
    seen = []
    for e in tr.events:
        if e["t_s"] > tr.burnout_t_s + 1e-6 or not any(w in e["name"] for w in ("burnout", "cutoff", "fairing")):
            continue
        if any(abs(e["t_s"] - s) < 0.03 * max(t[-1], 1.0) for s in seen):
            continue
        seen.append(e["t_s"])
        ax.axvline(e["t_s"], color=theme["highlight"], lw=0.4, ls=(0, (2, 1.5)), zorder=1)
    return b


def _thousands():
    from matplotlib.ticker import FuncFormatter
    return FuncFormatter(lambda v, _p: f"{v:,.0f}")
