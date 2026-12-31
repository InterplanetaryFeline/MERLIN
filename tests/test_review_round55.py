"""Review round 55 (2026-12-31): the items left from rounds 52-54 - stamps after a program failure, the optimiser's
split counted as an unsaved edit, the report's optimiser line - and the round 54 nits."""
import os
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import wind, loads, report

sys.path.insert(0, os.path.join(ROOT, "tools"))
import data_stamp                                            # noqa: E402

HTML = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def test_p2_a_refusal_is_a_result_but_a_program_failure_writes_no_stamp():
    data_stamp._UNEXPECTED.clear()
    try:
        assert data_stamp.refusal(ValueError("infeasible design"), "a")
        assert data_stamp.refusal(RuntimeError("did not converge"), "b")
        assert data_stamp._UNEXPECTED == []
        assert not data_stamp.refusal(MemoryError("Unable to allocate 1.2 GiB"), "vega simulated")
        assert not data_stamp.refusal(NameError("name 'x' is not defined"), "electron")
        assert len(data_stamp._UNEXPECTED) == 2
        with mock.patch.object(data_stamp, "_mtime", return_value=2.0), \
                mock.patch.object(data_stamp, "record") as rec, mock.patch("builtins.print") as pr:
            data_stamp.finish({"docs/X.md": ("s", 1.0)}, ok=True)
        assert not rec.called
        said = " ".join(str(a) for c in pr.call_args_list for a in c.args)
        assert "the program's, not the vehicle's" in said and "MemoryError" in said
    finally:
        data_stamp._UNEXPECTED.clear()


def test_p2_the_four_tools_report_their_failures():
    for t in ("measure_accuracy_record", "validate_cea_vehicles", "validate_lengths", "measure_simulated_losses"):
        assert "data_stamp.refusal(" in _read(os.path.join(ROOT, "tools", t + ".py")), t
    sim = _read(os.path.join(ROOT, "tools", "measure_simulated_losses.py"))
    assert 'row["unexpected"]' in sim and 'r.pop("unexpected"' in sim     # workers report back to the parent


def test_w1b_the_optimisers_own_choices_are_not_unsaved_edits():
    body = _read(HTML)
    assert "const chosen = k => /^Chosen by the .* optimiser/" in body
    assert "!chosen(k)" in body
    # the sources it matches are the ones the page writes after Size
    assert "s: `Chosen by the delta-v split optimiser (objective:" in body
    assert "s: `Chosen by the thrust-to-weight optimiser (objective:" in body


def test_n3_the_report_says_the_split_was_optimised():
    applied = report._optimised_note({"applied": True, "why": "the delta-v split was optimised for glom before "
                                      "sizing: 50.0 % / 50.0 % -> 59.4 % / 40.6 %, glom 0.94 % lower"})
    assert "Optimised before sizing." in applied and "The delta-v split was optimised" in applied
    assert "59.4 % / 40.6 %" in applied and "glom 0.94 % lower" in applied
    no = report._optimised_note({"applied": False, "why": "a single-stage vehicle has no allocation to optimise"})
    assert "requested but not applied" in no and "design's own delta-v split" in no
    assert report._optimised_note(None) == "" and report._optimised_note({}) == ""
    src = _read(os.path.join(ROOT, "src", "launch_vehicle", "report.py"))
    assert "_config(res, extras)" in src
    gui = _read(os.path.join(ROOT, "src", "launch_vehicle", "webgui.py"))
    assert gui.count('optimised=st.get("opt_note")') == 2                  # the HTML report and the PDF
    assert "optimised=opt_note" in _read(os.path.join(ROOT, "src", "launch_vehicle", "main.py"))


def test_nit_poster_and_pdf_say_an_expired_result_the_same_way():
    body = _read(HTML)
    assert 'await fetchResult("/api/poster"' in body and body.count('fetchResult("/api/poster"') == 2
    assert 'fetchResult("/api/report_pdf"' in body
    assert 'throw Error(j.error || ("HTTP " + rr.status))' not in body
    assert body.count("URL.revokeObjectURL(") >= 2                           # the preview and every saved file


def test_nit_single_digit_directions_are_pointed_out():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "w.csv")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("altitude_m,speed_mps,direction_deg\n0,12,5\n5000,30,0\n10000,45,5\n")
        prof = wind.read_csv(p)
        assert "single digit" in prof.note and "12,5" in prof.note
        assert prof.note in wind.summarise([prof])
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("altitude_m,speed_mps,direction_deg\n0,12.5,250\n5000,30,265\n10000,45,270\n")
        assert wind.read_csv(p).note == ""


def test_nit_no_wind_gives_no_max_q_alpha_case():
    calm = wind.WindProfile(name="calm", altitudes_m=[0.0, 20000.0], speeds_mps=[0.0, 0.0])
    traj = SimpleNamespace(converged=True, q_Pa=[0.0, 30000.0, 10000.0], v_mps=[0.0, 400.0, 900.0],
                           h_m=[0.0, 11000.0, 30000.0], thrust_N=[1e6, 1e6, 1e6], drag_N=[0.0, 2e5, 5e4],
                           m_kg=[1e5, 8e4, 5e4])

    def fake_case(res, traj, crit, cna, profile=None):
        return SimpleNamespace(condition="flight", name=crit, notes=[], max_moment_Nm=1.0, max_axial_N=1.0,
                               stations=[1])
    ground = SimpleNamespace(condition="ground", name="ground", notes=[], max_moment_Nm=0.5, max_axial_N=0.5,
                             stations=[1])
    with mock.patch.object(loads, "flight_case", side_effect=fake_case), \
            mock.patch.object(loads, "ground_wind_case", return_value=ground):
        out = loads.standard_cases(SimpleNamespace(liftoff_tw=0.0), traj, wind_profiles=[calm])
    assert "max_q_alpha" not in out
    assert any("No max-q alpha case" in n for n in out["max_q"].notes)


def test_nit_an_area_ratio_of_one_is_warned():
    from launch_vehicle.config_io import load_design
    from launch_vehicle.validation import validate_spec
    spec = load_design(os.path.join(ROOT, "examples", "example_solid_smallsat.yaml"),
                       os.path.join(ROOT, "config", "engineering_assumptions.yaml"),
                       {"stages[0].motor.expansion_ratio": 1.0})
    try:
        issues = validate_spec(spec)
    except Exception as ex:                                  # noqa: BLE001 - errors are raised, warnings returned
        issues = getattr(ex, "issues", [])
    eps = [i for i in issues if i.code == "EPSLOW"]
    assert eps and "no divergent part" in eps[0].message and eps[0].field == "stages[0].motor.expansion_ratio"
