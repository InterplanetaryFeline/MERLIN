"""Generate annotated YAML design files for real-vehicle validation cases and propellant-combination comparisons.
Every changed leaf carries its source. t = reference (published figure) | assumed (not found in the sources, estimated) | user."""
import copy, os, sys, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from launch_vehicle.config_io import _Loader

BASE = yaml.load(open(os.path.join(ROOT, "config", "default_design.yaml"), encoding="utf-8"), Loader=_Loader)
OUT = os.path.join(ROOT, "validation")
OUT_EST = os.path.join(OUT, "estimates")      # the cases with MERLIN's own engine and casing mass estimates


def get(d, path):
    for k in path.split("."):
        d = d[int(k)] if isinstance(d, list) else d[k]
    return d


def S(d, path, v, s, t="reference", u=None, desc=None):
    keys = path.split(".")
    cur = d
    for k in keys[:-1]:
        cur = cur[int(k)] if isinstance(cur, list) else cur[k]
    last = keys[-1]
    old = cur.get(last) if isinstance(cur, dict) else None
    cur[last] = dict(v=v, u=(old or {}).get("u", u or "-"), d=(old or {}).get("d", desc or last), s=s, t=t)


TW = {   # published/derived thrust-to-weight ratios used in "rubber-engine" mode (thrust scales with vehicle mass)
    "electron": [(1.49, "Derived: lift-off 190 kN / (13,000 kg x g0), rocketlabusa.com"), (0.9, "Derived: 25.8 kN / ~2.9 t stage-2+payload mass (community-wiki masses, low confidence)")],
    "falcon9": [(1.413, "Derived: 7,607 kN SL thrust / (549,054 kg x g0), NASA/orbitalradar"), (0.74, "Derived: 981 kN / ~136 t stage-2 stack (107.5 t propellant est.)")],
    "titan2": [(1.258, "Derived: 1,900 kN / (154,000 kg x g0), Wikipedia Titan II"), (1.28, "Derived: 445 kN / ~35 t stage-2 stack")],
    "zhuque2": [(1.224, "Derived: 2,628 kN / (219,000 kg x g0), everydayastronaut"), (1.8, "ASSUMED: 784 kN / ~44 t stage-2 stack (masses not published)")],
    "saturn5": [(1.183, "Edberg & Costa Example 3.8 (p.176): T/W0 = 1.183"), (0.75, "Derived: 5,141 kN / ~700 t stack"), (0.60, "Derived: 1,033 kN / ~175 t stack")],
}


#: the real engine each stage flies, where config/engine_database.yaml has that engine (owner, 2026-12-29: "utilize real
#: engines whenever possible"). Only the same engine and variant: not Atlas V's RL10A-4-2 (the database has the -4-1 and
#: the C-1), Electron's vacuum Rutherford, Titan II's LR87/LR91-AJ-5/-7 (the database has the -11), Ariane 6's
#: Vulcain 2.1 and Vinci, H3's LE-9 and LE-5B-3 or Delta II's AJ10-118K. The database holds no solid motors, and a
#: liquid strap-on block cannot name an engine. Solid motors: those the database has (REAL_MOTORS); the strap-ons that
#: are in it (Delta II's GEM-40, Atlas V's AJ-60A) already carry the same published figures, so they are left as typed.
REAL_MOTORS = {"vega": ("P80FW", "Zefiro 23"), "pegasus_xl": ("Orion 50S XL",)}
REAL_ENGINES = {
    "ariane5_eca": ("Vulcain 2", "HM7B"), "atlas5_551": ("RD-180",), "delta2_7920": ("RS-27A",),
    "delta4_heavy": ("RS-68A", "RL10B-2"), "electron": ("Rutherford",), "falcon9": ("Merlin 1D", "Merlin 1D Vacuum"),
    "h2a_202": ("LE-7A", "LE-5B"), "soyuz2_1b": ("RD-108A", "RD-0124"), "saturn5": ("F-1", "J-2", "J-2"),
    "sls_block1": ("RS-25", "RL10B-2"),
}
with open(os.path.join(ROOT, "config", "engine_database.yaml"), encoding="utf-8") as _f:
    _RAW_DB = yaml.safe_load(_f)
_DB = {e["name"]: e for e in (_RAW_DB.get("engines") or []) if isinstance(e, dict)}
_DB_MOTORS = {m["name"]: m for m in (_RAW_DB.get("motors") or []) if isinstance(m, dict)}


def real_engines(name, raw):
    """Name each stage's real engine (REAL_ENGINES). The case's own sourced figures stay: the design wins over a
    database row, and where the two disagree the sizing says so (ENGDB). The engine's published dry mass replaces the
    Edberg & Costa MER, or an assumed mass, where the row has one; a mass the case's own source gives is kept."""
    for i, eng in enumerate(REAL_ENGINES.get(name, ())):
        if not eng:
            continue
        row, e = _DB[eng], raw["stages"][i]["engine"]
        S(e, "from_database", eng, "The engine this stage flies, named so that the engine database supplies what this "
          "case's own sources do not; the case's own figures win where both give one (owner, 2026-12-29)", "reference")
        mm, mt = (e.get("mass_method") or {}).get("v"), (e.get("mass_user_per_engine_kg") or {}).get("t")
        if row.get("mass_kg") and (mm == "mer" or mt == "assumed"):
            S(e, "mass_method", "user", f"The published dry mass of the {eng} from the engine database, in place of "
              + ("the Edberg & Costa mass estimate (Table 8.9)" if mm == "mer" else "an assumed mass"), "reference")
            S(e, "mass_user_per_engine_kg", None, f"Filled from the engine database row '{eng}' ({row['mass_kg']:,.0f} kg)",
              "reference")
    for i, mot in enumerate(REAL_MOTORS.get(name, ())):
        row, m = _DB_MOTORS[mot], raw["stages"][i]["motor"]
        S(m, "from_database", mot, "The motor this stage flies, named so that the engine database supplies what this "
          "case's own sources do not; the case's own figures win where both give one (owner, 2026-12-29)", "reference")
        cm = (m.get("casing_mass_method") or {}).get("v")
        if row.get("casing_k") and cm != "mass_fraction" and (m.get("casing_mass_fraction") or {}).get("v") is None:
            S(m, "casing_mass_method", "mass_fraction", f"The published inert-to-propellant ratio of the {mot} from the "
              f"engine database, in place of the {cm} casing estimate", "reference")
            S(m, "casing_mass_fraction", None, f"Filled from the engine database row '{mot}' ({row['casing_k']})", "reference")


def write(name, raw, meta):
    raw = copy.deepcopy(raw)          # some cases are written twice from the same dict: change only this copy
    if name in TW:
        for i, (tw, src) in enumerate(TW[name]):
            S(raw["stages"][i], "engine.thrust_vac_per_engine_N", None, "rubber-engine mode: thrust follows T/W", "user")
            S(raw["stages"][i], "engine.thrust_to_weight_ignition", tw, src, "reference" if "ASSUMED" not in src else "assumed")
    est = copy.deepcopy(raw)
    real_engines(name, raw)
    massy = lambda r: [(((s.get(b) or {}).get(k) or {}).get("v"), ((s.get(b) or {}).get(k) or {}).get("t"))
                       for s in r["stages"] for b, k in (("engine", "mass_method"), ("engine", "mass_user_per_engine_kg"),
                                                         ("motor", "casing_mass_method"))]
    stale = os.path.join(OUT_EST, name + ".yaml")
    if os.path.exists(stale):
        os.remove(stale)
    if massy(est) != massy(raw):
        # the same case with MERLIN's own estimates of the engine and casing masses (owner, 2026-12-29: one set with the
        # real engines, one that tests the estimates): validation/estimates/, measured beside the main set
        _engine_names(est)
        est["meta"] = dict(meta, name=f"{meta.get('name', name)} (MERLIN engine and motor estimates)",
                           description="The same case with MERLIN's own engine-mass and casing estimates in place of the "
                                       "real engines' published masses, so that it tests the estimates. "
                                       + str(meta.get("description") or ""))
        os.makedirs(OUT_EST, exist_ok=True)
        with open(os.path.join(OUT_EST, name + ".yaml"), "w", encoding="utf-8", newline="\n") as f:
            f.write("# AUTO-GENERATED by tools/make_validation_cases.py - real-vehicle validation case with MERLIN's own "
                    "engine-mass and casing estimates (validation/<name>.yaml flies the real engines).\n")
            yaml.safe_dump(est, f, sort_keys=False, width=220)
    raw = copy.deepcopy(raw)
    _engine_names(raw)
    raw["meta"] = meta
    with open(os.path.join(OUT, name + ".yaml"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# AUTO-GENERATED by tools/make_validation_cases.py - real-vehicle validation case. Sources are in each leaf's 's' field.\n")
        yaml.safe_dump(raw, f, sort_keys=False, width=220)


GENERIC = "Generic LOX/RP-1 "


def _engine_names(raw):
    """The default design's engine labels ("Generic LOX/RP-1 booster engine") came with every case built from it, on
    stages burning LH2, A-50, UDMH or methane: 33 stages in 19 cases, into the reports and the KSP part names
    (review/REVIEW_6.md C1). A stage that names a database engine is labelled with it; any other generic label is
    given the stage's own propellants. Labels only: nothing sized reads them."""
    for st in raw.get("stages") or []:
        e = st.get("engine")
        nm = (e or {}).get("name")
        if not isinstance(nm, dict) or not str(nm.get("v") or "").startswith(GENERIC):
            continue
        db = (e.get("from_database") or {}).get("v") if isinstance(e.get("from_database"), dict) else e.get("from_database")
        ox, fu = (st.get("oxidizer") or {}).get("v"), (st.get("fuel") or {}).get("v")
        if db:
            S(e, "name", db, "the database engine this stage names (engine.from_database)", "reference")
        elif ox and fu:
            S(e, "name", f"Generic {ox}/{fu} {nm['v'][len(GENERIC):]}",
              "Representative placeholder, not a real engine datasheet: named from this stage's propellants", "assumed")


#: a stage diameter whose source is not recorded: stage_common gave it the engine's source, which does not state it
#: (review round 43, P1). The value stays; its source is wanted
NO_D = "Stage diameter: no source for it is recorded yet (the source cited for this stage gives its engine, not its diameter)"


def stage_common(st, name, D, n, F_vac=None, tw=None, isp_vac=None, isp_sl=None, mode="weighted", eps=None, pc=None, L=None, de=None, emb=0.5, src="", t="reference"):
    S(st, "name", name, "label", "user")
    S(st, "diameter_m", D, src)
    e = st["engine"]
    S(e, "n_engines", n, src)
    S(e, "thrust_vac_per_engine_N", F_vac, src, t if F_vac else "user")
    S(e, "thrust_to_weight_ignition", tw, src, t if tw else "user")
    S(e, "isp_vac_s", isp_vac, src, t)
    S(e, "isp_sl_s", isp_sl, src, t if isp_sl else "assumed")
    S(e, "isp_effective_mode", mode, "Edberg & Costa Eq. 4:18 weighting for atmospheric stage / vacuum Isp for upper stage (explicit modelling assumption)", "assumed")
    if eps is not None: S(e, "expansion_ratio", eps[0], eps[1], eps[2])
    if pc is not None: S(e, "chamber_pressure_Pa", pc[0], pc[1], pc[2])
    S(e, "length_m", L, "Assumed engine envelope (not found in sources)", "assumed")
    S(e, "exit_diameter_m", de, "Assumed nozzle exit diameter (not found in sources)", "assumed")
    S(e, "embed_fraction", emb, "Assumed", "assumed")


cases = {}

# User manuals supplied by the owner 2026-12-23 (read 2026-12-23; figures cited with their section or table)
M_EL = "Rocket Lab 'Electron Payload User's Guide' 8.0"
M_EP = "JAXA/IHI 'Epsilon User's Manual'"
M_F9 = "SpaceX 'Falcon User's Guide' (2025-05-09)"
M_D2 = "Boeing/ULA 'Delta II Payload Planners Guide' (December 2006)"
M_AV = "ULA 'Atlas V Launch Services User's Guide' Rev 11 (March 2010)"
M_A5 = "Arianespace 'Ariane 5 User's Manual' Issue 5 Rev 2 (October 2016)"
M_A6 = "Arianespace 'Ariane 6 User's Manual' Issue 2 Rev 0 (March 2021)"
# a second batch, supplied 2026-12-24
M_FF = "Firefly 'Alpha Payload User's Guide' 5.3"
M_H2 = "MHI 'H-IIA User's Manual' Ver. 4.0 (February 2015)"
M_MI = "Northrop Grumman 'Minotaur I User's Guide' Release 3.3 (September 2020)"
M_VC = "Arianespace 'Vega C User's Manual' Issue 0 Rev 0"
M_SLS = "NASA 'Space Launch System Reference Guide' (2022)"
M_S5 = "NASA/MSFC 'Saturn V Flight Manual SA-504'"
M_GT = "NASA 'Project Gemini' (NTRS 19670001419)"

# ------------------------------------------------------------------ Electron (LOX/RP-1, carbon-composite structure)
# The 200 kg is delivered with the Kick Stage (a third, small stage: 40 kg dry, 120 N Curie engine, M_EL p.18). Its
# propellant and Isp are not published, so it is not modelled: this two-stage case carries the payload without it.
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 200.0, "Rocket Lab Electron payload user's guide (supplied by the owner 2026-12-17): 'designed to place payloads of up to 200 kg into a circular SSO at 500 km altitude'; its performance-curve chart agrees (about 198 kg at 500 km on the SSO line). Was 300 kg 'to LEO' from rocketlabusa.com with the 500 km from a secondary site (orbitalradar.com) and an assumed 45 deg, a payload from one source paired with an orbit from another")
S(r, "mission.payload_envelope_diameter_m", 1.0, "Assumed: Electron payload diameter ~1.08 m (eoportal) inside a 1.2 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 1.0, "Assumed envelope length", "assumed")
S(r, "mission.orbit.perigee_altitude_km", 500.0, "Electron payload user's guide: 200 kg to a 500 km circular SSO")
S(r, "mission.orbit.type", "SSO", "Electron payload user's guide: the 200 kg figure is to a sun-synchronous orbit")
S(r, "mission.orbit.inclination_deg", 97.4, "Not used: orbit type SSO works out the inclination from J2 (about 97.4 deg at 500 km)", "reference")
S(r, "mission.launch_site.latitude_deg", 39.26, "Rocket Lab LC-1, Mahia (39.26 deg S; sign irrelevant to speed)")
S(r, "fairing.diameter_m", 1.2, "rocketlabusa.com/electron: diameter 1.2 m")
S(r, "fairing.nose_length_over_D", 0.8, "Assumed so total fairing ~2.5 m (eoportal: fairing length 2.5 m)", "assumed")
S(r, "fairing.material", "composite", "rocketlabusa.com: carbon composite structure")
st = r["stages"]
for i, (name, D) in enumerate((("Electron stage 1", 1.2), ("Electron stage 2", 1.2))):
    S(st[i], "structure_mass_factor", 0.8, "Edberg & Costa p.498: ~20 % mass reduction for composites (Electron is carbon-composite)", "reference")
    S(st[i], "mixture_ratio_OF", 2.6, "Assumed RP-1/LOX O/F (not published for Rutherford in sources)", "assumed")
    S(st[i], "tank.wall_thickness_assumed_m", 0.0015, "Assumed thin composite wall (geometry only)", "assumed")
    S(st[i], "other_equipment_mass_kg", 20.0, "Assumed (batteries, harness)", "assumed")
    S(st[i], "feed_system_mass_per_engine_kg", 3.0, "Assumed", "assumed")
    S(st[i], "separation_hardware_mass_kg", 15.0 if i == 0 else 0.0, "Assumed", "assumed")
    S(st[i], "engine.mass_method", "user", "Rutherford ~20-35 kg (community wiki r/rocketlab, low confidence)", "assumed")
    S(st[i], "engine.mass_user_per_engine_kg", 25.0, "Community-wiki Rutherford mass ~20 kg (low confidence); 25 kg used", "assumed")
    S(st[i], "engine.gimbal_method", "none", "Gimbal mass assumed included in engine mass", "assumed")
    S(st[i], "layout.aft_skirt_over_D", 0.3, "Assumed", "assumed")
    S(st[i], "tank.arrangement", "common_bulkhead", M_EL + ", pp.13: 'linerless common bulkhead tanks for LOx and "
      "RP-1' on both stages. Was 'separate' until 2026-12-23")
stage_common(st[0], "Electron stage 1", 1.2, 9, F_vac=24910.0, isp_vac=311.0, isp_sl=311.0, mode="user", eps=(14.0, "Assumed", "assumed"), pc=(7.0e6, "Assumed", "assumed"), L=0.9, de=0.28, emb=0.5,
             src=M_EL + ", p.12: 9 sea-level Rutherford, 5,600 lbf (24.91 kN) each at sea level, Isp 311 s (the one "
                 "Isp given, used as effective). Was 23 kN from rocketlabusa.com's '190 kN at lift-off / 224 kN peak' "
                 "until 2026-12-23")
S(st[0], "diameter_m", 1.2, "rocketlabusa.com/electron: diameter 1.2 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0]["engine"], "isp_effective_user_s", 311.0, "rocketlabusa.com/electron stage-1 Isp 311 s", "reference")
stage_common(st[1], "Electron stage 2", 1.2, 1, F_vac=25800.0, isp_vac=343.0, mode="vacuum", eps=(100.0, "Assumed", "assumed"), pc=(7.0e6, "Assumed", "assumed"), L=1.3, de=0.75, emb=0.5,
             src=M_EL + ", pp.12-13: single vacuum Rutherford, 5,800 lbf (25.8 kN), Isp 343 s; about 2,000 kg of "
                 "propellant, a burn of about five minutes")
S(st[1], "diameter_m", 1.2, "rocketlabusa.com/electron: diameter 1.2 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(r, "vehicle.dv_fractions", [0.416, 0.584], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.429 / 0.571) from the published stage masses (2026-12-16, re-derived 2026-12-17 for the 200 kg payload; was 0.428 / 0.572 with 300 kg): ideal delta-v per stage over their sum, 9,462 m/s in total (tools/derive_splits.py prints each stage's), stage 1 Isp weighted 1/3 sea level (Edberg & Costa Eq. 4:18), from the stage masses and payload of REF in tools/run_validation.py. Was an assumed starting split, 0.42 / 0.58, which the app sizes whenever it refuses the optimum", "reference")
S(r, "vehicle.payload_adapter_method", "auto", "Edberg & Costa 1st-ed. errata p.443: use m_PAF = 0.15 m_PL for smaller payloads (the Table 8.8 MER's +50 kg constant does not scale down)", "reference")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed"); S(r, "constraints.max_vehicle_length_m", 30.0, "User", "user")
cases["electron"] = (r, dict(name="VAL-Electron", description="Rocket Lab Electron (LOX/RP-1, carbon composite), 200 kg to a 500 km SSO - the real one delivers it with a Kick Stage this case does not model"))

# ------------------------------------------------------------------ Falcon 9 Block 5 (expendable, LOX/RP-1)
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 22800.0, "NASA / SpaceX: payload to LEO 22,800 kg (expendable)")
S(r, "mission.payload_envelope_diameter_m", 3.4, "Model limitation: fairing diameter forced to stage diameter 3.7 m (real fairing 5.2 m)", "assumed")
S(r, "mission.payload_envelope_length_m", 6.5, "Assumed", "assumed")
S(r, "mission.orbit.perigee_altitude_km", 200.0, "Assumed typical reference orbit for the published LEO capability (not stated in sources)", "assumed")
S(r, "mission.orbit.inclination_deg", 28.5, "Assumed (Cape Canaveral)", "assumed")
S(r, "fairing.diameter_m", 3.7, "Model limitation: v1 requires fairing D = upper-stage D (real: 5.2 m, 13 m long per nextspaceflight)", "assumed")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.439, 0.561], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.434 / 0.566) from the published stage masses (2026-12-16): ideal delta-v per stage over their sum, 8,805 m/s in total (tools/derive_splits.py prints each stage's), stage 1 Isp weighted 1/3 sea level (Edberg & Costa Eq. 4:18), from the stage masses and payload of REF in tools/run_validation.py (stage 2 propellant 92,670 kg, wevolver). Was an assumed starting split, 0.40 / 0.60, which the app sizes whenever it refuses the optimum", "reference")
st = r["stages"]
for i in (0, 1):
    S(st[i], "mixture_ratio_OF", 2.4, "Assumed LOX/RP-1 O/F (not in sources)", "assumed")
    S(st[i], "engine.mass_method", "user", "lr.in.psf.lt quickstats: Merlin 1D engine dry ~470 kg (FT), MVac ~490 kg (est.)", "reference")
    S(st[i], "engine.gimbal_method", "none", "Assumed included in engine mass", "assumed")
S(st[0], "engine.mass_user_per_engine_kg", 470.0, "lr.in.psf.lt quickstats: Merlin 1D FT dry mass 470 kg", "reference")
S(st[1], "engine.mass_user_per_engine_kg", 490.0, "lr.in.psf.lt quickstats: MVac ~490 kg (est.)", "reference")
stage_common(st[0], "Falcon 9 stage 1", 3.7, 9, F_vac=8227000.0 / 9, isp_vac=313.0, isp_sl=285.0, eps=(16.0, "wevolver: sea-level Merlin 16:1 nozzle", "reference"), pc=(9.7e6, "Assumed ~9.7 MPa (not in sources)", "assumed"),
             L=2.9, de=0.92, emb=0.5, src="wevolver Falcon 9 Block 5: vacuum thrust 8,227 kN (9 engines), SL 7,607 kN; orbitcodex: Isp 285 SL / 313 vac; diameter 3.7 m (NASA)")
stage_common(st[1], "Falcon 9 stage 2", 3.7, 1, F_vac=981000.0, isp_vac=348.0, mode="vacuum", eps=(165.0, "Assumed (MVac)", "assumed"), pc=(9.7e6, "Assumed", "assumed"), L=3.4, de=3.0, emb=0.5,
             src="wevolver: 981 kN vacuum thrust; orbitcodex: Isp 348 s vacuum")
S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0], "other_equipment_mass_kg", 500.0, "Assumed (landing hardware not modelled; expendable case)", "assumed")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient: compared against the published 70 m)", "user")
for i, f in ((0, round(108300 / 190000, 3)), (1, round(140679 / 220500, 3))):
    S(st[i], "diameter_m", 3.66, M_F9 + ", Sec. 2 vehicle table: diameter 3.66 m (12 ft). Was 3.7 m (NASA) until 2026-12-23")
    S(st[i], "engine.throttle_min_fraction", f, M_F9 + (", Sec. 2: Merlin 1D throttles from 190,000 to 108,300 lbf at "
      "sea level" if i == 0 else ", Sec. 2: MVac throttles from 220,500 to 140,679 lbf") + ". Was 1 (no throttle) until 2026-12-23")
S(st[1], "engine.expansion_ratio", 165.0, M_F9 + ", Sec. 2: MVac 'fixed 165:1 expansion nozzle'")
S(r, "fairing.diameter_m", 5.2, M_F9 + ", Sec. 4: standard fairing 5.2 m outer diameter, 13.2 m high. Was forced to the "
  "3.7 m stage diameter until 2026-12-23 by a model rule that no longer holds. It tapers down to the 3.66 m stage with its own boattail, dropped with it (fairing.boattail, Edberg & Costa p.5)")
S(r, "fairing.material", "composite", M_F9 + ", Sec. 5: 'a composite structure consisting of an aluminum honeycomb core "
  "in between carbon fiber face sheet plies'")
cases["falcon9"] = (r, dict(name="VAL-Falcon9-B5", description="SpaceX Falcon 9 Block 5 expendable (LOX/RP-1), 22.8 t to LEO"))

