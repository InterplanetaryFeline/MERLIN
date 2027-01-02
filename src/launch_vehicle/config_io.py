"""Strict, annotated configuration loader.

Every input leaf in a YAML design file must be a mapping with the keys
    v : value        u : units        d : description        s : source / justification
    t : provenance, one of  user | reference | assumed
Any bare scalar input raises ConfigError, so no input can be undocumented. The loader records every leaf in an
'inputs register' (path, value, units, description, source, provenance) used by the Excel input sheets.
"""
from __future__ import annotations
import copy
import math
import os
import re
import yaml
from pathlib import Path
from .models import (PropellantSpec, TankMaterial, TankSpec, EngineSpec, StageSpec, FairingSpec,
                     ConvergenceSettings, VehicleSpec, MotorSpec, BoosterSpec, SolidPropellantSpec)
from .units import G0

class _Loader(yaml.SafeLoader):
    """SafeLoader that also reads 7.0e6 / 1e-4 style floats (PyYAML's YAML-1.1 rule needs a signed exponent)."""


_Loader.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    re.compile(r"^[-+]?(?:[0-9][0-9_]*)(?:\.[0-9_]*)?(?:[eE][-+]?[0-9]+)$|^[-+]?(?:[0-9][0-9_]*)\.[0-9_]*$"),
    list("-+0123456789."))

PROVENANCE = ("user", "reference", "assumed")
REQUIRED = ("v", "u", "d", "s", "t")


class ConfigError(ValueError):
    """A problem with the configuration.

    `field` carries the dotted path of the input at fault when there is exactly one, so a user interface can
    take the person straight to it instead of making them hunt for the field the message names.
    """

    def __init__(self, message, field: str | None = None):
        super().__init__(message)
        self.field = field


def _unwrap(node, path, reg):
    if isinstance(node, dict) and "v" in node:
        missing = [k for k in REQUIRED if k not in node]
        if missing:
            raise ConfigError(f"input '{path}' is missing documentation keys {missing}")
        if node["t"] not in PROVENANCE:
            raise ConfigError(f"input '{path}': provenance 't' must be one of {PROVENANCE}, got {node['t']!r}")
        if not str(node["s"]).strip():
            raise ConfigError(f"input '{path}': empty source/justification")
        reg.append(dict(path=path, value=node["v"], units=node["u"], description=node["d"],
                        source=node["s"], provenance=node["t"]))
        return node["v"]
    if isinstance(node, dict):
        return {k: _unwrap(v, f"{path}.{k}" if path else k, reg) for k, v in node.items()}
    if isinstance(node, list):
        return [_unwrap(v, f"{path}[{i}]", reg) for i, v in enumerate(node)]
    raise ConfigError(f"input '{path}' = {node!r} is an undocumented bare value; use {{v:, u:, d:, s:, t:}}")


_PARSED: dict = {}


