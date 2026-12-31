"""Measure the NASA CEA engine estimate (cea_engine, M116; engine_cycle, M117-M119) against the engines of the database.

    python tools/validate_cea.py           # prints the tables, writes docs/CEA_VALIDATION_DATA.md

Nothing here is tuned. The ideal comes from CEA at each engine's own published mixture ratio, chamber pressure and area
ratio; the efficiency is the published vacuum Isp over that ideal. Each engine is then predicted from the median
efficiency of the OTHERS, which is the error a user with an unpublished engine should expect. The same is then done with
each engine's power cycle stated, every gas generator worked out with the same default turbine and pumps. The published
exit diameters and the engines that fire at sea level test the size and the flow separation. Needs `pip install cea`.
"""
from __future__ import annotations
import math
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle import cea_engine as ce, engine_cycle as ec, engine_db                # noqa: E402
from launch_vehicle.config_io import assumptions_doc                  # noqa: E402
from launch_vehicle.units import G0                                   # noqa: E402

KEYS = ("oxidizer", "fuel", "of_ratio", "chamber_pressure_Pa", "expansion_ratio")


def measure(frozen=False):
    """(rows, skipped): one row per engine that publishes everything CEA needs. With `frozen` the efficiency is taken
    against CEA with the composition frozen at the throat."""
    rows, skipped = [], []
    for e in engine_db.entries():
        if e.get("kind") == "solid":
            continue
        miss = [k for k in KEYS + ("isp_vac_s",) if not e.get(k)]
        if miss:
            skipped.append((e["name"], "does not publish " + ", ".join(miss)))
            continue
        k = [e[x] for x in KEYS]
        a = ce.ideal(*k)
        base = ce.ideal(*k, frozen=True) if frozen else a
        rows.append({"name": e["name"], "k": k, "cycle": e.get("cycle"), "isp": e["isp_vac_s"], "isp_sl": e.get("isp_sl_s"),
                     "ideal": a["isp_vac_s"], "frozen": ce.ideal(*k, frozen=True)["isp_vac_s"],
                     "eta": e["isp_vac_s"] / base["isp_vac_s"], "base": base["isp_vac_s"],
                     "sl_pred": ce.sea_level_isp(e["isp_vac_s"], a["cstar_mps"], k[3], k[4]) if e.get("isp_sl_s") else None})
    for i, r in enumerate(rows):
        r["pred"] = st.median(x["eta"] for j, x in enumerate(rows) if j != i) * r["base"]
    return rows, skipped


#: chambers whose own exit diameter the database gives for an engine of several (RD-0124's is the whole engine's: left out)
CHAMBERS = {"LR87-AJ-11": 2, "MA-5A Booster": 2, "RD-0124": None}
#: ignites on the ground without a published sea-level Isp in the database
GROUND_LIT = {"Vulcain 2"}


def measure_cycle(frozen=False):
    """One row per engine, its power cycle stated: the chamber's efficiency once the turbine's flow is taken out, the
    prediction from the others', the nozzle at sea level, and the exit diameter for the published thrust."""
    lib = assumptions_doc(os.path.join(ROOT, "config", "engineering_assumptions.yaml"))["propellants"]
    rho = lambda n: lib[n]["density_kg_m3"]["v"]                                             # noqa: E731
    rows = []
    for e in engine_db.entries():
        if e.get("kind") == "solid" or not all(e.get(k) for k in KEYS + ("isp_vac_s",)):
            continue
        ox, fu, of, pc, eps = (e[x] for x in KEYS)
        gg = ec.gas_generator(ox, fu, of, pc, rho(ox), rho(fu)) if e.get("cycle") == "gas_generator" else None
        x, iex, ofc = (gg["turbine_share"], gg["exhaust_isp_vac_s"], round(gg["chamber_of"], 4)) if gg else (0.0, 0.0, of)
        a = ce.ideal(ox, fu, ofc, pc, eps, frozen=frozen)
        r = {"name": e["name"], "cycle": e.get("cycle"), "isp": e["isp_vac_s"], "x": x, "iex": iex, "of": of, "ofc": ofc,
             "ideal": a["isp_vac_s"], "eta": (e["isp_vac_s"] - x * iex) / ((1 - x) * a["isp_vac_s"]),
             "sep": ec.separation(ox, fu, ofc, pc, eps), "sea_level": bool(e.get("isp_sl_s")) or e["name"] in GROUND_LIT, "d": None}
        n = CHAMBERS.get(e["name"], 1)
        if n and e.get("exit_diameter_m") and e.get("thrust_vac_N"):
            flow = e["thrust_vac_N"] / (G0 * e["isp_vac_s"]) * (1 - x) / n
            r["d"] = (2 * math.sqrt(flow * a["cstar_mps"] / pc * eps / math.pi), e["exit_diameter_m"])
        rows.append(r)
    for i, r in enumerate(rows):
        r["pred"] = r["x"] * r["iex"] + (1 - r["x"]) * st.median(q["eta"] for j, q in enumerate(rows) if j != i) * r["ideal"]
    return rows


