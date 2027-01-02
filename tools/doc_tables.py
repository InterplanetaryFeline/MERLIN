"""Write every results table in the narrative documents from the data it reports, so the two cannot disagree.

    python tools/doc_tables.py           # rewrite every generated block
    python tools/doc_tables.py --check   # list the blocks that differ from their data; exit 1 if any do

A generated block in a document reads

    <!-- generated: NAME (tools/doc_tables.py; edit the data, not this table) -->
    | ... |
    <!-- end generated -->

and NAME says where its rows come from: either `FILE#HEADING`, the first table under the heading that starts with
HEADING in a generated data file (docs/VALIDATION_REPORT_DATA.md and the like), or one of the tables in TABLES below,
worked out from a tracked data file such as config/accuracy_record.json. Asked 2026-12-25: VALIDATION_REPORT.md and
VALIDATION_REPORT_DATA.md showed different numbers for the same vehicles, "otherwise we serve wrong data".

Only tracked files are read, so the check (tests/test_doc_tables.py) runs on a fresh checkout. Every tool that rewrites
one of the data files runs this afterwards; run it by hand after editing one.
"""
import json
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: the documents that carry generated blocks
DOCS = ("README.md", "docs/ACCURACY.md", "docs/VALIDATION_REPORT.md", "docs/ASCENT.md", "docs/DRAG.md", "docs/CEA.md",
        "docs/GMAT.md", "docs/RECOVERY.md", "docs/USER_MANUAL.md")
BLOCK = re.compile(r"(<!-- generated: (?P<name>[^ ]+) \(tools/doc_tables\.py; edit the data, not this table\) -->\n)"
                   r"(?P<body>.*?)(<!-- end generated -->)", re.S)


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def section_table(rel: str, heading: str) -> str:
    """The first Markdown table under the heading of `rel` whose text starts with `heading`; HEADING@N for the Nth. An
    underscore stands for a space, which a block's name cannot hold."""
    heading, nth = heading.replace("_", " "), 1
    if "@" in heading:
        heading, nth = heading.rsplit("@", 1)
        nth = int(nth)
    lines = _read(rel).splitlines()
    start = next((i for i, l in enumerate(lines) if re.match(r"#+ ", l) and l.lstrip("#").strip().startswith(heading)),
                 None)
    if start is None:
        raise KeyError(f"{rel} has no heading starting {heading!r}")
    out, seen = [], 0
    for l in lines[start + 1:]:
        if re.match(r"#+ ", l):
            break
        if l.startswith("|"):
            out.append(l)
        elif out:
            seen += 1
            if seen == nth:
                break
            out = []
    if not out:
        raise KeyError(f"{rel}: no table under {heading!r}")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------- tables worked out from config/accuracy_record.json
def _record():
    return json.loads(_read("config/accuracy_record.json"))


def _pct(x):
    return f"{100 * x:+.1f} %"


def app_vehicles() -> str:
    """Every case as the Size button sizes it, with both loss models (docs/ACCURACY.md, 'As the app sizes them')."""
    rec = _record()["vehicles"]
    out = ["| Vehicle | Published [t] | Edberg & Costa losses [t] | Simulated losses [t] |", "|---|---|---|---|"]

    def cell(v, model):
        m = v.get(model)
        if not m or m.get("glom") is None:
            return "does not size"
        s = f"{v['glom_t'] * (1 + m['glom']):,.1f} ({_pct(m['glom'])})"
        return s + ("" if m.get("reaches") else ", no orbit")
    for v in sorted(rec.values(), key=lambda v: v["title"]):
        out.append(f"| {v['title']} | {v['glom_t']:,.1f} | {cell(v, 'formula')} | {cell(v, 'simulated')} |")
    return "\n".join(out) + "\n"


