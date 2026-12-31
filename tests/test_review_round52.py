"""Review round 52 (2026-12-31): the data stamps, the close guard, wind files and the optimiser's wording."""
import os
import sys
import tempfile
from unittest import mock
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import wind, user_library

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import data_stamp                                            # noqa: E402
PAGE = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def _wind(text):
    fd, p = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    try:
        return wind.read_csv(p)
    finally:
        os.remove(p)


def _refused(text, word):
    try:
        _wind(text)
    except wind.WindError as e:
        assert word in str(e), str(e)
    else:
        raise AssertionError("accepted: " + text)


def test_r1_attribute_error_returns_whether_it_may_stamp():
    src = _read(os.path.join(ROOT, "tools", "attribute_error.py"))
    main = src[src.index("def main():"):src.index("def write_doc(")]
    assert "write_doc(rows)\n    return ok" in main
    assert "return ok" not in src[src.index("def write_doc("):]


def test_d1_d2_d5_the_stamp_covers_reference_tables_examples_and_files_read():
    rec = data_stamp.inputs("config/accuracy_record.json")
    assert "tools/run_validation.py" in rec and "tools/validate_ascent.py" in rec
    assert any(f.startswith("examples/") and f.endswith(".yaml") for f in data_stamp.inputs("docs/DRAG_VALIDATION_DATA.md"))
    assert "config/accuracy_record.json" in data_stamp.inputs("docs/PINNED_ARCHITECTURE_DATA.md")


def test_d3_a_data_file_changed_after_its_stamp_is_out_of_date():
    f = "docs/COST_VALIDATION.md"
    have = {f: dict(stamp=data_stamp.stamp(f), file="not this file", tool="x", made="then")}
    with mock.patch.object(data_stamp, "_load", return_value=have):
        why = dict(data_stamp.stale())[f]
    assert "changed or cut short" in why
    have[f]["file"] = data_stamp._file_hash(f)
    with mock.patch.object(data_stamp, "_load", return_value=have):
        assert f not in dict(data_stamp.stale())


def test_d4_the_measuring_tools_leave_the_personal_library_out():
    fd, p = tempfile.mkstemp(suffix=".yaml")
    os.close(fd)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("propellants: {}\n")
    with mock.patch.object(user_library, "USER_LIBRARY_PATH", p), \
         mock.patch.dict(os.environ, {"MERLIN_NO_USER_LIBRARY": "1"}):
        assert user_library.extra_entries(None) == {}
    os.remove(p)
    assert 'os.environ["MERLIN_NO_USER_LIBRARY"] = "1"' in _read(os.path.join(ROOT, "tools", "data_stamp.py"))


def test_w1b_w1c_downloads_pass_the_close_guard_and_a_reload_tells_the_window():
    page = _read(PAGE)
    assert "location.href = `/api/" not in page
    assert "async function download(url)" in page                 # fetched, not navigated (round 55: via fetchResult)
    assert "await saveResponse(await fetchResult(url)" in page and "const rr = await fetch(url, init);" in page
    assert "let _unsavedTold = null;" in page


def test_wf1_a_decimal_comma_is_refused_and_a_thousands_comma_read():
    _refused("altitude_m,speed_mps\n0,\"12,5\"\n1000,20\n", "decimal comma")
    p = _wind("altitude_m,speed_mps\n0,10\n\"1,250\",20\n")
    assert p.altitudes_m == [0.0, 1250.0]


def test_wf2_values_that_are_not_numbers_are_refused():
    _refused("altitude_m,speed_mps\n0,10\n5000,nan\n10000,20\n", "not")
    _refused("altitude_m,speed_mps\n0,10\n5000,inf\n", "not")
    _refused("altitude_m,speed_mps\n0,10\nnan,20\n", "not")


def test_n3_the_optimiser_says_which_way_the_objective_moved():
    src = _read(os.path.join(ROOT, "src", "launch_vehicle", "optimization.py"))
    assert "('lower' if gain > 0 else 'higher')" in src and "{100 * gain:+.2f} %" not in src