def summary_cycle(rows) -> dict:
    err = [r["pred"] - r["isp"] for r in rows]
    d = [r["d"][0] / r["d"][1] - 1 for r in rows if r["d"]]
    med = lambda f: st.median(r["eta"] for r in rows if f(r))                                # noqa: E731
    return {"n": len(rows), "eta_median": med(lambda r: True), "eta_gg": med(lambda r: r["x"]), "eta_closed": med(lambda r: not r["x"]),
            "err_median_abs": st.median(map(abs, err)), "err_rms": math.sqrt(sum(x * x for x in err) / len(err)),
            "err_max_abs": max(map(abs, err)), "share_min": min(r["x"] for r in rows if r["x"]), "share_max": max(r["x"] for r in rows),
            "n_d": len(d), "d_median_abs": st.median(map(abs, d)), "d_max_abs": max(map(abs, d)),
            "margin_fired": min(r["sep"]["margin"] for r in rows if r["sea_level"])}


def report_cycle(rows) -> str:
    s = summary_cycle(rows)
    out = ["", "## With the power cycle stated", "",
           "Every gas generator with the same default turbine and pumps, none fitted to its engine.", "", "| | |", "|---|---|",
           f"| Delivered share of the thrust chamber's ideal | median {s['eta_median']:.3f}: gas generators {s['eta_gg']:.3f}, the others {s['eta_closed']:.3f} |",
           f"| Vacuum Isp, each engine predicted from the others | median error {s['err_median_abs']:.1f} s, RMS {s['err_rms']:.1f} s, worst {s['err_max_abs']:.1f} s |",
           f"| Propellant the turbine takes, gas generators | {100 * s['share_min']:.1f} to {100 * s['share_max']:.1f} % |",
           f"| Nozzle exit diameter ({s['n_d']} engines) | median error {100 * s['d_median_abs']:.1f} %, worst {100 * s['d_max_abs']:.1f} % |",
           f"| Lowest separation margin of an engine that fires at sea level | {s['margin_fired']:.2f} |", "",
           "*Margin* is the exit pressure over the one Schmucker's criterion calls for at sea level: 1 or more runs full.", "",
           "| Engine | Cycle | Turbine share | Chamber O/F (tanks) | Chamber ideal | Share | Published | Predicted | Margin | Fires at sea level | Exit diameter, derived | published |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['name']} | {(r['cycle'] or '-').replace('_', ' ')} | " + (f"{100 * r['x']:.1f} %" if r["x"] else "-")
                   + f" | {r['ofc']:.2f} ({r['of']:g}) | {r['ideal']:.1f} | {r['eta']:.3f} | {r['isp']:g} | {r['pred']:.1f} | {r['sep']['margin']:.2f} | "
                   + ("yes" if r["sea_level"] else "-") + (f" | {r['d'][0]:.2f} | {r['d'][1]:.2f} |" if r["d"] else " | - | - |"))
    return "\n".join(out) + "\n"


def summary(rows) -> dict:
    err = [r["pred"] - r["isp"] for r in rows]
    sl = [r["sl_pred"] - r["isp_sl"] for r in rows if r["isp_sl"]]
    eta = [r["eta"] for r in rows]
    return {"n": len(rows), "eta_median": st.median(eta), "eta_min": min(eta), "eta_max": max(eta),
            "err_median_abs": st.median(map(abs, err)), "err_max_abs": max(map(abs, err)),
            "err_rms": math.sqrt(sum(x * x for x in err) / len(err)),
            "n_sl": len(sl), "sl_bias": st.median(sl), "sl_median_abs": st.median(map(abs, sl)), "sl_max_abs": max(map(abs, sl))}


