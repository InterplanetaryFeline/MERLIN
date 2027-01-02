"""Input validation (hard errors) and result checks (engineering warnings / infeasibility flags)."""
from __future__ import annotations
import math
import re
from dataclasses import dataclass


class InputError(ValueError):
    """Hard input error: the model cannot be assessed."""


@dataclass
class Issue:
    level: str        # ERROR | WARNING | INFO
    code: str
    message: str
    #: The input this is about, as a dotted path, where the check knows it. The GUI turns it into a "go to
    #: this field" button; `options` become one-click fixes. Both optional: a check that cannot name one
    #: input - a sum that does not add up, a combination that is wrong as a whole - leaves them empty
    #: rather than pointing somewhere misleading.
    field: str | None = None
    options: list | None = None

    def __str__(self):
        return f"[{self.level}] {self.code}: {self.message}"


TANK_METHODS = ("akin_propellant_mass", "akin_volume", "pressure_vessel", "mass_fraction", "user_mass")

#: Every casing-mass method validate_spec accepts: Edberg & Costa's four, plus the published stage-level
#: regressions of solid_inert (R18). Kept here rather than spelled out so a relation added to that
#: module becomes selectable without a second edit - and so the GUI dropdown and this check cannot drift.
from . import solid_inert as _solid_inert                    # noqa: E402
from . import solid_motor as sm                              # noqa: E402
from .units import G0                                        # noqa: E402
CASING_METHODS = ("book_steel", "book_composite", "mass_fraction", "user_mass", _solid_inert.IN_RANGE) + tuple(_solid_inert.RELATIONS)

#: Engine mass methods. `mer_calibrated` applies the R20 correction factor measured in engine_db.mer_check().
ENGINE_MASS_METHODS = ("mer", "mer_calibrated", "user")


def _db_hint(engine, field) -> str:
    """Say so when a value is missing because the engine-database row genuinely does not have it."""
    if getattr(engine, "db_entry", None):
        return (f" (the database entry '{engine.db_entry}' does not give {field}, and the tool does not invent "
                f"one)")
    return ""


def _up(x, step=0.1):
    """`x` rounded up to the next `step`, for a limit that the length then fits under."""
    import math
    return round(math.ceil(x / step - 1e-9) * step, 6)


def _known_cycles():
    """The liquid power cycles the engine database names; empty if it cannot be read (then nothing is refused)."""
    try:
        from .engine_db import cycles
        return {c for c in cycles() if c != "solid"}
    except Exception:
        return set()


def _cycle_band(cycle):
    try:
        from .engine_db import cycle_pressure_band_Pa
        return cycle_pressure_band_Pa(cycle)
    except Exception:                       # a missing or unreadable database must not break validation
        return None


def _num(v) -> str:
    """Format a database value for a message. Engine rows carry propellant NAMES as well as numbers."""
    try:
        return f"{float(v):,.4g}"
    except (TypeError, ValueError):
        return f"'{v}'"


#: Tank mass methods that actually read the tank material. The others are mass-estimating relationships in
#: the propellant mass or the tank volume, and the material they are paired with changes nothing.
MATERIAL_AWARE_TANK_METHODS = ("pressure_vessel",)


def _check_tank_material_is_used(spec, out: list, W) -> None:
    """Say so when a stage names a tank material that its own mass method ignores.

    Choosing stainless over aluminium and watching the lift-off mass move by 0.004 % looks like a broken
    tool. It is not: `akin_propellant_mass` and the other relationships are fitted to flown tanks and are
    functions of propellant mass or tank volume alone, so the material never enters. Only `pressure_vessel`
    sizes a wall from the material's allowable stress and density. Nothing here is wrong enough to refuse,
    but a user comparing materials needs to be told which of the two situations they are in.
    """
    guilty = []
    for st in spec.stages:
        tk = getattr(st, "tank", None)
        if st.is_solid or tk is None:
            continue
        mm = getattr(tk, "mass_method", None)
        methods = set(mm.values()) if isinstance(mm, dict) else ({mm} if mm else set())
        if methods and not (methods & set(MATERIAL_AWARE_TANK_METHODS)):
            guilty.append((st.index, getattr(getattr(tk, "material", None), "name", "?"),
                           ", ".join(sorted(methods))))
    if not guilty:
        return
    where = "; ".join(f"stage {i} ({mat}, {meth})" for i, mat, meth in guilty)
    # This warning already says exactly what to change, so it may as well change it. It is the one almost
    # every design carries, and "set the tank mass method to pressure_vessel on those stages" is six clicks
    # through a folded section for someone comparing materials - which is precisely the user this warning
    # exists for. One option per tank role per guilty stage, so the Checks tab can offer them as buttons.
    first = guilty[0][0]
    opts = []
    for i, _mat, _meth in guilty:
        for role in ("fuel", "oxidizer"):
            opts.append({"label": f"Size stage {i}'s {role} tank from the material",
                         "path": f"stages[{i - 1}].tank.mass_method_{role}", "value": "pressure_vessel",
                         "note": "the pressure-vessel method sizes the wall from this material's allowable "
                                 "stress and density, so the material choice then changes the mass"})
    # INFO, not a warning: 521 of 597 converged designs in the 2026-12-23 review carried it, the untouched default among
    # them, and a design that warns about itself teaches the user to skip warnings. It matters to someone comparing
    # materials, and they find it on the Checks tab with its buttons.
    out.append(Issue("INFO", "MATUNUSED",
      f"the tank material is not used by the tank mass method on {where}. Those methods are relationships "
      f"fitted to flown tanks, in propellant mass or tank volume, so changing the material will not change "
      f"the mass. Set the tank mass method to 'pressure_vessel' on those stages to size the wall from this "
      f"material's allowable stress and density. The material is still used by the shell stress and "
      f"buckling study, which reads it directly.",
      f"stages[{first - 1}].tank.mass_method_fuel", opts[:6]))


def _check_cryogen_insulation(spec, W) -> None:
    """A cryogenic propellant in a tank the design does not insulate.

    Whether a tank is insulated is a switch on the STAGE (tank.insulated_fuel / insulated_oxidizer), not a property
    of what is in it. So a stage switched from RP-1 to liquid hydrogen or methane - a shipped one, or one of your
    own - kept its uninsulated fuel tank and came out lighter by the insulation it would carry, with nothing said.
    Some flown tanks are bare (a LOX tank kept short of boil-off by its fill sequence, for instance), so this warns
    and offers the switch rather than refusing.
    """
    for st in spec.stages:
        tk = getattr(st, "tank", None)
        if st.is_solid or tk is None:
            continue
        for role, name in (("fuel", st.fuel), ("oxidizer", st.oxidizer)):
            ps = (spec.propellants or {}).get(name)
            if ps is None or not ps.boiling_K or ps.boiling_K >= tk.load_temperature_K:
                continue
            if (tk.insulated or {}).get(role) or not ps.insulation_kg_m2:
                continue
            path = f"stages[{st.index - 1}].tank.insulated_{role}"
            W("TANKINSUL",
              f"stage {st.index}: the {role} is {name}, which boils at {ps.boiling_K:.0f} K, but its tank is not "
              f"insulated, so the {ps.insulation_kg_m2:.2f} kg/m^2 of insulation the library gives for it is left off. "
              f"Insulate the tank, or leave it bare only if the real tank is.", field=path,
              options=[{"label": f"Insulate stage {st.index}'s {role} tank", "path": path, "value": True,
                        "note": f"adds {name}'s insulation areal mass over the tank's outer surface"}])


def _check_insulation_unused(spec, out: list) -> None:
    """An insulated tank whose propellant has no insulation figure: the switch adds nothing, and says so. The first
    2026-12-23 review found "Insulate the fuel tank" changing nothing on the default design, which is RP-1 (0 kg/m^2 in
    the library: Edberg & Costa Table 8.6 lists none). INFO: nothing is wrong, the switch just has no effect."""
    for st in spec.stages:
        tk = getattr(st, "tank", None)
        if st.is_solid or tk is None:
            continue
        for role, name in (("fuel", st.fuel), ("oxidizer", st.oxidizer)):
            ps = (spec.propellants or {}).get(name)
            if ps is None or not (tk.insulated or {}).get(role) or ps.insulation_kg_m2:
                continue
            out.append(Issue("INFO", "INSULNONE",
                             f"stage {st.index}: the {role} tank is insulated, but the propellant library gives {name} "
                             f"no insulation (0 kg/m^2), so insulating it adds no mass. Give {name} an insulation "
                             f"figure in your library if its tank should carry some.",
                             f"stages[{st.index - 1}].tank.insulated_{role}"))


def _check_tank_method_inputs(spec, out: list, E) -> None:
    """A tank mass method whose own input is missing must not quietly size the tank at zero.

    `user_mass` and `mass_fraction` each need a number the user supplies. Both default to 0.0, so selecting
    one without filling it in produced a tank of no mass at all - a vehicle several percent light, with
    nothing said. The methods are selectable in the GUI, so this is reachable in two clicks.
    """
    for st in spec.stages:
        tk = getattr(st, "tank", None)
        if st.is_solid or tk is None:
            continue
        mm = getattr(tk, "mass_method", None) or {}
        for role, method in (mm.items() if isinstance(mm, dict) else ()):
            prop_name = st.fuel if role == "fuel" else st.oxidizer
            ps = (getattr(spec, "propellants", None) or {}).get(prop_name)
            here = f"stages[{st.index - 1}].tank.mass_method_{role}"
            ways = [{"label": f"Size stage {st.index}'s {role} tank by volume (Table 8.7)", "path": here,
                     "value": "akin_volume", "note": "the volume relation needs no coefficient for this propellant"},
                    {"label": f"Size stage {st.index}'s {role} tank as a pressure vessel", "path": here,
                     "value": "pressure_vessel",
                     "note": "the wall is sized from the tank pressure and the material's allowable stress"}]
            if method == "akin_propellant_mass" and ps is not None:
                if getattr(ps, "tank_mer_per_kg", None) is None:
                    E("TANKMER",
                      f"stage {st.index}: the propellant-mass tank relation (Table 8.6) has no coefficient for "
                      f"{prop_name}, so the {role} tank cannot be sized by it. The propellant library carries "
                      f"one for {', '.join(sorted(n for n, q in spec.propellants.items() if getattr(q, 'tank_mer_per_kg', None) is not None))} only. "
                      f"A propellant of your own can carry one: its tank coefficient (tank_mer_per_kg) in the library.",
                      field=here, options=ways)
                elif getattr(ps, "tank_mer_ref_density", None):
                    dev = abs(ps.density_kg_m3 - ps.tank_mer_ref_density) / ps.tank_mer_ref_density
                    tol = ((getattr(spec, "mer", None) or {}).get("tank_mer_density_tolerance")
                           if isinstance(getattr(spec, "mer", None), dict) else None)
                    if tol is not None and dev > tol:
                        E("TANKMER",
                          f"stage {st.index}: the density of {prop_name} is {dev:.0%} away from the density the "
                          f"propellant-mass tank relation (Table 8.6) was fitted at, so it does not apply to the "
                          f"{role} tank.", field=here, options=ways)
            if method == "user_mass" and not (tk.user_mass_kg or {}).get(role):
                E("TANKUSER",
                  f"stage {st.index} sizes its {role} tank by 'user_mass' but no mass is given, which would "
                  f"make that tank weigh nothing. Type a mass in tank.user_mass_{role}_kg, or choose "
                  f"another tank mass method.", field=f"stages[{st.index - 1}].tank.user_mass_{role}_kg",
                  options=[_set(f"Size the {role} tank by its volume (Table 8.7)",
                                f"stages[{st.index - 1}].tank.mass_method_{role}", "akin_volume",
                                "Edberg & Costa's relation for a tank of any storable propellant or LH2, from its volume")])
            if method == "mass_fraction" and not (tk.mass_fraction or {}).get(role):
                E("TANKFRAC",
                  f"stage {st.index} sizes its {role} tank by 'mass_fraction' but the fraction is zero, "
                  f"which would make that tank weigh nothing. Set tank.mass_fraction_{role}, or choose "
                  f"another tank mass method.", field=f"stages[{st.index - 1}].tank.mass_fraction_{role}",
                  options=[_set(f"Size the {role} tank by its volume (Table 8.7)",
                                f"stages[{st.index - 1}].tank.mass_method_{role}", "akin_volume",
                                "Edberg & Costa's relation for a tank of any storable propellant or LH2, from its volume")])


def _check_launch_site(spec, out: list, W) -> None:
    """Record the named launch site in the report, and say what its latitude allows.

    The GUI enforces the inclination floor as the user picks a site, but a design run from the command line
    gets no such help, and the report is where a reader checks what the run assumed. So: one INFO line naming
    the site, its floor and the azimuth the mission actually needs - and a WARNING if the design's own latitude
    disagrees with the site it claims to fly from, which is a copy-paste mistake nothing else would catch.
    """
    note = getattr(spec, "launch_site_note", None)
    if not note:
        return
    from .launch_sites import inclination_check
    # the latitude IN FORCE, which is the design's own whenever it states one - never the library's, or the
    # line would quote a latitude the run did not use
    lat = spec.mission["site_latitude_deg"]
    chk = inclination_check(spec.mission["inclination_deg"], lat)
    where = f"{note['entry']}" + (f" ({note['country']})" if note.get("country") else "")
    out.append(Issue("INFO", "SITE",
                     f"launch site: {where}, flown at latitude {abs(lat):.4f} deg. "
                     + chk["note"].rstrip(". ") + ". Source: " + (note.get("source") or "launch site library")))
    mm = note.get("mismatch")
    if mm:
        W("SITELAT",
          f"the design flies from {note['entry']}, whose latitude is {mm['library']:.4f} deg, but states "
          f"{mm['design']:.4f} deg - a difference of {abs(mm['delta_deg']):.4f} deg. The design's own value "
          f"has been used, as it always is; check which of the two is the one you meant")


#: the highest perigee taken as a low Earth orbit: ASSUMED, the usual upper edge of LEO (2,000 km)
LEO_MAX_PERIGEE_M = 2_000e3
#: the lowest perigee taken as an orbit: ASSUMED, the usual working edge of space for orbits (below it drag brings a
#: satellite down within a few revolutions); an input check, not a method of Edberg & Costa's
MIN_PERIGEE_M = 120e3


def _reach_lat(spec, lat) -> float:
    """The latitude to offer for one past the pole: the pole itself only when the orbit is polar; otherwise the highest
    latitude from which a direct ascent reaches its inclination. "Set the latitude to 90 deg" was offered for a 28.5 deg
    orbit and refused once sized (review round 45, F4)."""
    i = spec.mission.get("inclination_deg")
    top = 90.0 if not isinstance(i, (int, float)) else min(90.0, float(i) if float(i) <= 90.0 else 180.0 - float(i))
    return math.copysign(round(top, 1), float(lat))


def _float_or_nan(v) -> float:
    """A number typed as text read as the number, and anything else as NaN, which every range check refuses: 'low' for the
    de-orbit perigee answered a bare ValueError (review round 64, M2)."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def _set(label, path, value, note=None):
    """One one-click fix: set `path` to `value`. Every refusal offers one wherever a value can be worked out (owner's
    standing rule, 2026-12-09); where none can, the field is named so the page offers "Go to" and "Put back"."""
    o = {"label": label, "path": path, "value": value}
    if note:
        o["note"] = note
    return o


def _go(label, field, note=None):
    """A way out that is a control to use rather than a value to set (the stage count, a library pick)."""
    o = {"label": label, "field": field}
    if note:
        o["note"] = note
    return o


#: the highest drag coefficient a constant or table drag model may give. Assumed, and generous: a launch vehicle's Cd
#: is about 0.2-1.5; a flat plate's is 1.2-2. A Cd of 1e10 sized and then the orbit check had no verdict and the GMAT
#: export raised IndexError (review/REVIEW_9.md A2); a column in the wrong units is caught too
CD_MAX = 10.0


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


_SHIPPED = {}
#: the densest propellant a design may name: the densest in the library is about 1,950 kg/m^3 (a solid); assumed, and
#: generous. LOX at 1e9 kg/m^3 was refused only by a tank relation, as "87719198 % away" (review/REVIEW_11.md B2)
DENSITY_MAX = 5000.0


def _shipped(section, name, key):
    """The shipped library's value (config/engineering_assumptions.yaml), for a fix that puts it back; None if absent."""
    if not _SHIPPED:
        try:
            import os
            import yaml
            from .paths import ROOT
            with open(os.path.join(ROOT, "config", "engineering_assumptions.yaml"), encoding="utf-8") as fh:
                _SHIPPED.update(yaml.safe_load(fh) or {})
        except Exception:
            _SHIPPED["_failed"] = True
    leaf = ((_SHIPPED.get(section) or {}).get(name) or {}).get(key)
    v = leaf.get("v") if isinstance(leaf, dict) else leaf
    try:
        v = float(v)                      # safe_load reads 250.0e6 (no exponent sign) as text
    except (TypeError, ValueError):
        return None
    return v if _finite(v) else None


def _check_library(spec, E) -> None:
    """Library values the stages use are numbers above 0: a density, an allowable stress, a material density. 'abc' gave
    a raw TypeError, and a density of 0 or -1 a tank-relation warning about being '100 % away' (review/REVIEW_10.md
    A1). The fix puts the shipped value back where there is one."""
    used = set()
    for st in spec.stages:
        for k in ("fuel", "oxidizer", "propellant"):
            if getattr(st, k, None):
                used.add(getattr(st, k))
    if spec.boosters is not None:
        for k in ("fuel", "oxidizer"):
            if getattr(spec.boosters, k, None):
                used.add(getattr(spec.boosters, k))
    for name in sorted(used):
        p = (spec.propellants or {}).get(name)
        v = getattr(p, "density_kg_m3", None) if p is not None else None
        if p is not None and not (_finite(v) and 0 < v <= DENSITY_MAX):
            path = f"propellants.{name}.density_kg_m3"
            ship = _shipped("propellants", name, "density_kg_m3")
            E("LIBVAL", f"the density of {name} is {v!r}: a propellant's density is a number above 0 and at most "
                        f"{DENSITY_MAX:,.0f} kg/m^3", field=path,
              options=[_set(f"Put back the shipped {ship:g} kg/m^3", path, ship)] if ship else None)
        # the propellant's other numbers: 'abc' for the insulation or the tank relation's reference density answered a bare
        # TypeError, and True was read as 1 (review round 66, M3 and M4)
        for key in ("boiling_K", "insulation_kg_m2", "tank_mer_per_kg", "tank_mer_ref_density"):
            v = getattr(p, key, None) if p is not None else None
            if p is None or v is None or _finite(v):
                continue
            path = f"propellants.{name}.{key}"
            ship = _shipped("propellants", name, key)
            E("LIBVAL", f"{path} is {v!r}: it is a number", field=path,
              options=[_set(f"Put back the shipped {ship:g}", path, ship)] if _finite(ship) else None)
    seen = set()
    for st in spec.stages:
        mat = getattr(getattr(st, "tank", None), "material", None)
        if mat is None or mat.name in seen:
            continue
        seen.add(mat.name)
        _shipped("tank_materials", "", "")                      # loads the shipped library once
        # the spec keeps the material's label; its library key is the one whose label it is (or the label itself)
        key0 = next((k for k, v in (_SHIPPED.get("tank_materials") or {}).items()
                     if isinstance(v, dict) and (v.get("name") or {}).get("v") == mat.name), mat.name)
        je = getattr(mat, "joint_efficiency", None)
        if not (_finite(je) and 0 < je <= 1):
            path = f"tank_materials.{key0}.joint_efficiency"
            ship = _shipped("tank_materials", key0, "joint_efficiency")
            E("LIBVAL", f"the joint efficiency of the tank material {mat.name} is {je!r}: it is above 0 and at most 1 (a "
                        "weld is never stronger than the plate)", field=path,
              options=[_set(f"Put back the shipped {ship:g}", path, ship)] if ship else None)
        for key, what, units, lo in (("sigma_allow_Pa", "allowable stress", "Pa", 0.0), ("rho_kg_m3", "density", "kg/m^3", 0.0),
                                     ("safety_factor", "safety factor", "", 1.0)):
            v = getattr(mat, key, None)
            if not (_finite(v) and (v >= lo if lo else v > 0)):
                path = f"tank_materials.{key0}.{key}"
                ship = _shipped("tank_materials", key0, key)
                E("LIBVAL", f"the {what} of the tank material {mat.name} is {v!r}: it is "
                            + ("1 or more (below 1 the wall is thinner than the load needs)" if lo else
                               f"a number above 0, in {units}"),
                  field=path, options=[_set("Put back the shipped " + (f"{ship / 1e6:g} MPa" if units == "Pa" else
                                                                      f"{ship:g} {units}".strip()), path, ship)] if ship else None)


