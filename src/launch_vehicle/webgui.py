"""Local web GUI for the sizing tool - stdlib only, no CDN, no framework, works offline.

Why a GUI at all: a design has a few hundred inputs, each with units, a description, a source and a provenance
class, and the interesting work is changing a handful of them and seeing what moves. On the command line that is a
YAML edit and a re-run; here it is a click, and the baseline stays on screen next to the new result.

What it is NOT: a second calculation engine. Every number the browser shows came out of the same Python model the
CLI runs, serialised to JSON. The YAML files remain the source of truth - the GUI sends *overrides* on top of a
file and tells you exactly which ones are active, and 'Save as YAML' writes them back out so a run is reproducible
from the command line.

Run it with:   python tools/gui.py            (then open the printed http://127.0.0.1:8000)
"""
from __future__ import annotations
import base64
import io
import json
import math
import os
import re
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from .geometry import bay_view
from .config_io import load_design, load_yaml_annotated, ConfigError
from .convergence import size_vehicle, SizingError
from .validation import InputError
from .orbit import OrbitError
from .launch_sites import LaunchSiteError
from . import __version__

from .paths import ROOT                                   # noqa: E402
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gui_static")
DEFAULT_ASSUMPTIONS = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
#: where a design can be loaded from. "designs" is where the GUI SAVES, and is listed first so a person's own
#: work is at the top of the list rather than below two dozen shipped files.
SEARCH_DIRS = ("designs", "config", "examples", "validation", "validation/estimates")
SAVE_DIR = os.path.join(ROOT, "designs")
#: YAML files that live in the searched directories but are LIBRARIES, not designs. They would otherwise be
#: offered in the Open dialog and fail to load as a vehicle. One line per new library file.
NOT_DESIGNS = ("engineering_assumptions", "engine_database", "launch_sites", "my_library")
#: validation/ files with this prefix are illustrative propellant comparisons, listed with the examples
COMBO_PREFIX = "combo_"
GROUP_LABELS = {"designs": "My designs", "config": "Starting points", "examples": "Examples",
                "validation": "Check cases (real vehicles)",
                # the same cases with MERLIN's own engine-mass and casing estimates in place of the real engines'
                # published masses, so the estimates are tested too (owner, 2026-12-29)
                "validation/estimates": "Check cases: MERLIN engine and motor estimates"}
#: folders under designs/ that hold something other than a group of your designs: they are never offered as groups
NOT_GROUPS = ("comparisons", "families")
#: a group's name, as a folder under designs/: letters, digits, spaces, dot, dash and underscore
#: a group is a folder: letters of any alphabet are as good as A-Z there ('Gruppe Ü 火箭' was refused while the message said
#: "use letters"; review round 44, U1)
_GROUP_OK = re.compile(r"[\w .\-]+")
#: names a group may not take: the folders the open list already shows under their own headings, which would then
#: appear twice ("Examples" and "My designs: examples", review/REVIEW_34.md G4)
RESERVED_GROUPS = NOT_GROUPS + ("examples", "validation", "config", "designs", "drafts")
#: names Windows keeps for devices, with or without an extension: a folder "nul" is never made and a save into it
#: failed with a trace (review/REVIEW_34.md G2)
_WINDOWS_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def user_groups() -> list:
    """Your own groups of designs: the folders under designs/ (asked for 2026-12-28). Empty ones too, so a group
    made before anything is saved in it can be picked. Hidden folders (the drafts) and NOT_GROUPS are left out."""
    try:
        names = os.listdir(SAVE_DIR)
    except OSError:
        return []
    return sorted((n for n in names if os.path.isdir(os.path.join(SAVE_DIR, n)) and not n.startswith(".")
                   and n.lower() not in NOT_GROUPS), key=str.lower)


def group_suggestion(name) -> str:
    """A name close to `name` that group_dir takes: the one-click way out of a refusal. "" when there is none."""
    g = re.sub(r"[^\w .\-]+", "_", str(name if name is not None else "")).strip().strip(".").strip()[:50]
    # "nul.tar.gz designs" is still "nul" to Windows, and ".." leaves nothing: neither had a way out (REVIEW_35.md G7)
    flat = re.sub(r"\s*\.\s*", "_", g)
    # numbered forms of the close name before an unrelated one: "drafts" gave "new group 2" once "drafts designs" was
    # there, and after "new group 9" nothing (review/REVIEW_36.md G9)
    def state(c):                                        # "new", "there" (a group already), or "bad" (refused)
        try:
            group_dir(c)
            return "there"
        except ConfigError as ex:
            return "new" if "there is no group" in str(ex) else "bad"
    bases = list(dict.fromkeys(x for x in (g, flat, f"{g} designs", f"{flat} designs") if x))
    for c in bases:
        if state(c) == "new":
            return c
    first = next((b for b in bases if state(b) == "there"), None)
    for b in ([first] if first else []) + ["new group"]:
        for c in [b] + [f"{b} {i}" for i in range(2, 100)]:
            if state(c) == "new":
                return c
    return ""


def group_dir(name, create=False) -> str:
    """The folder of group `name` under designs/, refusing a name that is not a plain folder name. `create` makes it."""
    if name is not None and not isinstance(name, str):
        # 123 or true made groups "123" and "True" (review/REVIEW_34.md G5)
        raise ConfigError("a group name is text: put it in quotes")
    g = (name or "").strip()
    if not g:
        return SAVE_DIR
    taken = g.lower() in RESERVED_GROUPS
    device = g.split(".")[0].strip().lower() in _WINDOWS_DEVICES
    if (not _GROUP_OK.fullmatch(g) or g.startswith(".") or g.endswith(".") or taken or device or len(g) > 60):
        # a trailing dot is dropped by Windows: "comparisons." made designs/comparisons, which is never listed (G1)
        raise ConfigError(f"'{g}' cannot be a group name: use letters, digits, spaces, dots, dashes and underscores, "
                          f"up to 60, not starting or ending with a dot"
                          + (f", and not '{g}', which MERLIN already uses for something else" if taken else "")
                          + (f", and not '{g.split('.')[0]}', which Windows keeps for a device" if device else ""))
    # the folder as it is spelt on disk: Windows does not tell "Mission A" from "mission a" (G3)
    try:
        g = next((n for n in os.listdir(SAVE_DIR) if n.lower() == g.lower()), g)
    except OSError:
        pass
    d = os.path.join(SAVE_DIR, g)
    if os.path.exists(d) and not os.path.isdir(d):
        # a file of that name (my_library.yaml): makedirs raised FileExistsError, a trace (review/REVIEW_35.md G6)
        raise ConfigError(f"'{g}' cannot be a group name: designs/ already has a file called that")
    if create:
        os.makedirs(d, exist_ok=True)
    elif not os.path.isdir(d):
        raise ConfigError(f"there is no group '{g}'")
    return d

#: The analyses, grouped so the dialog reads as three short lists instead of eleven loose checkboxes.
STUDY_GROUPS = {
    "trajectory": "How it flies", "ascent_optimum": "How it flies", "stability": "How it flies",
    "loads": "What the flight does to it", "structure": "What the flight does to it",
    "payload_env": "What the flight does to it",
    "performance": "What it is worth", "staging": "What it is worth", "cost": "What it is worth",
    "uncertainty": "What it is worth", "ballistics": "What it is worth",
}
STUDY_GROUP_ORDER = ["How it flies", "What the flight does to it", "What it is worth"]


def _combination_map():
    """The propellant-combination lookup the page uses to follow a pick through to fuel and oxidiser."""
    try:
        import yaml
        from .config_io import _Loader
        from . import gui_meta
        from .config_io import assumptions_doc
        # with your own combinations, so picking one carries its fuel, oxidiser and mixture ratio too
        return gui_meta.combination_map(assumptions_doc(DEFAULT_ASSUMPTIONS))
    except Exception:                                        # noqa: BLE001
        return {}


def _engine_map():
    """What picking each real engine or motor writes into the design, for the page to apply at the dropdown."""
    try:
        from . import gui_meta
        return gui_meta.engine_map()
    except Exception:                                        # noqa: BLE001
        return {}


def _infer_field(code, message):
    from .validation import infer_field
    return infer_field(code, message)


def _launch_site_map():
    """The launch-site lookup the page uses to follow a pick through to latitude and the inclination floor."""
    try:
        from . import gui_meta
        return gui_meta.launch_site_map()
    except Exception:                                        # noqa: BLE001
        return {}


#: CAD formats that need no third-party library, so they are always on offer. The exact-solid
#: formats come from cad_kernel.KERNEL_FORMATS and appear only when that kernel is installed.
CAD_FORMATS = {
    "dxf": "Inboard profile, layered, 2-D",
    "stl": "Faceted mesh, no units in the file",
    "obj": "Faceted mesh with part names",
    "3mf": "Faceted mesh with units and part names",
}

#: the optional analyses, in the order they are offered. `needs` names a study that must run first.
# The key on the left is the browser's vocabulary and also the key the RESULT comes back under, which is not
# always the key the engine takes to ask for the work - see ENGINE_STUDY_KEY below.
STUDIES = [
    ("trajectory", "Ascent trajectory", None),
    ("loads", "Ground and flight loads", "trajectory"),
    ("structure", "Shell stress and buckling", "loads"),
    # stability is computed from a converged trajectory rather than on its own, so asking for it alone used to
    # run nothing at all and show no tab: the dependency is declared here so ticking it brings the trajectory
    ("stability", "Aerodynamics, stability and control", "trajectory"),
    ("payload_env", "Payload environment", "trajectory"),
    ("ascent_optimum", "Pitch-programme optimisation", None),
    ("ballistics", "Solid motor internal ballistics", None),
    ("performance", "Payload capability curves", None),
    ("cost", "Cost", None),
    ("uncertainty", "Uncertainty (Monte Carlo)", None),
    ("staging", "Staging optimum", None),
]


# The engine's own name for a study, where it differs from the key the result arrives under. The ascent
# optimisation is asked for as "optimise_ascent" and comes back as "ascent_optimum"; sending the result key
# to main._studies matched nothing, so the checkbox ran silently and produced no tab.
ENGINE_STUDY_KEY = {"ascent_optimum": "optimise_ascent"}