# ------------------------------------------------------------------ Titan II GLV (hypergolic N2O4 / Aerozine 50)
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 3574.0, "thisdayinaviation: Gemini IV launch mass 3,573.88 kg")
S(r, "mission.payload_envelope_diameter_m", 2.7, "Assumed (Gemini base 3.05 m inside 3.05 m vehicle)", "assumed")
S(r, "mission.payload_envelope_length_m", 5.2, "Gemini 5.79 m overall incl. adapter (thisdayinaviation); assumed 5.2 m", "assumed")
S(r, "mission.orbit.type", "CUSTOM", "Gemini orbit as flown (160 x 272 km, Gemini 8)", "reference")
S(r, "mission.orbit.perigee_altitude_km", 160.0, "thisdayinaviation: Gemini VIII 160 x 271.7 km orbit")
S(r, "mission.orbit.apogee_altitude_km", 272.0, "thisdayinaviation: Gemini VIII 160 x 271.7 km orbit")
S(r, "mission.orbit.inclination_deg", 28.9, "Assumed (Gemini VIII ~28.9 deg)", "assumed")
S(r, "fairing.diameter_m", 3.05, "Titan II diameter 3.05 m (Wikipedia)")
S(r, "fairing.nose_length_over_D", 0.5, "Assumed (Gemini was not under a conventional fairing)", "assumed")
S(r, "vehicle.dv_fractions", [0.408, 0.592], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.406 / 0.594) from the published stage masses (2026-12-16): ideal delta-v per stage over their sum, 9,008 m/s in total (tools/derive_splits.py prints each stage's), stage 1 Isp weighted 1/3 sea level (Edberg & Costa Eq. 4:18), from the stage masses and payload of REF in tools/run_validation.py. Was an assumed starting split, 0.38 / 0.62, which the app sizes whenever it refuses the optimum", "reference")
S(r, "constraints.min_tw_liftoff", 1.1, "Assumed", "assumed")
st = r["stages"]
for i in (0, 1):
    S(st[i], "fuel", "A-50", "Aerozine 50 (Wikipedia Titan II)", "reference"); S(st[i], "oxidizer", "N2O4", "N2O4 (Wikipedia Titan II)", "reference")
    for role in ("fuel", "oxidizer"):
        S(st[i], f"tank.mass_method_{role}", "akin_volume", "Edberg & Costa Table 8.7 (no storable row in Table 8.6)", "reference")
    S(st[i], "tank.insulated_oxidizer", False, "Storable: none", "assumed"); S(st[i], "tank.insulated_fuel", False, "Storable: none", "assumed")
    S(st[i], "tank.order_bottom_to_top", ["fuel", "oxidizer"], "Assumed", "assumed")
    S(st[i], "engine.mass_method", "mer", "Edberg & Costa Table 8.9 (engine masses not found in sources)", "reference")
S(st[0], "mixture_ratio_OF", 1.93, "Wikipedia LR-87: O/F 1.93 (LR87-5)"); S(st[1], "mixture_ratio_OF", 1.86, "Wikipedia LR91: mixture ratio 1.86")
stage_common(st[0], "Titan II stage 1", 3.05, 2, F_vac=1086100.0, isp_vac=296.0, isp_sl=258.0, eps=(8.0, "Wikipedia LR-87: expansion ratio 8", "reference"), pc=(5.4e6, "Wikipedia LR-87-5: 5.4 MPa", "reference"),
             L=2.7, de=1.3, emb=0.5, src="Wikipedia LR-87 (per thrust chamber, 2 per stage): 946.7 kN SL / 1,086 kN vac, Isp 258 / 296 s; Titan II GLV 1,900 kN SL. "
                 + M_GT + ": 'its two first-stage engines produce 430,000 pounds of thrust' (1,913 kN), 'second-stage engine ... 100,000 pounds', 109 ft overall with Gemini, 10 ft diameter")
stage_common(st[1], "Titan II stage 2", 3.05, 1, F_vac=445000.0, isp_vac=316.0, mode="vacuum", eps=(49.2, "Wikipedia LR91: nozzle ratio 49.2", "reference"), pc=(5.93e6, "Wikipedia LR91: 5.93 MPa", "reference"),
             L=3.0, de=2.0, emb=0.5, src="Wikipedia Titan II: stage-2 thrust 445 kN; LR91 Isp 316 s vacuum")
S(st[1], "diameter_m", 3.05, M_GT + ": 10 ft diameter, the vehicle's, taken for both stages", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user"); S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
cases["titan2"] = (r, dict(name="VAL-Titan2-GLV", description="Titan II GLV (N2O4/Aerozine-50 hypergolic), Gemini IV to 160x272 km"))

# ------------------------------------------------------------------ Saturn V (three stages: LOX/RP-1, LOX/LH2, LOX/LH2) to TLI
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 48600.0, "Wikipedia Saturn V: payload to TLI 48,600 kg (Edberg & Costa Example 5.1 uses 50 t)")
S(r, "mission.payload_envelope_diameter_m", 6.0, "Assumed SLA/CSM/LM envelope", "assumed")
S(r, "mission.payload_envelope_length_m", 14.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "CUSTOM", "Translunar injection modelled as a highly eccentric orbit", "assumed")
S(r, "mission.orbit.perigee_altitude_km", 190.0, "Apollo parking/injection altitude ~191 km (Wikipedia)")
S(r, "mission.orbit.apogee_altitude_km", 400000.0, "Assumed lunar-distance apogee for TLI", "assumed")
S(r, "mission.orbit.inclination_deg", 32.5, "Assumed (Apollo TLI inclination ~30-33 deg)", "assumed")
S(r, "mission.losses.model", "user", "Edberg & Costa Table 3.4 / Fig. 3.19 Saturn V losses are used directly", "reference")
S(r, "mission.losses.gravity_mps", 1534.0, "Edberg & Costa Table 3.4 Saturn V (p.180)"); S(r, "mission.losses.drag_mps", 40.0, "Edberg & Costa Table 3.4 Saturn V (p.180)"); S(r, "mission.losses.steering_mps", 243.0, "Edberg & Costa Table 3.4 Saturn V (p.180)")
S(r, "fairing.diameter_m", 6.6, "Equal to S-IVB diameter (model requirement)", "assumed")
S(r, "fairing.nose_length_over_D", 1.0, "Assumed (Apollo LES/SLA)", "assumed")
S(r, "fairing.jettison_at_stage_start", 4, "N+1: carried to burnout (SLA remained through TLI)", "assumed")
S(r, "vehicle.dv_fractions", [0.255, 0.393, 0.352], "Edberg & Costa Example 5.1 (p.284): dv 3,099 / 4,775 / 4,259 m/s")
S(r, "constraints.max_vehicle_length_m", 130.0, "User", "user"); S(r, "constraints.max_accel_g", 9.0, "Assumed", "assumed")
s1, s2 = r["stages"]
s3 = copy.deepcopy(s2)
r["stages"] = [s1, s2, s3]
st = r["stages"]
S(st[0], "mixture_ratio_OF", 2.27, "Assumed F-1 LOX/RP-1 O/F (not in sources)", "assumed")
stage_common(st[0], "S-IC", 10.1, 5, tw=1.183, isp_vac=304.0, isp_sl=263.0, eps=(16.0, "Assumed", "assumed"), pc=(7.0e6, "Assumed", "assumed"), L=5.8, de=3.7, emb=0.4,
             src="Edberg & Costa Example 3.8 (p.176): Isp 264/304 s, T/W0 = 1.183; Wikipedia: S-IC 5 F-1, D 10.1 m, 42 m")
for i, nm, D, n, F, L_, de_ in ((1, "S-II", 10.1, 5, 5141000.0 / 5, 3.4, 2.0), (2, "S-IVB", 6.6, 1, 1033100.0, 3.4, 2.0)):
    for role, other in (("fuel", "LH2"), ("oxidizer", "LOX")):
        S(st[i], role, other, "LH2/LOX (Wikipedia)", "reference")
    S(st[i], "mixture_ratio_OF", 5.0, "Wikipedia: 427 s at 5:1 mixture ratio", "reference")
    S(st[i], "tank.arrangement", "common_bulkhead", "S-II and S-IVB used a common bulkhead (public record; geometry modelled)", "reference")
    S(st[i], "tank.order_bottom_to_top", ["oxidizer", "fuel"], M_S5 + ": the S-II's LH2 tank sits above its LOX tank on "
      "a common bulkhead, and the S-IVB's likewise")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference"); S(st[i], "tank.insulated_oxidizer", True, "Edberg & Costa Table 8.6", "reference")
    S(st[i], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
    S(st[i], "tank.wall_thickness_assumed_m", 0.004, "Assumed", "assumed")
    S(st[i], "tank.dome_aspect_ratio", 3.0, "Assumed shallow domes (S-II/S-IVB common bulkhead is much flatter than a 2:1 ellipsoid)", "assumed")
    stage_common(st[i], nm, D, n, F_vac=F, isp_vac=427.0, mode="vacuum", eps=(27.5, "Assumed J-2", "assumed"), pc=(5.4e6, "Assumed J-2", "assumed"), L=L_, de=de_, emb=0.5,
                 src=f"Wikipedia Saturn V: {nm}: J-2, {F*n/1e3:.0f} kN vac total, Isp 421-427 s")
    S(st[i], "diameter_m", D, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
    S(st[i]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0]["structure_mass_factor"] if False else st[0], "other_equipment_mass_kg", 3000.0, "Assumed (hydraulics, instrumentation)", "assumed")
cases["saturn5"] = (r, dict(name="VAL-SaturnV-TLI", description="Saturn V (LOX/RP-1, LOX/LH2, LOX/LH2), 48.6 t to translunar injection"))

# ------------------------------------------------------------------ Zhuque-2 (LOX/methane)
TQ = "Wikipedia 'TQ-12' infobox (read 2026-12-17)"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 4000.0, "Wikipedia/orbitcodex: Zhuque-2 4,000 kg to LEO (6,000 kg quoted for 200 km in some sources/E variant)")
S(r, "mission.payload_envelope_diameter_m", 3.0, "Assumed", "assumed"); S(r, "mission.payload_envelope_length_m", 3.5, "Assumed (fairing 5.0 m per nextspaceflight)", "assumed")
S(r, "mission.orbit.perigee_altitude_km", 200.0, "Wikipedia: 200 km LEO")
S(r, "mission.orbit.inclination_deg", 45.0, "Assumed (Jiuquan latitude 41 deg)", "assumed")
S(r, "mission.launch_site.latitude_deg", 41.0, "Jiuquan ~41 deg N")
S(r, "fairing.diameter_m", 3.35, "Wikipedia: diameter 3.35 m (fairing equals stage diameter)")
S(r, "fairing.nose_length_over_D", 0.7, "Assumed so fairing ~5 m (nextspaceflight)", "assumed")
S(r, "vehicle.dv_fractions", [0.38, 0.62], "Assumed starting split", "assumed")
st = r["stages"]
for i in (0, 1):
    S(st[i], "fuel", "LCH4", "Liquid methane (Wikipedia Zhuque-2)", "reference")
    S(st[i], "mixture_ratio_OF", 2.92, "Wikipedia 'TQ-12' and 'TQ-11' infoboxes (read 2026-12-17): mixture ratio 2.92. Was an assumed 3.3", "reference")
    S(st[i], "tank.mass_method_fuel", "akin_volume", "Edberg & Costa Table 8.7 (no methane row in Table 8.6)", "reference")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Fig. 8.19 methane insulation", "reference")
stage_common(st[0], "Zhuque-2 stage 1", 3.35, 4, F_vac=745000.0, isp_vac=322.1, isp_sl=284.5, eps=(20.0, "Assumed (the TQ-12 infobox's nozzle ratio of 45 does not say which nozzle it is for)", "assumed"), pc=(10.1e6, TQ + ": chamber pressure 10.1 MPa", "reference"), L=3.0, de=0.95, emb=0.5,
             src="Wikipedia 'Zhuque-2': 4 x TQ-12. " + TQ + ": 658 kN sea level, 745 kN vacuum for the sea-level nozzle, Isp 284.5 s sea level", t="reference")
S(st[0], "diameter_m", 3.35, "Wikipedia 'Zhuque-2': diameter 3.35 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0]["engine"], "isp_sl_s", 284.5, TQ + ": specific impulse, sea level, 284.5 s. Was an assumed 300 s", "reference")
S(st[0]["engine"], "isp_vac_s", 322.1, "DERIVED from " + TQ + ": the sea-level engine's vacuum Isp at the same flow is 284.5 s x 745 kN / 658 kN = 322.1 s (the infobox's 337 s vacuum Isp belongs with the vacuum nozzle). Was an assumed 330 s", "reference")
stage_common(st[1], "Zhuque-2 stage 2", 3.35, 1, F_vac=785000.0, isp_vac=337.0, mode="vacuum", eps=(80.0, "Assumed", "assumed"), pc=(10.1e6, TQ + ": chamber pressure 10.1 MPa", "reference"), L=3.2, de=1.5, emb=0.5,
             src=TQ + ": 785 kN for the vacuum nozzle, Isp 337 s vacuum; everydayastronaut: outlet diameter 1.5 m. "
                 "The 80 kN TQ-11 vernier (Wikipedia 'TQ-11', also 337 s) is NOT modelled: it would add about 10 % to the stage's thrust")
S(st[1], "diameter_m", 3.35, "Wikipedia 'Zhuque-2': diameter 3.35 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[1]["engine"], "isp_vac_s", 337.0, TQ + ": specific impulse, vacuum, 337 s (the TQ-11 vernier's is the same). Was an assumed 355 s", "reference")
S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user"); S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
cases["zhuque2"] = (r, dict(name="VAL-Zhuque2", description="LandSpace Zhuque-2 (LOX/LCH4), 4 t to 200 km LEO"))

for k, (raw, meta) in cases.items():
    write(k, raw, meta)

# ------------------------------------------------------------------ Propellant-combination comparison on ONE mission (the default 10 t LEO, Edberg & Costa loss model)
def combo(name, desc, d1, d2, s1_over, s2_over):
    r = copy.deepcopy(BASE)
    S(r, "vehicle.dv_fractions", [0.44, 0.56], "Same starting split for all combinations (runner re-optimises each)", "assumed")
    S(r, "stages.0.diameter_m", d1, "Chosen so the tanks fit (LH2 needs a larger diameter)", "assumed")
    S(r, "stages.1.diameter_m", d2, "Chosen so the tanks fit", "assumed")
    S(r, "fairing.diameter_m", d2, "Equal to upper-stage diameter (model requirement)", "assumed")
    S(r, "mission.payload_envelope_diameter_m", min(2.7, d2 - 0.3), "Assumed", "assumed")
    for idx, over in ((0, s1_over), (1, s2_over)):
        for k, (v, s, t) in over.items():
            S(r, f"stages.{idx}.{k}", v, s, t)
    write("combo_" + name, r, dict(name="COMBO-" + name, description=desc))

K = lambda: {}
combo("kerolox", "LOX/RP-1 both stages (Merlin-like Isp)", 4.0, 3.0, {"engine.isp_vac_s": (313.0, "Falcon 9 stage-1 Merlin 1D vacuum Isp (orbitcodex)", "reference"), "engine.isp_sl_s": (285.0, "orbitcodex", "reference")},
      {"engine.isp_vac_s": (348.0, "Falcon 9 MVac (orbitcodex)", "reference")})
meth1 = {"fuel": ("LCH4", "Edberg & Costa Table 4.5", "reference"), "mixture_ratio_OF": (3.3, "Assumed typical methalox O/F", "assumed"), "tank.mass_method_fuel": ("akin_volume", "Edberg & Costa Table 8.7", "reference"),
         "tank.insulated_fuel": (True, "Edberg & Costa Fig. 8.19", "reference")}
combo("methalox", "LOX/LCH4 both stages (illustrative Isp)", 4.0, 3.0,
      dict(meth1, **{"engine.isp_vac_s": (340.0, "Illustrative: Edberg & Costa Table 4.1 typical methane-LOX ~370 s theoretical; delivered 340 assumed", "assumed"), "engine.isp_sl_s": (310.0, "Illustrative", "assumed")}),
      dict(meth1, **{"engine.isp_vac_s": (363.0, "Illustrative", "assumed")}))
h1 = {"fuel": ("LH2", "Edberg & Costa Table 4.5", "reference"), "mixture_ratio_OF": (5.5, "Assumed (S-II ~5; RL10 ~5.9)", "assumed"), "tank.insulated_fuel": (True, "Edberg & Costa Table 8.6", "reference"),
      "tank.mass_method_fuel": ("akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference"), "tank.order_bottom_to_top": (["oxidizer", "fuel"], "LOX aft, LH2 forward", "assumed"),
      "engine.expansion_ratio": (40.0, "Assumed", "assumed")}
combo("hydrolox", "LOX/LH2 both stages (illustrative first-stage Isp)", 5.0, 4.0,
      dict(h1, **{"engine.isp_vac_s": (410.0, "ASSUMED RS-68-class value (not in sources)", "assumed"), "engine.isp_sl_s": (360.0, "ASSUMED", "assumed"), "engine.n_engines": (2, "Assumed", "assumed"),
                  "engine.exit_diameter_m": (2.0, "Assumed", "assumed"), "engine.length_m": (3.5, "Assumed", "assumed")}),
      dict(h1, **{"engine.isp_vac_s": (465.5, "orbitcodex: RL10B-2 vacuum Isp 465.5 s", "reference"), "engine.expansion_ratio": (280.0, "Assumed", "assumed"), "engine.exit_diameter_m": (2.15, "ULA: RL10B-2 nozzle ext. 84.5 in", "reference")}))
combo("kerolox_hydrolox", "LOX/RP-1 first stage + LOX/LH2 upper stage", 4.0, 4.0,
      {"engine.isp_vac_s": (313.0, "Falcon 9 Merlin (orbitcodex)", "reference"), "engine.isp_sl_s": (285.0, "orbitcodex", "reference")},
      dict(h1, **{"engine.isp_vac_s": (465.5, "orbitcodex: RL10B-2", "reference"), "engine.expansion_ratio": (280.0, "Assumed", "assumed"), "engine.exit_diameter_m": (2.15, "ULA RL10B-2", "reference")}))
hyp1 = lambda i: {"fuel": ("A-50", "Titan II (Wikipedia)", "reference"), "oxidizer": ("N2O4", "Titan II (Wikipedia)", "reference"), "tank.mass_method_fuel": ("akin_volume", "Edberg & Costa Table 8.7", "reference"),
                  "tank.mass_method_oxidizer": ("akin_volume", "Edberg & Costa Table 8.7", "reference"), "tank.insulated_oxidizer": (False, "Storable", "assumed"),
                  "mixture_ratio_OF": ((1.93, "Wikipedia LR-87", "reference") if i == 0 else (1.86, "Wikipedia LR91", "reference"))}
combo("hypergolic", "N2O4/Aerozine-50 both stages (Titan II engine Isp)", 4.0, 3.0,
      dict(hyp1(0), **{"engine.isp_vac_s": (296.0, "Wikipedia LR-87-AJ-7 vacuum Isp", "reference"), "engine.isp_sl_s": (258.0, "Wikipedia LR-87 sea-level Isp", "reference")}),
      dict(hyp1(1), **{"engine.isp_vac_s": (316.0, "Wikipedia LR91 vacuum Isp", "reference")}))
print("wrote", sorted(os.listdir(OUT)))


# =====================================================================================================
# v0.3 additions: solid-motor vehicles and vehicles with strap-on boosters.
# Every number below carries its source in the leaf's 's' field; 't' = reference (published) or assumed.
# =====================================================================================================
def L(v, u, d, s, t):
    return dict(v=v, u=u, d=d, s=s, t=t)


#: Where each casing relation's authority comes from. This replaced a single hardcoded "Edberg & Costa Eq. 8:18"
#: string, which was wrong the moment any case stopped using Edberg & Costa's constant.
CASING_DESC = ("in_range | book_steel | book_composite | kibbey_high | kibbey_medium | kibbey_low | zandbergen_* | "
               "star_motor | mass_fraction | user_mass")
CASING_SRC = {
    "book_steel": ("Edberg & Costa Eq. 8:18 / Table 8.6 p.494: k_SRM = 0.135 for a steel case. Kept for steel cases "
                   "deliberately - measured on Ariane 5's segmented-steel EAP and Scout's Algol, this flat "
                   "constant lands within -2 % to +5 % where kibbey_medium is 45-49 % light"),
    "book_composite": ("Edberg & Costa Eq. 8:18 / p.490: k = 0.1154 for graphite-epoxy. A flat fraction with no scale "
                       "term, so it predicts the same inert fraction for a 141 t P120C as for a 215 kg "
                       "Altair; measured +52 % median stage-inert bias over the 16 published solid stages"),
    "in_range": ("Each relation inside the propellant range it was fitted to: the STAR-motor fit (motor only, with "
                 "MERLIN's skirts and equipment added) within its "
                 + "-".join(f"{x:,.0f}" for x in __import__("launch_vehicle.solid_inert", fromlist=["x"]).STAR_VALID_KG)
                 + " kg range, Kibbey's nominal relation (NTRS 20190027424 Table 3, the whole stage) above. Measured in "
                 "docs/SOLID_RELATIONS_DATA.md"),
    "kibbey_medium": ("Kibbey (NASA MSFC, NTRS 20190027424) Table 3 nominal technology, size-dependent "
                      "f_i = 0.075 + 0.0030 (m_p/4536)^(-2/3). The default for a composite case; measured beside the "
                      "alternatives in docs/SOLID_RELATIONS_DATA.md"),
    "kibbey_high": ("Kibbey (NASA MSFC, NTRS 20190027424) Table 3 conservative technology: "
                    "f_i = 0.111 + 0.0052 (m_p/4536)^(-2/3)"),
    "kibbey_low": ("Kibbey (NASA MSFC, NTRS 20190027424) Table 3 advanced technology: "
                   "f_i = 0.060 + 0.0018 (m_p/4536)^(-2/3)"),
    "star_motor": ("Fitted inside this tool to 55 STAR motors, 25-4,300 kg of propellant: "
                   "f = 0.0602 + 0.0051 (m_p/4536)^(-2/3), MAPE 14 %. UPPER-STAGE CLASS ONLY"),
}


def motor_block(name, thrust_mode, *, tw=None, F=None, tb=None, isp_vac=None, isp_sl=None, mode="vacuum",
                eps=20.0, eps_src="Assumed nozzle area ratio", pc=5.0e6, pc_src=None, cstar=1577.0, emb=0.3,
                casing="book_steel", k=None, mcase=None, vf=1.12, AR=1.0, AR_src=None, wall=0.005,
                nozzle="book_mer", de=None, ln=None, src="", isp_t="reference"):
    """Build an annotated 'motor' block for a serial solid stage."""
    return {
        "name": L(name, "-", "Motor label", src or "Published motor designation", "reference"),
        "n_motors": L(1, "-", "One casing per serial solid stage", "Edberg & Costa Sec. 8.5 (p.486)", "reference"),
        "thrust_mode": L(thrust_mode, "-", "tw_ignition | fixed_thrust | burn_time", "Modelling choice", "user"),
        "thrust_to_weight_ignition": L(tw, "-", "Sea-level lift-off T/W (tw_ignition mode)", src if tw else "Not used", "reference" if tw else "user"),
        "thrust_vac_total_N": L(F, "N", "Total vacuum thrust (fixed_thrust mode)", src if F else "Not used", "reference" if F else "user"),
        "burn_time_s": L(tb, "s", "Motor action time (burn_time mode)", src if tb else "Not used", "reference" if tb else "user"),
        "isp_vac_s": L(isp_vac, "s", "Vacuum specific impulse", src, isp_t),
        "isp_sl_s": L(isp_sl, "s", "Sea-level specific impulse", src if isp_sl else "Not applicable", isp_t if isp_sl else "assumed"),
        "isp_effective_mode": L(mode, "-", "vacuum | weighted | user", "Edberg & Costa Eq. 4:18 weighting for an atmospheric stage; vacuum Isp for upper stages", "assumed"),
        "isp_sl_weight": L(1.0 / 3.0, "-", "Sea-level weight when mode = weighted", "Edberg & Costa Eq. 4:18 (p.225)", "reference"),
        "isp_effective_user_s": L(None, "s", "Explicit effective Isp", "Not used", "user"),
        "expansion_ratio": L(eps, "-", "Nozzle area expansion ratio", eps_src, "assumed"),
        "chamber_pressure_Pa": L(pc, "Pa", "Average chamber pressure", pc_src or "Assumed (typical 4-7 MPa for large SRMs)",
                                 "reference" if pc_src else "assumed"),
        "cstar_mps": L(cstar, "m/s", "Characteristic exhaust velocity", "Edberg & Costa Table 4.7 row 3 (p.238): c* = 1,577 m/s", "reference"),
        "nozzle_geometry_method": L(nozzle, "-", "book_mer (Eqs. 8:28/8:30) | user", "Edberg & Costa Sec. 8.7.7 (pp.507-511)", "reference"),
        "exit_diameter_m": L(de, "m", "Nozzle exit diameter", "Computed by book_mer" if de is None else "Published/assumed", "user" if de is None else "assumed"),
        "nozzle_length_m": L(ln, "m", "Protruding nozzle length", "Computed by book_mer" if ln is None else "Published/assumed", "user" if ln is None else "assumed"),
        "embed_fraction": L(emb, "-", "Fraction of the nozzle submerged in the aft dome/skirt", "Assumed", "assumed"),
        "casing_mass_method": L(casing, "-", CASING_DESC, CASING_SRC.get(casing, "Edberg & Costa Eq. 8:18 / p.490"),
                                "reference"),
        "casing_mass_fraction": L(k, "-", "Casing mass / propellant mass (mass_fraction method)", "Published inert/propellant ratio" if k else "Not used", "reference" if k else "user"),
        "casing_mass_kg": L(mcase, "kg", "Casing mass (user_mass method)", "Published empty mass" if mcase else "Not used", "reference" if mcase else "user"),
        "casing_volume_factor": L(vf, "-", "Casing volume / propellant volume", "Edberg & Costa Eq. 8:24 (p.489): 1.12", "reference"),
        "dome_aspect_ratio": L(AR, "-", "R/h of the casing domes (1 = hemispherical)",
                               AR_src or "Edberg & Costa p.489 recommends hemispherical domes for SRMs", "assumed" if AR_src else "reference"),
        "wall_thickness_assumed_m": L(wall, "m", "Casing wall thickness used for internal/external geometry", "Assumed", "assumed"),
        "tvc_mass_kg": L(0.0, "kg", "TVC outside the casing MER", "Edberg & Costa p.490: TVC is inside the casing MER", "reference"),
        "igniter_mass_kg": L(0.0, "kg", "Igniter outside the casing MER", "Edberg & Costa p.489: igniter is inside the casing MER", "reference"),
    }


def solidify(st, name, D, propellant, mot, *, sep=0.0, other=0.0, aft=0.30, fwd=0.20, smf=1.0, margin=0.10,
             resid=0.0, src="", avionics=None, maxlen=None):
    """Turn a (liquid) stage template into an annotated solid stage."""
    for key in ("tank", "engine", "fuel", "oxidizer", "mixture_ratio_OF",
                "feed_system_mass_per_engine_kg", "pressurant_mass_fraction_of_propellant"):
        st.pop(key, None)
    st["name"] = L(name, "-", "Stage label", "User", "user")
    st["stage_type"] = L("solid", "-", "liquid | solid", "Published: solid motor stage", "reference")
    st["propellant"] = L(propellant, "-", "Key into the solid-propellant library", "Edberg & Costa Table 4.7 (p.238)", "reference")
    st["diameter_m"] = L(D, "m", "Motor case external diameter", src, "reference")
    st["residual_fraction"] = L(resid, "-", "Residual propellant fraction", "Edberg & Costa p.489: SRM sizing assumes complete combustion", "reference")
    st["loading_margin_fraction"] = L(0.0, "-", "Loading margin", "Edberg & Costa p.489: cast grain, no loading margin", "reference")
    st["startup_time_s"] = L(0.0, "s", "Start-up propellant time", "Edberg & Costa p.489: ignition assumed instantaneous", "reference")
    st["structure_mode"] = L("bottom_up", "-", "Component build-up", "User", "user")
    st["structural_factor_s"] = L(None, "-", "Unused in bottom_up mode", "n/a", "user")
    st["separation_hardware_mass_kg"] = L(sep, "kg", "Stage separation hardware", "Assumed", "assumed")
    st["other_equipment_mass_kg"] = L(other, "kg", "Other equipment lumped", "Assumed", "assumed")
    st["structure_mass_factor"] = L(smf, "-", "Multiplier on unpressurised-structure MERs", "Edberg & Costa p.498 (~0.8 for composites); 1.0 = metallic", "reference")
    st["inert_mass_margin_fraction"] = L(margin, "-", "Mass-growth margin on dry components", "Assumed", "assumed")
    if avionics is not None:
        st["avionics_mass_override_kg"] = L(avionics, "kg", "Avionics mass on this stage", "Assumed", "assumed")
    if maxlen is not None:
        st["max_length_m"] = L(maxlen, "m", "Maximum stage length", "Assumed", "assumed")
    lay = st["layout"]
    lay["aft_skirt_over_D"] = L(aft, "-", "Aft skirt length / D", "Assumed", "assumed")
    lay["fwd_skirt_over_D"] = L(fwd, "-", "Forward skirt length / D", "Assumed", "assumed")
    lay.pop("intertank_over_D", None)
    st["motor"] = mot
    return st


def boosters_block(name, n, n_gl, kind, *, propellant=None, fuel=None, ox=None, of=None, isp_vac, isp_sl=None,
                   mode="weighted", m_prop, tb, inert_method="user_mass", inert_kg=None, inert_k=None,
                   D, nose=1.5, gap=0.25, z0=0.0, de=1.0, ln=1.2, attach=0.0, margin=0.0, resid=0.0, src=""):
    return {
        "name": L(name, "-", "Booster label", src, "reference"),
        "type": L(kind, "-", "solid | liquid", src, "reference"),
        "n_total": L(n, "-", "Number of strap-on boosters", src, "reference"),
        "n_ground_lit": L(n_gl, "-", "How many ignite at lift-off (the rest ignite at ground-lit burnout)", src, "reference"),
        "attach_stage": L(1, "-", "Stage the boosters burn with", "User", "user"),
        "propellant": L(propellant, "-", "Solid propellant key", "Edberg & Costa Table 4.7" if propellant else "n/a", "reference" if propellant else "user"),
        "fuel": L(fuel, "-", "Liquid booster fuel", "n/a" if not fuel else src, "user" if not fuel else "reference"),
        "oxidizer": L(ox, "-", "Liquid booster oxidiser", "n/a" if not ox else src, "user" if not ox else "reference"),
        "mixture_ratio_OF": L(of, "-", "Liquid booster O/F", "n/a" if not of else src, "user" if not of else "assumed"),
        "isp_vac_s": L(isp_vac, "s", "Vacuum Isp of one booster", src, "reference"),
        "isp_sl_s": L(isp_sl, "s", "Sea-level Isp of one booster", src if isp_sl else "n/a", "assumed"),
        "isp_effective_mode": L(mode, "-", "Effective-Isp convention", "Edberg & Costa Eq. 4:18; the Shuttle exercise (pp.323-324) uses it for strap-ons too", "reference"),
        "isp_sl_weight": L(1.0 / 3.0, "-", "Sea-level weight", "Edberg & Costa Eq. 4:18", "reference"),
        "propellant_mass_each_kg": L(m_prop, "kg", "Mission propellant per booster", src, "reference"),
        "burn_time_s": L(tb, "s", "Booster burn time", src, "reference"),
        "residual_fraction": L(resid, "-", "Residual propellant", "Edberg & Costa p.489", "reference"),
        "inert_mass_method": L(inert_method, "-", "book_steel | book_composite | mass_fraction | user_mass", "Published empty mass used where available", "reference"),
        "inert_mass_fraction": L(inert_k, "-", "Inert / propellant ratio", src if inert_k else "n/a", "reference" if inert_k else "user"),
        "inert_mass_each_kg": L(inert_kg, "kg", "Inert mass per booster", src if inert_kg else "n/a", "reference" if inert_kg else "user"),
        "inert_mass_margin_fraction": L(margin, "-", "Margin on booster dry mass", "0: the published empty mass is flight hardware", "assumed"),
        "diameter_m": L(D, "m", "Booster external diameter", src, "reference"),
        "dome_aspect_ratio": L(1.0, "-", "Hemispherical domes", "Edberg & Costa p.489", "reference"),
        "nose_length_over_D": L(nose, "-", "Nose cone length / diameter", "Assumed", "assumed"),
        "base_z_offset_m": L(z0, "m", "Booster nozzle exit plane above the core nozzle exit plane", "Assumed", "assumed"),
        "radial_gap_m": L(gap, "m", "Radial gap between core and booster surfaces", "Assumed", "assumed"),
        "exit_diameter_m": L(de, "m", "Booster nozzle exit diameter", "Assumed", "assumed"),
        "nozzle_length_m": L(ln, "m", "Protruding nozzle length", "Assumed", "assumed"),
        "attach_hardware_mass_each_kg": L(attach, "kg", "Attach/separation hardware per booster", "Assumed (0 when the published empty mass already includes it)", "assumed"),
        "casing_volume_factor": L(1.12, "-", "Casing volume / propellant volume", "Edberg & Costa Eq. 8:24", "reference"),
        "wall_thickness_assumed_m": L(0.006, "m", "Casing wall thickness for geometry", "Assumed", "assumed"),
    }


def add_stage(r, n):
    """Make the stage list n entries long by copying the last stage template."""
    while len(r["stages"]) < n:
        r["stages"].append(copy.deepcopy(r["stages"][-1]))
    r["stages"] = r["stages"][:n]
    return r["stages"]


new = {}
PEG = "Northrop Grumman 'Pegasus User's Guide' Release 8.2 (September 2020)"
#: its motor table; the Isp there is in N s/kg ("Vacuum Specific Impulse Effective, delivered"), divided here by g0 = 9.80665.
#: Until 2026-12-25 the case carried Wikipedia's 284.6 / 283.8 / 281.7 s, the N s/kg figures divided by 10 (owner's documents)
PEG_MOTORS = PEG + " Fig. 2-4 (p.17)"
# ------------------------------------------------------------------ Pegasus XL (3 solid stages, air-launched)
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 450.0, PEG + " Fig. 3-3 (p.21), read off: about 450 kg to a 200 km circular orbit at 28.5 deg from the Eastern Range, without HAPS; the 38 in. separation system is booked on the vehicle side")
S(r, "mission.payload_envelope_diameter_m", 1.153, PEG + " Fig. 5-1 (p.40): payload static envelope 115.3 cm diameter (97 cm interface)")
S(r, "mission.payload_envelope_length_m", 2.138, PEG + " Fig. 5-1 (p.40): payload static envelope 213.8 cm long above the interface plane, tapering to 70.9 cm at its top")
S(r, "mission.orbit.perigee_altitude_km", 200.0, PEG + " Fig. 3-3 (p.21): 200 km circular")
S(r, "mission.orbit.inclination_deg", 28.5, PEG + " Fig. 3-3 (p.21): 28.5 deg from the Eastern Range")
S(r, "mission.launch_site.latitude_deg", 28.5, "Assumed drop point at the orbit inclination; the guide's 28.5 deg curve is flown from the Eastern Range (Fig. 3-3, p.21)", "assumed")
S(r, "mission.losses.model", "user", "Air launch: Edberg & Costa's loss regression was fitted to ground launches", "reference")
S(r, "mission.losses.gravity_mps", 900.0, "ASSUMED for an air-launched, wing-lifted profile: well below the ground-launch range of Edberg & Costa Table 3.4 (1,150-1,534 m/s, p.180)", "assumed")
S(r, "mission.losses.drag_mps", 322.0, "Edberg & Costa 1st-ed. errata pp.165/183: Pegasus' first flight indicated a drag loss of 322 m/s [Mosier, Harris, Richards, Rovner & Carroll, 'Pegasus First Mission - Flight Results', AIAA/USU Small Satellite Conf. 1990]. The errata notes this contradicts the assumption that air launch has low drag loss", "reference")
S(r, "mission.losses.steering_mps", 100.0, "ASSUMED", "assumed")
S(r, "mission.losses.other_allowance_mps", 67.0, PEG + " Fig. 3-3 (p.21): 67 m/s (220 ft/s) guidance reserve maintained in the quoted performance")
r["mission"]["air_launch"] = {
    "release_speed_mps": L(242.0, "m/s", "Carrier release speed", PEG + " Sec. 2.1 (p.13) and 3.1 (p.19): Mach 0.82 at release; 0.82 x 295.1 m/s, the speed of sound of the standard atmosphere at 11,900 m (216.65 K)", "reference"),
    "release_altitude_m": L(11900.0, "m", "Carrier release altitude", PEG + " Sec. 2.1 (p.13): about 11,900 m (39,000 ft); stage 1 ignites five seconds after release, a fall this model leaves out", "reference"),
    "flight_path_angle_deg": L(0.0, "deg", "Release flight-path angle", "Assumed level release", "assumed")}
S(r, "fairing.diameter_m", 1.27, PEG + " Fig. 2-3 (p.15): 127.0 cm (50.0 in.)")
S(r, "fairing.radial_clearance_m", 0.0585, PEG + " Figs. 2-3 and 5-1, derived: the 115.3 cm static envelope inside the 127.0 cm fairing leaves (127.0 - 115.3) / 2 = 5.85 cm for the wall and the gap; the guide's envelope already allows for both", "reference")
S(r, "fairing.nose_length_over_D", 1.22, PEG + " Figs. 2-3 and 5-1 (pp.15, 40), derived: tip at STA 1,741 cm, payload interface at STA 1,475.4 cm, ogive mate 111.0 cm above the interface, so an ogive 154.6 cm long on a 127.0 cm fairing", "reference")
S(r, "fairing.material", "composite", PEG + " Sec. 2.1.2 (p.16): two graphite composite shell halves")
S(r, "fairing.jettison_at_stage_start", 3, PEG + " Sec. 3.1 (p.19) jettisons it during the stage 2 burn, about 121 s after drop; this input takes a stage start, and stage 3's is the later, conservative one", "assumed")
S(r, "vehicle.dv_fractions", [0.391, 0.379, 0.230], "Derived from the published stage masses (ideal dv per stage); the runner also re-optimises", "assumed")
S(r, "constraints.max_vehicle_length_m", 35.0, "User (lenient; compared against the published 16.9 m)", "user")
S(r, "constraints.min_tw_liftoff", 0.8, "Air-launched: no pad lift-off T/W requirement", "assumed")
S(r, "constraints.max_accel_g", 12.0, "Assumed", "assumed")
st = add_stage(r, 3)
solidify(st[0], "Orion 50S XL", 1.28, "HTPB_AP_AL20",
         motor_block("Orion 50S XL", "burn_time", tb=68.6, isp_vac=290.2, mode="vacuum", eps=8.0,
                     eps_src="ASSUMED: a low area ratio keeps the exit cone inside the 1.28 m body", pc=7.515e6,
                     pc_src=PEG_MOTORS + ": average pressure 7,515 kPa", casing="kibbey_medium",
                     src=PEG_MOTORS + ": inert 1,369 kg (with the wing saddle, truss and fasteners), propellant 15,014 kg, maximum vacuum thrust 726 kN, effective vacuum Isp 2,846 N s/kg = 290.2 s, burn 68.6 s"),
         sep=20.0, other=60.0, src=PEG_MOTORS + ": diameter 128 cm", margin=0.10)
solidify(st[1], "Orion 50 XL", 1.28, "HTPB_AP_AL20",
         motor_block("Orion 50 XL", "burn_time", tb=69.4, isp_vac=289.4, mode="vacuum", eps=40.0,
                     eps_src="Assumed (upper stage)", pc=7.026e6, pc_src=PEG_MOTORS + ": average pressure 7,026 kPa",
                     casing="kibbey_medium",
                     src=PEG_MOTORS + ": inert 416 kg, propellant 3,925 kg, maximum vacuum thrust 196 kN, effective vacuum Isp 2,838 N s/kg = 289.4 s, burn 69.4 s"),
         sep=12.0, other=20.0, src=PEG_MOTORS + ": diameter 128 cm")
solidify(st[2], "Orion 38", 0.97, "HTPB_AP_AL20",
         motor_block("Orion 38", "burn_time", tb=68.5, isp_vac=287.3, mode="vacuum", eps=60.0,
                     eps_src="Assumed (upper stage)", pc=4.523e6, pc_src=PEG_MOTORS + ": average pressure 4,523 kPa",
                     casing="kibbey_medium", AR=1.4,
                     AR_src="ASSUMED shallower domes: two hemispheres alone would exceed this small motor's volume",
                     src=PEG_MOTORS + ": inert 126 kg, propellant 770 kg, maximum vacuum thrust 36 kN, effective vacuum Isp 2,817 N s/kg = 287.3 s, burn 68.5 s"),
         sep=0.0, other=15.0, src=PEG_MOTORS + ": diameter 97 cm")
S(r, "vehicle.payload_adapter_method", "auto", "Edberg & Costa 1st-ed. errata p.443: 0.15 m_PL for smaller payloads", "reference")
S(r, "mission.launch_site.launched_from", "air", PEG + " Sec. 2.1 (p.13): carried to the release point under an L-1011", desc="ground | air: from a launch pad, or dropped from a carrier aircraft")
new["pegasus_xl"] = (r, dict(name="VAL-PegasusXL", description="Northrop Grumman Pegasus XL, 3 solid stages, air-launched, 450 kg to 200 km"))

# ------------------------------------------------------------------ Vega (3 solid stages + liquid AVUM)
VG = "Wikipedia 'Vega (rocket)' stage table / infobox"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 1430.0, VG + ": 1,430 kg to 700 km polar (Arianespace quotes 1,500 kg)")
S(r, "mission.payload_envelope_diameter_m", 2.2, "Assumed inside the 2.6 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 3.5, "Assumed", "assumed")
S(r, "mission.orbit.type", "LEO", "Circular polar orbit", "reference")
S(r, "mission.orbit.perigee_altitude_km", 700.0, VG + ": 700 km reference orbit")
S(r, "mission.orbit.inclination_deg", 90.0, VG + ": polar (90 deg)")
S(r, "mission.launch_site.latitude_deg", 5.24, "Kourou (CSG) latitude 5.24 deg N")
S(r, "fairing.diameter_m", 2.6, VG + ": fairing diameter 2.6 m")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "fairing.material", "composite", "Assumed composite fairing", "assumed")
S(r, "fairing.jettison_at_stage_start", 4, "Assumed jettison at AVUM ignition", "assumed")
S(r, "vehicle.dv_fractions", [0.278, 0.260, 0.394, 0.068], "Derived from the published stage masses (ideal dv per stage); the runner also re-optimises", "assumed")
r["mission"]["losses"]["ascent_time_override_s"] = L(320.0, "s", "Ascent time used by the loss regression",
    "P80 107 s + Zefiro 23 77 s + Zefiro 9 120 s + separations (the AVUM burns after a coast and is excluded)", "reference")
S(r, "constraints.max_vehicle_length_m", 60.0, "User (lenient; compared against the published 30 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed")
S(r, "constraints.max_accel_g", 12.0, "Assumed", "assumed")
st = add_stage(r, 4)
solidify(st[0], "P80FW", 3.0, "HTPB_AP_AL20",
         motor_block("P80FW", "burn_time", tb=107.0, isp_vac=280.0, isp_sl=240.0, mode="weighted", eps=16.0,
                     eps_src="Assumed", pc=7.0e6, casing="kibbey_medium",
                     src=VG + ": propellant 88,365 kg, dry 7,330 kg, 2,261 kN, Isp 280 s, burn 107 s"),
         sep=60.0, other=80.0, src=VG + ": P80 diameter 3.0 m")
solidify(st[1], "Zefiro 23", 1.9, "HTPB_AP_AL20",
         motor_block("Zefiro 23", "burn_time", tb=77.0, isp_vac=287.5, mode="vacuum", eps=30.0,
                     eps_src="Assumed", pc=6.0e6, casing="kibbey_medium",
                     src=VG + ": propellant 24,000 kg, dry 1,950 kg (table), 871 kN, Isp 287.5 s, burn 77 s"),
         sep=35.0, other=40.0, src=VG + ": diameter 1.9 m")
solidify(st[2], "Zefiro 9", 1.9, "HTPB_AP_AL20",
         motor_block("Zefiro 9", "burn_time", tb=120.0, isp_vac=296.0, mode="vacuum", eps=56.0,
                     eps_src="Assumed", pc=5.0e6, casing="kibbey_medium",
                     src=VG + ": propellant 10,500 kg, dry 915 kg (table), 260 kN, Isp 296 s, burn 120 s"),
         sep=20.0, other=30.0, src=VG + ": diameter 1.9 m")
# AVUM: liquid storable upper stage (kept as a liquid stage)
s4 = st[3]
S(s4, "name", "AVUM", "label", "user")
S(s4, "fuel", "UDMH", VG + ": AVUM uses UDMH/N2O4")
S(s4, "oxidizer", "N2O4", VG + ": AVUM uses UDMH/N2O4")
S(s4, "mixture_ratio_OF", 2.0, "ASSUMED storable O/F (not published in the source)", "assumed")
S(s4, "diameter_m", 1.9, VG + ": AVUM diameter 1.9 m (stage table)")
S(s4, "residual_fraction", 0.02, "Edberg & Costa Table 8.3", "reference")
S(s4, "loading_margin_fraction", 0.0, "Assumed", "assumed")
S(s4, "startup_time_s", 1.0, "Edberg & Costa Table 8.3", "reference")
S(s4, "separation_hardware_mass_kg", 0.0, "Payload separation on the adapter", "assumed")
S(s4, "other_equipment_mass_kg", 30.0, "Assumed (AVUM avionics bay carries the vehicle avionics)", "assumed")
for role in ("fuel", "oxidizer"):
    S(s4, f"tank.mass_method_{role}", "akin_volume", "Edberg & Costa Table 8.7 (no storable row in Table 8.6)", "reference")
    S(s4, f"tank.insulated_{role}", False, "Storable propellants", "assumed")
AVUM_TANKS = ("European Spaceflight, 'The case of the missing Vega AVUM propellant tanks' (2023): four spherical tanks, in a stage 1.9 m wide "
              "and 1.74 m tall, so they cannot stand on each other")
S(s4, "tank.arrangement", "side_by_side", AVUM_TANKS, "reference")
S(s4, "tank.dome_aspect_ratio", 1.0, AVUM_TANKS, "reference")
stage_common(s4, "AVUM", 1.9, 1, F_vac=2450.0, isp_vac=315.5, mode="vacuum", eps=(100.0, "Assumed", "assumed"),
             pc=(1.0e6, "Assumed pressure-fed", "assumed"), L=1.0, de=0.5, emb=0.5,
             src=VG + ": AVUM 2.45 kN, Isp 315.5 s, propellant 550 kg, dry 131 kg (table)")
S(s4, "diameter_m", 1.9, VG + ": AVUM diameter 1.9 m (stage table)", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(s4, "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(s4, "engine.mass_method", "user", "Small pressure-fed engine; MER not applicable at this thrust", "assumed")
S(s4, "engine.mass_user_per_engine_kg", 15.0, "ASSUMED small storable engine mass", "assumed")
S(s4, "engine.gimbal_method", "none", "Assumed included", "assumed")
S(s4, "feed_system_mass_per_engine_kg", 5.0, "Assumed", "assumed")
S(s4, "pressurant_mass_fraction_of_propellant", 0.03, "Assumed pressure-fed system", "assumed")
S(r, "vehicle.payload_adapter_method", "auto", "Edberg & Costa 1st-ed. errata p.443: 0.15 m_PL for smaller payloads", "reference")
new["vega"] = (r, dict(name="VAL-Vega", description="Avio/ESA Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM), 1,430 kg to 700 km polar"))

# ------------------------------------------------------------------ Epsilon (3 solid stages)
# Re-based on the manual 2026-12-23: it describes the M-35 second stage (1.4 times the M-34c's propellant) and gives
# every stage, where Wikipedia's Enhanced configuration had the M-34c and no upper-stage diameters. The manual's only
# performance figure for this configuration is a chart (Fig. 3-13), read here at its first point.
EP = M_EP
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 1190.0, EP + ", Fig. 3-13 (basic configuration, without the PAF): about 1,190 kg to a "
  "250 km perigee at a 2,000 km apogee, read off the chart to about 20 kg (its curve starts there). Was 1,500 kg to "
  "250 x 500 km from Wikipedia until 2026-12-23")
S(r, "mission.payload_envelope_diameter_m", 2.1, "Assumed inside the 2.6 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 3.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "CUSTOM", EP + ", Fig. 3-13: elliptical orbit", "reference")
S(r, "mission.orbit.perigee_altitude_km", 250.0, EP + ", Fig. 3-13: perigee 250 km")
S(r, "mission.orbit.apogee_altitude_km", 2000.0, EP + ", Fig. 3-13: the chart's first point, 2,000 km apogee")
S(r, "mission.orbit.inclination_deg", 31.5, EP + ", Fig. 3-13 gives 'about 30 deg'; 31.5 deg is used because a direct "
  "ascent from Uchinoura's 31.25 deg cannot reach less", "reference")
S(r, "mission.launch_site.latitude_deg", 31.25, "Uchinoura Space Center 31.25 deg N")
S(r, "fairing.diameter_m", 2.6, EP + ", Table 2-1: fairing diameter 2.6 m, 11.1 m long, 1.0 t")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "fairing.material", "composite", "Assumed", "assumed")
S(r, "fairing.jettison_at_stage_start", 3, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.281, 0.328, 0.39], "ASSUMED: the split MERLIN's optimiser finds (2026-12-23). The split "
  "DERIVED from the manual's stage masses (" + M_EP + ", Table 2-1: ideal delta-v under the 1,190 kg payload, the 0.1 t "
  "PBS and the 1.0 t fairing, stage 1 Isp weighted 1/3 sea level) is 0.353 / 0.375 / 0.271 (3,023 / 3,209 / 2,322 m/s), "
  "but at it this model gives stage 3 just under 2.2 t of propellant, 1 % short of what a 1.4 m casing needs to keep a "
  "barrel (the real KM-V2c carries 2.5 t), so it is refused. Kept sizeable rather than stored unbuildable, as Delta II "
  "and Ariane 5 ECA are", "assumed")
S(r, "constraints.max_vehicle_length_m", 50.0, "User (lenient; compared against the published 26 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed")
S(r, "constraints.max_accel_g", 12.0, "Assumed", "assumed")
st = add_stage(r, 3)
solidify(st[0], "SRB-A3", 2.6, "HTPB_AP_AL20",
         motor_block("SRB-A3", "burn_time", tb=116.0, isp_vac=284.0, isp_sl=245.0, mode="weighted", eps=15.0,
                     eps_src="Assumed", pc=7.0e6, casing="kibbey_medium",
                     src=EP + ", Table 2-1: SRB-A3 11.7 m x 2.6 m, 75.0 t, propellant 66.3 t, 2,271 kN, burn 116 s, Isp "
                              "284 s (sea-level Isp 245 s from Wikipedia)"),
         sep=50.0, other=60.0, src=EP + ", Table 2-1: 2.6 m")
solidify(st[1], "M-35", 2.6, "HTPB_AP_AL20",
         motor_block("M-35", "burn_time", tb=140.0, isp_vac=300.0, mode="vacuum", eps=60.0,
                     eps_src="Assumed (extendable exit cone)", pc=5.0e6, casing="kibbey_medium",
                     src=EP + ", Table 2-1: M-35 4.3 m x 2.6 m, 17.0 t, propellant 15.0 t, 372 kN, burn 140 s, Isp 300 s"),
         sep=25.0, other=30.0, src=EP + ", Table 2-1: 2.6 m. Was the M-34c, 2.2 m assumed, until 2026-12-23")
solidify(st[2], "KM-V2c", 1.4, "HTPB_AP_AL20",
         motor_block("KM-V2c", "burn_time", tb=90.0, isp_vac=301.0, mode="vacuum", eps=70.0,
                     eps_src="Assumed", pc=4.5e6, casing="kibbey_medium",
                     src=EP + ", Table 2-1: KM-V2c 2.3 m x 1.4 m, 3.3 t, propellant 2.5 t, 99.8 kN, burn 90 s, Isp 301 s"),
         sep=0.0, other=20.0, src=EP + ", Table 2-1: 1.4 m")
S(r, "vehicle.payload_adapter_method", "auto", "Edberg & Costa 1st-ed. errata p.443: 0.15 m_PL for smaller payloads", "reference")
new["epsilon"] = (r, dict(name="VAL-Epsilon", description="JAXA/IHI Epsilon (3 solid stages, M-35), 1,190 kg to 250x2,000 km"))

# ------------------------------------------------------------------ Scout G-1 (4 solid stages)
# The best-documented all-solid vehicle in the set, and the smallest. It matters because it is the only case
# whose per-stage INERT masses are published by the manufacturer, and because its four stages span two orders
# of magnitude of propellant load - 12,817 kg down to 215 kg - which is exactly the range where NASA
# (Kibbey, NTRS 20190027424) found the standard MERs to break down.
#
# PROVENANCE, and why the Isp values are tagged the way they are.
#   * Stage masses, diameters and lengths are the MANUFACTURER'S own, from Tanck & Williams (LTV Missiles and
#     Electronics Group), "The Scout Launch Vehicle System", which cites the SCOUT Planning Guide (LTV, May
#     1987) - the Scout user's manual. Stages 1 and 2 are independently corroborated: Zandbergen's solid-stage
#     table carries exactly 12.817/1.939 t and 3.768/1.064 t, and those rows are already in
#     solid_inert.DATASET. Stage 3's propellant is corroborated by Thiokol's own catalogue (Star-31 at
#     1,285.9 kg against LTV's 1,299 kg, 1.0 % apart).
#   * Isp is published for the two upper motors only, by Thiokol: Star-31 293.5 s and Star-20 286.5 s. Those
#     are tagged `reference`.
#   * Isp for stages 1 and 2 is NOT published anywhere found, so each is DERIVED and tagged `assumed`, with
#     the arithmetic written into its source string so a reader can redo it. Nothing here is chosen to make
#     the answer come out right - the derivations were done before the case was first run.
SC = ("Tanck & Williams (LTV Missiles and Electronics Group), 'The Scout Launch Vehicle System', "
      "citing SCOUT Planning Guide (LTV, May 1987)")
TK = ("Carr & Walstrum (Thiokol Corp., Elkton Division), 'Solid Rocket Propulsion for Small-Satellite "
      "Applications', 3rd AIAA/USU Small Satellite Conf., Sept. 1989, Table 1")
AL3 = ("Development of the Algol III Solid Rocket Motor for Scout, SAE 710765 / NTRS 19720026595: "
       "45 in. diameter, L/D 8:1, average 100,000 lbf, 72 s action time, 17 % aluminized polybutadiene")
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 165.0, SC + ": 165 kg to a 555 km circular polar orbit from Vandenberg")
S(r, "mission.payload_envelope_diameter_m", 0.76, "Assumed inside the 1.07 m heatshield", "assumed")
S(r, "mission.payload_envelope_length_m", 0.9, "Assumed inside the 1.56 m heatshield", "assumed")
S(r, "mission.orbit.type", "LEO", SC + ": 555 km circular", "reference")
S(r, "mission.orbit.perigee_altitude_km", 555.0, SC + ": 555 km circular polar orbit")
S(r, "mission.orbit.inclination_deg", 90.0, SC + ": polar orbit from Vandenberg")
S(r, "mission.launch_site.site", "Vandenberg Space Force Base", SC + ": the polar figure is quoted from Vandenberg")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 1.07, SC + ": heatshield 1.07 m diameter, 1.56 m high")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "fairing.material", "metal", "Assumed; the Scout heatshield is a fibreglass/metal shell", "assumed")
S(r, "fairing.jettison_at_stage_start", 3, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.244, 0.225, 0.321, 0.210], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.238 / 0.224 / 0.317 / 0.221) from the published stage masses (2026-12-16): ideal delta-v per stage over their sum, 8,787 m/s in total (tools/derive_splits.py prints each stage's), stage 1 Isp weighted 1/3 sea level (Edberg & Costa Eq. 4:18), from the stage masses and payload of REF in tools/run_validation.py. Was an assumed starting split, 0.33 / 0.28 / 0.25 / 0.14, which made the as-published run +41 %, which the app sizes whenever it refuses the optimum", "reference")
S(r, "constraints.max_vehicle_length_m", 60.0, "User (lenient; compared against the published 22.90 m). It has to be this loose because the tool runs long on solids - see docs/ACCURACY.md section 4.6", "user")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed")
S(r, "constraints.max_accel_g", 15.0, "Assumed (a small solid stack pulls high burnout g)", "assumed")
S(r, "constraints.min_tw_upper", 0.4, "Assumed", "assumed")
st = add_stage(r, 4)
# Stage 1 - Algol IIIA. Isp derived: 100,000 lbf x 72 s / (12,817 kg x g0) = 254.8 s.
solidify(st[0], "Algol IIIA", 1.14, "PBAN_AP_AL",
         motor_block("Algol IIIA", "burn_time", tb=72.0, isp_vac=254.8, isp_sl=229.0, mode="weighted",
                     eps=8.5, eps_src="Assumed (low-expansion first-stage nozzle)", pc=4.6e6,
                     casing="book_steel", isp_t="assumed",
                     src=AL3 + ". Isp DERIVED, not published: 100,000 lbf x 72 s / (12,817 kg x g0) = 254.8 s "
                               "vacuum; sea-level value assumed 10 % lower"),
         sep=30.0, other=40.0, src=SC + ": stage 1 diameter 1.14 m, length 9.07 m, inert 1,939 kg, "
                                      "propellant 12,817 kg")
# Stage 2 - Castor IIA. Isp derived from the Castor figures in the Scout family table.
solidify(st[1], "Castor IIA", 0.79, "PBAN_AP_AL",
         motor_block("Castor IIA", "burn_time", tb=37.0, isp_vac=262.0, mode="vacuum",
                     eps=22.2, eps_src="Assumed", pc=3.8e6, casing="book_steel", isp_t="assumed",
                     src="Isp DERIVED, not published: Wikipedia 'Scout (rocket family)' standard-Scout table "
                         "gives the Castor 258.92 kN vacuum over 37 s on 3,729 kg of propellant, "
                         "= 262.0 s vacuum. Applied here to the Castor IIA, a later variant of the same motor"),
         sep=25.0, other=120.0,
         src=SC + ": stage 2 diameter 0.79 m, length 6.19 m, inert 1,064 kg, propellant 3,768 kg")
# Stage 3 - Antares IIIA (Thiokol Star-31, TE-M-762). Isp published.
solidify(st[2], "Antares IIIA", 0.76, "HTPB_AP_AL20",
         motor_block("Antares IIIA (Star-31)", "burn_time", tb=40.0, isp_vac=293.5, mode="vacuum",
                     eps=56.8, eps_src="Assumed (high-expansion upper-stage nozzle)", pc=4.5e6,
                     casing="kibbey_medium",
                     src=TK + ": Star 31 (TE-M-762), 30.1 in. diameter, Isp 293.5 lbf-s/lbm, propellant "
                              "2,835 lbm = 1,285.9 kg, propellant mass fraction 0.929. Burn time ASSUMED 40 s"),
         sep=15.0, other=25.0,
         src=SC + ": stage 3 diameter 0.76 m, length 2.89 m, inert 335 kg, propellant 1,299 kg")
# Stage 4 - Altair IIIA (Thiokol Star-20, TE-M-640-1). Isp published.
solidify(st[3], "Altair IIIA", 0.51, "HTPB_AP_AL20",
         motor_block("Altair IIIA (Star-20)", "burn_time", tb=27.2, isp_vac=286.5, mode="vacuum",
                     eps=57.3, eps_src="Assumed", pc=3.9e6, casing="kibbey_medium",
                     src=TK + ": Star 20 (TE-M-640-1), 19.7 in. diameter, Isp 286.5 lbf-s/lbm, propellant "
                              "602.3 lbm = 273.2 kg, propellant mass fraction 0.908. Burn time ASSUMED 27.2 s"),
         sep=0.0, other=10.0,
         src=SC + ": stage 4 diameter 0.51 m, length 1.46 m, inert 41 kg, propellant 215 kg")
S(r, "vehicle.payload_adapter_method", "auto", "Edberg & Costa 1st-ed. errata p.443: 0.15 m_PL for smaller payloads", "reference")
new["scout_g1"] = (r, dict(name="VAL-Scout-G1",
                           description="NASA/LTV Scout G-1 (4 solid stages), 165 kg to 555 km polar"))

# ------------------------------------------------------------------ Vega C (3 solid stages + liquid AVUM+)
# Added because the serial-solid sample was four vehicles and the solid mass model is the weakest part of
# this tool. Vega C is the cleanest available: one current article gives lift-off mass, payload, reference
# orbit, fairing and every stage's propellant AND inert mass, so nothing has to be stitched across sources.
#
# One caveat travels with it. The inert masses here (11,200 / 3,230 / 929 kg) are NOT the ones in
# solid_inert.DATASET for the same motors (13,393 / 4,238 / 1,433 kg, from Zandbergen). The two sources
# disagree by 20-54%, almost certainly because one is motor-level and the other stage-level, and neither
# says which. The case uses the figures from the article it cites, and the accuracy document says so.
VC = "Wikipedia 'Vega C' specifications and stage table"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 2250.0, M_VC + ", Table 2.4.2.a: 2,250 kg to 500 km at 88 deg, including the "
  "adapter (the manual's one tabulated point). Was 2,300 kg to 700 km polar from Wikipedia until 2026-12-24")
