"""Groups of your own designs, the question before New or Open drops unsaved changes, and the orbit figure on the
Trajectory tab (all asked for 2026-12-28).

A group is a folder under designs/. Save as can put a design in one, Open lists them, and nothing can make a group
anywhere else: the shipped starting points, examples and check cases stay read-only. The orbit figure draws the
flight the Trajectory analysis already computed, carried once round the orbit it ends on; it changes no result.
"""
import math
import os
import shutil
import tempfile

import pytest

from launch_vehicle import charts, trajectory, webgui
from launch_vehicle.config_io import ConfigError

DEFAULT = "config/default_design.yaml"
GROUP = "pytest group 28"
PAGE = os.path.join(webgui.STATIC, "index.html")
_SIZED = []


def default_sized():
    """The default design sized once (a helper, not a fixture: the shim runner has no fixtures)."""
    if not _SIZED:
        from launch_vehicle.config_io import load_design
        from launch_vehicle.convergence import size_vehicle
        _SIZED.append(size_vehicle(load_design(os.path.join(webgui.ROOT, DEFAULT), webgui.DEFAULT_ASSUMPTIONS),
                                   keep_history=False))
    return _SIZED[0]


def _drop_group():
    shutil.rmtree(os.path.join(webgui.SAVE_DIR, GROUP), ignore_errors=True)


def _page():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------ groups
def test_a_design_saved_into_a_group_lands_in_its_folder_and_is_listed_under_it():
    _drop_group()
    try:
        out = webgui.save_design(os.path.join(webgui.ROOT, DEFAULT), {}, "grouped one", group=GROUP)
        assert out["path"] == f"designs/{GROUP}/grouped_one.yaml"
        assert out["writable"], "a design in one of your groups is yours: plain Save writes it in place"
        assert GROUP in webgui.user_groups()
        row = next(d for d in webgui.list_designs() if d["path"] == out["path"])
        assert row["group_label"] == f"My designs: {GROUP}"
        # plain Save on it stays in the group
        again = webgui.save_design(os.path.join(webgui.ROOT, out["path"]), {"mission.payload_mass_kg": 9000.0},
                                   "grouped one", target=out["path"])
        assert again["path"] == out["path"]
    finally:
        _drop_group()


def test_an_empty_group_is_listed_and_the_folders_that_are_not_groups_are_not():
    _drop_group()
    try:
        webgui.group_dir(GROUP, create=True)
        g = webgui.user_groups()
        assert GROUP in g
        assert not any(x.startswith(".") for x in g), "the drafts folder is not a group"
        assert not {"comparisons", "families"} & {x.lower() for x in g}
    finally:
        _drop_group()


@pytest.mark.parametrize("bad", ["../escape", "a/b", ".hidden", "comparisons", "x" * 61, "semi;colon"])
def test_a_group_name_that_is_not_a_plain_folder_name_is_refused(bad):
    with pytest.raises(ConfigError):
        webgui.group_dir(bad, create=True)
    assert not os.path.exists(os.path.join(webgui.SAVE_DIR, "escape"))


def test_no_group_means_designs_itself():
    assert webgui.group_dir("") == webgui.SAVE_DIR
    assert webgui.group_dir(None) == webgui.SAVE_DIR


def test_the_page_offers_groups_in_save_as_and_open():
    s = _page()
    assert 'id="saveGroup"' in s and 'id="grpNew"' in s and "/api/group" in s
    # the New group button sits beside the Group list in the Save dialog, not in Open (asked 2026-12-28)
    save_dlg = s.split('<dialog id="dlgSave">')[1].split("</dialog>")[0]
    open_dlg = s.split('<dialog id="dlgOpen">')[1].split("</dialog>")[0]
    assert 'id="grpNew"' in save_dlg and 'id="grpNew"' not in open_dlg
    assert "group," in s.split('$("#saveGo").onclick')[1].split("writeDesign")[1][:400], "Save as sends the group"


# ------------------------------------------------------------------ unsaved changes
def test_new_and_open_ask_before_dropping_unsaved_changes():
    s = _page()
    assert 'id="dlgUnsaved"' in s
    new = s.split('$("#new").onclick')[1][:900]
    assert new.index("guardUnsaved(") < new.index("loadDesign("), "New asks before it loads the default"
    pick = s.split("function renderPick()")[1].split("\nfunction ")[0]
    assert "guardUnsaved(" in pick, "picking a design in Open asks first"


def test_the_ready_message_points_to_the_configure_tab():
    s = _page()
    assert "Change what you like in the Configure tab, then press Size vehicle." in s
    assert "Change what you like on the left" not in s


# ------------------------------------------------------------------ the orbit figure
def test_the_orbit_figure_shows_the_default_vehicle_reaching_its_orbit():
    res = default_sized()
    tr = trajectory.fly_design(res, **trajectory.flight_options(res.spec))
    trk = trajectory.orbit_track(res, tr)
    assert trk is not None and trk["verdict"] == "reached"
    # the track starts at the pad
    assert trk["lat_deg"][0] == pytest.approx(res.spec.mission["site_latitude_deg"], abs=0.05)
    # once round a bound orbit, ending a whole period after the flight
    assert trk["period_s"] and not trk["meets_ground"]
    assert trk["t_s"][-1] - trk["t_s"][trk["n_flight"] - 1] == pytest.approx(trk["period_s"], rel=1e-6)
    # the latitude never exceeds the inclination
    assert max(abs(x) for x in trk["lat_deg"]) <= trk["inclination_deg"] + 0.05
    # the osculating perigee at the end is the perigee the orbit check found
    ins = tr.insertion
    assert trk["perigee_alt_m"][-1] == pytest.approx(ins["perigee_alt_m"], abs=2e3)
    # one revolution later the vehicle is back at the radius it started the revolution from (two-body)
    assert trk["r_m"][-1] == pytest.approx(trk["r_m"][trk["n_flight"] - 1], rel=1e-6)
    d = tempfile.mkdtemp()
    try:
        png = os.path.join(d, "orbit.png")
        charts.draw_orbit(trk, png, None, title="test")
        assert os.path.getsize(png) > 20000
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_flight_that_comes_back_down_is_drawn_to_where_it_meets_the_ground():
    res = default_sized()
    tr = trajectory.fly_design(res, kick_deg=8.0, **trajectory.flight_options(res.spec))
    trk = trajectory.orbit_track(res, tr)
    assert trk is not None
    if trk["period_s"] is not None:
        assert trk["meets_ground"], "a path from a failed ascent comes back to the ground"
        assert min(trk["r_m"][trk["n_flight"]:] or [math.inf]) >= trk["r_planet_m"]
    d = tempfile.mkdtemp()
    try:
        charts.draw_orbit(trk, os.path.join(d, "o.png"), None)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_trajectory_tab_and_the_report_show_the_orbit_figure():
    s = _page()
    assert 'S.tab === "trajectory" && (r.figures || []).includes("orbit_png")' in s
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "report.py"), encoding="utf-8") as fh:
        assert 'figures.get("orbit_png")' in fh.read()
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "main.py"), encoding="utf-8") as fh:
        assert 'figs["orbit_png"]' in fh.read()


def test_the_readme_does_not_list_the_data_files():
    with open(os.path.join(webgui.ROOT, "README.md"), encoding="utf-8") as fh:
        assert "`docs/*_DATA.md`" not in fh.read()
