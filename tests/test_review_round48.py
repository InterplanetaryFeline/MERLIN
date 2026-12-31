"""Review round 48 (review/REVIEW_48.md): the trade sweep sized at the design's own split, the GMAT panel's orbit beside
the Summary's, and a README count that held for one stage count."""
import os

import yaml

from launch_vehicle import studies, webgui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_t1_a_trade_sweep_sizes_each_case_as_the_size_button_does():
    with open(os.path.join(ROOT, "examples", "example_trade_study.yaml"), encoding="utf-8") as fh:
        d = yaml.safe_load(fh)
    d["trade_study"]["sweep"] = d["trade_study"]["sweep"][:1]
    d["trade_study"]["sweep"][0]["values"] = d["trade_study"]["sweep"][0]["values"][:1]
    r = studies.run_trade_study(d, root=ROOT)
    (case,) = r["cases"]
    assert case.optimised, "the default design asks for the split optimiser"
    assert "as the Size button sizes it" in r["notes"][0] and "the split the optimiser found" in r["notes"][0]


def test_g1_the_gmat_orbit_says_it_is_two_body():
    page = open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8").read()
    assert "Orbit, as GMAT is given it (two-body)" in page and "counts the Earth's bulge" in page


def test_r1_the_readme_quotes_no_parameter_count():
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    assert "143 parameters" not in readme