S(r, "mission.payload_envelope_diameter_m", 2.6, "Assumed inside the 3.3 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 4.5, "Assumed inside the 9 m fairing", "assumed")
S(r, "mission.orbit.type", "LEO", VC + ": 700 km circular polar", "reference")
S(r, "mission.orbit.perigee_altitude_km", 500.0, M_VC + ", Table 2.4.2.a: 500 km")
S(r, "mission.orbit.inclination_deg", 88.0, M_VC + ", Table 2.4.2.a: 88 deg")
S(r, "mission.launch_site.site", "Guiana Space Centre, Kourou", VC + ": Guiana Space Centre, ELV pad")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 3.317, M_VC + ", Fig. 1.4.1.a: fairing 3.317 m x 9.374 m, 860 kg")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "fairing.material", "composite", M_VC + ", Fig. 1.4.1.a: 'Sandwich panels CFRP sheets and aluminum honeycomb'")
S(r, "fairing.jettison_at_stage_start", 3, M_VC + ", Table 2.3.1.a: fairing jettisoned at 254 s, just after Z9 "
  "ignition at 249 s. Was an assumed AVUM+ ignition until 2026-12-24")
S(r, "vehicle.dv_fractions", [0.296, 0.302, 0.336, 0.066],
  "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.292 / 0.305 / 0.335 / 0.067) from the published stage masses: ideal delta-v per stage over their sum, which comes to "
  "9,998 m/s in total. The runner also re-optimises", "reference")
