"""A drag table read from a CSV file: Mach in one column, the drag coefficient (Cd, also written Cx) in another.

Asked for 2026-12-24: a wind-tunnel or CFD table usually arrives as a spreadsheet export, and typing thirty pairs into
two comma lists invites a slip. What it accepts:

* a comma, semicolon or tab between the columns; with semicolons or tabs a decimal comma is read too (``0,35``), as a
  European spreadsheet writes it. Excel's ``sep=;`` first line names the separator;
* a header row or none. With a header, the Mach column is the first whose name starts with Mach or M (``M_inf``,
  ``Mach No.``), and the coefficient the first starting with Cd, C_D, Cx, Cw (German), CA (axial) or "drag coef". A
  second coefficient column whose name says "off" (``Cd power off``) fills the power-off table. Without a header the
  first column is Mach and the second the coefficient;
* title lines above the header and a units row under it (``-,-``), skipped and said;
* blank lines and lines starting with ``#``, skipped;
* rows in any order: they are sorted by Mach, and the note says so. Two rows at the same Mach are refused, since the
  table could only keep one of them.

What it gives is `{"mach": [...], "cd": [...], "cd_off": [...] or None, "notes": [...]}`, for
`mission.aerodynamics.mach_table`, `cd_table` and `cd_table_power_off`. A file it cannot read is refused with the row
at fault (DragCsvError). The fixes after the first review are review/REVIEW_9.md A2 and B3-B5.
"""
from __future__ import annotations

import csv
import io
import math
import re

MAX_ROWS = 2000                      # a drag table, not a trajectory log: refuse something that is plainly not one
#: the highest coefficient read, as validation.CD_MAX (assumed, generous: a launch vehicle's Cd is about 0.2-1.5)
CD_MAX = 10.0


class DragCsvError(ValueError):
    pass


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", str(h).strip().strip('"').lower())


def _is_mach(h: str) -> bool:
    n = _norm(h)
    if "/" in n or n.startswith("mass"):                 # m/s is a speed, not a Mach number (review/REVIEW_10.md B2)
        return False
    return n.startswith("mach") or bool(re.match(r"^(m|ma)([^a-z/]|$)", n))


def _exact(h: str, words) -> bool:
    return re.sub(r"[\s\[\]()\-_.]+$", "", _norm(h)) in words


def _is_cd(h: str) -> bool:
    n = _norm(h)
    return bool(re.match(r"^(c_?d|c_?x|c_?w|c_?a)([^a-z]|$)", n) or re.match(r"^(cd0|cx0)", n)
                or n.startswith("drag coef") or n in ("drag", "drag_coefficient"))


def _off(h: str) -> bool:
    # an underscore is a separator here: "Cd_off" is the likeliest spreadsheet spelling (review/REVIEW_14.md B2)
    return bool(re.search(r"(^|[^a-z0-9])off([^a-z0-9]|$)|power[ _-]?off|unpowered|coast", _norm(h)))


def _num(s: str, decimal_comma: bool):
    t = s.strip().replace("\u2212", "-")
    if decimal_comma and "," in t and "." not in t:
        t = t.replace(",", ".")
    return float(t)


