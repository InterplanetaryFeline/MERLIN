"""Number formatting and the poster's sentences, written from `PosterData` and nothing else.

Masses and thrusts are quoted to four significant figures: the sizing is a conceptual estimate, and a lift-off
mass printed to the kilogram claims a precision the method does not have. Inputs the user typed (the payload)
are quoted as they were entered.
"""
from __future__ import annotations

import math

DASH = "–"


def sig(x, n: int = 4, max_decimals: int = 6) -> str:
    """`x` rounded to `n` significant figures, with thousands separators: 397246 -> '397,200'."""
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return DASH
    if x == 0:
        return "0"
    digits = min(n - int(math.floor(math.log10(abs(x)))) - 1, max_decimals)
    v = round(x, digits)
    return f"{v:,.{max(digits, 0)}f}"


def fixed(x, nd: int = 1) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return DASH
    return f"{x:,.{nd}f}"


def kg(x, n: int = 4) -> str:
    """A mass: four significant figures, and never finer than a kilogram above 10 kg."""
    return DASH if x is None else f"{sig(x, n, 0 if abs(x) >= 10 else 1)} kg"


def entered(x) -> str:
    """A value the user typed, quoted as typed: 10000.0 -> '10,000', 1234.5 -> '1,234.5'."""
    if x is None:
        return DASH
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.6g}"


def kn(x_newton, n: int = 4) -> str:
    return DASH if x_newton is None else sig(x_newton / 1e3, n)


def orbit_phrase(o: dict) -> str:
    """'a 400 km circular low Earth orbit' / 'a 185 x 35,786 km geostationary transfer orbit'."""
    hp, ha = o.get("perigee_km"), o.get("apogee_km")
    name = o.get("name") or "orbit"
    if hp is None:
        return f"{_a(name)} {name}"
    if ha is None or abs(ha - hp) < 0.5:
        return f"a {fixed(hp, 0)} km circular {name}"
    return f"a {fixed(hp, 0)} × {fixed(ha, 0)} km {name}"


def _a(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


def orbit_short(o: dict) -> str:
    """'LEO 400 km, 28.5°' for the specification table."""
    hp, ha, inc = o.get("perigee_km"), o.get("apogee_km"), o.get("inclination_deg")
    alt = DASH if hp is None else (f"{fixed(hp, 0)} km" if ha is None or abs(ha - hp) < 0.5
                                   else f"{fixed(hp, 0)} × {fixed(ha, 0)} km")
    return f"{o.get('type') or ''} {alt}" + (f", i = {inc:.1f}°" if inc is not None else "")


def latitude(lat) -> str:
    return DASH if lat is None else f"{abs(lat):.1f}° {'N' if lat >= 0 else 'S'}"


def stage_phrase(d) -> str:
    """One sentence on how the vehicle is powered, stage by stage, from the propulsion rows."""
    parts = []
    for r in d.propulsion:
        if r["label"] == "Boosters":
            continue
        eng = f"{r['n']} {'motor' if r['kind'] == 'solid' else 'engine'}{'s' if r['n'] != 1 else ''}"
        parts.append(f"stage {r['label'].split()[-1]} burns {r['propellant']} in {eng}")
    b = next((r for r in d.propulsion if r["label"] == "Boosters"), None)
    s = "; ".join(parts)
    if b:
        s += f"; {b['n']} {b['engine']} boosters burn {b['propellant']} alongside stage 1"
    return (s[:1].upper() + s[1:] + ".") if s else ""


def mission_paragraph(d) -> str:
    """The nominal mission in a few sentences, built from the configuration and the sized result."""
    m = d.mission
    o = m["orbit"]
    inc = o.get("inclination_deg")
    where = ""
    if m.get("air_launch"):
        where = ", air-launched from a carrier aircraft"
    elif m.get("site"):
        where = f", launched from {m['site']} ({latitude(m.get('site_latitude_deg'))})"
    elif m.get("site_latitude_deg") is not None:
        where = f", launched from a site at {latitude(m.get('site_latitude_deg'))}"
    s = (f"{d.name} is a {d.architecture[0].lower() + d.architecture[1:]}, sized to deliver a "
         f"{entered(m['payload_kg'])} kg payload to {orbit_phrase(o)}"
         + (f" inclined at {inc:.1f}°" if inc is not None else "") + f"{where}. ")
    s += stage_phrase(d) + " "
    s += (f"It lifts off at {kg(d.masses['glom_kg'])} with a thrust-to-weight ratio of "
          f"{d.masses['liftoff_tw']:.2f}, and the stages together provide "
          f"{sig(m['dv_achieved_mps'], 4)} m/s of ideal velocity against the {sig(m['dv_required_mps'], 4)} m/s "
          f"the mission budget requires.")
    return s


def subtitle(d) -> str:
    """The line under the title: what the vehicle is, and its propellants."""
    return f"{d.architecture} · {d.propellant_summary}"


def text_width_mm(text: str, font_pt: float, weight: str = "normal", family: str = "DejaVu Sans") -> float:
    """The printed width of `text` in millimetres, measured from the font's own glyph outlines."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextToPath
    w, _h, _d = TextToPath().get_text_width_height_descent(
        text, FontProperties(family=family, size=font_pt, weight=weight), ismath=False)
    # 1.5 % over the outline width: the renderer's extent includes the side bearings the outline leaves out
    return 1.015 * w * 25.4 / 72.0


def wrap(text: str, width_mm: float, font_pt: float, weight: str = "normal") -> list:
    """Break `text` into lines no wider than `width_mm` at `font_pt`, measured rather than estimated."""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split():
            trial = f"{cur} {w}" if cur else w
            if cur and text_width_mm(trial, font_pt, weight) > width_mm:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        lines.append(cur)
    return lines


def fit(text: str, width_mm: float, font_pt: float, weight: str = "normal") -> str:
    """`text`, shortened with an ellipsis if it would be wider than `width_mm`."""
    if text_width_mm(text, font_pt, weight) <= width_mm:
        return text
    while text and text_width_mm(text + "…", font_pt, weight) > width_mm:
        text = text[:-1]
    return text.rstrip() + "…"