r["mission"]["losses"]["ascent_time_override_s"] = L(
    360.0, "s", "Ascent time used by the loss regression",
    "P120C 135.7 s + Zefiro 40 92.9 s + Zefiro 9 119.6 s + separations (AVUM+ burns after a coast and is "
    "excluded, as in the Vega case)", "reference")
S(r, "constraints.max_vehicle_length_m", 80.0, "User (lenient; compared against the published 34.8 m). It has to be this loose because the tool runs long on solids - see docs/ACCURACY.md section 4.6", "user")
S(r, "constraints.min_tw_liftoff", 1.05, "Lowered, as for Ariane 5 ECA: the P120C is modelled at its BURN-AVERAGE thrust "
  "(propellant x Isp / burn time), while a lift-off floor answers to its peak, 4,323 kN (" + M_VC + "). With the manual's "
  "payload and orbit the case lifts off at T/W 1.18 against the 1.2 assumed until 2026-12-24", "assumed")
S(r, "constraints.max_accel_g", 12.0, "Assumed", "assumed")
st = add_stage(r, 4)
solidify(st[0], "P120C", 3.4, "HTPB_AP_AL20",
         motor_block("P120C", "burn_time", tb=135.7, isp_vac=279.0, isp_sl=240.0, mode="weighted", eps=16.0,
                     eps_src="Assumed", pc=7.0e6, casing="kibbey_medium",
                     src=VC + ": propellant 141,634 kg, empty 11,200 kg, 4,323 kN, Isp 279 s, burn 135.7 s"),
         sep=60.0, other=80.0, src=VC + ": P120C diameter 3.4 m")
solidify(st[1], "Zefiro 40", 2.4, "HTPB_AP_AL20",
         motor_block("Zefiro 40", "burn_time", tb=92.9, isp_vac=293.5, mode="vacuum", eps=30.0,
                     eps_src="Assumed", pc=6.0e6, casing="kibbey_medium",
                     src=VC + ": propellant 36,239 kg, empty 3,230 kg, 1,304 kN, Isp 293.5 s, burn 92.9 s"),
         sep=35.0, other=40.0, src=VC + ": Zefiro 40 diameter 2.4 m")
solidify(st[2], "Zefiro 9", 1.9, "HTPB_AP_AL20",
         motor_block("Zefiro 9", "burn_time", tb=119.6, isp_vac=295.9, mode="vacuum", eps=56.0,
                     eps_src="Assumed", pc=5.0e6, casing="kibbey_medium",
                     src=VC + ": propellant 10,567 kg, empty 929 kg, 317 kN, Isp 295.9 s, burn 119.6 s"),
         sep=20.0, other=30.0, src=VC + ": Zefiro 9 diameter 1.9 m")
s4 = st[3]
S(s4, "name", "AVUM+", "label", "user")
S(s4, "fuel", "UDMH", VC + ": AVUM+ burns UDMH/N2O4")
S(s4, "oxidizer", "N2O4", VC + ": AVUM+ burns UDMH/N2O4")
S(s4, "mixture_ratio_OF", 492.0 / 248.0, VC + ": 492 kg N2O4 and 248 kg UDMH, so O/F = 1.98")
S(s4, "diameter_m", 2.18, VC + ": AVUM+ diameter 2.18 m")
S(s4, "residual_fraction", 0.02, "Edberg & Costa Table 8.3", "reference")
S(s4, "loading_margin_fraction", 0.0, "Assumed", "assumed")
S(s4, "startup_time_s", 1.0, "Edberg & Costa Table 8.3", "reference")
S(s4, "separation_hardware_mass_kg", 0.0, "Payload separation on the adapter", "assumed")
S(s4, "other_equipment_mass_kg", 30.0, "Assumed (AVUM+ avionics bay carries the vehicle avionics)", "assumed")
for role in ("fuel", "oxidizer"):
    S(s4, f"tank.mass_method_{role}", "akin_volume", "Edberg & Costa Table 8.7 (no storable row in Table 8.6)", "reference")
    S(s4, f"tank.insulated_{role}", False, "Storable propellants", "assumed")
S(s4, "tank.arrangement", "side_by_side", M_VC + ", Fig. 1.4.1.a: AVUM+ 'Aluminium cylindrical case with 4 Aluminium "
  "propellant tanks'. " + AVUM_TANKS)
S(s4, "tank.dome_aspect_ratio", 1.0, "ASSUMED to be like the AVUM: " + AVUM_TANKS, "assumed")
stage_common(s4, "AVUM+", 2.18, 1, F_vac=2450.0, isp_vac=315.8, mode="vacuum",
             eps=(100.0, "Assumed", "assumed"), pc=(1.0e6, "Assumed pressure-fed", "assumed"),
             L=1.0, de=0.5, emb=0.5,
             src=VC + ": AVUM+ 2.42 kN, Isp 315.8 s, propellant 740 kg, empty 695 kg")
S(s4, "diameter_m", 2.18, VC + ": AVUM+ diameter 2.18 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(s4, "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(s4, "engine.mass_method", "user", "Small pressure-fed engine; MER not applicable at this thrust", "assumed")
S(s4, "engine.mass_user_per_engine_kg", 15.0, "ASSUMED small storable engine mass", "assumed")
S(s4, "engine.gimbal_method", "none", "Assumed included", "assumed")
S(s4, "feed_system_mass_per_engine_kg", 5.0, "Assumed", "assumed")
S(s4, "pressurant_mass_fraction_of_propellant", 0.03, "Assumed pressure-fed system", "assumed")
new["vega_c"] = (r, dict(name="VAL-Vega-C",
                         description="Avio/ESA Vega C (P120C + Zefiro 40 + Zefiro 9 + AVUM+), 2,250 kg to 500 km at 88 deg"))

# ------------------------------------------------------------------ M-V (3 solid stages)
# THE ONE SOLID CASE LEFT ON Edberg & Costa'S FLAT COMPOSITE CONSTANT, and the reason is not a preference.
# Under kibbey_medium M-V's third stage needs so little propellant that two hemispherical domes alone
# exceed the casing volume at its published 2.19 m diameter, and the sizing correctly refuses the geometry.
# That is downstream of the delta-v budget under-asking this vehicle by about 1,060 m/s against what its
# own published masses deliver (docs/ACCURACY.md section 6b), not of the casing relation. Do not "fix" it
# by widening the stage or by lowering the Isp: the budget is the thing that is wrong.
# The largest all-solid launch vehicle ever flown, and the only case here whose stage data comes from the
# agency that built it rather than an encyclopedia. ISAS publishes the M-V-7 configuration in full.
#
# TWO THINGS TO KNOW. The ISAS table is the M-V-7 flight (Hayabusa, a 510 kg spacecraft), while the payload
# quoted below is the vehicle's 1,800 kg LEO capability - they are not the same flight, and the published-
# mass delta-v check in the validation runner is what shows whether that matters. And ISAS names the second
# motor M-25 where Wikipedia names it M-24; M-25 is the later variant flown on M-V-7, so ISAS is followed.
MV = ("ISAS/JAXA M-V configuration page (isas.jaxa.jp, M-V-7 configuration), which tabulates each stage's "
      "length, diameter, motor mass, propellant mass, average vacuum thrust, burn time and vacuum Isp")
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 1800.0, "Wikipedia 'M-V': 1,800 kg to a 250 km low Earth orbit")
S(r, "mission.payload_envelope_diameter_m", 1.8, "Assumed inside the 2.5 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 3.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "LEO", "Wikipedia 'M-V': orbits as high as 250 km", "reference")
S(r, "mission.orbit.perigee_altitude_km", 250.0, "Wikipedia 'M-V': 250 km")
S(r, "mission.orbit.inclination_deg", 31.5, "Assumed just above the Uchinoura latitude (direct ascent)", "assumed")
S(r, "mission.launch_site.site", "Uchinoura Space Center", "Wikipedia 'M-V': launched from Uchinoura")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 2.5, "Assumed equal to the first two stages' 2.5 m diameter", "assumed")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "fairing.material", "composite", "Assumed", "assumed")
S(r, "fairing.jettison_at_stage_start", 3, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.208, 0.316, 0.476],
  "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.205 / 0.315 / 0.480) from the published stage masses: ideal delta-v per stage over their sum, 9,543 m/s in total. "
  "M-V puts nearly half its delta-v on the third stage, which an assumed split does not guess. The runner "
  "also re-optimises", "reference")