def _parsed(path):
    """The parsed YAML of a file, kept while the file is unchanged. Parsing the assumptions file is most of what
    loading a design costs (about a second, against 20 ms to size it), and the GUI's live preview loads the design
    on every change. Keyed on the modification time and size, so an edited file is read again; callers get a copy."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        # the command line printed a Python trace for a design that does not exist (review round 43, K1)
        raise ConfigError(f"there is no file {path}: give the path of a .yaml design, for example "
                          "config/default_design.yaml") from None
    key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    hit = _PARSED.get(key[0])
    if hit is None or hit[0] != key:
        # a folder, a file that is not YAML, or YAML with a syntax error printed a Python trace on the command line
        # (review round 44, K1b): each is refused in words, with the line where YAML gave up
        if os.path.isdir(path):
            raise ConfigError(f"{path} is a folder: give the path of a .yaml design file in it")
        try:
            with open(path, "r", encoding="utf-8") as f:
                doc = yaml.load(f, Loader=_Loader)
        except yaml.YAMLError as ex:
            mark = getattr(ex, "problem_mark", None)
            where = f" line {mark.line + 1}" if mark is not None else ""
            what = getattr(ex, "problem", None) or str(ex).splitlines()[0]
            raise ConfigError(f"{os.path.basename(path)}{where} is not valid YAML: {what}") from None
        except UnicodeDecodeError:
            raise ConfigError(f"{os.path.basename(path)} is not a text file: give the path of a .yaml design") from None
        except PermissionError:
            raise ConfigError(f"{path} cannot be read (permission denied)") from None
        if not isinstance(doc, dict):
            raise ConfigError(f"{os.path.basename(path)} is not a MERLIN design: a design file is a YAML mapping of "
                              "annotated inputs, as config/default_design.yaml is")
        hit = (key, doc)
        _PARSED[key[0]] = hit
    return hit[1]


def load_yaml_annotated(path, reg=None, extra=None):
    """Read and unwrap an annotated file. `extra` is merged in before unwrapping: library entries from the
    personal library and from a design's own `library:` block (see user_library), so they are checked and
    registered exactly like shipped ones."""
    reg = [] if reg is None else reg
    raw = copy.deepcopy(_parsed(path))
    meta = raw.pop("meta", {})
    # A design's `library:` block is not an input of the vehicle but entries for the library it is sized
    # against; it is handed back through meta for load_design to merge into the assumptions
    if "library" in raw:
        meta = dict(meta or {})
        meta["_library"] = raw.pop("library")
    if extra:
        from .user_library import merge as _merge
        _merge(raw, extra)
    # A `trade_study:` block is a study DECLARATION, not an input to the vehicle: plain YAML by design,
    # read by `studies.run_trade_study` and by the GUI's trade endpoint, never by the sizing loop. It was
    # not excluded here, so a file carrying one could be opened in the GUI and then refused on Size with
    # "trade_study.name is an undocumented bare value" - an error about a field that is not a field.
    raw.pop("trade_study", None)
    return _unwrap(raw, "", reg), meta, reg


#: Optional inputs a design file may leave out altogether, which the GUI still offers a field for. Setting
#: one creates it; any other unknown path is still refused, so a mistyped name cannot pass as a new input.
CREATABLE_LEAVES = {("mission", "cost_year"): dict(u="-", d="The year the costs are given in (1960 to 2100)"),
                    ("launch_site", "launched_from"): dict(u="-", d="ground | air: from a launch pad, or dropped from a "
                                                           "carrier aircraft at the release point below"),
                    ("air_launch", "release_altitude_m"): dict(u="m", d="Altitude at which the carrier aircraft releases the rocket"),
                    ("air_launch", "release_speed_mps"): dict(u="m/s", d="Speed of the carrier aircraft at release, which the rocket keeps"),
                    ("air_launch", "flight_path_angle_deg"): dict(u="deg", d="Climb angle of the flight path at release (0: level)"),
                    ("engine", "from_database"): dict(u="-", d="Name a row from config/engine_database.yaml and it fills "
                                                      "thrust, Isp, chamber pressure, area ratio, mass, envelope and mixture "
                                                      "ratio; leave empty for a rubber engine"),
                    # an engine from the database takes its chamber pressure from the row, and the design file then
                    # has no leaf to override it with (review/REVIEW_24.md B1: the HTP example refused every chamber-
                    # pressure fix with "unknown parameter path"). Set, the design's value wins over the row's
                    ("engine", "chamber_pressure_Pa"): dict(u="Pa", d="Chamber pressure. Sets the nozzle envelope (Eqs. "
                                                            "8:28/8:30) and the sea-level Isp; a database engine fills it "
                                                            "from its row, and a value here replaces the row's"),
                    ("motor", "from_database"): dict(u="-", d="Name a solid motor from the database and it fills its "
                                                     "propellant, Isp, thrust and mass; leave empty to size the motor"),
                    ("engine", "use_upper_stage_engine"): dict(u="-", d="Stage 1 only: fly a multiple of the second "
                                                                 "stage's engines - the same engine core (propellants, mixture "
                                                                 "ratio, mass flow per engine) with this stage's own sea-level "
                                                                 "nozzle - in the whole-number multiple of stage 2's count that "
                                                                 "comes closest to this stage's lift-off thrust-to-weight"),
                    ("frozen", "enabled"): dict(u="-", d="Freeze this stage: its propellant, dry mass and thrust are held "
                                                "at the values below instead of being sized, so the other stages are sized "
                                                "around it. Its delta-v is whatever that hardware gives under the stack "
                                                "above it; the stages left open share the rest of the requirement"),
                    ("frozen", "propellant_mass_kg"): dict(u="kg", d="Frozen stage: mission propellant (burned for "
                                                           "delta-v; residual, loading margin and start-up come on top as "
                                                           "this stage's fractions give them)"),
                    ("frozen", "dry_mass_kg"): dict(u="kg", d="Frozen stage: dry mass, including its engines and the "
                                                    "mass growth margin"),
                    ("frozen", "thrust_vac_N"): dict(u="N", d="Frozen stage: total vacuum thrust of all its engines"),
                    ("tank", "construction"): dict(u="-", d="How the tanks relate to the stage's skin: structural (the "
                                                    "tank wall is the stage's outer skin and carries its loads, at the stage "
                                                    "diameter), skinned (the tank sits inside a separate skin at the stage "
                                                    "diameter, which carries the loads; the skin's mass is added), or exposed "
                                                    "(a tank narrower than the stage with no skin over it: the stage necks in). "
                                                    "Empty: structural at the stage diameter, exposed when the tank is narrower"),
                    ("engine", "feed_system"): dict(u="-", d="How the propellant reaches the engines: pump (turbopump, "
                                                    "low tank pressure) or pressure_fed (the tanks push it in, so they hold more "
                                                    "than the chamber pressure: their walls are sized from that pressure, and "
                                                    "the helium and its bottle replace the pressurant fraction)"),
                    ("recovery", "mode"): dict(u="-", d="What happens to the stage after separation: expendable (thrown away), "
                                               "ship (lands on a ship downrange) or rtls (flies back and lands at the launch site). A stage "
                                               "that comes back carries legs, fins and the propellant to land with. Your payload stays the same, so the whole vehicle "
                                               "gets bigger; the Recovery tab shows how much more it could lift if the stage were thrown away"),
                    ("recovery", "propellant_method"): dict(u="-", d="Where the descent propellant comes from: simulated (the ascent "
                                               "and the landing are both flown), fraction (a share of the ascent propellant) or user "
                                               "(a load you give)"),
                    ("recovery", "propellant_fraction"): dict(u="-", d="Descent propellant as a share of the ascent propellant. 0.085 "
                                               "is advised for a landing downrange (Goldyn et al., 2025); flying back needs far more"),
                    ("recovery", "propellant_kg"): dict(u="kg", d="Descent propellant you give"),
                    ("recovery", "reserve_fraction"): dict(u="-", d="Extra descent propellant on top of what the simulated landing burns"),
                    ("recovery", "q_limit_Pa"): dict(u="Pa", d="Highest dynamic pressure the stage may meet on its way down. A lower limit "
                                               "needs a longer entry burn"),
                    ("recovery", "legs_fraction"): dict(u="-", d="Landing legs as a share of the rest of the stage's dry mass "
                                               "(0.09, Goldyn et al., 2025)"),
                    ("recovery", "grid_fins"): dict(u="-", d="Number of grid fins that steer the stage down; each is sized from the stage diameter"),
                    ("recovery", "other_hardware_kg"): dict(u="kg", d="Anything else recovery adds: cold-gas thrusters, heat shielding, strengthening"),
                    ("recovery", "entry_engines"): dict(u="-", d="Engines lit for the boostback and entry burns. Blank: a third of them"),
                    ("recovery", "landing_engines"): dict(u="-", d="Engines lit for the landing burn. Blank: the fewest that can stop the stage"),
                    ("engine", "cycle"): dict(u="-", d="How the pumps are driven. It changes no mass: it checks the chamber "
                                              "pressure against what such engines run at, and the Isp estimate uses it"),
                    ("engine", "cstar_mps"): dict(u="m/s", d="Delivered characteristic velocity c*, read only when "
                                                             "the engine dimensions come from the Edberg & Costa relations"),
                    ("mission", "deorbit_last_stage"): dict(u="-", d="Bring the last stage down after it has released the payload: it keeps the "
                                                            "propellant for one burn at apogee that drops its perigee into the "
                                                            "atmosphere. Your payload stays the same: the vehicle is sized a little "
                                                            "bigger to carry that propellant"),
                    ("mission", "deorbit_perigee_m"): dict(u="m", d="Perigee the de-orbit burn aims for. 50 km brings the stage in on "
                                                           "that same orbit; higher needs less propellant and leaves more to chance"),
                    ("mission", "ascent_profile"): dict(u="-", d="How the vehicle goes to orbit in the simulated ascent: "
                                                        "auto (straight in up to 200 km, Edberg & Costa p.373; above that, insertion "
                                                        "low and a second burn at the top), direct, or parking"),
                    ("mission", "parking_altitude_m"): dict(u="m", d="Altitude of the first insertion when the simulated "
                                                            "ascent raises its orbit afterwards"),
                    ("tank", "tanks_per_propellant"): dict(u="-", d="Side-by-side tanks: how many equal tanks each propellant is split "
                                                           "over. 2 gives four tanks in a ring, as on Vega's AVUM. They alternate "
                                                           "around the ring, so the stage stays balanced"),
                    ("vehicle", "optimise_thrust_to_weight"): dict(u="-", d="Let the search also choose the thrust-to-weight of every stage whose thrust follows from a T/W (a stage with a real engine or a fixed thrust keeps its own). More thrust means heavier engines; less means longer burns and larger losses. Needs the split optimisation on. With Edberg & Costa's loss regression the T/W reaches the losses only through the ascent time, so the simulated loss model gives the meaningful answer (and takes longer)"),
                    ("vehicle", "tw_liftoff_range"): dict(u="-", d="Range the search may choose stage 1's lift-off thrust-to-weight from, [lowest, highest]; never below the minimum lift-off T/W"),
                    ("vehicle", "tw_bind_acceleration"): dict(u="-", d="Hold the burnout acceleration limit (Limits to respect) in the thrust-to-weight search. Off: it is only a warning, as in a sizing without the search"),
                    ("vehicle", "tw_bind_dynamic_pressure"): dict(u="-", d="Hold the maximum dynamic pressure (Limits to respect) in the thrust-to-weight search. Needs the simulated losses, which fly each candidate"),
                    ("vehicle", "tw_bind_q_alpha"): dict(u="-", d="Hold the maximum q-alpha in the design's winds (Limits to respect) in the thrust-to-weight search. Needs the simulated losses, which fly each candidate"),
                    ("vehicle", "tw_bind_structure"): dict(u="-", d="Let each candidate's structure follow the loads it flies: every shell's mass is scaled by its required thickness (Edberg & Costa Chapter 10, from the flown loads) relative to the design as entered, so more thrust costs structure as well as engines. The design as entered keeps its mass relations exactly. Needs the simulated losses"),
                    ("vehicle", "tw_upper_range"): dict(u="-", d="Range the search may choose each upper stage's ignition thrust-to-weight from, [lowest, highest]"),
                    ("boosters", "core_throttle_fraction"): dict(u="-", d="Thrust of the core stage while the strap-ons burn, as a fraction of its full thrust, from the time below until the last strap-on burns out (1 = full thrust throughout). A core with strap-ons of its own size throttles down so that it outlasts them: Delta IV Heavy's core runs at about 58 % from some 50 s after lift-off. The throttled engine keeps its full-thrust Isp. A liquid core only"),
                    ("fairing", "boattail"): dict(u="-", d="A fairing wider than the stage under it tapers down to that stage. fairing: the taper is the fairing's own boattail skirt, of the fairing's material, and is dropped with it, as on Atlas V and Falcon 9 (Edberg & Costa p.5). stage: it is a conical adapter on the upper stage, of the stages' skirt material, and stays on it to orbit"),
                    # a design without an aerodynamics block flies the geometry drag model; these let the GUI change
                    # it, and load a CSV table, there too (review/REVIEW_9.md B2)
                    ("aerodynamics", "drag_model"): dict(u="-", d="How the drag coefficient is worked out: geometry (from this vehicle's own shape, against Mach), book_titan2 (Edberg & Costa's Titan II curve), table (your Mach and Cd tables) csv (the same table, read from a CSV file) or constant (one Cd at every Mach)"),
                    ("aerodynamics", "csv_file"): dict(u="-", d="The CSV file the drag table was read from, for drag_model csv: Mach in one column, Cd or Cx in another, with or without a header. Its values are written into mach_table and cd_table (and the power-off table, from a power-off column), so the design keeps them without the file"),
                    ("aerodynamics", "constant_cd"): dict(u="-", d="The drag coefficient at every Mach number, for drag_model constant"),
                    ("aerodynamics", "mach_table"): dict(u="-", d="Mach numbers for drag_model table or csv, in rising order"),
                    ("aerodynamics", "cd_table"): dict(u="-", d="Drag coefficient at each Mach number of mach_table with the engines on, for drag_model table or csv; with no engines-off table, used with the engines off too"),
                    # rows some shipped designs lacked, so the atmosphere could not be chosen and the T/W search's dynamic-
                    # pressure bind had no limit there (review/REVIEW_11.md B3)
                    # a design with no method entry could not be given 'Mass I give' (review/REVIEW_14.md B3)
                    ("vehicle", "payload_adapter_method"): dict(u="-", d="How the payload adapter's mass is found: mer (Edberg & Costa Table 8.8) | fraction (0.15 x payload) | auto (the fraction below the small-payload threshold, the relation above it) | user (the mass you give)"),
                    ("mission", "atmosphere_model"): dict(u="-", d="book_exponential (Eqs. 6:50/6:53, h0 = 7.64 km, with US76 temperature for the speed of sound) | us76 (the 1976 standard throughout)"),
                    ("constraints", "max_dynamic_pressure_Pa"): dict(u="Pa", d="Dynamic pressure the vehicle may be flown to, held by the thrust-to-weight search when it binds dynamic pressure. Empty: no limit"),
                    ("aerodynamics", "cd_table_power_off"): dict(u="-", d="Drag coefficient at each Mach number of mach_table with the engines off (a coast), for drag_model table or csv. Empty: the one table is used powered and coasting"),
                    ("aerodynamics", "surface_roughness_m"): dict(u="m", d="Equivalent sand-grain roughness of the skin, for the geometry drag model"),
                    ("aerodynamics", "nose_shape"): dict(u="-", d="cone | ogive - shape of the fairing nose, for the geometry drag model"),
                    ("aerodynamics", "nose_bluntness"): dict(u="-", d="Diameter of a spherical nose tip over the fairing diameter, for the geometry drag model"),
                    ("boosters", "max_length_m"): dict(u="m", d="Longest one booster may be, nose included (a road or rail limit). A longer booster is refused, offered a higher limit or a wider booster that fits. Empty means no limit"),
                    ("boosters", "n_engines"): dict(u="-", d="Engines (nozzles) on one booster, each of the nozzle exit diameter, in a ring: what the drawings, the CAD and the base drag show. The thrust and the mass do not depend on it"),
                    ("boosters", "thrust_mode"): dict(u="-", d="What sets the boosters' thrust: burn_time (the burn time given; thrust = propellant flow x Isp) | thrust (the vacuum thrust of one booster given; the burn time is then its propellant x g0 x vacuum Isp / thrust)"),
                    ("boosters", "thrust_vac_each_N"): dict(u="N", d="Vacuum thrust of one booster, read when thrust_mode is thrust. The burn time follows from it: propellant x g0 x vacuum Isp / thrust"),
                    ("boosters", "core_throttle_after_s"): dict(u="s", d="Time after lift-off at which the core throttles down to the fraction above. The vehicle always lifts off at full thrust, so this must be more than 0 s")}


#: a frozen stage's block (stages[N].frozen), written by the GUI's Freeze button from the stage as last sized
#: a stage that comes back (stages[N].recovery, recovery.py)
RECOVERY_KEYS = ("mode", "propellant_method", "propellant_fraction", "propellant_kg", "reserve_fraction", "q_limit_Pa",
                 "legs_fraction", "grid_fins", "other_hardware_kg", "entry_engines", "landing_engines")
FROZEN_KEYS = ("enabled", "propellant_mass_kg", "dry_mass_kg", "thrust_vac_N")


def _boattail(f: dict) -> str:
    """fairing.boattail, 'fairing' when the file leaves it out (every design written before 2026-12-24)."""
    v = f.get("boattail")
    v = "fairing" if v in (None, "") else str(v).strip().lower()
    if v not in ("fairing", "stage"):
        ex = ConfigError(f"fairing.boattail: the taper under a wider fairing belongs to the fairing or to the stage (it is {f.get('boattail')!r})",
                         field="fairing.boattail")
        ex.options = [{"label": "Part of the fairing, dropped with it", "path": "fairing.boattail", "value": "fairing"},
                      {"label": "Part of the upper stage, kept to orbit", "path": "fairing.boattail", "value": "stage"}]
        raise ex
    return v


def _read_frozen(sd: dict, ctx: str):
    """The stage's frozen hardware as the sizing reads it, or None when the stage is not frozen."""
    fz = sd.get("frozen")
    if not isinstance(fz, dict) or not _flag(fz, "enabled", False, f"{ctx}.frozen.enabled", blank_ok=True):
        return None
    out = {}
    for key, name in (("propellant_mass_kg", "m_prop_kg"), ("dry_mass_kg", "m_dry_kg"), ("thrust_vac_N", "thrust_vac_N")):
        v = fz.get(key)
        if v is None:
            what = {"propellant_mass_kg": "mission propellant", "dry_mass_kg": "dry mass",
                    "thrust_vac_N": "vacuum thrust"}[key]
            n = int(re.sub(r"\D", "", ctx) or 0) + 1
            ex = ConfigError(f"stage {n} is frozen but its {what} is empty: type it under "
                             "the stage's Freeze switch (from the stage's own data, or press Size first and freeze again "
                             "to take it from the sizing), or unfreeze the stage",
                             field=f"{ctx}.frozen.{key}")
            # the way out that needs no number: unfreezing (the go-to for the empty field comes from `field`)
            ex.options = [{"label": "Unfreeze the stage", "path": f"{ctx}.frozen.enabled", "value": False}]
            raise ex
        out[name] = float(v)
    return out