def _unlink(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _blank_required(overrides) -> list:
    """The paths the user has left empty, in the order the form shows them."""
    return [k for k, v in (overrides or {}).items() if v is None]


def _pretty(path: str) -> str:
    """A dotted input path as something to say in a sentence."""
    return "'" + str(path).replace("_", " ").replace(".", " > ") + "'"


def _json_safe(obj):
    """Replace NaN and +/-Infinity with null, recursively, so the browser can parse what we send.

    Python's json.dumps writes bare `NaN` and `Infinity`, which are NOT JSON: JSON.parse rejects the whole
    document. One such value therefore does not spoil one field, it loses the entire response - which is how
    eight of the shipped designs (Saturn V, Falcon 9, Titan II, Vega C among them) came to fail in the GUI
    with "is not valid JSON" while sizing perfectly well from Python.

    The values themselves are legitimate results, not mistakes. `control.trim_deflection_deg` returns NaN when
    a stage has no gimbal authority about the arm in question, and infinity when no deflection balances the
    aerodynamic moment. Both mean "there is no number here", which in JSON is null; the summary carries a note
    saying which of the two it was, since null alone cannot tell them apart.
    """
    if isinstance(obj, float):
        return None if (obj != obj or obj in (float("inf"), float("-inf"))) else obj
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    return obj


def _expand_studies(want) -> set:
    """Add whatever a requested study depends on, so a person can tick 'structure' and get what it needs."""
    want = set(want or ())
    for _ in range(4):
        for key, _label, needs in STUDIES:
            if key in want and needs:
                want.add(needs)
    return want


def _engine_studies(want) -> set:
    """Translate the browser's study keys into the names main._studies gates on."""
    return {ENGINE_STUDY_KEY.get(k, k) for k in want}
_LOCK = threading.Lock()                      # one sizing run at a time; the model is not re-entrant-safe
_STATE = {}                                   # run token -> {"res":..., "figs":{...}, "design":..., "assump":...}


# --------------------------------------------------------------------------- helpers
def _safe_design_path(path):
    """Resolve a design path, refusing anything outside the project tree (this server binds to localhost, but a
    path check costs nothing and keeps a stray '../../etc/passwd' from being read)."""
    p = os.path.abspath(os.path.join(ROOT, path)) if not os.path.isabs(path) else os.path.abspath(path)
    if not p.startswith(ROOT + os.sep) or not p.endswith((".yaml", ".yml")):
        raise ConfigError(f"refusing to read '{path}': design files must be .yaml inside the project directory")
    if not os.path.exists(p):
        raise ConfigError(f"no such design file: {path}")
    return p


def list_designs():
    """Every design the GUI can open, grouped so the check cases are findable as check cases."""
    out = []
    dirs = []
    for d in SEARCH_DIRS:
        dirs.append(d)
        if d == "designs":                       # your groups right after your ungrouped designs
            dirs += [f"designs/{g}" for g in user_groups()]
    for d in dirs:
        full = os.path.join(ROOT, d)
        if not os.path.isdir(full):
            continue
        for f in sorted(os.listdir(full)):
            if not f.endswith((".yaml", ".yml")) or f.startswith(NOT_DESIGNS):
                continue
            rel = os.path.join(d, f).replace(os.sep, "/")
            name, desc = os.path.splitext(f)[0], ""
            # A file is a DESIGN only if it describes a mission. Trade-study declarations and other library
            # files live in the same directories and used to be offered here, then failed on Open with a
            # message about undocumented bare values, which says nothing about why the file was listed at
            # all. This reads the RAW document, because a file that is not a design is also under no
            # obligation to carry the annotation every design input needs - testing it with the annotated
            # reader would throw, and the file would stay in the list.
            try:
                # parsed once and kept while the file is unchanged (config_io._parsed), so opening the list again
                # costs nothing; it used to parse every file twice on every listing, 7-8 s for the shipped set
                from .config_io import _parsed
                probe = _parsed(os.path.join(full, f))
                if not isinstance(probe, dict) or "mission" not in probe:
                    continue
            except Exception:                                    # noqa: BLE001
                continue                                         # unreadable: not something to offer either
            meta = probe.get("meta") if isinstance(probe.get("meta"), dict) else {}
            name = meta.get("name") or name
            desc = meta.get("description") or ""
            # the combo_* cases sit in validation/ because the validation run scores them as a trend, but they are
            # one illustrative vehicle per propellant pair, not real vehicles: list them with the examples
            grp = "examples" if d == "validation" and f.startswith(COMBO_PREFIX) else d
            label = GROUP_LABELS.get(grp) or (f"My designs: {grp[len('designs/'):]}" if grp.startswith("designs/") else grp)
            out.append({"path": rel, "group": grp, "group_label": label,
                        "name": name, "description": desc, "file": f})
    return out


#: the boosters' recovery inputs say "booster" where the stage's say "stage"
BOOSTER_RECOVERY_D = {
    "mode": "What happens to each booster after it is dropped: expendable (thrown away), ship (lands on a ship downrange) or rtls "
            "(flies back and lands at the launch site, as Falcon Heavy's side boosters do). A booster that comes back keeps the "
            "propellant to land with, unburned, on top of its load, and carries legs and fins: the boosters grow, their burn does "
            "not change, and with your payload held the whole vehicle grows",
    "propellant_method": "Where each booster's descent propellant comes from: simulated (the ascent is flown, and the booster "
                         "flown down from where it is dropped), fraction (a share of its ascent propellant) or user (a load you give)",
    "propellant_fraction": "Descent propellant as a share of one booster's ascent propellant. 0.085 is advised for a landing "
                           "downrange (Goldyn et al., 2025); flying back needs more",
    "propellant_kg": "Descent propellant one booster keeps",
    "q_limit_Pa": "Highest dynamic pressure a booster may meet on its way down. A lower limit needs a longer entry burn",
    "legs_fraction": "Landing legs as a share of the rest of one booster's dry mass (0.09, Goldyn et al., 2025)",
    "grid_fins": "Grid fins on each booster; each is sized from the booster diameter",
    "other_hardware_kg": "Anything else recovery adds to one booster: cold-gas thrusters, heat shielding, strengthening",
    "entry_engines": "Engines lit on each booster for the boostback and entry burns. Blank: a third of them (Engines per booster)",
    "landing_engines": "Engines lit on each booster for the landing burn. Blank: the fewest that can stop it",
}


def _group_of(path):
    if path.startswith("mission."):
        return "Mission"
    if path.startswith(("vehicle.", "fairing.")):
        return "Vehicle, payload, fairing"
    if path.startswith("boosters."):
        return "Boosters"
    if path.startswith("stages."):
        try:
            return f"Stage {int(path.split('.')[1]) + 1}"
        except (IndexError, ValueError):
            return "Stages"
    if path.startswith("constraints."):
        return "Constraints"
    return "Assumptions and MER coefficients"


def _fin(x):
    """A number the page can draw, or None (JSON has no infinity: a controllability with no moment to fight is None)."""
    return x if isinstance(x, (int, float)) and math.isfinite(x) else None


def _stability_summary(cp, ctl, tr):
    """Everything the Stability tab draws: the centre of pressure and centre of mass along the atmospheric ascent, the
    static margin between them, and, where the control assessment ran, its four checks, its time histories and the
    deflection budget. Until 2026-12-22 the tab had only the picture, and the checks were in the report alone."""
    rows = cp["rows"]
    pts = {round(p.t_s, 3): p for p in (getattr(ctl, "points", None) or [])}
    series = []
    for r in rows:
        p = pts.get(round(r["t_s"], 3))
        series.append(dict(t_s=r["t_s"], mach=r["mach"], q_kPa=r["q_Pa"] / 1e3, station_cp_m=r["station_cp_m"],
                           station_cm_m=r["station_cm_m"], margin_cal=r["static_margin_cal"], cma=r["cma_per_rad"],
                           cna=r["cna_per_rad"], stable=bool(r["stable"]), cp_ok=bool(r["cp_is_meaningful"]),
                           controllability=_fin(p.controllability) if p else None,
                           t_double_s=_fin(p.t_double_s) if p else None, trim_deg=_fin(p.trim_deg) if p else None))
    mq_mach = getattr(tr, "max_q_mach", None) if tr is not None else None
    at_q = min(rows, key=lambda r: abs(r["mach"] - mq_mach)) if mq_mach else max(rows, key=lambda r: r["q_Pa"])
    out = dict(series=series, diameter_m=cp["diameter_m"], sref_m2=cp["sref_m2"],
               max_q=dict(t_s=at_q["t_s"], mach=at_q["mach"], margin_cal=at_q["static_margin_cal"],
                          cna=at_q["cna_per_rad"], cma=at_q["cma_per_rad"], stable=bool(at_q["stable"]),
                          station_cp_m=at_q["station_cp_m"], station_cm_m=at_q["station_cm_m"]),
               margin_min=min(r["static_margin_cal"] for r in rows), margin_max=max(r["static_margin_cal"] for r in rows),
               stable_share=sum(1 for r in rows if r["stable"]) / len(rows), notes=list(cp.get("notes") or []))
    if ctl is not None and getattr(ctl, "points", None):
        from . import control as _c
        out.update(checks=[dict(c) for c in ctl.checks], delta_max_deg=ctl.delta_max_deg,
                   gimballed_fraction=ctl.gimballed_fraction,
                   # finite or None: a trim the engines cannot reach is infinite (Delta II 7920 in the review)
                   budget=dict(terms={k: _fin(v) for k, v in (ctl.budget.get("terms") or {}).items()},
                               rss_deg=_fin(ctl.budget.get("rss_deg")),
                               worst_case_total_deg=_fin(ctl.budget.get("worst_case_total_deg"))),
                   limits=dict(controllability=_c.MIN_CONTROLLABILITY_RATIO, t_double_s=_c.MIN_TIME_TO_DOUBLE_S,
                               trim_deg=_c.MAX_STEADY_GIMBAL_DEG),
                   notes=out["notes"] + list(ctl.notes or []))
    return out


def design_inputs(design_path, assump_path, describe: bool = False):
    """The annotated input register of a design.

    With describe=True each row also carries the things a person needs to answer it rather than decode it: a
    human label, the list of valid choices where the field has one, and the section and topic it belongs in.
    """
    # A design whose tank material is not in the library still opens, so it can be fixed where it is shown: the
    # spec is built with a library material standing in, the field shows the file's own name, and the preview and
    # the Size button refuse it with their one-click fixes (review round 50, K1: the file could not be opened)
    stand_in, unknown = {}, {}
    for _ in range(12):
        try:
            spec = load_design(design_path, assump_path, dict(stand_in))
            break
        except ConfigError as ex:
            fld, opts = getattr(ex, "field", None), getattr(ex, "options", None)
            if not (fld and opts and fld.endswith(".tank.material") and fld not in stand_in):
                raise
            unknown[fld] = str(ex).split("'")[1]
            stand_in[fld] = opts[0]["value"]
    else:
        raise ConfigError("the design names too many tank materials that are not in the library")
    items = []
    for r in spec.inputs_register:
        v = r["value"]
        # the engine database registers what it fills as stages.N.…; every other row, and the page, spell it stages[N].…,
        # so a database engine's cycle came out as two rows, one empty (review/REVIEW_9.md B6)
        path = _re.sub(r"^stages\.(\d+)\.", r"stages[\1].", r["path"])
        items.append({"path": path, "value": v, "units": r["units"], "description": r["description"],
                      "source": r["source"], "provenance": r["provenance"], "group": _group_of(r["path"]),
                      "type": ("list" if isinstance(v, list) else
                               "bool" if isinstance(v, bool) else
                               "number" if isinstance(v, (int, float)) else
                               "null" if v is None else "text"),
                      # Is this the user's to supply? `provenance: user` says the number is a requirement
                      # rather than the method's, and a requirement that the FILE itself leaves null is
                      # optional by construction - every one of those says "null = ..." in its description
                      # (no apogee for a circular orbit, no adapter mass means use the MER). So a required
                      # field is a user field the file fills in, and that is the set a new design asks for
                      # and the set the page can then chase. Nothing new to annotate, and it cannot go stale.
                      "required": r["provenance"] == "user" and v is not None})
        if path in unknown:
            items[-1]["value"] = unknown[path]
    # Every stage gets a type row even when its file does not spell one out, because `stage_type` defaults to
    # liquid in config_io and that default IS an effective input - and because without the row there is no
    # control to switch the stage with. It is inserted next to the stage's other top-level values so it reads
    # where the user expects it, and tagged `assumed` since the file did not say.
    declared = {it["path"] for it in items}
    for s in spec.stages:
        # Stage.index is 1-based (it is what the reports call "Stage 1"); register paths are 0-based.
        ix = s.index - 1
        path = f"stages[{ix}].stage_type"
        if path in declared:
            continue
        row = {"path": path, "value": s.stage_type, "units": "-", "description": "liquid | solid",
               "source": "Not stated in the design file; liquid is the default",
               "provenance": "assumed", "group": _group_of(path), "type": "text", "required": False}
        at = max((i for i, it in enumerate(items) if it["path"].startswith(f"stages[{ix}].")), default=-1)
        items.insert(at + 1, row) if at >= 0 else items.append(row)
    # A real engine (or motor) from the database: offered on every stage, also where the design file predates the field
    # (four shipped examples did, so there was no way to pick one on them; review of 2026-12-23). First in its block.
    declared = {it["path"] for it in items}
    for s in spec.stages:
        ix = s.index - 1
        blk = "motor" if s.stage_type == "solid" else "engine"
        path = f"stages[{ix}].{blk}.from_database"
        if path in declared:
            continue
        meta = _creatable_meta([blk, "from_database"])
        row = {"path": path, "value": None, "units": "-", "description": meta["d"],
               "source": "Not stated in the design file: no database engine", "provenance": "assumed",
               "group": _group_of(path), "type": "null", "required": False}
        at = next((i for i, it in enumerate(items) if it["path"].startswith(f"stages[{ix}].{blk}.")), None)
        if at is None:
            at = max((i + 1 for i, it in enumerate(items) if it["path"].startswith(f"stages[{ix}].")), default=len(items))
        items.insert(at, row)
    # A named liquid combination fills fuel, oxidiser and O/F. A solid stage has none of them, and the loader refuses
    # a combination on one (stage_type.LIQUID_KEYS), so a solid stage is not offered the field at all.
    solid = {f"stages[{s.index - 1}].propellant_combination" for s in spec.stages if s.stage_type == "solid"}
    items = [it for it in items if it["path"] not in solid]
    # The characteristic velocity is read only when the engine is sized from the Edberg & Costa relations, and no
    # shipped design states it. Without a row for it, choosing that method produced an error naming an input
    # the page had no field for.
    declared = {it["path"] for it in items}
    # The way to orbit of the simulated ascent: newer than most design files, so it gets a row whether or not the
    # file has one, next to the other trajectory settings.
    for key, val, units in (("parking_altitude_m", None, "m"), ("ascent_profile", "auto", "-")):
        path = f"mission.{key}"
        if path in declared:
            continue
        meta = _creatable_meta(["mission", key])
        row = {"path": path, "value": val, "units": units, "description": meta["d"],
               "source": "Not stated in the design file; " + ("automatic" if val else "185 km") + " is the default",
               "provenance": "assumed", "group": _group_of(path), "type": "text" if val else "null", "required": False}
        at = max((i for i, it in enumerate(items) if it["path"] in ("mission.vertical_rise_s", "mission.atmosphere_model")),
                 default=max((i for i, it in enumerate(items) if it["path"].startswith("mission.")), default=-1))
        items.insert(at + 1, row) if at >= 0 else items.append(row)
    # Thrust-to-weight optimisation is newer than the design files, so its settings get rows whether or not the
    # file states them, right after the split optimiser they extend.
    declared = {it["path"] for it in items}
    tw_rows = (("optimise_thrust_to_weight", False, "bool"), ("tw_liftoff_range", [1.2, 2.5], "list"),
               ("tw_upper_range", [0.5, 1.5], "list"), ("tw_bind_acceleration", True, "bool"),
               ("tw_bind_dynamic_pressure", True, "bool"), ("tw_bind_q_alpha", True, "bool"),
               ("tw_bind_structure", True, "bool"))
    for key, val, typ in reversed(tw_rows):
        path = f"vehicle.{key}"
        if path in declared:
            continue
        meta = _creatable_meta(["vehicle", key])
        row = {"path": path, "value": val, "units": "-", "description": meta["d"],
               "source": "Not stated in the design file; " + ("off" if val is False else "on" if val is True
                                                              else str(val)) + " is the default",
               "provenance": "assumed", "group": _group_of(path), "type": typ, "required": False}
        at = max((i for i, it in enumerate(items) if it["path"] in ("vehicle.optimise_objective", "vehicle.optimise_dv_split")),
                 default=max((i for i, it in enumerate(items) if it["path"].startswith("vehicle.")), default=-1))
        items.insert(at + 1, row) if at >= 0 else items.append(row)
    # The core throttle-down alongside strap-ons is newer than the design files: rows for it under the booster burn time,
    # on a vehicle with boosters on a liquid core (added 2026-12-16)
    b = getattr(spec, "boosters", None)
    # Setting the boosters by their vacuum thrust instead of their burn time is newer than the design files (added
    # 2026-12-22): rows for it beside the burn time on every design with boosters. The thrust starts at what the
    # boosters now have, so switching to it leaves the vehicle as it was.
    if b is not None and getattr(b, "n_total", 0) and "boosters.burn_time_s" in declared:
        from .units import G0 as _G0
        now = b.prop_mass_each_kg * _G0 * b.isp_vac_s / b.burn_time_s if b.burn_time_s else None
        at = next(i for i, it in enumerate(items) if it["path"] == "boosters.burn_time_s")
        for key, val, units, typ in reversed((("thrust_mode", "burn_time", "-", "text"),
                                              ("thrust_vac_each_N", round(now, -2) if now else None, "N", "number"))):
            path = f"boosters.{key}"
            if path in declared:
                continue
            meta = _creatable_meta(["boosters", key])
            items.insert(at, {"path": path, "value": val, "units": units, "description": meta["d"],
                              "source": ("Not stated in the design file: the burn time sets the thrust" if key == "thrust_mode"
                                         else "What the boosters' propellant, vacuum Isp and burn time give"),
                              "provenance": "user" if key == "thrust_mode" else "assumed", "group": _group_of(path),
                              "type": typ if val is not None else "null", "required": False})
    # How many engines a booster has is newer than the design files (added 2026-12-23): a row beside the nozzle exit,
    # at 1, which is what every design without it is drawn with
    if b is not None and getattr(b, "n_total", 0) and "boosters.n_engines" not in declared \
            and any(it["path"] == "boosters.exit_diameter_m" for it in items):
        at = next(i for i, it in enumerate(items) if it["path"] == "boosters.exit_diameter_m")
        items.insert(at, {"path": "boosters.n_engines", "value": 1, "units": "-",
                          "description": _creatable_meta(["boosters", "n_engines"])["d"],
                          "source": "Not stated in the design file: one engine per booster", "provenance": "assumed",
                          "group": _group_of("boosters.n_engines"), "type": "number", "required": False})
    # The booster length limit was offered and read by nothing until 2026-12-24: a row under the diameter, empty (no
    # limit), for a vehicle carried to the pad in pieces
    if b is not None and getattr(b, "n_total", 0) and "boosters.max_length_m" not in declared \
            and any(it["path"] == "boosters.diameter_m" for it in items):
        at = next(i for i, it in enumerate(items) if it["path"] == "boosters.diameter_m")
        items.insert(at + 1, {"path": "boosters.max_length_m", "value": None, "units": "m",
                              "description": _creatable_meta(["boosters", "max_length_m"])["d"],
                              "source": "Not stated in the design file: no limit", "provenance": "user",
                              "group": _group_of("boosters.max_length_m"), "type": "null", "required": False})
    if b is not None and getattr(b, "n_total", 0) and not spec.stages[b.attach_stage - 1].is_solid \
            and "boosters.burn_time_s" in declared:
        at = next(i for i, it in enumerate(items) if it["path"] == "boosters.burn_time_s")
        for key, val, units in reversed((("core_throttle_fraction", 1.0, "-"), ("core_throttle_after_s", 0.0, "s"))):
            path = f"boosters.{key}"
            if path in declared:
                continue
            meta = _creatable_meta(["boosters", key])
            items.insert(at + 1, {"path": path, "value": val, "units": units, "description": meta["d"],
                                  "source": "Not stated in the design file: full thrust throughout is the default",
                                  "provenance": "assumed", "group": _group_of(path), "type": "number", "required": False})
    # Stage 1 on a multiple of stage 2's engines is newer than the design files: a row for it on a liquid stage 1 with a
    # liquid stage 2, under the stage's engine count, which it then sets
    path = "stages[0].engine.use_upper_stage_engine"
    if (len(spec.stages) >= 2 and not spec.stages[0].is_solid and not spec.stages[1].is_solid and path not in declared
            and "stages[0].engine.n_engines" in declared):
        meta = _creatable_meta(["engine", "use_upper_stage_engine"])
        row = {"path": path, "value": False, "units": "-", "description": meta["d"],
               "source": "Your choice: off unless you tick it", "provenance": "user",
               "group": _group_of(path), "type": "bool", "required": False}
        at = next(i for i, it in enumerate(items) if it["path"] == "stages[0].engine.n_engines")
        items.insert(at + 1, row)
    # The tank construction and the feed system are newer than the design files: every liquid stage gets both, as
    # choices of the user's (shown, not folded away with the assumed values). The construction shows what the stage is
    # sized as when the file does not say (tank_sizing.construction), so leaving it alone changes nothing.
    from .tank_sizing import construction as _construction
    for s in spec.stages:
        if s.is_solid:
            continue
        ix = s.index - 1
        for key, val, after in (("tank.construction", _construction(s), ("tank.diameter_m", "tank.arrangement")),
                                ("tank.tanks_per_propellant", int(s.tank.each or 2), ("tank.arrangement",)),
                                ("engine.feed_system", getattr(s.engine, "feed_system", "pump") or "pump",
                                 ("engine.use_upper_stage_engine", "engine.n_engines")),
                                ("engine.cycle", None, ("engine.feed_system",))):
            path = f"stages[{ix}].{key}"
            if path in declared:
                continue
            meta = _creatable_meta(key.split("."))
            row = {"path": path, "value": val, "units": "-", "description": meta["d"],
                   "source": "Not stated in the design file" + ("" if val is None else ": what this stage is sized as"),
                   "provenance": "user", "group": _group_of(path),
                   "type": "null" if val is None else "number" if isinstance(val, int) else "text", "required": False}
            at = next((i for a in after for i, it in enumerate(items) if it["path"] == f"stages[{ix}].{a}"), None)
            items.insert(at + 1, row) if at is not None else items.append(row)
    for s in spec.stages:
        ix = s.index - 1
        path = f"stages[{ix}].engine.cstar_mps"
        if s.is_solid or path in declared or f"stages[{ix}].engine.geometry_method" not in declared:
            continue
        row = {"path": path, "value": getattr(s.engine, "cstar_mps", None), "units": "m/s",
               "description": "Delivered characteristic velocity c*. Read only when the engine dimensions come "
                              "from the Edberg & Costa relations (Table 8.12), which size the throat from it",
               "source": "Not stated in the design file", "provenance": "user", "group": _group_of(path),
               "type": "null", "required": False}
        at = next(i for i, it in enumerate(items) if it["path"] == f"stages[{ix}].engine.geometry_method")
        items.insert(at + 1, row)
    # Freezing a stage (its hardware held, the others sized around it) is newer than every design file: each stage gets
    # the four fields of its `frozen` block, which the Stages tab's Freeze switch fills from the last Size
    declared = {it["path"] for it in items}
    for s in spec.stages:
        ix = s.index - 1
        fz = s.frozen or {}
        for key, val, units, typ in (("enabled", bool(s.frozen), "-", "bool"),
                                     ("propellant_mass_kg", fz.get("m_prop_kg"), "kg", "null"),
                                     ("dry_mass_kg", fz.get("m_dry_kg"), "kg", "null"),
                                     ("thrust_vac_N", fz.get("thrust_vac_N"), "N", "null")):
            path = f"stages[{ix}].frozen.{key}"
            if path in declared:
                continue
            meta = _creatable_meta(["frozen", key])
            items.append({"path": path, "value": val, "units": units, "description": meta["d"],
                          "source": "Your choice: not frozen unless you freeze it", "provenance": "user",
                          "group": _group_of(path), "type": typ if (typ == "bool" or val is None) else "number",
                          "required": False})

    # A design without an aerodynamics block flies on its geometry; without the rows its drag model could not be changed
    # nor a CSV table loaded (review/REVIEW_9.md B2). The values are what the sizing uses when the block is absent.
    if "mission.aerodynamics.drag_model" not in declared:
        from .drag_buildup import BuildupOptions as _BO
        _d = _BO()
        for key, val, units, typ, src in (
                ("drag_model", "geometry", "-", "text", "Not stated in the design file: the geometry drag model"),
                ("constant_cd", 0.29, "-", "number", "Not stated in the design file: the constant model's default"),
                ("mach_table", None, "-", "list", "Not stated in the design file"),
                ("cd_table", None, "-", "list", "Not stated in the design file"),
                ("surface_roughness_m", _d.roughness_m, "m", "number", "Not stated in the design file: the default"),
                ("nose_shape", _d.nose_shape, "-", "text", "Not stated in the design file: the default"),
                ("nose_bluntness", _d.nose_bluntness, "-", "number", "Not stated in the design file: the default")):
            path = f"mission.aerodynamics.{key}"
            if path in declared:
                continue
            items.append({"path": path, "value": val, "units": units,
                          "description": _creatable_meta(["aerodynamics", key])["d"], "source": src,
                          "provenance": "assumed", "group": _group_of(path), "type": typ, "required": False})
    # the adapter mass method, missing from examples/example_3stage_leo.yaml, so 'Mass I give' could not be chosen there
    # (review/REVIEW_14.md B3). Its value is what the sizing reads when the entry is absent
    if "vehicle.payload_adapter_method" not in declared:
        _given = next((it.get("value") for it in items if it.get("path") == "mission.payload_adapter_mass_kg"), None)
        items.append({"path": "vehicle.payload_adapter_method", "value": "user" if _given is not None else "mer",
                      "units": "-", "description": _creatable_meta(["vehicle", "payload_adapter_method"])["d"],
                      "source": "Not stated in the design file: " + ("the mass given" if _given is not None else
                                                                      "Edberg & Costa's relation (Table 8.8)"),
                      "provenance": "assumed", "group": _group_of("vehicle.payload_adapter_method"), "type": "text",
                      "required": False})
    # ground or air launch, and the carrier's release point under it (asked 2026-12-25: a new design had no way to reach
    # the release point, and Pegasus showed it under Payload). Empty release values are asked for when 'air' is chosen
    _air = [k for k in declared if str(k).startswith("mission.air_launch.")]
    if "mission.launch_site.launched_from" not in declared:
        items.append({"path": "mission.launch_site.launched_from", "value": "air" if _air else "ground", "units": "-",
                      "description": _creatable_meta(["launch_site", "launched_from"])["d"],
                      "source": "Not stated in the design file: " + ("it has a release point" if _air else "a launch pad"),
                      "provenance": "assumed", "group": _group_of("mission.launch_site.launched_from"), "type": "text",
                      "required": False})
    for key, units, val in (("release_altitude_m", "m", None), ("release_speed_mps", "m/s", None),
                            ("flight_path_angle_deg", "deg", 0.0)):
        path = f"mission.air_launch.{key}"
        if path not in declared:
            items.append({"path": path, "value": val, "units": units,
                          "description": _creatable_meta(["air_launch", key])["d"],
                          "source": "Not stated in the design file" + (": level flight" if val == 0.0 else ""),
                          "provenance": "assumed", "group": _group_of(path), "type": "number", "required": False})
    # the atmosphere and the dynamic-pressure limit, missing from some shipped designs (review/REVIEW_11.md B3)
    for path, val, units, typ, src in (
            ("mission.atmosphere_model", "book_exponential", "-", "text", "Not stated in the design file: Edberg & Costa's model"),
            ("constraints.max_dynamic_pressure_Pa", None, "Pa", "number", "Not stated in the design file: no limit")):
        if path not in declared:
            k = path.split(".")
            items.append({"path": path, "value": val, "units": units, "description": _creatable_meta(k)["d"],
                          "source": src, "provenance": "assumed", "group": _group_of(path), "type": typ,
                          "required": False})
    # the power-off drag table, which no shipped design carries: without its row the CSV reader's power-off column never
    # reached a sizing (review/REVIEW_10.md B4)
    # the row that loads a CSV drag table, read when the drag model is csv (asked 2026-12-25: a choice in the dropdown,
    # then a row to load the file, as the table's rows appear for "Your own table")
    if "mission.aerodynamics.csv_file" not in declared:
        row = {"path": "mission.aerodynamics.csv_file", "value": None, "units": "-",
               "description": _creatable_meta(["aerodynamics", "csv_file"])["d"],
               "source": "No file loaded yet", "provenance": "user",
               "group": _group_of("mission.aerodynamics.csv_file"), "type": "text", "required": False}
        # straight under the drag model, above the table it fills
        at = next((k for k, it in enumerate(items) if it.get("path") == "mission.aerodynamics.drag_model"), None)
        items.insert(len(items) if at is None else at + 1, row)
    if "mission.aerodynamics.cd_table_power_off" not in declared:
        row = {"path": "mission.aerodynamics.cd_table_power_off", "value": None, "units": "-",
               "description": _creatable_meta(["aerodynamics", "cd_table_power_off"])["d"],
               "source": "Not stated in the design file: the one table is used powered and coasting",
               "provenance": "assumed", "group": _group_of("mission.aerodynamics.cd_table_power_off"),
               "type": "list", "required": False}
        # beside the engines-on table, not below the rows after it (review/REVIEW_14.md)
        at = next((k for k, it in enumerate(items) if it.get("path") == "mission.aerodynamics.cd_table"), None)
        items.insert(len(items) if at is None else at + 1, row)
    # an empty length limit is still a number: typed as one, the page refuses '12 m' at once rather than sending text
    # that crashed the sizing (review/REVIEW_9.md A1)
    for it in items:
        if str(it.get("path", "")).endswith("max_length_m") and it.get("type") == "null":
            it["type"] = "number"

    for key, val, units, typ in (("deorbit_last_stage", False, "-", "bool"), ("deorbit_perigee_m", 50e3, "m", "number")):
        if f"mission.{key}" in declared:
            continue
        items.append({"path": f"mission.{key}", "value": val, "units": units, "description": _creatable_meta(["mission", key])["d"],
                      "source": "Your choice: off unless you tick it" if typ == "bool" else "Assumed: well inside the atmosphere",
                      "provenance": "user" if typ == "bool" else "assumed", "group": _group_of(f"mission.{key}"), "type": typ, "required": False})

    # What becomes of each strap-on after it is dropped (recovery.py, M128): expendable until chosen. A solid one cannot land
    if spec.boosters is not None and spec.boosters.kind != "solid":
        from . import recovery as _rec
        rv = spec.boosters.recovery or {}
        for key, default in _rec.DEFAULTS.items():
            path = f"boosters.recovery.{key}"
            if path in declared:
                continue
            meta = _creatable_meta(["recovery", key])
            val = rv.get(key, default)
            items.append({"path": path, "value": val, "units": meta["u"], "description": BOOSTER_RECOVERY_D.get(key, meta["d"]),
                          "source": "Not stated in the design file" + ("" if val is None else ": the usual value"),
                          "provenance": "user" if key in ("mode", "propellant_method", "propellant_kg") else "assumed",
                          "group": _group_of(path), "type": "null" if val is None else "text" if isinstance(val, str) else "number",
                          "required": False})

    # What becomes of the first stage after separation (recovery.py), newer than every design file: expendable until chosen
    if not spec.stages[0].is_solid:
        from . import recovery as _rec
        rv = spec.stages[0].recovery or {}
        for key, default in _rec.DEFAULTS.items():
            path = f"stages[0].recovery.{key}"
            if path in declared:
                continue
            meta = _creatable_meta(["recovery", key])
            val = rv.get(key, default)
            items.append({"path": path, "value": val, "units": meta["u"], "description": meta["d"],
                          "source": "Not stated in the design file" + ("" if val is None else ": the usual value"),
                          "provenance": "user" if key in ("mode", "propellant_method", "propellant_kg") else "assumed",
                          "group": _group_of(path), "type": "null" if val is None else "text" if isinstance(val, str) else "number",
                          "required": False})

    # A design that names its launch site may leave the coordinates blank, and the site library fills them as it loads.
    # Both went into the register, so the page listed the field twice and showed the first, the file's blank: Kourou's
    # latitude looked missing although the sizing used it (reported 2026-12-20). One row per field, with the filled value.
    first = {}
    for it in list(items):
        k = it["path"]
        if k not in first:
            first[k] = it
            continue
        was = first[k]
        if was["value"] is None and it["value"] is not None:
            was.update(value=it["value"], source=it["source"], provenance=it["provenance"], type="number",
                       description=it.get("description") or was.get("description"))
        items.remove(it)
    out = {"name": spec.name, "n_stages": len(spec.stages), "items": items}
    if describe:
        import yaml as _yaml
        from .config_io import _Loader
        from . import gui_meta
        try:
            from .config_io import assumptions_doc
            assump = assumptions_doc(assump_path, design_path)      # with your own entries, so they are offered
        except Exception:
            assump = None
        out["items"] = gui_meta.describe_inputs(items, assump)
        out["open_sections"] = gui_meta.open_sections_for(out["items"])
        # which fields a New design clears and which it only flags, for the stages this design has
        out["new_design"] = gui_meta.new_design_plan(out["items"])
        out["writable"] = is_writable_design(design_path)
        # The stage count is not a leaf in the file - it is the length of the `stages:` list - so the page
        # cannot read it off an input row. It is reported here, with its bounds, so the control that changes
        # it and the module that enforces them cannot disagree.
        from . import stage_count as _sc
        out["stage_count"] = {"n": len(spec.stages), "min": _sc.MIN_STAGES, "max": _sc.MAX_STAGES}
        # Whether the design HAS strap-ons is the presence of a block, not a field, so the page cannot read
        # it off an input row either. How many there are stays an ordinary editable field.
        from . import strap_ons as _so
        import yaml as _y
        from .config_io import _Loader as _L
        try:
            with open(design_path, encoding="utf-8") as _fh:
                out["boosters"] = {"kind": _so.current_kind(_y.load(_fh, Loader=_L)),
                                   "kinds": list(_so.KINDS)}
        except Exception:
            out["boosters"] = {"kind": None, "kinds": list(_so.KINDS)}
        try:
            _d, meta, _r = load_yaml_annotated(design_path)
            out["meta"] = {"name": meta.get("name", ""), "description": meta.get("description", "")}
        except Exception:
            out["meta"] = {"name": spec.name, "description": ""}
    return out


def _stage_json(s, st=None):
    """One stage of the result; `st` is its input stage, for the engine count (a solid motor counts as one)."""
    n = 1 if (st is None or st.is_solid) else max(1, int(getattr(st.prop_system, "n_engines", 1) or 1))
    return {"n_engines": n, "thrust_vac_each_N": s.thrust_vac_N / n,
            "thrust_sl_each_N": s.thrust_sl_N / n if s.thrust_sl_N else None,
            "index": s.index, "name": s.name, "type": s.stage_type, "dv_mps": s.dv_mps, "isp_eff_s": s.isp_eff_s,
            "mass_ratio": s.mass_ratio, "m_prop_loaded_kg": s.m_prop_loaded_kg, "m_dry_kg": s.m_dry_kg,
            "m_prop_mission_kg": s.m_prop_mission_kg, "frozen": bool(st is not None and getattr(st, "frozen", None)),
            "m_ignition_kg": s.m_ignition_kg, "m_burnout_kg": s.m_burnout_kg, "s": s.structural_factor_s,
            "burn_time_s": s.burn_time_s, "tw_ignition": s.tw_ignition, "tw_burnout": s.tw_burnout,
            "accel_max_g": s.accel_max_g, "length_m": s.length_m, "thrust_vac_N": s.thrust_vac_N,
            "thrust_sl_N": s.thrust_sl_N, "mdot_kgs": s.mdot_kgs, "dv_check_mps": s.dv_check_mps,
            "components": {k: v for k, v in sorted((s.components or {}).items(), key=lambda kv: -kv[1])},
            "motor_info": s.motor_info or {}, "warnings": list(s.warnings or [])}


def result_json(res, token):
    from . import mass_properties as _mp
    g = res.geometry
    return {
        "token": token,
        "name": res.spec.name,
        "converged": res.converged, "status": res.status, "iterations": res.iterations, "residual": res.residual,
        "loss_model": res.spec.mission.get("loss_model"),
        "glom_kg": res.glom_kg, "payload_kg": res.payload_mass_kg, "paf_kg": res.paf_mass_kg,
        "fairing_kg": res.fairing_mass_kg, "dv_required_mps": res.dv_required_mps,
        "dv_achieved_mps": res.dv_achieved_mps, "length_m": g.total_length, "max_diameter_m": g.max_diameter,
        "max_span_m": g.max_span_m, "liftoff_thrust_N": res.liftoff_thrust_N, "liftoff_tw": res.liftoff_tw,
        "payload_fraction": res.payload_mass_kg / res.glom_kg if res.glom_kg else 0.0,
        "allocation": list(res.allocation),
        "budget": [{"name": l.name, "value_mps": l.value_mps, "category": l.category,
                    "in_total": l.in_total, "source": l.source} for l in res.budget.lines],
        "budget_total": res.budget.total_mps,
        "stages": [_stage_json(s, st) for s, st in zip(res.stages, res.spec.stages)],
        "engine_match": getattr(res, "engine_match", None),
        "recovery": getattr(res, "recovery", None), "booster_recovery": getattr(res, "booster_recovery", None),
        "deorbit": getattr(res, "deorbit", None),
        "boosters": (None if res.boosters is None else {
            "name": res.boosters.name, "n_total": res.boosters.n_total, "kind": res.boosters.kind,
            "m_prop_each_kg": res.boosters.m_prop_each_kg, "m_inert_each_kg": res.boosters.m_inert_each_kg,
            "m_total_kg": res.boosters.m_total_kg, "burn_time_s": res.boosters.burn_time_s,
            "thrust_vac_each_N": res.boosters.thrust_vac_each_N, "thrust_sl_each_N": res.boosters.thrust_sl_each_N,
            "s": res.boosters.structural_factor_s,
            "phases": [{"name": p.name, "duration_s": p.duration_s, "isp_eff_s": p.isp_eff_s,
                        "thrust_N": p.thrust_eff_N, "dv_mps": p.dv_mps, "m_start_kg": p.m_start_kg,
                        "m_end_kg": p.m_end_kg}
                       for p in res.stages[res.boosters.attach_stage - 1].phases]}),
        # `field`/`options` ride along so the Checks tab can offer the same "go to this input" jump and
        # one-click fixes a hard refusal does. A warning that names its field is as actionable as an error.
        "issues": [{"level": i.level, "code": i.code, "message": i.message,
                    "field": getattr(i, "field", None) or _infer_field(i.code, i.message),
                    "options": getattr(i, "options", None) or None} for i in res.issues],
        "ledger": [{"stage": i.stage, "group": i.group, "name": i.name, "mass_kg": i.mass_kg, "z_m": i.z_m,
                    "kind": i.kind, "shape": i.shape, "source": i.source, "liftoff": _mp.at_liftoff(res, i)}
                   for i in res.ledger],
        "events": [{k: e[k] for k in ("event", "mass_kg", "z_cm_m", "z_cm_over_L", "J_roll", "J_pitch")}
                   for e in (res.mass_properties or {}).get("events", [])],
        "segments": [{"stage": s.stage, "kind": s.kind, "name": s.name, "z0": s.z0, "z1": s.z1,
                      "length": s.length, "d_bot": s.d_bot, "d_top": s.d_top} for s in g.segments],
    }


def _figures(res, outdir):
    """Draw the drawings every run has. The study charts are added by _run_studies."""
    import matplotlib
    matplotlib.use("Agg")
    from . import schematic_2d
    os.makedirs(outdir, exist_ok=True)
    figs = {}
    figs["vehicle_png"] = os.path.join(outdir, "vehicle_schematic.png")
    schematic_2d.draw_vehicle(res, figs["vehicle_png"], None)
    # The Drawings tab's own versions, drawn for a screen: the vehicle alone (its numbers are on the other tabs) and
    # each stage as one continuous to-scale column, with lettering sized to be read at about the window's height
    # rather than on a printed page, so nothing has to be opened to be read.
    import matplotlib.pyplot as plt
    figs["vehicle_drawing_png"] = os.path.join(outdir, "vehicle_drawing.png")
    schematic_2d.draw_vehicle(res, figs["vehicle_drawing_png"], None, panel=False, fig_h=9.0, text_scale=1.35)
    plt.close("all")
    for s in res.stages:
        k = f"stage{s.index}_screen_png"
        figs[k] = os.path.join(outdir, f"stage{s.index}_screen.png")
        schematic_2d.draw_stage_page(res, s.index, figs[k], None, fig_height_in=9.0, text_scale=1.25)
        plt.close("all")
    figs["mass_distribution_png"] = os.path.join(outdir, "mass_distribution.png")
    schematic_2d.draw_mass_distribution(res, figs["mass_distribution_png"], None)
    for s in res.stages:
        k = f"stage{s.index}_png"
        figs[k] = os.path.join(outdir, f"stage{s.index}_schematic.png")
        schematic_2d.draw_stage(res, s.index, figs[k], None)
    return figs


def _run_studies(design_path, assump_path, spec, res, outdir, figs, want, n_mc=200, applied_opt=None, overrides=None):
    """Run the optional analyses the browser asked for, reusing the CLI's own code path.

    The GUI must not grow a second way of computing anything, so this calls main._studies - the same function
    `--all-studies` uses - and inherits its behaviour, including that one study failing never stops the rest.
    """
    if not want:
        return {}
    from .main import _studies
    return _studies(design_path, assump_path, spec, res, outdir, figs,
                    _engine_studies(_expand_studies(want)), n_mc, False, applied_opt=applied_opt, overrides=overrides)


def _study_payload(study, workdir) -> dict:
    """A trade study or comparison as JSON, with its CSV and HTML written beside the run.

    `studies.to_rows` already decides the columns and their order for the CLI and the report, so the browser
    is handed the same table rather than a second opinion about what matters.
    """
    from . import studies as _st
    header, rows = _st.to_rows(study)
    token = os.urandom(6).hex()
    outdir = os.path.join(workdir, "studies", token)
    os.makedirs(outdir, exist_ok=True)
    stem = _re.sub(r"[^A-Za-z0-9_.-]+", "_", study.get("name") or study.get("kind") or "study").strip("_")
    csv_path = _st.write_csv(study, os.path.join(outdir, f"{stem}.csv"))
    html_path = _st.write_html(study, os.path.join(outdir, f"{stem}.html"))
    return {
        "kind": study.get("kind"), "name": study.get("name"), "token": token,
        "header": header,
        # NaN is not JSON, and a failed case legitimately has no numbers: it becomes null and the page
        # shows a dash rather than the string "NaN"
        "rows": [[None if isinstance(x, float) and x != x else x for x in r] for r in rows],
        "notes": study.get("notes") or [],
        "n_cases": len(study.get("cases") or []),
        "n_ok": sum(1 for c in (study.get("cases") or []) if c.ok),
        "csv": os.path.basename(csv_path), "html": os.path.basename(html_path),
    }


def trade_study_files() -> list:
    """Every YAML in the project carrying a `trade_study:` block, for the browser to choose from."""
    import yaml as _yaml
    from .config_io import _Loader
    out = []
    for d in ("examples", "designs", "config"):
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if not name.endswith((".yaml", ".yml")):
                continue
            p = os.path.join(base, name)
            try:
                with open(p, encoding="utf-8") as fh:
                    doc = _yaml.load(fh, Loader=_Loader)
            except Exception:                                    # noqa: BLE001
                continue
            blk = (doc or {}).get("trade_study")
            if isinstance(blk, dict):
                out.append({"path": _rel(p),
                            "name": blk.get("name") or name,
                            "n_sweeps": len(blk.get("sweep") or [])})
    return out


def _trim_note(trim_deg) -> str:
    """Why the trim deflection is not a number, when it is not. Null on the wire cannot say which case it was."""
    if trim_deg != trim_deg:
        return ("no gimbal authority about this arm, so no steady deflection can be computed - check the "
                "stage's gimballed fraction and the gimbal station")
    if trim_deg in (float("inf"), float("-inf")):
        return "no gimbal deflection balances the aerodynamic moment at the worst point"
    return ""


def _study_summary(extras):
    """One line per study for the browser, so the UI can show what ran without shipping the whole object."""
    out = {}
    tr = extras.get("trajectory")
    if tr is not None:
        # `status` says WHY, and a trajectory that did not converge needs it: without it the tab showed a
        # vehicle flying up and crashing - burnout altitude -0.22 km, max-q 4,833 kPa - as though those were
        # results, with "Converged: false" as one unremarkable table row among four.
        # `attempted` is a separate question from `converged`: an ascent that was not tried carries no figures.
        att = bool(getattr(tr, "attempted", True))
        out["trajectory"] = {"converged": bool(getattr(tr, "converged", False)),
                             "attempted": att,
                             "status": getattr(tr, "status", None),
                             "max_q_kPa": ((max(tr.q_Pa) / 1e3) if getattr(tr, "q_Pa", None) else None)
                                          if att else None,
                             "burnout_h_km": (getattr(tr, "burnout_h_m", 0.0) / 1e3) if att else None,
                             "burnout_v_mps": getattr(tr, "burnout_v_mps", 0.0) if att else None,
                             "gravity_loss_mps": getattr(tr, "gravity_loss_mps", 0.0) if att else None,
                             "drag_loss_mps": getattr(tr, "drag_loss_mps", 0.0) if att else None,
                             "propulsion_loss_mps": getattr(tr, "propulsion_loss_mps", 0.0) if att else None,
                             "steering_loss_mps": getattr(tr, "steering_loss_mps", 0.0) if att else None}
        if att and getattr(tr, "profile", ""):
            out["trajectory"]["profile_why"] = tr.profile_why
            if tr.converged:
                out["trajectory"].update(
                    margin_mps=tr.margin_mps, propellant_left_kg=tr.propellant_left_kg,
                    second_burn_dv_mps=tr.second_burn_dv_mps or None,
                    equivalent_loss_mps=tr.equivalent_loss_mps, budget_loss_mps=tr.budget_loss_mps or None)
            why = () if tr.converged else tuple(n for n in tr.notes if n.startswith(("the flight shown", "why it did not")))
            if why:
                out["trajectory"]["diagnosis"] = list(why)
            out["trajectory"]["notes"] = [n for n in tr.notes if n not in why and not n.startswith(("drag ", "reference area", "atmosphere", "way to orbit"))]
        ins = getattr(tr, "insertion", None)
        if ins:
            # a dict and a list: the generic quantity table skips both and the tab draws them itself
            out["trajectory"]["orbit"] = ins
        if att and getattr(tr, "t_s", None):
            from . import trajectory as _tj
            out["trajectory"]["timeline"] = _tj.timeline(tr)
        dt = getattr(tr, "drag_table", None)
        if att and dt:
            # a list, so the generic quantity table skips it and the Trajectory tab draws it as its own table
            out["trajectory"]["peak_cd"] = dt["peak_cd"]
            out["trajectory"]["drag_rows"] = dt["rows"]
            out["trajectory"]["drag_curve"] = dt.get("curve") or []
            out["trajectory"]["drag_core"] = {"shape": dt.get("core_shape")}    # a dict: kept out of the quantity table
            out["trajectory"]["drag_shape"] = [f"{b['count']} x {b['name']}: {b['length_m']:.1f} m long, "
                                               f"{b['diameter_m']:.2f} m diameter" for b in dt["bodies"]]
    ld = extras.get("loads")
    if ld:
        cases = [c for k, c in ld.items() if hasattr(c, "stations") and c.stations]
        if cases:
            w = max(cases, key=lambda c: abs(c.max_moment_Nm))
            st = max(w.stations, key=lambda s: abs(s.moment_Nm))
            out["loads"] = {"governing": w.name, "moment_kNm": w.max_moment_Nm / 1e3, "z_m": st.z_m,
                            "profiles": ld.get("wind_profiles_considered") or []}
    sc = extras.get("structure")
    if sc and sc.get("shells"):
        t = max(sc["shells"], key=lambda sh: sh.t_required_m)
        out["structure"] = {"thickest_mm": 1e3 * t.t_required_m, "shell": t.name,
                            "driver": t.governing_driver, "mass_ratio": sc.get("mass_ratio"),
                            "mass_sized_kg": sc.get("mass_sized_kg"), "mass_model_kg": sc.get("mass_model_kg"),
                            "factor_of_safety": sc.get("factor_of_safety"), "notes": list(sc.get("notes") or []),
                            "materials": [{"name": m.name, "E_GPa": m.E_Pa / 1e9, "allow_MPa": m.sigma_allow_Pa / 1e6,
                                           "rho": m.rho_kg_m3, "t_min_mm": 1e3 * m.t_min_m}
                                          for m in sc.get("materials") or [sc["material"]]],
                            "shells": [{"name": sh.name, "stage": sh.stage, "R_m": sh.R_m, "L_m": sh.L_m,
                                        "material": sh.material.name, "pressurised": sh.pressurised,
                                        "t_installed_mm": 1e3 * sh.t_installed_m, "t_required_mm": 1e3 * sh.t_required_m,
                                        "driver": sh.governing_driver, "case": sh.governing_case,
                                        "t_axial_mm": 1e3 * c.t_axial_m, "t_hoop_mm": 1e3 * c.t_hoop_m,
                                        "t_buckling_mm": 1e3 * c.t_buckling_m, "margin": sh.margin,
                                        "mass_sized_kg": sh.mass_sized_kg, "mass_model_kg": sh.mass_model_kg}
                                       for sh in sc["shells"]
                                       for c in [max(sh.cases, key=lambda x: x.t_required_m)] if sh.cases]}
    pe = extras.get("payload_env")
    if pe is not None and getattr(pe, "rows", None):
        from .payload_env import ARIANE5_QSL, ATLAS5_QSL, ARIANE6_REFERENCE, TYPICAL_AXIAL_G, TYPICAL_LATERAL_G
        f = {k: v for k, v in (pe.flight or {}).items() if not isinstance(v, list)}
        out["payload_env"] = {"axial_g": pe.design_axial_g, "lateral_g": pe.design_lateral_g,
                              "event": pe.governing_axial_event, "lateral_event": pe.governing_lateral_event,
                              "payload_kg": pe.payload_mass_kg,
                              "typical": {"axial": TYPICAL_AXIAL_G, "lateral": TYPICAL_LATERAL_G},
                              "within_typical": {k: pe.within_typical.get(k) for k in ("axial", "lateral")},
                              "rows": [{"event": r.event, "t_s": r.t_s, "axial_static_g": r.axial_static_g,
                                        "axial_dynamic_g": r.axial_dynamic_g, "axial_g": r.axial_total_g,
                                        "lateral_static_g": r.lateral_static_g,
                                        "lateral_dynamic_g": r.lateral_dynamic_g, "lateral_g": r.lateral_total_g}
                                       for r in pe.rows],
                              "flight": f, "ariane5": ARIANE5_QSL, "atlas5": ATLAS5_QSL,
                              "reference": ARIANE6_REFERENCE}
    co = extras.get("cost")
    if co is not None:
        from . import cost as _cost
        out["cost"] = _cost.as_json(co)
    ctl = extras.get("control")
    if ctl is not None and getattr(ctl, "points", None):
        w = ctl.worst("controllability")
        from . import control as _cc
        out["control"] = {"controllability": w.controllability, "t_s": w.t_s, "trim_deg": w.trim_deg,
                          "trim_note": _trim_note(w.trim_deg),
                          # the Summary row said 0.63 with no word of the limit it fails (review round 45, R2)
                          "failed": [c["rule"] for c in (getattr(ctl, "checks", None) or []) if not c.get("passed")],
                          "min_controllability": _cc.MIN_CONTROLLABILITY_RATIO}
    cp = extras.get("stability")
    if cp and cp.get("rows"):
        out["stability"] = _stability_summary(cp, ctl, extras.get("trajectory"))
    unc = extras.get("uncertainty")
    if unc:
        # the analysis names them p05/p50/p95; asking for p05_glom_kg found nothing, and the tab had only its chart
        out["uncertainty"] = {k: v for k, v in dict(
            nominal_glom_kg=unc.get("nominal_glom_kg"), p05_glom_kg=unc.get("p05"), p50_glom_kg=unc.get("p50"),
            p95_glom_kg=unc.get("p95"), n=unc.get("n_converged"), n_failed=unc.get("n_failed")).items()
            if v is not None}
        from .uncertainty import failed_note
        if failed_note(unc):
            # beside the percentiles, which leave the failed samples out (the owner's choice, 2026-12-25)
            out["uncertainty"]["failed_note"] = failed_note(unc)
    bal = extras.get("ballistics")
    if bal:
        keys = ("stage", "propellant", "grain", "n", "Kn_min", "Kn_max", "Kn_start", "design_thrust_N", "design_burn_time_s",
                "thrust_initial_N", "thrust_max_N", "thrust_peak_t_s", "thrust_web_burnout_N", "thrust_mean_action_N",
                "pc_design_Pa", "pc_max_Pa", "pc_min_Pa", "web_burnout_t_s", "action_time_s", "action_fraction",
                "tail_fraction", "total_impulse_Ns", "mass_burned_kg", "progressive", "a_calibrated", "A_t_m2")
        out["ballistics"] = {"stages": [{k: p.get(k) for k in keys} for p in bal if p.get("ok")],
                             "skipped": [{"stage": p.get("stage"), "reason": p.get("reason")}
                                         for p in bal if not p.get("ok")]}
    stg = extras.get("staging")
    if stg:
        ana, num = stg.get("analytical") or {}, stg.get("numerical") or {}
        out["staging"] = {"analytical_fractions": ana.get("fractions"), "analytical_glom_kg": stg.get("analytical_glom_kg"),
                          "analytical_mass_ratios": ana.get("mass_ratios"), "c_eff_mps": ana.get("c_eff_mps"),
                          "sigma": ana.get("sigma"),
                          "numerical_fractions": num.get("fractions"), "numerical_glom_kg": num.get("glom_kg"),
                          "baseline_glom_kg": num.get("baseline_glom_kg"), "objective": num.get("objective"),
                          "improvement_rel": num.get("improvement_rel"), "evaluations": num.get("evaluations"),
                          "samples": num.get("samples"), "starts": len(num.get("starts") or []),
                          "spread_rel": num.get("spread_rel"), "note": num.get("note"),
                          "active_constraints": num.get("active_constraints") or []}
    ao = extras.get("ascent_optimum")
    if ao:
        best = ao.get("best") or {}
        out["ascent_optimum"] = {k: v for k, v in dict(
            speed_gain_mps=ao.get("speed_gain_mps"), payload_gain_kg=ao.get("payload_gain_kg"),
            handover_km=best["handover_h_m"] / 1e3 if best.get("handover_h_m") else None,
            vertical_rise_s=best.get("vertical_rise_s"), stopped_by=(ao.get("binding") or {}).get("detail"),
            binding=ao.get("binding"), found=bool(ao.get("ok")), notes=ao.get("notes") or None).items() if v is not None}
    return out


def _sized_spec(design_path, overrides, assump_path=None):
    """The design as the Size button sizes it: loaded with the overrides, and with the optimised delta-v split in
    place when the design asks for one. A route that loads the file without the second step describes another
    vehicle from the one the other tabs show."""
    from .optimization import apply_optimum
    return apply_optimum(load_design(design_path, assump_path or DEFAULT_ASSUMPTIONS, overrides or None))[0]


def _baseline(b):
    """The vehicle a route about "this design" works on: the stored result of the last Size, when the page sends its
    token, so every tab describes the one vehicle on the Summary; otherwise the design sized as the Size button
    sizes it. Returns (design path, overrides, result, analyses that ran with it)."""
    st = _STATE.get(b.get("token") or "")
    if st is not None:
        return st["design"], st["overrides"], st["res"], st.get("extras") or {}
    p = _safe_design_path(b.get("path") or "config/default_design.yaml")
    ov = b.get("overrides") or {}
    return p, ov, size_vehicle(_sized_spec(p, ov)), {}


def preview_geometry(design_path, overrides, assump_path=None) -> dict:
    """The vehicle's outline for the live preview, from a real sizing of the design as it stands.

    The delta-v split is held as entered (the optimiser runs when the user presses Size, and writes its split back
    into the inputs), so one sizing - 10 to 80 ms - is all a change costs. Nothing is stored; nothing else runs.
    A design that cannot be sized yet comes back as ok=False with the reason, for the panel to say so."""
    try:
        spec = load_design(design_path, assump_path or DEFAULT_ASSUMPTIONS, overrides or None)
        # held as entered here, but the design's own choice stands: switching the T/W search off with the split
        # search keeps validation from warning that the T/W search "is off" because of what the preview did
        spec.optimise_dv = False
        spec.optimise_tw = False
        from . import recovery
        res = size_vehicle(recovery.held(spec), keep_history=False)      # the last landing found: no flight while typing
    except Exception as ex:                                  # noqa: BLE001 - the panel reports it, never raises
        return {"ok": False, "error": str(ex), "field": getattr(ex, "field", None) or _infer_field(None, str(ex)),
                "fields": getattr(ex, "fields", None) or None, "options": getattr(ex, "options", None) or None}
    g = res.geometry
    seg = lambda s: {"stage": s.stage, "kind": s.kind, "name": s.name, "z0": s.z0, "z1": s.z1,   # noqa: E731
                     "d_bot": s.d_bot, "d_top": s.d_top, "skin_d": getattr(s, "skin_d", 0.0),
                     "tanks": [{"x": x, "z0": t.z0, "z1": t.z1, "d": t.d_bot, "dome": t.tank.h_dome + t.tank.t_wall, "role": t.tank.role,
                                "count": t.tank.count} for x, t in bay_view(s)] if s.kind == "tank_bay" else None}
    stages = []
    for sr, st in zip(res.stages, spec.stages):
        env = sr.envelope
        stages.append({"index": sr.index, "type": sr.stage_type, "diameter_m": st.diameter_m,
                       "z0": g.stage_base_z.get(sr.index), "z1": g.stage_top_z.get(sr.index),
                       "exit_z": g.engine_exit_z.get(sr.index), "n_engines": getattr(env, "n", 1) if env else 1,
                       "exit_diameter_m": getattr(env, "exit_diameter_m", None) if env else None,
                       "length_m": sr.length_m, "prop_kg": sr.m_prop_loaded_kg})
    b = None
    if res.boosters is not None and g.booster_segments:
        bs = spec.boosters
        b = {"n": res.boosters.n_total, "x_m": g.booster_x_m, "segments": [seg(s) for s in g.booster_segments],
             "exit_diameter_m": bs.exit_diameter_m, "nozzle_length_m": bs.nozzle_length_m,
             "diameter_m": res.boosters.diameter_m,
             # boosters that land: their folded legs and grid fins, drawn as the core's are
             "legs": bool(bs.recovery and bs.recovery["legs_fraction"] > 0),
             "fins": int(bs.recovery["grid_fins"] or 0) if bs.recovery else 0}
    return {"ok": True, "converged": res.converged, "recovery": recovery.drawn(res), "segments": [seg(s) for s in g.segments], "stages": stages,
            "boosters": b, "total_length_m": g.total_length, "max_diameter_m": g.max_diameter,
            "max_span_m": g.max_span_m, "glom_kg": res.glom_kg, "liftoff_tw": res.liftoff_tw,
            "errors": [i.message for i in res.issues if i.level == "ERROR"],
            # the same, with what to change: every error, and every warning that carries a fix, so the preview offers
            # the one-click ways out the Checks tab would (every refusal offers a fix where one can be worked out)
            "issues": [{"level": i.level, "code": i.code, "message": i.message,
                        "field": getattr(i, "field", None) or _infer_field(i.code, i.message),
                        "options": getattr(i, "options", None) or None}
                       for i in res.issues if i.level == "ERROR" or (i.level == "WARNING" and getattr(i, "options", None))],
            # stage 1 on a multiple of stage 2's engines: the count this sizing chose (split as entered)
            "engine_match": ({k: v for k, v in res.engine_match.items() if k in ("n_engines", "tw", "target_tw", "n_upper", "stage1")}
                             if getattr(res, "engine_match", None) else None)}


# --------------------------------------------------------------------------- the vehicle poster
def poster_missing(st) -> list:
    """The analyses the poster's plots come from that this run does not have (trajectory, capability)."""
    from . import poster
    ex = st.get("extras") or {}
    return [k for k in poster.NEEDS if k not in ex]


def poster_run_missing(st) -> dict:
    """Run the analyses the poster needs and the run lacks, through the same code path as ticking them before
    Size (main._studies, with the analyses already run passed in so nothing is flown twice). The run's stored
    result gains them, so the result tabs for them appear too."""
    from .main import _studies
    want = poster_missing(st)
    if want:
        with _LOCK:
            st["extras"] = _studies(st["design"], st["assump"], st["res"].spec, st["res"], st["dir"], st["figs"],
                                    _engine_studies(_expand_studies(want)), 200, False,
                                    prior=st.get("extras") or {}, overrides=st["overrides"])
        st.setdefault("poster_tried", set()).update(want)
    ex = st.get("extras") or {}
    return {"missing": poster_missing(st), "tried": sorted(st.get("poster_tried") or ()),
            "studies": sorted(ex), "study_summary": _study_summary(ex),
            "figures": sorted(k for k, v in st["figs"].items() if v and os.path.exists(v))}


#: the GUI settings and the values each may take (the theme: System follows Windows' own light or dark setting)
GUI_SETTINGS = {"theme": ("system", "light", "dark")}


def gui_settings(path: str | None = None) -> dict:
    """The saved GUI settings, each a value it may take; a missing, unreadable or stray file gives the defaults."""
    from .paths import GUI_SETTINGS_PATH
    out = {k: v[0] for k, v in GUI_SETTINGS.items()}
    try:
        with open(path or GUI_SETTINGS_PATH, encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        return out
    for k, allowed in GUI_SETTINGS.items():
        if isinstance(saved, dict) and saved.get(k) in allowed:
            out[k] = saved[k]
    return out


def save_gui_settings(changes: dict, path: str | None = None) -> dict:
    """Merge known settings into the file and return them all. An unknown setting or value is refused, not stored."""
    from .paths import GUI_SETTINGS_PATH
    cur = gui_settings(path)
    for k, v in (changes or {}).items():
        if k not in GUI_SETTINGS or v not in GUI_SETTINGS[k]:
            raise ConfigError(f"unknown GUI setting {k}={v!r}: the theme is one of {', '.join(GUI_SETTINGS['theme'])}")
        cur[k] = v
    p = path or GUI_SETTINGS_PATH
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(cur, fh, indent=1)
    return cur


def index_page(settings: dict | None = None) -> bytes:
    """The page, with the saved theme written into <html> so the window opens in it without a white flash."""
    with open(os.path.join(STATIC, "index.html"), "rb") as f:
        page = f.read()
    theme = (settings or gui_settings()).get("theme", "system")
    return page.replace(b'<html lang="en">', f'<html lang="en" data-theme-pref="{theme}">'.encode("ascii"), 1)


def poster_info(st) -> dict:
    """What the Vehicle Poster tab needs before it draws: the options it can offer, the generated title and
    mission text (for the user to edit from), and which analyses are missing."""
    from . import poster
    from .poster import data as _pd, text as _pt
    d = _pd.collect(st["res"], st.get("extras"), st["design"], st["overrides"], version=__version__,
                    rel_design=_rel(st["design"]))
    return {"schema": poster.options_schema(), "title": d.name, "description": _pt.mission_paragraph(d),
            "missing": poster_missing(st), "tried": sorted(st.get("poster_tried") or ()),
            "config_id": d.config_id, "labels": {k: lab for k, lab, _n in STUDIES}}


def poster_bytes(st, options, fmt="svg") -> bytes:
    """The poster of this run as SVG (the preview) or PDF (the export): one figure, drawn the same way for both."""
    from . import poster
    return poster.render(st["res"], fmt, extras=st.get("extras"), design_path=st["design"],
                         overrides=st["overrides"], options=options, version=__version__,
                         rel_design=_rel(st["design"]), tried=tuple(st.get("poster_tried") or ()))


#: how long a refusal may spend checking that its one-click fixes land, and how many follow-up fixes it merges
LAND_FIXES_BUDGET_S = 15.0
LAND_FIXES_MAX_STEPS = 5
#: a fix that clears the refusal and meets another may take that one's first fix on too, once, within this long
LAND_FIXES_CROSS_BUDGET_S = 90.0


#: a stage's propellants and the tank methods they need are one family: a database engine that burns another pair is
#: refused once for the fuel and once for the oxidizer, and each "Use X" then meets the tank-method refusal (2 of 23
#: sized in the second 2026-12-23 review)
_PROPELLANT_LEAF = r"\.(fuel|oxidizer|mixture_ratio_OF|tank\.mass_method_(fuel|oxidizer))$"


def _fix_family(path):
    """A fix's path with its stage and tank role taken out: 'stages[2].tank.diameter_m' and 'stages[3].tank.diameter_m'
    are one family, and so are a stage's fuel and oxidizer tank methods, and its propellants with them
    (_PROPELLANT_LEAF)."""
    p = _re.sub(r"stages\[\d+\]", "stages[]", str(path))
    if _re.search(_PROPELLANT_LEAF, p):
        return "stages[].propellant"
    return _re.sub(r"_(fuel|oxidizer)$", "", p)


def _changes(o):
    """The inputs a one-click fix sets, or {} for one that only points at a field (a `path` with no `value` key; a
    value of None is a fix that clears the field, "No database engine")."""
    if isinstance(o.get("set"), dict):
        return dict(o["set"])
    return {o["path"]: o["value"]} if o.get("path") and "value" in o else {}


#: what a fix whose sizing returns unconverged says on its button
DIVERGED = "the sizing does not converge with this: "


def _noted(o, text):
    """The fix `o` with `text` added to its note."""
    return dict(o, note=(o.get("note") or "") + ("; " if o.get("note") else "") + text)


def _flies_every_split(design_path, assump_path, overrides, changes):
    """Does this fix turn the split optimiser on with simulated losses (or one of them, the other being on already, in
    the design file or the overrides)? Sizing it runs a whole split search, every point of it flown."""
    if not ("vehicle.optimise_dv_split" in changes or "mission.losses.model" in changes):
        return False
    try:
        sp = load_design(design_path, assump_path, dict(overrides or {}, **changes))
    except (ConfigError, InputError, ValueError):
        return False
    return bool(getattr(sp, "optimise_dv", False)) and sp.mission.get("loss_model") == "simulated"


def _put_back(design_path, overrides, field, options, fields=None):
    """`_put_back_named`, then every input the user changed in the refused block, first (`_put_back_block`)."""
    out = _put_back_named(design_path, overrides, field, options, fields)
    norm = lambda p: re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", str(p))
    if options is not None and field and overrides and any(norm(k) == norm(field) for k in overrides):
        out = _put_back_block(design_path, overrides, field, fields, out)
    return out


def _put_back_named(design_path, overrides, field, options, fields=None):
    """A refusal at a field the user changed offers the design's own value back, first. An Isp of 0 was offered only
    "Pick a real engine", with no value to click (review/REVIEW_25.md B3); the value the design file holds is one.
    Where the refusal names more than one input the user changed, all of them are put back by one button too: "Put back
    4" boosters was refused next because the 0 typed for the ground-lit count stayed (review/REVIEW_29.md N6)."""
    if fields and overrides:
        both, said = {}, []
        for f in dict.fromkeys(fields):
            one = _put_back(design_path, overrides, f, None)
            if one:
                both[one[0]["path"]] = one[0]["value"]
                shown = one[0]["label"][len("Put back "):].replace(", the design's own", "")
                said.append(f"{re.split(r'[.]', one[0]['path'])[-1].replace('_', ' ')} {shown}")
        if len(both) >= 2 and not any((o.get("set") or {}) == both for o in options or []):
            options = [{"label": f"Put back the design's own {', '.join(said)}", "set": both,
                        "note": "every input you changed that this refusal names, back to the value in the design file"}] \
                      + list(options or [])
    if not field or not overrides:
        return options
    norm = lambda p: re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", str(p))
    if not any(norm(k) == norm(field) for k in overrides):
        return options
    try:
        cur, _m, reg = load_yaml_annotated(design_path)
        units = next((r.get("units") for r in reg if norm(r.get("path")) == norm(field)), "-")
        for k in re.sub(r"\[(\d+)\]", r".\1", str(field)).split("."):
            cur = cur[int(k)] if isinstance(cur, list) else cur[k]
    except Exception:                                    # noqa: BLE001 - not in the file (a database or library value)
        return options
    mine = next(v for k, v in overrides.items() if norm(k) == norm(field))
    if cur is None or isinstance(cur, (dict, list)) or cur == mine:
        return options
    if any(o.get("path") == field and o.get("value") == cur for o in options or []):
        return options
    if isinstance(cur, (int, float)) and not isinstance(cur, bool):
        shown = (f"{cur:,.0f}" if abs(cur) >= 1000 else f"{cur:g}") + ("" if units in (None, "-", "") else f" {units}")
    else:
        shown = repr(cur)
    return [{"label": f"Put back {shown}, the design's own", "path": field, "value": cur,
             "note": "the value in the design file, before your change"}] + list(options or [])


def _put_back_block(design_path, overrides, field, fields, options):
    """Every input the user changed in the block the refusal sits in, put back by one button: Soyuz with no boosters
    and 5,000 t in each was refused for the count, and every fix was then refused for the 5,000 t, which the refusal did
    not name and so no fix took out (review/REVIEW_30.md D1). Offered last, where the block holds a change the refusal
    does not name; the values are the design file's, so the block is as it was saved."""
    norm = lambda p: re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", str(p))
    block = norm(field).split(".")[0]
    named = {norm(f) for f in (fields or [field])}
    mine = [k for k in overrides if norm(k).split(".")[0] == block]
    if len(mine) < 2 or all(norm(k) in named for k in mine):
        return options
    back = {}
    for k in mine:
        one = _put_back(design_path, {k: overrides[k]}, norm(k), None)
        if not one:
            return options                     # one of them is not in the file (or is unchanged): not this block's undo
        back[one[0]["path"]] = one[0]["value"]
    if any((o.get("set") or {}) == back for o in options or []):
        return options
    m = re.fullmatch(r"stages\[(\d+)\]", block)
    word = f"stage-{int(m.group(1)) + 1}" if m else {"boosters": "booster"}.get(block, block)
    # first: the block as saved is what sized, and on Soyuz it was the one option of five that did (review/
    # REVIEW_31.md N2); the put-backs of the named inputs alone come after it
    return [{"label": f"Put back every {word} input you changed ({len(back)})", "set": back,
             "note": "the block as the design file has it, including "
                     + ", ".join(p.split(".")[-1].replace("_", " ") for p in back if norm(p) not in named)}] \
        + list(options or [])


#: a refusal with nothing to offer tries undoing the user's changes, a group at a time, for at most this long
UNDO_BUDGET_S = 120.0
UNDO_MAX_GROUPS = 6


def _undo_groups(design_path, overrides):
    """The user's overrides a block at a time, as _undo_fixes groups them: (block, keys, {key: the file's value})."""
    if not overrides:
        return []
    norm = lambda p: re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", str(p))
    groups = {}
    for k in overrides:
        groups.setdefault(norm(k).rsplit(".", 1)[0], []).append(k)
    try:
        raw = load_yaml_annotated(design_path)[0]
    except Exception:                                    # noqa: BLE001
        return []

    def own(path):
        cur = raw
        try:
            for k in re.sub(r"\[(\d+)\]", r".\1", str(path)).split("."):
                cur = cur[int(k)] if isinstance(cur, list) else cur[k]
            return cur
        except (KeyError, IndexError, ValueError, TypeError):
            return None
    return [(p, ks, {norm(k): own(k) for k in ks}) for p, ks in groups.items()]


#: the unit a key's name ends in, moved after the value in an undo label: "payload mass kg 10,000" read as a raw key name
#: (review round 57, N11)
_KEY_UNITS = (("_kg", "kg"), ("_deg", "deg"), ("_mps", "m/s"), ("_m_s", "m/s"), ("_km", "km"), ("_m", "m"), ("_s", "s"),
              ("_N", "N"), ("_pa", "Pa"), ("_K", "K"))


def _same_value(a, b) -> bool:
    """Whether an undo would set what is already in force (1000 and 1000.0 alike, lists element by element)."""
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same_value(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))
    return a == b


def _asked(typed, saved) -> str:
    """ "(now 300)": an undo named the value it put back and not the one it threw away (round 60, H1). "now", not "you
    asked for": the value in force may have come from an earlier fix (round 61, F2)."""
    if isinstance(typed, float):
        t = f"{typed:,.0f}" if abs(typed) >= 1000 else f"{typed:g}"
    elif isinstance(typed, (list, tuple)):
        t = " / ".join(f"{x:g}" if isinstance(x, float) else str(x) for x in typed)
    else:
        t = "not set" if typed is None else str(typed)
    return f" (now {t})"


#: an undo of these throws away what the user asked the vehicle to do, so it is never the first button while any other fix
#: is offered that is not known to be refused: V10 and V11 "sized" at the saved 10 t instead of 300 kg and 20 t (round 60, H1)
_MISSION_KEYS = ("mission.payload_mass_kg", "mission.orbit")
#: the same for the user's own choice of a real engine or of a landing: the first fix threw away Merlin 1C x 9 and an
#: RTLS landing ahead of fixes that kept them (review round 64, M3)
# a thrust the user typed is a choice too: after "Keep the thrust per engine, clear the T/W" the next refusal's first fix
# was "Undo your change to stages[0].engine ...", which dropped that thrust again (review round 68, L4)
_CHOICE_KEYS = __import__("re").compile(r"(stages\[\d+\]|boosters)\.((engine|motor)\.(from_database|thrust_vac_per_engine_N)"
                                        r"|engine\.thrust_to_weight_ignition|thrust_vac_each_N|recovery\.mode)$")


def _mission_undo_last(options):
    if not options:
        return options
    # the group put-back of the mission block too: an SSO at 3,000 km offered "Put back every mission input you changed"
    # first, which also turned SSO back into LEO (review round 62, G2)
    def mission_undo(o):
        # "Change the orbit type to LEO" is a mission undo whatever its label: a bare GTO's first fix turned it into LEO
        # once its apogee fix was found to need a second click (review round 68, L3)
        return isinstance(o, dict) and (
            (str(o.get("label", "")).startswith(("Undo", "Put back every")) and
             any(str(k).startswith(_MISSION_KEYS) or _CHOICE_KEYS.search(str(k)) for k in (o.get("set") or {})))
            or (o.get("path") == "mission.orbit.type" and str(o.get("label", "")).startswith("Change the orbit type")))
    rest = [o for o in options if not mission_undo(o)]
    if not any(isinstance(o, dict) and not o.get("refused") for o in rest):
        return options
    return rest + [o for o in options if mission_undo(o)]


def uncertainty_min() -> int:
    from .uncertainty import MIN_CONVERGED
    return MIN_CONVERGED


def _undo_words(path: str, value: str) -> str:
    name = path.rsplit(".", 1)[-1]
    if path.endswith("recovery.mode") and value == "not set":
        return "no landing"                          # "mode not set" on a design with no recovery block (review round 64)
    name = _re.sub(r"\[(\d+)\]$", lambda m: f" {int(m.group(1)) + 1}", name)
    for suf, unit in _KEY_UNITS:
        if name.endswith(suf) and len(name) > len(suf):
            return f"{name[:-len(suf)].replace('_', ' ')} {value} {unit}" if value != "not set" else \
                f"{name[:-len(suf)].replace('_', ' ')} not set"
    return f"{name.replace('_', ' ')} {value}"


def _undo_fixes(design_path, assump_path, overrides, same_as_kg=None):
    """For a refusal that has no fix of its own: undo the user's changes a group at a time (the inputs of one block
    together: the launch site's name and latitude, the orbit's type and inclination), size each, and offer those that
    size. Delta IV Heavy sent to GEO from 89.9 deg N, and Saturn V landing with 5 t of propellant, diverged with nothing
    to click (review/REVIEW_25.md B3, REVIEW_21.md); the design as it was saved sizes, so one of the changes is the
    cause, and which one is found by trying. Only the undos that size are offered, each checked within UNDO_BUDGET_S."""
    if not overrides:
        return []
    norm = lambda p: re.sub(r"\.(\d+)(?=\.|$)", r"[\1]", str(p))
    groups = {}
    for k in overrides:
        groups.setdefault(norm(k).rsplit(".", 1)[0], []).append(k)
    if len(groups) > UNDO_MAX_GROUPS:
        return []
    try:
        raw = load_yaml_annotated(design_path)[0]
    except Exception:                                    # noqa: BLE001
        return []

    def own(path):
        # an assumption or library value is looked up in the assumptions, where it lives: its undo read "not set"
        # beside a shipped 350 kg (review round 58, A2)
        from . import user_library as _ul
        p = str(path)
        cur = raw
        if p.startswith("assumptions.") or re.split(r"[.\[]", p, maxsplit=1)[0] in _ul.ASSUMPTION_BLOCKS:
            p = p[len("assumptions."):] if p.startswith("assumptions.") else p
            try:
                cur = load_yaml_annotated(assump_path)[0]
            except Exception:                            # noqa: BLE001
                return None
        try:
            for k in re.sub(r"\[(\d+)\]", r".\1", p).split("."):
                cur = cur[int(k)] if isinstance(cur, list) else cur[k]
            return cur
        except (KeyError, IndexError, ValueError, TypeError):
            return None

    def shown(v):
        if isinstance(v, (list, tuple)):
            return " / ".join(shown(float(e)) if isinstance(e, (int, float)) and not isinstance(e, bool) else str(e) for e in v)
        if isinstance(v, float):
            return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:g}"
        return "not set" if v is None else str(v)   # "site none" read as a site called none

    from .optimization import apply_optimum

    def sizes(trial):
        try:
            sp, _n = apply_optimum(load_design(design_path, assump_path, trial or None))
            r = size_vehicle(sp, keep_history=False)
        except Exception:                                # noqa: BLE001 - this undo does not size either
            return None
        # converged is enough: the design as saved may break a check of its own (Delta IV Heavy's BOOSTBURN), and the
        # note says what is still broken, as the other fixes' notes do
        return r if getattr(r, "converged", False) else None

    def left(r):
        codes = sorted({i.code for i in (r.issues or []) if getattr(i, "level", "") == "ERROR"})
        return f", but still breaks {', '.join(codes)}" if codes else ""

    t0, out = time.time(), []
    for parent, keys in groups.items():
        if time.time() - t0 > UNDO_BUDGET_S:
            break
        r = sizes({k: v for k, v in overrides.items() if k not in keys})
        if r is None:
            continue
        if same_as_kg is not None and abs(r.glom_kg - same_as_kg) < 1.0:
            # it sizes to the vehicle the user already has: undoing Ariane 5's launch-site name, with its latitude
            # stated, gave the same 840.7 t (review/REVIEW_33.md, case 3). A button that changes nothing is not offered
            continue
        sets = {norm(k): own(k) for k in keys}
        if all(_same_value(own(k), overrides[k]) for k in keys):
            continue                 # it sets what is already in force: V09's "undo" changed nothing (review round 60, H2)
        what = ", ".join(_undo_words(norm(k), shown(own(k))) + _asked(overrides[k], own(k)) for k in keys)
        out.append({"label": f"Undo your change to {parent}: {what}", "set": sets,
                    "note": f"back to the design file's values; checked: it sizes, at {r.glom_kg / 1e3:,.1f} t{left(r)}"})
    if not out and len(groups) > 1 and time.time() - t0 <= UNDO_BUDGET_S:
        # no one change is the cause: Delta IV Heavy from 89.9 deg N to GEO needs both the launch site and the orbit back
        r = sizes({}) if not all(_same_value(own(k), v) for k, v in overrides.items()) else None
        if r is not None:
            out.append({"label": "Undo all your changes (the design as saved)",
                        "set": {norm(k): own(k) for k in overrides},
                        # worded as the other checked fixes, so that it is flown like them (review/REVIEW_39.md: it
                        # came back down, and its note said nothing of the flight)
                        "note": f"no one of your changes undone on its own sizes; all of them undone together: checked: "
                                f"it sizes, at {r.glom_kg / 1e3:,.1f} t{left(r)}"})
    return out