S(r, "constraints.max_vehicle_length_m", 50.0, "User (lenient; compared against the published 30.8 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed")
S(r, "constraints.max_accel_g", 14.0, "Assumed", "assumed")
st = add_stage(r, 3)
solidify(st[0], "M-14", 2.5, "HTPB_AP_AL20",
         motor_block("M-14", "burn_time", tb=51.0, isp_vac=274.0, isp_sl=235.0, mode="weighted", eps=12.0,
                     eps_src="Assumed", pc=7.0e6, casing="book_composite",
                     src=MV + ". Stage 1: propellant 72 t, motor mass 83 t (so 11 t inert), 3,800 kN "
                              "average vacuum thrust, 51 s effective burn, Isp 274 s"),
         sep=120.0, other=150.0, src=MV + ": M-14 diameter 2.5 m, length 30.8 m")
solidify(st[1], "M-25", 2.5, "HTPB_AP_AL20",
         motor_block("M-25", "burn_time", tb=61.0, isp_vac=289.0, mode="vacuum", eps=30.0,
                     eps_src="Assumed", pc=6.0e6, casing="book_composite",
                     src=MV + ". Stage 2: propellant 33 t, motor mass 36 t (so 3 t inert), 1,530 kN, "
                              "61 s, Isp 289 s"),
         sep=60.0, other=70.0, src=MV + ": M-25 diameter 2.5 m")
solidify(st[2], "M-34", 2.2, "HTPB_AP_AL20",
         motor_block("M-34", "burn_time", tb=97.0, isp_vac=300.0, mode="vacuum", eps=60.0,
                     eps_src="Assumed (extendable exit cone)", pc=5.0e6, casing="book_composite",
                     src=MV + ". Stage 3: propellant 11 t, motor mass 12 t (so 1 t inert), 327 kN, "
                              "97 s, Isp 300 s"),
         sep=25.0, other=35.0, src=MV + ": M-34 diameter 2.2 m")
S(r, "vehicle.payload_adapter_method", "auto", "Edberg & Costa 1st-ed. errata p.443: 0.15 m_PL for smaller payloads", "reference")
new["m_v"] = (r, dict(name="VAL-M-V",
                      description="ISAS/JAXA M-V (3 solid stages), 1,800 kg to 250 km LEO"))

# ------------------------------------------------------------------ Firefly Alpha (2 liquid kerolox stages)
FF = "Wikipedia 'Firefly Alpha'"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 630.0, M_FF + ", Table 1: 630 kg to 500 km SSO (the total payload mass, spacecraft, "
  "separation system and adapter)")
S(r, "mission.payload_envelope_diameter_m", 1.4, "Assumed", "assumed")
S(r, "mission.payload_envelope_length_m", 2.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "SSO", FF + ": 500 km SSO")
S(r, "mission.orbit.perigee_altitude_km", 500.0, FF + ": 500 km")
S(r, "mission.orbit.inclination_deg", 97.4, "Computed from the SSO condition", "reference")
S(r, "mission.launch_site.latitude_deg", 34.7, "Vandenberg SLC-2W 34.7 deg N")
S(r, "fairing.diameter_m", 2.2, M_FF + ", Fig. 2 and Sec. 3: fairing 2.2 m in diameter, 5 m high, carbon composite. "
  "Was the 1.82 m body diameter until 2026-12-24")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "fairing.material", "composite", M_FF + ", Fig. 2: 'Payload Fairing - Carbon Composite Structure'")
S(r, "vehicle.dv_fractions", [0.45, 0.55], "Assumed starting split (the runner re-optimises)", "assumed")
S(r, "constraints.max_vehicle_length_m", 40.0, "User (published 29 m)", "user")
S(r, "constraints.max_accel_g", 8.0, "Assumed", "assumed")
st = r["stages"]
for i in (0, 1):
    S(st[i], "mixture_ratio_OF", 2.3, "ASSUMED LOX/RP-1 O/F (not published)", "assumed")
    S(st[i], "structure_mass_factor", 0.8, "Edberg & Costa p.498: ~20 % credit for composite structure (Alpha uses composite tanks)", "reference")
    S(st[i], "tank.wall_thickness_assumed_m", 0.003, "Assumed composite wall (geometry only)", "assumed")
    S(st[i], "engine.mass_method", "mer", "Edberg & Costa Table 8.9 (engine masses not published)", "reference")
    S(st[i], "engine.gimbal_method", "mer", "Edberg & Costa Table 8.9", "reference")
    S(st[i], "other_equipment_mass_kg", 40.0 if i == 0 else 25.0, "Assumed", "assumed")
    S(st[i], "feed_system_mass_per_engine_kg", 8.0, "Assumed", "assumed")
stage_common(st[0], "Alpha stage 1", 1.82, 4, F_vac=836300.0 / 4, isp_vac=296.0, isp_sl=270.0,
             eps=(18.0, "Assumed", "assumed"), pc=(7.0e6, "Assumed", "assumed"), L=1.6, de=0.5, emb=0.5,
             src=M_FF + ", Fig. 2: 4 x Reaver, 836.3 kN (vacuum), Isp 296 s (vacuum). Was 736.1 kN at sea level plus an "
                 "assumed 8 % (Wikipedia) until 2026-12-24. Stage diameter 1.82 m from Wikipedia")
S(st[0], "engine.isp_sl_s", 270.0, "ASSUMED sea-level Isp (only one Isp is published)", "assumed")
stage_common(st[1], "Alpha stage 2", 1.82, 1, F_vac=73000.0, isp_vac=322.0, mode="vacuum",
             eps=(60.0, "Assumed", "assumed"), pc=(7.0e6, "Assumed", "assumed"), L=1.8, de=0.9, emb=0.5,
             src=M_FF + ", Fig. 2: 1 x Lightning, 73.0 kN (vacuum), Isp 322 s. Was 70.1 kN (Wikipedia) until 2026-12-24")
S(st[1], "diameter_m", 1.82, "Taken equal to stage 1 (1.82 m, Wikipedia)", "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[1], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(r, "vehicle.payload_adapter_method", "auto", "Edberg & Costa 1st-ed. errata p.443: 0.15 m_PL for smaller payloads", "reference")
new["firefly_alpha"] = (r, dict(name="VAL-FireflyAlpha", description="Firefly Alpha (LOX/RP-1, composite), 630 kg to 500 km SSO"))

for k, (raw, meta) in new.items():
    write(k, raw, meta)
print("wrote v0.3 solid/air-launch cases:", sorted(new))


# =====================================================================================================
# Vehicles with strap-on boosters (parallel "zeroth-stage" burn, Edberg & Costa Sec. 5.11)
# =====================================================================================================
boosted = {}

# ------------------------------------------------------------------ Delta II 7920 (9 x GEM-40: 6 ground-lit + 3 air-lit)
D2 = "Wikipedia 'Delta II'"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 5030.0, M_D2 + ", Table 2-3: 7920-9.5 (2.9 m metal fairing), 5,030 kg to 185 km "
  "circular at 28.7 deg from CCAFS, spacecraft mass with a 6915 PAF assumed. Was an assumed 5,089 kg until 2026-12-23")
S(r, "mission.payload_envelope_diameter_m", 2.4, "Assumed inside the 2.9 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 4.5, "Assumed", "assumed")
S(r, "mission.orbit.perigee_altitude_km", 185.0, M_D2 + ", Table 2-3: 185 km (100 nmi) circular")
S(r, "mission.orbit.inclination_deg", 28.7, M_D2 + ", Table 2-3: CCAFS, i = 28.7 deg")
S(r, "mission.launch_site.latitude_deg", 28.5, "Cape Canaveral SLC-17")
S(r, "fairing.diameter_m", 2.9, D2 + ": 9.5 ft (2.9 m) fairing")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.70, 0.30], "Assumed starting split. The published stage and strap-on masses give 0.778 / 0.222 (8,423 m/s ideal, derived as for Atlas V, 2026-12-16), but at that share the Edberg & Costa loss regression asks stage 1 for 400 m/s more than the published masses deliver, the nine fixed GEM-40s leave all of it to the core, and the core grows to 384 t and lifts off at T/W 0.94 (it cannot leave the pad; the architecture tests need a vehicle that does). Kept assumed rather than sized unflyable", "assumed")
r["mission"]["losses"]["ascent_time_override_s"] = L(700.0, "s", "Ascent time used by the loss regression",
    "ASSUMED: first stage about 265 s plus a Delta-K burn of about 430 s; the low-thrust second stage of an "
    "over-sized vehicle would otherwise drive the regression", "assumed")
S(r, "constraints.max_vehicle_length_m", 90.0, "User (lenient; published 38.9 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed")
S(r, "constraints.max_accel_g", 8.0, "Assumed", "assumed")
st = r["stages"]
S(st[0], "diameter_m", 2.44, D2 + ": first-stage diameter 2.44 m")
S(st[0], "mixture_ratio_OF", 2.25, "ASSUMED RS-27A LOX/RP-1 O/F", "assumed")
S(st[0], "tank.order_bottom_to_top", ["oxidizer", "fuel"], M_D2 + ", Sec. 1.2.1: 'the RS-27A engine section, liquid "
  "oxygen (LO2) tank, centerbody, fuel tank, and the interstage', bottom to top. Was fuel at the bottom until 2026-12-23")
S(st[1], "tank.arrangement", "common_bulkhead", M_D2 + ", Sec. 1.2.2: 'fuel and oxidizer tanks that are separated by a "
  "common bulkhead'. Was separate until 2026-12-23")
stage_common(st[0], "Delta II first stage (RS-27A)", 2.44, 1, F_vac=1054000.0, isp_vac=302.0, isp_sl=255.0,
             eps=(12.0, M_D2 + ", Sec. 1.2.1: RS-27A 12:1 expansion ratio", "reference"), pc=(4.8e6, "Assumed", "assumed"), L=3.6, de=1.5, emb=0.5,
             src=D2 + ": RS-27A 1,054 kN, first-stage Isp 302 s; sea-level Isp 255 s ASSUMED")
S(st[0], "diameter_m", 2.44, D2 + ": first-stage diameter 2.44 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0], "engine.isp_sl_s", 255.0, "ASSUMED sea-level Isp (only one Isp is published)", "assumed")
S(st[0], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0], "other_equipment_mass_kg", 200.0, "Assumed (booster attach structure on the core)", "assumed")
S(st[1], "diameter_m", 2.44, "Assumed equal to the first stage", "assumed")
for role in ("fuel", "oxidizer"):
    S(st[1], f"tank.mass_method_{role}", "akin_volume", "Edberg & Costa Table 8.7 (storables)", "reference")
    S(st[1], f"tank.insulated_{role}", False, "Storable propellants", "assumed")
S(st[1], "fuel", "A-50", "ASSUMED Aerozine-50 stand-in for Delta-K's Aerozine-50/N2O4", "assumed")
S(st[1], "oxidizer", "N2O4", D2 + ": Delta-K uses N2O4", "reference")
S(st[1], "mixture_ratio_OF", 1.9, "ASSUMED storable O/F", "assumed")
st[1]["tank"]["diameter_m"] = L(1.4, "m", "Tank diameter inside the 2.44 m stage",
    "ASSUMED: the Delta-K carries compact storable tanks inside the 2.44 m structure; the tool ties tank size to this diameter", "assumed")
stage_common(st[1], "Delta-K second stage (AJ10-118K)", 2.44, 1, F_vac=43600.0, isp_vac=319.0, mode="vacuum",
             eps=(65.0, "Assumed", "assumed"), pc=(0.9e6, "Assumed pressure-fed", "assumed"), L=2.0, de=1.6, emb=0.5,
             src=D2 + ": AJ10-118K 43.6 kN, Isp 319 s")
S(st[1], "diameter_m", 2.44, "Assumed equal to the first stage", "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[1], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("GEM-40", 9, 6, "solid", propellant="HTPB_AP_AL20", isp_vac=274.0, isp_sl=245.0,
                               m_prop=11765.0, tb=64.0, inert_method="user_mass", inert_kg=1315.0, D=1.016,
                               de=0.9, ln=1.2, gap=0.15, nose=1.5,
                               src=D2 + ": GEM-40 gross 13,080 kg, empty 1,315 kg, 499.2 kN ground-lit, 64 s, "
                                   "6 ground-lit + 3 air-lit; diameter 1.016 m and Isp 274/245 s ASSUMED (Edberg & Costa Table 4.8 GEM-46: 273 s)")
boosted["delta2_7920"] = (r, dict(name="VAL-DeltaII-7920", description="Delta II 7920 (9 x GEM-40, 6 ground-lit + 3 air-lit), 5,030 kg to 185 km LEO"))

# ------------------------------------------------------------------ Atlas V 551 (5 x AJ-60A)
AV = "Wikipedia 'Atlas V'"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 18814.0, M_AV + ", Table 2.6.5-2f: Atlas V 551, 18,814 kg Payload Systems Weight to "
  "200 km circular at 28.5 deg, single burn (PSW includes the spacecraft-to-vehicle adapter, which the tool adds again)")
S(r, "mission.payload_envelope_diameter_m", 4.5, "Assumed inside the 5.4 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 9.0, "Assumed", "assumed")
S(r, "mission.orbit.perigee_altitude_km", 200.0, M_AV + ", Table 2.6.5-2f: 200 km circular")
S(r, "mission.orbit.inclination_deg", 28.5, M_AV + ", Table 2.6.5-2f: I = 28.5 deg. Was 28.7 deg (Wikipedia) until 2026-12-23")
S(r, "mission.launch_site.latitude_deg", 28.5, "Cape Canaveral SLC-41")
S(r, "fairing.diameter_m", 5.4, AV + ": 5.4 m fairing on the 5xx series")
S(r, "fairing.nose_length_over_D", 1.0, "Assumed", "assumed")
S(r, "fairing.material", "composite", AV + ": 5 m composite fairing", "reference")
S(r, "vehicle.dv_fractions", [0.689, 0.311], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.703 / 0.297) from the published stage and strap-on masses (2026-12-16): ideal delta-v of each burn of the vehicle tools/validate_ascent.py builds from them (core and strap-ons together while both burn, Edberg & Costa Eq. 5:66 mass-averaged Isp, stage 1 weighted 1/3 sea level), summed per stage, 9,287 m/s in total. Was an assumed starting split, 0.58 / 0.42, which gave the Centaur 82 t of propellant against 20.8 t, too heavy to fly at T/W 0.17", "reference")
r["mission"]["losses"]["ascent_time_override_s"] = L(950.0, "s", "Ascent time used by the loss regression",
    "ASSUMED: CCB about 253 s plus a direct-ascent Centaur burn of about 700 s; the sized burn time of an "
    "over-sized stage must not drive the regression", "assumed")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient; published 58.3 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed")
S(r, "constraints.max_accel_g", 6.0, "Assumed", "assumed")
st = r["stages"]
S(st[0], "mixture_ratio_OF", 2.72, "ASSUMED RD-180 LOX/RP-1 O/F", "assumed")
stage_common(st[0], "Atlas V Common Core Booster (RD-180)", 3.81, 1, F_vac=4152000.0, isp_vac=337.8, isp_sl=311.3,
             eps=(36.4, "Assumed (RD-180)", "assumed"), pc=(26.7e6, "Assumed (RD-180 staged combustion)", "assumed"),
             L=3.6, de=1.5, emb=0.5, src=AV + ": RD-180 3,827 kN SL / 4,152 kN vac, Isp 311.3 / 337.8 s; CCB diameter 3.81 m")
S(st[0], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0], "other_equipment_mass_kg", 600.0, "Assumed (booster attach structure on the core)", "assumed")
S(st[1], "diameter_m", 3.05, AV + ": Centaur III diameter 3.05 m", "reference")
for role, p_ in (("fuel", "LH2"), ("oxidizer", "LOX")):
    S(st[1], role, p_, AV + ": Centaur is LH2/LOX", "reference")
S(st[1], "mixture_ratio_OF", 5.5, "ASSUMED RL10 O/F", "assumed")
S(st[1], "tank.order_bottom_to_top", ["oxidizer", "fuel"], "Assumed LOX aft", "assumed")
S(st[1], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
S(st[1], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference")
S(st[1], "tank.dome_aspect_ratio", 1.41421356, "Edberg & Costa p.476", "reference")
S(st[1], "tank.arrangement", "common_bulkhead", M_AV + ", Fig. 1.4.1-3: Centaur 'Pressure Stabilized Stainless Steel "
  "Tanks Separated by Common Ellipsoidal Bulkhead'. Was separate until 2026-12-23")
stage_common(st[1], "Centaur III (RL10A)", 3.05, 1, F_vac=99200.0, isp_vac=450.5, mode="vacuum",
             eps=(84.0, "Assumed (RL10A-4-2)", "assumed"), pc=(4.2e6, "Assumed", "assumed"), L=2.3, de=1.6, emb=0.5,
             src=AV + ": RL10A 99.2 kN, Isp 450.5 s; Centaur propellant 20,830 kg, dry 2,243 kg")
S(st[1], "diameter_m", 3.05, AV + ": Centaur III diameter 3.05 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[1], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("AJ-60A", 5, 5, "solid", propellant="HTPB_AP_AL20", isp_vac=279.3, isp_sl=245.0,
                               m_prop=42630.0, tb=94.0, inert_method="user_mass", inert_kg=46697.0 - 42630.0,
                               D=1.58, de=1.3, ln=1.6, gap=0.2, nose=1.5,
                               src=M_AV + ", Fig. 1.4.1-3: SRB 1.58 m x 20 m, 46,697 kg with attach kit and nose "
                                   "fairing, 1,688.4 kN each, vacuum Isp 279.3 s (was 275 s from Wikipedia until 2026-12-23). "
                                   + AV + ": propellant 42,630 kg, 94 s. Sea-level Isp 245 s from Edberg & Costa Table 4.8")
boosted["atlas5_551"] = (r, dict(name="VAL-AtlasV-551", description="Atlas V 551 (5 x AJ-60A + CCB + Centaur III), 18.8 t to LEO"))

# ------------------------------------------------------------------ Ariane 5 ECA (2 x EAP)
A5 = "Wikipedia 'Ariane 5' (ECA)"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 9600.0, A5 + ": 9,600 kg to GTO (single launch)")
S(r, "mission.payload_envelope_diameter_m", 4.5, "Assumed inside the 5.4 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 10.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "GTO", A5 + ": geostationary transfer orbit", "reference")
S(r, "mission.orbit.perigee_altitude_km", 250.0, M_A5 + ", Sec. 2.4.1: standard GTO perigee 250 km")
S(r, "mission.orbit.apogee_altitude_km", 35786.0, M_A5 + ", Sec. 2.4.1: 35,786 km at first apogee", "reference")
S(r, "mission.orbit.inclination_deg", 6.0, M_A5 + ", Sec. 2.4.1: inclination 6 deg")
S(r, "mission.launch_site.latitude_deg", 5.24, "Kourou (CSG) 5.24 deg N")
S(r, "fairing.diameter_m", 5.4, A5 + ": 5.4 m core and fairing")
S(r, "fairing.nose_length_over_D", 1.0, "Assumed", "assumed")
S(r, "fairing.material", "composite", M_A5 + ", Sec. 1: fairing 5.4 m x 17 m, 2,675 kg, sandwich CFRP sheets and "
  "aluminium honeycomb core")
S(r, "vehicle.dv_fractions", [0.62, 0.38], "Assumed starting split. The published masses give 0.750 / 0.250 (10,853 m/s ideal, derived as for Atlas V), but at that split the ESC-A propellant (about 9.7 m^3) does not fill this model's 5.4 m tank, whose domes alone hold 12.1 m^3: the real stage nests a 2.5 m LOX tank in a flat 5.4 m LH2 tank (AIAA vehicle guide), which one tank diameter per stage cannot represent. Kept assumed rather than sized unbuildable", "assumed")
r["mission"]["losses"]["ascent_time_override_s"] = L(1485.0, "s", "Ascent time used by the loss regression",
    "EPC 540 s + ESC-A 945 s: " + M_A5 + ", Sec. 1 (combustion times)", "reference")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient; published 46-52 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.05, "Lowered: the strap-ons are modelled at their BURN-AVERAGE thrust (total impulse / burn time), while the published lift-off T/W uses the EAP peak thrust", "assumed")
S(r, "constraints.max_accel_g", 6.0, "Assumed", "assumed")
st = r["stages"]
S(st[0], "diameter_m", 5.4, A5 + ": EPC diameter 5.4 m")
for role, p_ in (("fuel", "LH2"), ("oxidizer", "LOX")):
    S(st[0], role, p_, A5 + ": EPC is LH2/LOX", "reference")
    S(st[1], role, p_, A5 + ": ESC-A is LH2/LOX", "reference")
for i in (0, 1):
    S(st[i], "mixture_ratio_OF", 5.3 if i == 0 else 5.0, "ASSUMED LH2/LOX O/F", "assumed")
    S(st[i], "tank.order_bottom_to_top", ["oxidizer", "fuel"], "Assumed LOX aft", "assumed")
    S(st[i], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference")
    S(st[i], "tank.arrangement", "common_bulkhead" if i == 0 else "separate", "EPC has a common bulkhead (public record)", "assumed")
    S(st[i], "tank.dome_aspect_ratio", 2.0 if i == 0 else 1.41421356, "Assumed shallow domes on the EPC", "assumed")
stage_common(st[0], "EPC (Vulcain 2)", 5.4, 1, F_vac=1390000.0, isp_vac=432.0, isp_sl=310.0,
             eps=(58.5, "Assumed (Vulcain 2)", "assumed"), pc=(11.7e6, "Assumed (Vulcain 2)", "assumed"),
             L=3.5, de=2.1, emb=0.4, src=A5 + ": Vulcain 2 1,390 kN vac / 960 kN SL, Isp 432 / 310 s; EPC propellant 170 t, dry 14.7 t")
S(st[0], "diameter_m", 5.4, A5 + ": EPC diameter 5.4 m", "reference")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0], "other_equipment_mass_kg", 1500.0, "Assumed (EAP attach structure on the core)", "assumed")
S(st[1], "diameter_m", 5.4, "ESC-A stage diameter taken equal to the core", "assumed")
st[1]["tank"]["diameter_m"] = L(3.2, "m", "Tank diameter inside the 5.4 m stage",
    "ASSUMED: the ESC-A propellant tanks do not fill the 5.4 m stage envelope; the tool ties tank size to this diameter", "assumed")
stage_common(st[1], "ESC-A (HM7B)", 5.4, 1, F_vac=67000.0, isp_vac=446.0, mode="vacuum",
             eps=(83.0, "Assumed (HM7B)", "assumed"), pc=(3.5e6, "Assumed", "assumed"), L=2.0, de=1.0, emb=0.5,
             src=A5 + ": HM7B 67 kN, Isp 446 s; ESC-A propellant 14,900 kg, dry 4,540 kg")
S(st[1], "diameter_m", 5.4, "ESC-A stage diameter taken equal to the core", "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[1], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("EAP P241", 2, 2, "solid", propellant="PBAN_AP_AL", isp_vac=274.5, isp_sl=250.0,
                               m_prop=240000.0, tb=130.0, inert_method="user_mass", inert_kg=33000.0, D=3.05,
                               de=2.6, ln=3.0, gap=0.3, nose=1.2,
                               src=M_A5 + ", Sec. 1: EAP 3.05 m x 31.6 m, 240 t of propellant, mean thrust 7,000 kN "
                                   "(vacuum), Isp 274.5 s, combustion time 130 s (was 140 s and 275 s from Wikipedia until "
                                   "2026-12-23). " + A5 + ": empty 33,000 kg. Sea-level Isp 250 s from Edberg & Costa "
                                   "Table 4.8 (Ariane V EAP)")
boosted["ariane5_eca"] = (r, dict(name="VAL-Ariane5-ECA", description="Ariane 5 ECA (2 x EAP + EPC + ESC-A), 9.6 t to GTO"))

