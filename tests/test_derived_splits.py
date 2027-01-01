"""A check case's split "DERIVED from the published stage masses" is what those masses give today (owner, 2027-01-01: fix
the stale inputs). The splits were worked out once and typed into tools/make_validation_cases.py, so a later change to a
published mass or a payload left them behind without anyone noticing: H-IIA's was 0.669 / 0.331 where its masses give
0.644 / 0.356. tools/derive_splits.py works them out again; when this fails, run it and put its split in the generator.
"""
import os
import sys
from helpers import *                                        # noqa: F401,F403

sys.path.insert(0, os.path.join(ROOT, "tools"))
import derive_splits as ds                                   # noqa: E402
import validate_ascent as va                                 # noqa: E402

#: derived some other way, and saying so in the case's own source text
OTHER = {"sls_block1": "a starting split from the ICPS's own published masses; the core stage alone is in the reference "
                       "table, and the runner re-optimises from it"}


def test_every_derived_split_is_what_the_published_masses_give():
    REF, CAP = va.reference_tables()
    off = []
    cases = ds.derived_cases()
    assert len(cases) >= 11, sorted(cases)
    for key, have in cases.items():
        if key in OTHER:
            continue
        fr, _dvs, _tot = ds.derived_split(key, REF[key], CAP)
        if len(fr) != len(have) or max(abs(a - b) for a, b in zip(have, fr)) > ds.TOLERANCE:
            off.append(f"{key}: the file has {have}, the published masses give {[round(x, 3) for x in fr]}")
    assert not off, "run tools/derive_splits.py and update tools/make_validation_cases.py:\n  " + "\n  ".join(off)


def test_the_exceptions_say_how_they_were_derived():
    import yaml
    from launch_vehicle.config_io import _Loader
    for key in OTHER:
        with open(os.path.join(ROOT, "validation", key + ".yaml"), encoding="utf-8") as f:
            src = yaml.load(f, Loader=_Loader)["vehicle"]["dv_fractions"]
        assert "starting split" in src["s"] and src["t"] == "assumed", key