def _check_solid_and_combination_library(spec, E) -> None:
    """The solid propellants the solid stages and strap-ons burn: a density above 0 and at most DENSITY_MAX
    (review/REVIEW_11.md B2: -5 sized without a word). And the reference Isp of a combination a stage names: a number
    above 0 ('x' sized without a word)."""
    used = {st.propellant for st in spec.stages if getattr(st, "is_solid", False) and getattr(st, "propellant", None)}
    if spec.boosters is not None and spec.boosters.kind == "solid" and spec.boosters.propellant:
        used.add(spec.boosters.propellant)
    for name in sorted(used):
        p = (spec.solid_propellants or {}).get(name)
        v = getattr(p, "density_kg_m3", None) if p is not None else None
        if p is not None and not (_finite(v) and 0 < v <= DENSITY_MAX):
            path = f"solid_propellants.{name}.density_kg_m3"
            ship = _shipped("solid_propellants", name, "density_kg_m3")
            E("LIBVAL", f"the density of the solid propellant {name} is {v!r}: it is a number above 0 and at most "
                        f"{DENSITY_MAX:,.0f} kg/m^3", field=path,
              options=[_set(f"Put back the shipped {ship:g} kg/m^3", path, ship)] if ship else None)
    for st in spec.stages:
        name = getattr(st, "propellant_combination", None)
        c = (spec.propellant_combinations or {}).get(name) if name else None
        if c is None:
            continue
        for attr in ("isp_ref_s", "isp_vac_s", "isp_sl_s"):
            v = getattr(c, attr, None) if not isinstance(c, dict) else c.get(attr)
            if v is not None and not (_finite(v) and v > 0):
                path = f"propellant_combinations.{name}.{attr}"
                ship = _shipped("propellant_combinations", name, attr)
                E("LIBVAL", f"the {attr.replace('_', ' ')} of the combination {name} is {v!r}: it is a number above 0, "
                            "in seconds", field=path,
                  options=[_set(f"Put back the shipped {ship:g} s", path, ship)] if ship else None)


def _check_wind_and_cost(spec, E) -> None:
    """An unknown wind kind and a negative gust ran the loads with no word; a cost year of 1800 or 2300 was used as given
    and 0 became 2010 silently (review/REVIEW_10.md B5). The cost year's range is the Cost tab's, 1960 to 2100."""
    from .wind import KINDS
    w = spec.mission.get("wind") or {}
    kind = w.get("kind")
    if kind not in (None, "") and str(kind) not in KINDS:
        E("WIND", f"the wind kind is {kind!r}: it is {' or '.join(KINDS)}", field="mission.wind.kind",
          options=[_set("Gust envelope", "mission.wind.kind", "gust_envelope"),
                   _set("Steady wind with a gust", "mission.wind.kind", "steady")])
    g = w.get("gust_increment_mps")
    if g not in (None, "") and not (_finite(g) and g >= 0):
        E("WIND", f"the gust increment is {g!r}: it is a speed, 0 m/s or more", field="mission.wind.gust_increment_mps",
          options=[_set("No gust (0 m/s)", "mission.wind.gust_increment_mps", 0.0)])
    y = spec.mission.get("cost_year")
    if y not in (None, "") and not (_finite(y) and 1960 <= y <= 2100):
        edge = 2010 if not _finite(y) or y == 0 else (1960 if y < 1960 else 2100)
        E("COSTYEAR", f"the cost year is {y!r}: it is a year from 1960 to 2100", field="mission.cost_year",
          options=[_set(f"Use {edge}", "mission.cost_year", edge,
                        "Edberg & Costa's reference year" if edge == 2010 else "the nearest year the cost model takes")])