# ------------------------------------------------------- Delta IV Heavy (3 x Common Booster Core)
# The first vehicle here with LIQUID strap-ons, and the first whose strap-ons are the SAME article as
# the core. Two things about it do not fit the tool's model and are declared rather than hidden:
#   1. The real core THROTTLES so that it outlasts the strap-ons. Since 2026-12-17 the case flies the
#      ULA Delta IV user's guide (June 2013): RS-68A thrust and Isp, the core stepped down to the 54.5 % of
#      the guide's flight timelines, strap-on cutoff at 242 s. The guide's core goes back UP to 108.5 % after
#      the strap-ons separate and its strap-ons throttle down for their last 7 s; neither is modelled (the core
#      runs at 100 % after them, the strap-ons at a constant flow).
#      Measured with these inputs: the guide's thrust and timeline need about 212 t of propellant per core,
#      and the published 200,400 kg (Wikipedia, kept at the owner's decision 2026-12-17) leaves the published
#      masses about 250 m/s short of orbit; with 212 t they reach it, cutting the core off at 327 s and
#      5.92 km/s against the guide's 328 s and 5.84-6.11 km/s, but lift off at 780 t against the published 733 t.
#      The published figures do not agree with each other; which one is out of date is not settled.
#   2. The core's propellant is SOLVED by the sizing loop while each booster's is an INPUT. On a real
#      three-identical-core vehicle they are the same article, so the two only agree if the mission makes
#      them agree; the gap between them is reported rather than forced.
D4 = "Wikipedia 'Delta IV Heavy'"
# ULA's cutaway (supplied by the owner 2026-12-23) is drawn to scale (70.7 m tall, 25 ft grid): figures "measured" from it
# were read off at 61 px/m on a 3x render, to about 0.1 m
CUT = "ULA 'Delta IV Heavy' cutaway (ulalaunch.com, 2022, supplied by the owner 2026-12-23)"
UG = "ULA 'Delta IV Launch Services User's Guide' (June 2013, supplied by the owner 2026-12-17)"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 28370.0, "ULA Delta IV page: 28,370 kg to LEO-Reference. " + UG + ", Fig. 2-9: 28,790 kg USEFUL LOAD (payload plus the payload attach fitting, which the tool adds itself) to 200 x 200 km at 28.7 deg, RS-68A performance")
S(r, "mission.payload_envelope_diameter_m", 4.5, "Assumed inside the 5 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 12.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "LEO", "Payload figure is the LEO one", "reference")
S(r, "mission.orbit.perigee_altitude_km", 200.0, UG + ", Fig. 2-9: LEO (Reference) is 200 x 200 km at 28.7 deg. Was an assumed 400 km until 2026-12-16")
S(r, "mission.orbit.inclination_deg", 28.7, UG + ", Fig. 2-9: 28.7 deg (was an assumed 28.5)")
S(r, "mission.launch_site.latitude_deg", 28.5, "Cape Canaveral SLC-37B")
S(r, "fairing.diameter_m", 5.1, D4 + ": 5 m class fairing on the 5.1 m core")
S(r, "fairing.material", "composite", "Assumed (the 5 m composite fairing)", "assumed")
S(r, "vehicle.dv_fractions", [0.723, 0.277], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.734 / 0.266) from the published stage and strap-on masses: ideal delta-v of each burn of the vehicle tools/validate_ascent.py builds from them (core and strap-ons together while both burn, Edberg & Costa Eq. 5:66 mass-averaged Isp, stage 1 weighted 1/3 sea level), summed per stage, 9,667 m/s in total, with the user's guide RS-68A and throttle (re-derived 2026-12-17; 0.732 / 0.268 at 9,464 m/s with the old burn-averaged core). Was an assumed starting split, 0.70 / 0.30, until 2026-12-16, which is what the app sizes whenever it refuses the optimum", "reference")
r["mission"]["losses"]["ascent_time_override_s"] = L(850.0, "s", "Ascent time used by the loss regression",
    "ASSUMED: CBC 334 s plus a first DCSS burn to the parking orbit. The RL10B-2 is low-thrust enough that "
    "Edberg & Costa's loss regression diverges without this, and the tool says so rather than extrapolating", "assumed")
S(r, "constraints.max_vehicle_length_m", 75.0, "User (lenient; published 70.7 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.15, "The tool's default. Was lowered to 1.05 while the core was modelled at its burn-average "
  "flow; since 2026-12-17 it lifts off at full thrust and throttles down after", "assumed")
S(r, "constraints.max_accel_g", 6.0, "Assumed", "assumed")
st = r["stages"]
for i in (0, 1):
    for role, p_ in (("fuel", "LH2"), ("oxidizer", "LOX")):
        S(st[i], role, p_, D4 + ": both stages are LH2/LOX", "reference")
    S(st[i], "mixture_ratio_OF", 6.0 if i == 0 else 5.5,
      "Owner-supplied slide 'RS-68 Operating Characteristics': engine mixture ratio 6.0, for the RS-68 (the RS-68A's is not in the user's guide)" if i == 0 else "ASSUMED LH2/LOX O/F",
      "reference" if i == 0 else "assumed")
    S(st[i], "tank.order_bottom_to_top", ["fuel", "oxidizer"] if i == 0 else ["oxidizer", "fuel"],
      CUT + (": the Common Booster Core's LO2 tank (item 14) above its LH2 tank (item 17), the centerbody between. Was "
             "an assumed LOX aft until 2026-12-23" if i == 0 else ": the DCSS LH2 tank (item 5) above its LO2 tank (item 8)"))
    S(st[i], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference")
    S(st[i], "tank.arrangement", "separate", "CBC and DCSS have separate tanks (public record)", "assumed")
    S(st[i], "tank.dome_aspect_ratio", 1.41421356, "Edberg & Costa p.476", "reference")
# RS-68A: the guide's 3,137 kN at sea level, 411.9 s in vacuum; ULA's Delta IV page, 362 s at sea level. The vacuum
# thrust at the same flow is 3,137 x 411.9 / 362 = 3,569 kN (883.7 kg/s).
RS68A_SL, RS68A_ISP_VAC, RS68A_ISP_SL = 3137000.0, 411.9, 362.0
RS68A_VAC = RS68A_SL * RS68A_ISP_VAC / RS68A_ISP_SL
RS68A = (UG + ", para 1.2.1: RS-68A 3,137 kN (705,250 lbf) sea-level thrust, vacuum Isp 411.9 s, expansion ratio 21.5, "
         "throttles down to 55 %; ULA Delta IV page: sea-level Isp 362 s. Vacuum thrust DERIVED at the same flow: "
         "3,137 kN x 411.9 / 362 = 3,569 kN")
stage_common(st[0], "Common Booster Core (core, throttled)", 5.1, 1, F_vac=round(RS68A_VAC), isp_vac=RS68A_ISP_VAC, isp_sl=RS68A_ISP_SL,
             eps=(21.5, UG + ", para 1.2.1: RS-68A expansion ratio 21.5", "reference"),
             pc=(10.9e6, "Wikipedia 'RS-68' infobox: RS-68A chamber pressure 10.9 MPa", "reference"),
             L=5.2, de=2.4, emb=0.615,
             src=RS68A + ". " + D4 + ": CBC propellant 200,400 kg, empty 26,760 kg. Was the RS-68 of an owner-supplied slide "
                 "(3,341 kN, 409 s) for a few hours on 2026-12-17, and the burn-average 2,424 kN at 412 / 360 s before that")
S(st[0], "diameter_m", 5.1, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0], "engine.embed_fraction", 0.615, CUT + ": measured, the RS-68A nozzle protrudes 2.0 m below the engine section "
                                         "(1 - 2.0 / 5.2 of the assumed 5.2 m engine). Was an assumed 0.35 until 2026-12-23")
S(st[0], "layout.aft_skirt_over_D", 0.77, CUT + ": measured, 5.7 m from the LH2 tank's barrel to the base of the engine "
                                          "section (item 24), less this model's 1.8 m dome: 3.9 m / 5.1 m. The real section "
                                          "tapers (a thermal shield); this model's skirts are cylinders. Was an assumed 0.5")
S(st[0], "other_equipment_mass_kg", 2500.0, "Assumed (booster attach structure carried on the core)", "assumed")
# The real DCSS is bottle-shaped: a 5 m hydrogen tank above a smaller-diameter oxygen tank. The tool
# gives a stage ONE tank diameter, and at 5.1 m the oxygen tank's 23 m^3 is less than its own end caps,
# which the tank sizer refuses outright. 3.6 m is the declared stand-in for both tanks; it makes the
# modelled stage narrower and shorter than the real one.
st[1]["tank"]["diameter_m"] = L(3.6, "m", "Tank diameter inside the 5.1 m stage",
    "ASSUMED: the DCSS oxygen tank is smaller than the 5 m hydrogen tank, and the tool ties both tanks to "
    "one diameter. At 5.1 m the oxygen tank is geometrically infeasible (volume below its own end caps)", "assumed")
stage_common(st[1], "DCSS 5 m (RL10B-2)", 5.1, 1, F_vac=110000.0, isp_vac=465.5, mode="vacuum",
             eps=(280.0, "Assumed (RL10B-2 extendible nozzle)", "assumed"), pc=(4.4e6, "Assumed", "assumed"),
             L=4.2, de=2.15, emb=0.3,
             src=UG + ", para 1.2.2: RL10B-2 110 kN (24,750 lb), 465 s; 5 m stage propellant 27,200 kg, burn over 1,125 s. "
                 "ULA Delta IV page: 465.5 s. " + D4 + ": DCSS propellant 27,220 kg, empty 3,490 kg")
S(st[1], "diameter_m", 5.1, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[1], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("Common Booster Core (strap-on)", 2, 2, "liquid",
                               fuel="LH2", ox="LOX", of=6.0, isp_vac=RS68A_ISP_VAC, isp_sl=RS68A_ISP_SL,
                               m_prop=200400.0, tb=242.0, inert_method="user_mass", inert_kg=26760.0,
                               D=5.1, de=2.4, ln=2.0, gap=0.15, nose=1.1, attach=0.0,
                               src=D4 + ": CBC propellant 200,400 kg, empty 26,760 kg, diameter 5.1 m. " + UG
                                   + ", Figs. 2-4 and 2-6: strap-on cutoff at 242 s. " + RS68A
                                   + ". The tool takes a liquid strap-on's flow from its load and burn time: "
                                     "200,400 kg in 242 s is 828 kg/s, 94 % of the guide's 883.7 kg/s - the "
                                     "published load is short of the guide's thrust and timeline (see the case header)")
for k, v, why in (("nose_length_over_D", 1.1, "measured, the strap-ons' nose cones (item 9) are 5.7 m on the 5.1 m core: "
                                             "L/D 1.1. Was an assumed 0.4 until 2026-12-23"),
                  ("nozzle_length_m", 2.0, "measured, the RS-68A nozzle protrudes 2.0 m below the engine section. Was an "
                                           "assumed 3.0 m until 2026-12-23"),
                  ("base_z_offset_m", 0.0, "the three cores' nozzle exits in one plane")):
    r["boosters"][k]["s"], r["boosters"][k]["t"] = f"{CUT}: {why}", "reference"
r["boosters"]["core_throttle_fraction"] = L(0.545, "-", "Core thrust while the boosters burn (fraction of full)",
    UG + ", Figs. 2-4 and 2-6 (sequence of events): 'Core throttle at 54.5 %'. Para 1.2.1 says it can go to 55 %",
    "reference")
r["boosters"]["core_throttle_after_s"] = L(46.0, "s", "Core throttles down at (time after lift-off)",
    UG + ", Fig. 2-6 (Heavy, LEO): throttle-down starts at 43 s and reaches 54.5 % at 49 s (47 and 53 s on the GTO "
    "flight of Fig. 2-4). The tool steps the throttle; 46 s is the middle of the LEO ramp", "reference")
boosted["delta4_heavy"] = (r, dict(name="VAL-DeltaIVHeavy",
                                   description="Delta IV Heavy (3 x Common Booster Core + DCSS), 28.4 t to LEO - "
                                               "the liquid-strap-on case"))

# ------------------------------------------------- H-IIA 202 (2 x SRB-A on a hydrolox core)
# Added for R23 to exercise the published solid-stage relation (R18) on a FOURTH real vehicle, and the first
# one where composite-cased solid strap-ons sit on a hydrolox core rather than carrying the whole first stage.
# Its SRB-A is one of the 17 composite stages in the Zandbergen table solid_inert is built from, which makes
# the comparison between Edberg & Costa and relation unusually direct here.
H2 = "spaceflight101.com 'H-IIA 202 Launch Vehicle' (read 2026-10-17)"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 10000.0, "JAXA H-IIA brochure (Oct 2015) and AIAA vehicle guide (read 2026-12-16): H2A202 10,000 kg to LEO, 300 km at 30.4 deg, with the full-length first-stage nozzle. Was 11,000 kg from " + H2 + ", which states no orbit")
S(r, "mission.payload_envelope_diameter_m", 3.7, "Assumed inside the 4 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 8.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "LEO", "The 11 t figure is the LEO one", "reference")
S(r, "mission.orbit.perigee_altitude_km", 300.0, "JAXA H-IIA brochure (Oct 2015) / AIAA vehicle guide: LEO 300 km, the orbit of the 10 t figure")
S(r, "mission.orbit.inclination_deg", 30.4, "JAXA H-IIA brochure (Oct 2015) / AIAA vehicle guide: 30.4 deg")
S(r, "mission.launch_site.latitude_deg", 30.4, "Tanegashima Space Center 30.4 deg N")
S(r, "fairing.diameter_m", 4.0, H2 + ": 4 m core and fairing")
S(r, "fairing.material", "composite", "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.644, 0.356], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.669 / 0.331) from the published stage and strap-on masses (2026-12-16): ideal delta-v of each burn of the vehicle tools/validate_ascent.py builds from them (core and strap-ons together while both burn, Edberg & Costa Eq. 5:66 mass-averaged Isp, stage 1 weighted 1/3 sea level), summed per stage, 9,703 m/s in total. Was an assumed starting split, 0.66 / 0.34, which is what the app sizes whenever it refuses the optimum", "reference")
r["mission"]["losses"]["ascent_time_override_s"] = L(920.0, "s", "Ascent time used by the loss regression",
    "ASSUMED: first stage 390 s plus a first LE-5B burn to the parking orbit, well short of its 530 s "
    "nominal. The LE-5B is low-thrust enough that the loss regression diverges without this", "assumed")
S(r, "constraints.max_vehicle_length_m", 60.0, "User (lenient; published 53 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.05, "Lowered: the SRB-A is modelled at its burn-average thrust", "assumed")
S(r, "constraints.max_accel_g", 6.0, "Assumed", "assumed")
st = r["stages"]
for i in (0, 1):
    for role, p_ in (("fuel", "LH2"), ("oxidizer", "LOX")):
        S(st[i], role, p_, H2 + ": both stages are LH2/LOX", "reference")
    S(st[i], "tank.order_bottom_to_top", ["oxidizer", "fuel"], "Assumed LOX aft", "assumed")
    S(st[i], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference")
    S(st[i], "tank.arrangement", "separate", "Assumed", "assumed")
    S(st[i], "tank.dome_aspect_ratio", 1.41421356, "Edberg & Costa p.476", "reference")
S(st[0], "mixture_ratio_OF", 5.55, H2 + ": 87,100 kg LOX / 15,700 kg LH2", "reference")
S(st[1], "mixture_ratio_OF", 5.0, M_H2 + ", Sec. 1.3 vehicle data: LE-5B 'MR 5.0'. Was 4.55 from the propellant masses on "
  "spaceflight101 until 2026-12-24")
S(st[0], "tank.order_bottom_to_top", ["fuel", "oxidizer"], M_H2 + ", Sec. 1.3: 'LE-7A engine, engine section, LH2 tank, "
  "center body section, LOX tank and interstage section'. Was LOX aft (assumed) until 2026-12-24")
S(st[1], "tank.order_bottom_to_top", ["oxidizer", "fuel"], M_H2 + ", Sec. 1.3 cutaway: second stage LH2 tank above the "
  "LOX tank")
stage_common(st[0], "H-IIA first stage (LE-7A)", 4.0, 1, F_vac=1098000.0, isp_vac=440.0, isp_sl=349.0,
             eps=(52.0, H2, "reference"), pc=(12.7e6, H2, "reference"), L=3.7, de=1.82, emb=0.4,
             src=H2 + ": LE-7A 1,098 kN vac, Isp 349/446 s, Pc 12.7 MPa, area ratio 52; stage propellant "
                 "102,800 kg, inert ~11,200 kg, 390 s burn, 37.2 m long")
S(st[0], "diameter_m", 4.0, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0], "other_equipment_mass_kg", 900.0, "Assumed (SRB attach structure on the core)", "assumed")
st[1]["tank"]["diameter_m"] = L(2.8, "m", "Tank diameter inside the 4 m stage",
    "ASSUMED: the second stage's 16.6 t of hydrolox does not fill a 4 m envelope. The tank sizer refuses "
    "anything above about 3.09 m here, because past that the two end caps alone hold more than the oxygen "
    "tank needs; 2.8 m leaves a real barrel on both tanks", "assumed")
stage_common(st[1], "H-IIA second stage (LE-5B)", 4.0, 1, F_vac=137000.0, isp_vac=448.0, mode="vacuum",
             eps=(110.0, "JAXA figure carried by the same page", "assumed"), pc=(3.58e6, H2, "reference"),
             L=2.79, de=1.58, emb=0.3,
             src=H2 + ": LE-5B 137 kN, Isp 447 s, Pc 3.58 MPa; stage propellant 16,600 kg, 9.2 m long. The "
                 "page does NOT give the second stage's empty mass, so it is sized by the tool's own MERs")
S(st[1], "diameter_m", 4.0, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[1], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("SRB-A", 2, 2, "solid", propellant="HTPB_AP_AL20", isp_vac=283.0, isp_sl=250.0,
                               m_prop=65040.0, tb=100.0, inert_method="user_mass", inert_kg=11360.0,
                               D=2.5, de=2.2, ln=2.0, gap=0.25, nose=1.5,
                               src=M_H2 + ", Sec. 1.3: SRB-A (H2A202) 65 t of HTPB propellant, 2,520 kN max, Isp "
                                   "283 s in vacuum (was 280 s until 2026-12-24), 100 s, 2.5 m, monolithic CFRP case. "
                                   + H2 + ": SRB-A propellant 65,040 kg, launch mass 76,400 kg (so 11,360 kg "
                                   "inert), 2,260 kN, 100 s, 2.5 m diameter, Pc 11.8 MPa. Sea-level Isp 250 s "
                                   "ASSUMED; the page gives one Isp of 280 s without an altitude. Zandbergen "
                                   "(2026) lists the same motor at 65.04 t propellant and 10.5 t inert, the "
                                   "difference being attach hardware")
boosted["h2a_202"] = (r, dict(name="VAL-H-IIA-202",
                              description="H-IIA 202 (2 x SRB-A + LE-7A core + LE-5B), 10 t to 300 km LEO"))

# ------------------------------------------- Soyuz-2.1b (4 TAPERED liquid strap-ons, the hard geometry case)
# Added for R23 because it is the case this tool's booster model cannot represent: the four strap-ons are
# tapered cylinders, and `boosters` carries ONE diameter. The sizing is expected to be reasonable and the
# GEOMETRY is expected to be wrong, which is the point of adding it.
SZ = "spaceflight101.com 'Soyuz 2-1B Launch Vehicle' (read 2026-10-17)"
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 7800.0, SZ + ": 7,800 kg to LEO")
S(r, "mission.payload_envelope_diameter_m", 3.3, "Assumed inside the 4.1 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 7.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "LEO", "The 7.8 t figure is the LEO one", "reference")
S(r, "mission.orbit.perigee_altitude_km", 200.0, "ASSUMED reference LEO", "assumed")
S(r, "mission.orbit.inclination_deg", 51.6, "ASSUMED standard Baikonur inclination", "assumed")
S(r, "mission.launch_site.latitude_deg", 45.6, "Baikonur 45.6 deg N")
S(r, "fairing.diameter_m", 4.1, "ASSUMED: the ST-type fairing is 4.1 m", "assumed")
S(r, "fairing.material", "composite", "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.553, 0.447], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.570 / 0.430) from the published stage and strap-on masses (2026-12-16): ideal delta-v of each burn of the vehicle tools/validate_ascent.py builds from them (core and strap-ons together while both burn, Edberg & Costa Eq. 5:66 mass-averaged Isp, stage 1 weighted 1/3 sea level), summed per stage, 9,530 m/s in total. Was an assumed starting split, 0.72 / 0.28, which put too little on Blok I and made the as-published run +16 %", "reference")
r["mission"]["losses"]["ascent_time_override_s"] = L(560.0, "s", "Ascent time used by the loss regression",
    "Core 280 s plus the 230 s RD-0124 burn, plus staging delays (" + SZ + ")", "reference")
S(r, "constraints.max_vehicle_length_m", 55.0, "User (lenient; published 46.1 m)", "user")
S(r, "constraints.min_tw_liftoff", 1.1, "Assumed", "assumed")
S(r, "constraints.max_accel_g", 6.0, "Assumed", "assumed")
st = r["stages"]
for i in (0, 1):
    for role, p_ in (("fuel", "RP-1"), ("oxidizer", "LOX")):
        S(st[i], role, p_, SZ + ": LOX/kerosene throughout", "reference")
    S(st[i], "tank.order_bottom_to_top", ["fuel", "oxidizer"], "Assumed", "assumed")
    S(st[i], "tank.arrangement", "separate", "Assumed", "assumed")
S(st[0], "mixture_ratio_OF", 2.43, SZ + ": core 63,800 kg LOX / 26,300 kg kerosene", "reference")
S(st[1], "mixture_ratio_OF", 2.34, SZ + ": third stage 17,800 kg LOX / 7,600 kg kerosene", "reference")
stage_common(st[0], "Blok A core (RD-108A)", 2.95, 1, F_vac=990200.0, isp_vac=321.0, isp_sl=258.0,
             eps=(18.86, "Four chambers; the published area ratio", "assumed"),
             pc=(5.85e6, "Commonly published figure", "assumed"), L=2.86, de=1.0, emb=0.4,
             src=SZ + ": RD-108A 792.5 kN SL / 990.2 kN vac, Isp 258/321 s; core propellant 90,100 kg, empty "
                 "6,545 kg, 280 s burn, 2.95 m diameter, 27.8 m long. The core burns from lift-off ALONGSIDE "
                 "the strap-ons, which is exactly the parallel burn of Edberg & Costa Sec. 5.11")
S(st[0], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[0], "other_equipment_mass_kg", 800.0, "Assumed (strap-on attach structure on the core)", "assumed")
st[1]["tank"]["diameter_m"] = L(2.2, "m", "Tank diameter inside the 2.66 m stage",
    "ASSUMED: at the full 2.66 m the tool's tank sizer refuses the stage, because the end caps alone would "
    "hold more than the tanks need. The real Blok I tanks do not fill its envelope either", "assumed")
stage_common(st[1], "Blok I third stage (RD-0124)", 2.66, 1, F_vac=294300.0, isp_vac=359.0, mode="vacuum",
             eps=(100.0, "Commonly published figure", "assumed"),
             pc=(15.7e6, "Commonly published figure", "assumed"), L=1.575, de=2.4, emb=0.3,
             src=SZ + ": RD-0124 294.3 kN vac, Isp 359 s; stage propellant 25,400 kg, empty 2,355 kg, 230 s "
                 "burn, 2.66 m diameter, 6.74 m long")
S(st[1], "engine.thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("Blok B/V/G/D strap-on", 4, 4, "liquid", fuel="RP-1", ox="LOX", of=2.48,
                               isp_vac=320.0, isp_sl=263.0, m_prop=39160.0, tb=120.0,
                               inert_method="user_mass", inert_kg=3784.0,
                               D=2.68, de=1.0, ln=2.0, gap=0.05, nose=2.5,
                               src=SZ + ": each strap-on holds 39,160 kg of propellant (27,900 kg LOX / "
                                   "11,260 kg RP-1), dry 3,784 kg, launch 44,413 kg; RD-107A 838.5 kN SL / "
                                   "1,021.3 kN vac, Isp 263/320 s, 120 s burn, 2.68 m maximum diameter, "
                                   "19.6 m long. THE REAL STRAP-ONS ARE TAPERED CYLINDERS - the oxidiser tank "
                                   "sits in the conical part - and this tool gives a booster ONE diameter, so "
                                   "the modelled booster is a 2.68 m cylinder and its LENGTH will not match")
boosted["soyuz2_1b"] = (r, dict(name="VAL-Soyuz-2.1b",
                                description="Soyuz-2.1b (4 tapered liquid strap-ons + Blok A + Blok I), "
                                            "7.8 t to LEO - the tapered-booster case"))

for k, (raw, meta) in boosted.items():
    write(k, raw, meta)
print("wrote booster cases:", sorted(boosted))


# ==================================================================================================
# v0.27 additions. Both were chosen to break a CONFOUND, not to pad the sample.
#
# docs/ACCURACY.md section 6b records that no ascent-loss correction could be calibrated, because in the
# existing 18 vehicles payload mass and orbital altitude are indistinguishable: every small-payload case
# flies to 500-700 km SSO and every large-payload one to about 200 km. M-V was the only separating point.
# These two cases are both separating points, and they pull in opposite directions:
#
#   Minotaur I   580 kg  -> 185 km   a SMALL payload to a LOW orbit, with complete published stage masses
#   Long March 12 12,000 kg -> 200 km  a LARGE payload to a low orbit, and the SAME vehicle also publishes
#                                      6,000 kg to 700 km SSO, so one set of hardware spans both regimes
# ==================================================================================================
newer = {}

# ------------------------------------------------------------------ Minotaur I (4 solid stages)
# The value of this case is that its masses CLOSE against an independently published lift-off mass.
# Stage gross/empty masses come from Encyclopedia Astronautica's Minotaur-1 stage table; the two Orion
# motors are corroborated by the Pegasus XL specification table already used by the pegasus_xl case
# (Orion 50XL: 416 kg empty / 3,925 kg propellant; Orion 38: 126 kg / 770 kg). Summing all four stages
# gives 31,717 kg of propellant and 3,629 kg of inert; with the 580 kg payload that is 35,926 kg against
# a published 36,200 kg, leaving 274 kg for the fairing, avionics and adapter. Those two figures come from
# different sources and agree to 0.8 %, which is the strongest consistency check available here.
#
# PROVENANCE. Encyclopedia Astronautica is a secondary compilation, not a manufacturer document, and it is
# tagged `reference` with the source named so a reader can discount it. Its own M55A1 motor page disagrees
# slightly with its Minotaur-1 stage table (22,900/2,500 kg against 23,077/2,292 kg); the stage table is
# used because the rest of the vehicle is taken from it, and the discrepancy is written into the source
# string. The Minotaur I User's Guide (Orbital ATK Release 3.0) is the primary source for the payload
# figure and is cited by Wikipedia, but its PDF could not be retrieved from this workspace.
MIN = ("Encyclopedia Astronautica 'Minotaur' stage table (secondary compilation, not a manufacturer "
       "document): stage 1 Minuteman-1 M55A1 gross 23,077 kg / empty 2,292 kg / 791.3 kN vac / Isp 262 vac, "
       "237 SL / 60 s; stage 2 SR19 gross 7,032 kg / empty 795 kg / 267.7 kN / Isp 288 s / 66 s. NOTE the "
       "same site's standalone M55A1 page gives 22,900/2,500 kg and 59 s instead")
MUG = ("Minotaur I User's Guide (Orbital ATK, Release 3.0) as quoted by Wikipedia 'Minotaur I': 580 kg to a "
       "185 km, 28.5 deg low Earth orbit; 36,200 kg lift-off mass. The PDF itself was not reachable from "
       "this workspace, so the figure is taken at second hand")
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 580.0, MUG)
S(r, "mission.payload_envelope_diameter_m", 0.95, "Assumed inside the 1.27 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 1.4, "Assumed", "assumed")
S(r, "mission.orbit.type", "LEO", MUG + ": 185 km circular", "reference")
S(r, "mission.orbit.perigee_altitude_km", 185.0, MUG)
S(r, "mission.orbit.inclination_deg", 28.5, MUG)
S(r, "mission.launch_site.site", "Cape Canaveral Space Force Station",
  MUG + ". NOTE Minotaur I never actually flew from the Cape - it flew from Vandenberg, Wallops and Kodiak - "
        "but the 580 kg/185 km/28.5 deg reference capability is quoted for that latitude, so it is the "
        "latitude that makes the published figure reproducible")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 1.27, M_MI + ", Sec. 2: the baseline 50 in. (1.27 m) fairing")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "fairing.material", "composite", M_MI + ", Sec. 5.1: 'two graphite composite halves'. Was an assumed metal until "
  "2026-12-24")
S(r, "fairing.jettison_at_stage_start", 3, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.242, 0.208, 0.346, 0.204], "DERIVED by tools/derive_splits.py (re-derived 2027-01-01; was 0.252 / 0.216 / 0.342 / 0.190) from the published stage masses (2026-12-16): ideal delta-v per stage over their sum, 8,776 m/s in total (tools/derive_splits.py prints each stage's), stage 1 Isp weighted 1/3 sea level (Edberg & Costa Eq. 4:18), from the stage masses and payload of REF in tools/run_validation.py. Was an assumed starting split, 0.24 / 0.21 / 0.34 / 0.21, which the app sizes whenever it refuses the optimum", "reference")
S(r, "constraints.max_vehicle_length_m", 60.0,
  "User (lenient; compared against the published 19.21 m). Loose because the tool runs long on solids - "
  "see docs/ACCURACY.md section 4.6", "user")
S(r, "constraints.min_tw_liftoff", 1.2, "Assumed", "assumed")
st = add_stage(r, 4)
# Stage 1 - M55A1 (Minuteman I first stage, Thiokol TX-55). Atmospheric, so weighted Isp.
solidify(st[0], "M55A1 (Minuteman I stage 1)", 1.67, "HTPB_AP_AL20",
         motor_block("M55A1 (TX-55)", "burn_time", tb=60.0, isp_vac=262.0, isp_sl=237.0, mode="weighted",
                     eps=10.0, eps_src="Assumed (sea-level first-stage nozzle)", pc=4.5e6,
                     casing="book_steel",
                     src=MIN + ". Steel case: a 1960s Minuteman motor, so book_steel is the right relation "
                               "- see docs/ACCURACY.md section 6 on why Kibbey is not used on steel"),
         sep=20.0, other=30.0,
         src=MIN + ": stage 1 diameter 1.67 m, length 7.49 m")
# Stage 2 - SR19 (Minuteman II second stage, Aerojet SR19-AJ-1). Steel case, same era.
solidify(st[1], "SR19 (Minuteman II stage 2)", 1.33, "HTPB_AP_AL20",
         motor_block("SR19-AJ-1", "burn_time", tb=66.0, isp_vac=288.0, mode="vacuum",
                     eps=28.0, eps_src="Assumed", pc=4.5e6, casing="book_steel",
                     src=MIN + ". Steel case, 1960s Aerojet motor"),
         sep=15.0, other=20.0,
         src=MIN + ": stage 2 diameter 1.33 m, length 4.12 m")
# Stage 3 - Orion 50XL. Graphite-epoxy, so the size-dependent Kibbey relation (v0.26 default).
solidify(st[2], "Orion 50XL", 1.28, "HTPB_AP_AL20",
         motor_block("Orion 50XL", "burn_time", tb=69.4, isp_vac=289.4, mode="vacuum",
                     eps=56.0, eps_src="Assumed (vacuum upper-stage nozzle)", pc=4.5e6,
                     casing="kibbey_medium",
                     src=PEG_MOTORS + ": Orion 50 XL inert 416 kg, propellant 3,925 kg, 196 kN, effective vacuum Isp "
                                      "2,838 N s/kg = 289.4 s, burn 69.4 s - the same motor Pegasus XL flies as its second stage"),
         sep=10.0, other=15.0,
         src=PEG_MOTORS + ": Orion 50 XL diameter 128 cm")
# Stage 4 - Orion 38, the same motor Pegasus XL flies as its third stage.
solidify(st[3], "Orion 38", 0.97, "HTPB_AP_AL20",
         motor_block("Orion 38", "burn_time", tb=68.5, isp_vac=287.3, mode="vacuum",
                     eps=56.0, eps_src="Assumed", pc=4.5e6, casing="kibbey_medium",
                     AR=1.3, AR_src="DERIVED from the published numbers, not assumed for convenience: at "
                                    "770 kg of propellant and 0.97 m diameter the casing needs about "
                                    "0.479 m3, while two HEMISPHERICAL domes at that radius would already "
                                    "occupy 0.463 m3 - the real motor would have almost no cylindrical "
                                    "barrel, so its domes must be shallower than hemispherical. 1.3 gives "
                                    "the stage a barrel of sensible length",
                     src=PEG_MOTORS + ": Orion 38 inert 126 kg, propellant 770 kg, 36 kN, effective vacuum Isp "
                                      "2,817 N s/kg = 287.3 s, burn 68.5 s"),
         sep=0.0, other=10.0,
         src=PEG_MOTORS + ": Orion 38 diameter 97 cm")
S(r, "vehicle.payload_adapter_method", "auto",
  "Edberg & Costa 1st-ed. errata p.443: 0.15 m_PL for smaller payloads", "reference")
newer["minotaur1"] = (r, dict(name="VAL-Minotaur-I",
                              description="Orbital/Northrop Minotaur I (4 solid stages), 580 kg to 185 km "
                                          "LEO - a SMALL payload to a LOW orbit, which the loss-model "
                                          "analysis in docs/ACCURACY.md section 6b had no example of"))

# ------------------------------------------------------------------ Long March 12 (2 liquid kerolox stages)
# Chosen because ONE vehicle publishes three payload/orbit pairings - 12,000 kg to 200 km, 10,000 kg to
# 300 km and 6,000 kg to 700 km SSO - against one lift-off mass. That makes it the only case in the set
# that can test the altitude dependence of the delta-v budget with the hardware held fixed. The headline
# case is the 200 km one; tests/test_validation_cases.py checks the other two pairings against the same
# 433 t, which is a statement about the budget rather than about the mass model.
#
# No stage masses are published, so this case cannot join the published-mass dv-gap comparison. The Isp
# values are the base YF-100's, because the uprated YF-100K's are not published - that is tagged `assumed`
# and tools/reference_quality.py will list this case as reference-weak, which is correct.
CZ12 = "Wikipedia 'Long March 12' infobox: 433 t lift-off mass, 62 m tall, 3.8 m diameter, two stages"
CZ12P = ("Wikipedia 'Long March 12' infobox payload table: 12,000 kg to 200 km LEO, 10,000 kg to 300 km "
         "LEO, 6,000 kg to 700 km SSO")
YF100 = ("Wikipedia 'YF-100': vacuum thrust 1,340 kN, sea-level 1,200 kN, Isp 335 s vacuum / 300 s sea "
         "level, chamber pressure 18 MPa, nozzle ratio 35, engine diameter 1.338 m. The CZ-12 flies the "
         "UPRATED YF-100K at 1,250 kN sea level each (Wikipedia 'Long March 12': 4 engines, 5,000 kN "
         "total); the K variant's Isp is NOT published, so the base engine's is used here")
YF115 = ("Wikipedia 'YF-115': vacuum thrust 176.5 kN, sea-level 147.1 kN, Isp 341.5 s vacuum, chamber "
         "pressure 12 MPa, mixture ratio 2.5, oxidizer-rich staged combustion, 2.325 m long, 0.946 m "
         "diameter. The CZ-12 page gives 360 kN total for two engines, i.e. 180 kN each")
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 12000.0, CZ12P)
S(r, "mission.payload_envelope_diameter_m", 3.4, "Assumed inside the 3.8 m stage diameter", "assumed")
S(r, "mission.payload_envelope_length_m", 6.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "LEO", CZ12P + ": the 12 t figure is quoted at 200 km", "reference")
S(r, "mission.orbit.perigee_altitude_km", 200.0, CZ12P)
S(r, "mission.orbit.inclination_deg", 19.7,
  "Assumed: a due-east launch from Wenchang, whose latitude is 19.6145 deg, so the inclination is set "
  "marginally above it - a direct ascent cannot reach an inclination BELOW the launch latitude without a "
  "dog-leg, which this tool does not model. The published payload figure states no inclination", "assumed")
