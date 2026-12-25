"""A drag table read from a CSV file: Mach in one column, the drag coefficient (Cd, also written Cx) in another.

Asked for 2026-12-24: a wind-tunnel or CFD table usually arrives as a spreadsheet export, and typing thirty pairs into
two comma lists invites a slip. What it accepts:

* a comma, semicolon or tab between the columns; with semicolons or tabs a decimal comma is read too (``0,35``), as a
  European spreadsheet writes it;
* a header row or none. With a header, the Mach column is the one named Mach (or M), and the coefficient the one named
  Cd, Cx, CD0 or drag; without one, the first column is Mach and the second the coefficient;
* blank lines and lines starting with ``#``, skipped;
* rows in any order: they are sorted by Mach, and the note says so. Two rows at the same Mach are refused, since the
  table could only keep one of them.

What it gives is `{"mach": [...], "cd": [...], "notes": [...]}`, for `mission.aerodynamics.mach_table` and
`cd_table`. A file it cannot read is refused with the line at fault (DragCsvError).
"""
from __future__ import annotations

import csv
import io
import re

MAX_ROWS = 2000                      # a drag table, not a trajectory log: refuse something that is plainly not one


class DragCsvError(ValueError):
    pass


_MACH = re.compile(r"^(mach|m|ma|mach number|mach_number)(\s*[\[(].*)?$", re.I)
_CD = re.compile(r"^(cd|cx|c_d|c_x|cd0|cx0|drag|drag coefficient|drag_coefficient|cd total|cd_total)(\s*[\[(].*)?$", re.I)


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
    if len(lines) > MAX_ROWS + 1:
        raise DragCsvError(f"the file has {len(lines)} rows; a drag table of more than {MAX_ROWS} is not expected")
    first = lines[0]
    delim = "\t" if "\t" in first else ";" if ";" in first else ","
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO("\n".join(lines)), delimiter=delim)]
    decimal_comma = delim != ","
    notes = []

    def numeric(r):
        try:
            [_num(c, decimal_comma) for c in r[:2]]
            return len(r) >= 2
        except ValueError:
            return False

    im, ic, body, start = 0, 1, rows, 1
    if not numeric(rows[0]):
        head = rows[0]
        im = next((i for i, h in enumerate(head) if _MACH.match(h)), None)
        ic = next((i for i, h in enumerate(head) if _CD.match(h)), None)
        if im is None or ic is None:
            missing = " and ".join(w for w, i in (("Mach", im), ("Cd (or Cx)", ic)) if i is None)
            raise DragCsvError(f"the header {', '.join(head)!s} names no {missing} column; name them Mach and Cd, or "
                               "leave the header out and put Mach first and Cd second")
        body, start = rows[1:], 2
    elif len(rows[0]) > 2:
        notes.append(f"no header: column 1 is read as Mach and column 2 as Cd; the other {len(rows[0]) - 2} ignored")
    if len(rows[0]) > 2 and start == 2:
        notes.append(f"Mach from the column '{rows[0][im]}' and Cd from '{rows[0][ic]}'; the other columns ignored")
    pts = []
    for k, r in enumerate(body, start=start):
        if len(r) <= max(im, ic):
            raise DragCsvError(f"data row {k} has {len(r)} column{'s' if len(r) != 1 else ''}, not the "
                               f"{max(im, ic) + 1} the table needs")
        try:
            m, c = _num(r[im], decimal_comma), _num(r[ic], decimal_comma)
        except ValueError:
            raise DragCsvError(f"data row {k}: '{r[im]}' and '{r[ic]}' are not both numbers") from None
        if not (m >= 0 and c >= 0) or m != m or c != c or m == float("inf") or c == float("inf"):
            raise DragCsvError(f"data row {k}: Mach {r[im]} and Cd {r[ic]} must both be finite and not negative")
        pts.append((m, c, k))
    if len(pts) < 2:
        raise DragCsvError(f"the file has {len(pts)} data row{'s' if len(pts) != 1 else ''}; a drag table needs at least 2")
    if any(b[0] < a[0] for a, b in zip(pts, pts[1:])):
        pts.sort(key=lambda p: p[0])
        notes.append("the rows were not in rising Mach and have been sorted")
    for a, b in zip(pts, pts[1:]):
        if b[0] == a[0]:
            raise DragCsvError(f"rows {a[2]} and {b[2]} are both at Mach {a[0]:g}; keep one of them")
    if pts[0][0] > 0.3:
        notes.append(f"the table starts at Mach {pts[0][0]:g}: below that the first Cd is held")
    if pts[-1][0] < 3.0:
        notes.append(f"the table ends at Mach {pts[-1][0]:g}: above that the last Cd is held")
    return {"mach": [p[0] for p in pts], "cd": [p[1] for p in pts], "notes": notes}
