"""The documentation, readable from inside the app (the Docs button, asked for 2026-12-31).

The README, the licence and every Markdown file under `docs/` travel with the desktop app, beside `MERLIN.exe`
(`tools/build_app.py` copies them), so the GUI can show them without a network or a Markdown viewer. This module
lists them, finds text in them and turns one into HTML.

The Markdown is converted here rather than by a library, because no Markdown library is a dependency and the
documents use a small part of it: headings, paragraphs, lists (nested), tables, fenced code, block quotes, rules,
links, images, code spans, bold and italic. Everything is escaped first; the one raw tag the documents use,
`<sup>`, is let back through. The `<!--v:...-->` and generated-block comments are dropped before anything else,
since they hold regular expressions full of `|` that would otherwise split table rows.

Links to another document open it in the viewer; links to a heading scroll to it; web links open in the system
browser; a link to a file that is not a document shipped with the app (a source file, a spreadsheet, a removed
document) is shown as its text, with a tooltip that says why it does not open.
"""
from __future__ import annotations
import html
import os
import posixpath
import re

from .paths import project_root

#: the folder the documents are read from: beside MERLIN.exe in the desktop app even when MERLIN_HOME points the
#: data elsewhere, since the documents travel with the app, not with the data (review round 49, X1)
DOCS_ROOT = project_root(environ={})

#: the documents outside docs/, shown first
TOP_FILES = ("README.md", "LICENSE")
#: what an image link may point at; served from docs/ only
#: no SVG: one opened on its own would run any script in it with the GUI's own origin
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}
#: how many matches a search reports per document, and how many documents
SEARCH_SNIPPETS = 3
SEARCH_MAX_DOCS = 60


class DocError(ValueError):
    """A document name that is not one of the documents shipped with MERLIN."""


def _root(root=None) -> str:
    return root or DOCS_ROOT


def doc_names(root=None) -> list:
    """Every readable document, as a path relative to the project folder with forward slashes."""
    root = _root(root)
    names = [n for n in TOP_FILES if os.path.isfile(os.path.join(root, n))]
    base = os.path.join(root, "docs")
    found = []
    for here, dirs, files in os.walk(base):
        dirs.sort()
        for f in sorted(files):
            if f.lower().endswith(".md"):
                found.append(os.path.relpath(os.path.join(here, f), root).replace(os.sep, "/"))
    # docs/ itself before its subfolders, so the KSP flight logs do not sit between the main documents
    found.sort(key=lambda n: (n.count("/"), n.lower()))
    return names + found


def _check(name: str, root=None) -> str:
    """The file a document name stands for; refuses anything that is not in the list."""
    name = (name or "").replace("\\", "/")
    if name not in doc_names(root):
        raise DocError(f"'{name}' is not one of MERLIN's documents: open one from the list on the left")
    return os.path.join(_root(root), *name.split("/"))


def _read(name: str, root=None) -> str:
    with open(_check(name, root), encoding="utf-8", errors="replace", newline="") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def _strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def _title(name: str, text: str) -> str:
    m = re.search(r"^#\s+(.+?)\s*#*\s*$", _strip_comments(text), flags=re.M)
    if name == "LICENSE":
        return "Licence"
    return _plain(m.group(1)) if m else posixpath.basename(name)


def _group(name: str) -> str:
    if name in TOP_FILES or name == "docs/USER_MANUAL.md":
        return "Start here"
    if name.count("/") > 1:
        return "KSP flights"
    if name.endswith("_DATA.md"):
        return "Measured data (generated)"
    return "Documentation"


def doc_list(root=None) -> list:
    """[{name, title, group}] for the viewer's list, the README and the User Manual first."""
    out = []
    for n in doc_names(root):
        try:
            t = _title(n, _read(n, root))
        except OSError:
            continue
        out.append({"name": n, "title": t, "group": _group(n)})
    first = {"README.md": 0, "docs/USER_MANUAL.md": 1}
    out.sort(key=lambda d: (["Start here", "Documentation", "Measured data (generated)", "KSP flights"]
                            .index(d["group"]), first.get(d["name"], 9)))
    return out


# --- search -----------------------------------------------------------------------------------------------------

