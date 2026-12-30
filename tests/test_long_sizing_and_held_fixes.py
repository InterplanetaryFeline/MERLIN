"""A long sizing that the page watches and can stop, and the fixes of a refusal on a design whose split optimiser is on,
sized at the split that was sized (review/REVIEW_35.md N3, REVIEW_36.md K1 and R2; asked for 2026-12-29).

The owner accepts long sizings for optimised designs, so nothing here is a time limit: the Size button's sizing runs in
the background, the page shows what it is doing and how many sizings and flights it has done, and Stop ends it.
"""
import os
import tempfile
import threading
import time

from launch_vehicle import run_watch, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle

DEFAULT = "config/default_design.yaml"
PAGE = os.path.join(webgui.STATIC, "index.html")


def _path(p):
    return os.path.join(webgui.ROOT, p)


def _job():
    return {"cancel": threading.Event(), "sizings": 0, "flights": 0, "phase": ""}


def _wait(jid, limit_s=900.0):
    t0 = time.time()
    while time.time() - t0 < limit_s:
        st = webgui.size_status(jid)
        if st["state"] != "running":
            return st
        time.sleep(0.5)
    raise AssertionError(f"the background sizing was still running after {limit_s:.0f} s")


def test_a_watched_sizing_counts_and_stops():
    spec = load_design(_path(DEFAULT), webgui.DEFAULT_ASSUMPTIONS)
    job = _job()
    with run_watch.watching(job):
        size_vehicle(spec, keep_history=False)
    assert job["sizings"] >= 1
    job["cancel"].set()
    stopped = False
    with run_watch.watching(job):
        try:
            size_vehicle(spec, keep_history=False)
        except run_watch.Stopped:
            stopped = True
    assert stopped


def test_a_stop_is_not_taken_for_one_failed_try():
    # a search that tries split after split catches Exception for each: Stopped must pass through it
    assert not issubclass(run_watch.Stopped, Exception)
    assert issubclass(run_watch.Stopped, BaseException)


def test_an_unwatched_sizing_is_never_stopped():
    run_watch.tick()                     # no job on this thread: nothing to count, nothing to stop
    run_watch.phase("sizing")


def test_the_background_sizing_gives_the_result_size_gives():
    jid = webgui.start_size_job(_path(DEFAULT), {}, tempfile.mkdtemp(), "bg-test-1")["job"]
    st = _wait(jid)
    assert st["state"] == "done", st
    assert st["sizings"] >= 1 and st["elapsed_s"] > 0
    assert st["result"]["token"] == "bg-test-1" and st["result"]["converged"]


def test_the_background_sizing_reports_a_refusal_with_its_fixes():
    jid = webgui.start_size_job(_path(DEFAULT), {"mission.payload_mass_kg": 1.0e7}, tempfile.mkdtemp(), "bg-test-2")["job"]
    st = _wait(jid)
    assert st["state"] in ("failed", "done"), st
    if st["state"] == "failed":
        assert st["refusal"]["error"] and "trace" in st["refusal"]


def test_a_stopped_background_sizing_says_stopped():
    job_id = webgui.start_size_job(_path(DEFAULT), {"mission.losses.model": "simulated"}, tempfile.mkdtemp(),
                                   "bg-test-3")["job"]
    webgui._SIZE_JOBS[job_id]["cancel"].set()
    st = _wait(job_id)
    # set before its first sizing or flight is done, or during one: either way it ends stopped, not done
    assert st["state"] == "stopped", st
    assert "bg-test-3" not in webgui._STATE


def test_an_unknown_job_is_refused_in_words():
    try:
        webgui.size_status("no-such-job")
    except webgui.ConfigError as ex:
        assert "press Size again" in str(ex)
    else:
        raise AssertionError("an unknown job was not refused")


def test_the_page_sizes_in_the_background_and_offers_stop():
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    assert "background: true" in page and "/api/size_status" in page and "/api/size_cancel" in page
    assert 'text: "Stop"' in page


def test_epsilon_width_fix_takes_on_the_stage_below_and_is_sized_as_pressed():
    # Epsilon at 300 kg: stage 3's domes do not fit; its width fix was refused next for stage 2 (REVIEW_36.md K1)
    try:
        webgui.run_sizing(_path("validation/epsilon.yaml"), webgui.DEFAULT_ASSUMPTIONS,
                          {"mission.payload_mass_kg": 300.0}, tempfile.mkdtemp(), "k1-test")
    except webgui.SizingError as ex:
        opts = [o for o in ex.options or [] if "no wider" in o.get("label", "")]
    else:
        raise AssertionError("Epsilon at 300 kg sized; the case no longer tests the width fix")
    assert opts, "no width fix offered"
    ch = webgui._changes(opts[0])
    assert "stages[2].diameter_m" in ch and "stages[1].diameter_m" in ch
    assert "sized again with the split optimiser on, as the button sizes it: it sizes" in opts[0]["note"]
    # and flown: it comes back down, and says so (review/REVIEW_37.md K2)
    assert "flown with it, it still misses" in opts[0]["note"] or "not flown" in opts[0]["note"]
    assert not opts[0].get("refused")