def app_estimates() -> str:
    """docs/ACCURACY.md, 'With MERLIN's engine and motor estimates': the cases whose real engines or motors give a published mass, sized
    again with MERLIN's own engine-mass and casing estimates (validation/estimates/), beside the real-engine result."""
    rec = _record()["vehicles"]
    out = ["| Vehicle | Published [t] | Edberg & Costa losses: real engines | with MERLIN's engine and motor estimates | "
           "Simulated losses: real engines | with MERLIN's engine and motor estimates |", "|---|---|---|---|---|---|"]

    def cell(m):
        if not m or m.get("glom") is None:
            return "does not size"
        return _pct(m["glom"]) + ("" if m.get("reaches") else ", no orbit")
    rows = [v for v in rec.values() if v.get("estimates")]
    for v in sorted(rows, key=lambda v: v["title"]):
        e = v["estimates"]
        out.append(f"| {v['title']} | {v['glom_t']:,.1f} | {cell(v.get('formula'))} | {cell(e.get('formula'))} | "
                   f"{cell(v.get('simulated'))} | {cell(e.get('simulated'))} |")
    for model, label in (("formula", "Edberg & Costa losses"), ("simulated", "Simulated losses")):
        both = [(v[model]["glom"], v["estimates"][model]["glom"]) for v in rows
                if (v.get(model) or {}).get("glom") is not None and (v["estimates"].get(model) or {}).get("glom") is not None]
        if both:
            out.append(f"| *Median \\|error\\|, {label}, the {len(both)} that size both ways* | | "
                       + (f"{_p(statistics.median(abs(a) for a, _b in both))} | {_p(statistics.median(abs(b) for _a, b in both))} | | |"
                          if model == "formula" else
                          f" | | {_p(statistics.median(abs(a) for a, _b in both))} | {_p(statistics.median(abs(b) for _a, b in both))} |"))
    return "\n".join(out) + "\n"


def _groups():
    rec = _record()["vehicles"].values()
    return (("all", list(rec)), ("liquid", [v for v in rec if v["kind"]["kind"] != "solid"]),
            ("solid", [v for v in rec if v["kind"]["kind"] == "solid"]))


def _stats(vs, model):
    sized = [v[model] for v in vs if v.get(model) and v[model].get("glom") is not None]
    e = [abs(m["glom"]) for m in sized]
    return dict(n=len(vs), sized=len(sized), reach=sum(1 for m in sized if m.get("reaches")),
                median=statistics.median(e) if e else None, mean=statistics.mean(e) if e else None,
                w10=sum(1 for x in e if x <= 0.10), w20=sum(1 for x in e if x <= 0.20))


def _p(x):
    return "–" if x is None else f"{100 * x:.1f} %"


def app_summary() -> str:
    """docs/ACCURACY.md: the summary of the as-sized table, by loss model and core."""
    out = ["| | Vehicles that size | Reach orbit | Median \\|error\\| | Mean \\|error\\| | Within 10 % | Within 20 % |",
           "|---|---|---|---|---|---|---|"]
    for model, label in (("formula", "Edberg & Costa losses"), ("simulated", "Simulated losses")):
        for g, vs in _groups():
            s = _stats(vs, model)
            name = f"{label}, all" if g == "all" else f"— {g} core stages"
            out.append(f"| {name} | {s['sized']} | {s['reach']} | {_p(s['median'])} | {_p(s['mean'])} | {s['w10']} | {s['w20']} |")
    return "\n".join(out) + "\n"


def readme_summary() -> str:
    """README.md, 'How accurate it is'."""
    out = ["| Loss model | Vehicles | Size | Reach orbit when flown | Median absolute error | Within 10 % | Within 20 % |",
           "|---|---|---|---|---|---|---|"]
    for model, label, groups in (("formula", "Edberg & Costa's (default)", ("all", "liquid", "solid")),
                                 ("simulated", "The vehicle's own simulated flight", ("all",))):
        first = True
        for g, vs in _groups():
            if g not in groups:
                continue
            s = _stats(vs, model)
            who = f"All {s['n']}" if g == "all" else f"{s['n']} with {g} core stages"
            out.append(f"| {label if first else ''} | {who} | {s['sized']} | {s['reach']} | {_p(s['median'])} | "
                       f"{s['w10']} | {s['w20']} |")
            first = False
    return "\n".join(out) + "\n"


