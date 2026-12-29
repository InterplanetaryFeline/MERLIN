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
from unittest import mock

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


@pytest.mark.parametrize("bad", ["../escape", "a/b", ".hidden", "comparisons", "x" * 61, "semi;colon",
                                 # review/REVIEW_34.md: Windows device names (G2), a trailing dot (G1), names the open
                                 # list already uses (G4), and a name that is not text (G5)
                                 "nul", "CON", "com1", "aux.txt", "comparisons.", "trailing.", "examples",
                                 "Validation", "config", 123, True])
def test_a_group_name_that_is_not_a_plain_folder_name_is_refused(bad):
    with pytest.raises(ConfigError):
        webgui.group_dir(bad, create=True)
    assert not os.path.exists(os.path.join(webgui.SAVE_DIR, "escape"))


def test_a_refused_group_name_comes_with_one_that_is_taken():
    for bad, want in (("nul", "nul designs"), ("examples", "examples designs"), ("comparisons.", "comparisons designs"),
                      ("a:b", "a_b")):
        assert webgui.group_suggestion(bad) == want
        with pytest.raises(ConfigError, match="there is no group"):    # the name passes; only the folder is missing
            webgui.group_dir(want)
    s = _page()
    assert "err.suggest = j.suggest" in s and "e.suggest" in s.split("async function addGroup()")[1][:1500]


def test_a_group_name_that_is_a_file_in_designs_is_refused_not_a_trace():
    """makedirs on a file raised FileExistsError, a trace in the answer (review/REVIEW_35.md G6)."""
    d = tempfile.mkdtemp()
    try:
        open(os.path.join(d, "notes.txt"), "w").close()
        with mock.patch.object(webgui, "SAVE_DIR", d):
            for n in ("notes.txt", "NOTES.TXT"):
                with pytest.raises(ConfigError, match="already has a file"):
                    webgui.group_dir(n, create=True)
                assert webgui.group_suggestion(n) == n.replace(".", "_")
            # a device name with an extension, and nothing left after the dots, still get a way out (G7)
            assert webgui.group_suggestion("nul.tar.gz") == "nul_tar_gz"
            assert webgui.group_suggestion("..") == "new group"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_file_name_that_windows_keeps_for_a_device_is_renamed():
    assert webgui._safe_name("CON") == "CON_design"          # review/REVIEW_35.md G8
    assert webgui._safe_name("lpt1.v2") == "lpt1_design.v2"
    assert webgui._safe_name("Falcon") == "Falcon"
    # no double extension (review/REVIEW_36.md G10)
    assert webgui._safe_name("aux.yaml") == "aux_design"
    assert webgui._safe_name("my rocket.YML") == "my_rocket"


def test_a_suggestion_is_numbered_when_the_close_name_is_taken():
    """"drafts" gave "new group 2" once "drafts designs" existed, and after "new group 9" nothing (REVIEW_36.md G9)."""
    d = tempfile.mkdtemp()
    try:
        with mock.patch.object(webgui, "SAVE_DIR", d):
            os.mkdir(os.path.join(d, "drafts designs"))
            assert webgui.group_suggestion("drafts") == "drafts designs 2"
            for i in ["", *(f" {k}" for k in range(2, 12))]:
                os.mkdir(os.path.join(d, "new group" + i))
            assert webgui.group_suggestion("..") == "new group 12"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_group_is_found_whatever_the_case_it_is_typed_in():
    _drop_group()
    try:
        webgui.group_dir(GROUP, create=True)
        assert os.path.basename(webgui.group_dir(GROUP.upper(), create=True)) == GROUP, \
            "Windows does not tell the two apart: the folder as it is spelt (review/REVIEW_34.md G3)"
        assert [g for g in webgui.user_groups() if g.lower() == GROUP.lower()] == [GROUP]
    finally:
        _drop_group()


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


def test_the_figure_ends_on_the_orbit_the_verdict_names():
    """The curves ended 420-480 km above the headline's GTO apogee and 19 km under its perigee at latitude 62, because
    the figure used the true mu and the verdict the local pull with the bulge (review/REVIEW_34.md N-b)."""
    res = default_sized()
    tr = trajectory.fly_design(res, **trajectory.flight_options(res.spec))
    trk = trajectory.orbit_track(res, tr)
    n = trk["n_flight"]
    assert trk["perigee_alt_m"][n - 1] == pytest.approx(tr.insertion["perigee_alt_m"], abs=100.0)
    assert trk["apogee_alt_m"][n - 1] == pytest.approx(tr.insertion["apogee_alt_m"], abs=100.0)