_SENS_JOBS = {}


def error_body(ex) -> dict:
    """A refusal as the page reads it: the sentence, the input at fault and the computed ways out. Call it inside the
    `except` that caught `ex`, so that an unexpected error carries its trace."""
    from .orbit import OrbitError
    from .launch_sites import LaunchSiteError
    from .stage_type import StageTypeError
    from .engine_db import EngineDBError
    from .propellant_db import PropellantDBError
    # StageTypeError added after a bad stage index or type came back with a Python trace (review/REVIEW_11.md A4);
    # EngineDBError, an engine name not in the database, after the same (review/REVIEW_15.md A1)
    known = isinstance(ex, (ConfigError, InputError, SizingError, OrbitError, LaunchSiteError, StageTypeError,
                            EngineDBError, PropellantDBError))
    # An error that knows which input caused it, and how to fix it, should say so: the page turns `field`
    # into a jump and each option into a button, instead of leaving the user to read a sentence and work
    # out which of a few hundred inputs it means.
    return {"error": f"{ex}" if known else f"{type(ex).__name__}: {ex}",
            "field": getattr(ex, "field", None) or _infer_field(None, str(ex)),
            "options": _mission_undo_last(getattr(ex, "options", None)) or None,
            "fields": getattr(ex, "fields", None) or None,
            "trace": traceback.format_exc() if not known else None}


