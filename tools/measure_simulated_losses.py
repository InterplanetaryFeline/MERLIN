"""Lift-off mass errors of the 24 validation vehicles, sized with Edberg & Costa's loss method and with simulated losses (M109).

Writes docs/SIMULATED_LOSSES_DATA.md, which docs/ASCENT.md section 5 shows (tools/doc_tables.py):
    python tools/measure_simulated_losses.py [processes]
"""
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import validate_ascent as V                                                      # noqa: E402
from launch_vehicle.config_io import load_design                                 # noqa: E402
from launch_vehicle.convergence import size_vehicle                              # noqa: E402
from launch_vehicle.optimization import optimize_dv_split                        # noqa: E402
from launch_vehicle import trajectory as tj                                      # noqa: E402

COLUMNS = ("own", "simulated", "own_opt", "simulated_opt")
#: what each sized vehicle does when it is flown (trajectory.orbit_check). Added 2026-12-11: a split optimised on
#: Edberg & Costa's loss regression can close the delta-v budget and still not reach orbit
FLIES = {"reached": "yes", "short": "short", "suborbital": "no", "no_ascent": "no"}


def flies(r) -> str:
    oc = tj.orbit_check(r)
    return "?" if oc is None else FLIES.get(oc["verdict"], oc["verdict"])


def reason(ex) -> str:
    s = str(ex)
    if "ascent of this vehicle does not close" in s or "both sizes and flies" in s:
        return "no split sizes and flies" if "both sizes" in s else "ascent does not close"
    if "do not settle" in s:
        return "losses run away"
    if "not buildable" in s:
        return "tank not buildable"
    if "runs out of propellant" in s or "boosters give this stage more than its delta-v share" in s:
        return "core too small for its strap-ons"
    return s[:60]


def measure(key):
    ref = V.reference_tables()[0][key]
    path, glom = os.path.join(ROOT, "validation", key + ".yaml"), ref["glom"][0]
    row = dict(key=key, title=ref["title"], why=[])
    for col, ov in (("own", {}), ("simulated", {"mission.losses.model": "simulated"})):
        row[col] = row[col + "_opt"] = None
        try:
            r = size_vehicle(load_design(path, V.ASSUMP, ov), keep_history=False)
            row[col], row[col + "_loss"] = r.glom_kg / glom - 1.0, r.budget.subtotal("loss")
            row[col + "_flies"] = flies(r)
        except Exception as ex:                              # noqa: BLE001 - a refusal is a result here
            import data_stamp                                # but a bug or a memory failure stops the stamp
            data_stamp.refusal(ex, f"{key} own split")
            row["why"].append("own split: " + reason(ex))
        try:
            s = load_design(path, V.ASSUMP, ov)
            q = optimize_dv_split(s)
            s.dv_mode, s.dv_fractions, s.dv_fixed = "fractions", q["fractions"], None
            r = size_vehicle(s, keep_history=False)
            row[col + "_opt"] = r.glom_kg / glom - 1.0
            row[col + "_opt_flies"] = flies(r)
            row[col + "_split"] = " / ".join(f"{100 * x:.0f}" for x in q["fractions"])
        except Exception as ex:                              # noqa: BLE001
            import data_stamp
            data_stamp.refusal(ex, f"{key} optimised")
            row["why"].append("optimised: " + reason(ex))
    import data_stamp                                        # a worker's notes go back with its row: the stamp is
    row["unexpected"] = list(data_stamp._UNEXPECTED)          # decided in the parent process
    data_stamp._UNEXPECTED.clear()
    print(key, {c: row[c] for c in COLUMNS}, row["why"], file=sys.stderr, flush=True)
    return row


def default_design() -> dict:
    """The shipped default design with its own loss method, with simulated losses, and with simulated losses on the
    optimised split (docs/ASCENT.md section 5, last paragraph)."""
    path = os.path.join(ROOT, "config", "default_design.yaml")
    out = {}
    for col, ov in (("own", {}), ("simulated", {"mission.losses.model": "simulated"})):
        out[col] = size_vehicle(load_design(path, V.ASSUMP, ov), keep_history=False).glom_kg
    s = load_design(path, V.ASSUMP, {"mission.losses.model": "simulated"})
    out["split"] = " / ".join(f"{100 * x:.0f}" for x in s.dv_fractions)
    q = optimize_dv_split(s)
    s.dv_mode, s.dv_fractions, s.dv_fixed = "fractions", q["fractions"], None
    out["simulated_opt"] = size_vehicle(s, keep_history=False).glom_kg
    out["opt_split"] = " / ".join(f"{100 * x:.0f}" for x in q["fractions"])
    return out


