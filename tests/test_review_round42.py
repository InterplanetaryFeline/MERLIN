"""Review round 42 (review/REVIEW_42.md): Save while the file is being read, the sweep result in its fold, a comparison
saved over another, poster options that do not exist."""
import os
import tempfile
import threading
import time
from unittest import mock

from launch_vehicle import webgui

PAGE = os.path.join(webgui.STATIC, "index.html")


def _pair():
    d = tempfile.mkdtemp()
    path, tmp = os.path.join(d, "x.yaml"), os.path.join(d, "x.yaml.part")
    for p, text in ((path, "old"), (tmp, "new")):
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
    return path, tmp


def _hold(path, seconds):
    def run():
        with open(path, encoding="utf-8"):
            time.sleep(seconds)
    t = threading.Thread(target=run)
    t.start()
    time.sleep(0.05)
    return t


def test_s1_save_waits_for_a_reader_to_let_go():
    path, tmp = _pair()
    t = _hold(path, 0.5)
    webgui._replace_when_free(tmp, path)
    t.join()
    with open(path, encoding="utf-8") as fh:
        assert fh.read() == "new"
    assert not os.path.exists(tmp)


def test_s1_a_file_held_too_long_is_refused_in_words_and_the_part_file_removed():
    if os.name != "nt":
        return                                            # only Windows refuses to replace a file that is open
    path, tmp = _pair()
    t = _hold(path, 1.0)
    with mock.patch.object(webgui, "SAVE_REPLACE_WAIT_S", 0.2):
        try:
            webgui._replace_when_free(tmp, path)
            assert False, "a file held open is not replaced"
        except webgui.ConfigError as ex:
            assert "Not saved" in str(ex) and "press Save again" in str(ex)
    t.join()
    assert not os.path.exists(tmp)
    with open(path, encoding="utf-8") as fh:
        assert fh.read() == "old"


def test_g2_the_sweep_fold_stays_open_for_its_result():
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    i = page.index("Parameter sweep from a trade-study file (advanced)")
    near = page[i - 600:i]
    assert "adv.open = !!S.sweepOpen || !!S.study" in near and "S.sweepOpen = adv.open" in near


def test_n2_a_saved_comparison_is_replaced_only_when_asked():
    from launch_vehicle import compare
    d = tempfile.mkdtemp()
    with mock.patch.object(compare, "_store", lambda: d):
        compare.save("Review comparison", {"designs": ["a", "b"]})
        try:
            compare.save("Review comparison", {"designs": []})
            assert False, "the second save must ask first"
        except compare.ComparisonExists as ex:
            assert "already saved" in str(ex)
        assert compare.saved()[0]["config"]["designs"] == ["a", "b"]
        compare.save("Review comparison", {"designs": []}, replace=True)
        assert compare.saved()[0]["config"]["designs"] == []
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    assert "err.exists = !!j.exists" in page and "is already saved. Replace it?" in page


def test_n3_unknown_poster_options_are_named():
    from launch_vehicle.poster import layout
    assert layout.unknown({"theme": "navy", "page": "A4", "blocks": {"specs": False}, "title": "x"}) is None
    assert "theme is 'neon'" in layout.unknown({"theme": "neon"})
    assert "page is 'A9'" in layout.unknown({"page": "A9"})
    assert "'colour' is not a poster option" in layout.unknown({"colour": "red"})
    assert "poster block wings" in layout.unknown({"blocks": {"wings": True}})
    page = open(PAGE, encoding="utf-8").read()
    i = page.index("function posterOpts()")
    sent = page[i:i + 500]
    for k in ("title", "description", "theme", "capability", "trajectory", "annotations", "blocks"):
        assert k in layout.DEFAULTS and f"{k}:" in sent
