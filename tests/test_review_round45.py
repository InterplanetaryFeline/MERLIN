"""Review round 45 (review/REVIEW_45.md), a new user's first hour: the optimiser's note over a design that flies, control
checks the Summary did not mention, a new design's engine envelope, no way to add a stage, an orbit inside the atmosphere,
a latitude fix that could not work, and the split's boxes for a screen reader."""
import os
import tempfile

from launch_vehicle import webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.optimization import apply_optimum

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def _refusal(ov, path=D):
    try:
        webgui.run_sizing(path, webgui.DEFAULT_ASSUMPTIONS, ov, tempfile.mkdtemp(), "r45")
    except Exception as ex:                                   # noqa: BLE001
        return webgui.error_body(ex)
    raise AssertionError("expected a refusal")


def test_r1_geometry_is_named_as_the_cause_not_the_mission():
    spec = load_design(D, A, {"stages[0].diameter_m": 1.6, "stages[1].diameter_m": 1.6, "fairing.diameter_m": 1.6,
                              "mission.payload_mass_kg": 300.0, "mission.payload_envelope_diameter_m": 1.0})
    _sp, note = apply_optimum(spec)
    why = note.get("why") or ""
    assert "cannot fly this mission" not in why and "x validation error" not in why
    assert "not the mission" in why and "of the 201 splits tried" in why


def test_r2_failed_control_checks_are_on_the_checks_tab():
    class C:
        checks = [dict(rule="Controllability ratio M_delta / M_A", source="Edberg & Costa Sec. 12.3.6 rule 1",
                       limit=">= 2.0", value="0.63", at="t = 54 s", passed=False),
                  dict(rule="Time to double", source="x", limit="> 0.1 s", value="1 s", at="t = 1 s", passed=True),
                  dict(rule="Total deflection budget", source="y", limit="<= 5.0 deg", value="7.98 deg",
                       at="root-sum-squared", passed=False)]
    out = webgui.control_issues(C())
    # notes since round 46 (C1): most real vehicles fall short of these rules of thumb in this model
    assert [i["code"] for i in out] == ["CONTROL", "CONTROL"] and all(i["level"] == "INFO" for i in out)
    assert "0.63 at t = 54 s, short of Edberg & Costa's rule of thumb, >= 2.0" in out[0]["message"]
    assert "7.98 deg (root-sum-squared)" in out[1]["message"]
    assert webgui.control_issues(None) == []


def test_f1_a_new_design_points_at_the_engine_envelope():
    from launch_vehicle import gui_meta
    items = webgui.design_inputs(D, A, describe=True)["items"]
    plan = gui_meta.new_design_plan(items)
    flagged = {f["path"] for f in plan["flag"]}
    assert "stages[0].engine.exit_diameter_m" in flagged and "stages[1].engine.length_m" in flagged
    page = open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8").read()
    assert 'toPrecision(6)' in page and '(u ? " " + u : "")' in page


def test_f2_more_stages_is_a_button_and_a_low_isp_is_named():
    b = _refusal({"stages[1].engine.isp_vac_s": 50.0})
    assert b["field"] == "stages[1].engine.isp_vac_s" and "MORE STAGES" not in b["error"]
    stage = [o for o in b["options"] if o.get("path") == "stage_count"]
    assert stage and stage[0]["value"] == 3 and "not sized before it is offered" in stage[0]["note"]


def test_f3_f4_an_orbit_inside_the_atmosphere_and_the_latitude_fix():
    b = _refusal({"mission.orbit.perigee_altitude_km": 50.0})
    assert "ORBITALT" in b["error"] and any(o.get("value") == 200.0 for o in b["options"])
    b = _refusal({"mission.launch_site.latitude_deg": 95.0})
    lat = [o for o in b["options"] if o.get("path") == "mission.launch_site.latitude_deg"]
    assert lat and lat[0]["value"] == 28.5, lat


def test_a2_several_boxes_of_one_field_are_numbered():
    page = open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8").read()
    assert "${label}, ${k + 1} of ${ctrls.length}" in page
