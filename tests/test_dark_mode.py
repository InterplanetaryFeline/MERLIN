"""Dark mode for the GUI and the desktop app.

Asked for 2026-12-14. The header has a theme switch (System / Light / Dark); System follows Windows' own setting. The
desktop window (pywebview, private mode) keeps no browser storage between launches, so the choice is kept by the
server in `designs/gui_settings.json` and written into the page as it is served, so the window opens in it with no
white flash. The application is dark; the drawings and charts stay on white, like sheets on a dark desk. Checked in the
browser: every Configure tab, the Stages table, the Summary, Stages and Trajectory tabs, and the Analyses dialog.
"""
import json
import os
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _page():
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        return fh.read()


def test_the_theme_is_kept_between_starts_and_only_known_values_are():
    from launch_vehicle import webgui
    from launch_vehicle.config_io import ConfigError
    path = os.path.join(tempfile.mkdtemp(), "gui_settings.json")
    assert webgui.gui_settings(path) == {"theme": "system"}                 # no file: the default
    assert webgui.save_gui_settings({"theme": "dark"}, path) == {"theme": "dark"}
    assert webgui.gui_settings(path)["theme"] == "dark"
    try:
        webgui.save_gui_settings({"theme": "pink"}, path)
    except ConfigError:
        pass
    else:
        raise AssertionError("an unknown theme should be refused, not stored")
    assert webgui.gui_settings(path)["theme"] == "dark"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"theme": "pink", "other": 1}, fh)                       # a hand-edited file falls back
    assert webgui.gui_settings(path) == {"theme": "system"}


def test_the_page_is_served_in_the_saved_theme():
    from launch_vehicle import webgui
    page = webgui.index_page({"theme": "dark"})
    assert b'<html lang="en" data-theme-pref="dark">' in page
    assert page.count(b"data-theme-pref=") == 1
    from launch_vehicle.paths import GUI_SETTINGS_PATH
    assert GUI_SETTINGS_PATH.replace("\\", "/").endswith("designs/gui_settings.json")


def test_the_page_has_the_switch_the_early_theme_and_a_dark_palette():
    page = _page()
    # a sun/moon button (asked for 2026-12-14), not a dropdown: the moon in light mode, the sun in dark
    assert '<button class="ghost" id="themeBtn"' in page and "themeSel" not in page
    assert 'b.textContent = dark ? "\\u2600" : "\\u263E";' in page
    # applied in <head>, before the body paints
    assert page.index("document.documentElement.dataset.theme = themeResolve(") < page.index("<body")
    assert 'html[data-theme="dark"]{color-scheme:dark;' in page
    assert '$("#themeBtn").onclick' in page and '"/api/settings"' in page
    # the light theme is the one there was: its palette is unchanged
    assert "--ink:#16202b; --muted:#5f6e7d; --line:#d6dce2; --hair:#eaeef2;" in page
    assert "--accent:#1f3864; --accent2:#2b5fa8; --desk:#e9edf1; --paper:#fff;" in page
    # the accent used as text has its own variable, which the dark theme lightens; the navy would vanish on dark
    assert "color:var(--accent)" not in page


def test_figures_and_drawings_are_darkened_on_screen_but_not_the_poster():
    """Asked for 2026-12-14: "plots and drawings should also have their dark mode applied or they burn the eyes". The
    figures are pictures the server draws, so they are inverted on screen with their hues turned back; the preview, the
    page's own charts and the report frame likewise. The poster preview keeps the colours being chosen for it."""
    page = _page()
    rule = ('html[data-theme="dark"] img.fig,html[data-theme="dark"] #preview svg,html[data-theme="dark"] #view svg,\n'
            'html[data-theme="dark"] #view iframe{filter:invert(.9) hue-rotate(180deg)}')
    assert rule in page.replace("\r\n", "\n")
    assert 'el("img", {id: "pimg"' in page and "#pimg" not in page.split("</style>")[0]   # the poster is not in it


def test_the_add_your_own_button_is_visible_on_the_light_panels():
    """Reported 2026-12-14: "+ own" beside the propellant combination, fuel and oxidiser dropdowns was invisible in light
    mode. It used the header's ghost style - white on transparent - on a white panel, and showed only once dark mode
    made the panel dark. It has its own style now, coloured from the panel's accent, and no input-panel button borrows
    the header's style."""
    page = _page()
    assert 'el("button", {class: "addown",' in page
    assert "button.addown{" in page and "color:var(--accent2)" in page.split("button.addown{", 1)[1].split("}", 1)[0]
    script = page.split("<script>", 2)[2]                   # the page's code, after the theme script in <head>
    assert 'class: "ghost"' not in script, "the ghost style is the header's (white on dark blue)"
