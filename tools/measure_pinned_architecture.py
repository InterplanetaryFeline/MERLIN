"""The pinned-architecture trade (method M102) against the two families that publish a payload for several counts of
one core: Delta II with 3, 4 and 9 GEM-40s, and Ariane 6 with 2 and 4 P120Cs.

    python tools/measure_pinned_architecture.py      # writes docs/PINNED_ARCHITECTURE_DATA.md (under a minute)

docs/ACCURACY.md section 6b.5 and docs/USER_MANUAL.md show it through tools/doc_tables.py. Each design is sized at its own
split, as the sizing loop gives it, then pinned: its stages and strap-on unit held, only the count of strap-ons changed.
"""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle import architecture as A                                     # noqa: E402
from launch_vehicle.config_io import load_design                                 # noqa: E402
from launch_vehicle.convergence import size_vehicle                              # noqa: E402

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
SLR = "Space Launch Report Delta II data sheet (NASA-hosted copy), 185 km x 28.5 deg"
#: (pinned case, strap-ons asked for, published payload [kg] or a case file whose payload is the published one, source)
ROWS = (("delta2_7920", "GEM-40", 3, 2800.0, SLR), ("delta2_7920", "GEM-40", 4, 3200.0, SLR),
        ("ariane64", "P120C", 2, "ariane62", "Ariane 6 User's Manual, as validation/ariane62.yaml carries it"),
        ("ariane62", "P120C", 4, "ariane64", "Ariane 6 User's Manual, as validation/ariane64.yaml carries it"))


#: the case's name as docs/ACCURACY.md writes it
TITLES = {k: v["title"].split("(")[0].strip() for k, v in
          json.load(open(os.path.join(ROOT, "config", "accuracy_record.json"), encoding="utf-8"))["vehicles"].items()}


def pinned(case):
    spec = load_design(os.path.join(ROOT, "validation", case + ".yaml"), ASSUMP)
    res = size_vehicle(spec, keep_history=False)
    return spec, A.pin(res)


def main():
    rows, fig, cache = [], {}, {}
    for case, unit, n, pub, src in ROWS:
        if case not in cache:
            cache[case] = pinned(case)
        spec, pv = cache[case]
        if isinstance(pub, str):
            pub = load_design(os.path.join(ROOT, "validation", pub + ".yaml"), ASSUMP).payload_mass_kg
        got = A.payload_for_architecture(pv, n_total=n).payload_kg
        own = spec.payload_mass_kg
        title = f"{TITLES[case]} ({pv.n_boosters} x {unit})"
        rows.append(f"| {title} | {n} x {unit} | {pub:,.0f} kg | {got:,.0f} kg | **{100 * (got / pub - 1):+.1f} %** |")
        fig[f"{case}.{n}.pinned"] = f"{got:,.0f} kg"
        fig[f"{case}.{n}.error"] = f"{100 * (got / pub - 1):+.1f} %"
        fig[f"{case}.own"] = f"{own:,.0f} kg"
        # the slope a user reads off the sweep: the larger count's payload over the smaller's
        big, small = (own, got) if n < pv.n_boosters else (got, own)
        pbig, psmall = (own, pub) if n < pv.n_boosters else (pub, own)
        fig[f"{case}.{n}.ratio.pinned"], fig[f"{case}.{n}.ratio.published"] = f"{big / small:.2f}", f"{pbig / psmall:.2f}"
    L = ["# Pinned architectures: the measurements", "",
         f"Written by `tools/measure_pinned_architecture.py` on {datetime.date.today().isoformat()}; do not edit by hand. "
         "`docs/ACCURACY.md` section 6b.5 discusses them. Each design is sized at its own split, then pinned.", "",
         "## Every count", "", "| pinned core | asked for | published | pinned answer | error |", "|---|---|---|---|---|"] \
        + rows + ["", "Sources of the published payloads: " + "; ".join(sorted({r[4] for r in ROWS})) + ".", "",
                  "## Figures", "", "| name | value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in fig.items()]
    with open(os.path.join(ROOT, "docs", "PINNED_ARCHITECTURE_DATA.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    import data_stamp                      # which code made the file (tests/test_data_stamps.py)
    _stamp = data_stamp.begin("docs/PINNED_ARCHITECTURE_DATA.md")
    rc = main()
    data_stamp.finish(_stamp, ok=rc in (None, 0), why='the tool did not finish')
    import doc_tables                      # the documents that show this data (tests/test_doc_tables.py)
    doc_tables.refresh()
