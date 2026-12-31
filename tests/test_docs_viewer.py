"""The documentation viewer (the Docs button, asked for 2026-12-31).

The documents are converted from Markdown in docs_viewer.py, so what is tested is that every shipped document
converts without leaving Markdown behind, that the links between them resolve, that nothing outside the
documents can be read through it, and that the GUI and the desktop app reach it.
"""
import os
import re
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import docs_viewer as D

PAGE = os.path.join("src", "launch_vehicle", "gui_static", "index.html")


def _page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


def _all():
    return {d["name"]: D.render(d["name"])["html"] for d in D.doc_list()}


def test_every_document_is_listed_readme_and_manual_first():
    names = [d["name"] for d in D.doc_list()]
    assert names[:2] == ["README.md", "docs/USER_MANUAL.md"]
    assert "LICENSE" in names and "docs/ACCURACY.md" in names and "docs/CHANGELOG.md" in names
    on_disk = sorted(f for f in os.listdir("docs") if f.endswith(".md"))
    assert all("docs/" + f in names for f in on_disk)
    assert any(n.startswith("docs/ksp_trajectory/") for n in names)


def test_every_document_converts_with_no_markdown_left():
    for name, h in _all().items():
        text = re.sub(r"<pre.*?</pre>|<code>.*?</code>", "", h, flags=re.S)
        left = re.findall(r"\*\*|\]\(|```|\x00", text)
        assert not left, (name, left[:3])
        assert "<script" not in h.lower()


def test_links_inside_and_between_documents_resolve():
    html = _all()
    ids = {n: set(re.findall(r'id="doc-([^"]*)"', h)) for n, h in html.items()}
    broken = []
    for n, h in html.items():
        for m in re.finditer(r'<a href="#"(?: data-doc="([^"]*)")? data-anchor="([^"]*)"', h):
            doc, anchor = m.group(1) or n, m.group(2)
            assert doc in html, (n, doc)
            if anchor and anchor not in ids[doc]:
                broken.append((n, doc, anchor))
    assert not broken, broken


def test_heading_ids_follow_github_and_do_not_shadow_the_page():
    h = D.render("docs/USER_MANUAL.md")["html"]
    assert 'id="doc-7-outputs"' in h and 'id="doc-contents"' in h
    assert not re.search(r'<h\d id="(?!doc-)', h)
    assert D.slug("7.4b Estimating an engine with NASA CEA") == "74b-estimating-an-engine-with-nasa-cea"


def test_names_outside_the_documents_are_refused():
    for bad in ("../config/default_design.yaml", "config/default_design.yaml", "docs/../pyproject.toml",
                "C:/Windows/win.ini", "/etc/passwd", "docs\\..\\LICENSE.txt", "", "docs/ksp_trajectory"):
        try:
            D.render(bad)
        except D.DocError as err:
            assert "not one of MERLIN's documents" in str(err)
        else:
            raise AssertionError(f"{bad!r} was read")


def test_only_pictures_under_docs_are_served():
    data, ctype = D.image_file("docs/ksp_trajectory/VALElectron_cd.png")
    assert ctype == "image/png" and data[:4] == b"\x89PNG"
    for bad in ("docs/ACCURACY.md", "src/launch_vehicle/gui_static/favicon.png", "docs/../README.md",
                "docs/ksp_trajectory/../../src/launch_vehicle/gui_static/favicon.png", "docs/x.svg"):
        try:
            D.image_file(bad)
        except D.DocError:
            pass
        else:
            raise AssertionError(f"{bad!r} was served")


def _render_text(md, name="docs/T.md"):
    r = D._Renderer(name)
    return r.blocks(D._strip_comments(md).split("\n"))


def test_markdown_pieces_the_documents_use():
    h = _render_text("# T\n\nA **bold** and *it* and `co|de` x<sup>2</sup> <script>alert(1)</script>\n\n"
                     "| a | b |\n|---|--:|\n| 1 <!--v:re:X|\\| y \\|-->2<!--/v--> | `p|q` |\n\n"
                     "- one\n  - nested\n- two\n\n> quoted\n\n```yaml\nk: <v>\n```\n")
    assert "<strong>bold</strong>" in h and "<em>it</em>" in h and "<code>co|de</code>" in h
    assert "x<sup>2</sup>" in h and "&lt;script&gt;" in h
    # the generated-value comment is gone, so its | did not split the row
    assert "<td>1 2</td>" in h and '<td style="text-align:right"><code>p|q</code></td>' in h
    assert "<li>one<ul><li>nested</li></ul></li><li>two</li>" in h
    assert "<blockquote><p>quoted</p></blockquote>" in h
    assert '<pre data-lang="yaml"><code>k: &lt;v&gt;</code></pre>' in h