_SIZE_JOBS = {}
#: how long the preview waits for the lock before saying that a background sizing has it: ASSUMED, about the time of a
#: quick sizing, so a preview asked for just as one starts still draws
PREVIEW_WAIT_S = 2.0


def start_size_job(design_path, overrides, workdir, token, studies=(), n_mc=200) -> dict:
    """The Size button's sizing, run in the background: the page asks `size_status` once a second and shows what is
    running, for how long, and how many sizings and flights it has done, and can stop it (`size_cancel`). The split and
    thrust-to-weight search on simulated losses ran past 10 minutes on a vehicle with strap-ons behind a bare spinner
    that could not be stopped (review/REVIEW_35.md N3); the owner accepts the time (2026-12-29), so there is no limit."""
    import uuid
    from .run_watch import Stopped, watching
    jid = uuid.uuid4().hex[:12]
    job = {"state": "running", "phase": "waiting for the sizing before it to finish", "sizings": 0, "flights": 0,
           "t0": time.time(), "cancel": threading.Event(), "result": None, "error": None}
    for old in list(_SIZE_JOBS)[:-4]:
        if _SIZE_JOBS[old]["state"] != "running":
            _SIZE_JOBS.pop(old, None)
    _SIZE_JOBS[jid] = job

    def work():
        try:
            with watching(job):
                job["result"] = run_sizing(design_path, DEFAULT_ASSUMPTIONS, overrides, workdir, token, studies, n_mc)
            job["state"] = "done"
        except Stopped:
            job["state"] = "stopped"
        except Exception as ex:                          # noqa: BLE001 - said on the page, as /api/size does
            job["error"], job["state"] = error_body(ex), "failed"
        job["t1"] = time.time()
    threading.Thread(target=work, daemon=True).start()
    return {"job": jid}


def size_status(jid) -> dict:
    """Where a background sizing is: its state, what it is doing, the time so far, the sizings and flights done, and
    the result or the refusal once there is one."""
    job = _SIZE_JOBS.get(jid) if isinstance(jid, str) else None      # a list as the id gave a trace (REVIEW_37 J1)
    if job is None:
        raise ConfigError("no such sizing: it finished long ago or the program was restarted; press Size again")
    out = {k: job[k] for k in ("state", "phase", "sizings", "flights")}
    out["elapsed_s"] = round(job.get("t1", time.time()) - job["t0"], 1)
    out["stopping"] = job["cancel"].is_set() and job["state"] == "running"
    if job["state"] == "done":
        out["result"] = job["result"]
    if job["state"] == "failed":
        out["refusal"] = job["error"]
    return out


def _sens_status(job) -> dict:
    """Progress of a background sensitivity run: cases done of the total, the time so far and an estimate of what is
    left at the pace so far, and the result once it is there."""
    el = time.time() - job["t0"]
    done, total = job["done"], job["total"]
    left = el / done * (total - done) if done and total > done else None
    out = {k: job[k] for k in ("done", "started", "total", "study", "state", "error")}
    out["stopping"] = job["cancel"].is_set() and job["state"] == "running"
    out.update(elapsed_s=round(el, 1), left_s=None if left is None else round(left, 0))
    if job["state"] == "done":
        out["result"] = job["result"]
    return out


def _start_sensitivity(b) -> dict:
    """Run the studies in a thread, so the page can show how far they are and stop them (`/api/sensitivity_status`,
    `/api/sensitivity_cancel`). A vehicle flown on simulated losses with a landing takes about 20 s a case, and the
    request ran for over 10 minutes with only a spinner (review/REVIEW_21.md B5; measured 2026-12-26)."""
    import uuid
    from . import sensitivity as _sens
    st = _STATE.get(b.get("token") or "")
    if st is not None:
        p, ov, base, assump = st["design"], st["overrides"], st["res"], st["assump"]
    else:
        assump = DEFAULT_ASSUMPTIONS
        p = _safe_design_path(b.get("path") or "config/default_design.yaml")
        ov = b.get("overrides") or {}
        base = None
    jid = uuid.uuid4().hex[:12]
    job = {"done": 0, "started": 0, "total": 0, "study": "", "state": "running", "error": None, "result": None,
           "t0": time.time(), "cancel": threading.Event()}
    for old in list(_SENS_JOBS)[:-4]:
        _SENS_JOBS.pop(old, None)
    _SENS_JOBS[jid] = job

    def tick(study, _label):
        if job["cancel"].is_set():
            raise _sens.Cancelled()
        job["study"] = study
        job["done"] = job["started"]        # the cases finished: the estimate is from them, not the one starting
        job["started"] += 1
        return False

    def work():
        nonlocal base
        try:
            with _LOCK:
                if base is None:
                    base = size_vehicle(_sized_spec(p, ov))
                job["total"] = _sens.count_cases(p, assump, base, ov)
                job["t0"] = time.time()
                rows = _sens.standard_studies(p, assump, base, ov, tick=tick)
                comp = _sens.configuration_comparison(p, assump, base, ov, tick=tick)
            job["done"] = job["started"]
            if st is not None and st.get("res") is base:
                # kept for the workbook, whose Sensitivity sheet stayed empty after the study had run (review round 68, L2)
                st["sens_rows"], st["comp_rows"] = rows, comp
            job["result"] = {"baseline_glom_kg": base.glom_kg, "token": b.get("token") if st else None,
                             "studies": rows, "configurations": comp}
            job["state"] = "done"
        except _sens.Cancelled:
            job["state"] = "cancelled"
        except Exception as ex:                          # noqa: BLE001 - said on the page, as the other routes do
            job["state"], job["error"] = "failed", f"{type(ex).__name__}: {ex}"
    threading.Thread(target=work, daemon=True).start()
    return {"job": jid}


def _none_land(options):
    """True when none of the valued fixes was found to land: each came back refused (`unlanded`, `refused`) or went out
    unchecked when the time ran out, and at least one was refused. On retalt1 with RD-253 the third fix went unchecked
    under load and the undo was not offered (round 31 tests)."""
    vals = [o for o in (options or []) if isinstance(o, dict) and _changes(o)]
    return bool(vals) and any(o.get("unlanded") or o.get("refused") for o in vals) and all(
        o.get("unlanded") or o.get("refused") or "not checked" in (o.get("note") or "") for o in vals)


def _land_fixes(design_path, assump_path, overrides, options, message=None, inputs_only=False, held=None,
                fly_searches=False):
    """The refusal's one-click fixes, each sized to see whether it lands. A fix whose sizing is refused again with a
    fix of the same family (`_fix_family`) - the other tank of the same stage, the next stage up that is now too wide -
    takes that one on too, as one button that changes them all, until it sizes (LAND_FIXES_MAX_STEPS). Measured in the
    2026-12-23 review: 54 tank-method refusals named both tanks and each fix changed one; tank-too-wide fixes moved the
    refusal up the vehicle a stage at a time. A fix that does not land says what it met: the same refusal (`message`)
    again, and it goes last, or another one, named. Within LAND_FIXES_BUDGET_S.

    `inputs_only`: each fix is checked against the input checks (validate_spec) and not sized. For a refusal of the
    inputs on a design whose split optimiser is on, where sizing each fix would run the optimiser: its fixes went out
    unchecked on 36 of the 38 shipped designs, 18 of 19 that failed with no word, and two unknown cycles gave four
    buttons none of which passed (review/REVIEW_10.md B1). The labels and notes say "passes the input checks".

    `held`: overrides each fix is sized with but that the button does not carry: the split that was sized, with the
    optimisers off, for a sizing refusal on a design whose split optimiser is on. Epsilon at 300 kg offered "Make this
    stage no wider than 1.079 m", not sized, and it was refused next for the stage below (review/REVIEW_36.md K1); held
    at the split, each fix sizes in seconds and the next stage's width fix is taken on with it. `_confirm_held` then
    sizes what lands as the button will, with the optimiser on."""
    if not options:
        return options
    H = dict(held or {})

    def _with(extra, base=None):
        # the held split under the fix: a fix that sets the split or the optimiser itself wins
        return {**(overrides or {} if base is None else base), **H, **extra}
    from .validation import validate_spec as _validate
    ok_words = ("passes the input checks; not sized, as the split optimiser is on" if inputs_only
                else "sizes at the split that was sized" if H else "sizes")
    so_that = "" if inputs_only else ", so that it sizes"
    t0 = time.time()
    out = []
    for o in options:
        ch = _changes(o) if isinstance(o, dict) else {}
        if not ch:
            out.append(o)
            continue
        if time.time() - t0 > LAND_FIXES_BUDGET_S:
            # said on the button: "Make the stage expendable" went out unchecked after the budget and was refused with no
            # note (review/REVIEW_4.md B3)
            out.append(_noted(o, "not checked: the time for checking fixes ran out before this one"))
            continue
        if "stage_count" in ch:
            # it rebuilds the design with a stage grafted from a shipped design, which the page does through its control
            out.append(_noted(o, "not sized before it is offered: it rebuilds the design with another stage, grafted "
                                 "from a shipped design; size it after"))
            continue
        if not inputs_only and not fly_searches and _flies_every_split(design_path, assump_path, overrides, ch):
            # a split search on the simulated flight flies every split it tries: landing it took 148 s and 217 s and
            # used up the budget of the fixes after it (review/REVIEW_4.md B3). It is offered as it is, and says so
            out.append(_noted(o, "not checked before it is offered: it flies every split it tries, a minute or more"))
            continue
        fam = {_fix_family(p) for p in ch}
        merged, landed, last, after, left = dict(ch), False, None, None, []
        crossed = None                     # the label of a fix of another family taken on once (review/REVIEW_30.md D1)
        last_fam = None                    # the last fix of the same family taken on, whose label names what it sets
        r2 = None
        why_cross = "on its own it is refused next for something else, whose fix this takes on too"
        for _ in range(LAND_FIXES_MAX_STEPS):
            try:
                # sized as run_sizing sizes it: a fix that turns the split optimiser on is checked with the optimiser's
                # split, not the design's own ("Let MERLIN find a split that lands" was marked as not clearing the
                # refusal and sized in 2 of 2, review/REVIEW_3.md C2)
                if inputs_only:
                    _validate(load_design(design_path, assump_path, _with(merged)))
                    landed = True
                    break
                from .optimization import apply_optimum
                sp, _note = apply_optimum(load_design(design_path, assump_path, _with(merged)))
                r2 = size_vehicle(sp, keep_history=False)
                if not getattr(r2, "converged", True):
                    # a sizing that returns without converging is not a landing: one came back diverged, 204,633 m long,
                    # and its button said nothing (review/REVIEW_6.md C2)
                    after = DIVERGED + str(getattr(r2, "status", "") or "")
                    break
                # what it sizes may still break a check: "checked: it sizes" on a vehicle at lift-off T/W 0.65 read as
                # "this works" (review/REVIEW_19.md B3)
                left = sorted({i.code for i in (getattr(r2, "issues", None) or []) if getattr(i, "level", "") == "ERROR"})
                landed = True
                break
            except (SizingError, ConfigError, InputError, ValueError) as ex2:
                after = str(ex2)
                # the next fix of the same family, the one with the same label first ("No power cycle" for the next
                # stage too, not its first offer): two unknown cycles gave "No power cycle" with stage 2 set to a gas
                # generator, because a path not yet set read as None and None was taken as set (review/REVIEW_9.md B9)
                cands = [o2 for o2 in (getattr(ex2, "options", None) or []) if isinstance(o2, dict)
                         and _changes(o2) and {_fix_family(p) for p in _changes(o2)} <= fam
                         and any(p not in merged or merged[p] != v for p, v in _changes(o2).items())]
                o2 = next((c for c in cands if c.get("label") == o.get("label")), cands[0] if cands else None)
                if (not o2 and crossed is None and not inputs_only and not after.startswith(DIVERGED)
                        and not (message and after[:60] == str(message)[:60])
                        and time.time() - t0 < LAND_FIXES_CROSS_BUDGET_S):
                    # it clears this refusal and meets another: that one's first fix is taken on, once. Falcon 9 with a
                    # frozen stage 1 offered "Unfreeze stage 1", refused next because its landing did not settle, and
                    # "Use 8.5 % of the ascent propellant" then sized (review/REVIEW_30.md D1, case 51)
                    # with the put-backs run_sizing adds to that refusal: Falcon Heavy's unfreeze met a 4,713 s ascent
                    # whose only fix, putting back the user's stage-1 tank change, was added by _put_back and so was
                    # never seen here (review/REVIEW_33.md F5)
                    nxt = _put_back(design_path, overrides, getattr(ex2, "field", None), getattr(ex2, "options", None),
                                    getattr(ex2, "fields", None)) or []
                    o2 = next((c for c in nxt if isinstance(c, dict) and _changes(c)
                               and not (set(_changes(c)) & set(merged))), None)
                    if o2:
                        crossed, before_cross = o2.get("label", "its fix"), (dict(merged), after, last)
                        merged.update(_changes(o2))
                        last = o2
                        continue
                    break
                if not o2 or time.time() - t0 > LAND_FIXES_BUDGET_S:
                    break
                merged.update(_changes(o2))
                last = last_fam = o2
        sized_words = ok_words + (f", but still breaks {', '.join(left)}" if left else "")
        if crossed is not None and not landed:
            # the step across did not land either: offered as it was, with what it met on its own
            (merged, after, last), crossed = before_cross, None
        if (not landed and after is not None and not inputs_only and overrides and not after.startswith(DIVERGED)
                and not (message and after[:60] == str(message)[:60]) and time.time() - t0 < LAND_FIXES_CROSS_BUDGET_S):
            # last, one of the user's own changes undone with it: Falcon Heavy's "Unfreeze stage 1" met a 4,713 s
            # ascent, whose engine fix met a third refusal, and the unfreeze sized with the user's stage-1 tank change
            # undone (review/REVIEW_33.md F5)
            for parent, keys, sets in _undo_groups(design_path, overrides):
                if set(keys) & set(merged) or time.time() - t0 > LAND_FIXES_CROSS_BUDGET_S:
                    continue
                if any(k in merged and merged[k] != v for k, v in sets.items()):
                    # it would put back the very input this fix sets: "Lower the thrust to 613 N each, then put back
                    # every booster input you changed" applied 8,661 kN (review/REVIEW_38.md C2)
                    continue
                try:
                    from .optimization import apply_optimum
                    sp, _note = apply_optimum(load_design(design_path, assump_path, _with(
                        merged, {k: v for k, v in overrides.items() if k not in keys})))
                    r2 = size_vehicle(sp, keep_history=False)
                except Exception:                        # noqa: BLE001 - this undo does not land it either
                    continue
                if not getattr(r2, "converged", True):
                    continue
                left = sorted({i.code for i in (r2.issues or []) if getattr(i, "level", "") == "ERROR"})
                merged = dict(merged, **sets)
                landed, crossed = True, f"undo your change to {parent}"
                sized_words = ok_words + (f", but still breaks {', '.join(left)}" if left else "")
                break
        if (landed and "TWLIFT" in left and r2 is not None and not inputs_only
                and time.time() - t0 < LAND_FIXES_CROSS_BUDGET_S):
            # it sizes but cannot lift off: the shipped Falcon Heavy, all frozen, offered a plain "Unfreeze stage 1",
            # which sized to a lift-off T/W of 0.98 (review/REVIEW_34.md F5). The lift-off fix is taken on with it,
            # when the two together size and lift off
            tw_iss = next((i for i in (r2.issues or []) if getattr(i, "code", "") == "TWLIFT"), None)
            for o3 in (getattr(tw_iss, "options", None) or []):
                c3 = _changes(o3) if isinstance(o3, dict) else {}
                if not c3 or set(c3) & set(merged) or time.time() - t0 > LAND_FIXES_CROSS_BUDGET_S:
                    continue
                try:
                    from .optimization import apply_optimum
                    sp, _note = apply_optimum(load_design(design_path, assump_path, _with(dict(merged, **c3))))
                    r3 = size_vehicle(sp, keep_history=False)
                except Exception:                        # noqa: BLE001 - this one does not land it
                    continue
                if not getattr(r3, "converged", True):
                    continue
                left3 = sorted({i.code for i in (r3.issues or []) if getattr(i, "level", "") == "ERROR"})
                if "TWLIFT" in left3:
                    continue
                lab3 = o3.get("label", "its lift-off fix")
                if crossed is None:
                    why_cross = "on its own it sizes but cannot lift off, so the lift-off fix is taken on too"
                else:
                    # after a step across: "Unfreeze stage 1, then undo your change to stages[0].tank" sized at a
                    # lift-off T/W of 0.98 (review/REVIEW_35.md, F5 on round 34's case 5)
                    lab3 = f"{crossed}, and {lab3[:1].lower()}{lab3[1:]}"
                    why_cross += "; it then sizes but cannot lift off, so the lift-off fix is taken on too"
                merged, left, crossed = dict(merged, **c3), left3, lab3
                break
        sized_words = ok_words + (f", but still breaks {', '.join(left)}" if left else "")
        if landed and crossed is not None:
            out.append(dict({k: v for k, v in o.items() if k not in ("path", "value")}, set=merged,
                            # the first offer's label, unless the chain took its own input further: "Lower the thrust
                            # to 613 N each" set 8,661 kN (review/REVIEW_38.md C2), so the last such offer names it
                            label=f"{((last_fam or o) if any(merged.get(k) != v for k, v in ch.items()) else o).get('label', 'Fix it')}"
                                  f", then {crossed[:1].lower()}{crossed[1:]}",
                            # the first step's own figures are with the user's changes: after "put back every booster
                            # input you changed" its "a thrust of 21 N each" was no longer so (review/REVIEW_39.md C2b)
                            note=(o.get("note") or "") + (" (with your changes, before they are put back)" if o.get("note")
                                  and crossed.lower().startswith(("put back", "undo")) else "")
                                 + ("; " if o.get("note") else "") + why_cross + "; changes "
                                 + ", ".join(sorted(merged)) + f"; checked: it {sized_words}"))
        elif landed and merged == ch:
            out.append(_noted(o, f"checked: it {sized_words}"))
        elif landed and merged != ch and set(merged) == set(ch) and len(merged) == 1:
            # the same input again, further: one fix, labelled with the value it now sets (the last offer's label)
            (p, v), = merged.items()
            out.append(dict({k: x for k, x in o.items() if k != "set"}, path=p, value=v,
                            label=(last or o).get("label", o.get("label")),
                            note=(o.get("note") or "") + ("; " if o.get("note") else "") + f"checked: it {sized_words}"))
        elif landed and merged != ch:
            extra = len(merged) - len(ch)
            out.append(dict({k: v for k, v in o.items() if k not in ("path", "value")}, set=merged,
                            label=f"{o.get('label', 'Fix it')} " + (f"(and {extra} more like it{so_that})"
                                                                    if extra else f"(taken further{so_that})"),
                            note=(o.get("note") or "") + ("; " if o.get("note") else "") +
                                 "changes " + ", ".join(sorted(merged))
                                 + (f"; checked: it {sized_words}" if inputs_only or left or H else "")))
        elif after is not None and message and after[:60] == str(message)[:60]:
            # sized, and refused again in the same words: it does not clear this on its own, so it goes last and says so
            out.append(dict(o, unlanded=True, note=(o.get("note") or "") + ("; " if o.get("note") else "") +
                            "checked: on its own this does not clear the refusal"))
        elif after is not None:
            then = (("checked: " if after.startswith(DIVERGED) else
                     "checked: this clears it, and the design is then refused for something else: ")
                    + after[:160].rstrip() + ("..." if len(after) > 160 else ""))
            if merged != ch:            # it took others of its family on to get there: one button for all of them
                extra = len(merged) - len(ch)
                # taken further on the same input: the label is the last offer's, which names the value the button
                # sets ("Shorten the booster burn to 108 s" set 144 s, review/REVIEW_3.md B2)
                base = (last or o).get("label", o.get("label", "Fix it")) if not extra else o.get("label", "Fix it")
                out.append(dict({k: v for k, v in o.items() if k not in ("path", "value")}, set=merged,
                                label=f"{base} " + (f"(and {extra} more like it)" if extra else "(taken further)"),
                                note=(o.get("note") or "") + ("; " if o.get("note") else "") + "changes "
                                     + ", ".join(sorted(merged)) + "; " + then))
            else:
                out.append(dict(o, note=(o.get("note") or "") + ("; " if o.get("note") else "") + then))
            out[-1]["refused"] = True          # it does not size either: read by the undo-first rule in run_sizing
        else:
            out.append(o)
    out = [o for o in out if not (isinstance(o, dict) and o.get("unlanded"))] + \
          [o for o in out if isinstance(o, dict) and o.get("unlanded")]
    seen, uniq = [], []                # two fixes that came to change the same inputs the same way are one button
    for o in out:
        key = sorted(_changes(o).items(), key=str) if isinstance(o, dict) and _changes(o) else None
        if key is not None and key in seen:
            continue
        if key is not None:
            seen.append(key)
        uniq.append(o)
    return uniq