def search(query: str, root=None) -> dict:
    """Documents holding every word of the query (case ignored), each with its first few lines that match."""
    words = [w for w in (query or "").lower().split() if w]
    if not words:
        return {"query": query or "", "hits": []}
    hits = []
    for d in doc_list(root):
        raw = _strip_comments(_read(d["name"], root)).split("\n")
        lines = [_snippet(ln) for ln in raw]
        low = "\n".join(lines).lower()
        if not all(w in low for w in words):
            continue
        # lines holding every word first, then lines holding any of them
        every = [i for i, ln in enumerate(lines) if ln.strip() and all(w in ln.lower() for w in words)]
        some = [i for i, ln in enumerate(lines) if ln.strip() and i not in every
                and any(w in ln.lower() for w in words)]
        anchors = _section_ids(raw)
        snips = [{"line": i + 1, "text": lines[i].strip()[:220], "anchor": anchors[i]}
                 for i in sorted((every + some)[:SEARCH_SNIPPETS])]
        # the count is of lines that hold every word, not of each word's hits added up: by that the changelog,
        # the longest document, came first for nearly any search (review round 49, S3). A title holding the words
        # ranks first.
        in_title = all(w in d["title"].lower() for w in words)
        hits.append(dict(d, count=len(every), lines_any=len(every) + len(some), snippets=snips, in_title=in_title))
    hits.sort(key=lambda h: (not h["in_title"], -h["count"], -h["lines_any"]))
    return {"query": query, "hits": hits[:SEARCH_MAX_DOCS], "more": max(0, len(hits) - SEARCH_MAX_DOCS)}


def _section_ids(lines: list) -> list:
    """For each line, the id of the heading it sits under, so a search result can scroll to its section.

    A `#` line inside a fenced code block is a comment, not a heading: counted as one, 164 of the manual's lines
    pointed at sections that do not exist (review round 49, S1).
    """
    seen, last, fence, out = {}, "", None, []
    for ln in lines:
        m = _FENCE.match(ln)
        if m and (fence is None or ln.strip().startswith(fence)):
            fence = m.group(2) if fence is None else None
        elif fence is None:
            h = _HEAD.match(ln)
            if h:
                last = _unique(slug(h.group(2)), seen)
        out.append(last)
    return out


def _snippet(line: str) -> str:
    """A line as a search result shows it: no list, quote or heading marker, no emphasis, table cells apart."""
    t = _plain(line)
    t = re.sub(r"^\s*(?:[-*+]|\d{1,3}[.)]|>+|#{1,6})\s+", "", t)
    if t.strip().startswith("|"):
        t = t.replace("\\|", "\x01")              # an escaped pipe is text in its cell (review round 50)
        t = " · ".join(c.strip() for c in t.strip().strip("|").split("|") if c.strip()).replace("\x01", "|")
    return re.sub(r"(?<!\w)[*_]+|[*_]+(?!\w)", "", t).replace("\\", "")


# --- Markdown to HTML -------------------------------------------------------------------------------------------

def slug(text: str) -> str:
    """GitHub's heading id: lower case, punctuation dropped, spaces to hyphens (the manual's contents use these)."""
    t = _plain(text).lower()
    t = re.sub(r"[^\w\- ]", "", t)
    return t.replace(" ", "-")


def _unique(s: str, seen: dict) -> str:
    if s in seen:
        seen[s] += 1
        return f"{s}-{seen[s]}"
    seen[s] = 0
    return s


def _plain(text: str) -> str:
    """Markdown inline text reduced to what it reads as: link text, no markers."""
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    return t.replace("**", "").replace("`", "").replace("__", "")


def render(name: str, root=None) -> dict:
    """{name, title, html} for one document. The licence, being plain text, is shown as it is."""
    name = (name or "").replace("\\", "/")     # the name the links resolve against (review round 49, N1)
    text = _read(name, root)
    if not name.lower().endswith(".md"):
        return {"name": name, "title": _title(name, text),
                "html": f'<pre class="plain">{html.escape(text)}</pre>'}
    r = _Renderer(name, root)
    return {"name": name, "title": _title(name, text), "html": r.blocks(_strip_comments(text).split("\n"))}


_FENCE = re.compile(r"^(\s*)(```|~~~)\s*([\w+-]*)\s*$")
_HEAD = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,3}[.)])\s+(.*)$")
_TSEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


