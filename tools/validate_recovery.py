"""Check the landing model and the sizing of a recovered first stage against published cases.

    python tools/validate_recovery.py          # writes docs/RECOVERY_VALIDATION_DATA.md, about two minutes

1. The flight down on its own, from a given start: the descent propellant of Goldyn et al. (2025), Table 5.
2. Whole vehicles, sized with their first stage landing: Falcon 9 and RETALT1 (examples/, tools/make_recovery_examples.py).
3. Strap-on boosters that land: Falcon Heavy as it flew Jupiter 3 (examples/falcon_heavy_boosters_land.yaml), its booster
   flight down set beside SpaceX's timeline for another Falcon Heavy flight that flew its boosters back.
Nothing is fitted to these cases.
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from launch_vehicle import descent                                               # noqa: E402
from launch_vehicle.config_io import load_design                                 # noqa: E402
from launch_vehicle.convergence import size_vehicle                              # noqa: E402

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
EARTH = dict(mu=3.986004e14, radius=6378137.0)
#: Goldyn et al., Table 5, p.11: {highest dynamic pressure [kPa]: descent propellant [t]}
TABLE5 = {"Falcon 9": {60: 27.16, 80: 25.61, 100: 24.45, 120: 24.01}, "RETALT1": {60: 35.88, 80: 32.83, 100: 29.81, 120: 27.68}}


def falcon_descent(q_kPa):
    """Their Fig. 9: 110 km, 1,960 m/s, level. 58.4 t there: the published thrust of three engines over the 4.8 g they plot."""
    return descent.fly(dict(h=110e3, v=1960.0, gamma_rad=0.0, x=0.0), None, start_mass_kg=58.4e3, mode="ship", q_limit_Pa=q_kPa * 1e3,
                       n_engines=9, thrust_vac_each_N=914e3, isp_vac_s=311, exit_area_each_m2=0.66, throttle_min=0.4,
                       diameter_m=3.66, record=False, **EARTH)


def retalt_descent(q_kPa):
    """Their Fig. E3: dropped at 94 km, 2,450 m/s, 25 deg. 66.3 t landed: 59.3 t dry and the 7 t reserve (De Zaiacomo et al.)."""
    return descent.fly(dict(h=94e3, v=2450.0, gamma_rad=math.radians(25.0), x=0.0), 66.3e3, mode="ship", q_limit_Pa=q_kPa * 1e3,
                       n_engines=9, thrust_vac_each_N=1.30e6, isp_vac_s=407, exit_area_each_m2=1.3, throttle_min=1.0,
                       diameter_m=6.0, record=False, **EARTH)


def sized(path, over=None):
    return size_vehicle(load_design(os.path.join(ROOT, path), ASSUMP, over), keep_history=False)


def payload_at(path, glom_kg, start_kg, over=None):
    """(payload of the same design scaled to this lift-off mass, its sizing)."""
    key = "mission.payload_mass_kg"
    p, r = start_kg, None
    for _ in range(8):
        r = sized(path, {**(over or {}), key: p})
        if abs(r.glom_kg / glom_kg - 1) < 1e-3:
            break
        p *= (glom_kg / r.glom_kg) ** 1.1
    return p, r


def main():
    L = ["# Recovery: the measurements", "", "Written by `tools/validate_recovery.py`; `docs/RECOVERY.md` discusses them.", "",
         "## The flight down on its own", "", "| Stage | Dynamic pressure limit [kPa] | Goldyn et al. Table 5 [t] | MERLIN [t] | Difference |", "|---|---|---|---|---|"]
    for name, fly in (("Falcon 9", falcon_descent), ("RETALT1", retalt_descent)):
        for q, ref in TABLE5[name].items():
            m = fly(q)["total_kg"] / 1e3
            L.append(f"| {name} | {q} | {ref:.1f} | {m:.1f} | {100 * (m / ref - 1):+.0f} % |")
    L += ["", "## Whole vehicles", "", "| | Published | MERLIN | Difference |", "|---|---|---|---|"]

    def row(what, ref, now, unit="t", nd=1):
        L.append(f"| {what} | {ref:,.{nd}f} {unit} | {now:,.{nd}f} {unit} | {100 * (now / ref - 1):+.0f} % |")
    f9 = sized("examples/falcon9_recovered.yaml")
    q = f9.recovery
    row("Falcon 9 landing on a ship, 18.5 t: lift-off mass", 549.1, f9.glom_kg / 1e3)
    row("its first stage, dry", 25.6, f9.stages[0].m_dry_kg / 1e3)
    L.append(f"| its descent propellant | - | {q['descent_propellant_kg'] / 1e3:.1f} t ({100 * q['share_of_ascent']:.1f} %) | |")
    L.append(f"| its first stage is dropped at | - | {q['separation']['v']:,.0f} m/s, {q['separation']['h'] / 1e3:.0f} km | |")
    p, _ = payload_at("examples/falcon9_recovered.yaml", 549054.0, 18500.0)
    row("Falcon 9 landing on a ship at 549 t: payload", 18.5, p / 1e3)
    exp = {"mission.losses.model": "simulated", "vehicle.optimise_dv_split": False, "vehicle.dv_fractions": [0.471, 0.529]}
    e, _ = payload_at("validation/falcon9.yaml", 549054.0, 22800.0, exp)
    row("Falcon 9 expendable at 549 t: payload", 22.8, e / 1e3)
    b, rb = payload_at("examples/falcon9_recovered.yaml", 549054.0, 14000.0, {"stages[0].recovery.mode": "rtls", "vehicle.dv_fractions": [0.29, 0.71]})
    L.append(f"| Falcon 9 back to the launch site at 549 t: payload | - | {b / 1e3:.1f} t | |")
    L.append(f"| payload lost, ship / launch site | {100 * (1 - 18.5 / 22.8):.0f} % / - | {100 * (1 - p / e):.0f} % / {100 * (1 - b / e):.0f} % | |")
    rt = sized("examples/retalt1.yaml")
    q = rt.recovery
    row("RETALT1, 14.05 t to GTO: lift-off mass", 926.0, rt.glom_kg / 1e3)
    row("its first stage, dry", 59.3, rt.stages[0].m_dry_kg / 1e3)
    row("its first stage, ascent propellant", 571.5, rt.stages[0].m_prop_mission_kg / 1e3)
    row("its second stage, dry", 16.7, rt.stages[1].m_dry_kg / 1e3)
    row("its descent propellant with reserve", 57.0, q["descent_propellant_kg"] / 1e3)
    row("its landing burn (published 9 to 11 t)", 10.0, q["flight"]["landing_kg"] / 1e3)
    row("its length", 103.0, rt.geometry.total_length, "m")
    # strap-ons that land: the times SpaceX publishes for the Roman launch (another orbit, the same vehicle and landing)
    j3 = sized("examples/falcon_heavy_boosters_land.yaml")
    q = j3.booster_recovery
    f, s = q["flight"], q["separation"]
    L += ["", "## Strap-on boosters that land", "",
          "Falcon Heavy as it flew Jupiter 3 (9.2 t, Falcon 9's stages frozen), side boosters back to the launch site. SpaceX's "
          "times are its timeline for the Roman launch (spacex.com/launches/roman), a flight to another orbit.", "",
          "| | SpaceX (Roman) | MERLIN (Jupiter 3) |", "|---|---|---|"]
    L.append(f"| side boosters cut off | 144 s | {s['t']:.0f} s |")
    L.append(f"| boostback burn | 65 s (2:43 to 3:48) | {f['boostback_s']:.0f} s |")
    L.append(f"| entry burn | 10 s (6:19 to 6:29) | {f['entry_s']:.0f} s |")
    L.append(f"| boosters land | 460 s (7:40) | {f['t_s']:.0f} s |")
    L.append(f"| dropped at | - | {s['v']:,.0f} m/s, {s['h'] / 1e3:.0f} km |")
    L.append(f"| descent propellant per booster, with the reserve | - | {q['descent_propellant_each_kg'] / 1e3:.1f} t "
             f"({100 * q['share_of_ascent']:.1f} % of what it burns going up) |")
    L.append(f"| lift-off mass | - | {j3.glom_kg / 1e3:,.1f} t |")
    L.append(f"| delta-v spare over a standard GTO | about 800 m/s (the flight's GTO-1000) | {j3.dv_achieved_mps - j3.dv_required_mps:,.0f} m/s |")
    # the same hardware thrown away, asked for SpaceX's published 63.8 t to LEO (examples/falcon_heavy.yaml)
    fh = sized("examples/falcon_heavy.yaml")
    verdict = next(i for i in fh.issues if i.code == "ALLFROZEN")
    cap = next((o["value"] for o in (verdict.options or []) if o.get("path") == "mission.payload_mass_kg"), fh.payload_mass_kg)
    L += ["", "## Falcon Heavy thrown away", "",
          "The same hardware, every core thrown away, asked for SpaceX's 63.8 t to LEO (spacex.com/vehicles/falcon-heavy), at "
          "the example's 200 km and 28.5 deg.", "",
          "| | SpaceX | MERLIN | Difference |", "|---|---|---|---|"]
    row("payload to LEO", 63.8, cap / 1e3)
    L.append(f"| delta-v with 63.8 t on top, against what the orbit needs | - | {fh.dv_achieved_mps:,.0f} of {fh.dv_required_mps:,.0f} m/s "
             f"({fh.dv_achieved_mps - fh.dv_required_mps:+,.0f} m/s) | |")
    L.append(f"| lift-off mass | - | {fh.glom_kg / 1e3:,.1f} t | |")
    text = "\n".join(L) + "\n"
    with open(os.path.join(ROOT, "docs", "RECOVERY_VALIDATION_DATA.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(text)


if __name__ == "__main__":
    import data_stamp                      # which code made the file (tests/test_data_stamps.py)
    _stamp = data_stamp.begin("docs/RECOVERY_VALIDATION_DATA.md")
    rc = main()
    data_stamp.finish(_stamp, ok=rc in (None, 0), why='the tool did not finish')