def main():
    keys = sorted(V.reference_tables()[0])
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool:
        rows = list(pool.map(measure, keys))
    import data_stamp
    for r in rows:
        data_stamp._UNEXPECTED.extend(r.pop("unexpected", []))
    dflt = default_design()

    def pct(v):
        return "-" if v is None else f"{100 * v:+.1f} %"
    L = ["| Vehicle | Design's loss method, own split | Simulated, own split | Design's method, optimised split | "
         "Simulated, optimised split | Optimised split: method / simulated [%] | Reaches orbit: own / optimised, "
         "design's method | Refused because |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['title']} | " + " | ".join(pct(r[c]) for c in COLUMNS)
                 + f" | {r.get('own_split', '-')}; {r.get('simulated_split', '-')}"
                 + f" | {r.get('own_flies', '-')} / {r.get('own_opt_flies', '-')} | {'; '.join(r['why'])} |")
    # the figures docs/ASCENT.md quotes in its sentences, each by name (tools/doc_tables.py, values sim.NAME)
    S = {}
    for a, b, what in (("own", "simulated", "own"), ("own_opt", "simulated_opt", "opt")):
        both = [r for r in rows if r[a] is not None and r[b] is not None]
        ea, eb = [abs(r[a]) for r in both], [abs(r[b]) for r in both]
        S[f"{what}.both"] = str(len(both))
        S[f"{what}.mean.method"], S[f"{what}.mean.simulated"] = f"{100*statistics.mean(ea):.1f} %", f"{100*statistics.mean(eb):.1f} %"
        S[f"{what}.median.method"], S[f"{what}.median.simulated"] = f"{100*statistics.median(ea):.1f} %", f"{100*statistics.median(eb):.1f} %"
        S[f"{what}.signed.method"] = f"{100*statistics.mean(r[a] for r in both):+.1f} %"
        S[f"{what}.signed.simulated"] = f"{100*statistics.mean(r[b] for r in both):+.1f} %"
        S[f"{what}.refused.simulated"] = str(sum(1 for r in rows if r[b] is None))
    for a, what in (("own", "own"), ("own_opt", "opt")):
        fly = [abs(r[a]) for r in rows if r[a] is not None and r.get(a + "_flies") == "yes"]
        allv = [abs(r[a]) for r in rows if r[a] is not None]
        S[f"{what}.sized"], S[f"{what}.fly"] = str(len(allv)), str(len(fly))
        S[f"{what}.nofly"] = str(len(allv) - len(fly))
        S[f"{what}.median.all"], S[f"{what}.median.fly"] = f"{100*statistics.median(allv):.1f} %", f"{100*statistics.median(fly):.1f} %"
    S["default.own"], S["default.simulated"] = f"{dflt['own'] / 1e3:,.1f} t", f"{dflt['simulated'] / 1e3:,.1f} t"
    S["default.simulated_opt"] = f"{dflt['simulated_opt'] / 1e3:,.1f} t"
    S["default.split"], S["default.opt_split"] = dflt["split"], dflt["opt_split"]
    print("\n".join(L))
    for k, v in S.items():
        print(f"{k}: {v}")
    import datetime
    D = ["# Simulated losses: the measurements", "",
         f"Written by `tools/measure_simulated_losses.py` on {datetime.date.today().isoformat()}; do not edit by hand. "
         "`docs/ASCENT.md` section 5 discusses them, through `tools/doc_tables.py`.", "",
         "## Every vehicle", ""] + L + ["", "## Figures", "", "| name | value |", "|---|---|"] \
        + [f"| {k} | {v} |" for k, v in S.items()]
    with open(os.path.join(ROOT, "docs", "SIMULATED_LOSSES_DATA.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(D) + "\n")
    print("wrote docs/SIMULATED_LOSSES_DATA.md", file=sys.stderr)


if __name__ == "__main__":
    import data_stamp                      # which code made the file (tests/test_data_stamps.py)
    _stamp = data_stamp.begin("docs/SIMULATED_LOSSES_DATA.md")
    rc = main()
    data_stamp.finish(_stamp, ok=rc in (None, 0), why='the tool did not finish')
    import doc_tables                      # the documents that show this data (tests/test_doc_tables.py)
    doc_tables.refresh()