def _landing_refusal(floor_mps):
    """example_boosters with stage 1 flying back, sized once on a stand-in that does not close: stage 1 got
    `floor_mps` while its strap-ons burned. Returns the refusal."""
    from types import SimpleNamespace as NS
    from unittest import mock
    from launch_vehicle import recovery
    from launch_vehicle.convergence import SizingError
    spec = load_design(_path("examples/example_boosters.yaml"), webgui.DEFAULT_ASSUMPTIONS,
                       {"vehicle.optimise_dv_split": False, "stages[0].recovery.mode": "rtls"})
    phases = [NS(name="Parallel burn: core + 4 x strap-on", dv_mps=floor_mps), NS(name="Core stage alone", dv_mps=1000.0)]
    fake = NS(converged=False, stages=[NS(dv_mps=floor_mps + 1000.0, phases=phases), NS(dv_mps=5000.0, phases=[])])
    with mock.patch("launch_vehicle.convergence.size_vehicle", return_value=fake):
        try:
            recovery.size(spec, keep_history=False)
        except SizingError as ex:
            return ex
    raise AssertionError("the stand-in closed")


def test_no_split_fix_when_the_strap_ons_alone_drop_the_core_too_fast():
    # four liquid strap-ons gave the core 2,593-2,983 m/s, against the 2,600 m/s a fly-back stage is dropped at, and
    # both split fixes were refused (review/REVIEW_36.md R2)
    ex = _landing_refusal(2900.0)
    assert "strap-ons alone bring it to about 2,900 m/s" in str(ex) and "no split" in str(ex)
    labels = [o.get("label", "") for o in ex.options]
    assert not any("split" in lab or "of the delta-v" in lab for lab in labels), labels
    assert any("expendable" in lab for lab in labels)


def test_the_share_fix_is_never_below_what_the_strap_ons_give():
    ex = _landing_refusal(2000.0)
    assert "strap-ons alone" not in str(ex)
    share = next(o for o in ex.options if "of the delta-v" in o.get("label", ""))
    # 2,600 m/s of 8,000 m/s: 32.5 %, above the 2,100 m/s (26 %) the strap-ons leave
    assert abs(share["set"]["vehicle.dv_fractions"][0] - 0.325) < 1e-9


def test_the_landing_refusal_flies_its_split_search_before_offering_it():
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8") as fh:
        src = fh.read()
    assert src.count("_land_with_searches if _closes_recovery(ex) else _land_fixes") == 2
    assert webgui._closes_recovery("no vehicle closes with stage 1 landing from this split: ...")


def test_the_sizing_status_has_a_row_of_its_own():
    # in the header it wrapped Library, Analyses and Size vehicle onto a second row while sizing (reported 2026-12-29)
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    header = page.split("<header>")[1].split("</header>")[0]
    wsbar = page.split('<div id="wsbar">')[1].split("</div>")[0]
    assert 'id="stat"' not in header and 'id="stat"' in wsbar
    assert "#stat .txt{white-space:nowrap;overflow:hidden;text-overflow:ellipsis" in page


def test_a_one_kilogram_strap_on_is_refused_with_a_thrust_in_newtons():
    # it rounded the offered thrust to 0 kN and divided by it (review/REVIEW_37.md C1)
    from launch_vehicle.config_io import ConfigError
    try:
        load_design(_path("examples/falcon_heavy_boosters_land.yaml"), webgui.DEFAULT_ASSUMPTIONS,
                    {"boosters.n_total": 13, "boosters.n_ground_lit": 13, "boosters.propellant_mass_each_kg": 1.0,
                     "stages[1].engine.thrust_to_weight_ignition": 0.8})
    except ConfigError as ex:
        fix = next(o for o in ex.options if o.get("path") == "boosters.thrust_vac_each_N")
        assert fix["value"] >= 1.0 and " N each" in fix["label"]
    else:
        raise AssertionError("the 1 kg strap-ons were accepted")