def parse(text: str) -> dict:
    if text is None or not str(text).strip():
        raise DragCsvError("the file is empty")
    text = str(text).lstrip("\ufeff")
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise DragCsvError("the file has no rows, only comments or blank lines")
    notes = []
    delim = None
    m = re.match(r"^\s*sep=(.)\s*$", lines[0], re.I)
    if m:                                   # Excel's separator line
        delim = m.group(1)
        lines = lines[1:]
        if not lines:
            raise DragCsvError("the file has a sep= line and nothing else")
    if len(lines) > MAX_ROWS + 1:
        raise DragCsvError(f"the file has {len(lines)} rows; a drag table of more than {MAX_ROWS} is not expected")
    if delim is None:
        sample = "\n".join(lines[:20])
        delim = "\t" if "\t" in sample else ";" if ";" in sample else ","
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO("\n".join(lines)), delimiter=delim)]
    decimal_comma = delim != ","

    def numeric(r):
        try:
            [_num(c, decimal_comma) for c in r[:2]]
            return len(r) >= 2
        except ValueError:
            return False

    # the header: the last non-numeric row before the first numeric one; rows above it are titles
    first = next((k for k, r in enumerate(rows) if numeric(r)), None)
    if first is None:
        raise DragCsvError("the file has no row of numbers: " + (f"its first row is {', '.join(rows[0])}" if rows else ""))
    head, skipped = None, []
    for k in range(first - 1, -1, -1):
        r = rows[k]
        if any(_is_mach(h) for h in r) and any(_is_cd(h) for h in r):
            head = r
            skipped = rows[:k]
            units = rows[k + 1:first]
            break
    else:
        units = []
        if first:
            found = "; ".join(", ".join(r) for r in rows[:first])
            raise DragCsvError(f"no row names a Mach column and a Cd (or Cx) column; the rows above the numbers are: "
                               f"{found}. Name the columns Mach and Cd, or leave the header out and put Mach first")
    if skipped:
        notes.append(f"{len(skipped)} line{'s' if len(skipped) > 1 else ''} above the header skipped")
    if units:
        notes.append(f"the row under the header ({', '.join(units[0])}) read as units and skipped")
    body = rows[first:]
    ioff = None
    if head is not None:
        # a column named exactly Mach (or M) wins over one that only starts so; of several coefficient columns, the one
        # named total, then the first that is not a power-off one (review/REVIEW_10.md B2: m/s was read as Mach and
        # Cd_friction picked over Cd_total)
        machs = [i for i, h in enumerate(head) if _is_mach(h)]
        im = next((i for i in machs if _exact(head[i], ("mach", "m", "ma"))), machs[0])
        cds = [i for i, h in enumerate(head) if i != im and _is_cd(h)]
        on = [i for i in cds if not _off(head[i])]
        ic = next((i for i in on if "total" in _norm(head[i])), on[0] if on else cds[0])
        ioff = next((i for i in cds if i != ic and _off(head[i])), None)
        if not on:
            notes.append(f"the only coefficient column, '{head[ic]}', is named power-off; it is read as the Cd")
        used = {im, ic} | ({ioff} if ioff is not None else set())
        if len(head) > len(used):
            notes.append(f"Mach from the column '{head[im]}' and Cd from '{head[ic]}'"
                         + (f", power-off Cd from '{head[ioff]}'" if ioff is not None else "")
                         + "; the other columns ignored")
        elif ioff is not None:
            notes.append(f"the power-off Cd from the column '{head[ioff]}'")
    else:
        im, ic = 0, 1
        width = len(body[0])
        # every piece a whole number, three or more to a row: decimal commas split on (rows of 0,5,0,35 were read as
        # Mach 0 twice, review/REVIEW_10.md B3)
        if delim == "," and width >= 3 and all(re.fullmatch(r"-?\d+", c) for r in body for c in r if c != ""):
            raise DragCsvError("this looks like decimal commas in a comma-separated file (each row splits into "
                               f"{width} pieces, like {','.join(body[0])}); save it with semicolons between the "
                               "columns, or with decimal points")
        if width > 2:
            notes.append(f"no header: column 1 is read as Mach and column 2 as Cd; the other {width - 2} ignored")
    if head is not None and delim == "," and len(body[0]) > len(head):
        raise DragCsvError(f"the header has {len(head)} columns and the first row of numbers {len(body[0])}: decimal "
                           "commas in a comma-separated file split every number in two. Save it with semicolons "
                           "between the columns, or with decimal points")
    pts = []
    for k, r in enumerate(body, start=first + 1):
        need = max(im, ic, ioff if ioff is not None else 0)
        if len(r) <= need:
            raise DragCsvError(f"line {k} has {len(r)} column{'s' if len(r) != 1 else ''}, not the {need + 1} the "
                               "table needs")
        if ioff is not None and not r[ioff].strip():
            # a blank power-off cell: the power-off table is left out, rather than the whole file refused as if the
            # Mach and Cd were not numbers (review/REVIEW_10.md B2)
            notes[:] = [n for n in notes if "power-off Cd from" not in n]
            notes.append(f"line {k} has no power-off Cd, so no power-off table is read")
            ioff = None
            pts = [(m, c, None, kk) for m, c, _o, kk in pts]
        try:
            vals = [_num(r[i], decimal_comma) for i in (im, ic) + ((ioff,) if ioff is not None else ())]
        except ValueError:
            raise DragCsvError(f"line {k}: {', '.join(r)} - the Mach and Cd are not both numbers") from None
        if not all(math.isfinite(v) and v >= 0 for v in vals):
            raise DragCsvError(f"line {k}: {', '.join(r)} - the Mach and Cd must be finite and not negative")
        if any(v > CD_MAX for v in vals[1:]):
            raise DragCsvError(f"line {k}: a Cd of {max(vals[1:]):g} is above {CD_MAX:g}, more than any launch "
                               "vehicle's (about 0.2 to 1.5): is the column in other units, or a force?")
        pts.append((vals[0], vals[1], vals[2] if len(vals) > 2 else None, k))
    if len(pts) < 2:
        raise DragCsvError(f"the file has {len(pts)} data row{'s' if len(pts) != 1 else ''}; a drag table needs at least 2")
    if any(b[0] < a[0] for a, b in zip(pts, pts[1:])):
        pts.sort(key=lambda p: p[0])
        notes.append("the rows were not in rising Mach and have been sorted")
    for a, b in zip(pts, pts[1:]):
        if b[0] == a[0]:
            raise DragCsvError(f"lines {a[3]} and {b[3]} are both at Mach {a[0]:g}; keep one of them")
    if pts[0][0] > 0.3:
        notes.append(f"the table starts at Mach {pts[0][0]:g}: below that the first Cd is held")
    if pts[-1][0] < 3.0:
        notes.append(f"the table ends at Mach {pts[-1][0]:g}: above that the last Cd is held")
    return {"mach": [p[0] for p in pts], "cd": [p[1] for p in pts],
            "cd_off": [p[2] for p in pts] if ioff is not None else None, "notes": notes}
