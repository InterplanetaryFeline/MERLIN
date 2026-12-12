"""The vehicle poster: an A4 engineering summary sheet of the sized design (the GUI's Vehicle Poster tab).

    data          collect the content from the sized result and the analyses that ran with it
    text          number formatting and the sentences (mission paragraph, subtitle)
    illustration  the side elevation, to scale, from schematic_2d's outline
    plots         the capability and ascent plots, drawn by the result tabs' own chart functions
    layout        the A4 page: blocks, typography, themes
    export        PDF and SVG output, and the layout check (nothing off the page or out of its block)

Poster options (title, description, theme, blocks, plot choices) change the page only; they never touch the
design or the result.
"""
from __future__ import annotations

from . import data, export, layout, plots  # noqa: F401

THEMES = layout.THEMES
BLOCKS = layout.BLOCKS
CAPABILITY_KINDS = plots.CAPABILITY_KINDS
TRAJECTORY_KINDS = plots.TRAJECTORY_KINDS
NEEDS = ("trajectory", "performance")        # the analyses the poster's plots come from


def build(res, extras=None, design_path=None, overrides=None, options=None, version="", rel_design=None,
          generated=None, tried=()):
    """(figure, PosterData) for a sized result."""
    d = data.collect(res, extras, design_path, overrides, version=version, rel_design=rel_design, tried=tried)
    return layout.build(d, res, options, generated=generated), d


def render(res, fmt="pdf", **kw) -> bytes:
    """The poster as PDF or SVG bytes."""
    fig, d = build(res, **kw)
    meta = {"Title": f"{d.name} - vehicle poster", "Creator": f"MERLIN {d.version}",
            "Subject": "Launch vehicle conceptual design summary", "Author": f"MERLIN {d.version}"}
    return export.to_bytes(fig, fmt, metadata=meta)


def options_schema() -> dict:
    """What the GUI offers: themes, blocks and plot kinds, with their labels."""
    return {"themes": [{"key": k, "label": v["label"]} for k, v in THEMES.items()],
            "blocks": [{"key": k, "label": v} for k, v in BLOCKS.items()],
            "capability": [{"key": k, "label": v} for k, v in CAPABILITY_KINDS.items()],
            "trajectory": [{"key": k, "label": v} for k, v in TRAJECTORY_KINDS.items()],
            "defaults": layout.DEFAULTS}
