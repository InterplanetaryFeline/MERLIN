"""Review round 43 (review/REVIEW_43.md): the command line on a missing design, the workbook's limitations, the stage
diameters' sources, the draft's Save tooltip and the comparison's path."""
import glob
import os
import subprocess
import sys

import yaml

from launch_vehicle import webgui
from launch_vehicle.config_io import ConfigError, load_design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")


def test_k1_a_missing_design_is_a_refusal_not_a_trace():
    try:
        load_design(os.path.join(ROOT, "no_such_design.yaml"), A)
        assert False
    except ConfigError as ex:
        assert "there is no file" in str(ex) and "config/default_design.yaml" in str(ex)
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    p = subprocess.run([sys.executable, "-m", "launch_vehicle.main", "run", "--design", "no_such_design.yaml",
                        "--out", os.path.join(ROOT, "review", "_k1_out")], capture_output=True, text=True, cwd=ROOT, env=env,
                       stdin=subprocess.DEVNULL, timeout=300)
    assert p.returncode == 2 and "Traceback" not in p.stderr and "there is no file" in p.stderr, p.stderr[-500:]


def test_p1_every_stage_diameter_cites_a_source_that_gives_a_diameter():
    bad = []
    for f in sorted(glob.glob(os.path.join(ROOT, "validation", "*.yaml"))):
        with open(f, encoding="utf-8") as fh:
            d = yaml.safe_load(fh)
        for i, st in enumerate(d.get("stages") or []):
            dm = st.get("diameter_m")
            if not isinstance(dm, dict):
                continue
            s = str(dm.get("s")).lower()
            if not any(w in s for w in ("diameter", " d ", "equal", "table 2-1", "chosen so the tanks fit", "no source")):
                bad.append((os.path.basename(f), i, dm.get("s")[:90]))
    assert not bad, bad


def test_w1_n5_n6_wording():
    from launch_vehicle import reporting
    src = open(reporting.__file__, encoding="utf-8").read()
    assert "no recovery hardware" not in src and "no trajectory simulation" not in src
    page = open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8").read()
    assert "is a working draft" in page
    w = open(webgui.__file__, encoding="utf-8").read()
    assert '"path": _rel(path), "saved": _cmp.saved()' in w


def test_w2_the_stage_count_offers_back_the_design_it_had():
    page = open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8").read()
    # generalised to every shape control in round 44 (W3): tests/test_review_round44.py checks the other two
    sc = page[page.index("async function setStageCount"):page.index("function stageCountRow")]
    assert 'shapeBefore("stage_count", now' in sc and "shapeRemember(before, n)" in sc
    helper = page[page.index("function shapeRemember"):page.index("async function loadShapeDraft")]
    assert "b.control === before.control && b.value === now" in helper and "S.overrides = {...keep.overrides}" in helper
    assert "Put back the ${b.label} you had" in helper
    load = page[page.index("async function loadDesign"):page.index("async function loadDesign") + 600]
    assert "S.shapeBack = []" in load, "another design must not be offered this one's stages"
