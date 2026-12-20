"""Write the poster out, and check it.

The PDF is matplotlib's own vector output: text, the drawing and the plots stay vector, and the font (DejaVu
Sans, which ships with matplotlib, so every machine renders the same page) is embedded as TrueType. The preview
in the GUI is the same figure written as SVG with the text as outlines, so what is on screen is the printed page.
"""
from __future__ import annotations

import io
import re

import matplotlib

#: no hinting: check_layout measures the lettering with the screen renderer, which from matplotlib 3.11 rounds hinted glyphs
#: to whole pixels, up to 7 % wider than the PDF and SVG print them (the v1.8.0 release build, 2026-12-20)
RC = {"font.family": "DejaVu Sans", "pdf.fonttype": 42, "svg.fonttype": "path", "axes.unicode_minus": True,
      "pdf.compression": 6, "svg.hashsalt": "merlin-poster", "text.hinting": "none"}
PT_PER_MM = 72.0 / 25.4


def to_bytes(fig, fmt: str, metadata: dict | None = None) -> bytes:
    """The figure as 'pdf' or 'svg' bytes, at its own size (no tight cropping: the page is the page)."""
    buf = io.BytesIO()
    with matplotlib.rc_context(RC):
        meta = dict(metadata or {})
        if fmt == "svg":
            meta = {k: v for k, v in meta.items() if k in ("Title", "Creator", "Description")}
        fig.savefig(buf, format=fmt, facecolor="white", metadata=meta or None)
    return buf.getvalue()


def pdf_page_sizes(pdf: bytes) -> list:
    """The MediaBox of every page in a PDF, in millimetres, read from the file itself."""
    out = []
    for m in re.finditer(rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", pdf):
        x0, y0, x1, y1 = (float(v) for v in m.groups())
        out.append(((x1 - x0) / PT_PER_MM, (y1 - y0) / PT_PER_MM))
    return out


def pdf_page_count(pdf: bytes) -> int:
    m = re.search(rb"/Type\s*/Pages\b.*?/Count\s+(\d+)", pdf, re.S)
    return int(m.group(1)) if m else len(re.findall(rb"/Type\s*/Page\b(?!s)", pdf))


def _texts(ax):
    """Every piece of lettering an axes shows: its texts and annotations, titles, labels, ticks and legend."""
    out = list(ax.texts)
    out += [ax.title, ax._left_title, ax._right_title]
    if ax.axison:                                   # an axes switched off draws no labels or ticks
        out += [ax.xaxis.label, ax.yaxis.label]
        out += [t for t in ax.get_xticklabels() + ax.get_yticklabels()]
    leg = ax.get_legend()
    if leg is not None:
        out += list(leg.get_texts())
    return [t for t in out if t.get_visible() and t.get_text().strip()]


def check_layout(fig, tol_mm: float = 0.3) -> list:
    """Problems with the laid-out page: lettering outside the page or outside the block it belongs to, and blocks
    that overlap. An empty list means every word is on the page and inside its own block.

    Tick labels outside an axes' visible range are not drawn, so they are left out."""
    canvas = fig.canvas
    if canvas is None or not hasattr(canvas, "get_renderer"):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        canvas = FigureCanvasAgg(fig)
    with matplotlib.rc_context(RC):
        canvas.draw()
        r = canvas.get_renderer()
    W_px, H_px = fig.bbox.width, fig.bbox.height
    W_mm = fig.get_figwidth() * 25.4
    px = W_px / W_mm
    tol = tol_mm * px
    problems = []

    def inside(bb, x0, y0, x1, y1):
        return bb.x0 >= x0 - tol and bb.x1 <= x1 + tol and bb.y0 >= y0 - tol and bb.y1 <= y1 + tol

    for ax in fig.axes:
        name, (bx, by, bw, bh) = getattr(ax, "_poster_block", ("?", (0, 0, W_mm, fig.get_figheight() * 25.4)))
        x0, x1 = bx * px, (bx + bw) * px
        y1, y0 = H_px - by * px, H_px - (by + bh) * px
        xl, yl = ax.get_xlim(), ax.get_ylim()
        for t in _texts(ax):
            if t in ax.get_xticklabels() + ax.get_yticklabels():
                pos = t.get_position()
                lim = xl if t in ax.get_xticklabels() else yl
                v = pos[0] if t in ax.get_xticklabels() else pos[1]
                if not (min(lim) - 1e-9 <= v <= max(lim) + 1e-9):
                    continue
            bb = t.get_window_extent(r)
            if not inside(bb, 0, 0, W_px, H_px):
                problems.append(f"'{t.get_text()[:40]}' runs off the page ({name})")
            elif not inside(bb, x0, y0, x1, y1):
                problems.append(f"'{t.get_text()[:40]}' leaves its block '{name}'")
    blocks = getattr(fig, "_poster_blocks", [])
    for i, a in enumerate(blocks):
        for b in blocks[i + 1:]:
            ax0, ay0, aw, ah = a["rect"]
            bx0, by0, bw_, bh_ = b["rect"]
            if ax0 + aw - tol_mm > bx0 and bx0 + bw_ - tol_mm > ax0 and ay0 + ah - tol_mm > by0 and \
                    by0 + bh_ - tol_mm > ay0:
                problems.append(f"blocks '{a['name']}' and '{b['name']}' overlap")
    return problems
