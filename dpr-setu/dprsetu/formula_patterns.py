"""Generic formula-pattern forensics for estimate workbooks.

The value-recalculation pass used elsewhere in DPR-Setu proves that a
workbook's cached values agree with its formulas. It cannot prove the
formulas themselves are the *intended* ones. This module looks for the four
structural defect patterns that recalculation is blind to:

(a) **R1C1 pattern breaks** — a formula cell whose R1C1 pattern differs from
    the dominant pattern of the row / column run it sits in (a hand-edited
    formula inside an otherwise uniform block).
(b) **SUM-range truncation** — a ``SUM`` whose range stops short of the
    contiguous data block it is summing (rows/columns silently dropped).
(c) **Hard-coded constants inside formulas** — numeric literals baked into a
    formula (the ``=500000000/1.18`` pattern) instead of a reference to the
    sheet that is supposed to substantiate the amount.
(d) **Constants inside formula columns** — a bare numeric value sitting in a
    column whose neighbouring cells are formulas (a pasted-over formula).

The module is deliberately workbook-format level only: it takes an openpyxl
workbook (or a path) and returns :class:`PatternHit` records. It knows
nothing about DPR semantics; the check layer decides what a hit means.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

# ---------------------------------------------------------------------------
# Hit record
# ---------------------------------------------------------------------------


@dataclass
class PatternHit:
    """One structural formula-pattern anomaly."""

    kind: str            # pattern-break | sum-truncation | hard-coded-constant |
                         # constant-in-formula-column
    sheet: str
    cell: str            # A1 address of the anomalous cell
    detail: str          # plain-language explanation
    formula: Optional[str] = None       # the cell's formula, if it has one
    value: Optional[float] = None       # cached value, when numeric
    context: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "kind": self.kind, "sheet": self.sheet, "cell": self.cell,
            "detail": self.detail, "formula": self.formula,
            "value": self.value, "context": self.context,
        }


# ---------------------------------------------------------------------------
# R1C1 normalisation
# ---------------------------------------------------------------------------

_REF_RE = re.compile(
    r"(?P<sheet>(?:'[^']+'|[A-Za-z0-9_.]+)!)?"
    r"(?P<colabs>\$?)(?P<col>[A-Za-z]{1,3})(?P<rowabs>\$?)(?P<row>\d+)"
)
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
_STR_RE = re.compile(r'"[^"]*"')


def r1c1_pattern(formula: str, row: int, col: int) -> str:
    """Normalise an A1 formula to an R1C1 pattern relative to (row, col).

    ``=X9*10000`` at Y9 becomes ``=R[0]C[-1]*10000``; two cells share a
    pattern iff they apply the same relative computation. Absolute
    (``$``) references keep their absolute address. String literals are
    masked so their digits are never mistaken for references.
    """
    masked = _STR_RE.sub('""', str(formula))

    def _sub(m: "re.Match[str]") -> str:
        ref_col = column_index_from_string(m.group("col").upper())
        ref_row = int(m.group("row"))
        sheet = m.group("sheet") or ""
        cpart = f"C[{ref_col}]" if m.group("colabs") else f"C[{ref_col - col}]"
        rpart = f"R[{ref_row}]" if m.group("rowabs") else f"R[{ref_row - row}]"
        return f"{sheet}{rpart}{cpart}"

    return _REF_RE.sub(_sub, masked)


def formula_literals(formula: str) -> List[float]:
    """Numeric literals appearing in a formula body (references excluded)."""
    masked = _STR_RE.sub('""', str(formula))
    masked = _REF_RE.sub("REF", masked)
    out = []
    for m in _NUM_RE.finditer(masked):
        try:
            out.append(float(m.group(0)))
        except ValueError:
            pass
    return out


# ---------------------------------------------------------------------------
# (a) R1C1 pattern breaks in row / column runs
# ---------------------------------------------------------------------------


def _runs(indices: Sequence[int]) -> Iterable[List[int]]:
    """Split sorted indices into runs of consecutive values (gaps <= 1 step
    of one empty cell are bridged, matching how abstract blocks are laid out
    with occasional blank separator rows)."""
    if not indices:
        return
    run = [indices[0]]
    for idx in indices[1:]:
        if idx - run[-1] <= 2:
            run.append(idx)
        else:
            yield run
            run = [idx]
    yield run


def detect_pattern_breaks(formulas: Dict[Tuple[int, int], str],
                          min_run: int = 4) -> List[PatternHit]:
    """Flag formula cells breaking the dominant R1C1 pattern of their run.

    ``formulas`` maps (row, col) -> formula string for one sheet; the sheet
    name is attached by the caller via ``sheet=`` on the returned hits'
    placeholder (empty string here).
    """
    hits: List[PatternHit] = []

    def _scan(groups: Dict[int, List[int]], axis: str) -> None:
        for fixed, positions in groups.items():
            for run in _runs(sorted(positions)):
                if len(run) < min_run:
                    continue
                pats = {}
                for pos in run:
                    key = (pos, fixed) if axis == "column" else (fixed, pos)
                    r, c = key
                    if key in formulas:
                        pats[pos] = r1c1_pattern(formulas[key], r, c)
                if len(pats) < min_run:
                    continue
                dominant, dom_count = Counter(pats.values()).most_common(1)[0]
                if dom_count < max(3, int(0.6 * len(pats))):
                    continue
                for pos, pat in pats.items():
                    if pat != dominant:
                        key = (pos, fixed) if axis == "column" else (fixed, pos)
                        r, c = key
                        hits.append(PatternHit(
                            kind="pattern-break", sheet="",
                            cell=f"{get_column_letter(c)}{r}",
                            detail=(f"{axis} run dominant pattern {dominant!r} "
                                    f"({dom_count} of {len(pats)} cells); this "
                                    f"cell uses {pat!r}"),
                            formula=formulas[key],
                            context={"axis": axis, "dominant_pattern": dominant,
                                     "pattern": pat, "run_length": len(pats)},
                        ))

    by_row: Dict[int, List[int]] = defaultdict(list)
    by_col: Dict[int, List[int]] = defaultdict(list)
    for (r, c) in formulas:
        by_row[r].append(c)
        by_col[c].append(r)
    _scan(by_row, "row")
    _scan(by_col, "column")
    return hits


# ---------------------------------------------------------------------------
# (b) SUM-range truncation
# ---------------------------------------------------------------------------

_SUM_RE = re.compile(
    r"SUM\(\s*(?:'[^']+'|[A-Za-z0-9_.]+!)?"
    r"\$?([A-Za-z]{1,3})\$?(\d+)\s*:\s*\$?([A-Za-z]{1,3})\$?(\d+)\s*\)",
    re.I,
)


def _is_filled(values: Dict[Tuple[int, int], object], r: int, c: int) -> bool:
    v = values.get((r, c))
    return v is not None and v != ""


def detect_sum_truncation(
        formulas: Dict[Tuple[int, int], str],
        filled: Dict[Tuple[int, int], object]) -> List[PatternHit]:
    """Flag SUM ranges that stop short of their contiguous data block.

    For a single-column SUM range, the block is extended upward/downward
    while the neighbouring cells in that column are filled; if filled cells
    exist immediately beyond either end of the range (and the SUM cell
    itself is not inside the range), the range is reported as truncated.
    The mirror check is applied to single-row ranges.
    """
    hits: List[PatternHit] = []
    for (r, c), formula in formulas.items():
        for m in _SUM_RE.finditer(str(formula)):
            c1 = column_index_from_string(m.group(1).upper())
            r1, c2, r2 = int(m.group(2)), column_index_from_string(
                m.group(3).upper()), int(m.group(4))
            if c1 == c2 and r1 != r2:  # vertical range
                lo, hi = min(r1, r2), max(r1, r2)
                beyond = []
                rr = hi + 1
                while _is_filled(filled, rr, c1) and rr != r:
                    beyond.append(rr)
                    rr += 1
                rr = lo - 1
                while rr >= 1 and _is_filled(filled, rr, c1) and rr != r:
                    beyond.append(rr)
                    rr -= 1
                # Only the cells *immediately* beyond the range that belong
                # to the same contiguous block count; a filled SUM cell row
                # itself terminates the block.
                extra = [b for b in beyond
                         if abs(b - hi) <= len(beyond) or abs(b - lo) <= len(beyond)]
                if beyond:
                    hits.append(PatternHit(
                        kind="sum-truncation", sheet="",
                        cell=f"{get_column_letter(c)}{r}",
                        detail=(f"SUM range {get_column_letter(c1)}{lo}:"
                                f"{get_column_letter(c2)}{hi} stops short of "
                                f"the contiguous filled block in column "
                                f"{get_column_letter(c1)}; filled rows beyond "
                                f"the range: {sorted(set(beyond))}"),
                        formula=formula,
                        context={"range": f"{get_column_letter(c1)}{lo}:"
                                          f"{get_column_letter(c2)}{hi}",
                                 "beyond_rows": sorted(set(beyond))},
                    ))
            elif r1 == r2 and c1 != c2:  # horizontal range
                lo, hi = min(c1, c2), max(c1, c2)
                beyond = []
                cc = hi + 1
                while _is_filled(filled, r1, cc) and cc != c:
                    beyond.append(cc)
                    cc += 1
                cc = lo - 1
                while cc >= 1 and _is_filled(filled, r1, cc) and cc != c:
                    beyond.append(cc)
                    cc -= 1
                if beyond:
                    hits.append(PatternHit(
                        kind="sum-truncation", sheet="",
                        cell=f"{get_column_letter(c)}{r}",
                        detail=(f"SUM range {get_column_letter(lo)}{r1}:"
                                f"{get_column_letter(hi)}{r2} stops short of "
                                f"the contiguous filled block in row {r1}; "
                                f"filled columns beyond the range: "
                                f"{sorted(set(beyond))}"),
                        formula=formula,
                        context={"range": f"{get_column_letter(lo)}{r1}:"
                                          f"{get_column_letter(hi)}{r2}",
                                 "beyond_cols": sorted(set(beyond))},
                    ))
    return hits


# ---------------------------------------------------------------------------
# (c) Hard-coded constants inside formulas
# ---------------------------------------------------------------------------

# Literals that are structural in ordinary spreadsheet arithmetic (percent
# bases, unit scales) and are not, on their own, evidence of a hard-coded
# amount. Amount-scale literals (>= 1000, or any literal in a formula that
# contains no cell reference at all) are always reported.
_BENIGN_LITERALS = {0.0, 1.0, -1.0, 2.0, 10.0, 12.0, 100.0, 1000.0}


def detect_hardcoded_constants(
        formulas: Dict[Tuple[int, int], str],
        min_abs: float = 1000.0) -> List[PatternHit]:
    """Flag amount-scale numeric literals baked into formulas.

    A formula with *no* cell reference at all (e.g. ``=500000000/1.18``) is
    flagged whatever the literal size, because the amount then has no
    traceable source anywhere in the workbook.
    """
    hits: List[PatternHit] = []
    for (r, c), formula in formulas.items():
        lits = formula_literals(formula)
        if not lits:
            continue
        has_ref = bool(_REF_RE.search(_STR_RE.sub('""', str(formula))))
        big = [x for x in lits if abs(x) >= min_abs]
        if big or not has_ref:
            flagged = big if big else [x for x in lits
                                       if x not in _BENIGN_LITERALS]
            if not flagged:
                continue
            hits.append(PatternHit(
                kind="hard-coded-constant", sheet="",
                cell=f"{get_column_letter(c)}{r}",
                detail=(f"formula contains hard-coded literal(s) {flagged} "
                        f"({'no cell reference at all' if not has_ref else 'alongside references'})"),
                formula=formula,
                context={"literals": flagged, "has_reference": has_ref},
            ))
    return hits


# ---------------------------------------------------------------------------
# (d) Constants inside formula columns
# ---------------------------------------------------------------------------


def detect_constants_in_formula_columns(
        formulas: Dict[Tuple[int, int], str],
        values: Dict[Tuple[int, int], object]) -> List[PatternHit]:
    """Flag numeric constants sandwiched between formulas in one column.

    A cell qualifies when it holds a bare number, the nearest filled cells
    above and below it in the same column are both formulas, and the column
    run around it is predominantly formula-driven (>= 3 formulas).
    """
    hits: List[PatternHit] = []
    by_col: Dict[int, List[int]] = defaultdict(list)
    for (r, c) in set(formulas) | set(values):
        by_col[c].append(r)
    for c, rows in by_col.items():
        rows = sorted(rows)
        for r in rows:
            if (r, c) in formulas:
                continue
            v = values.get((r, c))
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                continue
            above = [x for x in rows if x < r]
            below = [x for x in rows if x > r]
            if not above or not below:
                continue
            near_above = max(above)
            near_below = min(below)
            if (near_above, c) not in formulas or (near_below, c) not in formulas:
                continue
            col_formulas = sum(1 for x in rows if (x, c) in formulas)
            if col_formulas < 3:
                continue
            hits.append(PatternHit(
                kind="constant-in-formula-column", sheet="",
                cell=f"{get_column_letter(c)}{r}",
                detail=(f"bare numeric constant {v} sits between formula "
                        f"cells {get_column_letter(c)}{near_above} and "
                        f"{get_column_letter(c)}{near_below} in a column "
                        f"with {col_formulas} formula cells"),
                value=float(v),
                context={"above": f"{get_column_letter(c)}{near_above}",
                         "below": f"{get_column_letter(c)}{near_below}",
                         "column_formula_count": col_formulas},
            ))
    return hits


# ---------------------------------------------------------------------------
# Workbook driver
# ---------------------------------------------------------------------------


def analyze_sheet(formula_grid: Dict[Tuple[int, int], str],
                  value_grid: Dict[Tuple[int, int], object],
                  sheet: str) -> List[PatternHit]:
    """Run all four detectors over one sheet's formula/value grids."""
    filled = {k: v for k, v in value_grid.items()
              if v is not None and v != ""}
    for k in formula_grid:
        filled.setdefault(k, "=")
    hits: List[PatternHit] = []
    for detector, args in (
        (detect_pattern_breaks, (formula_grid,)),
        (detect_sum_truncation, (formula_grid, filled)),
        (detect_hardcoded_constants, (formula_grid,)),
        (detect_constants_in_formula_columns, (formula_grid, value_grid)),
    ):
        for hit in detector(*args):
            hit.sheet = sheet
            hits.append(hit)
    return hits


def analyze_workbook(path: str,
                     sheets: Optional[Sequence[str]] = None) -> List[PatternHit]:
    """Run all detectors over a workbook file (formulas + cached values)."""
    wb_f = openpyxl.load_workbook(path, data_only=False, read_only=True)
    wb_v = openpyxl.load_workbook(path, data_only=True, read_only=True)
    hits: List[PatternHit] = []
    try:
        names = list(sheets) if sheets else wb_f.sheetnames
        for name in names:
            ws_f = wb_f[name]
            ws_v = wb_v[name]
            formulas: Dict[Tuple[int, int], str] = {}
            for row in ws_f.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        formulas[(cell.row, cell.column)] = cell.value
            values: Dict[Tuple[int, int], object] = {}
            for row in ws_v.iter_rows():
                for cell in row:
                    if cell.value is not None:
                        values[(cell.row, cell.column)] = cell.value
            hits.extend(analyze_sheet(formulas, values, name))
    finally:
        wb_f.close()
        wb_v.close()
    return hits
