"""How far to trust a result (trust.py): the record of measured errors, and what the Summary makes of it."""
import json
import os
from unittest import mock

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import trust
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")


def _sized(path, **ov):
    return size_vehicle(load_design(os.path.join(ROOT, path), ASSUMP, {"vehicle.optimise_dv_split": False, **ov}), keep_history=False)


def test_the_record_covers_every_validation_case():
    rec = json.load(open(os.path.join(ROOT, "config", "accuracy_record.json"), encoding="utf-8"))
    src = open(os.path.join(ROOT, "tools", "run_validation.py"), encoding="utf-8").read()
    assert len(rec["vehicles"]) == 24
    for k, v in rec["vehicles"].items():
        assert f'"{k}": dict(title=' in src
        assert v["kind"]["kind"] in trust.KINDS and v["glom_t"] > 1 and v["length_m"] > 5
        for m in ("formula", "simulated"):
            assert "failed" in v[m] or {"glom", "length", "reaches"} <= set(v[m])
    assert sum("glom" in v["formula"] for v in rec["vehicles"].values()) >= 20


def test_assessment_reads_the_errors_back():
    r = _sized("validation/falcon9.yaml")
    t = trust.assess(r, "falcon9")
    rec = trust.record()["vehicles"]
    same = {k: v for k, v in rec.items() if v["kind"]["kind"] == "liquid" and k != "falcon9" and "glom" in v["formula"]}
    assert t["alike"] and len(t["vehicles"]) == len(same)
    assert not any("Falcon 9" in v["title"] for v in t["vehicles"]), "a vehicle is not evidence about itself"
    assert all(v["glom_t"] > 1 and v["length_m"] > 5 for v in t["vehicles"]), "the real figures stand beside the errors"
    g = t["rows"][0]
    errs = sorted(v["formula"]["glom"] for v in same.values())
    assert g["label"] == "Lift-off mass" and (g["low"], g["high"]) == (errs[0], errs[-1])
    assert g["real_low"] == pytest.approx(g["value"] / (1 + errs[-1])) and g["real_low"] < g["real_high"]
    assert t["within"] == sum(abs(e) <= 0.10 for e in errs)
    assert t["outside"] == []


def test_the_loss_model_and_the_kind_choose_the_vehicles():
    solid = trust.assess(_sized("validation/minotaur1.yaml"), "minotaur1")
    assert solid["kind"] == trust.KINDS["solid"]
    sim = trust.assess(_sized("validation/falcon9.yaml", **{"mission.losses.model": "simulated"}), "falcon9")
    assert sim["model"] == "simulated"


def test_a_design_outside_the_record_is_told_so():
    small = _sized("validation/electron.yaml")
    small.glom_kg = 5000.0
    assert any("lighter than every vehicle" in o for o in trust.assess(small)["outside"])
    land = _sized("validation/falcon9.yaml", **{"stages[0].recovery.mode": "ship", "stages[0].recovery.propellant_method": "fraction"})
    assert any("lands" in o for o in trust.assess(land)["outside"])


def test_no_record_no_claim():
    r = _sized("validation/falcon9.yaml")
    with mock.patch.object(trust, "record", lambda: None):
        assert trust.assess(r) is None
