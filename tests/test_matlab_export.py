"""The MATLAB export: the .mat file holds the vehicle MERLIN sized, field for field, and every field is documented.

Each test writes a real .mat file and reads it back with scipy, so what is checked is what MATLAB would load.
"""
import math
import os
import re

import numpy as np
import pytest
from scipy.io import loadmat

from helpers import *                                        # noqa: F401,F403
from launch_vehicle import webgui, matlab_export as mx
from launch_vehicle.mass_properties import at_liftoff

_C = {}


def _export(name, studies=(), overrides=None):
    key = (name, tuple(studies), tuple(sorted((overrides or {}).items())))
    if key not in _C:
        design = os.path.join(ROOT, "validation", f"{name}.yaml")
        work = os.path.join(ROOT, "outputs", "gui_test")
        tok = f"mat-{name}-{len(_C)}"
        webgui.run_sizing(design, ASSUMP, overrides or {}, work, tok, tuple(studies), n_mc=4)
        st = webgui._STATE[tok]
        path = os.path.join(work, f"{tok}.mat")
        mx.export_mat(st["res"], path, st["extras"], st["design"], st["assump"], st["overrides"], st.get("opt_note"))
        raw = loadmat(path, squeeze_me=True, struct_as_record=False)["vehicle"]
        tree = mx.build(st["res"], st["extras"], st["design"], st["assump"], st["overrides"], st.get("opt_note"),
                        webgui.design_inputs(st["design"], st["assump"], describe=True)["items"])
        _C[key] = (st, raw, tree, path)
    return _C[key]


def _list(x):
    return list(x) if isinstance(x, np.ndarray) else [x]


def test_the_file_holds_one_struct_called_vehicle():
    st, v, tree, path = _export("falcon9")
    assert list(k for k in loadmat(path) if not k.startswith("__")) == ["vehicle"]
    assert v.meta.schema_version == mx.SCHEMA_VERSION and v.meta.converged


def test_the_numbers_are_the_vehicle_merlin_sized():
    st, v, tree, path = _export("falcon9")
    res = st["res"]
    assert v.results.liftoff_mass_kg == res.glom_kg                      # exact: written as double
    assert v.mass.liftoff_mass_kg == res.glom_kg and v.mission.dv_required_mps == res.dv_required_mps
    for s, sr, st_ in zip(_list(v.stages), res.stages, res.spec.stages):
        assert s.index == sr.index and s.type == sr.stage_type and s.diameter_m == st_.diameter_m
        assert s.performance.dv_mps == sr.dv_mps and s.performance.isp_eff_s == sr.isp_eff_s
        assert s.mass.prop_loaded_kg == sr.m_prop_loaded_kg and s.mass.dry_kg == sr.m_dry_kg
        assert s.propulsion.isp_vac_s == st_.engine.isp_vac_s
        assert sum(c.mass_kg for c in _list(s.components)) == pytest.approx(sum(sr.components.values()), rel=1e-12)
        tanks = _list(s.tanks)
        assert sum(t.mass_loaded_kg for t in tanks) == pytest.approx(sum(t.m_liquid_loaded for t in sr.tanks), rel=1e-12)
    L = _list(v.mass.ledger)
    assert sum(i.mass_kg for i in L if i.at_liftoff) == pytest.approx(res.glom_kg, rel=1e-9)
    assert len(L) == len(res.ledger) and sum(i.at_liftoff for i in L) == sum(at_liftoff(res, i) for i in res.ledger)
    assert len(_list(v.geometry.segments)) == len(res.geometry.segments)


def test_missing_is_nan_or_empty_never_zero():
    st, v, tree, path = _export("falcon9")
    assert isinstance(v.boosters, np.ndarray) and v.boosters.size == 0, "Falcon 9 has no boosters: []"
    assert math.isnan(v.mission.apogee_altitude_m), "a circular LEO has no separate apogee: NaN, not 0"
    assert v.analyses.trajectory.size == 0 if isinstance(v.analyses.trajectory, np.ndarray) else False
    assert "trajectory" in _list(v.meta.analyses_not_run)


def test_boosters_and_their_case_come_through():
    st, v, tree, path = _export("ariane64")
    b, rb = v.boosters, st["res"].boosters
    assert b.n_total == rb.n_total and b.prop_mass_each_kg == rb.m_prop_each_kg and b.total_mass_kg == rb.m_total_kg
    assert b.case.mass_loaded_kg == rb.case.m_liquid_loaded
    assert len(_list(v.geometry.booster_segments)) == len(st["res"].geometry.booster_segments)


def test_solid_stages_have_the_same_fields_with_a_casing_for_tanks():
    st, v, tree, path = _export("vega", ("ballistics",))
    stages = _list(v.stages)
    assert [s.type for s in stages] == ["solid", "solid", "solid", "liquid"]
    assert set(stages[0]._fieldnames) == set(stages[3]._fieldnames)
    assert stages[0].propulsion.kind == "motor" and stages[3].propulsion.kind == "engine"
    assert math.isnan(stages[0].mixture_ratio_OF) and stages[0].propellant
    assert _list(stages[0].tanks)[0].role == "grain" and not math.isnan(_list(stages[0].tanks)[0].bore_radius_m)
    assert isinstance(stages[0].tank_inputs, np.ndarray) and stages[0].tank_inputs.size == 0
    assert len(_list(v.analyses.ballistics)) == 3