def _land_with_searches(design_path, assump_path, overrides, options, message, held=None):
    """`_land_fixes` for a refusal whose split search is worth flying before it is offered: the other fixes first,
    within their budget, then each search, flown (a minute or more each). "Let MERLIN find a split that lands" was offered
    unchecked on a landing stage 1 and refused again for the same reason after 60 s (review/REVIEW_36.md R2); the owner
    accepts the time (2026-12-29). The searches that land go first, the rest after the other fixes."""
    opts = list(options or [])
    is_search = [isinstance(o, dict) and bool(_changes(o))
                 and _flies_every_split(design_path, assump_path, overrides, _changes(o)) for o in opts]
    rest = _land_fixes(design_path, assump_path, overrides, [o for o, s in zip(opts, is_search) if not s], message,
                       held=held)
    found = _land_fixes(design_path, assump_path, overrides, [o for o, s in zip(opts, is_search) if s], message,
                        held=held, fly_searches=True) if any(is_search) else []
    good = [o for o in found if not (o.get("refused") or o.get("unlanded"))]
    return good + list(rest or []) + [o for o in found if o not in good]


def _closes_recovery(message) -> bool:
    """A landing stage that does not close from this split (recovery.size): its split search is flown before it is
    offered."""
    return str(message or "").startswith("no vehicle closes with stage")


#: the time for sizing, with the split optimiser on, the fixes that sized at the held split: ASSUMED; the owner accepts
#: long sizings for optimised designs (2026-12-29). Epsilon's optimiser takes about 15 s (measured 2026-12-29)
HELD_CONFIRM_BUDGET_S = 240.0


def _confirm_held(design_path, assump_path, overrides, options):
    """Each fix that sized at the held split (`_land_fixes` with `held`), sized again as the button will size it, with
    the split optimiser on, while HELD_CONFIRM_BUDGET_S lasts. Its note says what that gave; one that is refused is
    flagged `refused`, and is dropped by run_sizing where another fix remains (review/REVIEW_36.md K1)."""
    from .optimization import apply_optimum
    t0, out = time.time(), []
    for o in options or []:
        note = (o.get("note") or "") if isinstance(o, dict) else ""
        if "sizes at the split that was sized" not in note or o.get("refused") or not _changes(o):
            out.append(o)
            continue
        if {"vehicle.optimise_dv_split", "vehicle.dv_fractions"} & set(_changes(o)):
            # it sets the split or the search itself, so it was sized as the button sizes it already
            out.append(dict(o, note=note.replace(" at the split that was sized", "")))
            continue
        if time.time() - t0 > HELD_CONFIRM_BUDGET_S:
            out.append(_noted(o, "not sized again with the split optimiser on: the time for it ran out"))
            continue
        try:
            sp, _n = apply_optimum(load_design(design_path, assump_path, dict(overrides or {}, **_changes(o))))
            r = size_vehicle(sp, keep_history=False)
            if not getattr(r, "converged", True):
                raise SizingError(DIVERGED + str(getattr(r, "status", "") or ""))
        except (SizingError, ConfigError, InputError, ValueError) as ex:
            out.append(dict(_noted(o, "sized again with the split optimiser on, as the button sizes it, it is refused: "
                                      + str(ex)[:160].rstrip() + ("..." if len(str(ex)) > 160 else "")), refused=True))
            continue
        left = sorted({i.code for i in (getattr(r, "issues", None) or []) if getattr(i, "level", "") == "ERROR"})
        out.append(_noted(o, "sized again with the split optimiser on, as the button sizes it: it sizes"
                             + (f", but still breaks {', '.join(left)}" if left else "")))
    return out


def control_issues(ctl) -> list:
    """Edberg & Costa's control rules of thumb that the design falls short of, as notes on the Checks tab and in the
    report. Ariane 64 fell short of three on the Stability tab while the Summary said nothing (review round 45, R2); as
    warnings they then flagged 16 of the 20 check vehicles that reach orbit, all of which fly (round 46, C1): this model
    steers with the core's gimbal alone in the worst-case gust, so they are pointers to the Stability tab, not verdicts."""
    out = []
    for c in (getattr(ctl, "checks", None) or []):
        if c.get("passed"):
            continue
        out.append({"level": "INFO", "code": "CONTROL", "field": None, "options": None,
                    "message": f"{c['rule']} is {c['value']}"
                               + (f" at {c['at']}" if str(c.get("at", "")).startswith("t =") else f" ({c['at']})")
                               + f", short of Edberg & Costa's rule of thumb, {c['limit']} ({c['source']}), in the "
                                 "worst-case gust. This model steers with the core's gimbal alone, with no booster "
                                 "steering or fins, and most of the real vehicles in the validation set fall short of it "
                                 "here too: a pointer to the Flight, Stability tab, not a verdict"})
    return out


def orbit_issue(oc, res) -> list:
    """The orbit check's miss as a line on the Checks tab, [] when the vehicle reaches its orbit or was not checked.
    The Summary said so and the issue list did not, so a sized Epsilon short of orbit carried no error
    (review/REVIEW_3.md C8). ERROR when the flight ends out of orbit, WARNING when it is in orbit but short; the fix is
    the Summary's: a split chosen by flying it."""
    if not oc or oc.get("reached") or oc.get("verdict") not in ("short", "suborbital", "no_ascent"):
        return []
    from . import trajectory as _tj, validation as _V
    short = oc["verdict"] == "short"
    all_frozen = any(i.code == "ALLFROZEN" for i in res.issues)
    # one open stage takes what the frozen ones leave, so there is no split to search: the offer was applied and came
    # back as a 9.4e9 kg "sized" vehicle (review/REVIEW_16.md B1)
    stages_ = list(getattr(res.spec, "stages", None) or [])
    all_frozen = all_frozen or (len(stages_) >= 2 and sum(1 for s in stages_ if not getattr(s, "frozen", None)) < 2)
    simulated = res.spec.mission.get("loss_model") == "simulated"
    weak = _tj.underpowered_stages(res)
    low_liftoff = not res.spec.mission.get("air_launch") and (res.liftoff_tw or 0.0) < 1.05
    field = None if all_frozen else "vehicle.dv_fractions"
    if weak or low_liftoff:
        # a stage too weak to fly is not cured by a split: the optimiser on the simulated flight was refused in 7 of 7
        # such results (review/REVIEW_4.md B4). The fix is its thrust
        opts = []
        for s in weak:
            st = res.spec.stages[s.index - 1]
            field = f"stages[{st.index - 1}].frozen.thrust_vac_N" if st.frozen else _V._thrust_field(st)
            opts += _upper_thrust_fix(st, s)
        up = list(opts)
        if low_liftoff:
            field = _V._thrust_field(res.spec.stages[0])
            lift = _V._twlift_fixes(res, res.spec.stages[0], 1.2) or []
            opts += lift
            a = next((o for o in up if _changes(o)), None)
            b = next((o for o in lift if _changes(o)), None)
            if a and b and not set(_changes(a)) & set(_changes(b)):
                # two causes, two buttons, and neither reached orbit alone (review/REVIEW_8.md): one for both, first
                lab = b["label"]
                opts.insert(0, {"label": f"{a['label']}, and {lab[:1].lower()}{lab[1:]}",
                                "set": dict(_changes(a), **_changes(b)),
                                "note": "the flight names both the upper stage and the lift-off as too weak; "
                                        "not sized before it is offered"})
    else:
        # beside the split search, the thrust of the weakest upper stage when it lights below UPPER_TW_FIX: where every
        # split leaves it too weak the search is refused and was the only offer (CZ-12, review/REVIEW_6.md B1)
        slow = sorted((s for s in res.stages[1:] if s.tw_ignition < UPPER_TW_FIX), key=lambda s: s.tw_ignition)[:1]
        more = [o for s in slow for o in _upper_thrust_fix(
            res.spec.stages[s.index - 1], s, f"stage {s.index} lights at a thrust-to-weight of {s.tw_ignition:.2f}, the "
                                             f"weakest above stage 1; more thrust there is the other way to a flight that "
                                             f"closes. Not sized before it is offered")]
        # the thrust fix first: on CZ-12 it reached orbit and the split search, listed first, was refused
        # (review/REVIEW_7.md C1)
        # with stage 1 on a typed engine thrust no split, and no T/W search, raises the lift-off thrust, and every split
        # flown on its own losses came out heavier: Soyuz with landing boosters or a landing core lifted off at sea-level
        # T/W 1.01-1.02 in every split tried, refused 4 of 4 with and without the T/W search (review/REVIEW_29.md N6,
        # measured 2026-12-27). Offered there only when nothing else is. Where stage 1 is sized by its T/W, the T/W
        # search goes with it (owner's suggestion, 2026-12-27), so the lift-off thrust can follow the split
        from .optimization import tw_stages as _tws
        try:
            tw_free = not (all_frozen or simulated) and 0 in _tws(res.spec)
        except AttributeError:                           # a stage with no propulsion block to read
            tw_free = False
        search = {"vehicle.optimise_dv_split": True, "mission.losses.model": "simulated"}
        if tw_free:
            search["vehicle.optimise_thrust_to_weight"] = True
        opts = more + ([] if (all_frozen or simulated or (more and not tw_free)) else [
            {"label": "Optimise the split" + (" and the thrust-to-weight" if tw_free else "")
                      + " on losses from the simulated flight", "set": search,
             "note": "every split the search tries is flown, so it can only settle on one that reaches orbit; slower: "
                     + ("with the thrust-to-weight searched too it took about 3 minutes on a four-stage vehicle and "
                        "ran past 10 on a three-stage one with strap-ons" if tw_free else
                        "about a minute on a three-stage vehicle")
                     + " (measured, review/REVIEW_31.md N1). Not sized before it is offered: it is refused when "
                       "every split it tries leaves a stage too weak to fly"}])  # REVIEW_5 B1: CZ-12 as shipped
        b_ = getattr(res.spec, "boosters", None)
        if tw_free and b_ is not None and int(getattr(b_, "n_total", 0) or 0) > 0 and opts and "set" in opts[-1] \
                and opts[-1]["set"].get("vehicle.optimise_thrust_to_weight"):
            # with strap-ons the T/W search ran past 10 minutes twice (review/REVIEW_32.md N1); the split alone reached
            # orbit on one of them in 164 s and was refused on the other in 120 s (measured 2026-12-28), so it goes first
            opts.insert(len(opts) - 1, {
                "label": "Optimise the split on losses from the simulated flight",
                "set": {"vehicle.optimise_dv_split": True, "mission.losses.model": "simulated"},
                "note": "every split the search tries is flown, so it can only settle on one that reaches orbit; with "
                        "strap-ons it took 2-3 minutes (measured, review/REVIEW_32.md N1), against more than 10 with the "
                        "thrust-to-weight searched too. Not sized before it is offered: it is refused when every split it "
                        "tries leaves a stage too weak to fly"})
    head = (oc.get("headline") or oc.get("status") or "").strip().rstrip(".")
    why = next((d for d in (oc.get("diagnosis") or []) if d.startswith("why it did not")), "")
    msg = ("Flown, it reaches orbit but not the one asked for. " if short
           else "Flown, the sized vehicle does not reach orbit. ") + head[:1].upper() + head[1:] + "." + \
          ((" " + why[:1].upper() + why[1:].rstrip(".") + ".") if why else "") + \
          " The mass closed on the delta-v budget; the Summary and the Trajectory analysis show the flight."
    if not opts:
        # stages 1-2 of three frozen: no split to search and no upper stage to strengthen, so the miss had nothing to
        # click while the TWLIFT fix, "Raise frozen stage 1's thrust", reached orbit (review/REVIEW_33.md, case 41)
        tw_ = next((i for i in res.issues if getattr(i, "code", "") == "TWLIFT" and getattr(i, "options", None)), None)
        if tw_ is not None:
            opts = [dict(o) for o in tw_.options if isinstance(o, dict) and _changes(o)]
            if opts and field is None:
                field = opts[0].get("path")
    return [{"level": "WARNING" if short else "ERROR", "code": "ORBITMISS", "message": msg,
             "field": field, "options": opts or None}]


#: the ignition thrust-to-weight the ORBITMISS fix gives an underpowered upper stage: ASSUMED, above the simulated
#: ascent's UNDERPOWERED_TW with room to spare. Not checked by sizing before it is offered; its note says so
UPPER_TW_FIX = 0.5


def _upper_thrust_fix(st, s, why=None) -> list:
    """More thrust for an upper stage too weak to fly, in the input that sets its thrust. A frozen stage is offered more
    of its frozen thrust, or to be unfrozen, as stage 1 is (review/REVIEW_5.md B2); a solid stage's thrust follows its
    grain, so it gets none."""
    j = st.index - 1
    note = why or (f"it lights at a thrust-to-weight of {s.tw_ignition:.2f} and burns {s.burn_time_s / 60.0:.0f} minutes, "
                   f"and the simulated flight falls faster than it gains speed; not sized before it is offered")
    if st.frozen:
        out = []
        F0 = float(st.frozen.get("thrust_vac_N") or 0.0)
        if F0 > 0 and s.tw_ignition > 0:
            F = round(F0 * UPPER_TW_FIX / s.tw_ignition, -3)
            out.append({"label": f"Raise frozen stage {st.index}'s thrust to {F / 1e3:,.0f} kN",
                        "path": f"stages[{j}].frozen.thrust_vac_N", "value": F,
                        "note": note + f"; for an ignition T/W of about {UPPER_TW_FIX:.2f}"})
        e = getattr(st, "engine", None)
        n_e = int(getattr(e, "n_engines", 0) or 0) if e is not None else 0
        if (e is not None and getattr(e, "tw_ignition", None) is None and getattr(e, "thrust_vac_per_engine_N", None)
                and F0 > 0 and n_e > 0 and s.tw_ignition > 0):
            # a stage that sets its thrust per engine was offered the plain unfreeze, which went back to the same
            # thrust: 0 of 4 reached orbit (review/REVIEW_7.md B1). Each engine gets the thrust that lights the
            # frozen stage at UPPER_TW_FIX
            Fe = round(F0 * UPPER_TW_FIX / s.tw_ignition / n_e, -3)
            out.append({"label": f"Unfreeze stage {st.index} and raise each engine to {Fe / 1e3:,.0f} kN",
                        "set": {f"stages[{j}].frozen.enabled": False,
                                f"stages[{j}].engine.thrust_vac_per_engine_N": Fe},
                        "note": f"{n_e} engine{'s' if n_e > 1 else ''} giving the frozen stage an ignition T/W of about "
                                f"{UPPER_TW_FIX:.2f}; unfrozen, the stage is re-sized, so its T/W moves. Not sized before "
                                f"it is offered"})
        elif e is not None and getattr(e, "tw_ignition", None) is not None and e.tw_ignition < UPPER_TW_FIX:
            # unfrozen, it is sized to its own ignition T/W, the one that left it too weak: 3 of 3 stayed no_ascent
            # (review/REVIEW_6.md B2), so the button sets that T/W as well
            out.append({"label": f"Unfreeze stage {st.index} and light it at a T/W of {UPPER_TW_FIX:.2f}",
                        "set": {f"stages[{j}].frozen.enabled": False,
                                f"stages[{j}].engine.thrust_to_weight_ignition": UPPER_TW_FIX},
                        "note": f"its own ignition T/W is {e.tw_ignition:.2f}, which is what left it too weak; "
                                f"not sized before it is offered"})
        else:
            out.append({"label": f"Unfreeze stage {st.index}", "path": f"stages[{j}].frozen.enabled", "value": False,
                        "note": "its thrust is then sized to its own ignition T/W"})
        return out
    if st.is_solid:
        return []
    e = st.engine
    if getattr(e, "db_entry", None):
        # the database engine's name stays on the result; say that this is no longer that engine (REVIEW_5 C2)
        note += f"; that is more than the {e.db_entry} gives, so it is a different engine"
    if e.tw_ignition is not None:
        return [{"label": f"Light stage {st.index} at a T/W of {UPPER_TW_FIX:.2f}",
                 "path": f"stages[{j}].engine.thrust_to_weight_ignition", "value": UPPER_TW_FIX, "note": note}]
    if e.thrust_vac_per_engine_N and s.tw_ignition > 0:
        F = round(e.thrust_vac_per_engine_N * UPPER_TW_FIX / s.tw_ignition, -3)
        return [{"label": f"Raise each stage-{st.index} engine to {F / 1e3:,.0f} kN",
                 "path": f"stages[{j}].engine.thrust_vac_per_engine_N", "value": F,
                 "note": note + f"; for an ignition T/W of about {UPPER_TW_FIX:.2f}"}]
    return []


#: tries at a diameter that brings a too-long stage or booster under its length limit (each one a sizing)
WIDEN_TRIES = 6
#: seconds the search may take, spent only when a part is over its limit. Its own budget, not LAND_FIXES_BUDGET_S: one
#: sizing of examples/example_boosters.yaml with its split optimiser on took 20 s (measured 2026-12-24)
WIDEN_BUDGET_S = 40.0


def _part_length(res, code, j):
    """The length a STAGELEN / BOOSTLEN check measures, and the part of it that shrinks as the part widens."""
    if code == "BOOSTLEN":
        b = res.boosters
        nose = (getattr(res.spec.boosters, "nose_length_over_D", 0.0) or 0.0) * b.diameter_m
        return b.length_m, max(b.length_m - nose, 1e-3)
    s = res.stages[j]
    tanks = sum(g.length for g in s.layout if any(w in getattr(g, "name", "").lower() for w in ("tank", "casing"))) \
        or s.length_m
    return s.length_m, tanks


def _widen_fixes(design_path, assump_path, overrides, issues, res):
    """A stage or booster over its length limit (STAGELEN, BOOSTLEN) is also offered a wider diameter that fits,
    found by sizing: the cylinder's length goes as 1/D^2 for the same volume, so each try widens by the square root of
    the length to lose, and is sized again. Offered only once a sizing fits, within WIDEN_BUDGET_S. A stage is sized as
    run_sizing sizes it (with the split optimiser if the design uses it), since its length follows its delta-v; a
    booster's propellant is an input, so its length does not, and it is sized on the design's own split, which is
    faster. Added 2026-12-24 with the booster length limit."""
    import math
    from .optimization import apply_optimum
    t0 = time.time()
    for it in issues:
        code = it.get("code")
        if code not in ("STAGELEN", "BOOSTLEN") or time.time() - t0 > WIDEN_BUDGET_S:
            continue
        if code == "STAGELEN":
            j = int(str(it.get("field", "")).split("[")[1].split("]")[0])
            dpath, lim, D = f"stages[{j}].diameter_m", res.spec.stages[j].max_length_m, res.spec.stages[j].diameter_m
            what = f"stage {j + 1}"
        else:
            j, dpath, lim, D = None, "boosters.diameter_m", res.spec.boosters.max_length_m, res.spec.boosters.diameter_m
            what = "each booster"
        L, Lvar = _part_length(res, code, j)
        if not (lim and D and L > lim):
            continue
        fit, why, L0, best = None, None, L, (L, D)
        for _ in range(WIDEN_TRIES):
            if time.time() - t0 > WIDEN_BUDGET_S:
                why = "the time for the search ran out"
                break
            if Lvar <= L - lim:
                why = f"at {D:.2f} m the domes take up the length and no barrel is left to shorten"
                break
            D = math.ceil(D * math.sqrt(Lvar / (Lvar - (L - lim))) * 1.01 * 100) / 100
            try:
                sp = load_design(design_path, assump_path, dict(overrides or {}, **{dpath: D}))
                if code == "STAGELEN":
                    sp, _n = apply_optimum(sp)
                r2 = size_vehicle(sp, keep_history=False)
            except (SizingError, ConfigError, InputError, ValueError) as ex:
                msg = _re.sub(r"^infeasible design at iteration \d+: ", "", str(ex))
                why = f"at {D:.2f} m it does not size ({msg.split('. ')[0][:160]})"
                break
            if not getattr(r2, "converged", True):
                why = f"at {D:.2f} m the sizing does not converge"
                break
            Lprev = L
            L, Lvar = _part_length(r2, code, j)
            if L < best[0]:
                best = (L, D)
            if L >= Lprev:
                # a solid stage of the smallsat example: at 1.30 m its casing was 0.53 m shorter but its skirts and the
                # interstage to a narrower stage above grew more (measured 2026-12-25)
                why = (f"the shortest was {best[0]:.2f} m, at {best[1]:.2f} m wide; wider than that it grows again"
                       + (", as the skirts and the interstage grow with the diameter faster than the "
                          + ("motor casing" if res.stages[j].is_solid else "tanks") + " shorten"
                          if code == "STAGELEN" else ""))
                break
            if L <= lim:
                fit = (D, L, r2.glom_kg if code == "STAGELEN" else None)
                break
        if fit:
            it["options"] = list(it.get("options") or []) + [_noted(
                {"label": f"Widen {what} to {fit[0]:.2f} m", "path": dpath, "value": fit[0]},
                f"checked: {what} is then {fit[1]:.2f} m long"
                + (f" and the vehicle {fit[2] / 1e3:,.1f} t at lift-off" if fit[2] else "; a wider booster is heavier"))]
        else:
            # said rather than left out: on H-IIA's stage 1 cut to 70 % the domes left no barrel at 6.58 m and nothing
            # said why "Widen" was missing (review/REVIEW_9.md B8)
            it["message"] += (f". No wider {'stage' if code == 'STAGELEN' else 'booster'} was found that fits: "
                              + (why or f"{WIDEN_TRIES} widths were tried and the best was {L:.2f} m long, from {L0:.2f} m"))


#: the time the lift-off thrust fix may take to be checked by sizing, on top of the sizing itself
TWLIFT_CHECK_BUDGET_S = 60.0


