"""Review round 51 (2026-12-31): the CLI architecture command and closing with edits not saved."""
import os
from unittest import mock
from helpers import *                                        # noqa: F401,F403

PAGE = os.path.join("src", "launch_vehicle", "gui_static", "index.html")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def test_a1_the_cli_architecture_command_sizes_at_the_optimised_split():
    src = _read(os.path.join("src", "launch_vehicle", "main.py"))
    block = src[src.index('elif a.cmd == "architecture":'):]
    block = block[:block.index("if a.size_core:")]
    assert "optimization.apply_optimum(spec)" in block


def test_w1_the_browser_asks_before_leaving_with_unsaved_edits():
    page = _read(PAGE)
    assert 'addEventListener("beforeunload"' in page
    assert "api.set_unsaved(u)" in page


def test_w1_the_desktop_window_asks_only_when_something_is_unsaved():
    from launch_vehicle import desktop
    win = mock.Mock()
    desktop._Api().set_unsaved("")
    assert desktop._on_closing(win) is True
    win.create_confirmation_dialog.assert_not_called()
    desktop._Api().set_unsaved("2 changed values")
    win.create_confirmation_dialog.return_value = False
    assert desktop._on_closing(win) is False
    title, text = win.create_confirmation_dialog.call_args[0]
    assert "2 changed values" in text and "Close" in title
    win.create_confirmation_dialog.return_value = True
    assert desktop._on_closing(win) is True
    desktop._Api().set_unsaved("")
