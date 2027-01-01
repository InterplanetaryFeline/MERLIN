"""Work out each check case's delta-v split from its published masses, and say where the case file's split differs.

    python tools/derive_splits.py            # about a minute

Eleven validation cases carry a split "DERIVED from the published stage masses" (tools/make_validation_cases.py). It
was worked out once and typed in, so when a published mass or the payload changed later, the split did not follow
(found 2027-01-01 on H-IIA: typed 0.570 / 0.430, 0.644 / 0.356 from today's masses). This works it out again the way
the generator's notes describe: the vehicle tools/validate_ascent.py builds from the published masses, the ideal
delta-v of each of its burns (core and strap-ons together while both burn, with their combined thrust and flow, which
is Edberg & Costa's Eq. 5:66 mass-averaged Isp; stage 1 weighted one third at sea level, Eq. 4:18), summed per stage.
tests/test_derived_splits.py fails when a case's split is off by more than 0.005.
"""
from __future__ import annotations
import math
import os
import re
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import validate_ascent as va                                         # noqa: E402
from launch_vehicle.config_io import _Loader                         # noqa: E402

G0, P0 = 9.80665, 101325.0
TOLERANCE = 0.005


def derived_split(key, ref=None, cap=None):
    """(fractions, per-stage ideal delta-v, total) of case `key` from its published masses."""
    if ref is None:
        REF, CAP = va.reference_tables()
        ref, cap = REF[key], CAP
    c = (cap or {}).get(key) or {}
    n = len(c.get("stages") or []) or len(ref.get("prop") or {})
    if c.get("stages") and any(k not in (ref.get("prop") or {}) or k not in (ref.get("dry") or {}) for k in range(1, n + 1)):
        # the reference table gives some stages only in the capability table (propellant, inert, Isp)
        ref = dict(ref, prop={k + 1: (p, "CAP") for k, (p, _i, _s) in enumerate(c["stages"])},
                   dry={k + 1: (i, "CAP") for k, (_p, i, _s) in enumerate(c["stages"])})
    veh, res = va.published_vehicle(key, ref, c.get("extra", 0.0) or 0.0)
    jett = res.spec.fairing.jettison_stage
    m, per = veh.m0_kg, {}
    for b in veh.burns:
        mm = re.match(r"stage (\d+)", b.name)
        if not mm:
            continue
        k = int(mm.group(1))
        if k == jett and k not in per:
            m -= veh.fairing_kg                                # the fairing leaves as that stage starts
        mp = b.mdot_kgs * b.duration_s
        vac = b.thrust_vac_N / (b.mdot_kgs * G0)
        sl = (b.thrust_vac_N - b.exit_area_m2 * P0) / (b.mdot_kgs * G0)
        isp = (sl + 2 * vac) / 3 if k == 1 else vac
        per[k] = per.get(k, 0.0) + G0 * isp * math.log(m / (m - mp))
        m -= mp + b.jettison_kg
    dvs = [per[k] for k in sorted(per)]
    tot = sum(dvs)
    return [x / tot for x in dvs], dvs, tot


def derived_cases():
    """{case: the split its file carries} for every validation case whose split says it is derived."""
    out = {}
    for fn in sorted(os.listdir(os.path.join(ROOT, "validation"))):
        if not fn.endswith(".yaml"):
            continue
        with open(os.path.join(ROOT, "validation", fn), encoding="utf-8") as f:
            d = yaml.load(f, Loader=_Loader)
        fr = ((d.get("vehicle") or {}).get("dv_fractions") or {})
        if isinstance(fr, dict) and str(fr.get("s", "")).startswith("DERIVED"):
            out[fn[:-5]] = list(fr["v"])
    return out


def main() -> int:
    REF, CAP = va.reference_tables()
    bad = 0
    print(f"{'case':14s} {'in the file':28s} {'from the published masses':28s} total")
    for key, have in derived_cases().items():
        missing = [k for k in range(1, len(have) + 1) if k not in (REF[key].get("dry") or {}) and key not in CAP]
        if missing:
            print(f"{key:14s} {' / '.join(f'{x:.3f}' for x in have):28s} cannot be worked out: no published mass for stage "
                  + ", ".join(map(str, missing)))
            continue
        fr, _dvs, tot = derived_split(key, REF[key], CAP)
        off = max(abs(a - b) for a, b in zip(have, fr)) if len(have) == len(fr) else 1.0
        bad += off > TOLERANCE
        print(f"{key:14s} {' / '.join(f'{x:.3f}' for x in have):28s} {' / '.join(f'{x:.3f}' for x in fr):28s} "
              f"{tot:,.0f} m/s" + ("   <- differs" if off > TOLERANCE else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