def _limit_number(v):
    """A limit typed as text ('12 m', '12,5') read as the number it names, or None."""
    m = re.match(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*(m|metres|meters)?\s*$", str(v))
    return float(m.group(1).replace(",", ".")) if m else None


def _check_length_limits(spec, E) -> None:
    """The three length limits are numbers above 0 or empty. Text crashed the sizing ('12' > a float, TypeError), 0 was
    ignored and -5 sized and was reported 'over its -5 m limit' (review/REVIEW_9.md A1, B7)."""
    rows = [(f"stages[{st.index - 1}].max_length_m", f"stage {st.index}'s maximum length", st, "max_length_m")
            for st in spec.stages]
    if spec.boosters is not None:
        rows.append(("boosters.max_length_m", "the maximum booster length", spec.boosters, "max_length_m"))
    rows.append(("constraints.max_vehicle_length_m", "the maximum vehicle length", spec.constraints, None))
    for path, what, obj, attr in rows:
        v = obj.get("max_vehicle_length_m") if attr is None else getattr(obj, attr, None)
        if v is None or v == "" or (_finite(v) and v > 0):
            continue
        n = _limit_number(v)
        opts = ([_set(f"Set it to {n:g} m", path, n)] if n and n > 0 else []) + [_set("No limit", path, None)]
        E("LENLIMIT", f"{what} is {v!r}: it is a length in metres above 0, or empty for no limit", field=path,
          options=opts)


#: the highest and fastest aircraft release the air-launch inputs take: ASSUMED, above every carrier flown or planned
#: (Pegasus 11.9 km; a supersonic carrier near Mach 3 at 25 km)
AIR_RELEASE_MAX_ALT_M = 25_000.0
AIR_RELEASE_MAX_SPEED_MPS = 900.0
#: a tank's mass as a fraction of its propellant, at most: ASSUMED, ten times the few per cent of real tanks
TANK_FRACTION_MAX = 0.5
#: the lowest chamber pressure taken: ASSUMED, 2 bar, below the 5-10 bar of the softest pressure-fed engines
CHAMBER_PC_MIN_PA = 2.0e5
#: the flight-path angle at release, ASSUMED: a carrier drops level (Pegasus XL) or climbing (LauncherOne pulls up),
#: neither dives nor stands on its tail. 95 deg and -30 deg sized without a word (review/REVIEW_19.md B4)
AIR_RELEASE_GAMMA_DEG = (-10.0, 45.0)
#: Pegasus XL's release, the one-click value (Pegasus User's Guide 2020, Sec. 2.1: 11,900 m and Mach 0.82)
PEGASUS_RELEASE = (11_900.0, 242.0)

#: the heaviest adapter 'Mass I give' takes, as a multiple of the payload: ASSUMED. Real adapters are a few per cent
#: of the payload; 10^12 kg diverged with no refusal (review/REVIEW_14.md)
PAF_MAX_PAYLOAD_RATIO = 10.0


def _check_drag(aero: dict, E) -> None:
    """The drag inputs, read when the design is: the sizing does not fly them unless the losses are simulated, so a bad
    table sized, the orbit check then had no verdict and the GMAT export raised (review/REVIEW_5.md A2), and a negative
    constant Cd, a Mach table that goes back, None in a Cd table and a negative nose bluntness got through after the
    first fix (review/REVIEW_6.md A1). Each refusal names the input that is wrong."""
    A = "mission.aerodynamics."
    geo = _set("Use the drag from this vehicle's geometry", A + "drag_model", "geometry")
    kind = str(aero.get("drag_model") or "geometry").lower()
    if kind == "geometry":
        from .drag_buildup import BuildupOptions
        d = BuildupOptions()
        for key, ok, why, default in (
                ("nose_bluntness", lambda v: 0.0 <= v < 1.0, "the tip diameter over the fairing diameter, 0 to below 1",
                 d.nose_bluntness),
                ("surface_roughness_m", lambda v: v >= 0.0, "a height, 0 or more", d.roughness_m)):
            v = aero.get(key)
            if v is not None and not (_finite(v) and ok(v)):
                E("DRAGMODEL", f"the {key.replace('_', ' ')} is {v!r}: it is {why}", field=A + key,
                  options=[_set(f"Use {default:g}, the default", A + key, default)])
        shape = aero.get("nose_shape")
        if shape and str(shape).lower() not in ("cone", "ogive"):
            E("DRAGMODEL", f"the nose shape must be a cone or an ogive, not {shape!r}", field=A + "nose_shape",
              options=[_set("Cone", A + "nose_shape", "cone"), _set("Tangent ogive", A + "nose_shape", "ogive")])
        return
    if kind == "constant":
        cd = aero.get("constant_cd", 0.29)
        if not (_finite(cd) and 0.0 < cd <= CD_MAX):
            E("DRAGMODEL", f"the constant drag coefficient is {cd!r}: it is a number above 0 (drag pushes back, it does "
                           f"not pull) and at most {CD_MAX:g}", field=A + "constant_cd",
              options=[_set("Use a Cd of 0.29", A + "constant_cd", 0.29,
                            "the value a constant model uses when none is given"), geo])
        return
    if kind in ("table", "csv"):
        mach, cd, off = aero.get("mach_table"), aero.get("cd_table"), aero.get("cd_table_power_off")
        bad = None
        if kind == "csv" and not (isinstance(mach, list) and mach and isinstance(cd, list) and cd):
            # chosen in the dropdown with no file loaded and no table to fly: the refusal points at the row that loads
            # one. A table already in the fields is flown as it stands, file or not (asked 2026-12-25: refusing a table
            # in plain view was inconsistent)
            E("DRAGMODEL", "the drag model is a table from a CSV file, and there is no table yet: load a file (Mach in "
                           "one column, Cd or Cx in another)", field=A + "csv_file", options=[geo])
            return
        if not mach:
            # no placeholder is shipped (asked 2026-12-25: the user types the table, or loads it)
            bad = (A + "mach_table", "the drag model is your own table, and it is empty: type Mach and Cd with "
                                     "'Type the table…' on the drag table row")
        elif not isinstance(mach, list) or len(mach) < 2:
            bad = (A + "mach_table", "the Mach table needs at least two Mach numbers")
        elif not all(_finite(m) and m >= 0.0 for m in mach):
            bad = (A + "mach_table", f"every Mach number is a number, 0 or more: {mach}")
        elif any(b <= a for a, b in zip(mach, mach[1:])):
            bad = (A + "mach_table", f"the Mach numbers must rise from one to the next: {mach}")
        else:
            for key, tab in (("cd_table", cd), ("cd_table_power_off", off)):
                if tab is None and key == "cd_table_power_off":
                    continue
                if not isinstance(tab, list) or len(tab) != len(mach):
                    bad = (A + key, f"the {key.replace('_', ' ')} needs one drag coefficient for each of the "
                                    f"{len(mach)} Mach numbers, not {len(tab) if isinstance(tab, list) else 0}")
                elif not all(_finite(c) and 0.0 <= c <= CD_MAX for c in tab):
                    bad = (A + key, f"every drag coefficient in the {key.replace('_', ' ')} is a number from 0 to "
                                    f"{CD_MAX:g}: {tab}")
                if bad:
                    break
        if bad:
            E("DRAGMODEL", bad[1], field=bad[0], options=[geo])
        return
    from . import aerodynamics as _aerom
    try:
        _aerom.model_from_config(aero)
    except (ValueError, TypeError) as ex:
        E("DRAGMODEL", f"the drag model cannot be built: {ex}", field=A + "drag_model", options=[geo])


def _raise_input(errs):
    # Carry the first error that knows which input it is about, so the GUI can offer a jump and any
    # one-click fixes. Validation used to raise a bare sentence, which meant this whole class of error -
    # the fairing too narrow, the envelope that does not fit, a split that is not a partition - pointed
    # nowhere, while the geometry and sizing errors had pointed at their field for several versions.
    named = next((e for e in errs if e.field), None)
    ex = InputError("; ".join(str(e) for e in errs))
    ex.field = named.field if named else None
    # every input the errors name, so the page keeps each of them in view - fixing the fuel tank's pressure and
    # only then being told about the oxidiser's, in a row folded out of sight, was reported 2026-12-09
    ex.fields = list(dict.fromkeys([e.field for e in errs if e.field]
                                   + [p for e in errs for o in (e.options or []) for p in (o.get("set") or {})]))
    # every way out the errors offer, not only the first error's: a stage whose fuel AND oxidiser tank both
    # need another method must get a button for each, or fixing one just produces the same refusal again
    ways, seen = [], set()
    for e in errs:
        for o in (e.options or []):
            key = (o.get("path"), repr(o.get("value")), o.get("label"))
            if key not in seen:
                seen.add(key)
                ways.append(o)
    # two inputs wrong at once, each with a value to set: one button for both first, or each fix clears one error and the
    # refusal comes back for the other (review/REVIEW_29.md N6, a bad wind kind and a negative gust)
    firsts, taken = [], set()
    for e in errs:
        o = next((o for o in (e.options or []) if o.get("set") or (o.get("path") and "value" in o)), None)
        ch = (o.get("set") or {o.get("path"): o.get("value")}) if o else None
        if ch and not taken & set(ch):
            taken |= set(ch)
            firsts.append((o, ch))
    if len(firsts) >= 2:
        labs = [o["label"] for o, _c in firsts]
        lab = (f"{labs[0]}, for {'both' if len(labs) == 2 else f'all {len(labs)}'}" if len(set(labs)) == 1 else
               ", and ".join(x[:1].lower() + x[1:] if i else x for i, x in enumerate(labs)))
        ways.insert(0, {"label": lab, "set": {k: v for _o, c in firsts for k, v in c.items()},
                        "note": f"each of the {len(firsts)} inputs refused here, set at once"})
    ex.options = ways[:8] or None
    ex.issues = list(errs)
    raise ex


def validate_spec(spec) -> list:
    """Raise InputError on invalid/missing inputs; return list of WARNING issues."""
    errs, warns = [], []
    def E(c, m, field=None, options=None): errs.append(Issue("ERROR", c, m, field or infer_field(c, m), options))
    def W(c, m, field=None, options=None): warns.append(Issue("WARNING", c, m, field or infer_field(c, m), options))
    # the libraries first: a density typed as text crashed the checks below with a TypeError (review/REVIEW_10.md A1)
    _check_library(spec, E)
    _check_solid_and_combination_library(spec, E)
    if errs:
        _raise_input(errs)
    N = len(spec.stages)
    if N < 1:
        E("NSTAGE", "at least one stage is required", field="stage_count",
          options=[_go("Give the vehicle a stage", "stage_count")])
    elif N == 1:
        # single-stage vehicles are not supported (owner, 2026-12-27); refused before anything else is checked, since
        # every other refusal of a one-stage vehicle would send the user down a road that ends here anyway
        from .stage_count import SINGLE_STAGE_MESSAGE
        E("NSTAGE", SINGLE_STAGE_MESSAGE, field="stage_count",
          options=[_set("Make it a two-stage rocket", "stage_count", 2,
                        "adds a stage on top, grafted from a shipped design, and splits the delta-v between the two")])
        _raise_input(errs)
    if spec.payload_mass_kg <= 0:
        E("PAYLOAD", "payload mass must be positive", field="mission.payload_mass_kg")
    # an unknown Earth model was a raw KeyError and an iteration limit of 0 an UnboundLocalError (review round 59, L2)
    from .units import EARTH_MODELS, DEFAULT_EARTH_MODEL
    if spec.earth_model not in EARTH_MODELS:
        E("EARTH", f"the Earth model is {spec.earth_model!r}: it is one of {', '.join(EARTH_MODELS)}",
          field="assumptions.earth_model",
          options=[_set(f"Use {DEFAULT_EARTH_MODEL}", "assumptions.earth_model", DEFAULT_EARTH_MODEL, "the shipped model")])
    cv = spec.convergence
    if not (isinstance(cv.max_iter, int) and cv.max_iter >= 1):
        E("CONVSET", f"the iteration limit is {cv.max_iter!r}: it is a whole number, 1 or more",
          field="assumptions.convergence.max_iter", options=[_set("Use 200", "assumptions.convergence.max_iter", 200, "the shipped limit")])
    if not (_finite(cv.tol) and 0 < cv.tol < 1):
        E("CONVSET", f"the convergence tolerance is {cv.tol!r}: it is above 0 and below 1",
          field="assumptions.convergence.tol", options=[_set("Use 1e-9", "assumptions.convergence.tol", 1.0e-9, "the shipped tolerance")])
    if not (_finite(cv.relax) and 0 < cv.relax <= 1):
        E("CONVSET", f"the relaxation factor is {cv.relax!r}: it is above 0 and at most 1",
          field="assumptions.convergence.relax", options=[_set("Use 1 (none)", "assumptions.convergence.relax", 1.0, "the shipped factor")])
    lat = spec.mission.get("site_latitude_deg")
    if isinstance(lat, (int, float)) and not -90.0 <= float(lat) <= 90.0:
        # -95 deg was accepted, and its inclination fix then sized a vehicle launched from there (second 2026-12-23 review)
        E("LATRANGE", f"the launch latitude is {float(lat):g} deg; a latitude is between -90 (the South Pole) and "
                     f"90 deg (the North Pole)", field="mission.launch_site.latitude_deg",
          options=[_set(f"Set the latitude to {_reach_lat(spec, lat):g} deg", "mission.launch_site.latitude_deg",
                        _reach_lat(spec, lat),
                        "the nearest latitude there is" if abs(_reach_lat(spec, lat)) == 90.0 else
                        "the highest latitude from which a direct ascent reaches this orbit's inclination: from the "
                        "pole only a polar orbit is reachable"),
                   _go("Choose a launch site", "mission.launch_site.site")])
    hp = spec.mission.get("perigee_altitude_m")
    if isinstance(hp, (int, float)) and hp < MIN_PERIGEE_M:
        # an orbit at 50 km was sized to 336 t and flown to a 50 km apogee (review round 45, F3)
        E("ORBITALT", f"the perigee is {hp / 1e3:g} km: below about {MIN_PERIGEE_M / 1e3:.0f} km an orbit is inside the "
                      "atmosphere and decays at once", field="mission.orbit.perigee_altitude_km",
          options=[_set("Set the perigee to 200 km", "mission.orbit.perigee_altitude_km", 200.0, "a low parking orbit")])
    inc = spec.mission.get("inclination_deg")
    if isinstance(inc, (int, float)) and not isinstance(inc, bool) and not 0.0 <= inc <= 180.0:
        # 200 deg was taken and its fix read "Launch from -20.0 deg N" while it set +20 (review round 61)
        edge = 180.0 - inc % 180.0 if inc > 180.0 else abs(inc)
        slat = spec.mission.get("site_latitude_deg")
        slat = abs(float(slat)) if isinstance(slat, (int, float)) and abs(float(slat)) <= 90.0 else 0.0
        reach = (math.ceil(slat * 10) / 10, math.floor((180.0 - slat) * 10) / 10)
        edge = min(max(edge, reach[0]), reach[1])     # offered within what a direct ascent from the site reaches
        E("ORBITINC", f"the inclination is {inc:g} deg: it is from 0 to 180 deg (above 90 is retrograde)",
          field="mission.orbit.inclination_deg",
          options=[_set(f"Set it to {edge:g} deg", "mission.orbit.inclination_deg", edge,
                        f"the nearest plane a direct ascent from {slat:g} deg reaches")])
    if spec.mission["orbit_type"] in ("LEO", "SSO") and isinstance(hp, (int, float)) and hp > LEO_MAX_PERIGEE_M:
        # a LEO at 36,000 km put Edberg & Costa's ascent-loss regression, fitted to low orbits and quadratic in altitude,
        # at about 1.6 million m/s and failed as a staging error with nothing to click (review round 61)
        E("ORBITALT", f"the perigee is {hp / 1e3:,.0f} km: {'an' if spec.mission['orbit_type'] == 'SSO' else 'a'} {spec.mission['orbit_type']} orbit is at most about "
                      f"{LEO_MAX_PERIGEE_M / 1e3:,.0f} km up, and the ascent-loss regressions are fitted to low orbits",
          field="mission.orbit.perigee_altitude_km",
          options=[_set("Set the perigee to 1,000 km", "mission.orbit.perigee_altitude_km", 1000.0,
                        "the highest the payload-against-altitude sweep goes"),
                   _set("Use a transfer orbit to GEO (GTO)", "mission.orbit.type", "GTO")])
    if spec.mission["orbit_type"] not in ("LEO", "SSO", "GTO", "GEO_VIA_GTO", "GEO_DIRECT", "CUSTOM"):
        same = str(spec.mission["orbit_type"]).strip().upper()
        E("ORBIT", f"unsupported orbit type {spec.mission['orbit_type']}", field="mission.orbit.type",
          options=([_set(f"Use {same}", "mission.orbit.type", same)]       # 'sso' was offered LEO (review round 65)
                   if same in ("LEO", "SSO", "GTO", "GEO_VIA_GTO", "GEO_DIRECT", "CUSTOM") and same != "LEO" else [])
          + [_set("Use a low Earth orbit (LEO)", "mission.orbit.type", "LEO"), _go("Pick the orbit type", "mission.orbit.type")])
    _geo_via_gto_note(spec, warns)
    if spec.mission["site_altitude_m"]:
        W("SITEALT", "launch-site altitude is recorded but not used by the v1 performance model")
    _check_launch_site(spec, warns, W)
    _check_tank_material_is_used(spec, warns, W)
    for st in spec.stages:
        f = getattr(getattr(st, "engine", None), "throttle_min", None) if not st.is_solid else None
        if f is not None and not 0.0 < float(f) <= 1.0:
            E("THROTTLE", f"stage {st.index}: the minimum throttle is a fraction of full thrust, between 0 and 1 "
                          f"(1 = the engines cannot throttle), not {f}",
              field=f"stages[{st.index - 1}].engine.throttle_min_fraction",
              options=[_set("Cannot throttle (1)", f"stages[{st.index - 1}].engine.throttle_min_fraction", 1.0)])
    _check_tank_method_inputs(spec, errs, E)
    _check_cryogen_insulation(spec, W)
    _check_insulation_unused(spec, warns)
    _check_drag(spec.mission.get("aerodynamics") or {}, E)
    _aero = spec.mission.get("aerodynamics") or {}
    for _key, _what in (("cd_table", "engines on"), ("cd_table_power_off", "engines off")):
        _cd = _aero.get(_key)
        if str(_aero.get("drag_model") or "").lower() in ("table", "csv") and isinstance(_cd, list) and _cd \
                and all(_finite(c) and c == 0 for c in _cd):
            # a table of zeros flew without a word (review/REVIEW_19.md B6; the engines-off one, REVIEW_20.md)
            W("DRAGZERO", f"the drag table has a Cd of 0 at every Mach number with the {_what}: the vehicle is flown "
                          "with no drag then", field="mission.aerodynamics.mach_table",
              options=[_set("Use the drag from this vehicle's geometry", "mission.aerodynamics.drag_model", "geometry")])
    if str(_aero.get("drag_model") or "").lower() == "csv" and not str(_aero.get("csv_file") or "").strip() \
            and _aero.get("mach_table") and _aero.get("cd_table"):
        # the owner asked that a table in plain view be flown, file or not (2026-12-25); every shipped design carries a
        # placeholder table, which was then flown without a word (review/REVIEW_14.md B1)
        W("DRAGCSV", "the drag model is a table from a CSV file, but no file has been loaded: the table already in the "
                     "fields is flown (in a shipped design, a placeholder to replace)",
          field="mission.aerodynamics.csv_file",
          options=[_set("Use the drag from this vehicle's geometry", "mission.aerodynamics.drag_model", "geometry")])
    _check_length_limits(spec, E)
    _check_wind_and_cost(spec, E)
    _w = spec.mission.get("wind") or {}
    _prof = _w.get("profile")
    if _prof:
        # a profile file that does not exist was accepted, and the loads skipped with a line on the server console only
        # (review/REVIEW_22.md 2)
        from . import wind as _windm
        try:
            _windm.load(_w, root=getattr(spec, "design_dir", None) or ".")
        except _windm.WindError as ex:
            E("WIND", f"the wind profile cannot be read: {ex}", field="mission.wind.profile",
              options=[_set("Use Edberg & Costa's profile", "mission.wind.profile", "book_amr_95")])
    if (not _prof or str(_prof).strip().lower() in ("book_amr_95", "book", "default")) and \
            (_w.get("kind") == "steady" or (_finite(_w.get("gust_increment_mps")) and _w.get("gust_increment_mps") > 0)):
        # steady 0 to 20 m/s and the gust envelope gave the same loads (review/REVIEW_21.md A2): the built-in profile is
        # Edberg & Costa's own gust envelope, and the kind and the gust apply to a profile read from a file
        W("WINDUNREAD", "the wind kind and gust apply to a wind profile read from a file; Edberg & Costa's built-in "
                        "profile is a gust envelope of its own, so they are not read and the loads use that envelope",
          field="mission.wind.kind",
          options=[_set("Use the gust envelope", "mission.wind.kind", "gust_envelope")])
    if spec.dv_mode == "fixed" and getattr(spec, "optimise_dv", False):
        # the optimiser replaced the fixed values without a word (review/REVIEW_12.md B1)
        W("OPTFIXED", "the delta-v split optimiser is on, so it chooses the split and the fixed stage delta-v values are "
                      "not used", field="vehicle.optimise_dv_split",
          options=[_set("Use my fixed values (optimiser off)", "vehicle.optimise_dv_split", False)])
    if spec.dv_mode not in ("fractions", "fixed"):
        # 'FIXED' was offered fractions (review round 65): a choice typed in another case is offered as the choice it is
        same = str(spec.dv_mode).strip().lower()
        E("DVMODE", "dv_allocation_mode must be 'fractions' or 'fixed'", field="vehicle.dv_allocation_mode",
          options=([_set(f"Use '{same}'", "vehicle.dv_allocation_mode", same)] if same in ("fractions", "fixed") else [])
          + ([_set("Split the delta-v by fractions", "vehicle.dv_allocation_mode", "fractions")] if same != "fractions" else []))
    f = spec.fairing
    if not 2 <= f.jettison_stage <= N + 1:
        E("FAIRJET", "fairing jettison stage must be 2..N (jettisoned at start of that stage's burn) or N+1 (carried to burnout, conservative)", field="fairing.jettison_at_stage_start", options=[{"label": f"Jettison at the start of stage {min(max(int(f.jettison_stage), 2), N + 1)}", "path": "fairing.jettison_at_stage_start", "value": min(max(int(f.jettison_stage), 2), N + 1), "note": f"the nearest legal stage for a {N}-stage vehicle"}])
    if N and f.diameter_m < spec.stages[-1].diameter_m - 1e-9:
        E("FAIRDIA", "the fairing is narrower than the uppermost stage: a reducing transition is not modelled",
          field="fairing.diameter_m",
          options=[{"label": f"Widen the fairing to {spec.stages[-1].diameter_m:.2f} m",
                    "path": "fairing.diameter_m", "value": round(spec.stages[-1].diameter_m, 3),
                    "note": "matches the stage it sits on, which is the narrowest a fairing may be. A wider "
                            "fairing is fine too - it tapers down to the stage with a boattail"},
                   {"label": f"Or narrow the upper stage to {f.diameter_m:.2f} m",
                    "path": f"stages[{N - 1}].diameter_m", "value": round(f.diameter_m, 3),
                    "note": "the other way to close the step. Changing the upper stage's diameter also "
                            "changes its tanks, so expect the mass to move"}])
    if N and f.diameter_m > spec.stages[-1].diameter_m + 1e-9:
        if getattr(f, "boattail", "fairing") == "stage":
            W("FAIRDIA", f"fairing diameter {f.diameter_m:.2f} m exceeds the upper stage ({spec.stages[-1].diameter_m:.2f} m): "
                         f"a conical forward adapter is added to the upper stage, and stays on it to orbit (Edberg & Costa Fig. 8.15, p.490)",
              field="fairing.boattail",
              options=[{"label": "Make the taper part of the fairing", "path": "fairing.boattail", "value": "fairing",
                        "note": "as on Atlas V and Falcon 9: the fairing's boattail skirt, dropped with it (Edberg & Costa p.5)"}])
        else:
            # INFO, not a warning: nothing is wrong and there is nothing to fix. As a warning it stood on 15 of the 38
            # shipped designs, and the stage form's one-click fix sized but never cleared it (review/REVIEW_3.md C3/C4)
            warns.append(Issue("INFO", "FAIRDIA",
                               f"fairing diameter {f.diameter_m:.2f} m exceeds the upper stage ({spec.stages[-1].diameter_m:.2f} m): "
                               f"the fairing tapers down to it with a boattail skirt, dropped with the fairing (Edberg & Costa p.5)",
                               "fairing.boattail", None))
    if not _finite(f.radial_clearance_m) or f.radial_clearance_m < 0:
        # -0.0585 m sized Pegasus untouched (review/REVIEW_19.md B7)
        E("FAIRFIT", f"the fairing's radial clearance is {f.radial_clearance_m!r} m: it is 0 or more", field="fairing.radial_clearance_m",
          options=[_set("Put back the usual 0.1 m", "fairing.radial_clearance_m", 0.1)])
    elif f.envelope_diameter_m + 2 * f.radial_clearance_m > f.diameter_m + 1e-9:
        # the tolerance: 6.4 + 2 * 0.1 is 6.6000000000000005, so the check refused its own "shrink to 6.40 m" fix
        # on a 6.60 m fairing, and 10-12 % of its fixes in all (review round 50, F1)
        need = f.envelope_diameter_m + 2 * f.radial_clearance_m
        fits = f.diameter_m - 2 * f.radial_clearance_m
        # "Widen the fairing to 0.30 m" set 0.305 m on a 0.30 m fairing (review round 46, N7): the label is the value set
        # to the centimetre above what it needs, so the label shows two decimals and is the value set (round 47)
        wide = math.ceil(need * 100 - 1e-9) / 100
        opts = [{"label": f"Widen the fairing to {wide:.2f} m",
                 "path": "fairing.diameter_m", "value": round(wide, 2),
                 "note": f"the envelope is {f.envelope_diameter_m:.2f} m and needs "
                         f"{f.radial_clearance_m:.2f} m of clearance each side"}]
        if fits > 0:
            narrow = math.floor(fits * 100 + 1e-9) / 100
            opts.append({"label": f"Or shrink the payload envelope to {narrow:.2f} m",
                         "path": "mission.payload_envelope_diameter_m", "value": round(narrow, 2),
                         "note": "the largest envelope this fairing can take at the current clearance"})
        opts.append({"label": "Or reduce the radial clearance", "path": "fairing.radial_clearance_m",
                     "note": "the gap between the payload and the fairing wall. It exists for a reason - "
                             "dynamic deflection and acoustic blankets - so shrink it knowingly"})
        E("FAIRFIT", f"payload envelope plus radial clearance ({need:.2f} m) does not fit inside the "
                     f"{f.diameter_m:.2f} m fairing", field="fairing.diameter_m", options=opts)
    if spec.paf_method not in ("mer", "fraction", "auto", "user"):
        E("PAFMETH", "vehicle.payload_adapter_method must be mer, fraction, auto or user", field="vehicle.payload_adapter_method",
          options=[_set("Use Edberg & Costa's adapter relation (Table 8.8)", "vehicle.payload_adapter_method", "mer")])
    elif spec.paf_method == "user":
        v = spec.paf_mass_override_kg
        top = PAF_MAX_PAYLOAD_RATIO * max(float(spec.payload_mass_kg or 0.0), 1.0)
        if not (_finite(v) and 0.0 <= v <= top):
            # the fix is what the automatic method gives: Table 8.8 offered Electron 65 kg where its own method gave 30
            # (review/REVIEW_14.md)
            import copy as _copy
            from .mass_budget import paf_mass as _paf
            a = _copy.copy(spec)
            a.paf_method = "auto"
            try:
                auto = float(_paf(a))
            except (KeyError, TypeError, ValueError):
                auto = None
            why = ("give a mass in kg, 0 or more" if not (_finite(v) and v >= 0.0) else
                   f"that is more than {PAF_MAX_PAYLOAD_RATIO:g} times the payload, and the sizing does not close on it")
            E("PAFUSER", f"the payload adapter mass method is 'Mass I give', and the mass is {v!r}: {why}",
              field="mission.payload_adapter_mass_kg",
              options=([_set(f"Give it {auto:,.0f} kg", "mission.payload_adapter_mass_kg", round(auto),
                             "what the automatic method gives for this payload: Edberg & Costa's relation (Table 8.8), "
                             "or 0.15 x the payload below the small-payload threshold")] if auto is not None else [])
                      + [_set("Use the automatic method", "vehicle.payload_adapter_method", "auto")])
    if spec.mission.get("loss_model") not in ("book_penalty", "book_k1k2", "book_simple", "simulated", "user"):
        E("LOSSMODEL", f"unknown loss model '{spec.mission.get('loss_model')}' "
                       "(book_penalty | book_k1k2 | book_simple | simulated | user)", field="mission.losses.model",
          options=[_set("Use Edberg & Costa's loss regression", "mission.losses.model", "book_penalty")])
    if (spec.mission.get("ascent_profile") or "auto") not in ("auto", "direct", "parking"):
        E("ASCPROFILE", f"unknown way to orbit '{spec.mission.get('ascent_profile')}' (auto | direct | parking)",
          field="mission.ascent_profile", options=[_set("Choose the way to orbit automatically", "mission.ascent_profile", "auto")])
    park = spec.mission.get("parking_altitude_m")
    if park is not None and not 100e3 <= park <= 2000e3:
        near = min(max(park, 100e3), 2000e3)
        E("ASCPARK", f"the altitude of the first insertion is {park/1e3:,.0f} km; it must be between 100 and 2,000 km",
          field="mission.parking_altitude_m",
          options=[_set(f"Insert at {near / 1e3:,.0f} km", "mission.parking_altitude_m", near, "the nearest legal altitude"),
                   _set("Use the default, 185 km", "mission.parking_altitude_m", None)])
    if spec.mission.get("ascent_time_override_s"):
        W("ASCTIME", f"ascent time for the loss regression overridden to {spec.mission['ascent_time_override_s']:.0f} s "
                     "instead of the sum of the sized burn times (use only when a stage burns after a long coast)")
    how = spec.mission.get("launched_from")
    if how is not None and how not in ("ground", "air"):
        # "Air" was read as a ground launch without a word (review/REVIEW_19.md A2)
        P = "mission.launch_site.launched_from"
        near = str(how).strip().lower()
        # "air" alone was then refused for the missing release point, and the fix check took the next offer of the
        # family, "Launch from the ground instead": the button for "Air" launched from the ground (review/REVIEW_20.md
        # B1). An air launch is offered whole: the release point and losses it needs come with it
        blk = spec.mission.get("air_launch") or {}
        air = {P: "air"}
        if blk.get("release_altitude_m") is None:
            air["mission.air_launch.release_altitude_m"] = PEGASUS_RELEASE[0]
        if blk.get("release_speed_mps") is None:
            air["mission.air_launch.release_speed_mps"] = PEGASUS_RELEASE[1]
        if spec.mission.get("loss_model") not in ("user", "simulated"):
            air["mission.losses.model"] = "simulated"
        def air_opt(label):
            return ({"label": label, "set": air, "note": "with Pegasus XL's release point and simulated losses where the "
                     "design has none"} if len(air) > 1 else _set(label, P, "air"))
        E("LAUNCHFROM", f"launched from must be ground or air, not {how!r}", field=P,
          options=([air_opt(f"Use 'air'") if near == "air" else _set(f"Use {near!r}", P, near)]
                   if near in ("ground", "air") else [])
          + [_set("From the ground", P, "ground")] + ([] if near == "air" else [air_opt("Dropped from an aircraft")]))
    al = spec.mission.get("air_launch")
    if al:
        # one click for the whole air launch: chosen on a ground design it is refused three ways at once (loss model,
        # speed, altitude), and each fix cleared only one (review/REVIEW_19.md B1)
        whole = {"label": "Drop it as Pegasus XL is: 11,900 m, 242 m/s, simulated losses",
                 "set": {"mission.losses.model": "simulated", "mission.air_launch.release_altitude_m": PEGASUS_RELEASE[0],
                         "mission.air_launch.release_speed_mps": PEGASUS_RELEASE[1]},
                 "note": "Pegasus User's Guide 2020: Mach 0.82 at 11,900 m"}
        need_whole = (spec.mission.get("loss_model") not in ("user", "simulated")) + (al.get("release_speed_mps") is None) \
            + (al.get("release_altitude_m") is None) > 1
        if spec.mission.get("loss_model") not in ("user", "simulated"):
            E("AIRLAUNCH", "air-launched vehicles must use loss_model 'user' or 'simulated': Edberg & Costa's loss regression "
                           "(Eq. 3:37) was fitted to ground launches", field="mission.losses.model",
              options=([whole] if need_whole else []) + [_set("Fly the ascent for the losses (simulated)", "mission.losses.model",
                                                                    "simulated", "each candidate's ascent is flown from the release point")])
        for k in ("release_speed_mps", "release_altitude_m"):
            if al.get(k) is None:
                typical, unit = (PEGASUS_RELEASE[0], "m") if k == "release_altitude_m" else (PEGASUS_RELEASE[1], "m/s")
                E("AIRLAUNCH", f"an air launch needs the carrier's {k.replace('release_', 'release ').rsplit('_', 1)[0]}",
                  field=f"mission.air_launch.{k}",
                  options=([whole] if need_whole else []) + [
                           _set(f"Use {typical:,.0f} {unit}", f"mission.air_launch.{k}", typical,
                                "Pegasus XL's release, a usual value"),
                           _set("Launch from the ground instead", "mission.launch_site.launched_from", "ground")])
        # the release point was not range-checked: 0 m and 60 km were accepted without a word (review/REVIEW_16.md B2).
        # The ranges are ASSUMED, around carriers that exist (Pegasus 11.9 km, ~240 m/s; LauncherOne 10.7 km)
        for k, lo, hi, unit, typical in (("release_altitude_m", 0.0, AIR_RELEASE_MAX_ALT_M, "m", PEGASUS_RELEASE[0]),
                                         ("release_speed_mps", 0.0, AIR_RELEASE_MAX_SPEED_MPS, "m/s", PEGASUS_RELEASE[1])):
            v = al.get(k)
            if v is not None and not (_finite(v) and lo < v <= hi):
                E("AIRLAUNCH", f"the air-launch {k.replace('release_', 'release ').rsplit('_', 1)[0]} is {v!r} {unit}: "
                               f"it is above {lo:g} and at most {hi:,.0f} {unit} for an aircraft release",
                  field=f"mission.air_launch.{k}",
                  options=[_set(f"Use {typical:,.0f} {unit}", f"mission.air_launch.{k}", typical,
                                "Pegasus XL's release, a usual value")])
        gam = al.get("flight_path_angle_deg")
        if gam is not None and not (_finite(gam) and AIR_RELEASE_GAMMA_DEG[0] <= gam <= AIR_RELEASE_GAMMA_DEG[1]):
            E("AIRLAUNCH", f"the flight-path angle at release is {gam!r} deg: it is from {AIR_RELEASE_GAMMA_DEG[0]:g} to "
                           f"{AIR_RELEASE_GAMMA_DEG[1]:g} deg for an aircraft release (0 is level)",
              field="mission.air_launch.flight_path_angle_deg",
              options=[_set("Release level (0 deg)", "mission.air_launch.flight_path_angle_deg", 0.0,
                            "as Pegasus XL is released")])
        if spec.mission.get("loss_model") == "simulated":
            W("AIRLAUNCH", "air launch: the horizontal component of the release speed is credited, and the simulated "
                           "flight starts at the release altitude and angle, so their benefit is in its losses")
        else:
            W("AIRLAUNCH", "air launch: only the horizontal component of the release speed is credited; the altitude "
                           "and flight-path-angle benefits must be reflected in the user loss estimates")
    from . import deorbit as _down
    if _down.wanted(spec):
        off = _set("Leave the last stage in orbit", "mission.deorbit_last_stage", False)
        last = spec.stages[-1]
        if last.is_solid:
            E("DEORBIT", f"stage {last.index} is a solid motor, which cannot be lit again to bring itself down",
              field="mission.deorbit_last_stage", options=[off])
        elif last.structure_mode != "bottom_up":
            E("DEORBIT", f"stage {last.index} is sized by one structural factor, which already holds everything it weighs at burnout, so "
                         "de-orbit propellant cannot be added to it", field=f"stages[{last.index - 1}].structure_mode",
              options=[_set("Build the stage up from its components", f"stages[{last.index - 1}].structure_mode", "bottom_up"), off])
        elif not (20e3 <= _float_or_nan(spec.mission.get("deorbit_perigee_m") or _down.PERIGEE_M) <= 120e3):
            E("DEORBIT", "the perigee the de-orbit burn aims for must be between 20 and 120 km: higher, and the stage stays in orbit",
              field="mission.deorbit_perigee_m", options=[_set("Use 50 km", "mission.deorbit_perigee_m", _down.PERIGEE_M)])
        else:
            dv_down = _down.delta_v_mps(spec)
            if dv_down > _down.DEAR_MPS:
                W("DEORBIT", f"bringing the last stage down from this orbit takes {dv_down:,.0f} m/s. From orbits this high stages are "
                             "usually moved out of the way instead", field="mission.deorbit_last_stage", options=[off])
    for st in spec.stages:
        p = f"stage {st.index}"
        fp = f"stages[{st.index - 1}]"              # the page's path to this stage's inputs
        fz = getattr(st, "frozen", None)
        if fz:
            for key, name, what in (("m_prop_kg", "propellant_mass_kg", "propellant"), ("m_dry_kg", "dry_mass_kg", "dry mass"),
                                    ("thrust_vac_N", "thrust_vac_N", "thrust")):
                if not fz.get(key) or fz[key] <= 0:
                    E("FROZEN", f"{p} is frozen with a {what} of {fz.get(key)}, which no stage has: size the vehicle "
                                f"and freeze it again, or unfreeze it", field=f"{fp}.frozen.{name}",
                      options=[_set(f"Unfreeze stage {st.index}", f"{fp}.frozen.enabled", False)])
            # stage 1 on a multiple of stage 2's engines chooses stage 1's engine count by sizing it: that is a stage
            # being designed, not a frozen one, and stage 2's engine is the one it copies
            share = len(spec.stages) > 1 and getattr(spec.stages[0].prop_system, "use_upper_engine", False)
            if share and st.index in (1, 2):
                E("FROZENMATCH", f"{p} is frozen, and stage 1 is set to fly a multiple of stage 2's engines, which "
                                 "re-chooses stage 1's engine count every sizing. The two cannot both hold",
                  field=f"{fp}.frozen.enabled",
                  options=[_set("Turn engine sharing off", "stages[0].engine.use_upper_stage_engine", False),
                           _set(f"Unfreeze stage {st.index}", f"{fp}.frozen.enabled", False)])
        if getattr(st, "recovery", None):
            away = _set("Make it expendable", f"{fp}.recovery.mode", "expendable")
            if st.index != 1 or len(spec.stages) < 2:
                E("RECOVERY", f"{p} cannot be recovered: MERLIN lands a first stage that is dropped below orbital speed, and "
                              + ("this one goes to orbit" if st.index == len(spec.stages) else "only the first"),
                  field=f"{fp}.recovery.mode",
                  options=[away] + ([{"label": "Give the vehicle another stage", "field": "stage_count",
                                      "note": "with one stage, an expendable vehicle may still be refused by the single-stage limit"}]
                                    if len(spec.stages) == 1 else []))
            elif st.is_solid:
                E("RECOVERY", f"{p} is a solid motor: it cannot be lit again to land", field=f"{fp}.recovery.mode", options=[away])
            elif st.structure_mode != "bottom_up":
                E("RECOVERY", f"{p} is sized by one structural factor, which already holds everything the stage weighs: legs, "
                              "fins and descent propellant can only be added to a stage built up from its components",
                  field=f"{fp}.structure_mode",
                  options=[_set("Build the stage up from its components", f"{fp}.structure_mode", "bottom_up"), away])
        if st.stage_type not in ("liquid", "solid"):
            E("STAGETYPE", f"{p}: stage_type must be 'liquid' or 'solid'", field=f"{fp}.stage_type",
              options=[_go("Pick liquid or solid", f"{fp}.stage_type")])
        if st.diameter_m <= 0:
            other = next((o for o in sorted(spec.stages, key=lambda o: abs(o.index - st.index))
                          if o is not st and o.diameter_m > 0), None)
            E("DIAM", f"{p}: diameter must be positive", field=f"{fp}.diameter_m",
              options=[_set(f"Use stage {other.index}'s diameter, {other.diameter_m:g} m", f"{fp}.diameter_m", other.diameter_m)]
              if other else None)
        if not (0 <= st.residual_fraction < 0.5):
            E("RESID", f"{p}: residual fraction out of range (0 to 0.5)", field=f"{fp}.residual_fraction",
              options=[_set("Set it to 0", f"{fp}.residual_fraction", 0.0, "the lowest legal value")]
              if st.residual_fraction < 0 else None)
        if not (0 <= st.loading_margin_fraction < 0.5):
            E("LMARG", f"{p}: loading margin out of range (0 to 0.5)", field=f"{fp}.loading_margin_fraction",
              options=[_set("Set it to 0", f"{fp}.loading_margin_fraction", 0.0, "the lowest legal value")]
              if st.loading_margin_fraction < 0 else None)
        # a negative margin took mass OFF the stage: at -1.5 a stage sized "converged" with -5,292 kg of dry mass (round 57, M1)
        if not (0 <= st.inert_margin_fraction < 1):
            E("IMARG", f"{p}: inert mass growth margin out of range (0 to 1; it is {st.inert_margin_fraction:g})",
              field=f"{fp}.inert_mass_margin_fraction",
              options=[_set("Set it to 0 (no margin)", f"{fp}.inert_mass_margin_fraction", 0.0, "the lowest legal value")])
        if st.is_solid:
            warns.extend(_check_solid_stage(st, spec, E, W))
            continue
        order = list(getattr(getattr(st, "tank", None), "order_bottom_to_top", None) or [])
        if order and sorted(map(str, order)) != ["fuel", "oxidizer"]:
            # "fuel, fuel" passed here and failed inside the sizing with no fix (review round 59, N19)
            E("TANKORDER", f"{p}: the tank order is {', '.join(map(str, order))}: it names the fuel and the oxidizer once each",
              field=f"{fp}.tank.order_bottom_to_top",
              options=[_set("Fuel at the bottom, oxidizer above", f"{fp}.tank.order_bottom_to_top", ["fuel", "oxidizer"]),
                       _set("Oxidizer at the bottom, fuel above", f"{fp}.tank.order_bottom_to_top", ["oxidizer", "fuel"])])
        e = st.engine
        if st.of_ratio <= 0:
            cmb = next((c for c in (getattr(spec, "propellant_combinations", None) or {}).values()
                        if getattr(c, "fuel", None) == st.fuel and getattr(c, "oxidizer", None) == st.oxidizer
                        and (getattr(c, "of_ratio", None) or getattr(c, "of_ratio_optimum", None))), None)
            of = (getattr(cmb, "of_ratio", None) or getattr(cmb, "of_ratio_optimum", None)) if cmb else None
            E("OF", f"{p}: mixture ratio must be positive", field=f"{fp}.mixture_ratio_OF",
              options=[_set(f"Use the library's mixture ratio for {st.oxidizer}/{st.fuel}: {of:g}", f"{fp}.mixture_ratio_OF",
                            float(of))] if of else None)
        for pn, role in ((st.fuel, "fuel"), (st.oxidizer, "oxidizer")):
            if pn not in spec.propellants:
                E("PROP", f"{p}: propellant '{pn}' not in the property library", field=f"{fp}.{role}",
                  options=[_go(f"Pick a {'oxidiser' if role == 'oxidizer' else 'fuel'} from the library", f"{fp}.{role}",
                               "or add this one to your library first (Library, in the top bar)")])
        if (e.thrust_vac_per_engine_N is None) == (e.tw_ignition is None):
            both = e.thrust_vac_per_engine_N is not None
            E("THRUST", f"{p}: specify exactly one of thrust_vac_per_engine_N or thrust_to_weight_ignition",
              field=f"{fp}.engine.thrust_to_weight_ignition",
              options=([_set("Keep the thrust per engine, clear the T/W", f"{fp}.engine.thrust_to_weight_ignition", None),
                        _set("Keep the T/W, clear the thrust per engine", f"{fp}.engine.thrust_vac_per_engine_N", None)]
                       if both else
                       [_go("Give a thrust-to-weight at ignition", f"{fp}.engine.thrust_to_weight_ignition"),
                        _go("Or a vacuum thrust per engine", f"{fp}.engine.thrust_vac_per_engine_N")]))
        if getattr(e, "use_upper_engine", False) and st.index != 1:
            E("ENGMATCH", f"{p}: use_upper_stage_engine is a first-stage option (stage 1 on a multiple of stage 2's "
                          "engines); turn it off here", field=f"{fp}.engine.use_upper_stage_engine",
              options=[{"label": "Turn it off", "path": f"{fp}.engine.use_upper_stage_engine", "value": False}])
        if e.geometry_method not in ("user", "book_mer"):
            E("ENGGEO", f"{p}: unknown engine geometry_method", field=f"{fp}.engine.geometry_method",
              options=[_set("Give the engine's dimensions myself", f"{fp}.engine.geometry_method", "user")])
        if e.geometry_method == "book_mer" and not e.cstar_mps:
            ix = st.index - 1
            opts = []
            combo = next((c for c in (getattr(spec, "propellant_combinations", None) or {}).values()
                          if getattr(c, "fuel", None) == st.fuel and getattr(c, "oxidizer", None) == st.oxidizer
                          and getattr(c, "cstar_ref_mps", None)), None)
            if combo is not None:
                opts.append({"label": f"Use the library's c* for {st.oxidizer}/{st.fuel}: {combo.cstar_ref_mps:,.0f} m/s",
                             "path": f"stages[{ix}].engine.cstar_mps", "value": float(combo.cstar_ref_mps),
                             "note": "the propellant combination table's reference value, which is theoretical "
                                     "rather than a delivered one; replace it with the engine's own if you have it"})
            opts.append({"label": "Give the engine length and exit diameter myself instead",
                         "path": f"stages[{ix}].engine.geometry_method", "value": "user",
                         "note": "the dimensions are then read from the two fields under this choice"})
            E("ENGGEO", f"{p}: sizing the engine from the Edberg & Costa relations needs a characteristic velocity c* "
                        f"(engine.cstar_mps, Table 8.12), and this stage has none",
              field=f"stages[{ix}].engine.cstar_mps", options=opts)
        if e.isp_vac_s <= 0:
            E("ISP", f"{p}: vacuum Isp must be positive", field=f"{fp}.engine.isp_vac_s",
              options=[_go("Pick a real engine (fills the Isp)", f"{fp}.engine.from_database")])
        # an Isp above what the chemistry allows (NASA CEA, when it is installed): cea_engine.above_ideal
        from . import cea_engine as _cea
        hi = _cea.above_ideal(st, getattr(spec, "mer", None), getattr(spec, "propellants", None))
        if hi is not None:
            fix = {f"{fp}.engine.isp_vac_s": round(hi["isp_vac_s"], 1)}
            if e.isp_sl_s is not None and hi["isp_sl_s"]:
                fix[f"{fp}.engine.isp_sl_s"] = round(hi["isp_sl_s"], 1)
            W("CEAISP", f"{p}: vacuum Isp {e.isp_vac_s:.1f} s is above the {hi['ideal']['isp_vac_s']:.1f} s that {st.oxidizer}/"
                        f"{st.fuel} can ideally give at O/F {st.of_ratio:g}, {e.chamber_pressure_Pa / 1e5:.1f} bar and area "
                        f"ratio {e.expansion_ratio:g} (NASA CEA, shifting equilibrium, no losses). Check the Isp, or the "
                        f"mixture ratio, chamber pressure and area ratio beside it",
              field=f"{fp}.engine.isp_vac_s",
              options=[{"label": f"Use CEA's estimate: {hi['isp_vac_s']:.1f} s in vacuum"
                                 + (f", {hi['isp_sl_s']:.1f} s at sea level" if len(fix) > 1 else ""), "set": fix,
                        "note": "As real engines deliver; Estimate the engine, at the top of the Engine section, shows how (docs/CEA.md)"}])
        if e.isp_sl_s is not None and e.isp_sl_s > e.isp_vac_s:
            why, where = "", "isp_vac_s"
            if getattr(e, "db_entry", None):
                try:
                    from . import engine_db as _db
                    row = _db.find(e.db_entry)
                except Exception:                                    # noqa: BLE001
                    row = {}
                if row.get("isp_vac_s") is None and row.get("isp_sl_s") is not None:
                    why = (f". The database entry '{e.db_entry}' gives a sea-level figure and no vacuum one, so "
                           f"the vacuum Isp here is still the design's own from before the engine was picked: "
                           f"type the engine's vacuum Isp")
                elif row.get("isp_sl_s") is None and row.get("isp_vac_s") is not None:
                    why, where = (f". The database entry '{e.db_entry}' gives a vacuum figure and no sea-level "
                                  f"one, so the sea-level Isp here is still the design's own: type the engine's, "
                                  f"or size the stage on vacuum Isp"), "isp_sl_s"
            E("ISP", f"{p}: sea-level Isp {e.isp_sl_s:.0f} s exceeds vacuum Isp {e.isp_vac_s:.0f} s{why}",
              field=f"stages[{st.index - 1}].engine.{where}",
              # with no vacuum Isp to size on, these were offered and refused next (review/REVIEW_26.md C8)
              options=[_go("Type the engine's vacuum Isp", f"{fp}.engine.isp_vac_s")] if not (e.isp_vac_s or 0) > 0 else
                     [_set(f"Clear the sea-level Isp and size on vacuum Isp", f"{fp}.engine.isp_sl_s", None,
                            "a stage that does not fly at sea level needs none; a first stage then takes its sea-level "
                            "thrust from its nozzle exit area")] if e.isp_mode != "weighted" else
                     [{"label": "Size on vacuum Isp, and clear the sea-level one",
                       "set": {f"{fp}.engine.isp_effective_mode": "vacuum", f"{fp}.engine.isp_sl_s": None}},
                      _go("Type the engine's sea-level Isp", f"{fp}.engine.isp_sl_s")])
        if e.isp_mode == "weighted" and e.isp_sl_s is None:
            E("ISP", f"{p}: weighted Isp needs isp_sl_s", field=f"{fp}.engine.isp_sl_s",
              options=[_set("Size on vacuum Isp instead", f"{fp}.engine.isp_effective_mode", "vacuum"),
                       _go("Type the sea-level Isp", f"{fp}.engine.isp_sl_s")])
        if e.isp_mode == "user" and not e.isp_user_s:
            E("ISP", f"{p}: user effective Isp missing", field=f"{fp}.engine.isp_effective_user_s",
              options=[_set("Weight sea-level and vacuum Isp (Eq. 4:18)" if e.isp_sl_s else "Size on vacuum Isp",
                            f"{fp}.engine.isp_effective_mode", "weighted" if e.isp_sl_s else "vacuum")])
        if e.isp_mode not in ("vacuum", "weighted", "user"):
            E("ISP", f"{p}: unknown isp_effective_mode", field=f"{fp}.engine.isp_effective_mode",
              options=[_set("Weight sea-level and vacuum Isp (Eq. 4:18)" if e.isp_sl_s else "Size on vacuum Isp",
                            f"{fp}.engine.isp_effective_mode", "weighted" if e.isp_sl_s else "vacuum")])
        if e.isp_mode == "vacuum" and st.index == 1 and e.isp_sl_s is not None:
            W("ISPVAC", f"{p}: vacuum Isp is used for the whole burn of a stage that lifts off in the atmosphere - optimistic")
        if e.n_engines < 1:
            E("NENG", f"{p}: n_engines must be >= 1", field=f"{fp}.engine.n_engines",
              options=[_set("One engine", f"{fp}.engine.n_engines", 1)])
        if e.tw_ignition is not None and not (_finite(e.tw_ignition) and e.tw_ignition > 0):
            # 0 passed and was refused later as "the strap-on boosters alone..." on vehicles with none (review/REVIEW_15.md
            # B1). The fix is a usual ignition T/W for the stage: 1.3 to lift off, 0.8 above it (ASSUMED, typical)
            tw = 1.3 if st.index == 1 else 0.8
            E("TWZERO", f"{p}: the thrust-to-weight at ignition is {e.tw_ignition!r}: it is a number above 0",
              field=f"{fp}.engine.thrust_to_weight_ignition",
              options=[_set(f"Use a T/W of {tw:g}", f"{fp}.engine.thrust_to_weight_ignition", tw,
                            "a usual ignition T/W for a " + ("first" if st.index == 1 else "upper") + " stage")])
        if e.mass_method == "user" and e.mass_user_kg is None:
            E("ENGMASS", f"{p}: user engine mass missing", field=f"{fp}.engine.mass_user_per_engine_kg",
              options=[_set("Use Edberg & Costa's engine mass relation (Table 8.9)", f"{fp}.engine.mass_method", "mer")])
        if e.mass_method not in ENGINE_MASS_METHODS:
            E("ENGMASS", f"{p}: unknown engine mass_method '{e.mass_method}'; expected one of "
                         f"{', '.join(ENGINE_MASS_METHODS)}", field=f"{fp}.engine.mass_method",
              options=[_set("Use Edberg & Costa's engine mass relation (Table 8.9)", f"{fp}.engine.mass_method", "mer")])
        if e.mass_method == "mer_calibrated":
            W("ENGCAL", f"{p}: the engine mass relation is being scaled by a factor measured against 16 real "
                        f"engines (R20). It removes the Edberg & Costa relation's median 24 % under-prediction for an "
                        f"ordinary engine, but over-predicts an exceptionally light one such as the Merlin 1D")
        if e.mass_method in ("mer", "mer_calibrated") and not (e.expansion_ratio and e.expansion_ratio > 1):
            E("EPS", f"{p}: expansion ratio must exceed 1" + _db_hint(e, "expansion_ratio"), field=f"{fp}.engine.expansion_ratio",
              options=[_go("Pick a real engine (fills the expansion ratio)", f"{fp}.engine.from_database"),
                       _set("Give the engine's mass myself instead", f"{fp}.engine.mass_method", "user",
                            "Edberg & Costa's engine relation needs the expansion ratio; a mass you give does not")])
        elif e.expansion_ratio is not None and e.expansion_ratio <= 1:      # the relation is not used: say it anyway
            W("EPSLOW", f"{p}: nozzle area ratio {e.expansion_ratio:g} is not above 1, which is a nozzle with no divergent part: it gives far less Isp than an expanding nozzle. The {e.isp_vac_s:g} s vacuum Isp given is used as it stands, and only the nozzle length follows the area ratio. Check the area ratio", field=f"{fp}.engine.expansion_ratio")
        if e.gimbal_method == "user" and not (_finite(e.gimbal_user_kg) and e.gimbal_user_kg >= 0):
            # it crashed in the mass budget with a TypeError (review/REVIEW_11.md A1)
            E("GIMB", f"{p}: the gimbal method 'user' needs the gimbal mass per engine", field=f"{fp}.engine.gimbal_user_per_engine_kg",
              options=[_set("Gimbal mass from Edberg & Costa's relation (Table 8.9)", f"{fp}.engine.gimbal_method", "mer"),
                       _set("No separate gimbal mass", f"{fp}.engine.gimbal_method", "none")])
        if e.gimbal_method == "mer" and e.chamber_pressure_Pa is None:       # 0 is ENGPC's, below (review/REVIEW_25.md)
            E("GIMB", f"{p}: the gimbal MER (Table 8.9) needs a chamber pressure" + _db_hint(e, "chamber_pressure_Pa")
                      + "; give one in the design file or set gimbal_method to 'none'", field=f"{fp}.engine.chamber_pressure_Pa",
              options=[_set("No separate gimbal mass", f"{fp}.engine.gimbal_method", "none"),
                       _go("Type the chamber pressure", f"{fp}.engine.chamber_pressure_Pa")])
        if e.chamber_pressure_Pa is not None and (not _finite(e.chamber_pressure_Pa) or e.chamber_pressure_Pa < 0
                                                   or e.chamber_pressure_Pa < CHAMBER_PC_MIN_PA):
            # -1 Pa reached the split optimiser and came back as "must be real number, not complex" (review/REVIEW_24.md)
            # 0.1 bar was accepted, and ran a stage away to a 4.2 km vehicle (review/REVIEW_23.md)
            _pc = e.chamber_pressure_Pa / 1e5 if _finite(e.chamber_pressure_Pa) else e.chamber_pressure_Pa
            # -1 Pa read "-1e-05 bar is below 2 bar" (review/REVIEW_26.md C8)
            _what = (f"is negative ({e.chamber_pressure_Pa:g} Pa)" if _finite(e.chamber_pressure_Pa) and e.chamber_pressure_Pa < 0
                     else f"{_pc:g} bar is below {CHAMBER_PC_MIN_PA / 1e5:g} bar")
            E("ENGPC", f"{p}: chamber pressure {_what}, "
                       "less than any rocket engine burns at", field=f"{fp}.engine.chamber_pressure_Pa",
              options=[_set("Use 70 bar", f"{fp}.engine.chamber_pressure_Pa", 7.0e6, "a usual pump-fed chamber"),
                       _set("Use 15 bar", f"{fp}.engine.chamber_pressure_Pa", 1.5e6, "a usual pressure-fed chamber")])
        if e.cycle and _known_cycles() and e.cycle not in _known_cycles():
            why = ("electric pumps are not modelled: their battery and motor masses are not in Edberg & Costa"
                   if e.cycle == "electric_pump" else f"the power cycles are {', '.join(sorted(_known_cycles()))}")
            low = str(e.cycle).strip().lower().replace(" ", "_").replace("-", "_")      # "Expander-Bleed" too
            E("CYCLE", f"{p}: unknown power cycle '{e.cycle}' - {why}", field=f"{fp}.engine.cycle",
              # "Staged_Combustion" was not offered as itself (review/REVIEW_23.md)
              options=([_set(f"Use '{low}'", f"{fp}.engine.cycle", low)] if low in _known_cycles() else [])
                      + [_set("No power cycle", f"{fp}.engine.cycle", None,
                            "the cycle changes no mass; it only adds the chamber-pressure check"),
                       _set("Gas generator", f"{fp}.engine.cycle", "gas_generator")])
        elif e.cycle and e.chamber_pressure_Pa:
            band = _cycle_band(e.cycle)
            if band and not (band[0] <= e.chamber_pressure_Pa <= band[1]):
                edge = band[0] if e.chamber_pressure_Pa < band[0] else band[1]
                W("CYCLEPC", f"{p}: chamber pressure {e.chamber_pressure_Pa/1e5:.0f} bar is outside the "
                             f"{band[0]/1e5:.0f}-{band[1]/1e5:.0f} bar band that {e.cycle.replace('_', ' ')} "
                             f"engines normally fly at - check the cycle or the pressure", field=f"{fp}.engine.chamber_pressure_Pa",
                  options=[_set(f"Set the chamber pressure to {edge / 1e5:,.0f} bar", f"{fp}.engine.chamber_pressure_Pa", edge,
                                "the nearest edge of the band; the Isp at a different pressure is yours to update")])
        if e.db_entry:
            # "filled" was said when the design already stated every field the row supplies, so nothing was: RD-0124 named
            # through an override flew the generic engine (review round 64, L1)
            _note = next((n for n in getattr(spec, "engine_db_notes", []) or []
                          if n.get("context") == fp.replace("[", ".").replace("]", "") + ".engine"), None)
            said = ""
            if _note is not None:
                fl = list(_note.get("filled") or [])
                kept = [o["field"] for o in _note.get("overridden") or []]
                unused = "mass_user_per_engine_kg" in fl and getattr(e, "mass_method", None) != "user"
                said = ((f" Filled: {', '.join(fl)}" if fl else " Nothing was filled: the design states every value it supplies")
                        + (" (the mass is not used while the engine mass method is not 'user')" if unused else "")
                        + (f"; the design keeps its own {', '.join(kept)}" if kept else "") + ".")
            W("ENGDB", f"{p}: engine data from the database entry '{e.db_entry}'.{said} These are public figures, not "
                       f"Edberg & Costa data, and not verified beyond the cited source")
        if st.structure_mode not in ("bottom_up", "aggregate_s"):
            E("STRUCT", f"{p}: unknown structure_mode", field=f"{fp}.structure_mode",
              options=[_set("Build the structure up from components", f"{fp}.structure_mode", "bottom_up")])
        if st.structure_mode == "aggregate_s" and not (st.structural_factor_s and 0 < st.structural_factor_s < 1):
            E("STRUCT", f"{p}: aggregate_s mode needs 0 < structural_factor_s < 1", field=f"{fp}.structural_factor_s",
              options=[_set("Build the structure up from components instead", f"{fp}.structure_mode", "bottom_up")])
        if st.tank.arrangement == "side_by_side":
            each = st.tank.each if st.tank.each is not None else 2
            try:                                         # 'two' answered a bare ValueError from int() (review round 64, M2)
                each = float(each)
            except (TypeError, ValueError):
                each = None
            if each is None or not math.isfinite(each) or each != int(each) or not 2 <= each <= 6:
                E("TANKARR", f"{p}: side-by-side tanks need 2 to 6 tanks per propellant (a single one would leave the stage "
                             "unbalanced)", field=f"{fp}.tank.tanks_per_propellant",
                  options=[_set("Two per propellant", f"{fp}.tank.tanks_per_propellant", 2)])
            else:
                from .tank_sizing import ring_tank_radius
                widest = 2 * ring_tank_radius(st.diameter_m / 2, 2 * int(each))
                if st.tank.diameter_m and st.tank.diameter_m > widest + 1e-9:
                    E("TANKARR", f"{p}: {2 * int(each)} tanks of {st.tank.diameter_m:g} m do not fit side by side in a "
                                 f"{st.diameter_m:g} m stage; the widest that do are {widest:.2f} m", field=f"{fp}.tank.diameter_m",
                      options=[_set("As wide as fits", f"{fp}.tank.diameter_m", None),
                               _set("Stack the tanks instead", f"{fp}.tank.arrangement", "separate")])
        elif st.tank.arrangement not in ("separate", "common_bulkhead"):
            E("TANKARR", f"{p}: unknown tank arrangement", field=f"{fp}.tank.arrangement",
              options=[_set("Separate tanks", f"{fp}.tank.arrangement", "separate")])

        from .tank_sizing import CONSTRUCTIONS, construction
        con = construction(st)
        if con not in CONSTRUCTIONS:
            narrow = st.tank.diameter_m and st.tank.diameter_m < st.diameter_m - 1e-9
            E("TANKCON", f"{p}: tank construction must be one of {', '.join(CONSTRUCTIONS)}, not {con!r}",
              field=f"{fp}.tank.construction",
              options=[_set("Inside a separate skin" if narrow else "Structural (the tank is the skin)", f"{fp}.tank.construction",
                            "skinned" if narrow else "structural")])
        elif con == "structural" and st.tank.diameter_m and st.tank.diameter_m < st.diameter_m - 1e-9:
            E("TANKCON", f"{p}: a structural tank is the stage's own skin, so it has the stage's diameter "
                         f"({st.diameter_m:g} m), but its tank diameter is {st.tank.diameter_m:g} m",
              field=f"{fp}.tank.construction",
              options=[{"label": "Put the tank inside a separate skin", "path": f"{fp}.tank.construction",
                        "value": "skinned", "note": "the skin at the stage diameter carries the loads; its mass is added"},
                       {"label": "Give the tank the stage's diameter", "path": f"{fp}.tank.diameter_m", "value": None},
                       {"label": "Leave the tank exposed (no skin over it)", "path": f"{fp}.tank.construction",
                        "value": "exposed", "note": "the stage necks in at the tank, as Delta II's second stage does"}])
        feed = getattr(e, "feed_system", "pump")
        if feed not in ("pump", "pressure_fed"):
            E("FEED", f"{p}: feed system must be pump or pressure_fed, not {feed!r}", field=f"{fp}.engine.feed_system",
              options=[_set("Pump-fed", f"{fp}.engine.feed_system", "pump")])
        elif feed == "pressure_fed":
            wrong = [r for r in ("fuel", "oxidizer") if st.tank.mass_method[r] != "pressure_vessel"]
            # the two refusals of a switch to pressure feed come together, and each fix cleared only its own: 0 of 10
            # sized in 5 of 5 cases (review/REVIEW_5.md C1). Each fix then sets both: the method and the least pressure
            _pc = e.chamber_pressure_Pa
            _low = [r for r in ("fuel", "oxidizer") if _pc and st.tank.pressure_Pa[r] <= _pc]
            _pmin = (math.floor(_pc / 1e4 + 1e-9) + 1) * 1e4 if _low else None
            both_fix = ({f"{fp}.tank.mass_method_{r}": "pressure_vessel" for r in wrong}
                        | {f"{fp}.tank.pressure_{r}_Pa": _pmin for r in _low}) if (wrong and _low) else None
            if wrong:
                E("FEED", f"{p}: a pressure-fed stage's tank walls come from the pressure they hold, so its tanks "
                          f"use the pressure-vessel method; {'both use' if len(wrong) == 2 else 'the ' + wrong[0] + ' tank uses'} another (the Table "
                          f"8.6/8.7 relations are fits to pump-fed tanks at a few bar)",
                  field=f"{fp}.tank.mass_method_{wrong[0]}",
                  options=[{"label": f"Size {'both tanks' if len(wrong) == 2 else 'the ' + wrong[0] + ' tank'} as pressure vessels"
                                     + (f", at the minimum viable pressure, {_pmin / 1e5:,.1f} bar" if both_fix else ""),
                            "set": both_fix or {f"{fp}.tank.mass_method_{r}": "pressure_vessel" for r in wrong}}
                           | ({"note": "just above the chamber pressure, with no injector or line losses: a real design "
                                       "needs more, so raise it by those losses once you know them"} if both_fix else {})])
            if not e.chamber_pressure_Pa:
                band0 = _cycle_band("pressure_fed")
                E("FEED", f"{p}: a pressure-fed stage needs the chamber pressure, which its tanks must exceed",
                  field=f"{fp}.engine.chamber_pressure_Pa",
                  options=([_set(f"Use {band0[1] / 1e5:,.0f} bar, the top of the pressure-fed band", f"{fp}.engine.chamber_pressure_Pa",
                                 band0[1], "pressure-fed engines fly at "
                                 f"{band0[0] / 1e5:,.0f}-{band0[1] / 1e5:,.0f} bar; the Isp at it is yours to set")] if band0 else [])
                          + [_set("Pump-fed instead", f"{fp}.engine.feed_system", "pump")])
            else:
                # Both tanks in ONE refusal when both are low: two refusals joined by a semicolon read as one, and
                # fixing the fuel tank then seemed to uncover the oxidiser's (reported 2026-12-09). The one-click fix
                # sets every low tank to the least that can work - just above the chamber pressure, rounded up to
                # the next 0.1 bar - and says that it carries no injector or line losses, which are the design's.
                low = [r for r in ("fuel", "oxidizer") if st.tank.pressure_Pa[r] <= e.chamber_pressure_Pa]
                if low:
                    word = {"fuel": "fuel", "oxidizer": "oxidiser"}
                    p_min = (math.floor(e.chamber_pressure_Pa / 1e4 + 1e-9) + 1) * 1e4
                    both = len(low) == 2
                    E("FEED", f"{p}: the {' and '.join(word[r] for r in low)} tank{'s' if both else ''} must hold more "
                              f"than the chamber pressure to push the propellant in (Edberg & Costa Sec. 4.7.5): "
                              + ", ".join(f"{word[r]} {st.tank.pressure_Pa[r] / 1e5:,.1f} bar" for r in low)
                              + f", against {e.chamber_pressure_Pa / 1e5:,.1f} bar in the chamber. Set "
                              f"{'them' if both else 'it'} to the chamber pressure plus your design's injector and line losses",
                      field=f"{fp}.tank.pressure_{low[0]}_Pa",
                      options=[{"label": f"Set {'both tanks' if both else 'the ' + word[low[0]] + ' tank'} to the minimum "
                                         f"viable pressure, {p_min / 1e5:,.1f} bar"
                                         + (", sized as pressure vessels" if both_fix else ""),
                                "set": both_fix or {f"{fp}.tank.pressure_{r}_Pa": p_min for r in low},
                                "note": "just above the chamber pressure, with no injector or line losses: a real design "
                                        "needs more, so raise it by those losses once you know them"}])
            band = _cycle_band("pressure_fed")
            if band and e.chamber_pressure_Pa and e.chamber_pressure_Pa > band[1]:
                # a pressure-fed stage at a pump-fed chamber pressure: tanks that hold it are so heavy the sizing often
                # cannot close. The fix offered is the top of the band such engines fly at, with the tanks just above
                # it (no injector or line losses: the note says so)
                tp = (math.floor(band[1] / 1e4 + 1e-9) + 1) * 1e4
                W("FEEDPC", f"{p}: {e.chamber_pressure_Pa / 1e5:,.0f} bar in the chamber is a pump-fed engine's pressure; "
                            f"pressure-fed engines fly at {band[0] / 1e5:,.0f}-{band[1] / 1e5:,.0f} bar, because the tanks "
                            "must hold more than the chamber, and at this pressure they are so heavy the sizing may not close",
                  field=f"{fp}.engine.chamber_pressure_Pa",
                  options=[{"label": f"Use a pressure-fed chamber pressure: {band[1] / 1e5:,.0f} bar, tanks at {tp / 1e5:,.1f} bar",
                            "set": {f"{fp}.engine.chamber_pressure_Pa": band[1], f"{fp}.tank.pressure_fuel_Pa": tp,
                                    f"{fp}.tank.pressure_oxidizer_Pa": tp},
                            "note": "the top of the band pressure-fed engines fly at, with each tank just above it and no "
                                    "injector or line losses. A lower chamber pressure also lowers the Isp: set the Isp "
                                    "your engine gives at this pressure"}])
            if e.mass_method in ("mer", "mer_calibrated"):
                W("FEEDENG", f"{p}: the engine's mass is Edberg & Costa's pump-fed relation (Table 8.9): Edberg & Costa have none "
                             "for a pressure-fed engine, which has no turbomachinery but a heavier chamber at the same "
                             "thrust. Give its mass if you know it", field=f"{fp}.engine.mass_method",
                  options=[_set("Give the engine's mass myself", f"{fp}.engine.mass_method", "user",
                                "then type it in the engine-mass field that appears under the choice")])

        if st.tank.dome_AR < 1:
            E("DOME", f"{p}: dome aspect ratio must be >= 1", field=f"{fp}.tank.dome_aspect_ratio",
              options=[_set("Hemispherical domes (1)", f"{fp}.tank.dome_aspect_ratio", 1.0, "the deepest legal dome")])
        by_volume = _set("Size it by its volume (Table 8.7)", None, "akin_volume",
                         "Edberg & Costa's relation for a tank of any storable propellant or LH2, from its volume")
        for role in ("fuel", "oxidizer"):
            m = st.tank.mass_method[role]
            if m not in TANK_METHODS:
                E("TANKM", f"{p} {role} tank: unknown tank mass method {m!r} - the methods are "
                           f"{', '.join(sorted(TANK_METHODS))}", field=f"{fp}.tank.mass_method_{role}",
                  options=[dict(by_volume, path=f"{fp}.tank.mass_method_{role}")])
            if m == "pressure_vessel" and st.tank.pressure_Pa[role] <= 0:
                E("TANKP", f"{p}: pressure_vessel needs tank pressure for {role}", field=f"{fp}.tank.pressure_{role}_Pa",
                  options=[_set("Use 3 bar", f"{fp}.tank.pressure_{role}_Pa", 3.0e5,
                                "the tank pressure the shipped designs assume for a pump-fed stage"),
                           dict(by_volume, path=f"{fp}.tank.mass_method_{role}")])
            if m == "mass_fraction" and st.tank.mass_fraction[role] <= 0:
                E("TANKF", f"{p}: mass_fraction method needs a fraction", field=f"{fp}.tank.mass_fraction_{role}",
                  options=[dict(by_volume, path=f"{fp}.tank.mass_method_{role}")])
            elif m == "mass_fraction" and st.tank.mass_fraction[role] > TANK_FRACTION_MAX:
                # 1.5, a tank heavier than its propellant, ran the sizing away (review/REVIEW_21.md B3)
                E("TANKF", f"{p}: the {role} tank's mass fraction is {st.tank.mass_fraction[role]:g}: a tank weighing "
                           f"more than {TANK_FRACTION_MAX:g} of its propellant is not a launch-vehicle tank",
                  field=f"{fp}.tank.mass_fraction_{role}",
                  options=[_set("Use 0.05", f"{fp}.tank.mass_fraction_{role}", 0.05, "a typical tank, a few per cent of "
                                "its propellant"), dict(by_volume, path=f"{fp}.tank.mass_method_{role}")])
        if e.geometry_method == "user" and (e.exit_diameter_m <= 0 or e.length_m <= 0):   # book_mer computes them
            cmb = next((c for c in (getattr(spec, "propellant_combinations", None) or {}).values()
                        if getattr(c, "fuel", None) == st.fuel and getattr(c, "oxidizer", None) == st.oxidizer
                        and getattr(c, "cstar_ref_mps", None)), None)
            dims = []
            if e.chamber_pressure_Pa and (e.cstar_mps or cmb):
                ch = {f"{fp}.engine.geometry_method": "book_mer"}
                if not e.cstar_mps:
                    ch[f"{fp}.engine.cstar_mps"] = float(cmb.cstar_ref_mps)
                dims.append({"label": "Size the engine from the Edberg & Costa relations" + ("" if e.cstar_mps else
                             f", with the library's c* ({cmb.cstar_ref_mps:,.0f} m/s)"), "set": ch,
                             "note": "length and exit diameter from the thrust, chamber pressure, expansion ratio and c* "
                                     "(Table 8.12); the library's c* is theoretical, replace it with the engine's if known"})
            dims.append(_go("Pick a real engine (fills its size)", f"{fp}.engine.from_database"))
            E("ENGDIM", f"{p}: engine length/exit diameter must be positive",
              field=f"{fp}.engine.{'length_m' if e.length_m <= 0 else 'exit_diameter_m'}", options=dims)
        if not (0 <= e.embed_fraction <= 1):
            near = min(max(e.embed_fraction, 0.0), 1.0)
            E("EMBED", f"{p}: embed fraction must be in [0,1]", field=f"{fp}.engine.embed_fraction",
              options=[_set(f"Set it to {near:g}", f"{fp}.engine.embed_fraction", near, "the nearest legal value")])
        if st.structure_mode == "aggregate_s":
            W("AGG", f"{p}: aggregate_s mode: component masses are NOT computed; inert mass is smeared in the mass properties")
    if spec.dv_mode == "fractions" and (not spec.dv_fractions or len(spec.dv_fractions) != N):
        E("DVFRAC", "dv_fractions must have one entry per stage", field="vehicle.dv_fractions",
          options=[_set(f"Split it equally, {100 / N:.1f} % each" if N else "Split it equally", "vehicle.dv_fractions",
                        [round(1.0 / N, 6)] * N if N else None, "a starting point; the split optimiser can then find the best")] if N else None)
    # the thrust-to-weight search's ranges: two positive numbers, the lower first
    for key, rng in (("tw_liftoff_range", getattr(spec, "tw_liftoff_range", None)),
                     ("tw_upper_range", getattr(spec, "tw_upper_range", None))):
        if rng is None:
            continue
        ok = (len(rng) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in rng)
              and 0 < rng[0] < rng[1])
        if not ok:
            dflt = [1.2, 2.5] if key == "tw_liftoff_range" else [0.5, 1.5]
            E("TWRANGE", f"vehicle.{key} must be two numbers [lowest, highest] with 0 < lowest < highest, not {list(rng)}",
              field=f"vehicle.{key}", options=[_set(f"Use the default range, {dflt[0]:g}-{dflt[1]:g}", f"vehicle.{key}", dflt)])
    if getattr(spec, "optimise_tw", False) and spec.optimise_dv:
        from .optimization import tw_stages
        if not tw_stages(spec):
            W("TWNONE", "thrust-to-weight optimisation is on, but every stage has a fixed thrust (a real engine or a "
                        "thrust typed in), so there is no T/W left to choose", field="vehicle.optimise_thrust_to_weight",
              options=[_set("Turn the thrust-to-weight search off", "vehicle.optimise_thrust_to_weight", False)])
    if spec.dv_mode == "fixed" and (not spec.dv_fixed or len(spec.dv_fixed) != N):
        E("DVFIX", "dv_fixed_mps must have one entry per stage", field="vehicle.dv_fixed_mps",
          options=[{"label": "Split the delta-v by fractions instead, equally", "note": "a starting point; the split optimiser can then find the best",
                    "set": {"vehicle.dv_allocation_mode": "fractions", "vehicle.dv_fractions": [round(1.0 / N, 6)] * N}}] if N else None)
    if getattr(spec, "optimise_dv", False):
        # Caught here rather than at the optimiser, because a design that asks for an objective the tool
        # cannot compute should say so when it is checked, not after a search has already run.
        if spec.optimise_objective not in ("glom", "cost", "payload"):
            E("OPTOBJ", f"vehicle.optimise_objective must be glom, cost or payload, "
                        f"not {spec.optimise_objective!r}", field="vehicle.optimise_objective",
              options=[_set("Optimise for the lightest vehicle", "vehicle.optimise_objective", "glom")])
        if N < 2:
            W("OPTONE", "optimise_dv_split is on, but a single-stage vehicle has no allocation to optimise",
              field="vehicle.optimise_dv_split", options=[_set("Turn the split optimisation off", "vehicle.optimise_dv_split", False)])
    # a design that names a real engine and then keeps a different Isp, thrust or propellant is nearly always a
    # template that
    # was only half-edited; the database never overrides the design file, so this has to be said out loud
    for note in getattr(spec, "engine_db_notes", []) or []:
        for ov in note.get("overridden") or []:
            W("ENGDBOVR", f"{note['context']}: '{note['entry']}' gives {ov['field']} = {_num(ov['database'])}, but "
                          f"the design keeps its own {_num(ov['design'])}. The database never overrides a value "
                          f"you wrote - delete the line to use the real engine's figure")
        for sk in note.get("skipped") or []:
            W("ENGDBSKIP", f"{note['context']}: '{note['entry']}' gives {sk['field']} = {_num(sk['database'])}, "
                           f"not applied because {sk['why']}")
        if note.get("missing"):
            W("ENGDBMISS", f"{note['context']}: the entry '{note['entry']}' does not supply "
                           f"{', '.join(note['missing'])}; those keep whatever the design file says")
    # the same rule for a named propellant combination: it fills what is absent and never overrides, so a stage
    # that names LOX/RP-1 and then declares LH2 has to be told about rather than quietly sized on the mixture
    for note in getattr(spec, "propellant_combination_notes", []) or []:
        if note.get("missing"):
            W("COMBOMISS", f"{note['context']}: combination '{note['entry']}' supplies no "
                           f"{', '.join(note['missing'])}; those keep whatever the design file says")
    if spec.boosters:
        _check_boosters(spec, E, W)
        if getattr(spec.boosters, "kind", "solid") == "solid" and spec.boosters.inert_mass_method == _solid_inert.IN_RANGE:
            warns.append(Issue("INFO", "CASERANGE", "strap-on boosters: the in-range rule gives a booster Kibbey's nominal "
                                                    "relation (the whole stage) at every size - the STAR-motor fit is for "
                                                    "upper-stage motors, which carry no thrust vector control or flight "
                                                    "structure", "boosters.inert_mass_method"))
    # choices that exclude each other (choice_rules): the page never offers them, and a design that has them anyway
    # - written by hand, or from before the rule - is refused here, with the input to change and the ways out
    from .choice_rules import spec_conflicts
    for c in spec_conflicts(spec):
        (W if c.get("severity") == "warning" else E)("CHOICE", c["message"], field=c["field"], options=c.get("options"))
    if errs:
        _raise_input(errs)
    return warns