def test_a_path_under_the_orbit_floor_is_not_drawn_as_an_orbit():
    """"Not in orbit: 82 x 185 km" was drawn as a closed ellipse with no mark (review/REVIEW_34.md N-a): a path whose
    perigee is under the floor the verdict judges by is drawn down to that floor."""
    import copy
    res = default_sized()
    tr = copy.copy(trajectory.fly_design(res, **trajectory.flight_options(res.spec)))
    fin = dict(tr.final_state)
    mu, R = fin["mu_local"], fin["r_planet_m"]
    ra, rp = R + fin["h_m"], R + 80e3
    fin.update(horizontal_mps=math.sqrt(mu * 2 * rp / (ra * (ra + rp))), vertical_mps=0.0)
    tr.final_state = fin
    tr.insertion = dict(tr.insertion, verdict="suborbital")
    trk = trajectory.orbit_track(res, tr)
    assert trk["meets_ground"] and trk["comes_down_at_m"] == trajectory.ORBIT_FLOOR_ALTITUDE_M
    after = trk["r_m"][trk["n_flight"]:]
    assert after and min(after) >= R + trajectory.ORBIT_FLOOR_ALTITUDE_M - 1.0
    assert trk["t_s"][-1] - trk["t_s"][trk["n_flight"] - 1] < trk["period_s"], "not once round"


def test_a_vehicle_that_never_leaves_the_pad_gets_a_sentence_not_four_empty_panels():
    import copy
    res = default_sized()
    tr = copy.copy(trajectory.fly_design(res, **trajectory.flight_options(res.spec)))
    tr.t_s, tr.x_m, tr.h_m, tr.v_mps, tr.gamma_deg = [0.0, 0.75], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0], [90.0, 90.0]
    tr.final_state = None
    trk = trajectory.orbit_track(res, tr)
    assert trk["left_pad"] is False
    d = tempfile.mkdtemp()
    try:
        fig = charts.draw_orbit(trk, os.path.join(d, "o.png"), None)
        assert len(fig.axes) == 1 and "does not leave the pad" in " ".join(t.get_text() for t in fig.axes[0].texts)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_vehicle_that_stands_still_on_a_polar_heading_does_not_break_the_figure():
    """North from the pad the turning frame adds almost no speed, the 'orbit' is a line (e = 1), and the two-body path
    divided by zero, so Figure T2 was missing (review/REVIEW_35.md N1)."""
    import copy
    res = default_sized()
    tr = copy.copy(trajectory.fly_design(res, **trajectory.flight_options(res.spec)))
    tr.t_s, tr.x_m, tr.h_m, tr.v_mps, tr.gamma_deg = [0.0, 0.75], [0.0, 0.0], [0.0, -1.0], [0.0, 1e-9], [0.0, 0.0]
    fin = dict(tr.final_state, t_s=0.75, h_m=-1.0, horizontal_mps=1e-9, vertical_mps=0.0)
    tr.final_state = fin
    trk = trajectory.orbit_track(res, tr)
    assert trk["left_pad"] is False and trk["period_s"] is None and len(trk["t_s"]) == trk["n_flight"]


def test_the_gmat_refusal_quotes_the_perigee_the_verdict_quotes():
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "gmat_export.py"), encoding="utf-8") as fh:
        s = fh.read()
    assert 'ins_p = (getattr(traj, "insertion", None) or {}).get("perigee_alt_m")' in s    # REVIEW_35.md N2


def test_a_slow_orbit_is_tracked_over_the_ground_for_a_day():
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "charts.py"), encoding="utf-8") as fh:
        s = fh.read()
    assert "the first day after it (two-body)" in s and "86400.0" in s


def test_unfreezing_the_shipped_falcon_heavy_takes_on_the_thrust_it_needs_to_lift_off():
    """A plain "Unfreeze stage 1" sized to a lift-off T/W of 0.98 (review/REVIEW_34.md F5)."""
    out = webgui.run_sizing(os.path.join(webgui.ROOT, "examples", "falcon_heavy.yaml"), webgui.DEFAULT_ASSUMPTIONS, {},
                            tempfile.mkdtemp(), "t")
    af = next(i for i in out["issues"] if i["code"] == "ALLFROZEN" and i["level"] == "ERROR")
    unf = [o for o in af["options"] if o["label"].startswith("Unfreeze stage 1")]
    assert unf and all(", then " in o["label"] for o in unf), [o["label"] for o in unf]
    assert all("TWLIFT" not in (o.get("note") or "") for o in unf)
    # and flown, since the result misses its orbit: the note says what the flight gives (review/REVIEW_35.md F5)
    assert all("flown with it" in (o.get("note") or "") for o in af["options"] if "checked: it sizes" in (o.get("note") or ""))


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
