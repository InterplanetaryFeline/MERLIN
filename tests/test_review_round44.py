# -*- coding: utf-8 -*-
"""Review round 44 (review/REVIEW_44.md): shape round trips that lost the vehicle, results still typed by hand in the docs,
the command line on unreadable design files, unnamed input fields, and names in other scripts."""
import os
import subprocess
import sys
import tempfile
from unittest import mock

from launch_vehicle import compare, webgui
from launch_vehicle.config_io import ConfigError, load_design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
PAGE = os.path.join(webgui.STATIC, "index.html")


def _page():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def test_w3_every_shape_control_offers_back_the_design_it_had():
    page = _page()
    for fn, control in (("async function setStageCount", '"stage_count"'), ("async function switchStageType", "stages[${index}].stage_type"),
                        ("async function setBoosters", '"boosters"')):
        body = page[page.index(fn):page.index(fn) + 2600]
        assert "shapeBefore(" in body and "shapeRemember(before" in body and control in body, fn
    assert 'putBackButton("stage_count")' in page and 'putBackButton("boosters")' in page
    assert "putBackButton(it.path)" in page, "the stage-type row offers it too"


def test_d2_the_stale_doc_numbers_come_from_data():
    with open(os.path.join(ROOT, "docs", "USER_MANUAL.md"), encoding="utf-8") as fh:
        man = fh.read()
    for stale in ("779,654", "Vega at\n  +0.5 %", "−11.5 %, −17.6 % and −25.2 %"):
        assert stale not in man, stale
    assert "<!--v:app.vega.formula-->" in man and "Ariane_64_pinned_with_1_to_5_P120C" in man
    with open(os.path.join(ROOT, "docs", "ACCURACY.md"), encoding="utf-8") as fh:
        acc = fh.read()
    assert "95.2 m" not in acc and "<!--v:len.sls_block1.formula-->" in acc


def test_k1b_unreadable_design_files_are_refused_in_words():
    d = tempfile.mkdtemp()
    broken, text = os.path.join(d, "broken.yaml"), os.path.join(d, "text.yaml")
    with open(broken, "w", encoding="utf-8") as fh:
        fh.write("a: [1, 2\n")
    with open(text, "w", encoding="utf-8") as fh:
        fh.write("just text\n")
    for path, want in ((d, "is a folder"), (broken, "broken.yaml line 2 is not valid YAML"),
                       (text, "is not a MERLIN design"), (os.path.join(ROOT, "README.md"), "is not valid YAML")):
        try:
            load_design(path, A)
            assert False, path
        except ConfigError as ex:
            assert want in str(ex), (path, str(ex))
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    p = subprocess.run([sys.executable, "-m", "launch_vehicle.main", "run", "--design", broken, "--out", os.path.join(d, "out")],
                       capture_output=True, text=True, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, timeout=300)
    assert p.returncode == 2 and "Traceback" not in p.stderr, p.stderr[-400:]


def test_a1_every_field_control_is_named():
    page = _page()
    assert "function nameControls(node, label)" in page
    fc = page[page.index("function fieldControl(it)"):page.index("function fieldControlBare(it)")]
    assert "nameControls(fieldControlBare(it)" in fc
    assert '"aria-label": "Number of stages"' in page and '"aria-label": "Strap-on boosters"' in page


def test_u1_u2_names_in_other_scripts():
    d = tempfile.mkdtemp()
    with mock.patch.object(webgui, "SAVE_DIR", d):
        assert os.path.basename(webgui.group_dir("Gruppe \u00dc \u706b\u7bad", create=True)) == "Gruppe \u00dc \u706b\u7bad"
    assert webgui._safe_name("\u0420\u0430\u043a\u0435\u0442\u0430 \u706b\u7bad 44") == "\u0420\u0430\u043a\u0435\u0442\u0430_\u706b\u7bad_44"
    with mock.patch.object(compare, "_store", lambda: d):
        a = compare.save("\u706b\u7bad", {"designs": []})
        b = compare.save("\U0001F680", {"designs": []})
        c1 = compare.save("\u0420\u0430\u043a\u0435\u0442\u0430 2", {"designs": ["x"]})
        c2 = compare.save("\u0420\u0430\u043a\u0435\u0442\u0430_2", {"designs": ["y"]})
        assert os.path.basename(a) == "\u706b\u7bad.json" and os.path.basename(b).startswith("comparison-")
        assert c1 != c2, "two names that come to one file name get a file each"
    from launch_vehicle import user_library
    try:
        user_library.add("propellant", "\u0422\u043e\u043f\u043b\u0438\u0432\u043e-1", {}, "x")
        assert False
    except user_library.LibraryError as ex:
        assert "letters A-Z" in str(ex)
