"""Measure what docs/ACCURACY.md section 6b says about the loss model and the shared-core vehicles, on the program as it is.

    python tools/measure_loss_model.py          # about ten minutes

Writes docs/LOSS_MODEL_DATA.md (asked 2026-12-31: re-measure section 6b rather than keep the analyses of old versions).
Every case is sized as `tests/test_validation_cases.py` sizes it, at the split its file gives, unless a column says
optimised (the app's Size button: `apply_optimum`, then `size_vehicle`).

1. The delta-v gap. A vehicle's published stage masses and Isp deliver a delta-v (`ideal_dv`, the CAP table of
   `tools/run_validation.py`, read from its source because importing it runs the whole validation). If the vehicle
   flies its mission on them, that is the true requirement, so the delta-v this tool asks for minus it is the error
   of the loss regression. The cases are the CAP ones whose loss method is Edberg & Costa's regression.
2. Leave-one-out. Would a correction by payload, orbit altitude or ascent time predict a vehicle's gap from the
   others better than no correction? Each candidate is fitted on all but one vehicle and scored on that one.
3. The hydrolox cores with large solid boosters, and the two families, each variant sized on its own and with the
   reference variant's core pinned (`families.size_family`, `families.pinned_family`).
4. Long March 12: how far this tool's delta-v budget moves between its published 200 km and 300 km figures.
"""
from __future__ import annotations
import ast
import math
import os
import statistics as st
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from launch_vehicle import families as fam                           # noqa: E402
from launch_vehicle.config_io import load_design                     # noqa: E402
from launch_vehicle.convergence import size_vehicle                  # noqa: E402
from launch_vehicle.optimization import apply_optimum                # noqa: E402

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
OUT = os.path.join(ROOT, "docs", "LOSS_MODEL_DATA.md")
SHARED_CORE = ["h3_24l", "ariane64", "sls_block1", "ariane62"]      # the order of docs/ACCURACY.md 6b.3
FAMILIES = ["delta_ii", "ariane_6"]


def cap_table():
    """CAP and ideal_dv from tools/run_validation.py's source, without running it."""
    path = os.path.join(ROOT, "tools", "run_validation.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    keep = [n for n in tree.body if (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "CAP" for t in n.targets))
            or (isinstance(n, ast.FunctionDef) and n.name == "ideal_dv")]
    ns = {"math": math, "G0": 9.80665}
    exec(compile(ast.Module(body=keep, type_ignores=[]), path, "exec"), ns)          # noqa: S102 - the project's own file
    return ns["CAP"], ns["ideal_dv"]


def case(key):
    return os.path.join(ROOT, "validation", key + ".yaml")


def sized(key, ov=None, optimise=False):
    spec = load_design(case(key), ASSUMP, ov or None)
    if optimise:
        spec, _ = apply_optimum(spec)
    return size_vehicle(spec, keep_history=False)


def fit_line(xs, ys):
    """Least-squares a + b x; a constant when every x is the same."""
    mx, my = st.mean(xs), st.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return lambda x: my + b * (x - mx)


PREDICTORS = {
    "(no correction)": None,
    "constant offset": lambda r: 0.0,
    "log payload": lambda r: math.log(r["payload"]),
    "perigee altitude": lambda r: r["perigee_km"],
    "sqrt(altitude)": lambda r: math.sqrt(r["perigee_km"]),
    "ascent time": lambda r: r["ascent_s"],
}


def loo_rms(rows, x):
    """Root mean square of each vehicle's gap predicted from the others' (x None: predicted as zero)."""
    err = []
    for i, r in enumerate(rows):
        rest = rows[:i] + rows[i + 1:]
        if x is None:
            p = 0.0
        else:
            p = fit_line([x(o) for o in rest], [o["gap"] for o in rest])(x(r))
        err.append(r["gap"] - p)
    return math.sqrt(st.mean(e * e for e in err))