#: the winds-aloft block's inputs, created on a design that has no wind block (example_boosters; review/REVIEW_20.md B3,
#: REVIEW_18): the wind is optional, and a design without it flies Edberg & Costa's profile
WIND_LEAVES = {"profile": dict(u="-", d="The winds-aloft profile: book_amr_95 (Edberg & Costa's), or a file"),
               "kind": dict(u="-", d="gust_envelope | steady: what the profile's speeds are"),
               "gust_increment_mps": dict(u="m/s", d="Gust added on top of a steady profile. Above zero it replaces "
                                                     "the gust a profile file declares; zero keeps the file's. A steady "
                                                     "profile always has a gust: for data that already contains it, "
                                                     "use kind gust_envelope")}


def creatable_meta(keys) -> dict | None:
    """Units and description of an optional input that may be created, or None."""
    if len(keys) == 3 and list(keys[:2]) == ["mission", "wind"] and keys[2] in WIND_LEAVES:
        return WIND_LEAVES[keys[2]]
    if len(keys) == 3 and list(keys[:2]) == ["mission", "cost"]:
        from . import cost as _cost                      # the Cost tab's settings (cost.INPUTS and per element)
        if _cost.known_input(keys[2]):
            d = _cost.INPUTS.get(keys[2])
            return dict(u=d[1], d=f"{d[2]}. {d[3]}") if d else dict(u="-", d="Cost model factor of one element")
    return CREATABLE_LEAVES.get(tuple(keys[-2:]))


def creatable_leaf(keys) -> bool:
    return creatable_meta(keys) is not None


def creatable_parent(node, keys) -> None:
    """A design without a `mission.cost` block gets an empty one when its first setting is made; a stage without a
    `frozen` block gets one when it is first frozen."""
    if len(keys) == 3 and keys[0] == "boosters" and keys[1] == "recovery":
        if keys[2] not in RECOVERY_KEYS:
            raise ConfigError(f"unknown parameter path '{'.'.join(keys)}'")
        if isinstance(node.get("boosters"), dict) and not isinstance(node["boosters"].get("recovery"), dict):
            node["boosters"]["recovery"] = {}
        return
    if len(keys) == 4 and keys[0] == "stages" and keys[2] in ("frozen", "recovery"):
        if keys[3] not in (FROZEN_KEYS if keys[2] == "frozen" else RECOVERY_KEYS):
            raise ConfigError(f"unknown parameter path '{'.'.join(keys)}'")
        st = node["stages"][int(keys[1])]
        if not isinstance(st.get(keys[2]), dict):
            st[keys[2]] = {}
        return
    if list(keys[:2]) == ["mission", "cost"]:
        if not creatable_leaf(keys):
            raise ConfigError(f"unknown parameter path '{'.'.join(keys)}'")
        if not isinstance(node["mission"].get("cost"), dict):
            node["mission"]["cost"] = {}
    if len(keys) == 3 and list(keys[:2]) == ["mission", "wind"] and creatable_leaf(keys) \
            and isinstance(node.get("mission"), dict) and not isinstance(node["mission"].get("wind"), dict):
        node["mission"]["wind"] = {}
    if len(keys) == 3 and list(keys[:2]) == ["mission", "air_launch"] and creatable_leaf(keys) \
            and isinstance(node.get("mission"), dict) and not isinstance(node["mission"].get("air_launch"), dict):
        node["mission"]["air_launch"] = {}
    if len(keys) == 3 and list(keys[:2]) == ["mission", "aerodynamics"] and creatable_leaf(keys) \
            and isinstance(node.get("mission"), dict) and not isinstance(node["mission"].get("aerodynamics"), dict):
        node["mission"]["aerodynamics"] = {}


def _air_launch(m: dict, site: dict):
    """The release point when the vehicle is air-launched, else None. `launch_site.launched_from` decides; a file
    without it is air-launched when it has an `air_launch` block, as every file was read before the choice existed.
    Chosen 'air' with no release point yet, the block is there with its values empty, so the check asks for them."""
    how = site.get("launched_from")
    al = m.get("air_launch") if isinstance(m.get("air_launch"), dict) else None
    if how == "ground":
        return None
    if how == "air":
        out = {"release_altitude_m": None, "release_speed_mps": None}
        out.update({k: v for k, v in (al or {}).items() if v is not None})
        return out
    return al or None


def assumptions_doc(assumptions_path, design_path=None) -> dict:
    """The annotated assumptions document as a design sees it: shipped, plus the personal library, plus the
    design's own `library:` block. For the GUI's choice lists, which must offer exactly what the sizing reads."""
    from .user_library import extra_entries, merge
    with open(assumptions_path, encoding="utf-8") as fh:
        doc = yaml.load(fh, Loader=_Loader) or {}
    block = None
    if design_path:
        with open(design_path, encoding="utf-8") as fh:
            block = (yaml.load(fh, Loader=_Loader) or {}).get("library")
    return merge(doc, extra_entries(block))