class _Renderer:
    def __init__(self, name: str, root=None):
        self.name = name
        self.root = root
        self.here = posixpath.dirname(name)
        self.known = set(doc_names(root))
        self.seen = {}
        self.keep = []                     # placeholders, shared by a link's label and its line

    # blocks
    def blocks(self, lines: list) -> str:
        out, i, n = [], 0, len(lines)
        while i < n:
            ln = lines[i]
            if not ln.strip():
                i += 1
                continue
            m = _FENCE.match(ln)
            if m:
                j = i + 1
                while j < n and not (lines[j].strip().startswith(m.group(2)) and not lines[j].strip()[3:].strip()):
                    j += 1
                ind = len(m.group(1))
                body = "\n".join(x[ind:] if x[:ind].strip() == "" else x for x in lines[i + 1:j])
                lang = f' data-lang="{html.escape(m.group(3))}"' if m.group(3) else ""
                out.append(f"<pre{lang}><code>{html.escape(body)}</code></pre>")
                i = j + 1
                continue
            m = _HEAD.match(ln)
            if m:
                k = len(m.group(1))
                hid = _unique(slug(m.group(2)), self.seen)
                # prefixed: the document sits inside the GUI's page, whose own ids ("inputs", "name") it must not shadow
                out.append(f'<h{k} id="doc-{html.escape(hid)}">{self.inline(m.group(2))}</h{k}>')
                i += 1
                continue
            if _RULE.match(ln):
                out.append("<hr>")
                i += 1
                continue
            if ln.lstrip().startswith("|") and i + 1 < n and _TSEP.match(lines[i + 1]):
                j = i + 2
                while j < n and lines[j].strip().startswith("|"):
                    j += 1
                out.append(self.table(lines[i], lines[i + 1], lines[i + 2:j]))
                i = j
                continue
            if ln.lstrip().startswith(">"):
                j = i
                quoted = []
                while j < n and lines[j].strip() and (lines[j].lstrip().startswith(">") or quoted):
                    s = lines[j].lstrip()
                    if s.startswith(">"):
                        s = s[1:]
                        if s.startswith(" "):
                            s = s[1:]
                    quoted.append(s)
                    j += 1
                out.append(f"<blockquote>{self.blocks(quoted)}</blockquote>")
                i = j
                continue
            if _ITEM.match(ln):
                j = i + 1
                while j < n:
                    x = lines[j]
                    if not x.strip():
                        # a blank line ends the list unless the next line carries on the list
                        nxt = lines[j + 1] if j + 1 < n else ""
                        if nxt.strip() and (_ITEM.match(nxt) or nxt.startswith("  ")):
                            j += 1
                            continue
                        break
                    if _HEAD.match(x) or _FENCE.match(x) and not x.startswith("  ") or x.lstrip().startswith("|"):
                        break
                    j += 1
                out.append(self.list_(lines[i:j]))
                i = j
                continue
            if re.match(r"^( {4}|\t)", ln):
                # a block indented by four spaces is code, as on GitHub: three formulas ran into the text
                # around them (review round 49, M1)
                j = i
                while j < n and (re.match(r"^( {4}|\t)", lines[j]) or not lines[j].strip()
                                 and j + 1 < n and re.match(r"^( {4}|\t)", lines[j + 1])):
                    j += 1
                body = "\n".join(x[4:] if x.startswith("    ") else x[1:] if x.startswith("\t") else x
                                 for x in lines[i:j])
                out.append(f"<pre><code>{html.escape(body)}</code></pre>")
                i = j
                continue
            j = i + 1
            while j < n and lines[j].strip() and not (_HEAD.match(lines[j]) or _FENCE.match(lines[j])
                                                      or _RULE.match(lines[j]) or _ITEM.match(lines[j])
                                                      or lines[j].lstrip().startswith(("|", ">"))):
                j += 1
            out.append(f"<p>{self.inline(' '.join(x.strip() for x in lines[i:j]))}</p>")
            i = j
        return "\n".join(out)

    def list_(self, lines: list) -> str:
        first = _ITEM.match(lines[0])
        base = len(first.group(1))
        ordered = first.group(2)[0].isdigit()
        items, cur = [], None
        for ln in lines:
            m = _ITEM.match(ln)
            if m and len(m.group(1)) <= base + 1:
                cur = [m.group(3)]
                items.append(cur)
            elif cur is not None:
                # continuation or a nested block: drop the item's own indent
                cut = min(len(ln) - len(ln.lstrip()), base + 2) if ln.strip() else 0
                cur.append(ln[cut:] if ln.strip() else "")
        tag = "ol" if ordered else "ul"
        start = ""
        if ordered:
            num = int(re.match(r"\d+", first.group(2)).group(0))
            start = f' start="{num}"' if num != 1 else ""
        parts = []
        for it in items:
            head, rest = [it[0]], []
            k = 1
            while k < len(it) and it[k].strip() and not _ITEM.match(it[k]) and not _FENCE.match(it[k]):
                head.append(it[k].strip())
                k += 1
            rest = it[k:]
            body = self.inline(" ".join(head))
            if any(x.strip() for x in rest):
                body += self.blocks(rest)
            parts.append(f"<li>{body}</li>")
        return f"<{tag}{start}>" + "".join(parts) + f"</{tag}>"

    @staticmethod
    def _cells(row: str) -> list:
        s = row.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|") and not s.endswith("\\|"):
            s = s[:-1]
        cells, cur, k = [], "", 0
        while k < len(s):
            c = s[k]
            if c == "\\" and k + 1 < len(s) and s[k + 1] == "|":
                cur += "|"
                k += 2
                continue
            if c == "`":                       # a | inside a code span does not split the row
                end = s.find("`", k + 1)
                if end > k:
                    cur += s[k:end + 1]
                    k = end + 1
                    continue
            if c == "|":
                cells.append(cur)
                cur = ""
            else:
                cur += c
            k += 1
        cells.append(cur)
        return [c.strip() for c in cells]

    def table(self, head: str, sep: str, rows: list) -> str:
        aligns = []
        for c in self._cells(sep):
            a = "center" if c.startswith(":") and c.endswith(":") else "right" if c.endswith(":") else ""
            aligns.append(f' style="text-align:{a}"' if a else "")
        hc = self._cells(head)
        out = ["<div class=\"tw\"><table><thead><tr>"]
        out += [f"<th{aligns[k] if k < len(aligns) else ''}>{self.inline(c)}</th>" for k, c in enumerate(hc)]
        out.append("</tr></thead><tbody>")
        for r in rows:
            out.append("<tr>" + "".join(f"<td{aligns[k] if k < len(aligns) else ''}>{self.inline(c)}</td>"
                                        for k, c in enumerate(self._cells(r))) + "</tr>")
        out.append("</tbody></table></div>")
        return "".join(out)

    # inline
    def inline(self, text: str) -> str:
        keep = self.keep

        def stash(s: str) -> str:
            keep.append(s)
            return f"\x00{len(keep) - 1}\x00"

        t = re.sub(r"(`+)(.+?)\1", lambda m: stash(f"<code>{html.escape(m.group(2).strip())}</code>"), text)
        # a backslash escape shows its character alone, as on GitHub (review round 49, M2)
        t = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|<>~])", lambda m: stash(html.escape(m.group(1))), t)
        t = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", lambda m: stash(self.image(m.group(1), m.group(2))), t)
        t = re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)",
                   lambda m: stash(self.link(m.group(1), m.group(2))), t)
        t = re.sub(r"<(https?://[^>\s]+)>", lambda m: stash(self.link(m.group(1), m.group(1))), t)
        t = html.escape(t, quote=False)
        t = re.sub(r"&lt;(/?)sup&gt;", r"<\1sup>", t)
        t = re.sub(r"&lt;br\s*/?&gt;", "<br>", t)
        t = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<![\w_])__(?=\S)(.+?)(?<=\S)__(?![\w_])", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", t)
        t = re.sub(r"(?<![\w_])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])", r"<em>\1</em>", t)
        t = re.sub(r"~~(.+?)~~", r"<del>\1</del>", t)
        while "\x00" in t:
            t2 = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], t)
            if t2 == t:
                break
            t = t2
        return t

    def _resolve(self, target: str) -> str:
        return posixpath.normpath(posixpath.join(self.here, target)) if self.here else posixpath.normpath(target)

    def link(self, label: str, target: str) -> str:
        inner = self.inline(label)
        if re.match(r"^(https?|mailto):", target):
            return f'<a href="{html.escape(target)}" target="_blank" rel="noopener" title="{html.escape(target)}">{inner}</a>'
        if target.startswith("#"):
            return f'<a href="#" data-anchor="{html.escape(target[1:])}">{inner}</a>'
        path, _, frag = target.partition("#")
        doc = self._resolve(path)
        if doc in self.known:
            return (f'<a href="#" data-doc="{html.escape(doc)}" data-anchor="{html.escape(frag)}" '
                    f'title="Open {html.escape(doc)}">{inner}</a>')
        if path.startswith("../../") and self.name == "README.md":
            why = "is a page of MERLIN's repository on GitHub; the README links to it when read there"
        elif doc.lower().endswith(".md"):
            why = "is not one of the documents shipped with MERLIN (it was removed or is not part of the app)"
        elif os.path.exists(os.path.join(_root(self.root), *doc.split("/"))):
            why = "is a file in MERLIN's folder, not a document: open it from there"
        else:
            why = "is a file of the project that is not shipped with the app"
        return f'<span class="nolink" title="{html.escape(doc)} {why}">{inner}</span>'

    def image(self, alt: str, target: str) -> str:
        if re.match(r"^https?:", target):
            return f'<span class="nolink" title="A picture on the web: {html.escape(target)}">[{html.escape(alt)}]</span>'
        path = self._resolve(target)
        return (f'<img alt="{html.escape(alt)}" loading="lazy" '
                f'src="/api/doc_file?name={html.escape(_q(path))}">')


def _q(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="/")


def image_file(name: str, root=None):
    """(bytes, content type) of a picture under docs/, or DocError."""
    name = (name or "").replace("\\", "/")
    ext = os.path.splitext(name)[1].lower()
    base = os.path.realpath(os.path.join(_root(root), "docs"))
    full = os.path.realpath(os.path.join(_root(root), *name.split("/")))
    if ext not in IMAGE_TYPES or not full.startswith(base + os.sep) or not os.path.isfile(full):
        raise DocError(f"'{name}' is not a picture in MERLIN's docs folder")
    with open(full, "rb") as f:
        return f.read(), IMAGE_TYPES[ext]