def _twlift_checked(design_path, assump_path, overrides, issues, res):
    """The lift-off T/W fix scales the thrust by the shortfall at today's lift-off mass, and stronger engines weigh
    more: on Delta IV Heavy the offer "for a lift-off T/W of about 1.15" sized at 1.12 (review/REVIEW_29.md N2). Here,
    for the result the page shows (not inside a search, where it would multiply), the offer is sized; if it falls short
    the thrust is interpolated between the design's and the offer's once and sized again, and the note says what the
    sizing gave."""
    from .optimization import apply_optimum
    t0 = time.time()
    tw_min = float((res.spec.constraints or {}).get("min_tw_liftoff", 1.0))
    tw0 = res.stages[0].tw_ignition

    def tw_at(path, F):
        sp = load_design(design_path, assump_path, dict(overrides or {}, **{path: F}))
        sp, _n = apply_optimum(sp)
        r = size_vehicle(sp, keep_history=False)
        return r.stages[0].tw_ignition if getattr(r, "converged", True) else None

    for it in issues:
        if it.get("code") != "TWLIFT":
            continue
        for o in it.get("options") or []:
            path = o.get("path") or ""
            thrust = (re.fullmatch(r"stages\[0\]\.engine\.thrust_vac_per_engine_N", path)
                      or path == "boosters.thrust_vac_each_N") and isinstance(o.get("value"), (int, float))
            if not thrust and _changes(o):
                # the stage's own T/W sets its thrust, so the offer is sized once and the lift-off it gives is said: these
                # were the only TWLIFT options with no check note (review/REVIEW_32.md N2). So are a frozen stage's
                # thrust and its unfreeze, which had none either (review/REVIEW_33.md F2)
                if time.time() - t0 > TWLIFT_CHECK_BUDGET_S:
                    o["note"] = (o.get("note") + "; " if o.get("note") else "") + "not checked: the time for checking ran out"
                    continue
                try:
                    sp = load_design(design_path, assump_path, dict(overrides or {}, **_changes(o)))
                    sp, _n = apply_optimum(sp)
                    r = size_vehicle(sp, keep_history=False)
                except (SizingError, ConfigError, InputError, ValueError) as ex:
                    o["note"] = ((o.get("note") + "; " if o.get("note") else "") + "checked: sized with it, the design is "
                                 "refused: " + str(ex)[:140].rstrip() + ("..." if len(str(ex)) > 140 else ""))
                    o["refused"] = True          # the words without the flag kept it offered (review/REVIEW_37.md R3)
                    continue
                if not getattr(r, "converged", True):
                    o["note"] = (o.get("note") + "; " if o.get("note") else "") + "checked: sized with it, it does not converge"
                    o["refused"] = True
                    continue
                tw1 = float(r.liftoff_tw or r.stages[0].tw_ignition)
                o["note"] = (f"checked: sized with it, the vehicle lifts off at T/W {tw1:.2f}"
                             + ("" if tw1 >= tw_min - 5e-3 else f", still below the minimum of {tw_min:g}"))
                continue
            if not (re.fullmatch(r"stages\[0\]\.engine\.thrust_vac_per_engine_N", path)
                    or path == "boosters.thrust_vac_each_N") or not isinstance(o.get("value"), (int, float)):
                continue
            if time.time() - t0 > TWLIFT_CHECK_BUDGET_S:
                # the note promised "about" a T/W the sizing never gave (review/REVIEW_30.md D3): say it is unchecked
                o["note"] = (o.get("note") + "; " if o.get("note") else "") + "not checked: the time for checking ran out"
                continue
            F = float(o["value"])
            if path == "boosters.thrust_vac_each_N":
                F0 = float(res.spec.boosters.thrust_vac_each_N)
            else:
                F0 = float(res.spec.stages[0].engine.thrust_vac_per_engine_N)
            try:
                tw1 = tw_at(path, F)
            except (SizingError, ConfigError, InputError, ValueError) as ex:
                # said, not left silent: the note promised "about" a T/W (review/REVIEW_31.md N3)
                o["note"] = ((o.get("note") + "; " if o.get("note") else "") + "checked: sized with it, the design is "
                             "refused: " + str(ex)[:140].rstrip() + ("..." if len(str(ex)) > 140 else ""))
                continue
            if tw1 is None:
                o["note"] = (o.get("note") + "; " if o.get("note") else "") + "checked: sized with it, it does not converge"
                continue
            Fa, twa = F0, tw0
            # secant steps between the last two sizings, up to three: one step reached 1.71 against a minimum of 1.8 on
            # Ariane 5 (review/REVIEW_30.md D3). A step that is refused keeps the last sizing that was not: one refused
            # step threw away Ariane 5's first sizing at 1.60 and left the option unchecked (review/REVIEW_31.md N3)
            for _step in range(3):
                if not (twa < tw1 < tw_min and time.time() - t0 < TWLIFT_CHECK_BUDGET_S):
                    break
                from .validation import TWLIFT_HEADROOM
                F2 = math.ceil((Fa + (F - Fa) * (TWLIFT_HEADROOM * tw_min - twa) / (tw1 - twa)) / 1e3) * 1e3
                try:
                    tw2 = tw_at(path, F2)
                except (SizingError, ConfigError, InputError, ValueError):
                    break
                if tw2 is None or tw2 <= tw1:
                    break
                Fa, twa, F, tw1 = F, tw1, F2, tw2
            o["value"] = F
            o["label"] = re.sub(r"[\d,]+ kN", f"{F / 1e3:,.0f} kN", o.get("label", ""), count=1)
            o["note"] = (f"checked: sized with it, the vehicle lifts off at T/W {tw1:.2f}"
                         + ("" if tw1 >= tw_min else f", still below the minimum of {tw_min:g}"))


#: seconds the ORBITMISS thrust fixes may take to be sized and flown (a flight is about 2 s; the sizing is most of it)
ORBIT_FIX_CHECK_BUDGET_S = 60.0


def _say_still_misses(issues) -> None:
    """On a vehicle that misses its orbit, the fixes of its other issues said nothing about the flight: "Raise the limit
    to 141.3 m" and "Widen stage 1 to 10.00 m" on a Saturn V short of orbit, both still short (review round 41, F2). A
    fix that only moves a limit leaves the vehicle as it is, so it still misses; any other that was not flown says so."""
    if not any(i.get("code") == "ORBITMISS" for i in issues):
        return
    for it in issues:
        if it.get("code") == "ORBITMISS":
            continue
        for k, o in enumerate(it.get("options") or []):
            if not isinstance(o, dict) or "flown with it" in (o.get("note") or "") or "misses its orbit" in (o.get("note") or ""):
                continue
            ch = _changes(o)
            if not ch:
                continue
            nt = (o.get("note") or "").rstrip("; ")
            if all(re.search(r"(^|\.)max_[a-z_]*length_m$", p) for p in ch):
                add = "it moves the limit only, so the vehicle is as it is and still misses its orbit (ORBITMISS)"
            else:
                add = "the vehicle as it is misses its orbit (ORBITMISS), and this fix was not flown"
            it["options"][k] = dict(o, note=f"{nt}; {add}" if nt else add)


def _flown_fixes(design_path, assump_path, overrides, options, root="", mark=True):
    """Each fix whose note says it sizes, sized and flown within ORBIT_FIX_CHECK_BUDGET_S: its note then says whether it
    reaches orbit, and the ones that do go first. For fixes of a sized result that misses its orbit, and for the fixes
    of a sizing refusal: Epsilon's and Minotaur I's width fixes said "it sizes" over vehicles that came back down, 7 of 7
    (review/REVIEW_37.md K2)."""
    from . import trajectory as _tj
    from .optimization import apply_optimum
    t0, good, rest = time.time(), [], []
    for o in options or []:
        ch = _changes(o) if isinstance(o, dict) else {}
        nt = o.get("note") or "" if isinstance(o, dict) else ""
        # every fix that sizes, chained ones too, whose notes say "checked: it sizes, but ..." after other words: those
        # went unflown and never said they still miss (review/REVIEW_36.md R1)
        if not ch or "checked: it sizes" not in nt or "flown with it" in nt or o.get("refused"):
            rest.append(o)
            continue
        if time.time() - t0 > ORBIT_FIX_CHECK_BUDGET_S:
            # said, so that "it sizes" is not read as "it reaches orbit" (review/REVIEW_37.md K2)
            rest.append(dict(o, note=nt + "; not flown: the time for flying the fixes ran out"))
            continue
        try:
            sp, _n = apply_optimum(load_design(design_path, assump_path, dict(overrides or {}, **ch)))
            oc = _tj.orbit_check(size_vehicle(sp, keep_history=False), None, root=root) or {}
        except Exception:                                # noqa: BLE001 - unflown, its note stays as it was
            rest.append(o)
            continue
        if oc.get("reached"):
            good.append(dict(o, note=o["note"] + "; flown with it, it reaches orbit"))
        else:
            v = {"short": "in orbit but short of the one asked for", "suborbital": "not in orbit: it comes back down",
                 "no_ascent": "the ascent does not close", "not_checked": "the sizing does not converge"}.get(
                oc.get("verdict"), "the flight could not be checked")
            # `mark`: on a refusal the fix still clears it, so it only says what the flight gave (Delta IV Heavy's undo,
            # whose shipped design misses its orbit too, was otherwise taken as not clearing the refusal)
            rest.append(dict(o, note=o["note"] + f"; flown with it, it still misses: {v}", **({"unlanded": True} if mark else {})))
    return good + rest


def _orbitmiss_checked(design_path, assump_path, overrides, issues, root="", res=None):
    """The thrust fixes under ORBITMISS were "not sized before it is offered", and in four cases in each of three rounds
    they sized and still did not reach orbit: Soyuz with its boosters landing, Ariane 5 sent to a polar GEO from
    Ireland, Atlas V with one solid (review/REVIEW_32.md N4). Doubling the offered thrust, and the split search, did not
    reach orbit either (measured 2026-12-28). Each fix that changes inputs, other than the split search (minutes, not
    seconds), is sized and flown within ORBIT_FIX_CHECK_BUDGET_S, and its note says what the flight gave. Where none
    reaches orbit and the user changed the design, undoing those changes is offered first, as for a refusal."""
    from . import trajectory as _tj
    from .optimization import apply_optimum
    t0 = time.time()
    for it in issues:
        if it.get("code") != "ORBITMISS" or it.get("level") != "ERROR":
            continue
        checked, reached = 0, 0
        for o in it.get("options") or []:
            ch = _changes(o)
            if not ch or "vehicle.optimise_dv_split" in ch:
                continue
            note = re.sub(r"[;.]? ?[Nn]ot sized before it is offered", "", o.get("note") or "").strip().rstrip(";.")
            if time.time() - t0 > ORBIT_FIX_CHECK_BUDGET_S:
                o["note"] = (note + "; " if note else "") + "not checked: the time for checking ran out"
                continue
            try:
                sp, _n = apply_optimum(load_design(design_path, assump_path, dict(overrides or {}, **ch)))
                r = size_vehicle(sp, keep_history=False)
            except (SizingError, ConfigError, InputError, ValueError) as ex:
                o["note"] = ((note + "; " if note else "") + "checked: sized with it, the design is refused: "
                             + str(ex)[:140].rstrip() + ("..." if len(str(ex)) > 140 else ""))
                o["refused"] = True
                checked += 1
                continue
            oc = _tj.orbit_check(r, None, root=root) or {}
            checked += 1
            if oc.get("reached"):
                reached += 1
                o["note"] = (note + "; " if note else "") + "checked: sized and flown with it, it reaches orbit"
            else:
                v = {"short": "in orbit but short of the one asked for", "suborbital": "not in orbit: it comes back down",
                     "no_ascent": "the ascent does not close", "not_checked": "the sizing does not converge"}.get(
                    oc.get("verdict"), "the flight could not be checked")
                o["note"] = (note + "; " if note else "") + f"checked: sized and flown with it, it still misses: {v}"
                o["unlanded"] = True
        if not reached and overrides and (checked or it.get("options")):
            # also where the split search was the only offer: Soyuz landing stage 1 at 5 % had nothing that reached
            # orbit, and the undo did (review/REVIEW_33.md, case 31). Each undo is flown too, within the same budget:
            # sized only, its note did not say whether it reaches orbit (6 of 11 did)
            undo = _undo_fixes(design_path, assump_path, overrides,
                               same_as_kg=getattr(res, "glom_kg", None) if res is not None else None) or []
            same = []
            for o in undo:
                if time.time() - t0 > ORBIT_FIX_CHECK_BUDGET_S:
                    break
                try:
                    sp, _n = apply_optimum(load_design(design_path, assump_path,
                                                       dict({k: v for k, v in overrides.items()}, **_changes(o))))
                    r_u = size_vehicle(sp, keep_history=False)
                    oc = _tj.orbit_check(r_u, None, root=root) or {}
                except Exception:                        # noqa: BLE001 - unflown, its note stays as it was
                    continue
                if res is not None and not oc.get("reached") and abs(r_u.glom_kg - res.glom_kg) < 1.0:
                    # undoing Ariane 5's launch-site name, with its latitude stated, sized the same 840.7 t and missed
                    # the same way (review/REVIEW_33.md, case 3): a button that changes nothing is not offered
                    same.append(o)
                    continue
                o["note"] = (o.get("note") or "") + ("; flown, it reaches orbit" if oc.get("reached")
                                                     else "; flown, it does not reach orbit either")
            undo = [o for o in undo if o not in same]
            if undo:
                it["options"] = undo + list(it.get("options") or [])


def run_sizing(design_path, assump_path, overrides, workdir, token, studies=(), n_mc=200):
    """Size a design with overrides, run whichever analyses were asked for, and remember it all under `token`."""
    from .run_watch import phase, held
    phase("waiting for the sizing before it to finish")
    with held(_LOCK):
        phase("reading the design")
        outdir = os.path.join(workdir, token)
        if token in _STATE:
            # a token used again (an API caller's): this run's figures go to a folder of their own, so one that is
            # stopped or refused leaves the earlier result's figures as they were (review/REVIEW_37.md J2)
            outdir = os.path.join(workdir, f"{token}-{os.urandom(3).hex()}")
        try:
            spec = load_design(design_path, assump_path, overrides or None)
        except (ConfigError, InputError) as ex:
            # a refusal of the inputs themselves (a strap-on thrust outside its burn range, a latitude past the pole)
            # has its fixes checked too: they are sized as any other
            ex.options = _put_back(design_path, overrides, getattr(ex, "field", None), getattr(ex, "options", None),
                                   getattr(ex, "fields", None))
            if getattr(ex, "options", None):
                ex.options = _land_fixes(design_path, assump_path, overrides, ex.options, str(ex))
                if _none_land(ex.options):
                    # every fix is refused again, for this or for something else: Falcon Heavy with two typing errors
                    # was a dead end (review/REVIEW_30.md D1); undoing the user's own changes is offered first
                    ex.options = (_undo_fixes(design_path, assump_path, overrides) or []) + list(ex.options)
            if not getattr(ex, "options", None):
                ex.options = _undo_fixes(design_path, assump_path, overrides) or None
            if ex.options:
                # sized is not flown, on a refusal of the inputs too: Ariane 62, Ariane 5 at lift-off T/W 0.42 and
                # Falcon Heavy's undo said "it sizes" over vehicles that miss their orbit (review/REVIEW_38.md K2b)
                phase("flying the fixes that size")
                ex.options = _flown_fixes(design_path, assump_path, overrides, ex.options,
                                          root=os.path.dirname(os.path.abspath(design_path)), mark=False)
            raise
        # If the design asks to be optimised, the allocation is replaced BEFORE sizing, so everything
        # downstream - mass, geometry, loads, drawing, cost - describes the split that is reported.
        from .optimization import apply_optimum
        fixed_ignored = spec.dv_mode == "fixed" and getattr(spec, "optimise_dv", False)
        if getattr(spec, "optimise_dv", False):
            phase("searching the delta-v split" + (" and the thrust-to-weight" if getattr(spec, "optimise_tw", False) else "")
                  + (" on the simulated flight" if spec.mission.get("loss_model") == "simulated" else ""))
        try:
            spec, opt_note = apply_optimum(spec)
        except (OrbitError, LaunchSiteError):
            # the optimiser's first sizing meets the orbit refusal; the sizing below meets it again, where its fixes are
            # checked and flown (review round 41, F1)
            opt_note = None
        try:
            phase("sizing")
            res = size_vehicle(spec)
        except (SizingError, InputError, OrbitError, LaunchSiteError) as ex:
            # an orbit or launch-site refusal (GTO with no apogee, an inclination below the site's latitude) is raised
            # inside the sizing, and its fixes went out neither sized nor flown (review round 41, F1)
            phase("refused; checking which of its fixes size")
            ex.options = _put_back(design_path, overrides, getattr(ex, "field", None), getattr(ex, "options", None),
                                   getattr(ex, "fields", None))
            if not getattr(spec, "optimise_dv", False):
                ex.options = (_land_with_searches if _closes_recovery(ex) else _land_fixes)(
                    design_path, assump_path, overrides, getattr(ex, "options", None), str(ex))
                if _none_land(ex.options):
                    # every fix offered came back with the same refusal (Delta IV Heavy with a 1 kg payload, review/
                    # REVIEW_27.md F6), or with another (Falcon Heavy with two typing errors, review/REVIEW_30.md D1):
                    # undoing the user's own changes is offered first, where one of them sizes
                    ex.options = (_undo_fixes(design_path, assump_path, overrides) or []) + list(ex.options)
            elif isinstance(ex, InputError):
                # a refusal of the inputs costs nothing to check against the input checks, optimiser or not
                ex.options = _land_fixes(design_path, assump_path, overrides, getattr(ex, "options", None), str(ex),
                                         inputs_only=True)
            else:
                # sized at the split that was sized, the optimisers held off, so each takes seconds and the next stage's
                # fix of the same kind is taken on; then sized as the button will be (review/REVIEW_36.md K1)
                held = {"vehicle.optimise_dv_split": False, "vehicle.optimise_thrust_to_weight": False}
                if spec.dv_mode != "fixed" and getattr(spec, "dv_fractions", None):
                    held["vehicle.dv_fractions"] = [round(float(f), 6) for f in spec.dv_fractions]
                ex.options = _confirm_held(design_path, assump_path, overrides, (
                    _land_with_searches if _closes_recovery(ex) else _land_fixes)(
                    design_path, assump_path, overrides, getattr(ex, "options", None), str(ex), held=held))
                if overrides and (_none_land(ex.options) or (opt_note and not opt_note.get("applied"))):
                    # the optimiser tried its splits and none sized: on Delta IV Heavy with a 1 kg payload both offers
                    # were refused again (review/REVIEW_27.md F6). The design as saved sizes, so undoing the user's own
                    # change is offered first, where one sizes
                    ex.options = (_undo_fixes(design_path, assump_path, overrides) or []) + list(ex.options or [])
            if not getattr(ex, "options", None):
                ex.options = _undo_fixes(design_path, assump_path, overrides) or None
            if not isinstance(ex, InputError) and ex.options:
                # sized is not flown: each fix that sizes is flown too, and says whether it reaches orbit (REVIEW_37 K2)
                phase("flying the fixes that size")
                ex.options = _flown_fixes(design_path, assump_path, overrides, ex.options,
                                          root=os.path.dirname(os.path.abspath(design_path)), mark=False)
            # the optimiser found no split that sizes, so the design's own split was sized and refused: say both, or the
            # refusal reads as the optimiser's and fixing it looks like it changed nothing
            if opt_note and not opt_note.get("applied"):
                raise SizingError(f"{str(ex).rstrip('.')}. (This is your own split: the delta-v split optimiser could not apply, "
                                  f"because {opt_note.get('why', '')[:1].lower()}{opt_note.get('why', '')[1:]})",
                                  field=getattr(ex, "field", None), options=getattr(ex, "options", None)) from ex
            raise
        if getattr(res, "engine_match", None):
            # stage 1 on a multiple of stage 2's engines: the analyses study the vehicle with the count that was chosen,
            # rather than choosing again at every point they re-size
            spec = res.spec
        if getattr(res, "recovery", None) or getattr(res, "booster_recovery", None):
            spec = res.spec                                  # the landing propellant found, not flown again by every analysis
        phase("drawing it and running the analyses asked for")
        figs = _figures(res, outdir)
        extras = _run_studies(design_path, assump_path, spec, res, outdir, figs, studies, n_mc,
                              applied_opt=(opt_note or {}).get("result"), overrides=overrides)
        _STATE[token] = {"res": res, "figs": figs, "design": design_path, "assump": assump_path,
                         "overrides": dict(overrides or {}), "dir": outdir, "extras": extras, "opt_note": opt_note}
        # keep the last few runs only, so a long session does not grow without bound
        for old in list(_STATE)[:-6]:
            _STATE.pop(old, None)
        out = result_json(res, token)
        out["studies"] = sorted(extras)
        out["study_summary"] = _study_summary(extras)
        # An analysis can legitimately produce nothing - internal ballistics on an all-liquid vehicle, for
        # instance. The CLI says so on the console; without this the GUI just showed no tab, which is
        # indistinguishable from the request having been ignored.
        out["studies_empty"] = sorted(k for k in _expand_studies(studies) if k not in extras)
        out["figures"] = sorted(k for k, v in figs.items() if v and os.path.exists(v))
        # "Converged" says the mass closed on the delta-v budget, not that the vehicle flies: fly it (or take the
        # trajectory analysis's flight) so the Summary can say when it does not reach orbit (reported 2026-12-11)
        from . import trajectory as _tj
        phase("flying it to see whether it reaches orbit")
        out["orbit_check"] = _tj.orbit_check(res, extras.get("trajectory"),
                                             root=os.path.dirname(os.path.abspath(design_path)))
        out["issues"] = orbit_issue(out["orbit_check"], res) + list(out.get("issues") or []) + control_issues(extras.get("control"))
        if fixed_ignored and (opt_note or {}).get("applied"):
            # the optimiser replaced the fixed values without a word: one value for two stages, and 200 km/s on Electron,
            # were accepted and not used (review/REVIEW_12.md B1)
            out["issues"].insert(0, {"level": "WARNING", "code": "OPTFIXED", "field": "vehicle.optimise_dv_split",
                                     "message": "the delta-v split optimiser is on, so it chose the split and your fixed "
                                                "stage delta-v values were not used",
                                     "options": [{"label": "Use my fixed values (optimiser off)",
                                                  "path": "vehicle.optimise_dv_split", "value": False}]})
        phase("checking which of the fixes it offers size")
        _widen_fixes(design_path, assump_path, overrides, out["issues"], res)
        _twlift_checked(design_path, assump_path, overrides, out["issues"], res)
        _orbitmiss_checked(design_path, assump_path, overrides, out["issues"],
                           root=os.path.dirname(os.path.abspath(design_path)), res=res)
        for it in out["issues"]:
            if it.get("code") == "ALLFROZEN" and it.get("level") == "ERROR" and it.get("options"):
                # "Unfreeze stage 1" on Falcon Heavy was refused for a 3,120 s ascent, and the step after it sized
                # (review/REVIEW_32.md N3): the fixes are checked, and chained, as a refusal's are. Frozen sizings are
                # quick: under a second on that case (measured 2026-12-28)
                it["options"] = _land_fixes(design_path, assump_path, overrides, it["options"], it.get("message"))
                if any(i.get("code") == "ORBITMISS" and i.get("level") == "ERROR" for i in out["issues"]):
                    # "Unfreeze stage 1, then raise the strap-on thrust" said "checked: it sizes" over a Falcon Heavy
                    # that lifted off and came back down from 200 km (review/REVIEW_35.md F5): each is flown too
                    it["options"] = _flown_fixes(design_path, assump_path, overrides, it["options"],
                                                 root=os.path.dirname(os.path.abspath(design_path)))
        for it in out["issues"]:
            # a fix whose own check found the design refused with it is a button that cannot work: "Unfreeze stage 1"
            # said so in its note and was still offered (review/REVIEW_36.md R3). Dropped where something else is left
            opts = it.get("options") or []
            keep = [o for o in opts if not (isinstance(o, dict) and o.get("refused"))]
            if len(keep) < len(opts) and any(isinstance(o, dict) and _changes(o) for o in keep):
                it["options"] = keep
            if it.get("options"):
                it["options"] = _mission_undo_last(it["options"])
        _say_still_misses(out["issues"])
        if overrides and not getattr(res, "converged", True):
            # a sizing that diverged: its other errors defer to CONV, and CONV had nothing to click (Atlas V sent
            # straight to GEO with 16 t, review/REVIEW_31.md N4). The design as saved sizes, so undoing is offered
            for it in out["issues"]:
                if it.get("code") == "CONV" and not it.get("options"):
                    it["options"] = _undo_fixes(design_path, assump_path, overrides) or None
        # an error with a fix goes before one with none: a 1,000,000 kg payload led with a length limit that offered
        # nothing ("see CONV") above the CONV that offered the undo, and Falcon Heavy as shipped led with an ORBITMISS
        # with no fix above ALLFROZEN's "Set the payload to 47,050 kg" (review round 63, M2). The errors keep their
        # places among the warnings, and their own order otherwise
        at = [k for k, i in enumerate(out["issues"]) if i.get("level") == "ERROR"]
        for k, it in zip(at, sorted((out["issues"][k] for k in at), key=lambda i: not i.get("options"))):
            out["issues"][k] = it
        from . import trust
        out["trust"] = trust.assess(res, os.path.splitext(os.path.basename(design_path))[0])
        # the page needs the applied split so the panel can show the numbers the result was actually
        # computed from, rather than the ones the user typed and the optimiser then replaced
        if opt_note:
            out["optimised"] = {k: v for k, v in opt_note.items() if k != "result"}
            out["optimised"]["result_tw_bounds"] = (opt_note.get("result") or {}).get("tw_bounds")
            if fixed_ignored and opt_note.get("applied"):
                # said in the optimiser's own note too: it read "44.0 % / 56.0 % -> 35.1 % / 64.9 %" as if the mode were
                # fractions, and the warning alone went unseen (review/REVIEW_13.md B1)
                out["optimised"]["why"] = (str(out["optimised"].get("why") or "").rstrip(". ")
                                           + ". Your fixed stage delta-v values were not used: the optimiser chose "
                                             "the split. Turn it off to size on them.").lstrip(". ")
        return out


def apply_overrides(raw: dict, overrides: dict | None, what: str = "save", sources: dict | None = None) -> dict:
    """Write the GUI's overrides into an ANNOTATED design document, in place.

    Annotated, not unwrapped, so every value keeps its units, description, source and provenance. An
    overridden leaf is re-tagged `t: user` and its source records that a person set it in the GUI - the
    alternative, inheriting the old source, would attribute a hand-entered number to Edberg & Costa.
    """
    from . import user_library as _ul
    for dotted, value in (overrides or {}).items():
        node = raw
        # the register spells stage paths stages[0]...; accept that as well as stages.0...
        keys = _re.sub(r"\[(\d+)\]", r".\1", str(dotted)).split(".")
        if keys[0] in _ul.ASSUMPTION_BLOCKS:
            # A changed LIBRARY value is not the design's to hold in place, but the design must keep it, or the
            # saved file would size a different vehicle. It goes into the design's `library:` block as a copy of
            # the leaf with the new value, which load_design merges over the shipped entry.
            _library_override(raw, keys, value, (sources or {}).get(dotted), what, dotted)
            continue
        try:
            _creatable_parent(raw, keys)
            for k in keys[:-1]:
                node = node[int(k)] if isinstance(node, list) else node[k]
            if isinstance(node, dict) and keys[-1] not in node and _creatable_leaf(keys):
                # an optional input the file leaves out and the page still offers: written as a full leaf
                meta = _creatable_meta(keys)
                node[keys[-1]] = {"v": None, "u": meta["u"], "d": meta["d"], "s": "", "t": "user"}
            leaf = node[int(keys[-1])] if isinstance(node, list) else node[keys[-1]]
        except (KeyError, IndexError, ValueError, TypeError) as e:
            raise ConfigError(f"cannot {what}: unknown parameter path '{dotted}'") from e
        if isinstance(leaf, dict) and "v" in leaf:
            leaf["v"] = value
            # Not every value the page carries was typed by a person. The delta-v split can be chosen by the
            # optimiser, and saving that as `t: user, s: "Set in the GUI"` would put a numerical search's
            # answer in the file under the user's name - in a tool whose whole register rests on provenance
            # being accurate. Where the page says where a value came from, that is what gets written.
            src = (sources or {}).get(dotted)
            if isinstance(src, dict) and src.get("s"):
                leaf["s"] = str(src["s"])
                leaf["t"] = str(src.get("t") or "assumed")
            else:
                leaf["t"] = "user"
                leaf["s"] = "Set in the GUI"
        else:
            node[keys[-1]] = value
    return raw


from .config_io import (creatable_leaf as _creatable_leaf, creatable_meta as _creatable_meta,   # noqa: E402
                        creatable_parent as _creatable_parent)