def deep_set(d: dict, dotted: str, value):
    """Set e.g. 'stages.0.engine.isp_vac_s' on a nested dict/list structure (used by sensitivity studies).

    Both index spellings are accepted. The input register writes `stages[0].engine.isp_vac_s`, while the
    sensitivity and trade drivers write `stages.0.engine.isp_vac_s`; anything holding a path from the register
    - the GUI above all - would otherwise fail on every per-stage value with a bare KeyError.
    """
    cur = d
    keys = re.sub(r"\[(\d+)\]", r".\1", str(dotted)).split(".")
    creatable_parent(d, keys)
    for n, k in enumerate(keys[:-1]):
        # a block the design does not have (mission.wind on a design without one) is refused as an unknown leaf is,
        # not raised as a bare KeyError (review/REVIEW_5.md A1: 2 of 2 through run_sizing)
        try:
            cur = cur[int(k)] if isinstance(cur, list) else cur[k]
        except (KeyError, IndexError, ValueError, TypeError):
            # spelled as the input register spells it, stages[5] not stages.5, and a stage is a stage, not a block
            # (review/REVIEW_6.md C3)
            have = re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", ".".join(keys[:n + 1]))
            what = "stage" if re.match(r"stages\[", have) else "block"
            if what == "stage":
                nst = len(d.get("stages") or [])
                raise ConfigError(f"unknown parameter path '{dotted}': this design has no {have} - its stages are "
                                  f"stages[0] to stages[{nst - 1}]" if nst else f"unknown parameter path '{dotted}'") from None
            raise ConfigError(f"unknown parameter path '{dotted}': this design has no '{have}' block") from None
    last = keys[-1]
    if not isinstance(cur, (dict, list)):
        # earth_model.mu_m3_s2 and mission.payload_mass_kg.extra went on past a single value and crashed with an
        # AttributeError or a TypeError (review round 59, L1)
        have = re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", ".".join(keys[:-1]))
        raise ConfigError(f"unknown parameter path '{dotted}': '{have}' is a single value, not a block", field=have)
    if isinstance(cur, list):
        try:
            cur[int(last)] = value
        except (ValueError, IndexError):
            raise ConfigError(f"unknown parameter path '{dotted}'") from None
        return
    else:
        if last not in cur and not creatable_leaf(keys):
            kind = cur.get("stage_type")
            kind = kind.get("v") if isinstance(kind, dict) else kind
            if len(keys) == 3 and keys[0] == "stages" and kind == "solid" and last in ("fuel", "oxidizer", "mixture_ratio_OF"):
                # a solid stage burns one propellant, named in `propellant` (second 2026-12-23 review: 2 cases of
                # "unknown parameter path 'stages[0].fuel'" with no field and no fix)
                raise ConfigError(f"stage {int(keys[1]) + 1} is a solid motor: it burns one propellant, set in its "
                                  f"propellant field, not a {last.replace('_', ' ')}", field=f"stages[{keys[1]}].propellant")
            raise ConfigError(f"unknown parameter path '{dotted}'")
        cur[last] = value


def _need(d: dict, key: str, ctx: str):
    """A required input: it must be present AND filled in.

    The emptiness check matters as much as the presence one. A half-filled design - exactly what the GUI's
    New button produces, on purpose - carries `v: null` on the fields the user has still to supply, and
    without this the null travelled on into the arithmetic and surfaced as
    `TypeError: unsupported operand type(s) for *: 'NoneType' and 'float'`, which names neither the field nor
    the remedy. Fields that are genuinely optional are read with `.get()` and never come through here, so a
    null arriving at this function always means "required, and still empty".
    """
    if key not in d:
        raise ConfigError(f"missing required input '{ctx}.{key}'")
    v = d[key]
    if v is None:
        raise ConfigError(f"'{ctx}.{key}' is empty and has to be filled in", field=f"{ctx}.{key}")
    return v


def _build_solid_stage(i: int, sd: dict, ctx: str) -> StageSpec:
    """Serial solid stage: a motor casing replaces the tanks and the engine (Edberg & Costa Sec. 8.5)."""
    mo = _need(sd, "motor", ctx)
    mc = ctx + ".motor"
    motor = MotorSpec(
        name=_need(mo, "name", mc), n_motors=int(mo.get("n_motors", 1)),
        thrust_mode=_need(mo, "thrust_mode", mc), thrust_vac_total_N=mo.get("thrust_vac_total_N"),
        tw_ignition=mo.get("thrust_to_weight_ignition"), burn_time_s=mo.get("burn_time_s"),
        isp_vac_s=_need(mo, "isp_vac_s", mc), isp_sl_s=mo.get("isp_sl_s"),
        isp_mode=_need(mo, "isp_effective_mode", mc), isp_weight_sl=mo.get("isp_sl_weight", 1.0 / 3.0),
        isp_user_s=mo.get("isp_effective_user_s"), expansion_ratio=_need(mo, "expansion_ratio", mc),
        chamber_pressure_Pa=_need(mo, "chamber_pressure_Pa", mc), cstar_mps=_need(mo, "cstar_mps", mc),
        nozzle_geometry_method=_need(mo, "nozzle_geometry_method", mc), exit_diameter_m=mo.get("exit_diameter_m"),
        nozzle_length_m=mo.get("nozzle_length_m"), embed_fraction=_need(mo, "embed_fraction", mc),
        casing_mass_method=_need(mo, "casing_mass_method", mc), casing_mass_fraction=mo.get("casing_mass_fraction"),
        casing_mass_kg=mo.get("casing_mass_kg"), casing_volume_factor=_need(mo, "casing_volume_factor", mc),
        dome_AR=_need(mo, "dome_aspect_ratio", mc), wall_t_assumed_m=_need(mo, "wall_thickness_assumed_m", mc),
        tvc_mass_kg=mo.get("tvc_mass_kg", 0.0), igniter_mass_kg=mo.get("igniter_mass_kg", 0.0),
        cycle="solid", db_entry=mo.get("from_database"))
    lay = _need(sd, "layout", ctx)
    return StageSpec(
        index=i + 1, name=_need(sd, "name", ctx), fuel="", oxidizer="", of_ratio=1.0,
        residual_fraction=_need(sd, "residual_fraction", ctx),
        loading_margin_fraction=_need(sd, "loading_margin_fraction", ctx),
        startup_time_s=sd.get("startup_time_s", 0.0), diameter_m=_need(sd, "diameter_m", ctx),
        structure_mode=_need(sd, "structure_mode", ctx), structural_factor_s=sd.get("structural_factor_s"),
        tank=None, engine=None,
        aft_skirt_over_D=_need(lay, "aft_skirt_over_D", ctx + ".layout"), intertank_over_D=0.0,
        fwd_skirt_over_D=_need(lay, "fwd_skirt_over_D", ctx + ".layout"),
        interstage_min_length_m=_need(lay, "interstage_min_length_m", ctx + ".layout"),
        interstage_clearance_m=_need(lay, "interstage_clearance_m", ctx + ".layout"),
        interstage_half_angle_deg=_need(lay, "interstage_half_angle_deg", ctx + ".layout"),
        feed_mass_per_engine_kg=0.0, pressurant_fraction=0.0,
        separation_hw_kg=_need(sd, "separation_hardware_mass_kg", ctx),
        other_mass_kg=_need(sd, "other_equipment_mass_kg", ctx),
        inert_margin_fraction=_need(sd, "inert_mass_margin_fraction", ctx),
        structure_mass_factor=_need(sd, "structure_mass_factor", ctx), max_length_m=sd.get("max_length_m"),
        avionics_kg_override=sd.get("avionics_mass_override_kg"), stage_type="solid",
        propellant=_need(sd, "propellant", ctx), motor=motor)


BOOSTER_THRUST_MODES = ("burn_time", "thrust")
#: burn times a strap-on set by its thrust may have (assumed, and wide on purpose): outside it the thrust is a typing
#: slip, as 1 N was in the 2026-12-23 review, which gave a 45-million-second burn
BOOSTER_BURN_RANGE_S = (5.0, 600.0)


def _booster_thrust_mode(bd: dict) -> str:
    """The booster thrust mode, read as fairing.boattail is: "Thrust" and "BURN_TIME" are the modes they name. They
    were refused, and the fix offered for "Thrust" switched to the other mode (review/REVIEW_3.md C7, open to REVIEW_8)."""
    return str(bd.get("thrust_mode") or "burn_time").strip().lower()


