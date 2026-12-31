"""Review round 53 (2026-12-31): downloads, the library editor, the optimiser's wording and wind files."""
import os
import tempfile
from unittest import mock
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import wind, user_library, loads

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def test_dl1_a_download_never_navigates_the_page():
    page = _read(PAGE)
    body = page[page.index("async function download(url)"):]
    body = body[:body.index("\n}\n")]
    assert "location.href" not in body and "fetchResult(url)" in body and "showError(e)" in body
    helper = page[page.index("async function fetchResult(url, init)"):]
    helper = helper[:helper.index("\n}\n")]                       # the shared fetch (review round 55)
    assert "if (!rr.ok)" in helper and "no longer kept" in helper


def test_l1_the_editor_reads_the_library_while_sizing_leaves_it_out():
    fd, p = tempfile.mkstemp(suffix=".yaml")
    os.close(fd)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("cost_regions:\n  Testonia: {factor: {v: 1.1, u: '-', d: x, s: x, t: user}}\n")
    try:
        with mock.patch.object(user_library, "USER_LIBRARY_PATH", p), \
             mock.patch.dict(os.environ, {"MERLIN_NO_USER_LIBRARY": "1"}):
            assert "Testonia" in user_library.load().get("cost_regions", {})
            assert user_library.extra_entries(None) == {}
    finally:
        os.remove(p)


def test_n3b_a_payload_gain_is_higher():
    src = _read(os.path.join(ROOT, "src", "launch_vehicle", "optimization.py"))
    assert "('higher' if gain > 0 else 'lower') if objective == 'payload'" in src


def test_wf4_an_unquoted_decimal_comma_is_refused():
    fd, p = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("altitude_m,speed_mps\n0,12,5\n1000,20\n")
    try:
        wind.read_csv(p)
    except wind.WindError as e:
        assert "decimal comma" in str(e) and "3 values under 2" in str(e)
    else:
        raise AssertionError("'0,12,5' was read")
    finally:
        os.remove(p)


def test_wl1_a_condition_outside_the_wind_file_says_so():
    prof = wind.WindProfile(name="low", altitudes_m=[0.0, 1000.0], speeds_mps=[10.0, 40.0])
    note = loads._outside_note(prof, 11000.0)
    assert "0.0-1.0 km only" in note and "40.0 m/s at 1.0 km" in note and "11.0 km" in note
    assert loads._outside_note(prof, 500.0) == "" and loads._outside_note(None, 11000.0) == ""


def test_nit_wind_messages_carry_no_review_labels():
    assert "review round 52, WF2" not in _read(os.path.join(ROOT, "src", "launch_vehicle", "wind.py"))