def _library_override(raw, keys, value, src, what, dotted):
    from .config_io import assumptions_doc, _Loader                    # noqa: F401
    import tempfile
    import yaml as _yaml
    # the leaf as the design currently sees it, so its units and description travel with the new value
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as fh:
        _yaml.safe_dump({"library": raw.get("library") or {}}, fh)
        tmp = fh.name
    try:
        doc = assumptions_doc(DEFAULT_ASSUMPTIONS, tmp)
    finally:
        _unlink(tmp)
    node = doc
    try:
        for k in keys:
            node = node[k]
    except (KeyError, TypeError) as e:
        raise ConfigError(f"cannot {what}: unknown parameter path '{dotted}'") from e
    if not (isinstance(node, dict) and "v" in node):
        raise ConfigError(f"cannot {what}: '{dotted}' is not a single value")
    leaf = dict(node)
    leaf["v"] = value
    if isinstance(src, dict) and src.get("s"):
        leaf["s"], leaf["t"] = str(src["s"]), str(src.get("t") or "assumed")
    else:
        leaf["s"], leaf["t"] = "Set in the GUI", "user"
    tgt = raw.setdefault("library", {})
    for k in keys[:-1]:
        tgt = tgt.setdefault(k, {})
    tgt[keys[-1]] = leaf


class DesignExists(ConfigError):
    """A Save-as would land on a file that is already there. The page offers to replace it."""

    def __init__(self, path):
        super().__init__(f"'{path}' already exists")
        self.path = path


#: Where a structural edit parks its result until the user names it. A stage changing from liquid to solid is
#: not an override - it adds and removes keys - so it has to be written out and reloaded. It goes here rather
#: than into designs/ so that an abandoned experiment never shows up in the user's own list, and the leading
#: dot keeps it out of the flat listing that builds the Open dialog.
DRAFT_DIR = os.path.join(SAVE_DIR, ".drafts")
#: how many drafts to keep before the oldest are swept, so a long session does not accumulate them forever
DRAFT_KEEP = 20


def is_draft(path) -> bool:
    try:
        return os.path.abspath(path).startswith(os.path.abspath(DRAFT_DIR) + os.sep)
    except TypeError:
        return False


def is_writable_design(path) -> bool:
    """May plain Save overwrite this file in place?

    Only files the user saved themselves, which is everything under designs/. The shipped starting points,
    examples and check cases are reference material: a design opened from one of those is saved as a NEW file
    in designs/ instead, so pressing Save can never quietly rewrite config/default_design.yaml or a validation
    case that other runs are compared against.

    A draft is not writable either. A draft has no name the user chose, so Save on one has to ask for one -
    otherwise the result of converting a stage would be filed under a hidden scratch name and lost.
    """
    try:
        p = os.path.abspath(path)
    except TypeError:
        return False
    if is_draft(p):
        return False
    return p.startswith(os.path.abspath(SAVE_DIR) + os.sep) and p.endswith((".yaml", ".yml"))