def report(rows, skipped) -> str:
    s = summary(rows)
    out = ["# The CEA Isp estimate against real engines", "",
           "Generated by `python tools/validate_cea.py`; do not edit. [`CEA.md`](CEA.md) explains it.", "",
           f"NASA CEA {ce.status()['version']}, {s['n']} engines of `config/engine_database.yaml`.", "",
           "| | |", "|---|---|",
           f"| Delivered share of the ideal vacuum Isp | median {s['eta_median']:.3f}, {s['eta_min']:.3f} to {s['eta_max']:.3f} |",
           f"| Vacuum Isp, each engine predicted from the others | median error {s['err_median_abs']:.1f} s, RMS {s['err_rms']:.1f} s, worst {s['err_max_abs']:.1f} s |",
           f"| Sea-level Isp from the published vacuum one ({s['n_sl']} engines) | median error {s['sl_median_abs']:.1f} s (bias {s['sl_bias']:+.1f} s), worst {s['sl_max_abs']:.1f} s |",
           "", "Isp in seconds. *Frozen* is CEA with the composition frozen at the throat.", "",
           "| Engine | Propellants | O/F | Pc [MPa] | Area ratio | Cycle | Published | Ideal | Frozen | Share | Predicted | Sea level, published | Sea level, derived |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ox, fu, of, pc, eps = r["k"]
        out.append(f"| {r['name']} | {ox}/{fu} | {of:g} | {pc / 1e6:.2f} | {eps:g} | {(r['cycle'] or '-').replace('_', ' ')} | {r['isp']:g} | "
                   f"{r['ideal']:.1f} | {r['frozen']:.1f} | {r['eta']:.3f} | {r['pred']:.1f} | "
                   + (f"{r['isp_sl']:g} | {r['sl_pred']:.1f} |" if r["isp_sl"] else "- | - |"))
    out += ["", "Not used:", ""] + [f"- {n}: {why}" for n, why in skipped]
    return "\n".join(out) + "\n"


def report_frozen(rows, rows_cycle) -> str:
    """The same measurements against CEA with the composition frozen at the throat: what the estimate's *frozen* choice
    uses (mer.cea_isp_efficiency_frozen, mer.cea_chamber_efficiency_frozen)."""
    s, c = summary(rows), summary_cycle(rows_cycle)
    return "\n".join(["", "## Frozen at the throat", "",
        "The same engines, the ideal taken with the composition frozen at the throat instead of shifting equilibrium.", "",
        "| | |", "|---|---|",
        f"| Delivered share of the frozen ideal vacuum Isp | median {s['eta_median']:.3f}, {s['eta_min']:.3f} to {s['eta_max']:.3f} |",
        f"| Vacuum Isp, each engine predicted from the others | median error {s['err_median_abs']:.1f} s, RMS {s['err_rms']:.1f} s, worst {s['err_max_abs']:.1f} s |",
        f"| With the power cycle stated: share of the thrust chamber's frozen ideal | median {c['eta_median']:.3f}: gas generators {c['eta_gg']:.3f}, the others {c['eta_closed']:.3f} |",
        f"| With the power cycle stated: vacuum Isp, each engine predicted from the others | median error {c['err_median_abs']:.1f} s, RMS {c['err_rms']:.1f} s, worst {c['err_max_abs']:.1f} s |",
        ""]) + "\n"


def main() -> int:
    if not ce.available():
        print(ce.status()["reason"])
        return 1
    text = report(*measure()) + report_cycle(measure_cycle()) + report_frozen(measure(True)[0], measure_cycle(True))
    print(text)
    with open(os.path.join(ROOT, "docs", "CEA_VALIDATION_DATA.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return 0


if __name__ == "__main__":
    import data_stamp                      # which code made the file (tests/test_data_stamps.py)
    _stamp = data_stamp.begin("docs/CEA_VALIDATION_DATA.md")
    rc = main()
    data_stamp.finish(_stamp, ok=rc in (None, 0), why='the tool did not finish')
    import doc_tables                      # the documents that show this data (tests/test_doc_tables.py)
    doc_tables.refresh()
    sys.exit(rc)