def test_analyses_carry_their_time_series():
    st, v, tree, path = _export("falcon9", ("trajectory", "loads", "structure", "payload_env", "cost"))
    tr, src = v.analyses.trajectory, st["extras"]["trajectory"]
    assert len(tr.t_s) == len(src.t_s) and tr.h_m[-1] == src.h_m[-1] and tr.max_q_Pa == src.max_q_Pa
    cases = _list(v.analyses.loads.cases)
    assert {c.name for c in cases} == {c.name for c in st["extras"]["loads"].values() if hasattr(c, "stations")}
    assert len(cases[0].z_m) == len(cases[0].moment_Nm) > 3
    assert v.analyses.structure.mass_ratio == st["extras"]["structure"]["mass_ratio"]
    assert len(v.analyses.aerodynamics.mach) == len(v.analyses.aerodynamics.cd)
    assert v.analyses.cost.development_wyr == st["extras"]["cost"].development_wyr


def test_inputs_keep_their_provenance_and_the_gui_edits():
    st, v, tree, path = _export("electron", (), {"mission.payload_mass_kg": 250.0})
    ins = {i.path: i for i in _list(v.inputs)}
    p = ins["mission.payload_mass_kg"]
    assert p.value == 250.0 and p.changed_in_gui and p.units == "kg" and p.provenance in ("user", "reference", "assumed")
    assert v.mission.payload_mass_kg == 250.0
    untouched = ins["stages[0].diameter_m"]
    assert not untouched.changed_in_gui and untouched.source


def test_the_optimised_split_is_recorded():
    st, v, tree, path = _export("electron")
    assert st["res"].spec.optimise_dv and v.meta.optimised_split.applied
    assert np.allclose(v.configuration.dv_fractions, v.meta.optimised_split.now)


def test_every_field_name_is_a_valid_matlab_name():
    st, v, tree, path = _export("falcon9", ("trajectory", "loads", "structure", "payload_env", "cost"))
    bad = []

    def walk(x, where):
        if isinstance(x, dict):
            for k, y in x.items():
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", k):
                    bad.append(f"{where}.{k}")
                walk(y, f"{where}.{k}")
        elif isinstance(x, np.ndarray) and x.dtype.names:
            for k in x.dtype.names:
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", k):
                    bad.append(f"{where}.{k}")
                for el in x.ravel():
                    walk(el[k], f"{where}.{k}")
    walk(tree, "vehicle")
    assert not bad, bad[:10]


def _documented():
    out = {}
    for path, _intro, fields in mx.BLOCKS:
        out[path] = {f.key for f in fields}
    return out


def test_every_exported_field_is_documented():
    """The schema is the source of truth: a field written but not described in docs/MATLAB_EXPORT.md fails here."""
    doc = _documented()
    for name, studies in (("falcon9", ("trajectory", "loads")), ("ariane64", ()), ("vega", ("ballistics",))):
        st, v, tree, path = _export(name, studies)
        top = {p.split(".")[1].split("(")[0] for p in doc if p.startswith("vehicle.") and p.count(".") == 1}
        assert set(tree) == top, set(tree) ^ top
        for block in ("meta", "mission", "configuration", "payload", "fairing", "geometry", "mass", "results",
                      "analyses"):
            assert set(tree[block]) <= doc[f"vehicle.{block}"], (block, set(tree[block]) - doc[f"vehicle.{block}"])
        for s in tree["stages"].ravel():
            assert set(tree["stages"].dtype.names) <= doc["vehicle.stages(i)"]
        if isinstance(tree["boosters"], dict):
            assert set(tree["boosters"]) <= doc["vehicle.boosters"]
        assert set(tree["checks"].dtype.names) <= doc["vehicle.checks"]
        assert set(tree["inputs"].dtype.names) <= doc["vehicle.inputs"]


def test_the_document_is_generated_from_the_schema():
    with open(os.path.join(ROOT, "docs", "MATLAB_EXPORT.md"), encoding="utf-8") as fh:
        assert fh.read() == mx.markdown(), "regenerate it: python -m launch_vehicle.matlab_export --doc"


def test_exporting_does_not_change_the_vehicle():
    st, v, tree, path = _export("falcon9")
    before = (st["res"].glom_kg, len(st["res"].ledger), st["res"].spec.stages[0].diameter_m)
    mx.build(st["res"], st["extras"], st["design"], st["assump"], st["overrides"])
    assert (st["res"].glom_kg, len(st["res"].ledger), st["res"].spec.stages[0].diameter_m) == before


def test_the_summary_tab_offers_it():
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert 'text: "Export to MATLAB"' in page and "/api/matlab?token=" in page
