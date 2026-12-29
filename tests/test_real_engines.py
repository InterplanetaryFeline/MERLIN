"""The validation cases fly their real engines where the engine database has them (owner, 2026-12-29: "utilize real
engines whenever possible"), and the RS-25 is called RS-25 (it was "SSME 109%").

The generator (tools/make_validation_cases.py, REAL_ENGINES and REAL_MOTORS) is the source of truth; these tests read
what it wrote, without running it.
"""
import os

import yaml

from launch_vehicle import engine_db, webgui
from launch_vehicle.config_io import load_design

ROOT = webgui.ROOT
ENGINES = {
    "ariane5_eca": ("Vulcain 2", "HM7B"), "atlas5_551": ("RD-180",), "delta2_7920": ("RS-27A",),
    "delta4_heavy": ("RS-68A", "RL10B-2"), "electron": ("Rutherford",), "falcon9": ("Merlin 1D", "Merlin 1D Vacuum"),
    "h2a_202": ("LE-7A", "LE-5B"), "soyuz2_1b": ("RD-108A", "RD-0124"), "saturn5": ("F-1", "J-2", "J-2"),
    "sls_block1": ("RS-25", "RL10B-2"),
}
MOTORS = {"vega": ("P80FW", "Zefiro 23"), "pegasus_xl": ("Orion 50S XL",)}


def _case(name):
    with open(os.path.join(ROOT, "validation", name + ".yaml"), encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def test_each_case_names_the_engine_it_flies():
    for case, engines in ENGINES.items():
        d = _case(case)
        for i, eng in enumerate(engines):
            e = d["stages"][i]["engine"]
            assert e["from_database"]["v"] == eng, (case, i)
            assert e["name"]["v"] == eng, (case, i)
            engine_db.find(eng)                   # the row exists


def test_each_solid_stage_in_the_database_names_its_motor():
    for case, motors in MOTORS.items():
        d = _case(case)
        for i, mot in enumerate(motors):
            m = d["stages"][i]["motor"]
            assert m["from_database"]["v"] == mot, (case, i)
            assert m["casing_mass_method"]["v"] == "mass_fraction", (case, i)


def test_a_published_engine_mass_replaces_the_mass_estimate():
    spec = load_design(os.path.join(ROOT, "validation", "sls_block1.yaml"), webgui.DEFAULT_ASSUMPTIONS)
    core = spec.stages[0].engine
    assert core.db_entry == "RS-25" and core.mass_method == "user"
    assert abs(core.mass_user_kg - 3526.0) < 1e-6
    # the case's own sourced performance wins over the row's
    assert abs(core.isp_vac_s - 452.3) < 1e-9


def test_a_case_mass_from_its_own_source_is_kept():
    spec = load_design(os.path.join(ROOT, "validation", "falcon9.yaml"), webgui.DEFAULT_ASSUMPTIONS)
    assert spec.stages[1].engine.db_entry == "Merlin 1D Vacuum"
    assert abs(spec.stages[1].engine.mass_user_kg - 490.0) < 1e-6     # the row has no mass


def test_the_rs25_is_called_rs25_and_the_old_name_still_loads():
    assert engine_db.find("RS-25")["name"] == "RS-25"
    assert engine_db.find("SSME 109%")["name"] == "RS-25"
    assert not any(e["name"] == "SSME 109%" for e in engine_db.entries())


ESTIMATES = os.path.join(ROOT, "validation", "estimates")


def test_the_estimates_set_keeps_merlins_own_mass_estimates():
    # one set flies the real engines, the other tests MERLIN's engine-mass and casing estimates (owner, 2026-12-29)
    names = sorted(f[:-5] for f in os.listdir(ESTIMATES) if f.endswith(".yaml"))
    assert names == ["ariane5_eca", "atlas5_551", "delta4_heavy", "electron", "h2a_202", "pegasus_xl", "saturn5",
                     "sls_block1", "soyuz2_1b", "vega"], names
    for n in names:
        with open(os.path.join(ESTIMATES, n + ".yaml"), encoding="utf-8") as fh:
            est = yaml.safe_load(fh)
        assert "MERLIN engine and motor estimates" in est["meta"]["name"]
        for i, eng in enumerate(ENGINES.get(n, ())):
            assert est["stages"][i]["engine"].get("from_database", {}).get("v") is None, (n, i)
        for i, mot in enumerate(MOTORS.get(n, ())):
            assert est["stages"][i]["motor"]["casing_mass_method"]["v"] != "mass_fraction", (n, i)
    spec = load_design(os.path.join(ESTIMATES, "sls_block1.yaml"), webgui.DEFAULT_ASSUMPTIONS)
    assert spec.stages[0].engine.mass_method == "mer" and spec.stages[0].engine.db_entry is None


def test_the_open_dialog_lists_the_estimates_as_their_own_group():
    groups = {d["group"]: d["group_label"] for d in webgui.list_designs()}
    assert groups.get("validation/estimates") == "Check cases: MERLIN engine and motor estimates"
    assert groups.get("validation") == "Check cases (real vehicles)"
    assert not webgui.is_writable_design(os.path.join(ESTIMATES, "vega.yaml"))