def _booster_burn_time(bd: dict, c: str = "boosters", core_burn_s: float | None = None) -> float:
    """The burn time of one booster: the one given, or with `thrust_mode: thrust` the time its mission propellant
    lasts at the vacuum thrust given (t = m_prop g0 Isp_vac / F_vac, the same relation mass_budget uses the other way
    round), so the rest of the model sees a burn time either way."""
    mode = _booster_thrust_mode(bd)
    if mode not in BOOSTER_THRUST_MODES:
        ex = ConfigError(f"{c}.thrust_mode: '{mode}' is not one of {', '.join(BOOSTER_THRUST_MODES)}",
                         field=f"{c}.thrust_mode")
        ex.options = [{"label": "From the burn time", "path": f"{c}.thrust_mode", "value": "burn_time"},
                      {"label": "From the vacuum thrust", "path": f"{c}.thrust_mode", "value": "thrust"}]
        raise ex
    if mode != "thrust":
        tb = _need(bd, "burn_time_s", c)
        lo, hi = BOOSTER_BURN_RANGE_S
        # 2,000 s typed was accepted while the same burn reached from a thrust was refused (review/REVIEW_29.md N3)
        if isinstance(tb, (int, float)) and not isinstance(tb, bool) and not lo <= float(tb) <= hi:
            top = hi if not core_burn_s or not lo <= 0.95 * core_burn_s < hi else 0.95 * core_burn_s
            to = round(min(max(float(tb), lo), top), 1)
            ex = ConfigError(f"{c}.burn_time_s: a strap-on burns for {lo:.0f}-{hi:.0f} s, not {float(tb):,.0f} s",
                             field=f"{c}.burn_time_s")
            ex.options = [{"label": f"Burn for {to:,.0f} s", "path": f"{c}.burn_time_s", "value": to,
                           "note": "the nearest burn in the range" + (", and one the frozen core outlasts"
                                                                       if to < hi and float(tb) > hi else "")}]
            raise ex
        return tb
    F = bd.get("thrust_vac_each_N")
    if isinstance(F, bool) or not isinstance(F, (int, float)) or not F > 0:
        ex = ConfigError(f"{c}.thrust_vac_each_N: the boosters' thrust is set by a vacuum thrust, so it needs a number "
                         f"greater than 0 (it is {F!r})", field=f"{c}.thrust_vac_each_N")
        ex.options = [{"label": "Set the burn time instead", "path": f"{c}.thrust_mode", "value": "burn_time"}]
        raise ex
    mg = float(_need(bd, "propellant_mass_each_kg", c)) * G0 * float(_need(bd, "isp_vac_s", c))
    t = mg / float(F)
    lo, hi = BOOSTER_BURN_RANGE_S
    if not lo <= t <= hi:
        # a frozen core burns for a fixed time, and boosters that outlast it are refused next: the 600 s edge was offered
        # on a frozen Falcon Heavy whatever thrust was typed, and refused every time (review/REVIEW_28.md R1). Aimed
        # at 95 % of the core's burn (ASSUMED) when that is inside the range
        top = hi if not core_burn_s or not lo <= 0.95 * core_burn_s < hi else 0.95 * core_burn_s
        tt = min(max(t, lo), top)
        # rounded to a kilonewton inward, so the burn it gives is inside the range (rounding out gave 601 s)
        Fo = (-(-mg / tt // 1e3) if t > tt else mg / tt // 1e3) * 1e3
        if Fo <= 0.0:
            # under a kilonewton (1 kg of propellant a booster) it rounded to 0 kN and the label divided by it
            # (review/REVIEW_37.md C1): rounded to a newton instead, never below one
            Fo = max(1.0, float(-(-mg / tt // 1.0) if t > tt else mg / tt // 1.0))
        thrust_txt = f"{Fo / 1e3:,.0f} kN" if Fo >= 1e3 else f"{Fo:,.0f} N"
        ex = ConfigError(f"{c}.thrust_vac_each_N: {float(F) / 1e3:,.0f} kN each burns the strap-ons' propellant in "
                         f"{t:,.0f} s, outside the {lo:.0f}-{hi:.0f} s a strap-on burns", field=f"{c}.thrust_vac_each_N")
        ex.options = [{"label": f"{'Lower' if Fo < float(F) else 'Raise'} the thrust to {thrust_txt} each "
                                f"(a {mg / Fo:.0f} s burn)", "path": f"{c}.thrust_vac_each_N", "value": Fo}]
        tb = bd.get("burn_time_s")
        if isinstance(tb, (int, float)) and not isinstance(tb, bool) and lo <= float(tb) <= hi:
            # the edge of the range was refused again in 7 of 13 (a 599 s burn outlasts the core; a 5 s one is stronger
            # than the whole lift-off): the strap-on's own burn time, which the design was built with, goes first
            ex.options.insert(0, {"label": f"Set the strap-ons by their burn time again, {float(tb):,.0f} s",
                                  "path": f"{c}.thrust_mode", "value": "burn_time",
                                  "note": "the burn time in the design, a thrust of "
                                          + (f"{mg / float(tb) / 1e3:,.0f} kN" if mg / float(tb) >= 1e3 else f"{mg / float(tb):,.0f} N")
                                          + " each"})   # "0 kN" under a kilonewton (review/REVIEW_38.md C1b)
        raise ex
    return t


def _booster_engines(bd: dict, c: str) -> int:
    """How many engines one booster has (1 when the design does not say): a whole number of at least 1."""
    n = bd.get("n_engines")
    if n is None:
        return 1
    if isinstance(n, bool) or not isinstance(n, (int, float)) or n < 1 or int(n) != n:
        ex = ConfigError(f"{c}.n_engines: a booster has a whole number of engines, at least 1 (it is {n!r})",
                         field=f"{c}.n_engines")
        ex.options = [{"label": "One engine per booster", "path": f"{c}.n_engines", "value": 1}]
        raise ex
    return int(n)


def _frozen_core_burn(bd: dict, stages) -> float | None:
    """How long the frozen stage the boosters are strapped to burns at full thrust (t = m_prop g0 Isp_vac / F_vac), or
    None when it is not frozen or the figures are missing."""
    try:
        st = stages[int(bd.get("attach_stage", 1)) - 1]
        fz = st.frozen
        return fz["m_prop_kg"] * G0 * st.prop_system.isp_vac_s / fz["thrust_vac_N"] if fz else None
    except (IndexError, KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError):
        return None


def _build_boosters(bd: dict, core_burn_s: float | None = None) -> BoosterSpec:
    c = "boosters"
    n = _whole_count(_need(bd, "n_total", c), "boosters.n_total", "booster")
    return BoosterSpec(
        name=_need(bd, "name", c), n_total=n,
        n_ground_lit=_whole_count(bd.get("n_ground_lit", n), "boosters.n_ground_lit", "booster", least=0),
        kind=_need(bd, "type", c), attach_stage=_whole_count(bd.get("attach_stage", 1), "boosters.attach_stage", "stage"),
        propellant=bd.get("propellant"), fuel=bd.get("fuel"), oxidizer=bd.get("oxidizer"),
        of_ratio=bd.get("mixture_ratio_OF"), isp_vac_s=_need(bd, "isp_vac_s", c), isp_sl_s=bd.get("isp_sl_s"),
        isp_mode=_need(bd, "isp_effective_mode", c), isp_weight_sl=bd.get("isp_sl_weight", 1.0 / 3.0),
        prop_mass_each_kg=_need(bd, "propellant_mass_each_kg", c), burn_time_s=_booster_burn_time(bd, c, core_burn_s),
        thrust_mode=_booster_thrust_mode(bd), thrust_vac_each_N=bd.get("thrust_vac_each_N"),
        n_engines=_booster_engines(bd, c),
        residual_fraction=bd.get("residual_fraction", 0.0),
        inert_mass_method=_need(bd, "inert_mass_method", c), inert_mass_fraction=bd.get("inert_mass_fraction"),
        inert_mass_each_kg=bd.get("inert_mass_each_kg"), inert_margin_fraction=bd.get("inert_mass_margin_fraction", 0.0),
        diameter_m=_need(bd, "diameter_m", c), dome_AR=bd.get("dome_aspect_ratio", 1.0),
        nose_length_over_D=bd.get("nose_length_over_D", 1.5), base_z_offset_m=bd.get("base_z_offset_m", 0.0),
        radial_gap_m=bd.get("radial_gap_m", 0.2), exit_diameter_m=_need(bd, "exit_diameter_m", c),
        nozzle_length_m=_need(bd, "nozzle_length_m", c), attach_hw_mass_each_kg=bd.get("attach_hardware_mass_each_kg", 0.0),
        casing_volume_factor=bd.get("casing_volume_factor", 1.12), wall_t_assumed_m=bd.get("wall_thickness_assumed_m", 0.0),
        core_throttle_fraction=float(bd.get("core_throttle_fraction", 1.0) if bd.get("core_throttle_fraction") is not None else 1.0),
        core_throttle_after_s=float(bd.get("core_throttle_after_s", 0.0) or 0.0),
        max_length_m=bd.get("max_length_m"), recovery=_booster_recovery(bd))


def _booster_recovery(bd: dict):
    """boosters.recovery read like a stage's; a solid booster cannot land on its engines."""
    from . import recovery as _rec
    try:
        r = _rec.read(bd.get("recovery"), "boosters")
    except _rec.RecoveryError as ex:
        err = ConfigError(str(ex), field=ex.field)
        err.options = ex.options
        raise err from ex
    if r is not None and str(bd.get("type", "")).strip().lower() == "solid":
        err = ConfigError("boosters.recovery: a solid booster cannot land on its engines (it cannot be throttled or "
                          "relit), so it can only be thrown away", field="boosters.recovery.mode")
        err.options = [{"label": "Throw the boosters away", "path": "boosters.recovery.mode", "value": "expendable"},
                       {"label": "Use liquid boosters", "path": "boosters.type", "value": "liquid",
                        "note": "a liquid booster needs its fuel, oxidiser and mixture ratio, and an inert mass method"}]
        raise err
    return r


def build_spec(design: dict, assump: dict, reg: list | None = None, name: str = "design") -> VehicleSpec:
    """Convert unwrapped dicts into typed specs (no defaults are invented here).

    Library references are resolved here rather than in load_design so that EVERY route into a spec gets them -
    the GUI, the trade-study driver and the tests build specs without going through load_design, and a design
    whose propellants resolve on one route and not another is a trap.
    """
    reg = [] if reg is None else reg
    from .engine_db import expand_design as _expand_engines
    from .propellant_db import expand_design as _expand_combinations
    # The engine database runs first: an engine row's own mixture ratio is the more specific statement, so it
    # is already in place by the time the combination library looks for gaps to fill.
    _engine_notes = _expand_engines(design, reg)
    _combo_notes = _expand_combinations(design, assump, reg)
    # A named launch site fills the latitude, so this has to run before the mission block is read below.
    from .launch_sites import expand_design as _expand_site
    _site_note = _expand_site(design, reg)
    m = _need(design, "mission", "")
    orb = _need(m, "orbit", "mission")
    site = _need(m, "launch_site", "mission")
    loss = _need(m, "losses", "mission")
    mission = dict(
        orbit_type=_need(orb, "type", "mission.orbit"),
        perigee_altitude_m=_need(orb, "perigee_altitude_km", "mission.orbit") * 1e3,
        apogee_altitude_m=None if orb.get("apogee_altitude_km") is None else orb["apogee_altitude_km"] * 1e3,
        eccentricity=orb.get("eccentricity"),
        inclination_deg=_need(orb, "inclination_deg", "mission.orbit"),
        site_latitude_deg=_need(site, "latitude_deg", "mission.launch_site"),
        # Optional, and only the impact-point map reads it: a design written before the map existed simply has
        # no longitude, and that is handled where it is consumed rather than demanded here.
        site_longitude_deg=site.get("longitude_deg"),
        site_altitude_m=site.get("altitude_m"),
        launch_azimuth_deg=site.get("azimuth_deg"),
        # 'false' typed as text read as on, here and in the inputs below (review round 64, M1): every on/off input is read
        # by _flag; the optional ones take their default when blank, as they do when left out
        include_earth_rotation=(_need(site, "include_earth_rotation", "mission.launch_site"),
                                _flag(site, "include_earth_rotation", True, "mission.launch_site.include_earth_rotation"))[1],
        loss_model=_need(loss, "model", "mission.losses"),
        gravity_loss_mps=loss.get("gravity_mps"),
        drag_loss_mps=loss.get("drag_mps"),
        steering_loss_mps=loss.get("steering_mps"),
        other_allowance_mps=_need(loss, "other_allowance_mps", "mission.losses"),
        staging_delay_s=_need(loss, "staging_delay_s", "mission.losses"),
        ascent_time_override_s=loss.get("ascent_time_override_s"),
        design_margin_fraction=_need(loss, "design_margin_fraction", "mission.losses"),
        dv_override_mps=m.get("delta_v_override_mps"),
        air_launch=_air_launch(m, site),
        launched_from=site.get("launched_from"),
        # the 3-DoF ascent trajectory study reads these; all optional, all defaulted
        aerodynamics=m.get("aerodynamics"),
        atmosphere_model=m.get("atmosphere_model"),
        vertical_rise_s=m.get("vertical_rise_s"),
        last_ascent_stage=m.get("last_ascent_stage"),
        ascent_profile=m.get("ascent_profile"), parking_altitude_m=m.get("parking_altitude_m"),
        # the Chapter 9 load cases read this; optional, defaults to a vehicle standing on the ground
        pad_height_m=m.get("pad_height_m"), wind=m.get("wind"),
        deorbit_last_stage=_flag(m, "deorbit_last_stage", False, "mission.deorbit_last_stage", blank_ok=True), deorbit_perigee_m=m.get("deorbit_perigee_m"),
        # Chapter 17 cost model
        cost_year=m.get("cost_year"), cost=m.get("cost"),
    )
    f = _need(design, "fairing", "")
    fairing = FairingSpec(
        diameter_m=_need(f, "diameter_m", "fairing"), nose_length_over_D=_need(f, "nose_length_over_D", "fairing"),
        axial_clearance_m=_need(f, "axial_clearance_m", "fairing"),
        radial_clearance_m=_need(f, "radial_clearance_m", "fairing"),
        envelope_diameter_m=_need(m, "payload_envelope_diameter_m", "mission"),
        envelope_length_m=_need(m, "payload_envelope_length_m", "mission"),
        material=_need(f, "material", "fairing"), jettison_stage=int(_need(f, "jettison_at_stage_start", "fairing")),
        mass_override_kg=f.get("mass_override_kg"), boattail=_boattail(f))

    props = {}
    for pname, p in _need(assump, "propellants", "assumptions").items():
        props[pname] = PropellantSpec(pname, p["density_kg_m3"], p.get("boiling_K"), p["insulation_kg_m2"],
                                      p.get("tank_mer_per_kg"), p.get("tank_mer_ref_density"), role=p.get("role"))
    mats = _need(assump, "tank_materials", "assumptions")

    solid_props = {}
    for pname, p in (assump.get("solid_propellants") or {}).items():
        solid_props[pname] = SolidPropellantSpec(pname, p["density_kg_m3"], p.get("isp_note", ""),
                                                 p.get("source", ""), c_star_mps=p.get("c_star_mps", 0.0),
                                                 burn_rate_exponent=p.get("burn_rate_exponent", 0.0))

    stages = []
    for i, sd in enumerate(_need(design, "stages", "")):
        ctx = f"stages[{i}]"
        if sd.get("stage_type", "liquid") == "solid":
            stages.append(_build_solid_stage(i, sd, ctx))
            continue
        tk = _need(sd, "tank", ctx)
        mname = _need(tk, "material", ctx + ".tank")
        if mname not in mats:
            # a bare KeyError with a traceback, on sizing, saving and opening the design (review round 50, K1)
            ex = ConfigError(f"{ctx}.tank.material is '{mname}', which is not in the tank-material library: pick one "
                             f"of {', '.join(mats)}, or add it to your library first (Library, in the top bar)",
                             field=f"{ctx}.tank.material")
            ex.options = [{"label": f"Use {m}", "path": f"{ctx}.tank.material", "value": m} for m in list(mats)[:6]]
            raise ex
        mat = mats[mname]
        tank = TankSpec(
            arrangement=_need(tk, "arrangement", ctx + ".tank"), order_bottom_to_top=_need(tk, "order_bottom_to_top", ctx + ".tank"),
            dome_AR=_need(tk, "dome_aspect_ratio", ctx + ".tank"),
            ullage_fraction=dict(fuel=_need(tk, "ullage_fuel", ctx + ".tank"), oxidizer=_need(tk, "ullage_oxidizer", ctx + ".tank")),
            mass_method=dict(fuel=_need(tk, "mass_method_fuel", ctx + ".tank"), oxidizer=_need(tk, "mass_method_oxidizer", ctx + ".tank")),
            pressure_Pa=dict(fuel=tk.get("pressure_fuel_Pa", 0.0), oxidizer=tk.get("pressure_oxidizer_Pa", 0.0)),
            wall_t_assumed_m=dict(fuel=_need(tk, "wall_thickness_assumed_m", ctx + ".tank"), oxidizer=_need(tk, "wall_thickness_assumed_m", ctx + ".tank")),
            mass_fraction=dict(fuel=tk.get("mass_fraction_fuel", 0.0), oxidizer=tk.get("mass_fraction_oxidizer", 0.0)),
            user_mass_kg=dict(fuel=tk.get("user_mass_fuel_kg", 0.0), oxidizer=tk.get("user_mass_oxidizer_kg", 0.0)),
            material=TankMaterial(mat["name"], mat["rho_kg_m3"], mat["alpha_per_K"], mat["sigma_allow_Pa"],
                                  mat["joint_efficiency"], mat["safety_factor"], mat["corrosion_allowance_m"],
                                  mat["t_min_m"], E_Pa=mat.get("E_Pa", 69.0e9),
                                  poisson=mat.get("poisson", 0.31),
                                  t_min_structural_m=mat.get("t_min_structural_m", 0.0005)),
            load_temperature_K=_need(tk, "load_temperature_K", ctx + ".tank"),
            insulated={role: (_need(tk, f"insulated_{role}", ctx + ".tank"),
                              _flag(tk, f"insulated_{role}", False, f"{ctx}.tank.insulated_{role}"))[1]
                       for role in ("fuel", "oxidizer")},
            diameter_m=tk.get("diameter_m"), construction=tk.get("construction"), each=tk.get("tanks_per_propellant"))
        e = _need(sd, "engine", ctx)
        eng = EngineSpec(
            name=_need(e, "name", ctx + ".engine"), n_engines=_engine_count(_need(e, "n_engines", ctx + ".engine"), ctx),
            thrust_vac_per_engine_N=e.get("thrust_vac_per_engine_N"), tw_ignition=e.get("thrust_to_weight_ignition"),
            isp_vac_s=_need(e, "isp_vac_s", ctx + ".engine"), isp_sl_s=e.get("isp_sl_s"),
            isp_mode=_need(e, "isp_effective_mode", ctx + ".engine"), isp_weight_sl=e.get("isp_sl_weight", 1.0 / 3.0),
            isp_user_s=e.get("isp_effective_user_s"), expansion_ratio=_need(e, "expansion_ratio", ctx + ".engine"),
            # Optional: real engine rows do not all publish a chamber pressure (RL10C-1 is one), and a design
            # that neither sizes the engine from the Edberg & Costa MER nor gimbals it by MER never needs the number.
            # The two places that DO need it say so by name rather than failing on a None here.
            chamber_pressure_Pa=e.get("chamber_pressure_Pa"), length_m=_need(e, "length_m", ctx + ".engine"),
            exit_diameter_m=_need(e, "exit_diameter_m", ctx + ".engine"), embed_fraction=_need(e, "embed_fraction", ctx + ".engine"),
            mass_method=_need(e, "mass_method", ctx + ".engine"), mass_user_kg=e.get("mass_user_per_engine_kg"),
            gimbal_method=_need(e, "gimbal_method", ctx + ".engine"), gimbal_user_kg=e.get("gimbal_user_per_engine_kg"),
            throttle_min=e.get("throttle_min_fraction", 1.0),
            geometry_method=e.get("geometry_method", "user"), cstar_mps=e.get("cstar_mps"),
            cycle=e.get("cycle"), db_entry=e.get("from_database"),
            use_upper_engine=_flag(e, "use_upper_stage_engine", False, ctx + ".engine.use_upper_stage_engine"),
            feed_system=str(e.get("feed_system") or "pump"))
        lay = _need(sd, "layout", ctx)
        stages.append(StageSpec(
            index=i + 1, name=_need(sd, "name", ctx), fuel=_need(sd, "fuel", ctx), oxidizer=_need(sd, "oxidizer", ctx),
            of_ratio=_need(sd, "mixture_ratio_OF", ctx), residual_fraction=_need(sd, "residual_fraction", ctx),
            loading_margin_fraction=_need(sd, "loading_margin_fraction", ctx), startup_time_s=_need(sd, "startup_time_s", ctx),
            diameter_m=_need(sd, "diameter_m", ctx), structure_mode=_need(sd, "structure_mode", ctx),
            structural_factor_s=sd.get("structural_factor_s"), tank=tank, engine=eng,
            aft_skirt_over_D=_need(lay, "aft_skirt_over_D", ctx + ".layout"), intertank_over_D=_need(lay, "intertank_over_D", ctx + ".layout"),
            fwd_skirt_over_D=_need(lay, "fwd_skirt_over_D", ctx + ".layout"),
            interstage_min_length_m=_need(lay, "interstage_min_length_m", ctx + ".layout"),
            interstage_clearance_m=_need(lay, "interstage_clearance_m", ctx + ".layout"),
            interstage_half_angle_deg=_need(lay, "interstage_half_angle_deg", ctx + ".layout"),
            feed_mass_per_engine_kg=_need(sd, "feed_system_mass_per_engine_kg", ctx),
            pressurant_fraction=_need(sd, "pressurant_mass_fraction_of_propellant", ctx),
            separation_hw_kg=_need(sd, "separation_hardware_mass_kg", ctx), other_mass_kg=_need(sd, "other_equipment_mass_kg", ctx),
            inert_margin_fraction=_need(sd, "inert_mass_margin_fraction", ctx), structure_mass_factor=_need(sd, "structure_mass_factor", ctx), max_length_m=sd.get("max_length_m"),
            avionics_kg_override=sd.get("avionics_mass_override_kg")))

    for i, sd in enumerate(design["stages"]):
        stages[i].frozen = _read_frozen(sd, f"stages[{i}]")
        from . import recovery as _rec
        try:
            stages[i].recovery = _rec.read(sd.get("recovery"), f"stages[{i}]")
        except _rec.RecoveryError as ex:
            err = ConfigError(str(ex), field=ex.field)
            err.options = ex.options
            raise err from ex
    vh = _need(design, "vehicle", "")
    cv = _need(assump, "convergence", "assumptions")
    spec = VehicleSpec(
        name=name, mission=mission, payload_mass_kg=_need(m, "payload_mass_kg", "mission"),
        paf_mass_override_kg=m.get("payload_adapter_mass_kg"), paf_length_over_D=_need(vh, "paf_length_over_D", "vehicle"),
        # an adapter mass in a file that names no method is the mass given, as it was read before "user" existed
        paf_method=vh.get("payload_adapter_method",
                          "user" if m.get("payload_adapter_mass_kg") is not None else "mer"),
        fairing=fairing, stages=stages, dv_mode=_need(vh, "dv_allocation_mode", "vehicle"),
        dv_fractions=vh.get("dv_fractions"), dv_fixed=vh.get("dv_fixed_mps"),
        optimise_dv=_flag(vh, "optimise_dv_split", False, "vehicle.optimise_dv_split"),
        optimise_objective=str(vh.get("optimise_objective") or "glom"),
        optimise_tw=_flag(vh, "optimise_thrust_to_weight", False, "vehicle.optimise_thrust_to_weight"),
        tw_liftoff_range=tuple(vh["tw_liftoff_range"]) if vh.get("tw_liftoff_range") else None,
        tw_upper_range=tuple(vh["tw_upper_range"]) if vh.get("tw_upper_range") else None,
        tw_bind=tuple(k for k in ("acceleration", "dynamic_pressure", "q_alpha", "structure")
                      if _flag(vh, f"tw_bind_{k}", True, f"vehicle.tw_bind_{k}", blank_ok=True)),
        earth_model=_need(assump, "earth_model", "assumptions"), mer=_mer_flags(_need(assump, "mer", "assumptions")),
        propellants=props, convergence=ConvergenceSettings(cv["tol"], _whole_or_as_is(cv["max_iter"]), cv["relax"]),
        constraints=design.get("constraints", {}), inputs_register=reg or [],
        mer_scatter=assump.get("mer_scatter", {}),
        solid_propellants=solid_props,
        boosters=_build_boosters(design["boosters"], _frozen_core_burn(design["boosters"], stages))
        if design.get("boosters") else None)
    spec.engine_db_notes = _engine_notes
    spec.propellant_combination_notes = _combo_notes
    spec.launch_site_note = _site_note
    # the shell check needs a material for the skirts and interstages of a vehicle with no liquid stage, whose
    # stages carry no tank material of their own; the library's generic aluminium, as a stated assumption
    _al = mats["Al-2219"] if "Al-2219" in mats else next(iter(mats.values()))   # a library key, not a design input
    spec.default_structure_material = TankMaterial(
        _al["name"], _al["rho_kg_m3"], _al["alpha_per_K"], _al["sigma_allow_Pa"], _al["joint_efficiency"],
        _al["safety_factor"], _al["corrosion_allowance_m"], _al["t_min_m"], E_Pa=_al.get("E_Pa", 69.0e9),
        poisson=_al.get("poisson", 0.31), t_min_structural_m=_al.get("t_min_structural_m", 0.0005))
    from .propellant_db import load as _load_combinations
    spec.propellant_combinations = _load_combinations(assump, reg)
    return spec


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _numbers(design: dict, own: list, overrides: dict, design_path) -> None:
    """Text where a number belongs is refused here, naming the input, instead of reaching the sizing as a string and
    failing there with a TypeError (review round 41, C2: "abc" for a tank diameter, sent to the API or written in the
    file). A number written as text ("5.4") is read as the number; one with a decimal comma ("5,4") is refused with the
    number offered, as the length limits already were. An input with units is a number; so is one the design file itself
    gives as a number. The length limits keep their own check (LENLIMIT), which also takes "empty for no limit"."""
    rows = {r["path"]: r for r in own if not re.search(r"(^|\.)max_[a-z_]*length_m$", r["path"])}

    def unit(units):
        return f", in {units}" if units not in ("-", "") else ""

    def comma(v, path):
        # '7,000' was offered "Set it to 7" (review round 65): a comma before groups of three digits reads first as the
        # thousands separator, and the decimal comma second
        out = []
        if re.fullmatch(r"\s*-?\d{1,3}(,\d{3})+(\.\d+)?\s*", v):
            n = float(v.replace(",", ""))
            out.append({"label": f"Set it to {n:,g}", "path": path, "value": n, "note": "the comma read as a thousands separator"})
        try:
            n = float(v.replace(",", ".")) if v.count(",") == 1 and "." not in v else None
        except ValueError:
            n = None
        if n is not None:
            out.append({"label": f"Set it to {n:g}", "path": path, "value": n, "note": "the decimal comma read as a point"})
        return out

    seen = set()
    for k, v in overrides.items():
        path = re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", str(k))
        seen.add(path)
        r = rows.get(path)
        if isinstance(v, bool) and r is not None and (_is_number(r["value"]) or str(r["units"]).strip() not in ("-", "")):
            # True read as 1 kg of payload (review round 65), and as an O/F of 1 or 100 % ullage on inputs with no units
            # or left blank in the file (review round 66, M3)
            u = str(r["units"]).strip()
            ex = ConfigError(f"{path} is {v}: it is a number" + (f", in {u}" if u not in ("-", "") else ""), field=path)
            ex.options = ([{"label": f"Put back the design's own value, {r['value']:g}", "path": path, "value": r["value"],
                            "note": "the value in the design file"}] if _is_number(r["value"]) else
                          [{"label": "Leave it blank", "path": path, "value": None, "note": "as the design file has it"}])
            raise ex
        if not isinstance(v, str) or r is None:
            continue
        units = str(r["units"]).strip()
        if units in ("-", "") and not _is_number(r["value"]):
            continue
        try:
            x = float(v)
            deep_set(design, path, int(x) if isinstance(r["value"], int) and not isinstance(r["value"], bool) and x.is_integer() else x)
        except ValueError:
            ex = ConfigError(f"{path} is '{v}': it is a number{unit(units)}", field=path)
            ex.options = comma(v, path) + ([{"label": f"Put back the design's own value, {r['value']:g}", "path": path,
                                             "value": r["value"], "note": "the value in the design file"}]
                                           if _is_number(r["value"]) else [])
            raise ex from None
    for r in own:
        v, units = r["value"], str(r["units"]).strip()
        if r["path"] in seen or r["path"] not in rows or not isinstance(v, str) or units in ("-", ""):
            continue
        try:
            deep_set(design, r["path"], float(v))
        except ValueError:
            raise ConfigError(f"{r['path']} is '{v}' in {Path(design_path).name}: it is a number{unit(units)}. Correct it "
                              "in the file, in any text editor", field=r["path"]) from None
    # NaN and infinity pass every comparison the checks make (NaN <= 0 is False), so a payload of NaN reached the optimiser,
    # which tried 201 splits and reported the vehicle as diverged without saying the input was not a number (review
    # round 57, M2). Refused here, naming the input, whether it came from the file or was typed.
    own_rows = {r["path"]: r for r in own}

    def leaves(node, path):
        if isinstance(node, dict):
            for k, x in node.items():
                yield from leaves(x, f"{path}.{k}" if path else str(k))
        elif isinstance(node, list):
            for i, x in enumerate(node):
                yield from leaves(x, f"{path}[{i}]")
        elif isinstance(node, float) and not math.isfinite(node):
            yield path, node

    for path, x in leaves(design, ""):
        base = re.sub(r"\[\d+\]$", "", path)         # an element of a list input, such as the delta-v split
        at = path if path in own_rows or path in seen else base
        r, typed = own_rows.get(at), (path in seen or base in seen)
        units = str(r["units"]).strip() if r else "-"
        own_v = r["value"] if r else None
        finite = (_is_number(own_v) and math.isfinite(float(own_v))) if not isinstance(own_v, list) else \
            all(_is_number(e) and math.isfinite(float(e)) for e in own_v)
        ex = ConfigError(f"{path} is {x}: it must be a finite number{unit(units)}" +
                         ("" if typed else f". Correct it in {Path(design_path).name}, in any text editor"), field=at)
        shown = ", ".join(f"{float(e):g}" for e in own_v) if isinstance(own_v, list) else (f"{float(own_v):g}" if finite else "")
        ex.options = ([{"label": f"Put back the design's own value, {shown}", "path": at, "value": own_v,
                        "note": "the value in the design file"}] if typed and r and finite else [])
        raise ex


#: a typed assumption whose name ends in one of these is a physical amount that cannot be below zero when its shipped value
#: is above it: avionics of -50 kg and a payload-adapter threshold of -1 kg were taken without a word (review round 58, A2)
_NONNEGATIVE_SUFFIXES = ("_kg", "_m", "_kg_m3", "_s", "_N", "_pa", "_m2", "_m3", "_fraction", "_share")
#: assumption blocks whose entries the validation checks itself (LIBVAL), offering the shipped value
_LIBRARY_ENTRY_BLOCKS = ("propellants", "propellant_combinations", "solid_propellants", "tank_materials")


def _flag(block: dict, key: str, default: bool, path: str, blank_ok: bool = False) -> bool:
    """An on/off input as a bool, refusing anything else by name: bool('maybe') read optimise_dv_split: 'maybe' as on
    (review round 62). 'true' and 'false' typed as text are read as the words say."""
    if key not in block or (blank_ok and block[key] is None):
        return default
    v = block[key]
    if isinstance(v, bool):
        return v
    if type(v) is int and v in (0, 1):
        return bool(v)
    if isinstance(v, str) and v.strip().lower() in ("true", "false"):
        return v.strip().lower() == "true"
    # a blank typed over the design's own true was read as the default, off, with no word (review round 63, L2):
    # left out of the file, the switch takes its default; written in and blank, it is asked for
    said = "blank" if v is None or (isinstance(v, str) and not v.strip()) else f"'{v}'"
    ex = ConfigError(f"{path} is {said}: it is on or off (true or false)", field=path)
    ex.options = [{"label": "Turn it off", "path": path, "value": False, "note": "false"},
                  {"label": "Turn it on", "path": path, "value": True, "note": "true"}]
    if isinstance(default, bool):
        ex.options.sort(key=lambda o: o["value"] is not default)
    raise ex


def _engine_count(n, ctx):
    """A stage's engine count as a whole number: int() cut 9.5 to 9 and read True as 1 (review round 65). Below one is left to
    the validation's NENG, which says so with its own fix."""
    if not isinstance(n, bool) and _is_number(n) and math.isfinite(n) and float(n).is_integer():
        return int(n)
    path = f"{ctx}.engine.n_engines"
    ex = ConfigError(f"{path} is {n!r}: a stage has a whole number of engines, at least 1", field=path)
    near = max(1, round(float(n))) if not isinstance(n, bool) and _is_number(n) and math.isfinite(n) else 1
    ex.options = [{"label": f"{near} engine{'s' if near != 1 else ''}", "path": path, "value": near}]
    raise ex


def _whole_count(n, path, noun, least=1):
    """A count read as a whole number: int() cut a booster count of 2.5 to 2 and a ground-lit count of 1.5 to 1 with no
    word (review round 68, M2), as it had an engine count (round 65). Range checks are left to the validation."""
    if not isinstance(n, bool) and _is_number(n) and math.isfinite(n) and float(n).is_integer():
        return int(n)
    ex = ConfigError(f"{path} is {n!r}: it is a whole number of {noun}s", field=path)
    if not isinstance(n, bool) and _is_number(n) and math.isfinite(n):
        opts = sorted({max(least, math.floor(n)), max(least, math.ceil(n))})
        ex.options = [{"label": f"{k} {noun}{'s' if k != 1 else ''}", "path": path, "value": k} for k in opts]
    raise ex


def _mer_flags(mer):
    """The mass relations' one on/off setting read as on or off: geometry read mer.nested_stacking with bool(), so 'false'
    typed as text nested Falcon 9's stages (review round 65, M2)."""
    if isinstance(mer, dict) and "nested_stacking" in mer:
        mer["nested_stacking"] = _flag(mer, "nested_stacking", True, "assumptions.mer.nested_stacking")
    return mer


def _whole_or_as_is(v):
    """A whole number as an int; anything else as it is, for the validation to refuse: int() cut an iteration limit of
    2.5 to 2 where the check says it is a whole number (review round 60)."""
    return int(v) if _is_number(v) and math.isfinite(v) and float(v).is_integer() else v


def _assumption_numbers(assump: dict, rows: list, overrides: dict) -> None:
    """The check _numbers makes on the design's own values, made on the TYPED assumption and library values: a string
    such as '350' sent for assumptions.mer.avionics_large_kg reached the sizing and came back as a TypeError with a
    traceback, and NaN was accepted (review round 58, A1). A number typed as text is read as the number."""
    from . import user_library as _ul
    by_path = {r["path"]: r for r in rows}
    for k, v in overrides.items():
        if k.startswith("assumptions."):
            path = k[len("assumptions."):]
        elif re.split(r"[.\[]", k, maxsplit=1)[0] in _ul.ASSUMPTION_BLOCKS:
            path = k
        else:
            continue
        path = re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", path)
        if path.split(".", 1)[0] in _LIBRARY_ENTRY_BLOCKS:
            continue                  # library entries are checked by the validation's LIBVAL, with their own fixes
        r = by_path.get(path)
        if r is None or not _is_number(r["value"]):
            continue
        shipped, units = r["value"], str(r["units"]).strip()
        back = [{"label": f"Put back the shipped value, {shipped:g}" + (f" {units}" if units not in ("-", "") else ""),
                 "path": k, "value": shipped, "note": "the value in the assumptions"}]
        x = v
        if isinstance(v, str):
            try:
                x = float(v.strip())
            except ValueError:
                ex = ConfigError(f"{k} is '{v}': it is a number" + (f", in {units}" if units not in ("-", "") else ""), field=k)
                ex.options = back
                raise ex from None
        elif not _is_number(v):
            ex = ConfigError(f"{k} is {v!r}: it is a number", field=k)
            ex.options = back
            raise ex
        if not math.isfinite(x):
            ex = ConfigError(f"{k} is {x}: it must be a finite number", field=k)
            ex.options = back
            raise ex
        if path.endswith("_share") and not 0 <= x <= 1 and 0 <= shipped <= 1:
            # a share above 1 left the other stages negative avionics: 1.7 gave -245 kg (review round 59, L3)
            ex = ConfigError(f"{k} is {x:g}: a share is from 0 to 1", field=k)
            ex.options = back
            raise ex
        if x < 0 <= shipped and path.endswith(_NONNEGATIVE_SUFFIXES):
            ex = ConfigError(f"{k} is {x:g}: it cannot be below zero" + (f" (it is in {units})" if units not in ("-", "") else ""),
                             field=k)
            ex.options = back + [{"label": "Set it to 0", "path": k, "value": 0.0, "note": "the lowest legal value"}]
            raise ex
        if x is not v:
            deep_set(assump, path, int(x) if isinstance(shipped, int) and x.is_integer() else x)


def load_design(design_path, assumptions_path, overrides: dict | None = None) -> VehicleSpec:
    """Load, optionally override (dotted paths on the *unwrapped* design dict), and build a VehicleSpec."""
    from . import user_library as _ul
    reg = []
    design, meta, reg = load_yaml_annotated(design_path, reg)
    own = list(reg)                     # the design file's own leaves, before the assumptions are added
    assump, _, reg = load_yaml_annotated(assumptions_path, reg,
                                         extra=_ul.extra_entries((meta or {}).get("_library")))
    if overrides:
        for k, v in overrides.items():
            # The GUI writes a library value under its own path (propellants.LOX.density_kg_m3), with no
            # "assumptions." prefix. Sent to the design dict, it failed with a KeyError, so no library value
            # could be changed from the GUI at all. A path whose first segment is an assumptions block goes there.
            if k.startswith("assumptions."):
                deep_set(assump, k[len("assumptions."):], v)
            elif re.split(r"[.\[]", k, maxsplit=1)[0] in _ul.ASSUMPTION_BLOCKS:
                deep_set(assump, k, v)
            else:
                deep_set(design, k, v)
    _numbers(design, own, overrides or {}, design_path)
    _assumption_numbers(assump, reg[len(own):], overrides or {})
    # real engines and motors, if the design names any: fills only what the design left out, and records every
    # filled value in the input register with the database row's own source (see engine_db)
    # the engine database and the propellant-combination library are resolved inside build_spec
    spec = build_spec(design, assump, reg, name=meta.get("name", Path(design_path).stem))
    spec.design_dir = os.path.dirname(os.path.abspath(design_path))     # where a design's own files are looked for
    return spec