def _check_solid_stage(st, spec, E, W) -> list:
    """Input checks specific to a serial solid stage (Edberg & Costa Sec. 8.5)."""
    p = f"stage {st.index} (solid)"
    fp = f"stages[{st.index - 1}]"
    out = []
    mo = st.motor
    if mo is None:
        E("MOTOR", f"{p}: a solid stage needs a 'motor' block", field=f"{fp}.stage_type",
          options=[_go("Switch the stage to liquid, or back to solid to rebuild its motor", f"{fp}.stage_type")])
        return out
    if st.propellant not in spec.solid_propellants:
        E("SOLIDPROP", f"{p}: solid propellant '{st.propellant}' is not in the solid-propellant library",
          field=f"{fp}.propellant", options=[_go("Pick a solid propellant from the library", f"{fp}.propellant",
                                                  "or add this one to your library first (Library, in the top bar)")])
    if mo.n_motors != 1:
        E("NMOTOR", f"{p}: a serial solid stage must have exactly one casing (use strap-on boosters for clusters)",
          field=f"{fp}.motor.n_motors", options=[_set("One casing", f"{fp}.motor.n_motors", 1)])
    if mo.expansion_ratio is not None and mo.expansion_ratio <= 1:          # review round 54: 1 sized with 282 s
        W("EPSLOW", f"{p}: nozzle area ratio {mo.expansion_ratio:g} is not above 1, which is a nozzle with no divergent part: it gives far less Isp than an expanding nozzle. The {mo.isp_vac_s:g} s vacuum Isp given is used as it stands, and only the nozzle length follows the area ratio. Check the area ratio", field=f"{fp}.motor.expansion_ratio")
    given = {"tw_ignition": mo.tw_ignition, "fixed_thrust": mo.thrust_vac_total_N, "burn_time": mo.burn_time_s}
    words = {"tw_ignition": "From thrust/weight at ignition", "fixed_thrust": "Fixed thrust", "burn_time": "From burn time"}
    leaf = {"tw_ignition": "thrust_to_weight_ignition", "fixed_thrust": "thrust_vac_total_N", "burn_time": "burn_time_s"}
    usable = [m for m in ("tw_ignition", "fixed_thrust", "burn_time") if given[m]]
    if mo.thrust_mode not in ("tw_ignition", "fixed_thrust", "burn_time"):
        E("SOLIDTHRUST", f"{p}: thrust_mode must be tw_ignition, fixed_thrust or burn_time", field=f"{fp}.motor.thrust_mode",
          options=[_set(f"{words[usable[0]]} (its value is set)", f"{fp}.motor.thrust_mode", usable[0])] if usable else
                  [_go("Pick how the thrust is set", f"{fp}.motor.thrust_mode")])
    for m, v in given.items():
        if m == mo.thrust_mode and v is not None and not (_finite(v) and v > 0):
            # a T/W of -1 was accepted on a solid stage (review/REVIEW_16.md), as 0 had been on a liquid one
            E("SOLIDTHRUST", f"{p}: {leaf[m].replace('_', ' ')} is {v!r}: it is a number above 0",
              field=f"{fp}.motor.{leaf[m]}",
              options=([_set("Clear it (not the thrust mode in use)", f"{fp}.motor.{leaf[m]}", None)]
                       if m != mo.thrust_mode else
                       [_set(f"{words[u]} instead (its value is set)", f"{fp}.motor.thrust_mode", u)
                        for u in usable if u != m and given[u] and _finite(given[u]) and given[u] > 0]
                       + [_set("Use a T/W of 1.5", f"{fp}.motor.thrust_to_weight_ignition", 1.5,
                               "a usual ignition T/W for a solid stage (assumed)")] *
                       (m == "tw_ignition")))
    if mo.thrust_mode in given and not given[mo.thrust_mode]:
        E("SOLIDTHRUST", f"{p}: thrust_mode '{mo.thrust_mode}' needs the matching input to be set",
          field=f"{fp}.motor.{leaf[mo.thrust_mode]}",
          options=[_set(f"{words[m]} instead (its value is set)", f"{fp}.motor.thrust_mode", m) for m in usable])
    if mo.casing_mass_method not in CASING_METHODS:
        E("CASING", f"{p}: unknown casing_mass_method '{mo.casing_mass_method}'; expected one of "
                    f"{', '.join(CASING_METHODS)}", field=f"{fp}.motor.casing_mass_method",
          options=[_set(f"Use '{CASING_METHODS[0]}'", f"{fp}.motor.casing_mass_method", CASING_METHODS[0])])
    elif mo.casing_mass_method == "mass_fraction" and not (mo.casing_mass_fraction or 0) > 0:
        # refused here, at once, rather than as a delta-v split failure 45 s later (review round 54, P2)
        E("CASING", f"{p}: casing_mass_method 'mass_fraction' needs casing_mass_fraction above 0, and it is "
                    f"{mo.casing_mass_fraction!r}", field=f"{fp}.motor.casing_mass_fraction",
          options=[_set("Use Edberg & Costa's composite casing (Eq. 8:18, k = 0.1154)", f"{fp}.motor.casing_mass_method",
                        "book_composite"),
                   _go("Type the casing mass fraction", f"{fp}.motor.casing_mass_fraction")])
    elif mo.casing_mass_method == "user_mass" and (mo.casing_mass_kg is None or mo.casing_mass_kg < 0):
        E("CASING", f"{p}: casing_mass_method 'user_mass' needs casing_mass_kg of 0 or more, and it is "
                    f"{mo.casing_mass_kg!r}", field=f"{fp}.motor.casing_mass_kg",
          options=[_set("Use Edberg & Costa's composite casing (Eq. 8:18, k = 0.1154)", f"{fp}.motor.casing_mass_method",
                        "book_composite"),
                   _go("Type the casing mass", f"{fp}.motor.casing_mass_kg")])
    elif mo.casing_mass_method == _solid_inert.IN_RANGE:
        lo, hi = _solid_inert.RELATIONS["star_motor"].valid_kg
        out.append(Issue("INFO", "CASERANGE",
                         f"{p}: each relation in its fitted range - the STAR-motor fit (motor only, with skirts, "
                         f"interstage, avionics and wiring added) for {lo:,.0f}-{hi:,.0f} kg of propellant, Kibbey's "
                         f"nominal relation (the whole stage) above, handed over from {hi / _solid_inert.IN_RANGE_BAND:,.0f} kg. "
                         f"Inside the hand-over the stage's inert mass can FALL as propellant grows, because the "
                         f"avionics and skirts the STAR fit adds are inside Kibbey's figure, so an optimiser tends to "
                         f"put the stage at {hi:,.0f} kg (docs/SOLID_RELATIONS_DATA.md)"))
        if getattr(st, "inert_margin_fraction", 0.0) > 1e-9:
            W("CASEMARGIN", f"{p}: if the stage sizes above {hi / _solid_inert.IN_RANGE_BAND:,.0f} kg of propellant, its "
                            f"{100 * st.inert_margin_fraction:.0f}% mass growth margin sits on Kibbey's relation (all of it "
                            f"above {hi:,.0f} kg), which is fitted to stages that have already flown; there, consider setting "
                            f"inert_mass_margin_fraction to 0. Below, it sits on the STAR fit's build-up as usual")
    elif sm.is_stage_level(mo.casing_mass_method):
        rel = _solid_inert.get(mo.casing_mass_method)
        W("CASESTAGE", f"{p}: '{mo.casing_mass_method}' predicts the WHOLE STAGE inert mass, so skirts, "
                       f"interstage, avionics and wiring are NOT added separately - they are inside it. "
                       f"Published scatter {100 * rel.scatter:.0f}%")
        if not rel.in_range(st.m_prop_loaded_kg if hasattr(st, "m_prop_loaded_kg") else 0.0):
            pass                                  # the propellant load is not known at validation time
        if getattr(st, "inert_margin_fraction", 0.0) > 1e-9:
            W("CASEMARGIN", f"{p}: a {100 * st.inert_margin_fraction:.0f}% mass growth margin sits on top of a "
                            f"relation fitted to stages that have already flown; consider setting "
                            f"inert_mass_margin_fraction to 0 with a published relation")
    # Naming a real motor and then not using its mass is the quietest way to get a wrong answer here, and
    # it happens by default: the engine database fills casing_mass_fraction from the motor's own published
    # inert/propellant ratio, but a stage that already states a book_* method keeps that method, and the
    # real figure sits in the file doing nothing. On a Star 31 that is 148 kg of Edberg & Costa motor against 98 kg
    # of real motor - 51% heavy on a stage whose whole point was to be real hardware.
    if getattr(mo, "db_entry", None) and mo.casing_mass_fraction and mo.casing_mass_method.startswith("book_"):
        from .solid_motor import K_SRM
        k_book = K_SRM["steel"] if mo.casing_mass_method == "book_steel" else K_SRM["composite"]
        W("CASEDB", f"{p}: the motor is '{mo.db_entry}', whose published inert/propellant ratio is "
                    f"{mo.casing_mass_fraction:.4f}, but casing_mass_method is '{mo.casing_mass_method}', "
                    f"which uses k = {k_book:.4f} instead - "
                    f"{abs(k_book / mo.casing_mass_fraction - 1) * 100:.0f}% "
                    f"{'heavier' if k_book > mo.casing_mass_fraction else 'lighter'} than the real motor. "
                    f"Set casing_mass_method to 'mass_fraction' to use the hardware's own mass, or clear "
                    f"from_database if a generic motor was meant")
    # Say which of the two worlds this stage is in, because a trade between a real motor and a notional one
    # is only readable if each stage declares which it is.
    if getattr(mo, "db_entry", None) and mo.casing_mass_method == "mass_fraction":
        out.append(Issue("INFO", "CASEDB",
                         f"{p}: real motor '{mo.db_entry}', using its own published inert/propellant ratio "
                         f"{mo.casing_mass_fraction:.4f} rather than a generic relation"))
    elif mo.casing_mass_method.startswith("book_") and not getattr(mo, "db_entry", None):
        out.append(Issue("INFO", "CASEGEN",
                         f"{p}: notional motor sized by {mo.casing_mass_method} (Edberg & Costa Eq. 8:18). Measured "
                         f"against 55 real motors this constant runs about 26-51% high above 200 kg of "
                         f"propellant and about 36% low below 100 kg; 'star_motor' is the size-dependent "
                         f"alternative for an upper-stage-class motor"))
    if not (0 <= mo.embed_fraction <= 1):
        # a solid's nozzle embed fraction went unchecked: 1.5 sized the skirt for 150 % of the nozzle (round 54, SM1)
        near = min(max(mo.embed_fraction, 0.0), 1.0)
        E("EMBED", f"{p}: nozzle embed fraction must be in [0,1]", field=f"{fp}.motor.embed_fraction",
          options=[_set(f"Set it to {near:g}", f"{fp}.motor.embed_fraction", near, "the nearest legal value")])
    if mo.casing_volume_factor < 1.0:
        E("CASEVOL", f"{p}: casing_volume_factor must be >= 1 (Edberg & Costa Eq. 8:24 uses 1.12)", field=f"{fp}.motor.casing_volume_factor",
          options=[_set("Use Edberg & Costa's 1.12 (Eq. 8:24)", f"{fp}.motor.casing_volume_factor", 1.12)])
    if mo.dome_AR < 1.0:
        E("DOME", f"{p}: dome aspect ratio must be >= 1", field=f"{fp}.motor.dome_aspect_ratio",
          options=[_set("Hemispherical domes (1), as Edberg & Costa recommend for a solid motor", f"{fp}.motor.dome_aspect_ratio", 1.0)])
    if mo.dome_AR > 1.0 + 1e-9:
        W("DOME", f"{p}: Edberg & Costa recommend hemispherical domes (AR = 1) for solid motors because of the high internal pressure")
    if mo.isp_vac_s <= 0:
        E("ISP", f"{p}: vacuum Isp must be positive", field=f"{fp}.motor.isp_vac_s",
          options=[_go("Pick a real motor (fills the Isp)", f"{fp}.motor.from_database")])
    if mo.isp_mode == "weighted" and mo.isp_sl_s is None:
        E("ISP", f"{p}: weighted Isp needs isp_sl_s", field=f"{fp}.motor.isp_sl_s",
          options=[_set("Size on vacuum Isp instead", f"{fp}.motor.isp_effective_mode", "vacuum")])
    dims_given = bool(mo.nozzle_length_m and mo.exit_diameter_m)
    lib_cstar = getattr(spec.solid_propellants.get(st.propellant), "c_star_mps", 0.0) if st.propellant in spec.solid_propellants else 0.0
    if mo.nozzle_geometry_method not in ("user", "book_mer"):
        E("NOZGEO", f"{p}: unknown nozzle_geometry_method", field=f"{fp}.motor.nozzle_geometry_method",
          options=[_set("Nozzle dimensions I give" if dims_given else "Nozzle from the Edberg & Costa relations",
                        f"{fp}.motor.nozzle_geometry_method", "user" if dims_given else "book_mer")])
    if mo.nozzle_geometry_method == "book_mer" and not mo.cstar_mps:
        opts = [_set(f"Use the propellant library's c* for {st.propellant}: {lib_cstar:,.0f} m/s", f"{fp}.motor.cstar_mps",
                     float(lib_cstar), "the library's value (Edberg & Costa Table 4.7)")] if lib_cstar else []
        if dims_given:
            opts.append(_set("Use the nozzle dimensions already typed", f"{fp}.motor.nozzle_geometry_method", "user"))
        E("NOZGEO", f"{p}: nozzle geometry 'book_mer' needs cstar_mps", field=f"{fp}.motor.cstar_mps", options=opts or None)
    if mo.nozzle_geometry_method == "user" and not dims_given:
        E("NOZGEO", f"{p}: nozzle geometry 'user' needs nozzle_length_m and exit_diameter_m",
          field=f"{fp}.motor.{'nozzle_length_m' if not mo.nozzle_length_m else 'exit_diameter_m'}",
          options=[_set("Size the nozzle from the Edberg & Costa relations", f"{fp}.motor.nozzle_geometry_method", "book_mer")]
          if (mo.cstar_mps or lib_cstar) else None)
    if st.startup_time_s:
        W("SOLIDSTART", f"{p}: Edberg & Costa assume instantaneous SRM ignition (no start-up propellant); "
                        f"startup_time_s = {st.startup_time_s} s is being charged anyway")
    if st.residual_fraction > 0:
        W("SOLIDRESID", f"{p}: Edberg & Costa's SRM sizing assumes no residual propellant; {st.residual_fraction:.1%} "
                        "is being carried as slivers/slag (more conservative)")
    return out


