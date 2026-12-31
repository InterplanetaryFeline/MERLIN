"""Review round 50 (2026-12-31): an unknown tank material, the trade refusal, fairing fixes, combination fixes."""
import os
import tempfile
from helpers import *                                        # noqa: F401,F403
from launch_vehicle.config_io import load_design, ConfigError
from launch_vehicle.validation import validate_spec

DESIGN = "config/default_design.yaml"
ASSUMP = "config/engineering_assumptions.yaml"
PAGE = os.path.join("src", "launch_vehicle", "gui_static", "index.html")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def test_k1_an_unknown_tank_material_is_refused_with_fixes():
    try:
        load_design(DESIGN, ASSUMP, {"stages[0].tank.material": "Unobtainium"})
    except ConfigError as err:
        assert err.field == "stages[0].tank.material"
        assert "'Unobtainium'" in str(err) and "Al-2219" in str(err)
        assert {"label": "Use Al-2219", "path": "stages[0].tank.material", "value": "Al-2219"} in err.options
    else:
        raise AssertionError("an unknown material loaded")


def test_k1_a_design_naming_an_unknown_material_still_opens():
    from launch_vehicle.webgui import design_inputs
    text = _read(DESIGN).replace("Al-2219", "Unobtainium")
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "unob.yaml")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        out = design_inputs(p, ASSUMP, describe=True)
    mats = {i["path"]: i["value"] for i in out["items"] if i["path"].endswith("tank.material")}
    assert mats and set(mats.values()) == {"Unobtainium"}


def test_f1_the_fairing_check_takes_its_own_shrink_fix():
    ov = {"fairing.diameter_m": 6.6, "mission.payload_envelope_diameter_m": 6.4, "fairing.radial_clearance_m": 0.1}
    spec = load_design(DESIGN, ASSUMP, ov)
    assert 6.4 + 2 * 0.1 > 6.6                                 # the rounding the check now tolerates
    from launch_vehicle.validation import InputError
    try:
        issues = [i.code for i in validate_spec(spec)]
    except InputError as err:
        issues = [str(err)]
    assert not any("FAIRFIT" in i for i in issues)
    spec = load_design(DESIGN, ASSUMP, dict(ov, **{"mission.payload_envelope_diameter_m": 6.41}))
    try:
        validate_spec(spec)
    except InputError as err:
        assert "FAIRFIT" in str(err)
    else:
        raise AssertionError("6.41 m fitted a 6.60 m fairing at 0.1 m clearance")


def test_o1b_the_trade_route_sends_the_refusal_as_a_message():
    w = _read(os.path.join("src", "launch_vehicle", "webgui.py"))
    block = w.split('if u.path == "/api/trade":')[1][:1400]
    assert "except ValueError as ex:" in block and '"error": str(ex)' in block
    from launch_vehicle import studies as S
    try:
        S.run_trade_study({"trade_study": {"design": DESIGN, "sweep": [{"path": "stages.9.diameter_m", "values": [3.0]}]}})
    except ValueError as err:
        assert "mission.payload_mass_kg" not in str(err)          # no fixed example beside an unrelated path
        assert "stages.9.diameter_m" in str(err)
    else:
        raise AssertionError("a path to a missing stage ran")


def test_f2_a_combination_fix_cascades_like_the_dropdown():
    p = _read(PAGE)
    body = p.split("function applyOption(o) {")[1].split("\nfunction ")[0]
    assert "applyCascade(it, v)" in body and "propellant_combination|from_database" in body


def test_s1b_a_search_result_scrolls_to_its_own_line():
    p = _read(PAGE)
    assert "function docScroll(anchor, text)" in p
    assert "showDoc(h.name, s.anchor, true, s.text)" in p


def test_nits_escaped_pipe_snippet_and_the_split_note():
    from launch_vehicle import docs_viewer as D
    assert D._snippet("| median \\|GLOM error\\| | 13 % |") == "median |GLOM error| · 13 %"
    from launch_vehicle import studies as S
    rows = [S.CaseResult(label="a", ok=True, optimised=True, result=object(), outputs={"glom_kg": 1.0}),
            S.CaseResult(label="b", ok=False, error="ConfigError: unknown parameter path 'x'")]
    note = S._study_notes(rows, "one_at_a_time", [{"path": "x", "values": [1]}])[0]
    assert note.endswith(": 1 at the split the optimiser found for it, 1 not sized.")
