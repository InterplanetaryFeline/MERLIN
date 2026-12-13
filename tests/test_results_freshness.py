"""The Results tab says when the inputs have changed since the last Size vehicle.

Asked for 2026-12-13: "Results tab should say in a visible spot whether changes have been made since last time size
vehicle has been pressed, so that user sees if it corresponds to the newest data input". The page keeps the inputs each
successful Size sized - after it wrote back what the sizing chose (the optimised split, the shared engines), so a Size is
never out of date with itself - and compares every edit against them. Checked in the browser: a fresh Size shows
nothing, changing the payload turns the Results button amber ("Results (out of date)") and puts a banner naming the
change on top of every results tab, and the banner's own Size vehicle button clears both.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _page():
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        return fh.read()


def test_each_size_records_what_it_sized_after_the_write_backs():
    page = _page()
    at = page.index("S.sized = {path: S.path, o: JSON.parse(JSON.stringify(S.overrides))};")
    # after the optimised split and the shared engines are written back, so a fresh Size is never "changed"
    assert page.index("if (r.engine_match) { applyShare(r.engine_match);") < at
    assert "S.res = null; S.sized = null; markStale();" in page            # opening another design resets it


def test_every_edit_is_compared_and_the_results_say_so_first():
    page = _page()
    assert "function countOverrides() {\n  markStale();" in page           # every edit goes through countOverrides
    assert 'btn.textContent = ch.length ? "Results (out of date)" : "Results";' in page
    assert "const stale = staleBanner();\n  if (stale) v.append(stale);" in page
    assert "These results are from the last Size vehicle" in page
    assert 'el("button", {class: "primary", text: "Size vehicle", style: "margin-left:8px", onclick: () => size()})' in page