def _check_boosters(spec, E, W) -> None:
    b = spec.boosters
    if not (0 <= (b.inert_margin_fraction or 0.0) < 1):
        E("IMARG", f"strap-on boosters: inert mass growth margin out of range (0 to 1; it is {b.inert_margin_fraction:g})",
          field="boosters.inert_mass_margin_fraction",
          options=[_set("Set it to 0 (no margin)", "boosters.inert_mass_margin_fraction", 0.0, "the lowest legal value")])
    if b.attach_stage != 1:
        E("BOOSTSTAGE", "strap-on boosters must be attached to stage 1 in this version", field="boosters.attach_stage", options=[{"label": "Attach them to stage 1", "path": "boosters.attach_stage", "value": 1, "note": "the only stage this version models strap-ons on"}])
    if b.kind not in ("solid", "liquid"):
        E("BOOSTKIND", "booster type must be 'solid' or 'liquid'", field="boosters.type",
          options=[_set("Solid boosters", "boosters.type", "solid")])
    if b.n_total < 1:
        E("BOOSTN", "n_total must be >= 1", field="boosters.n_total",
          # with none lit on the ground, two boosters were refused again for the lighting (review/REVIEW_22.md 5)
          options=[{"label": "Two boosters, lit on the ground", "set": {"boosters.n_total": 2, "boosters.n_ground_lit": 2},
                    "note": "a balanced pair"}, _go("Or remove the boosters", "boosters")])
    if not 0 <= b.n_ground_lit <= b.n_total:
        near = min(max(b.n_ground_lit, 1), max(b.n_total, 1))
        E("BOOSTN", "n_ground_lit must be between 0 and n_total", field="boosters.n_ground_lit",
          options=[_set(f"Light {near} on the ground", "boosters.n_ground_lit", near, "the nearest legal number")])
    if b.n_ground_lit == 0 and b.n_total >= 1:
        E("BOOSTN", "at least one booster group must be ground-lit (air-lit-only sets are not modelled)",
          field="boosters.n_ground_lit", options=[_set(f"Light all {b.n_total} on the ground", "boosters.n_ground_lit", b.n_total)])
    if b.n_ground_lit < b.n_total:
        W("BOOSTAIR", f"{b.n_total - b.n_ground_lit} air-lit boosters are assumed to ignite exactly when the "
                      "ground-lit group burns out")
    if b.kind == "solid" and b.propellant not in spec.solid_propellants:
        E("BOOSTPROP", f"booster propellant '{b.propellant}' is not in the solid-propellant library", field="boosters.propellant",
          options=[_go("Pick a solid propellant from the library", "boosters.propellant")])
    if b.kind == "liquid":
        if not (b.fuel in spec.propellants and b.oxidizer in spec.propellants and b.of_ratio):
            bad = "fuel" if b.fuel not in spec.propellants else "oxidizer" if b.oxidizer not in spec.propellants else "mixture_ratio_OF"
            st1 = spec.stages[0] if spec.stages and not spec.stages[0].is_solid else None
            E("BOOSTPROP", "a liquid booster needs fuel, oxidizer and mixture_ratio_OF from the propellant library",
              field=f"boosters.{bad}",
              options=[{"label": f"Burn what the core burns ({st1.oxidizer}/{st1.fuel}, O/F {st1.of_ratio:g})",
                        "set": {"boosters.fuel": st1.fuel, "boosters.oxidizer": st1.oxidizer, "boosters.mixture_ratio_OF": st1.of_ratio}}]
              if st1 else [_go("Pick the booster's propellants", f"boosters.{bad}")])
        if b.inert_mass_method not in ("mass_fraction", "user_mass"):
            E("BOOSTINERT", "a liquid booster needs inert_mass_method 'mass_fraction' or 'user_mass'", field="boosters.inert_mass_method",
              options=[_set("Inert mass as a fraction", "boosters.inert_mass_method", "mass_fraction")])
    if b.prop_mass_each_kg <= 0 or b.burn_time_s <= 0:
        E("BOOSTMASS", "booster propellant mass and burn time must be positive",
          field="boosters.prop_mass_each_kg" if b.prop_mass_each_kg <= 0 else "boosters.burn_time_s",
          options=[_go("Pick a real booster (fills its propellant and burn time)", "boosters.from_database")])
    if b.inert_mass_method == "mass_fraction" and not (_finite(b.inert_mass_fraction) and 0 < b.inert_mass_fraction < 1):
        # a raw ValueError naming casing_mass_fraction, which is not the input (review/REVIEW_11.md A2). 0.12 is a
        # typical strap-on inert fraction (GEM-63 about 0.11, P120C about 0.08 - assumed as a starting value)
        E("BOOSTINERT", "the strap-ons' inert mass as a fraction needs the fraction, above 0 and below 1",
          field="boosters.inert_mass_fraction",
          options=[_set("Use a fraction of 0.12", "boosters.inert_mass_fraction", 0.12,
                        "a typical strap-on's inert mass over its loaded propellant; assumed, change it to your motor's")])
    if b.inert_mass_method == "user_mass" and b.inert_mass_each_kg is None:
        E("BOOSTINERT", "inert_mass_method 'user_mass' needs inert_mass_each_kg", field="boosters.inert_mass_each_kg",
          options=[{"label": "Inert mass as a fraction instead (0.12)",
                    "set": {"boosters.inert_mass_method": "mass_fraction", "boosters.inert_mass_fraction":
                            b.inert_mass_fraction if _finite(b.inert_mass_fraction) and 0 < b.inert_mass_fraction < 1
                            else 0.12},
                    "note": "a typical strap-on's inert mass over its loaded propellant, assumed, unless the design "
                            "already gives one; it set the method without a fraction before (review/REVIEW_12.md B4)"}])
    if b.diameter_m <= 0:
        E("BOOSTDIA", "booster diameter must be positive", field="boosters.diameter_m",
          options=[_go("Pick a real booster (fills its diameter)", "boosters.from_database")])
    if not (float(getattr(b, "dome_AR", 1.0)) >= 1.0):
        # the casing's domes are semi-oblate spheroids (Edberg & Costa Table 8.2); below 1 the dome would be
        # deeper than a hemisphere and the area formula has no answer: it crashed the sizing (review/REVIEW_30.md C1)
        E("BOOSTDOME", f"booster dome aspect ratio must be >= 1, not {b.dome_AR:g}", field="boosters.dome_aspect_ratio",
          options=[_set("Hemispherical domes (1)", "boosters.dome_aspect_ratio", 1.0, "the deepest legal dome")])
    f_thr = float(getattr(b, "core_throttle_fraction", 1.0) or 1.0)
    if f_thr < 1.0:
        core = spec.stages[b.attach_stage - 1]
        if core.is_solid:
            E("BOOSTTHROTTLE", "a solid core cannot throttle alongside its strap-ons", field="boosters.core_throttle_fraction",
              options=[_set("Full thrust throughout", "boosters.core_throttle_fraction", 1.0)])
        elif f_thr <= 0.0:
            E("BOOSTTHROTTLE", "the core's throttle while the strap-ons burn must be above 0", field="boosters.core_throttle_fraction",
              options=[_set("Full thrust throughout", "boosters.core_throttle_fraction", 1.0)])
        elif float(getattr(b, "core_throttle_after_s", 0.0) or 0.0) <= 0.0:
            E("BOOSTTHROTTLE", "the core throttles down at 0 s, but a vehicle lifts off at full thrust: give a time after "
                               "lift-off", field="boosters.core_throttle_after_s",
              options=[_set("Throttle down 10 s after lift-off", "boosters.core_throttle_after_s", 10.0)])
        elif float(b.core_throttle_after_s) >= b.burn_time_s * (1 if b.n_ground_lit >= b.n_total else 2):
            W("BOOSTTHROTTLE", f"the core throttles down at {b.core_throttle_after_s:.0f} s, after the strap-ons have burned "
                               "out, so it never runs throttled", field="boosters.core_throttle_after_s")
    if spec.stages[0].is_solid and spec.stages[0].motor.thrust_mode == "burn_time":
        W("BOOSTCORE", "core stage uses a fixed burn time: check that it still outlasts the strap-ons",
          field="stages[0].motor.burn_time_s")