# ------------------------------------------------------- the split optimiser on its own (docs/ERROR_ATTRIBUTION_DATA.md)
def _opt_errors(solid: bool) -> list:
    """|GLOM error| of the optimised split, from the attribution table (worked out from the unrounded masses: the tonnes of
    VALIDATION_REPORT_DATA.md are rounded to 0.1 t, which moves a 20 t vehicle's error by 0.2 points)."""
    return [abs(float(a["glom"].replace(" %", ""))) / 100 for a in _attribution().values()
            if a["glom"] and (a["solid"] == "YES") == solid]


def optimiser_summary() -> str:
    """docs/ACCURACY.md section 1: the optimised-split runs, all-liquid against serial solid stages."""
    out = ["| | N | median \\|GLOM error\\| | mean |", "|---|---|---|---|"]
    for label, solid in (("All-liquid vehicles (strap-ons included)", False), ("Vehicles with serial solid stages", True)):
        e = _opt_errors(solid)
        out.append(f"| **{label}** | {len(e)} | **{_p(statistics.median(e))}** | {_p(statistics.mean(e))} |")
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------------------------- single values in the text
#: a number written in a sentence, kept to its data the same way: <!--v:NAME-->+29.4 %<!--/v-->
VALUE = re.compile(r"<!--v:(?P<name>.+?)-->(?P<body>.*?)<!--/v-->")


def _attribution():
    """{short name: {glom, dv, bias, sens}} as strings, from docs/ERROR_ATTRIBUTION_DATA.md."""
    out = {}
    for r in section_table("docs/ERROR_ATTRIBUTION_DATA.md", "Every vehicle").splitlines()[2:]:
        c = [x.strip().strip("*") for x in r.strip().strip("|").split("|")]
        out[c[0]] = dict(solid=c[1], glom=c[2], dv=c[3], bias=c[4], sens=c[5])
    return out


def value(name: str) -> str:
    """The text of one inline value. Names: opt.KEY (the optimised split's GLOM error), app.KEY.formula|simulated (as the
    Size button sizes it), len.KEY.published|formula|simulated[.error] (its length), attr.KEY.dv|bias|sens, sensrange.liquid|solid, optsum.liquid|solid.n|median|mean,
    appsum.formula|simulated.all|liquid|solid.sized|reach|median|mean|w10|w20, measured, asc.KEY,
    ext.formula|simulated.all|liquid|solid.heaviest|lightest.name|error (the case furthest over or under its published mass),
    asc.summary.closed|flights|median|within|of, sim.NAME (docs/SIMULATED_LOSSES_DATA.md),
    cea.change.median|under5|n, cea.stage.lh2|other.median|n, cea.engine.lh2|other.min|max|median,
    cell:FILE#HEADING|ROW|COLUMN (any generated table; HEADING@N for its Nth table) and re:FILE|PATTERN (its first group). KEY is the case file's name."""
    if name.startswith("cell:"):
        return _cell(name[5:])
    if name.startswith("re:"):
        rel, pattern = name[3:].split("|", 1)
        m = re.search(pattern, _read(rel))
        if not m:
            raise KeyError(f"{rel}: nothing matches {pattern!r}")
        return m.group(1)
    if part0 := {"asc": _ascent, "sim": _simulated, "cea": _cea}.get(name.split(".")[0]):
        return part0(name.split(".", 1)[1])
    if name == "measured":
        return _record()["measured"]                       # the date config/accuracy_record.json was measured
    rec = _record()["vehicles"]
    part = name.split(".")
    if part[0] == "opt":
        return _attribution()[rec[part[1]]["title"].split("(")[0].strip()]["glom"]
    if part[0] == "app":
        m = rec[part[1]].get(part[2])
        return "does not size" if not m or m.get("glom") is None else _pct(m["glom"])
    if part[0] == "len":
        # len.KEY.published, len.KEY.MODEL (MERLIN's length) and len.KEY.MODEL.error: the SLS length sentence in
        # docs/ACCURACY.md was typed by hand at 95.2 m after the record had moved to 97.9 m (review round 44, D2)
        v = rec[part[1]]
        if part[2] == "published":
            return f"{v['length_m']:.1f} m"
        m = v.get(part[2]) or {}
        if m.get("length") is None:
            return "does not size"
        return _pct(m["length"]) if part[3:] == ["error"] else f"{v['length_m'] * (1 + m['length']):.1f} m"
    if part[0] == "attr":
        return _attribution()[rec[part[1]]["title"].split("(")[0].strip()][part[2]]
    if part[0] == "sensrange":
        s = [float(a["sens"]) for a in _attribution().values() if a["sens"] and (a["solid"] == "YES") == (part[1] == "solid")]
        return f"{min(s):.2f}–{max(s):.2f}"
    if part[0] == "optsum":
        e = _opt_errors(part[1] == "solid")
        return str(len(e)) if part[2] == "n" else _p(statistics.median(e) if part[2] == "median" else statistics.mean(e))
    if part[0] == "ext":
        # "the worst cases are Vega and Epsilon" and "Falcon 9 the heaviest" were typed by hand and went stale when the
        # record moved: Minotaur I came out further off than Vega, and Electron heavier than Falcon 9 (review round 64)
        sized = [v for v in dict(_groups())[part[2]] if (v.get(part[1]) or {}).get("glom") is not None]
        v = (max if part[3] == "heaviest" else min)(sized, key=lambda v: v[part[1]]["glom"])
        return v["title"].split("(")[0].strip() if part[4] == "name" else _pct(v[part[1]]["glom"])
    if part[0] == "appsum":
        s = _stats(dict(_groups())[part[2]], part[1])
        return _p(s[part[3]]) if part[3] in ("median", "mean") else str(s[part[3]])
    raise KeyError(f"unknown value {name!r}")