def test_link_kinds():
    h = _render_text("[a](ACCURACY.md#why) [b](https://example.org) [c](#t) [d](ROADMAP.md) "
                     "[e](../outputs/engineering_method_register.xlsx)")
    assert 'data-doc="docs/ACCURACY.md" data-anchor="why"' in h
    assert 'href="https://example.org" target="_blank"' in h
    assert '<a href="#" data-anchor="t">' in h
    assert 'class="nolink" title="docs/ROADMAP.md is not one of the documents' in h
    assert "is a file in MERLIN's folder" in h


def test_search_finds_every_word_and_points_at_a_section():
    s = D.search("burnout acceleration")
    assert s["hits"] and all(h["lines_any"] > 0 for h in s["hits"])   # count: lines with every word, may be 0
    top = s["hits"][0]
    assert top["snippets"] and "line" in top["snippets"][0]
    assert D.search("")["hits"] == []
    assert D.search("zzqqxx-not-a-word")["hits"] == []


def test_the_licence_is_shown_as_plain_text():
    r = D.render("LICENSE")
    assert r["title"] == "Licence" and r["html"].startswith('<pre class="plain">')


def test_the_gui_has_the_docs_button_and_viewer():
    p = _page()
    assert 'id="docsBtn"' in p and "<svg" in p.split('id="docsBtn"')[1][:200]
    assert 'id="dlgDocs"' in p and 'id="docFind"' in p and 'id="docBack"' in p
    for route in ("/api/docs", "/api/doc?name=", "/api/docs_search?q="):
        assert route in p
    with open(os.path.join("src", "launch_vehicle", "webgui.py"), encoding="utf-8") as f:
        w = f.read()
    for route in ("/api/docs", "/api/doc", "/api/docs_search", "/api/doc_file"):
        assert f'"{route}"' in w


def test_the_desktop_app_ships_the_documents():
    with open(os.path.join("tools", "build_app.py"), encoding="utf-8") as f:
        b = f.read()
    files = re.search(r"DATA_FILES = \[(.*?)\]", b, flags=re.S).group(1)
    for need in ('"docs"', '"README.md"', '"LICENSE"'):
        assert need in files


# --- review round 49 ---------------------------------------------------------------------------------------------

def test_r49_s1_code_comments_are_not_sections():
    ids = D._section_ids(["# Top", "```yaml", "# a comment", "x: 1", "```", "text"])
    assert ids == ["top", "top", "top", "top", "top", "top"]
    hits = D.search("size-core")["hits"]
    man = [h for h in hits if h["name"] == "docs/USER_MANUAL.md"][0]
    real = set(re.findall(r'id="doc-([^"]*)"', D.render("docs/USER_MANUAL.md")["html"]))
    assert all(s["anchor"] in real for s in man["snippets"])


def test_r49_s2_s3_snippets_are_plain_and_counted_by_line():
    assert D._snippet("- *Still open:* the **fix**") == "Still open: the fix"
    assert D._snippet("| a | b c |") == "a · b c"
    assert D._snippet("mission.payload_mass_kg is set") == "mission.payload_mass_kg is set"
    for h in D.search("payload fraction")["hits"]:
        assert h["count"] <= h["lines_any"]


def test_r49_m1_indented_code_and_m2_escapes():
    h = _render_text("Text:\n\n    a = b | c\n    d = e\n\nmore \\|x\\| and \\*y\\*")
    assert "<pre><code>a = b | c\nd = e</code></pre>" in h
    assert "more |x| and *y*" in h


def test_r49_n1_backslash_names_resolve_links_as_forward_slashes():
    a = D.render("docs\\USER_MANUAL.md")
    assert a["name"] == "docs/USER_MANUAL.md"
    assert a["html"] == D.render("docs/USER_MANUAL.md")["html"]


def test_r49_x1_documents_come_from_beside_the_exe_not_merlin_home():
    from launch_vehicle.paths import project_root
    exe = os.path.join("C:\\", "Apps", "MERLIN", "MERLIN.exe")
    assert project_root(True, exe, {}) == os.path.dirname(os.path.abspath(exe))
    with open(os.path.join("src", "launch_vehicle", "docs_viewer.py"), encoding="utf-8") as f:
        assert "DOCS_ROOT = project_root(environ={})" in f.read()
    p = _page()
    assert "The documentation could not be opened" in p
    assert p.index('$("#dlgDocs").showModal();\n  try {') > 0


def test_r49_v1_c1_viewer_table_headers_and_selection_are_legible():
    p = _page()
    assert "#docBody th{background:var(--hair);color:var(--ink)" in p
    assert 'html[data-theme="dark"] #docList button.on{background:#2b5fa8}' in p


def test_r49_o1_a_misspelt_sweep_path_is_refused_before_sizing():
    from launch_vehicle import studies as S
    try:
        S.run_trade_study({"trade_study": {"design": "config/default_design.yaml", "mode": "grid",
                                           "sweep": [{"path": "mission.payload_mas_kg", "values": [1, 2]}]}})
    except ValueError as err:
        assert "mission.payload_mas_kg" in str(err) and "spelling" in str(err)
    else:
        raise AssertionError("a misspelt path ran")
