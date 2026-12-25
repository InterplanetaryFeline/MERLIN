"""The documents show the numbers their data files hold (tools/doc_tables.py). Asked 2026-12-25: VALIDATION_REPORT.md and
VALIDATION_REPORT_DATA.md disagreed, "otherwise we serve wrong data"."""
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "src"))

import doc_tables  # noqa: E402


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_every_generated_table_and_value_matches_its_data():
    stale = doc_tables.run(check=True)
    assert not stale, "run python tools/doc_tables.py:\n" + "\n".join(stale)


def test_the_documents_that_report_results_take_them_from_data():
    have = {}
    for rel, name in doc_tables.blocks():
        have.setdefault(rel, []).append(name)
    # the tables that drifted before this check existed are generated now
    for rel, want in (("docs/VALIDATION_REPORT.md", 4), ("docs/ACCURACY.md", 6), ("README.md", 1)):
        tables = [n for n in have.get(rel, []) if not n.startswith(("opt.", "app.", "attr.", "cell:", "re:"))]
        assert len(tables) >= want, (rel, tables)
    assert len(have.get("docs/CEA.md", [])) > 20 and len(have.get("docs/DRAG.md", [])) > 15


def test_a_malformed_mark_is_refused_not_skipped():
    """A name with a space once left two tables empty and unchecked."""
    bad = "<!-- generated: docs/X.md#Two words (tools/doc_tables.py; edit the data, not this table) -->\n<!-- end generated -->"
    assert doc_tables.BLOCK.search(bad) is None


def test_the_data_files_the_documents_read_are_tracked_text():
    """Only tracked files are read, so the check runs on a fresh checkout (outputs/ is not tracked)."""
    src = _read("tools/doc_tables.py")
    for rel in set(re.findall(r'"((?:docs|config)/[A-Za-z_]+\.(?:md|json))"', src)):
        assert os.path.exists(os.path.join(ROOT, rel)), rel
    assert "outputs/" not in re.sub(r"#.*", "", src.split('"""', 2)[2])


def test_the_loads_numbers_the_validation_report_quotes_are_the_codes():
    """docs/VALIDATION_REPORT.md section 6 quotes the Saturn V worked examples as this module computes them."""
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import test_loads as T
    L = T.L
    pl = [L.PointLoad(p.z_centroid, 0.0, f, p.name, "") for p, _, f in T._sat5_ground_forces()]
    moment = L.march(pl, [(4.16, "base")], 110.98)[0].moment_Nm / 1e3
    z_cm, z_gimbal = 34.5, 5.47
    forces = [(223e3, 99.95), (262e3, 90.46), (537e3, 70.0), (554e3, 8.3)]
    f_gimbal = sum(f * (z - z_cm) for f, z in forces) / (z_cm - z_gimbal)
    f_lat = sum(f for f, _ in forces) + f_gimbal
    text = _read("docs/VALIDATION_REPORT.md")
    assert f"{moment:,.0f} vs 67,860 kN·m" in text
    assert f"| {f_gimbal / 1e3:,.0f} kN |" in text and f"| {f_lat / 1e3:,.0f} kN |" in text
    assert f"| {f_lat / (T.SAT5_MASS * L.G0):.4f} |" in text
    assert f"| {math.degrees(math.asin(f_gimbal / 4 / (T.SAT5_THRUST / 5))):.2f}° |" in text


def test_every_tool_that_writes_a_data_file_refreshes_the_documents():
    for tool in ("build_validation_report", "attribute_error", "measure_accuracy_record", "measure_simulated_losses",
                 "measure_pinned_architecture", "validate_drag", "validate_cea", "validate_cea_vehicles", "validate_ascent"):
        assert "doc_tables" in _read(f"tools/{tool}.py"), tool