def _cell(spec: str) -> str:
    """FILE#HEADING|ROW|COLUMN: one cell of a generated table. ROW is the row's first cell (bold and code marks dropped),
    COLUMN the column's header or its 0-based number."""
    where, row, col = spec.split("|")
    rel, heading = where.split("#", 1)
    lines = section_table(rel, heading).splitlines()
    split = lambda l: [x.strip() for x in l.strip().strip("|").split("|")]
    head = split(lines[0])
    j = int(col) if col.isdigit() else head.index(col)
    for l in lines[2:]:
        c = split(l)
        if c[0].strip("*`") == row:
            return c[j].strip("*")
    raise KeyError(f"{where}: no row {row!r}")


def _ascent(name: str) -> str:
    """docs/ASCENT_VALIDATION.md section 1: KEY (a vehicle's speed in hand on its published masses), or summary.closed |
    flights | median | within | of (its summary line)."""
    rel = "docs/ASCENT_VALIDATION.md"
    if name.startswith("summary."):
        m = re.search(r"(\d+) of (\d+) ascents closed\. Speed in hand: median ([+-]?[\d,]+) m/s.*?(\d+) of (\d+) within 150",
                      _read(rel))
        return dict(zip(("closed", "flights", "median", "within", "of"), m.groups()))[name.split(".")[1]]
    title = _record()["vehicles"][name]["title"]
    for r in section_table(rel, "1.").splitlines()[2:]:
        c = [x.strip() for x in r.strip().strip("|").split("|")]
        if c[0] == title:
            return c[5].strip("*")
    raise KeyError(f"{rel} has no row for {title!r}")