def test_a_job_id_that_is_not_a_string_is_refused_in_words():
    # a list gave a Python trace (review/REVIEW_37.md J1)
    for bad in ([1], {"a": 1}, 3):
        try:
            webgui.size_status(bad)
        except webgui.ConfigError:
            pass
        else:
            raise AssertionError(f"{bad!r} was taken as a job")


def test_a_stop_ends_a_sizing_still_waiting_for_the_lock():
    # it stayed running for 208 s, until the sizing ahead of it ended (review/REVIEW_37.md J3)
    lock = threading.Lock()
    lock.acquire()
    job = _job()
    job["cancel"].set()
    t0, stopped = time.time(), False
    with run_watch.watching(job):
        try:
            with run_watch.held(lock):
                pass
        except run_watch.Stopped:
            stopped = True
    lock.release()
    assert stopped and time.time() - t0 < 2.0


def test_the_preview_does_not_wait_out_a_long_sizing():
    # it timed out after 60 s and stayed "updating" for the whole run (review/REVIEW_37.md J4)
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8") as fh:
        src = fh.read()
    route = src.split('if u.path == "/api/preview":')[1].split("if u.path ==")[0]
    assert "_LOCK.acquire(timeout=PREVIEW_WAIT_S)" in route and '"busy": True' in route
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    assert "if (pv.busy)" in page and "S.previewDeferred" in page


def test_only_a_true_background_flag_starts_a_job():
    # the string "false" started one (review/REVIEW_37.md J5)
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8") as fh:
        src = fh.read()
    assert 'if b.get("background") is True:' in src


def test_a_token_used_again_keeps_the_earlier_figures():
    # a stopped run overwrote the figures of an earlier result with the same token (review/REVIEW_37.md J2)
    wd = tempfile.mkdtemp()
    first = webgui.run_sizing(_path(DEFAULT), webgui.DEFAULT_ASSUMPTIONS, {}, wd, "same-token")
    d1 = webgui._STATE["same-token"]["dir"]
    webgui.run_sizing(_path(DEFAULT), webgui.DEFAULT_ASSUMPTIONS, {}, wd, "same-token")
    assert first["token"] == "same-token" and webgui._STATE["same-token"]["dir"] != d1


def test_the_preview_labels_do_not_overlap():
    # Vega's third and fourth stages printed their labels over each other (owner, 2026-12-29)
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    assert "b.base = Math.max(b.base, p.base + p.down + gap + b.up)" in page
    assert "b.base = Math.min(b.base, limit - b.down)" in page


def test_a_chained_strap_on_fix_names_the_thrust_it_sets_and_is_flown():
    # "Lower the thrust to 613 N each, then put back ..." set 8,661 kN (review/REVIEW_38.md C2), and the fixes of a
    # refusal of the inputs were sized but not flown (K2b)
    import re
    ov = {"boosters.n_total": 13, "boosters.n_ground_lit": 13, "boosters.propellant_mass_each_kg": 1.0,
          "stages[1].engine.thrust_to_weight_ignition": 0.8}
    try:
        webgui.run_sizing(_path("examples/falcon_heavy_boosters_land.yaml"), webgui.DEFAULT_ASSUMPTIONS, ov,
                          tempfile.mkdtemp(), "c2-test")
    except webgui.ConfigError as ex:
        opts = ex.options
    else:
        raise AssertionError("the 1 kg strap-ons were accepted")
    for o in opts:
        ch = webgui._changes(o)
        m = re.search(r"the thrust to ([\d,.]+) (kN|N) each", o.get("label", ""))
        if m and "boosters.thrust_vac_each_N" in ch:
            said = float(m.group(1).replace(",", "")) * (1e3 if m.group(2) == "kN" else 1.0)
            assert abs(said - ch["boosters.thrust_vac_each_N"]) <= 0.5e3, (o["label"], ch)
        if "checked: it sizes" in (o.get("note") or ""):
            assert "flown with it" in o["note"] or "not flown" in o["note"], o["note"]


def test_undo_all_is_worded_to_be_flown_and_a_chained_note_says_its_figures_are_before_the_put_back():
    # "Undo all your changes" came back down and its note said nothing of the flight (review/REVIEW_39.md K2c); a chained
    # fix's "a thrust of 21 N each" was no longer so once the strap-on inputs were put back (C2b)
    with open(os.path.join(webgui.ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8") as fh:
        src = fh.read()
    undo_all = src.split('"label": "Undo all your changes (the design as saved)"')[1].split("})")[0]
    assert "checked: " in undo_all and "it sizes, at" in undo_all
    assert '" (with your changes, before they are put back)"' in src