#: the thrust a lift-off fix asks for is this much above the minimum, because the engines it adds weigh something
TWLIFT_HEADROOM = 1.03


#: an acceleration this far over the limit is the throttle law's own numerical overshoot, not a breach
ACCEL_TOL_G = 0.005


def unfreeze_fix(st) -> dict:
    """Unfreeze one stage, saying what stays fixed: a stage with a fixed engine thrust keeps it, so a stage grown for the
    mission may not leave the pad. "Its thrust is then sized to the lift-off T/W" was said of Falcon Heavy's core, which
    grew to 2.3 Mt on Falcon 9's nine engines and lifted off at T/W 0.98 (review/REVIEW_26.md C4)."""
    j = st.index - 1
    out = {"label": f"Unfreeze stage {st.index}", "path": f"stages[{j}].frozen.enabled", "value": False}
    e = None if st.is_solid else getattr(st, "engine", None)
    if e is not None and e.tw_ignition is None and e.thrust_vac_per_engine_N:
        out["note"] = (f"it is then sized for the mission, but keeps its {e.n_engines} engine{'s' if e.n_engines != 1 else ''} of "
                       f"{e.thrust_vac_per_engine_N / 1e3:,.0f} kN: a heavier stage on the same thrust may not leave the pad"
                       if j == 0 else "its thrust stays the engines' it has, which a heavier stage may not fly on")
    elif e is not None and e.tw_ignition is not None:
        out["note"] = "its thrust is then sized to its T/W"
    return out


