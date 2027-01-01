"""Compare designs: any number of designs, any parameters MERLIN calculates, side by side.

No comparison file is written by hand. The page picks designs and parameters; this module sizes each design once
(kept until its file changes), reads every parameter out of the same structured vehicle the MATLAB export builds
(matlab_export.build), so a number here is the number in the export, and answers in four shapes:

* scalar     one value per design, with its unit (lift-off mass, stage 1 Isp, max-q ...);
* series     a time history per design, for an overlaid plot (altitude, speed, dynamic pressure, acceleration);
* curve      y against x per design (drag coefficient against Mach number);
* breakdown  named parts per design, for a grouped table and bar chart (a stage's dry-mass build-up).

A parameter a design does not have - stage 3 of a two-stage vehicle, the boosters of one without them - comes back
as None, which the page shows as "not available", never as 0. The trajectory is flown only when a parameter that
needs it is asked for.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading

import numpy as np

_CACHE: dict = {}
_LOCK = threading.Lock()


# =========================================================================== the catalogue
class P:
    """One parameter: where it sits in the browser, how to read it from the export tree, its unit and shape."""

    def __init__(self, pid, path, label, units, get, kind="scalar", needs=None, x_label=None, y_label=None):
        self.id, self.path, self.label, self.units, self.get = pid, path, label, units, get
        self.kind, self.needs, self.x_label, self.y_label = kind, needs, x_label, y_label


def _dig(t, *keys):
    for k in keys:
        if t is None:
            return None
        if isinstance(t, dict):
            t = t.get(k)
        else:
            return None
    return t


def _f(x):
    """A JSON-able number: None for missing or NaN, never 0 for unknown."""
    if x is None:
        return None
    if isinstance(x, (np.ndarray,)) and x.size == 0:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return x if isinstance(x, str) else None
    return None if math.isnan(v) or math.isinf(v) else v


def _stage(tree, k):
    st = tree.get("stages")
    if not isinstance(st, np.ndarray) or st.dtype.names is None or k > st.size:
        return None
    el = st.ravel()[k - 1]
    return {n: el[n] for n in st.dtype.names}


def _records(arr):
    if not isinstance(arr, np.ndarray) or arr.dtype.names is None:
        return []
    return [{n: el[n] for n in arr.dtype.names} for el in arr.ravel()]


def _series(key):
    def get(tree):
        tr = _dig(tree, "analyses", "trajectory")
        if not isinstance(tr, dict) or tr.get("t_s") is None:
            return None
        return {"x": [float(v) for v in np.ravel(tr["t_s"])], "y": [float(v) for v in np.ravel(tr[key])]}
    return get


def _scalar_traj(key, scale=1.0):
    def get(tree):
        tr = _dig(tree, "analyses", "trajectory")
        v = _f(tr.get(key)) if isinstance(tr, dict) else None
        return None if v is None else v * scale
    return get


def _cd_curve(tree):
    a = _dig(tree, "analyses", "aerodynamics")
    if not isinstance(a, dict) or a.get("mach") is None:
        return None
    return {"x": [float(v) for v in np.ravel(a["mach"])], "y": [float(v) for v in np.ravel(a["cd"])]}


def _tank_sum(k, field):
    def get(tree):
        st = _stage(tree, k)
        if not st:
            return None
        vals = [_f(t.get(field)) for t in _records(st["tanks"])]
        vals = [v for v in vals if v is not None]
        return sum(vals) if vals else None
    return get


def catalogue(max_stages: int = 4) -> list:
    """Every parameter offered, in browser order. Stage parameters repeat for stages 1..max_stages."""
    S = lambda t, *k: _f(_dig(t, *k))                                  # noqa: E731
    out = [
        P("mission.payload", ["Mission"], "Payload mass", "kg", lambda t: S(t, "mission", "payload_mass_kg")),
        P("mission.orbit", ["Mission"], "Orbit type", "", lambda t: _dig(t, "mission", "orbit_type") or None),
        P("mission.perigee", ["Mission"], "Perigee altitude", "km", lambda t: _km(S(t, "mission", "perigee_altitude_m"))),
        P("mission.apogee", ["Mission"], "Apogee altitude", "km", lambda t: _km(S(t, "mission", "apogee_altitude_m"))),
        P("mission.inclination", ["Mission"], "Inclination", "deg", lambda t: S(t, "mission", "inclination_deg")),
        P("mission.latitude", ["Mission"], "Launch-site latitude", "deg", lambda t: S(t, "mission", "site_latitude_deg")),
        P("mission.dv_required", ["Mission"], "Delta-v required", "m/s", lambda t: S(t, "mission", "dv_required_mps")),
        P("mission.dv_achieved", ["Mission"], "Delta-v of the stages", "m/s", lambda t: S(t, "mission", "dv_achieved_mps")),
        P("mission.loss_model", ["Mission"], "Ascent loss model", "", lambda t: _dig(t, "mission", "loss_model") or None),
        P("mass.glom", ["Mass"], "Gross lift-off mass", "kg", lambda t: S(t, "mass", "liftoff_mass_kg")),
        P("mass.payload_fraction", ["Mass"], "Payload fraction", "%", lambda t: _pct(S(t, "mass", "payload_fraction"))),
        P("mass.prop", ["Mass"], "Propellant, all core stages", "kg", lambda t: S(t, "mass", "propellant_total_kg")),
        P("mass.dry", ["Mass"], "Dry mass, all core stages", "kg", lambda t: S(t, "mass", "dry_total_kg")),
        P("mass.fairing", ["Mass"], "Fairing mass", "kg", lambda t: S(t, "fairing", "mass_kg")),
        P("mass.paf", ["Mass"], "Payload adapter mass", "kg", lambda t: S(t, "payload", "adapter_mass_kg")),
        P("mass.boosters", ["Mass"], "Strap-ons, all loaded", "kg",
          lambda t: S(t, "boosters", "total_mass_kg") if isinstance(t.get("boosters"), dict) else None),
        P("geometry.length", ["Geometry"], "Overall length", "m", lambda t: S(t, "geometry", "total_length_m")),
        P("geometry.diameter", ["Geometry"], "Largest core diameter", "m", lambda t: S(t, "geometry", "max_diameter_m")),
        P("geometry.span", ["Geometry"], "Width with strap-ons", "m", lambda t: S(t, "geometry", "max_span_m")),
        P("geometry.fineness", ["Geometry"], "Length / diameter", "", lambda t: _ratio(S(t, "geometry", "total_length_m"),
                                                                                       S(t, "geometry", "max_diameter_m"))),
        P("geometry.fairing_d", ["Geometry"], "Fairing diameter", "m", lambda t: S(t, "fairing", "diameter_m")),
        P("propulsion.liftoff_thrust", ["Propulsion"], "Lift-off thrust", "kN", lambda t: _k(S(t, "results", "liftoff_thrust_N"))),
        P("propulsion.liftoff_tw", ["Propulsion"], "Lift-off thrust/weight", "", lambda t: S(t, "results", "liftoff_tw")),
        P("propulsion.boosters_n", ["Propulsion", "Strap-on boosters"], "Number of strap-ons", "",
          lambda t: S(t, "boosters", "n_total") if isinstance(t.get("boosters"), dict) else None),
        P("propulsion.boosters_thrust", ["Propulsion", "Strap-on boosters"], "Vacuum thrust each", "kN",
          lambda t: _k(S(t, "boosters", "thrust_vac_each_N")) if isinstance(t.get("boosters"), dict) else None),
        P("propulsion.boosters_isp", ["Propulsion", "Strap-on boosters"], "Effective Isp", "s",
          lambda t: S(t, "boosters", "isp_eff_s") if isinstance(t.get("boosters"), dict) else None),
        P("propulsion.boosters_burn", ["Propulsion", "Strap-on boosters"], "Burn time", "s",
          lambda t: S(t, "boosters", "burn_time_s") if isinstance(t.get("boosters"), dict) else None),
        P("aero.cd", ["Aerodynamics"], "Drag coefficient against Mach", "-", _cd_curve, kind="curve",
          needs="trajectory", x_label="Mach number", y_label="Cd"),
        P("aero.sref", ["Aerodynamics"], "Drag reference area", "m2",
          lambda t: _f(_dig(t, "analyses", "aerodynamics", "reference_area_m2")), needs="trajectory"),
        P("traj.max_q", ["Trajectory"], "Maximum dynamic pressure", "kPa", _scalar_traj("max_q_Pa", 1e-3), needs="trajectory"),
        P("traj.max_accel", ["Trajectory"], "Maximum acceleration", "g", _scalar_traj("max_accel_g"), needs="trajectory"),
        P("traj.burnout_v", ["Trajectory"], "Speed at the first cutoff", "m/s", _scalar_traj("burnout_v_mps"), needs="trajectory"),
        P("traj.burnout_h", ["Trajectory"], "Altitude at the first cutoff", "km", _scalar_traj("burnout_h_m", 1e-3), needs="trajectory"),
        P("traj.burnout_t", ["Trajectory"], "Time to the first cutoff", "s", _scalar_traj("burnout_t_s"), needs="trajectory"),
        P("traj.gravity_loss", ["Trajectory"], "Gravity loss", "m/s", _scalar_traj("gravity_loss_mps"), needs="trajectory"),
        P("traj.drag_loss", ["Trajectory"], "Drag loss", "m/s", _scalar_traj("drag_loss_mps"), needs="trajectory"),
        P("traj.steering_loss", ["Trajectory"], "Steering loss", "m/s", _scalar_traj("steering_loss_mps"), needs="trajectory"),
        P("traj.h_t", ["Trajectory", "Time histories"], "Altitude", "km", _scaled_series("h_m", 1e-3), kind="series",
          needs="trajectory", x_label="time [s]", y_label="altitude [km]"),
        P("traj.v_t", ["Trajectory", "Time histories"], "Speed", "m/s", _series("v_mps"), kind="series", needs="trajectory",
          x_label="time [s]", y_label="speed [m/s]"),
        P("traj.q_t", ["Trajectory", "Time histories"], "Dynamic pressure", "kPa", _scaled_series("q_Pa", 1e-3), kind="series",
          needs="trajectory", x_label="time [s]", y_label="q [kPa]"),
        P("traj.a_t", ["Trajectory", "Time histories"], "Acceleration", "g", _series("accel_g"), kind="series",
          needs="trajectory", x_label="time [s]", y_label="acceleration [g]"),
        P("traj.m_t", ["Trajectory", "Time histories"], "Mass", "t", _scaled_series("m_kg", 1e-3), kind="series",
          needs="trajectory", x_label="time [s]", y_label="mass [t]"),
        P("traj.mach_t", ["Trajectory", "Time histories"], "Mach number", "", _series("mach"), kind="series",
          needs="trajectory", x_label="time [s]", y_label="Mach"),
    ]
    for k in range(1, max_stages + 1):
        st = f"Stage {k}"
        g = lambda key, *sub, k=k, scale=1.0: (lambda t: _scale(_f(_dig(_stage(t, k), *sub, key) if sub else
                                                                  (_stage(t, k) or {}).get(key)), scale))
        out += [
            P(f"mass.s{k}.prop", ["Mass", st], "Propellant loaded", "kg", g("prop_loaded_kg", "mass")),
            P(f"mass.s{k}.dry", ["Mass", st], "Dry mass", "kg", g("dry_kg", "mass")),
            P(f"mass.s{k}.inert", ["Mass", st], "Inert mass at burnout", "kg", g("inert_burnout_kg", "mass")),
            P(f"mass.s{k}.ignition", ["Mass", st], "Mass at ignition", "kg", g("ignition_kg", "mass")),
            P(f"mass.s{k}.tanks", ["Mass", st], "Tank mass", "kg", _tank_sum(k, "tank_mass_kg")),
            P(f"mass.s{k}.s", ["Mass", st], "Structural factor", "", g("structural_factor_s", "performance")),
            P(f"breakdown.s{k}", ["Mass breakdown"], f"Stage {k} dry-mass build-up", "kg", _components(k), kind="breakdown"),
            P(f"geometry.s{k}.d", ["Geometry", st], "Diameter", "m", g("diameter_m")),
            P(f"geometry.s{k}.l", ["Geometry", st], "Length", "m", g("length_m")),
            P(f"geometry.s{k}.tank_l", ["Geometry", st], "Tank length, all tanks", "m", _tank_sum(k, "length_external_m")),
            P(f"geometry.s{k}.tank_v", ["Geometry", st], "Tank volume, all tanks", "m3", _tank_sum(k, "volume_internal_m3")),
            P(f"geometry.s{k}.nozzle_d", ["Geometry", st], "Nozzle exit diameter", "m", g("exit_diameter_m", "propulsion")),
            P(f"geometry.s{k}.engine_l", ["Geometry", st], "Engine length", "m", g("length_m", "propulsion")),
            P(f"propulsion.s{k}.engine", ["Propulsion", st], "Engine or motor", "",
              lambda t, k=k: (_dig(_stage(t, k), "propulsion", "name") or None) if _stage(t, k) else None),
            P(f"propulsion.s{k}.count", ["Propulsion", st], "Number of engines", "", g("count", "propulsion")),
            P(f"propulsion.s{k}.isp_vac", ["Propulsion", st], "Vacuum Isp", "s", g("isp_vac_s", "propulsion")),
            P(f"propulsion.s{k}.isp_eff", ["Propulsion", st], "Effective Isp", "s", g("isp_eff_s", "performance")),
            P(f"propulsion.s{k}.thrust", ["Propulsion", st], "Vacuum thrust", "kN", g("thrust_vac_N", "performance", scale=1e-3)),
            P(f"propulsion.s{k}.tw", ["Propulsion", st], "Thrust/weight at ignition", "", g("tw_ignition", "performance")),
            P(f"propulsion.s{k}.mdot", ["Propulsion", st], "Mass flow", "kg/s", g("mdot_kgs", "performance")),
            P(f"propulsion.s{k}.burn", ["Propulsion", st], "Burn time", "s", g("burn_time_s", "performance")),
            P(f"propulsion.s{k}.dv", ["Propulsion", st], "Delta-v", "m/s", g("dv_mps", "performance")),
            P(f"propulsion.s{k}.of", ["Propulsion", st], "Mixture ratio O/F", "", g("mixture_ratio_OF")),
            P(f"propulsion.s{k}.pc", ["Propulsion", st], "Chamber pressure", "MPa", g("chamber_pressure_Pa", "propulsion", scale=1e-6)),
            P(f"propulsion.s{k}.eps", ["Propulsion", st], "Expansion ratio", "", g("expansion_ratio", "propulsion")),
        ]
    return out


def _km(x):
    return None if x is None else x / 1e3


def _k(x):
    return None if x is None else x / 1e3


def _pct(x):
    return None if x is None else 100.0 * x


def _scale(x, s):
    return None if x is None or isinstance(x, str) else x * s


def _ratio(a, b):
    return None if a is None or not b else a / b


def _scaled_series(key, s):
    base = _series(key)

    def get(tree):
        d = base(tree)
        return None if d is None else {"x": d["x"], "y": [v * s for v in d["y"]]}
    return get


def _components(k):
    def get(tree):
        st = _stage(tree, k)
        if not st:
            return None
        return {str(c["name"]): _f(c["mass_kg"]) for c in _records(st["components"])}
    return get


def browser(max_stages: int = 4) -> list:
    """The catalogue as the page needs it: id, the category path, label, unit, kind and what it needs."""
    return [{"id": p.id, "path": p.path, "label": p.label, "units": p.units, "kind": p.kind, "needs": p.needs,
             "x_label": p.x_label, "y_label": p.y_label} for p in catalogue(max_stages)]


# =========================================================================== sizing each design once
def _key(design_path, overrides, studies):
    st = os.stat(design_path)
    return (os.path.abspath(design_path), st.st_mtime_ns, json.dumps(overrides or {}, sort_keys=True, default=str),
            tuple(sorted(studies)))


def vehicle_tree(design_path, assumptions_path, overrides=None, studies=()) -> dict:
    """The design sized as the Size button sizes it (optimised split included), as the export tree. Kept until
    the file, the overrides or the analyses asked for change, so comparing again recomputes nothing."""
    from .config_io import load_design
    from .convergence import size_vehicle
    from .optimization import apply_optimum
    from . import matlab_export as mx
    key = _key(design_path, overrides, studies)
    with _LOCK:
        hit = _CACHE.get(key)
    if hit is not None:
        return hit
    spec, note = apply_optimum(load_design(design_path, assumptions_path, overrides or None))
    res = size_vehicle(spec, keep_history=False)
    extras = {}
    if "trajectory" in studies:
        from . import trajectory as tj, aerodynamics
        drag = aerodynamics.model_from_config(spec.mission.get("aerodynamics"), root=os.path.dirname(design_path))
        extras["trajectory"] = tj.fly_design(res, drag=drag, **tj.flight_options(spec))
    tree = mx.build(res, extras, design_path, assumptions_path, overrides, note, inputs=[])
    tree["_name"] = spec.name
    with _LOCK:
        _CACHE[key] = tree
        if len(_CACHE) > 48:
            for old in list(_CACHE)[:-48]:
                _CACHE.pop(old, None)
    return tree


def compare(designs: list, parameter_ids: list, assumptions_path: str) -> dict:
    """designs: [{"key", "label", "path", "overrides"}]. Returns, per parameter, its values per design."""
    cat = {p.id: p for p in catalogue(8)}
    wanted = [cat[i] for i in parameter_ids if i in cat]
    studies = {p.needs for p in wanted if p.needs}
    out_designs, trees = [], {}
    for d in designs:
        try:
            tree = vehicle_tree(d["path"], assumptions_path, d.get("overrides"), studies)
            trees[d["key"]] = tree
            out_designs.append({"key": d["key"], "label": d.get("label") or tree.get("_name"), "ok": True,
                                "converged": bool(_dig(tree, "meta", "converged")),
                                "n_stages": int(_f(_dig(tree, "configuration", "n_stages")) or 0)})
        except Exception as ex:                                  # noqa: BLE001 - a design that fails keeps its row
            out_designs.append({"key": d["key"], "label": d.get("label") or d["path"], "ok": False, "error": str(ex)})
    params = []
    for p in wanted:
        vals = {}
        for k, tree in trees.items():
            try:
                v = p.get(tree)
            except Exception:                                    # noqa: BLE001 - missing means not available
                v = None
            if p.kind == "scalar":
                v = v if isinstance(v, str) else _f(v)
            vals[k] = v
        params.append({"id": p.id, "path": p.path, "label": p.label, "units": p.units, "kind": p.kind,
                       "x_label": p.x_label, "y_label": p.y_label, "values": vals})
    return {"designs": out_designs, "parameters": params}


# =========================================================================== saved comparisons
def _store():
    from .paths import ROOT
    d = os.path.join(ROOT, "designs", "comparisons")
    os.makedirs(d, exist_ok=True)
    return d


def _safe(name):
    """The file name of a saved comparison. Letters of any alphabet are kept, and a name with none left ('🚀') gets a
    short hash: '火箭' was refused as "give the comparison a name", and 'Ракета 2' saved as 2.json, where '火箭 2' would
    have landed on it too (review round 44, U2)."""
    text = str(name or "").strip()
    if not text:
        raise ValueError("give the comparison a name")
    s = re.sub(r"[^\w. -]+", "", text).strip().replace(" ", "_").strip("._")
    return s[:80] if s else "comparison-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


class ComparisonExists(ValueError):
    """A comparison of that name is already kept: the page asks before replacing it, as Save does for a design."""


def save(name, config: dict, replace: bool = False) -> str:
    """Keep a comparison (its designs, groups and parameters) as JSON in designs/comparisons/. One of the same name is
    replaced only when asked: a second save with no designs emptied the first without a word (review round 42, N2)."""
    if isinstance(name, str) and ("/" in name or "\\" in name):
        # "../../evil" was kept as the name, though the file was safe; a group name refuses it (review round 58, N14)
        raise ValueError(f"a comparison name cannot contain / or \\: call it '{_safe(name)}' instead")
    path = os.path.join(_store(), _safe(name) + ".json")
    if os.path.exists(path) and _stored_name(path) not in (None, str(name)):
        # another name that comes to the same file name: it gets a file of its own, not the other one's (round 44, U2)
        path = os.path.join(_store(), _safe(name) + "-" + hashlib.sha1(str(name).encode("utf-8")).hexdigest()[:8] + ".json")
    if os.path.exists(path) and replace is not True:
        raise ComparisonExists(f"a comparison called '{name}' is already saved")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"name": str(name), "config": config}, fh, indent=1)
    return path


def _stored_name(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("name")
    except (OSError, ValueError, AttributeError):
        return None


def saved() -> list:
    out = []
    for f in sorted(os.listdir(_store())):
        if f.endswith(".json"):
            try:
                with open(os.path.join(_store(), f), encoding="utf-8") as fh:
                    d = json.load(fh)
                out.append({"name": d.get("name") or f[:-5], "config": d.get("config") or {}})
            except (OSError, ValueError):
                continue
    return out