def _cea(name: str) -> str:
    """docs/CEA_VEHICLE_DATA.md: change.median|under5|n (lift-off mass, the case's Isp against CEA's, own loss model) and
    stage.lh2|other.median|n (vacuum Isp, CEA's less the file's, by propellant)."""
    rel = "docs/CEA_VEHICLE_DATA.md"
    split = lambda l: [x.strip() for x in l.strip().strip("|").split("|")]
    what, group, stat = (name.split(".") + [None])[:3]
    if what == "change":
        ch = [abs(float(split(l)[4].replace(" %", ""))) for l in section_table(rel, "The cases").splitlines()[2:]
              if split(l)[4] not in ("-", "")]
        return {"median": f"{statistics.median(ch):.1f} %", "under5": str(sum(1 for x in ch if x < 5)),
                "n": str(len(ch))}[group]
    if what == "engine":                                   # delivered share of the ideal, docs/CEA_VALIDATION_DATA.md
        rows = [split(l) for l in section_table("docs/CEA_VALIDATION_DATA.md", "The CEA Isp estimate@2").splitlines()[2:]]
        d = [float(r[9]) for r in rows if ("LH2" in r[1]) == (group == "lh2")]
        return f"{dict(min=min, max=max, median=statistics.median)[stat](d):.3f}"
    rows = [split(l) for l in section_table(rel, "The Isp of each stage").splitlines()[2:]]
    d = [float(r[8]) for r in rows if ("LH2" in r[2]) == (group == "lh2")]
    return f"{statistics.median(d):+.1f} s" if stat == "median" else str(len(d))


def _simulated(name: str) -> str:
    """docs/SIMULATED_LOSSES_DATA.md, its table of named figures."""
    for r in section_table("docs/SIMULATED_LOSSES_DATA.md", "Figures").splitlines()[2:]:
        c = [x.strip() for x in r.strip().strip("|").split("|")]
        if c[0] == name:
            return c[1]
    raise KeyError(f"docs/SIMULATED_LOSSES_DATA.md has no figure {name!r}")


TABLES = {"app_vehicles": app_vehicles, "app_estimates": app_estimates, "app_summary": app_summary,
          "readme_summary": readme_summary,
          "optimiser_summary": optimiser_summary}


def render(name: str) -> str:
    if "#" in name:
        rel, heading = name.split("#", 1)
        return section_table(rel, heading)
    return TABLES[name]()


def run(check: bool) -> list:
    """The blocks that were (or, with check, would be) rewritten, as 'document: name'."""
    stale = []
    for rel in DOCS:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", newline="") as fh:
            raw = fh.read()
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")

        def sub(m):
            want = render(m.group("name"))
            if m.group("body") != want:
                stale.append(f"{rel}: {m.group('name')}")
            return m.group(1) + want + m.group(4)
        marks = text.count("<!-- generated: ")
        if marks != len(BLOCK.findall(text)):
            raise SystemExit(f"{rel}: {marks} '<!-- generated:' marks, {len(BLOCK.findall(text))} of them well formed "
                             "(a name may hold no space: write _ for one)")
        new = BLOCK.sub(sub, text)

        def sub_v(m):
            want = value(m.group("name"))
            if m.group("body") != want:
                stale.append(f"{rel}: value {m.group('name')} ({m.group('body')} -> {want})")
            return f"<!--v:{m.group('name')}-->{want}<!--/v-->"
        new = VALUE.sub(sub_v, new)
        if not check and new != text:
            with open(path, "w", encoding="utf-8", newline="\r\n" if crlf else "\n") as fh:
                fh.write(new)
    return stale


def refresh() -> None:
    """Rewrite every generated block; each data-writing tool calls this after it has written its file."""
    for s in run(False):
        print("doc_tables: rewrote " + s)


def blocks() -> list:
    """(document, name) of every generated block."""
    return [(rel, m.group("name")) for rel in DOCS if os.path.exists(os.path.join(ROOT, rel))
            for rx in (BLOCK, VALUE) for m in rx.finditer(_read(rel).replace("\r\n", "\n"))]


if __name__ == "__main__":
    check = "--check" in sys.argv
    stale = run(check)
    for s in stale:
        print(("differs from its data: " if check else "rewrote ") + s)
    print(f"{len(blocks())} generated tables and values, {len(stale)} {'differ' if check else 'rewritten'}")
    sys.exit(1 if check and stale else 0)