def _twlift_fixes(res, st, tw_min):
    """One-click fixes for a lift-off T/W below the minimum: the stage-1 T/W itself when it sets the thrust; otherwise
    the per-engine thrust, or the strap-on thrust when it is set directly, raised to give the vehicle tw_min (with
    TWLIFT_HEADROOM). A frozen stage 1 takes its thrust from its frozen hardware, so it is offered more of that, or to be
    unfrozen: the T/W and engine fields it ignores changed nothing (11 of 11 in the second 2026-12-23 review)."""
    out, j = [], st.index - 1
    T_need = TWLIFT_HEADROOM * tw_min * res.glom_kg * G0
    gain = T_need - res.liftoff_thrust_N
    T_core = res.stages[0].thrust_ref_N
    if st.frozen:
        F0 = float(st.frozen.get("thrust_vac_N") or 0.0)
        if F0 > 0 and T_core > 0 and gain > 0:
            F = round(F0 * (T_core + gain) / T_core, -3)
            out.append({"label": f"Raise frozen stage 1's thrust to {F / 1e3:,.0f} kN",
                        "path": f"stages[{j}].frozen.thrust_vac_N", "value": F,
                        "note": f"its hardware is fixed, so this is the thrust it is built with; for a lift-off T/W of "
                                f"about {tw_min:.2f}"})
        out.append(unfreeze_fix(st))
    elif st.is_solid:
        return None
    p = getattr(st, "engine", None)
    if st.frozen:
        pass                                    # its own T/W and engine thrust are not what it flies with
    elif p.tw_ignition is not None:
        return [{"label": f"Lift off at a T/W of {tw_min:.2f}", "path": f"stages[{j}].engine.thrust_to_weight_ignition",
                 "value": round(tw_min, 2)}]
    elif p.thrust_vac_per_engine_N and T_core > 0 and gain > 0:
        F = round(p.thrust_vac_per_engine_N * (T_core + gain) / T_core, -3)
        out.append({"label": f"Raise each stage-1 engine to {F / 1e3:,.0f} kN", "path": f"stages[{j}].engine.thrust_vac_per_engine_N",
                    "value": F, "note": f"for a lift-off T/W of about {tw_min:.2f}"})
    b = getattr(res.spec, "boosters", None)
    T_b = res.liftoff_thrust_N - T_core
    if b is not None and getattr(b, "thrust_mode", "") == "thrust" and b.thrust_vac_each_N and T_b > 0 and gain > 0:
        F = round(b.thrust_vac_each_N * (T_b + gain) / T_b, -3)
        out.insert(0, {"label": f"Raise the strap-on thrust to {F / 1e3:,.0f} kN each", "path": "boosters.thrust_vac_each_N",
                       "value": F, "note": f"for a lift-off T/W of about {tw_min:.2f}"})
    return out or None


def _raise_limit(spec, L, path):
    """The fix that raises a stage or vehicle length limit. The split optimiser treats those limits as constraints
    (optimization.LENGTH_LIMIT_ERRORS), so with it on, raising one lets it pick another split and the mass moves: 20 m
    on the default design gave 409,422 kg and "Raise the limit to 54.9 m" then 399,714 kg (review round 61, L4)."""
    opt = bool(getattr(spec, "optimise_dv", False)) and len(getattr(spec, "stages", [])) > 1
    return _set(f"Raise the limit to {_up(L):g} m" + (" (the split is optimised again)" if opt else ""), path, _up(L),
                "the split optimiser keeps every stage inside the length limits, so with a higher limit it can choose "
                "a different split and the mass can change" if opt else None)


#: how far the thrust a T/W gives each engine may stray from the named engine's published thrust, as a ratio, before the
#: engine's published mass no longer belongs to it
ENGINE_THRUST_RATIO = 1.5


def _engine_thrust_checks(res) -> list:
    """A database engine on a stage sized by thrust-to-weight: the T/W sets each engine's thrust and the row its mass.

    Rutherford x 9 on the default design's first stage was sized to 484 kN an engine, against its published 26 kN, and
    still weighed its published 35 kg: the vehicle came out 22 % light with warnings only (review round 64, H1). Past a
    ratio of ENGINE_THRUST_RATIO either way the engine is not the one named, so it is an error. An engine that publishes
    only its sea-level thrust (F-1, RS-68, BE-4) is compared at sea level: reading only the vacuum figure let F-1 x 6 fly
    at a fifth of its thrust, 38 % heavy, with no error (review round 65, H1).

    Two fixes. As many of the named engine as give the thrust near its published figure, rounded away from the count the
    stage has (fewer engines make the vehicle lighter, so each is asked for less again), offered only where that changes
    the count and stays within four times it: "Use one Vulcain 2" on a stage that had one changed nothing, and 167
    Rutherfords asked for a 65 m stage (review round 65, H2 and M3). And a scaled engine: the relation's mass for the
    thrust flown, with the engine's name taken off, so it is not flown under a name it no longer is (round 65, M1)."""
    from . import engine_db as _edb
    out = []
    spec = res.spec
    for s in res.stages:
        i = s.index - 1
        st = spec.stages[i]
        e = getattr(st, "engine", None)
        if st.is_solid or e is None or not getattr(e, "db_entry", None) or getattr(e, "mass_method", None) != "user":
            continue
        if getattr(e, "tw_ignition", None) is None:
            continue                                     # the stage flies a thrust, not a ratio
        try:
            row = _edb.find(e.db_entry)
        except Exception:                                # noqa: BLE001 - an unknown name is refused elsewhere
            continue
        n = max(int(getattr(e, "n_engines", 1) or 1), 1)
        T_vac, T_sl = row.get("thrust_vac_N"), row.get("thrust_sl_N")
        if T_vac:
            T_pub, T_each, where = float(T_vac), (s.thrust_vac_N or 0.0) / n, "vacuum"
        elif T_sl and s.thrust_sl_N:
            T_pub, T_each, where = float(T_sl), s.thrust_sl_N / n, "sea-level"
        elif T_sl:
            T_pub, T_each, where = float(T_sl), (s.thrust_vac_N or 0.0) / n, "sea-level"
        else:
            continue
        if not T_each:
            continue
        r = T_each / T_pub
        if 1.0 / ENGINE_THRUST_RATIO <= r <= ENGINE_THRUST_RATIO:
            continue
        name = e.db_entry
        opts = []
        k = max(1, math.floor(n * r) if r < 1 else math.ceil(n * r))
        if k != n and k <= 4 * n:
            opts.append(_set((f"Use {k:,} {name} engines, each near its published thrust" if k != 1 else
                              f"Use one {name}, near its published thrust"), f"stages[{i}].engine.n_engines", k,
                             f"the thrust-to-weight then asks about {T_each * n / k / 1e3:,.0f} kN {where} of each, "
                             f"against the published {T_pub / 1e3:,.0f} kN"))
        if T_vac and r < 1:
            # an engine stronger than the ratio asks can simply fly its own thrust: the stage's T/W rises, the engine is
            # the one named (a single Vulcain 2 or J-2 on a second stage, review round 65, H2)
            opts.append({"label": f"Fly the {name}'s own thrust, {float(T_vac) / 1e3:,.0f} kN, instead of a thrust-to-weight",
                         "set": {f"stages[{i}].engine.thrust_to_weight_ignition": None,
                                 f"stages[{i}].engine.thrust_vac_per_engine_N": float(T_vac)},
                         "note": "the stage's thrust-to-weight then follows from the engine"})
        opts.append({"label": "Fly it as a scaled engine: the MER's mass for its thrust, no longer named " + name,
                     "set": {f"stages[{i}].engine.mass_method": "mer", f"stages[{i}].engine.from_database": None,
                             # the name stayed, and the report read "6 x Rutherford" (review round 66, L1)
                             f"stages[{i}].engine.name": f"Scaled engine ({name} Isp)"},
                     "note": "Edberg & Costa Table 8.9 row 1, at the thrust the T/W asks for; the Isp stays as it is"})
        out.append(Issue("ERROR", "ENGDBTW",
                         f"stage {s.index}: the thrust-to-weight gives each {name} {T_each / 1e3:,.0f} kN {where}, "
                         f"{r:.1f} times its published {T_pub / 1e3:,.0f} kN, but it keeps the published "
                         f"{e.mass_user_kg:,.0f} kg: that is not the engine named",
                         field=f"stages[{i}].engine.n_engines", options=opts))
    return out


def _geo_via_gto_note(spec, out) -> None:
    """GEO_VIA_GTO sizes the vehicle to the transfer orbit, the same vehicle as GTO, and nothing said the spacecraft makes
    its own burn to geostationary orbit (review round 68, L6). The burn quoted is the ideal vector-difference burn at
    apogee that GEO_DIRECT adds to its budget (supplementary), for this orbit and inclination."""
    if spec.mission.get("orbit_type") != "GEO_VIA_GTO":
        return
    from . import orbit as orb
    from .units import EARTH_MODELS
    m = spec.mission
    try:
        earth = EARTH_MODELS[spec.earth_model]
        el = orb.orbit_from_altitudes(earth, m["perigee_altitude_m"], m.get("apogee_altitude_m"), m.get("eccentricity"))
        v_c, v_a = orb.circular_speed(el.r_a_m, earth.mu_m3s2), el.v_apogee_ms
        di = math.radians(abs(float(m["inclination_deg"])))
        dv = math.sqrt(v_a ** 2 + v_c ** 2 - 2 * v_a * v_c * math.cos(di))
        burn = f" (about {dv / 1e3:.1f} km/s, ideal, from {abs(float(m['inclination_deg'])):.1f} deg)"
    except Exception:
        burn = ""
    out.append(Issue("INFO", "GEOVIAGTO",
                     "geostationary via GTO: the vehicle is sized to deliver the payload to the transfer orbit, the same "
                     "vehicle as GTO. The spacecraft's own burn to geostationary orbit" + burn + " is not in this vehicle; "
                     "use GEO_DIRECT to have the upper stage make it"))