S(r, "mission.launch_site.site", "Wenchang Space Launch Site",
  "Wikipedia 'Long March 12': every flight to date from Wenchang Commercial, LC-2 (Hainan)")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 3.8,
  "Model limitation: this tool forces the fairing diameter to the upper-stage diameter. nextspaceflight "
  "gives a 3.8 m fairing; other sources quote a 5.2 m option", "assumed")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.42, 0.58], "Assumed starting split", "assumed")
st = r["stages"]
for i in (0, 1):
    S(st[i], "mixture_ratio_OF", 2.5, YF115 + " (the YF-115's published O/F, applied to both kerolox stages)")
    S(st[i], "engine.gimbal_method", "none", "Assumed included in engine mass", "assumed")
S(st[0], "engine.mass_method", "user", YF100 + ": engine mass 180 kg", "reference")
S(st[0], "engine.mass_user_per_engine_kg", 180.0, YF100 + ": 180 kg per engine")
S(st[1], "engine.mass_method", "mer", "Edberg & Costa Table 8.9: no published YF-115 dry mass found", "assumed")
# Thrust is DERIVED rather than taken from the base engine, and the arithmetic is in the source string:
# the CZ-12 page publishes 5,000 kN SL for four engines, i.e. 1,250 kN SL each, against the base YF-100's
# 1,200 kN SL / 1,340 kN vac. Scaling by that engine's own vac/SL ratio gives 1,250 x 1340/1200 = 1,396 kN
# vacuum. Using the base engine's 1,340 kN unscaled would have under-stated the uprated K by 4 %.
stage_common(st[0], "Long March 12 stage 1", 3.8, 4, F_vac=1250000.0 * 1340.0 / 1200.0,
             isp_vac=335.0, isp_sl=300.0,
             mode="weighted", eps=(35.0, YF100 + ": nozzle ratio 35", "reference"),
             pc=(18.0e6, YF100 + ": chamber pressure 18 MPa", "reference"),
             L=3.0, de=1.338, emb=0.5,
             src=YF100 + ". THRUST DERIVED: 1,250 kN SL each (5,000 kN total, published for the K) scaled "
                         "by the base engine's own vacuum/sea-level ratio 1340/1200 = 1,395.8 kN vacuum",
             t="assumed")
S(st[0], "diameter_m", 3.8, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
stage_common(st[1], "Long March 12 stage 2", 3.8, 2, F_vac=180000.0, isp_vac=341.5, mode="vacuum",
             eps=(80.0, "Assumed (vacuum upper stage); the published figure was not found", "assumed"),
             pc=(12.0e6, YF115 + ": chamber pressure 12 MPa", "reference"),
             L=2.325, de=0.946, emb=0.5, src=YF115)
S(st[1], "diameter_m", 3.8, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient; compared against the published 62 m)", "user")
newer["cz12"] = (r, dict(name="VAL-LongMarch-12",
                         description="CASC/SAST Long March 12 (2 kerolox stages), 12 t to 200 km LEO - the "
                                     "only case publishing three payload/orbit pairings for one vehicle"))

for k, (raw, meta) in newer.items():
    write(k, raw, meta)
print("wrote v0.27 cases:", sorted(newer))


# ------------------------------------------------------------------ Ariane 62 (2 x P120C + hydrolox core)
# THE CATEGORY THE SET WAS STILL MISSING: a LARGE payload to a HIGH orbit. Before this, the high-altitude
# cases were Electron (200 kg @ 500 km), Scout G-1 (165 kg @ 555 km), Vega (1,430 kg @ 700 km) and Vega C
# (2,300 kg @ 700 km) - every one a small payload. Ariane 62's 7,200 kg to SSO triples the largest payload
# at high altitude and is the other half of the pair Minotaur I started (docs/ACCURACY.md section 6b.1).
#
# Long March 6A was the first candidate for this slot and was REJECTED: its four FG-112 boosters supply
# 4,828 kN of a 7,204 kN lift-off thrust and no source publishes their propellant mass, inert mass, Isp or
# burn time. Deriving the booster propellant from the published lift-off mass would have meant fitting to
# the very number the case is meant to validate.
#
# THE ALTITUDE IS DERIVED, NOT ASSUMED, and this is the nice part. Wikipedia gives the payload as
# "7,200 kg to SSO at 97.4 deg" and states no altitude. But a sun-synchronous orbit ties inclination to
# altitude: i = arccos(-(a/12352 km)^3.5). At 500 km that gives 97.40 deg, against 97.03 at 400 km and
# 97.79 at 600 km - so the published inclination pins the altitude to 500 km within a few tens of km.
#
# The P120C is the same motor Vega C flies as its first stage, and the two Wikipedia pages corroborate each
# other independently: Vega C gives 141,634 kg propellant / 11,200 kg empty / Isp 279 s / 135.7 s burn, and
# Ariane 6 gives 141,400 kg / 11,200 kg / Isp 280 s / 134 s. The propellant figures agree to 0.17 % and the
# empty masses are identical. The Ariane 6 figures are used here.
A6 = ("Wikipedia 'Ariane 6' infobox, Ariane 62 variant: 530,000 kg lift-off, 63 m tall, 5.4 m core "
      "diameter, 2 stages + 2 P120C boosters; 10,350 kg to LEO, 7,200 kg to SSO at 97.4 deg, 4,500 kg to "
      "GTO; LLPM 140,000 kg propellant, 1 x Vulcain 2.1 at 1,370 kN, 468 s burn; ULPM 32,000 kg propellant, "
      "6,000 kg dry, 1 x Vinci at 180 kN")
P120 = ("Wikipedia 'Ariane 6': P120C propellant 141,400 kg, empty 11,200 kg, 4,780 kN, Isp 280 s, 134 s "
        "burn. CORROBORATED independently by Wikipedia 'Vega C', which gives the same motor as 141,634 kg "
        "propellant, 11,200 kg empty, Isp 279 s, 135.7 s burn and 3.4 m diameter - 0.17 % apart on "
        "propellant and identical on empty mass")
VUL = ("Wikipedia 'Vulcain (rocket engine)' and the Ariane 5 ECA case already in this set: Vulcain 2 "
       "1,359-1,390 kN vacuum, Isp 432 s vacuum / 310 s sea level, nozzle ratio 58.2, dry mass 1,800 kg. "
       "The Ariane 62 flies the Vulcain 2.1 derivative, whose own Isp is NOT separately published, so the "
       "Vulcain 2 figures are used and the thrust is taken from the Ariane 6 page's 1,370 kN")
VIN = ("Wikipedia 'Vinci (rocket engine)': LOX/LH2 expander cycle, 180 kN vacuum, Isp 457.2 s vacuum, "
       "chamber pressure 60 bar, nozzle ratio 240, mixture ratio 6.1, 3.22 m long, 1.84 m nozzle diameter, "
       "dry mass about 550 kg")
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 7200.0, M_A6 + ", Sec. 2.4.2: 'A62 performance is 7,200 kg @ 500 km (i = 97.4 deg)'")
S(r, "mission.payload_envelope_diameter_m", 4.5, "Assumed inside the 5.4 m fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 8.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "SSO", A6 + ": the 7,200 kg figure is quoted for a sun-synchronous orbit",
  "reference")
S(r, "mission.orbit.perigee_altitude_km", 500.0, M_A6 + ", Sec. 2.4.2: 500 km (was derived from the 97.4 deg "
  "inclination until 2026-12-23, which gave the same 500 km)")
S(r, "mission.orbit.inclination_deg", 97.4, M_A6 + ", Sec. 2.4.2: i = 97.4 deg")
S(r, "mission.launch_site.site", "Guiana Space Centre, Kourou",
  "Wikipedia 'Ariane 6': Guiana Space Centre, ELA-4")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 5.4,
  "Wikipedia 'Ariane 6': 5.4 m. This case is one of the few where the tool's rule that the fairing matches "
  "the upper-stage diameter is actually true of the real vehicle")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.50, 0.50],
  "CONSTRAINED, not fitted. Two numbers bracket this. The real ULPM's published masses - 32,000 kg of "
  "propellant on a 6,000 kg dry stage carrying 7,200 kg - give 457.2 s x g0 x ln(45,200/13,200) = "
  "5,519 m/s, about 53 % of this mission's budget, so the real split is near 0.47/0.53. But the core must "
  "also outlast the boosters: at 1,370 kN and 432 s it burns 323.4 kg/s, so over the P120C's 134 s it has "
  "to carry at least 43,333 kg, and a stage-1 share below 0.50 starves it below that and the design is "
  "correctly refused. 0.50 is the lowest share that satisfies the phasing constraint. It is not a lever on "
  "the answer: 0.50 to 0.56 moves lift-off mass by 0.6 % (405,226 to 407,535 kg)", "assumed")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient; compared against the published 63 m)",
  "user")