def main() -> int:
    from validate_ascent import reference_tables
    ref = reference_tables()[0]
    CAP, ideal_dv = cap_table()
    t0 = time.time()
    fig = {}                                   # the Figures table: name -> text

    # 1. the delta-v gap of every CAP case on Edberg & Costa's loss regression
    rows = []
    for key in sorted(CAP):
        spec = load_design(case(key), ASSUMP)
        if spec.mission.get("loss_model") != "book_penalty":
            continue
        r = size_vehicle(spec, keep_history=False)
        ro = sized(key, optimise=True)
        have = ideal_dv(CAP[key])
        rows.append(dict(key=key, title=ref[key]["title"], payload=spec.payload_mass_kg,
                         perigee_km=spec.mission["perigee_altitude_m"] / 1000.0, gap=r.dv_required_mps - have,
                         gap_opt=ro.dv_required_mps - have, ascent_s=sum(s.burn_time_s for s in r.stages)))
        print(f"{key:12s} gap {rows[-1]['gap']:+7.0f}  optimised {rows[-1]['gap_opt']:+7.0f}  ({time.time() - t0:.0f} s)",
              flush=True)
    rows.sort(key=lambda r: r["perigee_km"])
    for r in rows:
        fig[f"{r['key']}.gap"] = f"{r['gap']:+,.0f} m/s"
    L = ["# The loss model and the shared-core vehicles, measured", "",
         "Generated by `python tools/measure_loss_model.py`; do not edit. [`ACCURACY.md`](ACCURACY.md) section 6b explains it.", "",
         "## Delta-v gap", "",
         "What this tool asks for minus what the vehicle's published stage masses and Isp deliver, for every case with "
         "published stage masses that uses Edberg & Costa's loss regression. Positive: the regression charges more loss "
         "than the vehicle needs.", "",
         "| vehicle | payload | perigee | gap, the case's own split | gap, optimised split |", "|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['title']} | {r['payload']:,.0f} kg | {r['perigee_km']:,.0f} km | {r['gap']:+,.0f} m/s | {r['gap_opt']:+,.0f} m/s |")

    # 2. leave-one-out on the own-split gaps
    worst = max(rows, key=lambda r: abs(r["gap"]))
    others = [r for r in rows if r is not worst]
    L += ["", "## Leave-one-out", "",
          f"Each candidate correction fitted on all the vehicles but one and scored on that one, on the gaps at the cases' "
          f"own splits. The last column leaves out {worst['title']}, the largest gap.", "",
          f"| predictor | RMS, all {len(rows)} | RMS, without {worst['title']} |", "|---|---|---|"]
    rms = {}
    for name, x in PREDICTORS.items():
        rms[name] = (loo_rms(rows, x), loo_rms(others, x))
        L.append(f"| {name} | {rms[name][0]:,.0f} m/s | {rms[name][1]:,.0f} m/s |")
    best_all = min(rms, key=lambda k: rms[k][0])
    best_rest = min(rms, key=lambda k: rms[k][1])
    beats = [k for k in rms if k != "(no correction)" and rms[k][0] < rms["(no correction)"][0]]
    fig.update({"loo.n": str(len(rows)), "loo.worst": worst["title"], "loo.best.all": best_all,
                "loo.best.without": best_rest, "loo.beat_none": str(len(beats)),
                "loo.none.all": f"{rms['(no correction)'][0]:,.0f} m/s"})
    low = [r for r in rows if r["perigee_km"] <= 260]
    fig.update({"low.n": str(len(low)), "low.payload.min": f"{min(r['payload'] for r in low):,.0f} kg",
                "low.payload.max": f"{max(r['payload'] for r in low):,.0f} kg",
                "low.gap.spread": f"{max(r['gap'] for r in low) - min(r['gap'] for r in low):,.0f} m/s"})
    print(f"leave-one-out done ({time.time() - t0:.0f} s)", flush=True)

    # 3a. the hydrolox cores with large solid boosters, each at its own split
    L += ["", "## Shared core", "",
          "Each vehicle sized at its own split, as `tests/test_validation_cases.py` sizes it.", "",
          "| vehicle | published | tool | error | core propellant | upper-stage propellant |", "|---|---|---|---|---|---|"]
    for key in SHARED_CORE:
        r = sized(key)
        pub = ref[key]["glom"][0]
        err = r.glom_kg / pub - 1.0
        L.append(f"| {ref[key]['title']} | {pub:,.0f} kg | {r.glom_kg:,.0f} kg | **{100 * err:+.1f} %** | "
                 f"{r.stages[0].m_prop_loaded_kg:,.0f} kg | {r.stages[1].m_prop_loaded_kg:,.0f} kg |")
        fig[f"{key}.error"] = f"{100 * err:+.1f} %"
        fig[f"{key}.core_prop"] = f"{round(r.stages[0].m_prop_loaded_kg, -3):,.0f} kg"
        fig[f"{key}.upper_prop"] = f"{round(r.stages[1].m_prop_loaded_kg, -3):,.0f} kg"
    print(f"shared core done ({time.time() - t0:.0f} s)", flush=True)

    # 3b. the families: alone and pinned
    alone, pinned = [], []
    for slug in FAMILIES:
        f = fam.find(ROOT, slug)
        for row in fam.size_family(f, ASSUMP):
            res = row["result"]
            alone.append(f"| {row['label']} | " + (f"{res.glom_kg:,.0f} kg" if res else "does not size") + " | "
                         + (f"{row['published_glom_kg']:,.0f} kg" if row["published_glom_kg"] else "-") + " | "
                         + (f"**{100 * row['glom_err']:+.1f} %**" if row["glom_err"] is not None else "-") + " |")
        for row in fam.pinned_family(f, ASSUMP):
            pl = row["payload_kg"]
            pinned.append(f"| {row['label']} | " + (f"{pl:,.0f} kg" if pl is not None else row["reason"][:60]) + " | "
                          + (f"{row['published_payload_kg']:,.0f} kg" if row["published_payload_kg"] else "-") + " | "
                          + (f"**{100 * row['payload_err']:+.1f} %**" if row["payload_err"] is not None else "-")
                          + (" (reference)" if row["is_reference"] else "") + " |")
        print(f"family {slug} done ({time.time() - t0:.0f} s)", flush=True)
    L += ["", "## Families sized alone", "", "Each variant sized on its own, its delta-v split optimised (`families.size_family`).", "",
          "| variant | tool GLOM | published | error |", "|---|---|---|---|"] + alone
    L += ["", "## Families pinned", "",
          "The reference variant's core pinned and asked for each variant's booster count (`families.pinned_family`).", "",
          "| variant | pinned payload | published | error |", "|---|---|---|---|"] + pinned

    # 4. Long March 12's budget between its 200 km and 300 km figures
    a = sized("cz12").dv_required_mps
    b = sized("cz12", {"mission.orbit.perigee_altitude_km": 300.0}).dv_required_mps
    fig["cz12.budget.200_300"] = f"{b - a:+,.0f} m/s"
    print(f"cz12 done ({time.time() - t0:.0f} s)", flush=True)

    L += ["", "## Figures", "", "| name | value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in fig.items()]
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)} in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    import data_stamp                      # which code made the file (tests/test_data_stamps.py)
    _stamp = data_stamp.begin("docs/LOSS_MODEL_DATA.md")
    rc = main()
    data_stamp.finish(_stamp, ok=rc in (None, 0), why='the tool did not finish')
    import doc_tables                      # the documents that show this data (tests/test_doc_tables.py)
    doc_tables.refresh()
    sys.exit(rc)