def check_result(res) -> list:
    """Post-sizing consistency checks and engineering warnings/infeasibility flags."""
    spec = res.spec
    iss = []
    c = spec.constraints
    N = len(res.stages)
    # mass closure
    sum_stage = sum(s.m_dry_kg + s.m_prop_loaded_kg for s in res.stages)
    glom_chk = sum_stage + res.payload_mass_kg + res.paf_mass_kg + res.fairing_mass_kg \
        + (res.boosters.m_total_kg if res.boosters else 0.0)
    if abs(glom_chk - res.glom_kg) > 1e-6 * res.glom_kg:
        iss.append(Issue("ERROR", "MASSCLOSE", f"mass accounting does not close: {glom_chk:.3f} vs {res.glom_kg:.3f} kg"))
    # delta-v
    # (not with every stage frozen: nothing is sized to the requirement then, and the ALLFROZEN verdict compares the two)
    if (abs(res.dv_achieved_mps - res.dv_required_mps) > 0.01 and res.converged
            and not all(st.frozen for st in spec.stages)):
        iss.append(Issue("ERROR", "DVSUM", f"the stages' delta-v adds up to {res.dv_achieved_mps:,.1f} m/s, not the "
                                           f"{res.dv_required_mps:,.1f} m/s required"))
    iss.extend(_engine_thrust_checks(res))
    for s in res.stages:
        st = spec.stages[s.index - 1]
        if s.index == 1 and s.tw_ignition < c.get("min_tw_liftoff", 1.0):
            # "1.15 is below the minimum of 1.15" (review/REVIEW_28.md R4): as many decimals as tell them apart
            tw_min_ = float(c.get("min_tw_liftoff", 1.0))
            dec = next((d for d in (2, 3, 4) if round(s.tw_ignition, d) < round(tw_min_, d)), 5)
            iss.append(Issue("ERROR", "TWLIFT", f"lift-off T/W {s.tw_ignition:.{dec}f} is below the minimum of "
                                                f"{c.get('min_tw_liftoff', 1.0)}" + (": this vehicle cannot leave the pad"
                                                                                    if s.tw_ignition < 1.0 else ""),
                             options=_twlift_fixes(res, st, float(c.get("min_tw_liftoff", 1.0)))))
        if s.index > 1 and s.tw_ignition < c.get("min_tw_upper", 0.0):
            iss.append(Issue("WARNING", "TWUP", f"stage {s.index} ignition T/W {s.tw_ignition:.2f} is low: long burn, high gravity loss risk"))
        # the throttle law holds the limit to within ACCEL_TOL_G (4.5001 g against 4.5 was warned "4.5 g exceeds 4.5 g")
        if s.accel_max_g > c.get("max_accel_g", 1e9) + ACCEL_TOL_G:
            lim = float(c.get("max_accel_g"))
            f_min = float(getattr(getattr(st, "engine", None), "throttle_min", 1.0) or 1.0) if not st.is_solid else 1.0
            opts = None
            if st.is_solid:
                why = "a solid motor's thrust follows its grain, not a throttle"
            elif f_min >= 1.0:
                f = math.floor(100.0 * lim / s.accel_max_g) / 100.0
                why = "its engines do not throttle (minimum throttle 1)"
                if f >= 0.2:
                    opts = [{"label": f"Let stage {s.index}'s engines throttle down to {f:.0%}",
                             "path": f"stages[{s.index - 1}].engine.throttle_min_fraction", "value": f,
                             "note": "they then ease off to hold the limit; the burn gets longer"}]
            else:
                why = f"even at its minimum throttle of {f_min:.0%}"
            ga = f"{s.accel_max_g:.1f}" if f"{s.accel_max_g:.1f}" != f"{lim:.1f}" else f"{s.accel_max_g:.2f}"
            iss.append(Issue("WARNING", "ACCEL", f"stage {s.index} burnout acceleration {ga} g exceeds "
                                                 f"the limit of {lim:g} g: {why}", options=opts))
        env = s.envelope
        from .propulsion import cluster_fits
        # an upper-stage nozzle sits inside the interstage, so it may be wider than its own stage but not wider
        # than the stage below it
        d_allow = st.diameter_m if s.index == 1 else max(st.diameter_m, spec.stages[s.index - 2].diameter_m)
        if env and not cluster_fits(env.n, env.exit_diameter_m, d_allow):
            from .propulsion import cluster_width_m
            need = math.ceil(cluster_width_m(env.n, env.exit_diameter_m) * 20.0) / 20.0
            what = ("the motor's nozzle exit, " if s.is_solid else
                    f"{'one engine' if env.n == 1 else f'{env.n} engines in a ring'}, nozzle exits ")
            # to as many decimals as it takes to see the difference: M-V's computed exit is 2.5047 m in 2.50 m
            dp = 2 if f"{env.exit_diameter_m:.2f}" != f"{d_allow:.2f}" else 3 if f"{env.exit_diameter_m:.3f}" != f"{d_allow:.3f}" else 4
            iss.append(Issue("ERROR", "ENGFIT", f"stage {s.index}: {what}{env.exit_diameter_m:.{dp}f} m across"
                                                f"{'' if s.is_solid or env.n == 1 else ' each'}, do"
                                                f"{'es' if s.is_solid or env.n == 1 else ''} not fit in "
                                                f"{d_allow:.{dp}f} m ({'the stage diameter' if s.index == 1 else 'the interstage diameter'})",
                             field=f"stages[{s.index - 1}].diameter_m",
                             options=[{"label": f"Widen stage {s.index} to {need:.2f} m", "path": f"stages[{s.index - 1}].diameter_m",
                                       "value": need, "note": "wide enough for the nozzle" + ("" if s.is_solid or env.n == 1 else "s")}]))
        elif env and s.index > 1 and env.exit_diameter_m > st.diameter_m:
            iss.append(Issue("INFO", "ENGFIT", f"stage {s.index}: the nozzle exit ({env.exit_diameter_m:.2f} m) is wider than "
                                               f"the stage ({st.diameter_m:.2f} m) and is housed inside the interstage"))
        if s.is_solid and s.motor_info:
            r = s.motor_info["implied_burn_rate_mm_s"]
            if not 1.0 <= r <= 40.0:
                iss.append(Issue("WARNING", "BURNRATE", f"stage {s.index}: implied average burn rate {r:.1f} mm/s is outside the "
                                                        "usual 1-40 mm/s range for composite propellants (Eq. 4:32/4:33): "
                                                        "check the burn time, grain geometry or diameter"))
            if s.motor_info["bore_radius_m"] > 0.6 * 0.5 * st.diameter_m:
                iss.append(Issue("WARNING", "GRAINBORE", f"stage {s.index}: the grain bore is more than 60 % of the casing radius; "
                                                         "the web is thin and the single-bore grain model is marginal"))
        if st.max_length_m and s.length_m > st.max_length_m:
            fp = f"stages[{s.index - 1}]"
            above = " with the interstage above it" if any("nterstage" in getattr(g, "name", "") for g in s.layout) else ""
            iss.append(Issue("ERROR", "STAGELEN", f"stage {s.index} is {s.length_m:.2f} m long{above}, over its "
                                                  f"{st.max_length_m:g} m limit", field=f"{fp}.max_length_m",
                             options=[_raise_limit(spec, s.length_m, f"{fp}.max_length_m")]))
        if s.structural_factor_s > 0.25:
            iss.append(Issue("WARNING", "SFACT", f"stage {s.index}: structural factor {s.structural_factor_s:.3f} is high versus Edberg & Costa Tables 5.1/5.2 range"))
        if s.structural_factor_s < 0.04:
            iss.append(Issue("WARNING", "SFACT", f"stage {s.index}: structural factor {s.structural_factor_s:.3f} is optimistic (below ~0.04)"))
        if s.burn_time_s > 1200:
            iss.append(Issue("WARNING", "BURN", f"stage {s.index}: burn time {s.burn_time_s:.0f} s unusually long"))
        for t in s.tanks:
            # a sizing that diverged leaves tanks from its last iterate, so their check fails as a consequence that CONV
            # already reports; four bare "check failed" lines beside it said nothing more (review round 57, M3)
            if not getattr(res, "converged", True):
                break
            if not abs(t.volume_check()) <= 1e-6 * t.V_int:
                iss.append(Issue("ERROR", "TANKVOL", f"stage {s.index} {t.role} tank volume check failed: its dimensions hold "
                                                     f"{t.V_int + t.volume_check():.3f} m3 where it must hold {t.V_int:.3f} m3"))
        iss.extend(Issue("WARNING", "STAGE", w) for w in s.warnings)
    g = res.geometry
    if g is not None and c.get("max_vehicle_length_m") and g.total_length > c["max_vehicle_length_m"]:
        iss.append(Issue("ERROR", "VEHLEN", f"vehicle length {g.total_length:.1f} m exceeds limit {c['max_vehicle_length_m']} m",
                         field="constraints.max_vehicle_length_m",
                         options=[_raise_limit(spec, g.total_length, "constraints.max_vehicle_length_m")]))
    if res.boosters is not None and getattr(spec.boosters, "max_length_m", None) \
            and res.boosters.length_m > spec.boosters.max_length_m:
        L, lim = res.boosters.length_m, spec.boosters.max_length_m
        iss.append(Issue("ERROR", "BOOSTLEN", f"each booster is {L:.2f} m long, over its {lim:g} m limit",
                         field="boosters.max_length_m",
                         options=[_set(f"Raise the limit to {_up(L):g} m", "boosters.max_length_m", _up(L))]))
    if res.boosters is not None:
        b, br = spec.boosters, res.boosters
        if br.m_inert_each_kg <= 0:
            iss.append(Issue("ERROR", "BOOSTINERT", "booster inert mass is not positive"))
        s1 = res.stages[b.attach_stage - 1]
        # the core's burn as the phases fly it: a core throttled alongside its strap-ons (boosters.core_throttle_*) lasts
        # longer than its full-flow burn time, which is what was compared until 2026-12-26 (148 s against 148 s on Falcon
        # Heavy with its core throttled to 38 %, which outlasts its boosters by 87 s)
        powered = [p.duration_s for p in (s1.phases or []) if p.duration_s > 0]
        core_s = sum(powered) if powered else s1.burn_time_s
        if core_s <= br.burn_time_s + 1e-3:                    # a core-alone phase of 1e-12 s is no phase
            iss.append(Issue("ERROR", "BOOSTBURN", f"the core stage burn time {core_s:.0f} s does not exceed the "
                                                   f"strap-on burn time {br.burn_time_s:.0f} s"))
        iss.append(Issue("INFO", "BOOSTPHASE", f"parallel burn: {br.n_total} x {br.name}, "
                                               f"{len([p for p in s1.phases if p.duration_s > 0])} powered phases, "
                                               f"mass-averaged Isp per phase (Eq. 5:66)"))
    for sr in res.stages:
        st = res.spec.stages[sr.index - 1]
        tk = getattr(st, "tank", None)
        if getattr(sr, "is_solid", False) or tk is None or tk.arrangement != "common_bulkhead":
            continue
        first = tk.order_bottom_to_top[0] if tk.order_bottom_to_top else "?"
        iss.append(Issue("INFO", "TANKORDER",
                         f"stage {sr.index}: a common bulkhead does not make the tank order irrelevant. It "
                         f"still decides which tank is aft - here the {first} tank - and therefore the mass "
                         f"distribution, the load panels and the centre-of-mass travel; it additionally "
                         f"decides which tank owns the shared dome. Edberg & Costa's own S-II example (p.633) "
                         f"moved the heavier tank forward and the pre-launch wind running load went from "
                         f"140.4 to 290.5 kN/m"))
    if g is not None:
        ld = g.total_length / g.max_diameter
        if ld > 25:
            iss.append(Issue("WARNING", "SLENDER", f"overall length/diameter {ld:.1f} is very slender - bending/control margins not assessed"))
    # payload-ratio sanity check (1st-ed. errata p.296 NOTE): "assignments in the past have claimed payload
    # ratios as high as 14%, in reality lucky to get 4%", usually caused by not carrying the whole loaded upper
    # step as the lower step's payload. This tool does carry it (tested), so a high ratio points at optimistic
    # structural factors, Isp values or loss estimates.
    pf = res.payload_mass_kg / res.glom_kg
    if pf > 0.06:
        iss.append(Issue("WARNING", "PAYFRAC", f"payload fraction {pf:.1%} of GLOM is high: real expendable launchers "
                                               "reach about 2-4 % (Edberg & Costa errata p.296). Check the structural factors, "
                                               "Isp values and loss estimates before trusting it"))
    if spec.paf_method == "mer" and res.paf_mass_kg > 0.20 * res.payload_mass_kg:
        ratio = res.paf_mass_kg / res.payload_mass_kg
        # a 1 g payload read "the payload adapter is 5000008% of the payload mass" (review round 46, N8)
        said = (f"the payload adapter, {res.paf_mass_kg:,.0f} kg, is {ratio:,.0f} times the {res.payload_mass_kg:g} kg payload"
                if ratio >= 10 else f"the payload adapter is {ratio:.0%} of the payload mass")
        iss.append(Issue("WARNING", "PAFSMALL", said + ": the Table 8.8 MER does not scale down well. The errata "
                                                "(p.443) recommends 0.15 m_PL for small payloads "
                                                "(vehicle.payload_adapter_method: fraction or auto)"))
    if not res.converged:
        if str(res.status).startswith("diverged"):
            # "Raise each stage-1 engine to 894,019 kN" and a 9.4 km length limit were worked out from a 68,000 t iterate
            # (review/REVIEW_27.md F5): the numbers of a run that diverged are not a vehicle
            for i in iss:
                if i.options:
                    i.options = None
                    i.message = f"{i.message} (from a sizing that diverged, so no value is offered: see CONV)"
        iss.append(Issue("ERROR", "CONV", f"sizing did not converge: {res.status}"))
    losses = {"simulated": "the losses of its own simulated ascent", "user": "ascent losses you gave"}.get(
        res.spec.mission.get("loss_model"), "a regression for the ascent losses")
    iss.append(Issue("INFO", "FIDELITY", "Preliminary model. The sizing loop uses mass-estimating "
                     f"relationships and {losses}, and that is the vehicle every mass "
                     "and dimension in this report describes. The optional studies - trajectory, loads, "
                     "structure, control, ascent optimisation, internal ballistics - are ANALYSES OF that "
                     "vehicle, run afterwards and reported separately. None of them feeds back into it: "
                     "structure is never re-sized to carry the loads it is shown to need, the vehicle is never "
                     "re-sized around a better ascent, and no casing is re-sized for the chamber pressure its "
                     "grain would reach. Without a trajectory, the achievability of the orbit is NOT "
                     "demonstrated; with one, it is demonstrated for the profile flown and no other."))
    for i in iss:
        if i.level != "INFO" and not i.field:
            i.field = _result_field(i, spec)
    return iss


#: post-sizing checks that are about no input a user could change: the sizing's own bookkeeping. If one of these
#: fires it is a fault in the tool, and pointing at a field would send the user to fix something that is not wrong.
NO_FIELD = {"MASSCLOSE": "the mass accounting is the tool's own arithmetic",
            "DVSUM": "the stage delta-v sum is the tool's own arithmetic"}


def _thrust_field(st) -> str:
    """The input that sets a stage's thrust, as the design spells it."""
    if st.is_solid:
        return f"stages[{st.index - 1}].motor.thrust_mode"
    return (f"stages[{st.index - 1}].engine.thrust_to_weight_ignition" if st.engine.tw_ignition is not None
            else f"stages[{st.index - 1}].engine.thrust_vac_per_engine_N")


def _result_field(issue, spec):
    """The input to change for a post-sizing check: the one that moves the number the check is about."""
    if issue.code in NO_FIELD:
        return None
    m = _STAGE_ONE_BASED.search(issue.message)
    st = spec.stages[min(int(m.group(1)), len(spec.stages)) - 1] if m else spec.stages[0]
    fp = f"stages[{st.index - 1}]"
    by_code = {
        "TWLIFT": _thrust_field(spec.stages[0]), "TWUP": _thrust_field(st), "BURN": _thrust_field(st),
        "BOOSTBURN": _thrust_field(spec.stages[0]),
        "ENGFIT": f"{fp}.diameter_m", "STAGELEN": f"{fp}.diameter_m", "TANKVOL": f"{fp}.diameter_m",
        "SFACT": f"{fp}.structure_mode", "BURNRATE": f"{fp}.motor.thrust_mode", "GRAINBORE": f"{fp}.motor.thrust_mode",
        "VEHLEN": "stages[0].diameter_m", "SLENDER": "stages[0].diameter_m",
        "PAYFRAC": "mission.payload_mass_kg", "PAFSMALL": "vehicle.payload_adapter_method",
        "CONV": "vehicle.dv_fractions",
    }
    return by_code.get(issue.code) or infer_field(issue.code, issue.message) or (f"{fp}.name" if m else None)


# --------------------------------------------------------------------------- which input a message is about
#: check code -> the input to send the user to. "{s}" is the stage as the page spells it (stages[0]); a pair
#: is (liquid stage, solid stage). A check that names its own field keeps it; this is for the many that
#: raise a sentence and nothing else, which the page could then only print.
_CODE_FIELD = {
    "ORBIT": "mission.orbit.type", "SITEALT": "mission.launch_site.altitude_m",
    "SITELAT": "mission.launch_site.latitude_deg", "DVMODE": "vehicle.dv_allocation_mode",
    "PAFMETH": "vehicle.payload_adapter_method", "PAFUSER": "mission.payload_adapter_mass_kg", "LOSSMODEL": "mission.losses.model",
    "ASCTIME": "mission.losses.ascent_time_override_s", "AIRLAUNCH": "mission.losses.model",
    "OPTOBJ": "vehicle.optimise_objective", "OPTONE": "vehicle.optimise_dv_split",
    "OPTMODE": "vehicle.optimise_dv_split", "ACCEL": "constraints.max_accel_g",
    "STAGETYPE": "{s}.stage_type", "DIAM": "{s}.diameter_m", "RESID": "{s}.residual_fraction",
    "LMARG": "{s}.loading_margin_fraction", "IMARG": "{s}.inert_mass_margin_fraction", "OF": "{s}.mixture_ratio_OF", "PROP": "{s}.fuel",
    "THRUST": "{s}.engine.thrust_to_weight_ignition", "ENGGEO": "{s}.engine.geometry_method",
    "ISP": ("{s}.engine.isp_vac_s", "{s}.motor.isp_vac_s"), "ISPVAC": "{s}.engine.isp_effective_mode",
    "ENGMASS": "{s}.engine.mass_method", "ENGCAL": "{s}.engine.mass_method",
    "EPS": "{s}.engine.expansion_ratio", "GIMB": "{s}.engine.chamber_pressure_Pa",
    "CYCLEPC": "{s}.engine.chamber_pressure_Pa", "CYCLE": "{s}.engine.cycle", "ENGDB": "{s}.engine.from_database",
    "ENGDBOVR": ("{s}.engine.from_database", "{s}.motor.from_database"),
    "ENGDBSKIP": ("{s}.engine.from_database", "{s}.motor.from_database"),
    "ENGDBMISS": ("{s}.engine.from_database", "{s}.motor.from_database"),
    "COMBOMM": "{s}.propellant_combination", "COMBOMISS": "{s}.propellant_combination",
    "STRUCT": "{s}.structural_factor_s", "AGG": "{s}.structure_mode",
    "SOLIDPROP": "{s}.propellant", "SOLIDTHRUST": "{s}.motor.thrust_mode",
    "CASING": "{s}.motor.casing_mass_method", "CASESTAGE": "{s}.motor.casing_mass_method",
    "CASEDB": "{s}.motor.casing_mass_method", "CASEMARGIN": "{s}.inert_mass_margin_fraction",
    "CASEVOL": "{s}.motor.casing_volume_factor", "DOME": "{s}.motor.dome_aspect_ratio",
    "NOZGEO": "{s}.motor.nozzle_geometry_method", "SOLIDSTART": "{s}.startup_time_s",
    "SOLIDRESID": "{s}.residual_fraction",
    "BOOSTN": "boosters.n_total", "BOOSTAIR": "boosters.n_ground_lit", "BOOSTPROP": "boosters.propellant",
    "BOOSTINERT": "boosters.inert_mass_method", "BOOSTMASS": "boosters.propellant_mass_each_kg",
    "BOOSTDIA": "boosters.diameter_m", "BOOSTDOME": "boosters.dome_aspect_ratio",
}
#: for errors raised outside validation as a bare sentence: a key or phrase in the text -> the input
_TEXT_FIELD = (
    ("cstar_mps", "{s}.engine.cstar_mps"), ("geometry_method", "{s}.engine.geometry_method"),
    ("chamber pressure", "{s}.engine.chamber_pressure_Pa"), ("expansion ratio", "{s}.engine.expansion_ratio"),
    ("structural_factor_s", "{s}.structural_factor_s"), ("casing_mass_fraction", "{s}.motor.casing_mass_fraction"),
    ("casing_mass_kg", "{s}.motor.casing_mass_kg"), ("ascent_time_override_s", "mission.losses.ascent_time_override_s"),
    ("gust_increment_mps", "mission.wind.gust_increment_mps"),
)
_STAGE_ONE_BASED = re.compile(r"\bstage (\d+)")
_STAGE_ZERO_BASED = re.compile(r"\bstages[.\[](\d+)")


def infer_field(code, message: str):
    """The input a check or an error is about, as the page's path, or None when it is about no single one."""
    msg = str(message or "")
    tmpl = _CODE_FIELD.get(code) if code else None
    if tmpl is None:
        low = msg.lower()
        tmpl = next((t for key, t in _TEXT_FIELD if key in low), None)
    if tmpl is None:
        return None
    if isinstance(tmpl, tuple):
        tmpl = tmpl[1] if ("(solid)" in msg or ".motor" in msg) else tmpl[0]
    if "{s}" not in tmpl:
        return tmpl
    z = _STAGE_ZERO_BASED.search(msg)
    o = _STAGE_ONE_BASED.search(msg)
    if z:
        i = int(z.group(1))
    elif o:
        i = int(o.group(1)) - 1
    else:
        return None
    return tmpl.replace("{s}", f"stages[{i}]") if i >= 0 else None
