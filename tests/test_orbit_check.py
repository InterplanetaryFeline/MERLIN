"""A sized vehicle is flown, and the GUI says when it does not reach orbit.

Reported 2026-12-11: TRISTAGE-LOX-RP1-10t-LEO (examples/example_3stage_leo.yaml) asks for its delta-v split to be
optimised on Edberg & Costa's loss regression. The search gave stage 1 6 % of the delta-v - a 38 s burn - because the
regression cannot see stage 2 lighting low and steep at a thrust-to-weight of 1.0, and the Summary said "Converged"
over a vehicle that could not fly. The optimum is now flown before it replaces the design's split, and every result
carries an orbit check for the Summary.
"""
import os
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
TRI = os.path.join(ROOT, "examples", "example_3stage_leo.yaml")
BAD_SPLIT = [0.0614, 0.4181, 0.5205]          # the regression's optimum for TRI, as the search found it


def _page():
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        return fh.read()


def test_a_split_that_cannot_fly_is_reported_as_not_reaching_orbit():
    from launch_vehicle.config_io import load_design
    from launch_vehicle.convergence import size_vehicle
    from launch_vehicle import trajectory as tj
    bad = size_vehicle(load_design(TRI, A, {"vehicle.optimise_dv_split": False, "vehicle.dv_fractions": BAD_SPLIT}),
                       keep_history=False)
    assert bad.converged                                 # the mass closes: "Converged" alone says nothing about flying
    oc = tj.orbit_check(bad)
    assert oc is not None and oc["reached"] is False and oc["status"]
    own = size_vehicle(load_design(TRI, A, {"vehicle.optimise_dv_split": False}), keep_history=False)
    assert tj.orbit_check(own)["reached"] is True


def test_the_optimiser_refuses_an_optimum_that_does_not_reach_orbit_and_offers_fixes():
    # where no split stepped back towards the design's own both flies and is lighter (the step-back is tested in
    # tests/test_review_round63.py, which applies it on this design)
    from unittest import mock
    from launch_vehicle.config_io import load_design
    from launch_vehicle import optimization
    spec = load_design(TRI, A)
    with mock.patch.object(optimization, "_flying_step_back", return_value=None):
        s, note = optimization.apply_optimum(spec)
    assert note["applied"] is False and s is spec
    assert note["flight"]["reached"] is False
    assert "does not reach orbit" in note["why"]
    sets = {(o["path"], o["value"]) for o in note["options"]}
    assert ("mission.losses.model", "simulated") in sets
    assert ("vehicle.optimise_dv_split", False) in sets


def test_every_gui_result_carries_the_orbit_check():
    from launch_vehicle import webgui
    out = webgui.run_sizing(TRI, A, {"vehicle.optimise_dv_split": False, "vehicle.dv_fractions": BAD_SPLIT},
                            tempfile.mkdtemp(), "orbit-check-test")
    assert out["converged"] is True
    assert out["orbit_check"]["reached"] is False
    assert out["loss_model"] == "book_penalty"


def test_the_summary_says_so_with_fixes():
    page = _page()
    assert "const oc = r.orbit_check;" in page
    assert "The sized vehicle does not reach orbit when it is flown." in page
    assert '"Does not reach orbit. "' in page
    assert "Mass converged, but see below." in page
    # the optimiser's refusal draws its one-click fixes, not a bare note
    assert 'options: r.optimised.options}, "Optimisation not applied. "' in page


def test_the_governs_table_says_no_orbit_and_drops_the_failed_flights_dynamic_pressure():
    page = _page()
    assert 'rows.push(["Orbit reached", "No", "the ascent did not close' in page
    assert "ss.trajectory.max_q_kPa && ss.trajectory.converged !== false" in page


def test_the_summary_fix_optimises_on_flown_losses_from_the_files_split():
    # simulated losses alone refuse a split that cannot fly, and the search started from that split settles near it
    # (10 / 40 / 51 % at 406 t on the three-stage example, against 34 / 25 / 41 % at 335 t from the file's split)
    # Since 2026-12-27 the box draws the server's ORBITMISS fixes (the same as the Checks tab), whose split search
    # flies the simulated losses (webgui.orbit_issue), and starts that search from the file's split
    page = _page()
    assert 'const miss = (r.issues || []).find(i => i.code === "ORBITMISS");' in page
    assert ('Object.assign({}, o, {set: Object.assign({}, o.set, {"vehicle.dv_fractions": fileSplit})})' in page)
    import inspect
    from launch_vehicle import webgui
    assert '"mission.losses.model": "simulated"' in inspect.getsource(webgui.orbit_issue)