def _size_draft_doc(doc: dict):
    """Size an annotated document as it stands, optimisers off; raises the sizing's refusal (stage_count.fit_added_tanks)."""
    import yaml as _yaml
    import tempfile as _tf
    from .convergence import size_vehicle as _size
    os.makedirs(DRAFT_DIR, exist_ok=True)
    fd, path = _tf.mkstemp(suffix=".yaml", dir=DRAFT_DIR, prefix="_fit-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            _yaml.safe_dump(doc, fh, sort_keys=False, width=220, allow_unicode=True)
        return _size(load_design(path, DEFAULT_ASSUMPTIONS, {"vehicle.optimise_dv_split": False,
                                                           "vehicle.optimise_thrust_to_weight": False}),
                     keep_history=False)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def write_draft(doc: dict, stem: str, header: str = "") -> str:
    """Write an annotated design document to the draft directory and prove it loads. Returns its rel path."""
    import yaml as _yaml
    os.makedirs(DRAFT_DIR, exist_ok=True)
    safe = _safe_name(stem) or "draft"
    path = os.path.join(DRAFT_DIR, f"{safe}-{int(time.time() * 1000) % 1_000_000_000}.yaml")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# Working draft written by the launch_vehicle GUI. Save it to keep it.\n")
        if header:
            fh.write("".join(f"# {line}\n" for line in header.splitlines()))
        _yaml.safe_dump(doc, fh, sort_keys=False, width=220, allow_unicode=True)
    try:
        load_design(path, DEFAULT_ASSUMPTIONS)               # never hand back a draft that will not load
    except Exception:
        os.unlink(path)
        raise
    _sweep_drafts()
    return _rel(path)


def _sweep_drafts():
    try:
        files = [os.path.join(DRAFT_DIR, f) for f in os.listdir(DRAFT_DIR) if f.endswith(".yaml")]
    except OSError:
        return
    for p in sorted(files, key=os.path.getmtime)[:-DRAFT_KEEP]:
        try:
            os.unlink(p)
        except OSError:
            pass


def save_design(base_path, overrides, name, description="", filename=None, target=None, replace=False,
                override_sources=None, group=None):
    """Write the current configuration out as a complete, annotated design file of its own.

    The overrides are applied to the ANNOTATED document, not the unwrapped one, so the saved file keeps every
    value's units, description, source and provenance. An overridden leaf is re-tagged `t: user` and its source
    records that a person set it in the GUI - the alternative, inheriting the old source, would attribute a
    hand-entered number to Edberg & Costa.

    Three ways in, and they are the three things the buttons mean:

    * `target` names a file under designs/ to rewrite in place. That is plain Save on a design already bound
      to a file of its own: same path, no dialog, no second copy.
    * no target, and the name is free: a new file in designs/. That is the first Save, and Save as.
    * no target, and the name is taken: refused with DesignExists, so the page can ask before replacing
      someone's earlier work. `replace=True` is that answer.

    `group` puts a new file in that group's folder under designs/ (made if it is not there); none, or "", in designs/
    itself. A group is never one of the shipped folders: everything is written under designs/.

    `base_path` is always the document the values are read from, which on a plain Save is the bound file
    itself - so Save is a genuine round trip and not a re-derivation from whatever the design began life as.
    """
    import yaml as _yaml
    from .config_io import _Loader
    if target is not None:
        path = _safe_design_path(target)
        if not is_writable_design(path):
            raise ConfigError(
                f"'{os.path.relpath(path, ROOT)}' is a shipped file, not one of your designs, so Save will "
                "not overwrite it. Use Save as to keep your version under its own name in designs/.")
        stem = os.path.splitext(os.path.basename(path))[0]
    else:
        stem = _safe_name(filename or name)
        if not stem:
            raise ConfigError("give the configuration a name before saving")
        path = os.path.join(group_dir(group, create=True), stem + ".yaml")
        if os.path.exists(path) and not replace:
            raise DesignExists(_rel(path))
    with open(base_path, encoding="utf-8") as fh:
        raw = _yaml.load(fh, Loader=_Loader)
    apply_overrides(raw, overrides, sources=override_sources)
    # a design that uses an entry of your own carries a copy of it, so it opens on a machine without your library
    from .user_library import embed_used as _embed
    _embed(raw)
    raw["meta"] = {"name": name or stem,
                   "description": description or f"Saved from the GUI, based on "
                                                 f"{os.path.relpath(base_path, ROOT)}"}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Write to a temporary file beside the target, prove it loads, and only then move it into place. The
    # previous order - write, then validate - left a broken file on disk whenever validation failed, so a
    # part-filled new design both reported an error AND created the file it was complaining about.
    tmp = path + ".part"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(f"# Saved from the launch_vehicle GUI.\n"
                     f"# Based on {os.path.relpath(base_path, ROOT)}; "
                     f"{len(overrides or {})} value(s) changed and re-tagged t: user.\n")
            _yaml.safe_dump(raw, fh, sort_keys=False, width=220, allow_unicode=True)
        load_design(tmp, DEFAULT_ASSUMPTIONS)            # prove it loads before anything is kept
    except ConfigError as ex:
        _unlink(tmp)
        blanks = _blank_required(overrides)
        if blanks:
            raise ConfigError(
                f"Not saved: {len(blanks)} field(s) are still empty, and a design file that cannot be loaded "
                f"would be worse than none. Fill in {_pretty(blanks[0])}"
                + (f" and {len(blanks) - 1} other(s)" if len(blanks) > 1 else "") + ", then save again.",
                field=blanks[0]) from ex
        raise
    except Exception:
        _unlink(tmp)
        raise
    _replace_when_free(tmp, path)
    rel = _rel(path)
    return {"path": rel, "name": name or stem, "n_overrides": len(overrides or {}),
            # the page binds to this and shows it, so plain Save knows where to write next time
            "bound": True, "writable": is_writable_design(path)}


#: how long Save waits for a file another reader holds open before saying so: ASSUMED, many times a preview's read of a
#: design file (about 0.1 s), and short enough not to feel like a hang
SAVE_REPLACE_WAIT_S = 3.0


def _replace_when_free(tmp, path) -> None:
    """Move the checked file into place. On Windows a file another thread or program has open cannot be replaced: the
    preview, redrawn by the change just made, was reading it, and Save failed 2 times in 3 with a raw PermissionError
    and left the .part file behind (review round 42, S1). It is tried again for a moment, then refused in words."""
    t0 = time.time()
    while True:
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if time.time() - t0 > SAVE_REPLACE_WAIT_S:
                _unlink(tmp)
                raise ConfigError(f"Not saved: {os.path.basename(path)} is open in another program, or is still being read, "
                                  "and Windows does not let it be replaced. The file is as it was; press Save again") from None
            time.sleep(0.1)


import re as _re

#: what a saved design's file name keeps of its title: letters of any alphabet too, so "Ракета 火箭" is not saved as "n_c_d"
#: (review round 44, U2). Downloads keep A-Z names, since an HTTP header carries them
_SAFE = _re.compile(r"[^\w.-]+")


def _rel(path) -> str:
    """A path as the page shows it: relative to the project, with forward slashes. On Windows a folder on another
    drive has no relative path at all (os.path.relpath raises), which the GitHub build machine hit with the
    project on D: and temporary files on C:; such a path is shown in full instead of failing the save."""
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return os.path.abspath(path).replace(os.sep, "/")


def _safe_name(name: str) -> str:
    """A file name from a person's title: no separators, no traversal, no surprises."""
    stem = _SAFE.sub("_", str(name or "").strip()).strip("._-")
    stem = re.sub(r"\.ya?ml$", "", stem, flags=re.I).strip("._-")[:80]   # aux.yaml gave aux_design.yaml.yaml (REVIEW_36 G10)
    head, dot, tail = stem.partition(".")
    if head.strip().lower() in _WINDOWS_DEVICES:
        stem = head + "_design" + dot + tail      # CON.yaml is a device to older Windows (review/REVIEW_35.md G8)
    return stem


# --------------------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = f"MERLIN/{__version__}"
    workdir = os.path.join(ROOT, "outputs", "gui")

    def log_message(self, fmt, *args):            # keep the console readable; errors are reported in the UI
        pass

    # ---- plumbing
    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(_json_safe(body)).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _err(self, ex, code=400):
        self._send(code, error_body(ex))

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def _state(self, q):
        t = (q.get("token") or [""])[0]
        if t not in _STATE:
            raise ConfigError("no such run - size the design first")
        return _STATE[t]

    # ---- routes
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, index_page(), "text/html; charset=utf-8")
            if u.path == "/api/settings":
                return self._send(200, gui_settings())
            if u.path in ("/favicon.png", "/favicon.ico"):          # the rocket in the wizard's hat
                name = "favicon.png" if u.path.endswith(".png") else "merlin.ico"
                with open(os.path.join(STATIC, name), "rb") as f:
                    return self._send(200, f.read(), "image/png" if name.endswith(".png") else "image/x-icon")
            if u.path == "/api/designs":
                return self._send(200, {"designs": list_designs(), "version": __version__,
                                        "user_groups": user_groups(),
                                        "assumptions": os.path.relpath(DEFAULT_ASSUMPTIONS, ROOT),
                                        "groups": [{"key": k, "label": GROUP_LABELS.get(k, k)}
                                                   for k in SEARCH_DIRS],
                                        "studies": [{"key": k, "label": lab, "needs": n,
                                                     "group": STUDY_GROUPS.get(k, "Other")}
                                                    for k, lab, n in STUDIES],
                                        "study_groups": STUDY_GROUP_ORDER,
                                        "combinations": _combination_map(),
                                        "engines": _engine_map(),
                                        "trade_studies": trade_study_files(),
                                        "launch_sites": _launch_site_map()})
            if u.path in ("/api/docs", "/api/doc", "/api/docs_search", "/api/doc_file"):
                # the documentation viewer (the Docs button): the README, the licence and docs/, beside MERLIN.exe
                from . import docs_viewer as _dv
                try:
                    if u.path == "/api/docs":
                        return self._send(200, {"docs": _dv.doc_list()})
                    if u.path == "/api/docs_search":
                        return self._send(200, _dv.search((q.get("q") or [""])[0]))
                    name = (q.get("name") or [""])[0]
                    if u.path == "/api/doc_file":
                        data, ctype = _dv.image_file(name)
                        return self._send(200, data, ctype)
                    return self._send(200, _dv.render(name))
                except _dv.DocError as err:
                    return self._send(404, {"error": str(err)})
            if u.path == "/api/library":
                from . import user_library as _ul
                return self._send(200, {"schema": _ul.schema_for_gui(), "library": _ul.listing(),
                                        "file": _rel(_ul.USER_LIBRARY_PATH)})
            if u.path == "/api/design":
                p = _safe_design_path((q.get("path") or ["config/default_design.yaml"])[0])
                return self._send(200, design_inputs(p, DEFAULT_ASSUMPTIONS, describe=True))
            if u.path == "/api/cad":
                st = self._state(q)
                fmt = (q.get("fmt") or ["dxf"])[0].lower()
                from . import cad_export, cad_kernel
                if fmt not in CAD_FORMATS and fmt not in cad_kernel.KERNEL_FORMATS:
                    return self._send(400, {"error": f"unknown CAD format '{fmt}'"})
                if fmt not in CAD_FORMATS and not cad_kernel.available():
                    return self._send(409, {"error": f"{fmt.upper()} needs a geometry kernel: "
                                                     + cad_kernel.status()["reason"]})
                paths = cad_export.export_all(st["res"], os.path.join(st["dir"], "cad"),
                                              kernel=False)
                if fmt not in CAD_FORMATS:
                    paths.update(cad_kernel.export_solids(st["res"], os.path.join(st["dir"], "cad"),
                                                          formats=(fmt,)))
                with open(paths[fmt], "rb") as f:
                    body = f.read()
                return self._send(200, body, "application/octet-stream",
                                  {"Content-Disposition": f'attachment; filename="vehicle.{fmt}"'})
            if u.path in ("/api/ksp", "/api/ksp_info"):
                # Kerbal Space Program export (ksp_export): the check and the install status, or the zip
                st = self._state(q)
                from . import ksp_export as kx
                try:
                    ex = kx.export(st["res"], os.path.join(st["dir"], "ksp"))
                except kx.KSPExportError as err:
                    return self._send(200 if u.path == "/api/ksp_info" else 409, {"error": str(err)})
                if u.path == "/api/ksp":
                    with open(ex["files"]["zip"], "rb") as f:
                        body = f.read()
                    return self._send(200, body, "application/zip", {
                        "Content-Disposition": f'attachment; filename="{os.path.basename(ex["files"]["zip"])}"'})
                given = (q.get("ksp_dir") or [""])[0].strip()
                kdir = given or kx.find_ksp()
                return self._send(200, {"check": ex["check"], "ship": ex["ship"], "target": kx.KSP_TARGET,
                                        "ksp": kx.ksp_status(kdir)})
            if u.path in ("/api/gmat", "/api/gmat_info"):
                # the orbit the simulated ascent ends on, as a GMAT script (gmat_export): what it will hold, or the file
                st = self._state(q)
                from . import gmat_export as gx
                one = lambda k: ((q.get(k) or [""])[0]).strip()                            # noqa: E731
                try:
                    if st.get("gmat_flight") is None:                                      # flown once per result
                        st["gmat_flight"] = gx.flight(st["res"], (st.get("extras") or {}).get("trajectory"),
                                                      os.path.dirname(os.path.abspath(st["design"])))
                    try:
                        lon = float(one("longitude").replace(",", ".")) if one("longitude") else None
                        days = float(one("days").replace(",", ".")) if one("days") else 7.0
                    except ValueError:
                        raise gx.GmatExportError("the longitude and the number of days must be numbers") from None
                    text, info = gx.script(st["res"], st["gmat_flight"], one("launch"), lon, days)
                except (gx.GmatExportError, ValueError, TypeError) as err:
                    # a ValueError from the flight (a drag table that cannot be built) is a refusal too, not an
                    # unhandled error (review/REVIEW_5.md A2)
                    return self._send(200 if u.path == "/api/gmat_info" else 409, {"error": str(err)})
                if u.path == "/api/gmat_info":
                    return self._send(200, dict(info, tested_with=gx.TESTED_WITH))
                stem = _re.sub(r"[^A-Za-z0-9_-]+", "_", st["res"].spec.name or "design").strip("_") or "design"
                return self._send(200, text, "text/plain; charset=utf-8",
                                  {"Content-Disposition": f'attachment; filename="{stem}_GMAT.script"'})
            if u.path == "/api/model_checks":
                # Everything v0.15-v0.16 measured about the model itself, in one place: how reliable this
                # vehicle's engine clusters are (R24), how well the engine-mass relation does against real
                # engines (R20) and how the solid-stage relations do against flown stages (R18). The first
                # depends on the sized vehicle; the other two are properties of the libraries.
                st = self._state(q)
                from . import engine_db, reliability as rl, solid_inert as si
                out = {}
                try:
                    out["reliability"] = rl.analyse(st["res"])
                except Exception as ex:                      # noqa: BLE001
                    out["reliability_error"] = f"{type(ex).__name__}: {ex}"
                try:
                    mc = engine_db.mer_check()
                    out["engine_mer"] = {k: mc[k] for k in
                                         ("n", "mean", "median", "sd", "mean_abs", "n_light", "verdict",
                                          "calibration_factor", "calibrated", "source", "rows", "excluded")
                                         if k in mc}
                except Exception as ex:                      # noqa: BLE001
                    out["engine_mer_error"] = f"{type(ex).__name__}: {ex}"
                try:
                    out["solid_relations"] = si.summary_rows()
                    out["solid_dataset_n"] = len(si.DATASET)
                except Exception as ex:                      # noqa: BLE001
                    out["solid_error"] = f"{type(ex).__name__}: {ex}"
                return self._send(200, out)
            if u.path == "/api/compare_catalogue":
                from . import compare as _cmp
                return self._send(200, {"parameters": _cmp.browser(), "saved": _cmp.saved()})
            if u.path == "/api/wind_profiles":
                from . import wind as _wind
                return self._send(200, {"profiles": [{"value": v, "label": lab, "kind": k}
                                                     for v, lab, k in _wind.shipped_profiles()]})
            if u.path == "/api/cad_formats":
                from . import cad_export, cad_kernel
                st = cad_kernel.status()
                out = [{"fmt": f, "label": lab, "exact": False, "available": True}
                       for f, lab in CAD_FORMATS.items()]
                out += [{"fmt": f, "label": lab, "exact": True, "available": st["available"]}
                        for f, lab in cad_kernel.KERNEL_FORMATS.items()]
                return self._send(200, {
                    "formats": out, "kernel": st,
                    "facet_deficit": 1.0 - cad_export.faceted_volume_ratio(
                        cad_export.DEFAULT_FACETS)})
            if u.path == "/api/design_yaml":
                st = self._state(q)
                import yaml as _yaml
                from .config_io import _Loader
                with open(st["design"], encoding="utf-8") as f:
                    raw = _yaml.load(f, Loader=_Loader)
                return self._send(200, _yaml.safe_dump(raw, sort_keys=False, width=220, allow_unicode=True),
                                  "text/yaml; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="design.yaml"'})
            if u.path == "/api/figure":
                st = self._state(q)
                key = (q.get("key") or ["vehicle_png"])[0]
                path = st["figs"].get(key)
                if not path or not os.path.exists(path):
                    return self._send(404, {"error": f"no figure '{key}' for this run"})
                with open(path, "rb") as f:
                    return self._send(200, f.read(), "image/png")
            if u.path == "/api/report":
                st = self._state(q)
                from . import report as report_mod
                htm = report_mod.build_html(st["res"], st["figs"],
                                            os.path.relpath(st["design"], ROOT), os.path.relpath(st["assump"], ROOT),
                                            extras=dict(st.get("extras") or {}, optimised=st.get("opt_note")))
                dl = (q.get("download") or ["0"])[0] == "1"
                extra = {"Content-Disposition": 'attachment; filename="design_report.html"'} if dl else None
                return self._send(200, htm, "text/html; charset=utf-8", extra)
            if u.path == "/api/matlab":
                # the whole vehicle as one MATLAB struct (docs/MATLAB_EXPORT.md); built from the stored result, so
                # it is the vehicle on the Summary and nothing is sized again
                st = self._state(q)
                from . import matlab_export as _mx
                stem = _re.sub(r"[^A-Za-z0-9_.-]+", "_", (st["res"].spec.name or "design")).strip("_") or "design"
                out = os.path.join(st["dir"], f"{stem}.mat")
                os.makedirs(st["dir"], exist_ok=True)
                items = design_inputs(st["design"], st["assump"], describe=True)["items"]
                _mx.export_mat(st["res"], out, st["extras"], st["design"], st["assump"], st["overrides"],
                               st.get("opt_note"), items)
                with open(out, "rb") as f:
                    return self._send(200, f.read(), "application/octet-stream",
                                      {"Content-Disposition": f'attachment; filename="{stem}.mat"'})
            if u.path == "/api/workbook":
                st = self._state(q)
                from . import reporting
                ex = st.get("extras") or {}
                p = os.path.join(st["dir"], "launch_vehicle_sizing_workbook.xlsx")
                reporting.write_workbook(st["res"], p, st["figs"], design_path=st["design"],
                                         loads=ex.get("loads"), ascent_opt=ex.get("ascent_optimum"),
                                         structure=ex.get("structure"), uncertainty=ex.get("uncertainty"),
                                         sens_rows=st.get("sens_rows"), comp_rows=st.get("comp_rows"))
                with open(p, "rb") as f:
                    return self._send(200, f.read(),
                                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                      {"Content-Disposition": 'attachment; filename="launch_vehicle_sizing_workbook.xlsx"'})
            if u.path == "/api/poster_info":
                return self._send(200, poster_info(self._state(q)))
            if u.path == "/api/yaml":
                st = self._state(q)
                return self._send(200, _overrides_yaml(st), "text/yaml; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="gui_overrides.yaml"'})
            return self._send(404, {"error": "not found"})
        except Exception as ex:                              # noqa: BLE001 - the UI shows whatever went wrong
            return self._err(ex)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            b = self._body()
            if u.path == "/api/drag_csv":
                # a Mach-Cd table from a CSV file the page has read (drag_csv): the page writes it into the design's
                # mach_table and cd_table, its name into csv_file, and sets the drag model to "csv"
                from . import drag_csv
                try:
                    return self._send(200, drag_csv.parse(b.get("text")))
                except drag_csv.DragCsvError as ex:
                    return self._send(400, {"error": f"The drag table could not be read: {ex}",
                                            "field": "mission.aerodynamics.mach_table"})
            if u.path == "/api/size":
                p = _safe_design_path(b.get("path") or "config/default_design.yaml")
                token = b.get("token") or os.urandom(6).hex()
                # the uncertainty sample count: 'many' raised, 0 ran 200 and -5 or 1 ran nothing, all without a word
                # (review/REVIEW_12.md A2)
                n_mc = b.get("mc_samples")
                try:
                    n_mc = 200 if n_mc in (None, "") else int(float(n_mc))
                except (TypeError, ValueError):
                    n_mc = None
                # 3, not 2: a distribution needs at least three converged samples, so 2 ran and showed nothing (round 59, U1)
                if n_mc is None or not uncertainty_min() <= n_mc <= 5000:
                    return self._send(400, {"error": f"the uncertainty sample count is {b.get('mc_samples')!r}: it is a "
                                                     f"whole number from {uncertainty_min()} to 5,000", "field": "mc_samples",
                                            "options": [{"label": "Use 200 samples", "path": "mc_samples", "value": 200}]})
                if b.get("background") is True:      # the string "false" started one (review/REVIEW_37.md J5)
                    # the page's Size button: watched, and can be stopped (start_size_job)
                    return self._send(200, start_size_job(p, b.get("overrides") or {}, self.workdir, token,
                                                          b.get("studies") or (), n_mc))
                return self._send(200, run_sizing(p, DEFAULT_ASSUMPTIONS, b.get("overrides") or {},
                                                  self.workdir, token, b.get("studies") or (), n_mc))
            if u.path == "/api/size_status":
                return self._send(200, size_status(b.get("job")))
            if u.path == "/api/size_cancel":
                job = _SIZE_JOBS.get(b.get("job")) if isinstance(b.get("job"), str) else None
                if job is not None:
                    job["cancel"].set()
                return self._send(200, {"stopping": job is not None and job["state"] == "running"})
            if u.path == "/api/settings":
                return self._send(200, save_gui_settings(b))
            if u.path == "/api/library":
                # add, change or remove an entry of the personal library (user_library)
                from . import user_library as _ul
                act = b.get("action") or "add"
                try:
                    if act == "remove":
                        done = _ul.remove(b.get("kind"), b.get("name"))
                        if not done:
                            # a name that is not there answered 200 with removed: false and no word (review round 59, N20)
                            return self._send(404, {"error": f"your library has no {b.get('kind')} called "
                                                             f"'{b.get('name')}', so nothing was removed", "removed": False})
                        return self._send(200, {"removed": done, "library": _ul.listing(),
                                                "combinations": _combination_map(), "schema": _ul.schema_for_gui()})
                    _ul.add(b.get("kind"), b.get("name"), b.get("values") or {}, b.get("source"),
                            b.get("provenance") or "user", replace=bool(b.get("replace")))
                except _ul.LibraryError as ex:
                    return self._send(400, {"error": str(ex), "field": ex.field})
                return self._send(200, {"added": b.get("name"), "kind": b.get("kind"), "library": _ul.listing(),
                                        "combinations": _combination_map(), "schema": _ul.schema_for_gui()})
            if u.path == "/api/cost":
                # the Cost tab's settings change the estimate, not the vehicle, so nothing is sized again
                st = self._state({"token": [b.get("token") or ""]})
                from . import cost as _cost
                try:
                    # 0 became 2010 silently (review/REVIEW_10.md B5): only a missing year takes the default
                    year = int(float(b.get("year") if b.get("year") not in (None, "") else 2010))
                    if not 1960 <= year <= 2100:
                        raise _cost.CostInputError("the cost year must be between 1960 and 2100", "year")
                    est = _cost.estimate(st["res"], year=year, inputs=b.get("inputs") or {})
                except (ValueError, OverflowError) as ex:
                    return self._send(400, {"error": str(ex), "cost_field": getattr(ex, "field", None)})
                st["extras"]["cost"] = est
                return self._send(200, _cost.as_json(est))
            if u.path == "/api/wind":
                # The wind settings on the Loads tab. The wind changes the air loads and what is built on them -
                # the shells, the payload's lateral load - and nothing else: the vehicle is not sized again and
                # the ascent, which flies in still air, is not flown again.
                st = self._state({"token": [b.get("token") or ""]})
                import copy as _copy
                wind = {k: v for k, v in (b.get("wind") or {}).items() if k in ("profile", "kind", "gust_increment_mps")}
                spec = _copy.copy(st["res"].spec)
                spec.mission = dict(spec.mission, wind=dict(spec.mission.get("wind") or {}, **wind))
                # the checks Size makes, made before anything is stored: a kind of 'hurricane' and a gust of -3 m/s were
                # taken here and kept in the overrides for the next Size or Save, which then refused them; a NaN gust was
                # blamed on the file (review round 58, W1 and W2)
                from . import validation as _val
                bad = []
                _val._check_wind_and_cost(spec, lambda c, m, field=None, options=None: bad.append((m, field, options)))
                if bad:
                    return self._send(400, {"error": bad[0][0], "field": bad[0][1], "options": bad[0][2]})
                pad = b.get("pad_height_m")
                if pad is not None:                  # read by the ground-wind case only, so it lives here too
                    try:
                        pad = float(pad)
                    except (TypeError, ValueError):
                        return self._send(400, {"error": "the pad height must be a number of metres"})
                    if not 0.0 <= pad <= 500.0:
                        return self._send(400, {"error": "the pad height must be between 0 and 500 m"})
                    spec.mission["pad_height_m"] = pad
                from .main import _studies
                want = {"loads", "structure", "payload_env"} & set(st["extras"])
                keep = {k: v for k, v in st["extras"].items() if k not in want and k != "wind_profiles"}
                figs = dict(st["figs"])
                with _LOCK:
                    import io as _io, contextlib as _cl
                    err = _io.StringIO()
                    with _cl.redirect_stderr(err):
                        extras = _studies(st["design"], st["assump"], spec, st["res"], st["dir"], figs, want, 0, False,
                                          prior=keep)
                if "loads" not in extras:
                    return self._send(400, {"error": "the loads could not be computed with this wind: "
                                                     + (err.getvalue().strip().splitlines()
                   or ["run the loads analysis first (tick Loads under Analyses)" if "loads" not in st["extras"]
                       else "no reason given"])[-1]})
                st["extras"], st["figs"] = extras, figs
                for k, v in wind.items():
                    st["overrides"]["mission.wind." + k] = v
                if pad is not None:
                    st["overrides"]["mission.pad_height_m"] = pad
                return self._send(200, {"study_summary": _study_summary(extras),
                                        "figures": sorted(k for k, v in figs.items() if v and os.path.exists(v)),
                                        "wind": dict(spec.mission["wind"])})
            if u.path == "/api/ksp_install":
                st = self._state({"token": [b.get("token") or ""]})
                from . import ksp_export as kx
                try:
                    ex = kx.export(st["res"], os.path.join(st["dir"], "ksp"))
                    kdir = (b.get("ksp_dir") or "").strip() or kx.find_ksp()
                    done = kx.install(ex, kdir or "", b.get("save") or None)
                except kx.KSPExportError as err:
                    return self._send(400, {"error": str(err)})
                return self._send(200, {"installed": done, "ship": ex["ship"]})
            if u.path == "/api/save":
                base = _safe_design_path(b.get("path") or "config/default_design.yaml")
                try:
                    return self._send(200, save_design(base, b.get("overrides") or {}, b.get("name") or "",
                                                       b.get("description") or "", b.get("filename"),
                                                       target=b.get("target"), replace=bool(b.get("replace")),
                                                       override_sources=b.get("override_sources") or None,
                                                       group=b.get("group") or None))
                except DesignExists as ex:
                    # 409, and flagged, so the page can offer to replace instead of just reporting a failure
                    return self._send(409, {"error": str(ex), "exists": True, "path": ex.path})
            if u.path == "/api/group":
                # a new group of your designs: a folder under designs/ (asked for 2026-12-28)
                g = b.get("name")
                if g is None or (isinstance(g, str) and not g.strip()):
                    return self._send(400, {"error": "give the group a name"})
                had = {n.lower() for n in user_groups()}
                try:
                    g = os.path.basename(group_dir(g, create=True))
                except ConfigError as ex:
                    return self._send(400, {"error": str(ex), "suggest": group_suggestion(g)})     # as spelt on disk, when it was there already
                return self._send(200, {"group": g, "existed": g.lower() in had, "user_groups": user_groups()})
            if u.path == "/api/stage_type":
                # Changing a stage from liquid to solid adds and removes keys, so it cannot be an override:
                # the document is transformed and parked as a draft, which the page then loads.
                import yaml as _yaml
                from .config_io import _Loader
                from . import stage_type as _st
                base = _safe_design_path(b.get("path") or "config/default_design.yaml")
                try:
                    idx, to = int(b.get("index", 0)), str(b.get("to") or "")
                except (TypeError, ValueError):
                    return self._send(400, {"error": f"the stage index is {b.get('index')!r}: it is a whole number"})
                with open(base, encoding="utf-8") as fh:
                    doc = _yaml.load(fh, Loader=_Loader)
                # A design being filled in has deliberate blanks - that is what New leaves behind - and a
                # document with a blank required field does not load, so a draft carrying them could not be
                # proved good. The blanks are therefore left OUT of the draft and handed back for the page to
                # re-apply as overrides once it has loaded, which keeps both promises: the draft on disk
                # always loads, and the user's half-finished brief survives changing a stage's type.
                ov = b.get("overrides") or {}
                blanks = {k: v for k, v in ov.items() if v is None}
                apply_overrides(doc, {k: v for k, v in ov.items() if v is not None},
                                what="change the stage type")
                note = _st.convert_stage(doc, idx, to)
                if not note["changed"]:
                    return self._send(200, {"path": b.get("path"), "note": note, "draft": False,
                                            "keep_overrides": blanks})
                stem = (doc.get("meta", {}) or {}).get("name") or "design"
                rel = write_draft(doc, f"{stem}-stage{idx + 1}-{to}", note["note"])
                return self._send(200, {"path": rel, "note": note, "draft": True,
                                        "keep_overrides": blanks})
            if u.path == "/api/stage_count":
                # How many stages the vehicle has was never an input: it was the length of the `stages:` list
                # in the file, so the browser could only ever edit the stages it was handed. Adding one adds a
                # whole annotated sub-document and moves three count-dependent fields with it, so like the
                # liquid/solid switch it is a document transformation parked as a draft, not an override.
                import yaml as _yaml
                from .config_io import _Loader
                from . import stage_count as _sc
                base = _safe_design_path(b.get("path") or "config/default_design.yaml")
                with open(base, encoding="utf-8") as fh:
                    doc = _yaml.load(fh, Loader=_Loader)
                # Same contract as /api/stage_type: a half-filled brief's blanks cannot go into a draft,
                # because a document with a blank required field does not load and the draft could not be
                # proved good. They are handed back for the page to re-apply once it has loaded.
                ov = b.get("overrides") or {}
                blanks = {k: v for k, v in ov.items() if v is None}
                apply_overrides(doc, {k: v for k, v in ov.items() if v is not None},
                                what="change the number of stages")
                try:
                    note = _sc.set_count(doc, b.get("count"))
                except _sc.StageCountError as ex:
                    return self._send(400, {"error": ex.message, "field": ex.field})
                if not note["changed"]:
                    return self._send(200, {"path": b.get("path"), "note": note, "draft": False,
                                            "keep_overrides": blanks})
                if not blanks:
                    fitted = _sc.fit_added_tanks(doc, note["was"], _size_draft_doc)
                    if fitted:
                        note["side_effects"] = [s for s in note["side_effects"] if "cross-section" not in s] + fitted
                        note["note"] = note["note"].split(". A stage added on top starts")[0].rstrip(".") + ". " + \
                            " ".join(s[0].upper() + s[1:] + "." for s in fitted)
                stem = (doc.get("meta", {}) or {}).get("name") or "design"
                rel = write_draft(doc, f"{stem}-{note['now']}stage", note["note"])
                return self._send(200, {"path": rel, "note": note, "draft": True,
                                        "keep_overrides": blanks})
            if u.path == "/api/boosters":
                # Strap-ons were editable only on a design that already declared them: the model has
                # supported them since Ariane 5 and Delta IV Heavy became check cases, but the browser can
                # only edit what the file contains. Adding the block is a document transformation, so it
                # takes the same draft route as the stage count and the liquid/solid switch.
                import yaml as _yaml
                from .config_io import _Loader
                from . import strap_ons as _so
                base = _safe_design_path(b.get("path") or "config/default_design.yaml")
                with open(base, encoding="utf-8") as fh:
                    doc = _yaml.load(fh, Loader=_Loader)
                ov = b.get("overrides") or {}
                blanks = {k: v for k, v in ov.items() if v is None}
                apply_overrides(doc, {k: v for k, v in ov.items() if v is not None},
                                what="change the strap-on boosters")
                try:
                    note = _so.set_boosters(doc, b.get("kind"))
                except _so.StrapOnError as ex:
                    return self._send(400, {"error": ex.message, "field": ex.field})
                if not note["changed"]:
                    return self._send(200, {"path": b.get("path"), "note": note, "draft": False,
                                            "keep_overrides": blanks})
                stem = (doc.get("meta", {}) or {}).get("name") or "design"
                tag = note["now"] or "no"
                rel = write_draft(doc, f"{stem}-{tag}-boosters", note["note"])
                return self._send(200, {"path": rel, "note": note, "draft": True,
                                        "keep_overrides": blanks})
            if u.path == "/api/compare_designs":
                # Compare designs: the page sends the designs and the parameters it wants; each design is sized
                # once and kept until its file or its overrides change (compare.vehicle_tree)
                from . import compare as _cmp
                designs = []
                for d in (b.get("designs") or []):
                    d = d if isinstance(d, dict) else {"path": str(d)}     # a plain path, as the API allows (REVIEW_12 A1)
                    p = _safe_design_path(d.get("path") or "")
                    designs.append({"key": str(d.get("key") or p), "label": d.get("label"), "path": p,
                                    "overrides": d.get("overrides") or {}})
                if not designs:
                    return self._send(400, {"error": "pick at least one design to compare"})
                # an id the catalogue does not know was dropped and 200 came back with nothing (review/REVIEW_15.md B3)
                known_ids = {p.id for p in _cmp.catalogue(8)}
                bad = [str(i) for i in (b.get("parameters") or []) if i not in known_ids]
                if bad:
                    return self._send(400, {"error": f"unknown parameter id{'s' if len(bad) > 1 else ''} "
                                                     f"{', '.join(bad[:5])}: GET /api/compare_catalogue lists them",
                                            "field": "parameters"})
                return self._send(200, _json_safe(_cmp.compare(designs, list(b.get("parameters") or []),
                                                               DEFAULT_ASSUMPTIONS)))
            if u.path == "/api/comparisons":
                from . import compare as _cmp
                try:
                    path = _cmp.save(b.get("name"), b.get("config") or {}, replace=b.get("replace") is True)
                except _cmp.ComparisonExists as ex:
                    return self._send(409, {"error": str(ex), "exists": True})
                except ValueError as ex:
                    return self._send(400, {"error": str(ex)})
                # forward slashes, as the design saves say it (review round 43, N6)
                return self._send(200, {"path": _rel(path), "saved": _cmp.saved()})
            if u.path == "/api/preview":
                p = _safe_design_path(b.get("path") or "config/default_design.yaml")
                # the preview sizes too, so it waits for the lock; behind a long background sizing it timed out after
                # 60 s and stayed "updating" for the whole run (review/REVIEW_37.md J4). Then it says so at once, and
                # the page keeps its drawing and asks again when the sizing ends
                if not _LOCK.acquire(timeout=PREVIEW_WAIT_S):
                    if any(j["state"] == "running" for j in _SIZE_JOBS.values()):
                        return self._send(200, {"ok": False, "busy": True,
                                                "error": "the preview waits for the sizing that is running"})
                    _LOCK.acquire()
                try:
                    return self._send(200, _json_safe(preview_geometry(p, b.get("overrides") or {})))
                finally:
                    _LOCK.release()
            if u.path == "/api/choices":
                # which options each dropdown must not offer, given what the others hold (choice_rules), and which
                # current selections a change elsewhere has made invalid. The page asks after every change.
                from . import choice_rules as _cr
                from .config_io import assumptions_doc
                p = _safe_design_path(b.get("path") or "config/default_design.yaml")
                ctx = _cr.Ctx.from_assumptions(assumptions_doc(DEFAULT_ASSUMPTIONS, p))
                return self._send(200, _cr.options_state(b.get("values") or {}, ctx))
            if u.path == "/api/cea":
                # the Isp estimate beside an engine's vacuum Isp (cea_engine): it answers with numbers, and the page
                # writes the ones the user accepts. Nothing here changes the design or is stored.
                from . import cea_engine as _cea
                st = _cea.status()
                if not st["available"]:
                    return self._send(400, {"error": st["reason"], "not_installed": True})
                from . import engine_cycle as _cyc
                from .config_io import assumptions_doc
                try:
                    doc = assumptions_doc(DEFAULT_ASSUMPTIONS)
                    leaf = lambda d, k: ((d or {}).get(k) or {}).get("v")                # noqa: E731
                    lib, k = doc.get("propellants") or {}, [b.get("oxidizer"), b.get("fuel")]
                    out = _cyc.estimate(*k, b.get("of_ratio"), b.get("chamber_pressure_Pa"), b.get("expansion_ratio"),
                                        cycle=b.get("cycle"), efficiency=b.get("efficiency"), body=b,
                                        chemistry=b.get("chemistry"),
                                        mer={x: leaf(doc.get("mer"), x) for x in ("cea_isp_efficiency", "cea_chamber_efficiency",
                                                                                     "cea_isp_efficiency_frozen",
                                                                                     "cea_chamber_efficiency_frozen")},
                                        densities=tuple(leaf(lib.get(x), "density_kg_m3") for x in k))
                    out["version"] = st["version"]
                except _cea.CeaError as ex:
                    return self._send(400, {"error": str(ex), "field": ex.field})
                return self._send(200, _json_safe(out))
            if u.path == "/api/sensitivity_status":
                job = _SENS_JOBS.get(str(b.get("job") or ""))
                if job is None:
                    raise ConfigError("no such sensitivity run - start it again")
                return self._send(200, _sens_status(job))
            if u.path == "/api/sensitivity_cancel":
                job = _SENS_JOBS.get(str(b.get("job") or ""))
                if job is not None:
                    job["cancel"].set()
                return self._send(200, {"ok": True})
            if u.path == "/api/sensitivity":
                if b.get("background"):
                    # in a thread, from the same stored result (_start_sensitivity: _STATE.get(token))
                    return self._send(200, _start_sensitivity(b))
                # The one-at-a-time studies and the configuration comparison. They run in the CLI by
                # default and reach the workbook, but had no way in from the browser at all - so the
                # question "what is this design most sensitive to" could only be asked on a terminal.
                from . import sensitivity as _sens
                # The baseline is the vehicle the other tabs show: the stored result of the last sizing, with
                # its overrides and any optimised split. Sizing it again from the file here gave a different
                # vehicle whenever the split had been optimised.
                st = _STATE.get(b.get("token") or "")
                with _LOCK:
                    if st is not None:
                        p, ov, base, assump = st["design"], st["overrides"], st["res"], st["assump"]
                    else:
                        assump = DEFAULT_ASSUMPTIONS
                        p = _safe_design_path(b.get("path") or "config/default_design.yaml")
                        ov = b.get("overrides") or {}
                        base = size_vehicle(_sized_spec(p, ov))
                    rows = _sens.standard_studies(p, assump, base, ov)
                    comp = _sens.configuration_comparison(p, assump, base, ov)
                return self._send(200, {"baseline_glom_kg": base.glom_kg, "token": b.get("token") if st else None,
                                        "studies": rows, "configurations": comp})
            if u.path == "/api/families":
                # Launch vehicle families (R37). A family is a folder with a family.yaml in it; the browser
                # could open one design at a time but had no way to see the variants as a family, which is
                # the one configuration where the shared-core limitation is measurable against data.
                from . import families as _fam
                want = b.get("name")
                try:
                    if not want:
                        found = _fam.discover(ROOT)
                        return self._send(200, {"families": [
                            {"slug": f.slug, "name": f.name, "note": " ".join(f.note.split()),
                             "reference": f.reference,
                             "base": os.path.relpath(f.base_path, ROOT).replace(os.sep, "/"),
                             "variants": [
                                 {"key": v.key, "label": v.label, "is_reference": v.is_reference,
                                  "overrides": v.overrides,
                                  "n_boosters": v.overrides.get("boosters.n_total"),
                                  "published_payload_kg": v.published_kg("payload_kg"),
                                  "published_glom_kg": v.published_kg("glom_kg"),
                                  "published_source": v.published_source("glom_kg")}
                                 for v in f.variants]} for f in found]})
                    f = _fam.find(ROOT, want)
                except _fam.FamilyError as ex:
                    return self._send(400, {"error": str(ex)})
                with _LOCK:
                    sized = _fam.size_family(f, DEFAULT_ASSUMPTIONS)
                    pinned = _fam.pinned_family(f, DEFAULT_ASSUMPTIONS) if b.get("pinned") else []
                return self._send(200, {
                    "slug": f.slug, "name": f.name, "note": " ".join(f.note.split()),
                    "reference": f.reference,
                    "base": os.path.relpath(f.base_path, ROOT).replace(os.sep, "/"),
                    # each variant is openable with no new machinery: it IS the base design plus overrides,
                    # which is exactly what /api/design and /api/size already take
                    "sized": [{"key": r["key"], "label": r["label"], "is_reference": r["is_reference"],
                               "glom_kg": None if r["result"] is None else r["result"].glom_kg,
                               "length_m": None if r["result"] is None else r["result"].geometry.total_length,
                               "liftoff_tw": None if r["result"] is None else r["result"].liftoff_tw,
                               "published_glom_kg": r["published_glom_kg"],
                               "glom_err": r["glom_err"], "error": r["error"],
                               "overrides": r["variant"].overrides} for r in sized],
                    "pinned": [{"key": r["key"], "label": r["label"], "is_reference": r["is_reference"],
                                "n_boosters": r["n_boosters"], "payload_kg": r["payload_kg"],
                                "glom_kg": r["glom_kg"], "liftoff_tw": r["liftoff_tw"],
                                "published_payload_kg": r["published_payload_kg"],
                                "payload_err": r["payload_err"], "flyable": r["flyable"],
                                "reason": r["reason"]} for r in pinned],
                    "caveat": "The two tables err in OPPOSITE directions from the same cause: a real family "
                              "shares one core, sized for its largest member, and this tool never carries a "
                              "core oversized for the mission being flown. Sizing each variant on its own "
                              "gives each a minimal core, so the small variants come out too light; pinning "
                              "the reference core pins one still lighter than the real shared core, so the "
                              "small variants get too much payload. docs/ACCURACY.md 6b.3 and 6b.5."})
            if u.path == "/api/architecture":
                # Pin the stages, change the strap-on count (method M102). The GUI could compare whole
                # designs but not one design's own architecture variants, which is the trade a launcher
                # family is actually built on - one core, several booster counts.
                from . import architecture as _arch
                counts = b.get("counts")
                if counts is not None:
                    try:
                        counts = sorted({int(c) for c in counts})
                    except (TypeError, ValueError):
                        return self._send(400, {"error": "counts must be whole numbers",
                                                "field": "boosters.n_total"})
                    if not counts or counts[0] < 0:
                        return self._send(400, {"error": "give one or more booster counts, none negative",
                                                "field": "boosters.n_total"})
                with _LOCK:
                    p, _ov, base, _ex = _baseline(b)
                    spec = base.spec
                    if b.get("size_core"):
                        rows = []
                        for n in (counts or [spec.boosters.n_total if spec.boosters else 1]):
                            try:
                                r = _arch.core_for_boosters(spec, n, b.get("ground_lit"))
                                rows.append({"n_boosters": n, "flyable": True, "glom_kg": r.glom_kg,
                                             "core_prop_kg": r.stages[0].m_prop_loaded_kg,
                                             "payload_kg": r.payload_mass_kg,
                                             "liftoff_tw": r.liftoff_tw,
                                             "is_reference": bool(spec.boosters
                                                                  and n == spec.boosters.n_total)})
                            except (SizingError, InputError, ValueError,
                                    _arch.ArchitectureError) as ex:
                                rows.append({"n_boosters": n, "flyable": False, "reason": str(ex)})
                        return self._send(200, {"mode": "size_core", "payload_kg": spec.payload_mass_kg,
                                                "rows": rows})
                    try:
                        pv = _arch.pin(base)
                    except _arch.ArchitectureError as ex:
                        return self._send(400, {"error": str(ex), "field": "boosters.n_total"})
                    out = _arch.booster_count_sweep(pv, counts=counts)
                rows = [{"n_boosters": r.n_boosters, "n_ground_lit": r.n_ground_lit, "flyable": r.flyable,
                         "payload_kg": r.payload_kg, "glom_kg": r.glom_kg, "liftoff_tw": r.liftoff_tw,
                         "dv_achieved_mps": r.dv_achieved_mps, "dv_required_mps": r.dv_required_mps,
                         "dv_limited_payload_kg": r.dv_limited_payload_kg,
                         "is_reference": r.is_reference, "reason": r.reason} for r in out]
                return self._send(200, {
                    "mode": "pinned", "booster_label": pv.booster_label,
                    "reference": {"n_boosters": pv.reference_n_boosters,
                                  "n_ground_lit": pv.reference_n_ground_lit,
                                  "payload_kg": base.payload_mass_kg, "glom_kg": base.glom_kg},
                    "rows": rows,
                    # the GUI must not present this as a capability curve without the measured bias
                    "caveat": "The stages are NOT re-sized: this is what this core lifts in another booster "
                              "architecture, not the vehicle a designer would draw for it. Measured against "
                              "the two launcher families that publish a figure for several counts of one core, "
                              "pinning over-predicts the smaller variants by 19-52 % (docs/ACCURACY.md 6b.5). "
                              "One booster either side of the design's own count is the useful range."})
            if u.path == "/api/trade":
                # A declared sweep, run through the same studies module the `trade` subcommand uses.
                import yaml as _yaml
                from .config_io import _Loader
                from . import studies as _st
                p = _safe_design_path(b.get("path") or "")
                with open(p, encoding="utf-8") as fh:
                    decl = _yaml.load(fh, Loader=_Loader)
                if not (decl or {}).get("trade_study"):
                    return self._send(400, {"error": f"{os.path.relpath(p, ROOT)} has no 'trade_study:' block, "
                                                     f"so there is no sweep to run"})
                try:
                    with _LOCK:
                        study = _st.run_trade_study(decl, root=ROOT)
                except ValueError as ex:
                    # the study's own refusals (a misspelt path, a sweep with no values) are messages, not crashes
                    # (review round 50, O1b)
                    return self._send(400, {"error": str(ex), "field": getattr(ex, "field", None)})
                return self._send(200, _study_payload(study, self.workdir))
            if u.path == "/api/compare":
                from . import studies as _st
                paths = [_safe_design_path(x) for x in (b.get("paths") or [])]
                if len(paths) < 2:
                    return self._send(400, {"error": "pick at least two designs to compare"})
                with _LOCK:
                    study = _st.compare_designs(paths, DEFAULT_ASSUMPTIONS)
                return self._send(200, _study_payload(study, self.workdir))
            if u.path == "/api/poster":
                # The vehicle poster: SVG for the tab's preview, PDF for the export - the same figure either way.
                # Poster options change the page only; the design and the stored result are never written.
                st = self._state({"token": [b.get("token", "")]})
                fmt = "pdf" if b.get("format") == "pdf" else "svg"
                from .poster import layout as _pl
                bad = _pl.unknown(b.get("options") if isinstance(b.get("options"), dict) else {})
                if bad:
                    return self._send(400, {"error": bad})
                body = poster_bytes(st, b.get("options") or {}, fmt)
                if fmt == "svg":
                    return self._send(200, body, "image/svg+xml")
                stem = _re.sub(r"[^A-Za-z0-9_.-]+", "_", (st["res"].spec.name or "vehicle")).strip("_") or "vehicle"
                return self._send(200, body, "application/pdf",
                                  {"Content-Disposition": f'attachment; filename="{stem}_poster.pdf"'})
            if u.path == "/api/poster_run":
                return self._send(200, poster_run_missing(self._state({"token": [b.get("token", "")]})))
            if u.path == "/api/report_pdf":
                # The report is already written as HTML for the run; this converts that same file, so the
                # PDF can never disagree with what the Report tab is showing.
                from . import report as _rep
                st = self._state({"token": [b.get("token", "")]})
                # The Report tab builds its HTML in memory and never writes it, so build the SAME document
                # here and convert that file. Converting anything else would risk a PDF that disagrees with
                # what the tab is showing.
                os.makedirs(st["dir"], exist_ok=True)
                html = os.path.join(st["dir"], "design_report.html")
                with open(html, "w", encoding="utf-8") as fh:
                    fh.write(_rep.build_html(st["res"], st["figs"], os.path.relpath(st["design"], ROOT),
                                             os.path.relpath(st["assump"], ROOT),
                                             extras=dict(st.get("extras") or {}, optimised=st.get("opt_note"))))
                pdf, note = _rep.to_pdf(html, os.path.join(st["dir"], "design_report.pdf"))
                if not pdf:
                    return self._send(400, {"error": note or (
                        "no PDF converter found on this machine. The report converts with Chrome or "
                        "wkhtmltopdf; without either, the HTML report is the deliverable - open it in any "
                        "browser and print it, using the A4 print stylesheet it carries.")})
                with open(pdf, "rb") as fh:
                    return self._send(200, fh.read(), "application/pdf",
                                      {"Content-Disposition": 'attachment; filename="design_report.pdf"'})
            if u.path == "/api/optimize":
                p = _safe_design_path(b.get("path") or "config/default_design.yaml")
                with _LOCK:
                    from .optimization import optimize_dv_split
                    spec = load_design(p, DEFAULT_ASSUMPTIONS, b.get("overrides") or None)
                    obj = b.get("objective") or getattr(spec, "optimise_objective", "glom") or "glom"
                    out = optimize_dv_split(spec, objective=obj)
                if not out.get("success"):
                    # This used to come back 200 with a 1e12 "optimum", which the page then wrote into the
                    # user's design as the best split and reported as about a trillion kilograms lighter.
                    # A search that found nothing is a failure and has to arrive as one.
                    return self._send(400, {"error": out.get("note", "no feasible allocation was found"),
                                            "field": "vehicle.dv_fractions"})
                return self._send(200, out)
            return self._send(404, {"error": "not found"})
        except Exception as ex:                              # noqa: BLE001
            return self._err(ex)


def _overrides_yaml(st):
    """The active overrides as a YAML fragment, so a GUI session can be reproduced from the command line."""
    lines = ["# Overrides set in the GUI, on top of:",
             f"#   design:      {os.path.relpath(st['design'], ROOT)}",
             f"#   assumptions: {os.path.relpath(st['assump'], ROOT)}",
             "# Apply them with load_design(design, assumptions, overrides) or paste the values into the design file.",
             "overrides:"]
    if not st["overrides"]:
        lines.append("  {}   # none - the run used the design file as it is")
    for k, v in sorted(st["overrides"].items()):
        lines.append(f"  {k}: {json.dumps(v)}")
    return "\n".join(lines) + "\n"


def serve(port=8000, host="127.0.0.1", open_browser=True, workdir=None):
    Handler.workdir = workdir or Handler.workdir
    os.makedirs(Handler.workdir, exist_ok=True)
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}/"
    print(f"MERLIN {__version__} GUI on {url}")
    print(f"  project:   {ROOT}")
    print(f"  work dir:  {Handler.workdir}")
    print("  Ctrl-C to stop. The YAML files stay the source of truth; the GUI sends overrides on top of them.")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