st = r["stages"]
# BOTH stages are LH2/LOX. Leaving the base design's kerolox in place while setting an O/F of 6.1 produced
# a nonsense combination whose tanks needed 3 m3 instead of about 88 m3, and the sizing refused it at the
# first iteration - which is the tank geometry check doing its job.
for i in (0, 1):
    S(st[i], "engine.gimbal_method", "none", "Assumed included in engine mass", "assumed")
    for role, p_ in (("fuel", "LH2"), ("oxidizer", "LOX")):
        S(st[i], role, p_, A6 + ": both stages are LH2/LOX", "reference")
    S(st[i], "tank.order_bottom_to_top", ["oxidizer", "fuel"], "Assumed LOX aft, LH2 forward", "assumed")
    S(st[i], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference")
    S(st[i], "tank.dome_aspect_ratio", 1.41421356, "Edberg & Costa p.476", "reference")
S(st[0], "mixture_ratio_OF", 6.1,
  "ASSUMED equal to the Vinci's published 6.1; the Vulcain 2.1's own ratio was not found", "assumed")
S(st[1], "mixture_ratio_OF", 6.1, VIN + ": mixture ratio 6.1")
S(st[0], "engine.mass_method", "user", VUL + ": dry mass 1,800 kg", "reference")
S(st[0], "engine.mass_user_per_engine_kg", 1800.0, VUL + ": Vulcain 2 dry mass 1,800 kg")
S(st[1], "engine.mass_method", "user", VIN + ": dry mass about 550 kg", "reference")
S(st[1], "engine.mass_user_per_engine_kg", 550.0, VIN + ": about 550 kg including the extendable nozzle")
stage_common(st[0], "LLPM (Vulcain 2.1)", 5.4, 1, F_vac=1370000.0, isp_vac=432.0, isp_sl=310.0,
             mode="weighted", eps=(58.2, VUL + ": nozzle ratio 58.2", "reference"),
             pc=(11.73e6, VUL + ": chamber pressure 117.3 bar", "reference"),
             L=3.44, de=2.1, emb=0.5, src=A6 + ". " + VUL)
# Same limitation the Ariane 5 ESC-A case documents: the tool ties tank size to tank.diameter_m, and a
# 5.4 m tank holding 32 t of hydrolox has end caps larger than the propellant volume at the SEED, so the
# first iteration is refused before the loop can converge. The ESC-A uses 3.2 m; the ULPM carries twice the
# propellant, so 3.6 m. This understates nothing in the mass budget that matters - a narrower, longer tank
# has MORE surface area, so the tank mass this produces is if anything conservative.
# WHY BOTH TANKS ARE NARROWER THAN THE 5.4 M STAGE. A hydrolox stage's LOX tank is volumetrically about a
# third of its LH2 tank (LOX 1,141 kg/m3 against LH2 71), and this tool gives both tanks one diameter. The
# real stages are 5.4 m and the LOX tank is simply much shorter - 105 m3 in a 5.4 m tank leaves a 2.1 m
# barrel, which is fine. But the tool sizes a MINIMAL core for this mission, about 52 t of propellant where
# the real LLPM holds 140 t, and a minimal core's LOX tank (48 m3) is smaller than a 5.4 m tank's end caps
# (58 m3). So the narrowing is a consequence of the next paragraph, not an independent assumption.
st[0]["tank"]["diameter_m"] = L(4.6, "m", "Tank diameter inside the 5.4 m stage",
    "ASSUMED, and a consequence of minimal sizing: the real LLPM tanks are 5.4 m, but the stage this tool "
    "sizes for the mission holds about 52 t rather than the real 140 t, and that much LOX does not fill a "
    "5.4 m tank. See the Ariane 6 note in docs/ACCURACY.md", "assumed")
st[1]["tank"]["diameter_m"] = L(3.4, "m", "Tank diameter inside the 5.4 m stage",
    "ASSUMED, as for the Ariane 5 ESC-A: the real ULPM tanks are close to 5.4 m, but its LOX tank holds "
    "about 24 m3 and a 5.4 m tank's end caps alone take 58 m3", "assumed")
stage_common(st[1], "ULPM (Vinci)", 5.4, 1, F_vac=180000.0, isp_vac=457.2, mode="vacuum",
             eps=(240.0, VIN + ": nozzle ratio 240", "reference"),
             pc=(6.0e6, VIN + ": chamber pressure 60 bar", "reference"),
             L=3.22, de=1.84, emb=0.3, src=A6 + ". " + VIN)
S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("P120C", 2, 2, "solid", propellant="HTPB_AP_AL20",
                               isp_vac=280.0, isp_sl=250.0,
                               m_prop=141400.0, tb=134.0, inert_method="user_mass", inert_kg=11200.0,
                               D=3.4, de=2.8, ln=2.5, gap=0.25, nose=1.5,
                               src=P120 + ". Sea-level Isp 250 s ASSUMED: the pages give one Isp of 280 s "
                                          "without an altitude, the same gap as the H-IIA SRB-A case")
# NOT REGISTERED - this case does not size, and the reason is a tool limitation rather than bad data.
# Everything above is sourced and is kept so that enabling it is one line once the limitation is lifted.
#
# TWO limitations interact. First, the tank geometry check runs at EVERY iteration including the crude
# seed, and the seed under-fills the LLPM: it asks for about 35 m3 where a 5.4 m tank's end caps alone take
# 58 m3, so iteration 1 is refused. The real LLPM holds 140,000 kg of hydrolox, about 384 m3, which fits
# that tank with room to spare - the design being refused is feasible, the SEED is not. Second, narrowing
# the LLPM tank enough to pass that check then runs into the core/booster phasing limit: the core must
# outlast the 134 s P120C burn over its own 468 s, and the seeded core does not.
#
# Making it size would need a narrower LLPM tank than the vehicle has, a narrower ULPM tank than the
# vehicle has, AND a delta-v split chosen until the loop survives. That last one is tuning inputs until a
# vehicle works, which is exactly what this project does not do, so the case is left disabled.
# See docs/ACCURACY.md, section 6b.3.
newer["ariane62"] = (r, dict(name="VAL-Ariane-62",
                             description="Ariane 62 (2 x P120C + Vulcain 2.1 LLPM + Vinci ULPM), 7.2 t to a "
                                         "500 km SSO - the LARGE payload to a HIGH orbit the set "
                                         "lacked, unblocked by the R34 seed-tolerance fix"))

# ------------------------------------------------------------------ Ariane 64 (4 x P120C, the same core)
# The point of carrying BOTH variants: Ariane 6 flies ONE core across them, so the A62's LLPM is sized for
# the A64 mission rather than its own. A tool that sizes every stage minimally should therefore reproduce
# the A64 better than the A62, and the pair measures that directly - same core, same upper stage, same
# engines, same launch site, twice the boosters and roughly twice the payload.
A64 = ("Wikipedia 'Ariane 6' infobox, Ariane 64 variant: 860,000 kg lift-off; 21,650 kg to LEO, "
       "15,500 kg to SSO, 11,500 kg to GTO, 5,000 kg to GEO. Core and upper stage identical to the "
       "Ariane 62; four P120C boosters instead of two")
r64 = copy.deepcopy(r)
S(r64, "mission.payload_mass_kg", 15500.0, M_A6 + ", Sec. 2.4.2: 'A64 performance is 15,500 kg @500 km (i = 97.4 deg)'")
S(r64, "mission.payload_envelope_diameter_m", 4.5, "Assumed inside the 5.4 m fairing", "assumed")
r64["boosters"]["n_total"] = L(4, "-", "Number of strap-on boosters", A64 + ": four P120C", "reference")
r64["boosters"]["n_ground_lit"] = L(4, "-", "How many are lit on the pad",
                                    A64 + ": all four are ground-lit", "reference")
newer["ariane64"] = (r64, dict(name="VAL-Ariane-64",
                               description="Ariane 64 (4 x P120C + Vulcain 2.1 LLPM + Vinci ULPM), 15.5 t "
                                           "to a 500 km SSO - the same core as the A62, sized for THIS "
                                           "mission rather than that one"))

for k, (raw, meta) in newer.items():
    write(k, raw, meta)
print("v0.27 cases written:", sorted(newer))


# ------------------------------------------------------------------ SLS Block 1 (2 x 5-segment SRB + core)
# The third member of the hydrolox-core-plus-solid-boosters class that R34 unblocked, and the largest
# vehicle in the set by a factor of three.
#
# THE MISSION IS TLI, NOT THE 95 t LEO FIGURE, and that choice is forced by arithmetic rather than taste.
# The published elements sum to 2 x 731,885 + 1,085,410 + 32,066 = 2,581,246 kg against a published
# 2,610,000 kg lift-off mass, which leaves 28,754 kg for payload, adapters and fairing. That is the Orion
# TLI configuration (about 27 t), not a 95 t LEO payload. Pairing the 95 t figure with this lift-off mass
# would repeat the Zhuque-2 mistake of taking a payload from one mission and a mass from another, so the
# case is modelled the way the saturn5 case models Apollo: TLI as a highly eccentric CUSTOM orbit.
SLS = ("Wikipedia 'Space Launch System' infobox, Block 1: 2,610,000 kg lift-off; 95,000 kg to LEO and "
       "27,000 kg to TLI; core empty 97,940 kg, gross 1,085,410 kg, LH2 144,000 + LOX 840,000 kg, "
       "4 x RS-25; five-segment SRB gross 730,000 kg each; ICPS empty 3,490 kg, gross 32,066 kg")
BR = ("braeunig.us/space/specs/sls.htm (secondary compilation): SRB each 731,885 kg total / 631,495 kg "
      "PBAN propellant / 16,000 kN max / Isp 268 s vac / 126 s burn / 3.71 m diameter; core 4 x RS-25D/E, "
      "8.4 m, 64.6 m long, dry 85,275 kg, 979,452 kg useable propellant, 7,440 kN SL / 9,116 kN vac; "
      "ICPS 1 x RL10B-2, 5.0 m, 26,853 kg useable propellant, 110.1 kN vac. The core propellant agrees "
      "with the Wikipedia infobox's 984,000 kg to 0.5 %; the two disagree on core dry mass (85,275 vs "
      "97,940 kg), and the infobox figure is used because it is consistent with its own gross mass")
RL10B = ("config/engine_database.yaml 'RL10B-2', sourced to Wikipedia 'RL10': 110.1 kN vac, Isp 465.5 s, "
         "area ratio 280:1, dry mass 301 kg, deployed length 4.15 m, exit diameter 2.15 m, O/F 5.88")
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 27000.0, SLS + ": 27,000 kg to trans-lunar injection")
S(r, "mission.payload_envelope_diameter_m", 4.6,
  "ASSUMED. Orion's service module is 5.02 m across, but this tool requires the payload envelope plus a "
  "radial clearance to fit INSIDE a fairing, and the real Block 1 has no fairing at all - Orion is "
  "exposed. 4.6 m is Orion inside the 5.0 m stand-in fairing with the tool's clearance", "assumed")
S(r, "mission.payload_envelope_length_m", 11.0, "Assumed (Orion plus its stage adapter)", "assumed")
S(r, "mission.orbit.type", "CUSTOM",
  "Translunar injection modelled as a highly eccentric orbit, exactly as the saturn5 case does", "reference")
S(r, "mission.orbit.perigee_altitude_km", 185.0,
  "ASSUMED Artemis I-class injection altitude; the sources state no perigee for the TLI figure", "assumed")
S(r, "mission.orbit.apogee_altitude_km", 400000.0, "Assumed lunar-distance apogee for TLI", "assumed")
S(r, "mission.orbit.inclination_deg", 28.7,
  "Assumed: a due-east launch from Kennedy, whose latitude is 28.61 deg, so the inclination sits "
  "marginally above it - a direct ascent cannot reach an inclination below the launch latitude and "
  "this tool does not model a dog-leg. The sources state no inclination for the TLI figure", "assumed")
S(r, "mission.launch_site.site", "Kennedy Space Center LC-39A",
  "Model limitation: SLS flies from LC-39B, which is not in the launch-site library; LC-39A is 0.003 deg "
  "away in latitude and the rotation credit is identical to four figures", "assumed")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 5.0,
  "Model limitation: SLS Block 1 flies Orion with NO payload fairing - the spacecraft is exposed - but "
  "this tool requires one, so a fairing at the ICPS diameter stands in for the Orion stage adapter", "assumed")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.77, 0.23],
  "DERIVED starting split: the real ICPS's published masses - 26,853 kg of propellant on a 4,354 kg "
  "burnout stage carrying 27,000 kg - give 465.5 s x g0 x ln(58,207/31,354) = 2,827 m/s, which is about "
  "23 % of a TLI budget. The runner re-optimises from here", "assumed")
S(r, "constraints.max_vehicle_length_m", 160.0, "User (lenient; compared against the published 98.1 m)",
  "user")
# USER LOSSES, for the same reason the saturn5 case uses them. Edberg & Costa's loss regression is a function of
# ascent time, and an ICPS pushing this stack at 110 kN gives an ascent time of 43,000 s, far outside the
# population the regression was fitted to - the tool detects the divergence and refuses, correctly. The
# values below are ASSUMED from the Saturn V row of Edberg & Costa Table 3.4: same launch site, same propellant
# class, comparable size and a comparable ascent profile. They are NOT an SLS measurement, and because this
# case does not use book_penalty it cannot join the loss-model comparison in docs/ACCURACY.md section 6b.
S(r, "mission.losses.model", "user",
  "The Edberg & Costa regression is a function of ascent time and this vehicle's low-thrust upper stage puts that "
  "far outside its fitted range; the tool refuses rather than extrapolate", "user")
S(r, "mission.losses.gravity_mps", 1534.0,
  "ASSUMED equal to the Saturn V row of Edberg & Costa Table 3.4 (p.180). No published SLS loss breakdown was found; "
  "Saturn V is the closest analogue in Edberg & Costa - same site, same propellant class, comparable size", "assumed")
S(r, "mission.losses.drag_mps", 40.0, "ASSUMED equal to the Saturn V row of Edberg & Costa Table 3.4 (p.180)", "assumed")
S(r, "mission.losses.steering_mps", 243.0, "ASSUMED equal to the Saturn V row of Edberg & Costa Table 3.4 (p.180)",
  "assumed")
st = r["stages"]
for i in (0, 1):
    S(st[i], "engine.gimbal_method", "none", "Assumed included in engine mass", "assumed")
    for role, p_ in (("fuel", "LH2"), ("oxidizer", "LOX")):
        S(st[i], role, p_, SLS + ": both liquid stages are LH2/LOX", "reference")
    S(st[i], "tank.order_bottom_to_top", ["fuel", "oxidizer"] if i == 0 else ["oxidizer", "fuel"],
      M_SLS + ": the core stage is 'engine section, liquid hydrogen tank, intertank, liquid oxygen tank, forward skirt'"
      ". Was LOX aft, a simplification, until 2026-12-24" if i == 0 else
      "The ICPS is a modified Delta Cryogenic Second Stage (" + M_SLS + "): its LH2 tank above its LOX tank, as the "
      "Delta IV user's guide describes the DCSS", "reference")
    S(st[i], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference")
    S(st[i], "tank.dome_aspect_ratio", 1.41421356, "Edberg & Costa p.476", "reference")
S(st[0], "mixture_ratio_OF", round(843.7 / 143.8, 3),
  M_SLS + ", 'SLS Block 1 by the Numbers': the core holds 143.8 t of LH2 and 843.7 t of LOX, O/F 5.87. Was 6.0, the "
  "midpoint of the RS-25's published 5.85-6.10, until 2026-12-24", "reference")
S(st[1], "mixture_ratio_OF", 5.88, RL10B + ": O/F 5.88")
# the ICPS LOX tank holds only about 20 m3, and a 5.0 m tank's end caps alone take 45.7 m3
st[1]["tank"]["diameter_m"] = L(3.6, "m", "Tank diameter inside the 5.0 m stage",
    "ASSUMED: the ICPS's dense LOX load fills only about 20 m3, where a 5.0 m tank's end caps already take "
    "45.7 m3. The same hydrolox LOX-tank effect documented for the Ariane 6 cases", "assumed")
stage_common(st[0], "SLS core stage (4 x RS-25)", 8.4, 4, F_vac=9116000.0 / 4.0,
             isp_vac=452.3, isp_sl=369.1, mode="weighted",
             eps=(69.0, "Assumed (RS-25 nozzle area ratio 69:1)", "assumed"),
             pc=(20.64e6, "Assumed (RS-25 chamber pressure about 206 bar)", "assumed"),
             L=4.3, de=2.4, emb=0.4,
             src=BR + ". SEA-LEVEL Isp DERIVED, not published: the vacuum Isp of 452.3 s scaled by the "
                      "published thrust ratio 7,440/9,116 gives 369.1 s")
stage_common(st[1], "ICPS (RL10B-2)", 5.0, 1, F_vac=110100.0, isp_vac=465.5, mode="vacuum",
             eps=(280.0, RL10B + ": area ratio 280:1", "reference"),
             pc=(4.4e6, "Assumed; the source does not give the RL10B-2 chamber pressure", "assumed"),
             L=4.15, de=2.15, emb=0.3, src=RL10B)
S(st[1], "diameter_m", 5.0, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("Five-segment SRB", 2, 2, "solid", propellant="PBAN_AP_AL",
                               isp_vac=268.0, isp_sl=242.0,
                               m_prop=626700.0, tb=126.0, inert_method="user_mass", inert_kg=99300.0,
                               D=3.71, de=3.6, ln=4.0, gap=0.3, nose=2.0,
                               src=M_SLS + ", 'SLS Block 1 by the Numbers': each booster 726 t loaded, 99.3 t "
                                        "empty (so 626.7 t of propellant), 3.7 m, 16,014 kN vacuum, 126 s. Was 731,885 / "
                                        "631,495 / 100,390 kg from " + BR + " until 2026-12-24. Sea-level Isp 242 s ASSUMED - the "
                                        "sources give one Isp of 268 s without an altitude, the same gap as "
                                        "the H-IIA SRB-A and Ariane P120C cases")
newer["sls_block1"] = (r, dict(name="VAL-SLS-Block1",
                               description="NASA SLS Block 1 (2 x five-segment SRB + 4 x RS-25 core + "
                                           "ICPS), 27 t to TLI - the largest vehicle in the set"))

for k, (raw, meta) in newer.items():
    write(k, raw, meta)
print("with SLS:", sorted(newer))


# ------------------------------------------------------------------ H3-24L (4 x SRB-3 + hydrolox core)
# The third hydrolox-core-plus-solid-boosters vehicle, and the only one in the set with a MANUFACTURER
# source for its lift-off mass: Mitsubishi Heavy Industries publishes it directly.
#
# WHY THE BOOSTER INERT MASS IS DERIVED RATHER THAN MODELLED. Everything about the SRB-3 is published except
# its inert mass: 67.2 t of propellant, 2,158 kN, Isp 283.6 s, 105 s burn. Letting the tool's own
# kibbey_medium relation predict the inert gives 5,074 kg, where the SRB-A3 it descends from measures
# 10,500 kg on 66,000 kg of propellant (f = 0.159) - so the relation would be about half the real figure,
# which is itself a data point for docs/ACCURACY.md section 6. The published SRB-A3 ratio is used instead
# and the arithmetic is in the source string. This is the opposite choice from Long March 6A, which was
# rejected: there the booster propellant itself was unpublished, so there was nothing to scale.
H3 = ("Mitsubishi Heavy Industries launch-vehicle page (the MANUFACTURER): H3 height 63 m with the long "
      "fairing, gross mass 575 t for the H3-24L, first stage LE-9 x 2 or 3, second stage LE-5B-3 x 1, "
      "SRB-3 x 0/2/4, launch capacity GTO 6.5 t at dV = 1,500 m/s and SSO (500 km) 4 t")
H3W = ("Wikipedia 'H3 (rocket)': booster propellant 67.2 t each, first stage propellant 226 t, second "
       "stage propellant 24.6 t with 1 x LE-5B-3. Gunter's Space Page gives the principal diameter as "
       "5.2 m and H3-24 GTO performance as 6,500 kg, agreeing with MHI")
H3E = ("nasaspaceflight.com H3 debut-flight article: SRB-3 2,158 kN each, Isp 283.6 s, 105 s burn; LE-9 "
       "1,471 kN, Isp 426 s vacuum, dry mass 2.4 t; LE-5B-3 137 kN maximum, Isp 448 s")
r = copy.deepcopy(BASE)
S(r, "mission.payload_mass_kg", 6500.0, H3 + " - the H3-24L GTO figure")
S(r, "mission.payload_envelope_diameter_m", 4.4, "Assumed inside the 5.2 m long fairing", "assumed")
S(r, "mission.payload_envelope_length_m", 7.0, "Assumed", "assumed")
S(r, "mission.orbit.type", "GTO", H3 + ": the 6.5 t figure is a geostationary transfer orbit", "reference")
S(r, "mission.orbit.perigee_altitude_km", 250.0,
  "ASSUMED standard GTO perigee. NOTE the MHI figure is quoted at dV = 1,500 m/s, i.e. a RAISED-perigee "
  "GTO that leaves the satellite less to do, which is a higher-energy mission than the standard GTO this "
  "tool models - so the tool asks for less delta-v than the real vehicle delivers and will under-size", "assumed")
S(r, "mission.orbit.apogee_altitude_km", 35786.0, "Standard GTO apogee", "reference")
S(r, "mission.orbit.inclination_deg", 30.5,
  "Assumed: a due-east launch from Tanegashima, whose latitude is 30.39 deg", "assumed")
S(r, "mission.launch_site.site", "Tanegashima Space Center", H3 + ": H3 flies from Tanegashima")
S(r, "mission.launch_site.latitude_deg", None, "Filled from the launch site library", "reference")
S(r, "fairing.diameter_m", 5.2, H3W + ": principal diameter 5.2 m")
S(r, "fairing.nose_length_over_D", 1.2, "Assumed", "assumed")
S(r, "vehicle.dv_fractions", [0.62, 0.38],
  "Assumed starting split, in the same proportion the Ariane 5 ECA case uses for a hydrolox core with "
  "solid boosters and a small cryogenic upper stage (the runner re-optimises)", "assumed")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient; compared against the published 63 m)",
  "user")
st = r["stages"]
for i in (0, 1):
    S(st[i], "engine.gimbal_method", "none", "Assumed included in engine mass", "assumed")
    for role, p_ in (("fuel", "LH2"), ("oxidizer", "LOX")):
        S(st[i], role, p_, H3 + ": both stages are LH2/LOX", "reference")
    S(st[i], "tank.order_bottom_to_top", ["oxidizer", "fuel"], "Assumed LOX aft, LH2 forward", "assumed")
    S(st[i], "tank.mass_method_fuel", "akin_propellant_mass", "Edberg & Costa Table 8.6 LH2", "reference")
    S(st[i], "tank.insulated_fuel", True, "Edberg & Costa Table 8.6 LH2 insulation", "reference")
    S(st[i], "tank.dome_aspect_ratio", 1.41421356, "Edberg & Costa p.476", "reference")
    S(st[i], "mixture_ratio_OF", 5.9, "ASSUMED LH2/LOX O/F; not published for either engine", "assumed")
# the LE-5B-3 stage's LOX load fills about 18 m3 against a 5.2 m tank's 51 m3 of end caps
st[1]["tank"]["diameter_m"] = L(3.4, "m", "Tank diameter inside the 5.2 m stage",
    "ASSUMED: the same hydrolox LOX-tank effect documented for the Ariane 6 and SLS cases - 24.6 t of "
    "propellant is about 18 m3 of LOX, where a 5.2 m tank's end caps alone take 51 m3", "assumed")
S(st[0], "engine.mass_method", "user", H3E + ": LE-9 dry mass 2.4 t", "reference")
S(st[0], "engine.mass_user_per_engine_kg", 2400.0, H3E + ": LE-9 dry mass 2.4 t")
S(st[1], "engine.mass_method", "mer", "Edberg & Costa Table 8.9: no LE-5B-3 dry mass found", "assumed")
stage_common(st[0], "H3 first stage (2 x LE-9)", 5.2, 2, F_vac=1471000.0, isp_vac=426.0, isp_sl=350.0,
             mode="weighted", eps=(37.0, "Assumed (LE-9 nozzle area ratio)", "assumed"),
             pc=(10.0e6, "Assumed (LE-9 chamber pressure about 100 bar)", "assumed"),
             L=3.8, de=2.4, emb=0.4,
             src=H3E + ". SEA-LEVEL Isp 350 s ASSUMED: no sea-level figure was found for the LE-9, and an "
                       "expander-bleed engine with this area ratio loses roughly 75 s at sea level")
S(st[0], "diameter_m", 5.2, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
stage_common(st[1], "H3 second stage (LE-5B-3)", 5.2, 1, F_vac=137000.0, isp_vac=448.0, mode="vacuum",
             eps=(110.0, "Assumed (LE-5B-3)", "assumed"),
             pc=(3.6e6, "Assumed", "assumed"), L=2.8, de=1.6, emb=0.3, src=H3E)
S(st[1], "diameter_m", 5.2, NO_D, "assumed")   # stage_common cites the engine source for it (review round 43, P1)
S(st[0]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
S(st[1]["engine"], "thrust_to_weight_ignition", None, "fixed thrust mode", "user")
r["boosters"] = boosters_block("SRB-3", 4, 4, "solid", propellant="HTPB_AP_AL20",
                               isp_vac=283.6, isp_sl=255.0,
                               m_prop=67200.0, tb=105.0, inert_method="user_mass", inert_kg=10691.0,
                               D=2.5, de=2.2, ln=2.0, gap=0.25, nose=1.5,
                               src=H3W + ". " + H3E + ". INERT MASS DERIVED, not published: the SRB-A3 this "
                                   "motor descends from measures 76,500 kg gross on 66,000 kg of propellant "
                                   "(Wikipedia 'H-IIB'), an inert fraction of 0.159, and 67,200 x 0.159 = "
                                   "10,691 kg. The tool's own kibbey_medium relation would predict 5,074 kg "
                                   "here, about half that, which is recorded in docs/ACCURACY.md rather "
                                   "than used. Diameter 2.5 m ASSUMED equal to the SRB-A. Sea-level Isp "
                                   "255 s ASSUMED; the sources give one Isp of 283.6 s without an altitude")
newer["h3_24l"] = (r, dict(name="VAL-H3-24L",
                           description="JAXA/MHI H3-24L (4 x SRB-3 + 2 x LE-9 core + LE-5B-3), 6.5 t to "
                                       "GTO - the only case with a manufacturer-published lift-off mass"))

for k, (raw, meta) in newer.items():
    write(k, raw, meta)
print("v0.27 cases:", sorted(newer))
