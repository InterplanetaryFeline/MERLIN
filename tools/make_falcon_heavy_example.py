"""Write examples/falcon_heavy.yaml: SpaceX Falcon Heavy, fully expendable, as an example of liquid strap-ons.

    python tools/make_falcon_heavy_example.py

Built from validation/falcon9.yaml (its core and upper stage are Falcon 9's) with the boosters block laid out as
validation/delta4_heavy.yaml's. Every input is from a source or marked assumed; none was moved to make a result
agree. An example, not a check case: it is not scored by tools/run_validation.py.
"""
import copy
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from launch_vehicle.config_io import _Loader                                     # noqa: E402

FH = "SpaceX Falcon Heavy page (spacex.com/vehicles/falcon-heavy)"
F9 = ("wevolver Falcon 9 Block 5: stage 1 propellant 395,700 kg, empty 25,600 kg, vacuum thrust 8,227 kN (9 Merlin 1D); "
      "orbitcodex: Isp 285 s sea level, 313 s vacuum; NASA: diameter 3.7 m (the figures of validation/falcon9.yaml)")


def S(d, path, v, s, t="reference", u=None, desc=None):
    keys, cur = path.split("."), d
    for k in keys[:-1]:
        cur = cur[int(k)] if isinstance(cur, list) else cur.setdefault(k, {})
    old = cur.get(keys[-1]) or {}
    cur[keys[-1]] = dict(v=v, u=old.get("u", u or "-"), d=old.get("d", desc or keys[-1]), s=s, t=t)


def load(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return copy.deepcopy(yaml.load(f, Loader=_Loader))


r = load("validation/falcon9.yaml")
r["boosters"] = load("validation/delta4_heavy.yaml")["boosters"]      # the layout of a liquid boosters block
b = "boosters"
S(r, "mission.payload_mass_kg", 63800.0, FH + ": 63,800 kg to LEO, fully expendable; NASASpaceflight (2018-02) gives it "
                                         "at 28.5 deg")
S(r, "vehicle.optimise_dv_split", True, "On: the split of validation/falcon9.yaml is Falcon 9's, not Falcon Heavy's",
  "assumed")
S(r["stages"][0], "engine.thrust_to_weight_ignition", None, "Fixed thrust: the core is a Falcon 9 first stage, whose "
  "lift-off T/W of 1.413 in validation/falcon9.yaml is Falcon 9's own and would ask a far stronger core of this heavier vehicle",
  "user")
S(r["stages"][0], "engine.thrust_vac_per_engine_N", round(8227000.0 / 9), F9 + ": 8,227 kN over 9 engines", u="N")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient: Falcon Heavy is 70 m)", "user")
S(r, b + ".name", "Falcon 9 first stage (side booster)", FH + ": the side boosters are Falcon 9 first stages")
S(r, b + ".type", "liquid", FH)
S(r, b + ".n_total", 2, FH + ": two side boosters")
S(r, b + ".n_ground_lit", 2, FH + ": all 27 engines light on the pad")
S(r, b + ".fuel", "RP-1", F9)
S(r, b + ".oxidizer", "LOX", F9)
S(r, b + ".mixture_ratio_OF", 2.4, "Assumed LOX/RP-1 O/F, as validation/falcon9.yaml's stages (not in the sources)", "assumed")
S(r, b + ".isp_vac_s", 313.0, F9)
S(r, b + ".isp_sl_s", 285.0, F9)
S(r, b + ".propellant_mass_each_kg", 395700.0, F9)
S(r, b + ".thrust_mode", "thrust", "The published vacuum thrust is given; the burn time follows from it", "user",
  desc="What sets the boosters' thrust: burn_time | thrust")
S(r, b + ".thrust_vac_each_N", 8227000.0, F9, u="N", desc="Vacuum thrust of one booster")
S(r, b + ".burn_time_s", round(395700.0 * 9.80665 * 313.0 / 8227000.0, 1),
  "DERIVED from the vacuum thrust: 395,700 kg x g0 x 313 s / 8,227 kN (not read while thrust_mode is thrust)", "reference")
S(r, b + ".inert_mass_method", "user_mass", "The published empty mass of a Falcon 9 first stage", "reference")
S(r, b + ".inert_mass_each_kg", 25600.0, F9 + ". A side booster also carries a nose cone and attach fittings, which "
                                         "this figure does not include", "reference")
S(r, b + ".diameter_m", 3.7, F9)
S(r, b + ".dome_aspect_ratio", 1.41421356, "As the core stage's tanks (validation/falcon9.yaml): Edberg & Costa p.476")
S(r, b + ".casing_volume_factor", 1.03, "Assumed: 3 % ullage, as the core stage's tanks (validation/falcon9.yaml)", "assumed")
S(r, b + ".wall_thickness_assumed_m", 0.004, "As the core stage's tanks (validation/falcon9.yaml)", "assumed")
S(r, b + ".n_engines", 9, FH + ": each side booster has nine Merlin 1D engines, as the core", u="-",
  desc="Engines on one booster")
S(r, b + ".exit_diameter_m", 0.92, "Merlin 1D nozzle exit, as validation/falcon9.yaml's stage 1 (one engine)", "assumed")
S(r, b + ".nozzle_length_m", 1.45, "Assumed: half of the 2.9 m Merlin 1D protrudes, as validation/falcon9.yaml's stage 1 "
                                   "(embedded fraction 0.5)", "assumed")
S(r, b + ".nose_length_over_D", 1.0, "Assumed (the side boosters' nose cones)", "assumed")
S(r, b + ".radial_gap_m", 0.3, "Assumed", "assumed")
S(r, b + ".base_z_offset_m", 0.0, "Assumed: the three cores' engines in one plane", "assumed")
S(r, b + ".attach_hardware_mass_each_kg", 0.0, "Assumed (not published)", "assumed")
S(r, b + ".inert_mass_margin_fraction", 0.0, "0: the published empty mass is flight hardware", "assumed")
S(r, b + ".residual_fraction", 0.0, "Assumed, as validation/delta4_heavy.yaml", "assumed")
for k in ("core_throttle_fraction", "core_throttle_after_s"):
    r[b].pop(k, None)
r["meta"] = dict(name="Falcon Heavy (expendable)",
                 description="SpaceX Falcon Heavy, fully expendable (LOX/RP-1): a Falcon 9 core and upper stage with two "
                             "Falcon 9 first stages as liquid strap-ons, 63.8 t to LEO")
with open(os.path.join(ROOT, "examples", "falcon_heavy.yaml"), "w", encoding="utf-8", newline="\n") as f:
    f.write("# AUTO-GENERATED by tools/make_falcon_heavy_example.py. Sources are in each leaf's 's' field.\n")
    yaml.safe_dump(r, f, sort_keys=False, width=220)
print("wrote examples/falcon_heavy.yaml")
