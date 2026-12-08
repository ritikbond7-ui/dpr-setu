"""Unit tests for the generic formula-pattern detectors (synthetic fixtures)."""

import openpyxl

from dprsetu import formula_patterns as fp


def _wb(tmp_path, sheets):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        ws = book.create_sheet(name)
        for row in rows:
            ws.append(row)
    path = tmp_path / "fixture.xlsx"
    book.save(str(path))
    return str(path)


# (a) R1C1 pattern break ----------------------------------------------------

def test_r1c1_pattern_normalises_relative_refs():
    assert fp.r1c1_pattern("=X9*10000", 9, 25) == "=R[0]C[-1]*10000"
    assert fp.r1c1_pattern("=X10*10000", 10, 25) == "=R[0]C[-1]*10000"


def test_pattern_break_detected_in_column_run():
    formulas = {(r, 3): f"=B{r}*2" for r in range(2, 9)}
    formulas[(5, 3)] = "=B5*3"  # the odd one out
    hits = fp.detect_pattern_breaks(formulas)
    assert [h.cell for h in hits] == ["C5"]
    assert hits[0].kind == "pattern-break"


def test_uniform_column_has_no_break():
    formulas = {(r, 3): f"=B{r}*2" for r in range(2, 9)}
    assert fp.detect_pattern_breaks(formulas) == []


# (b) SUM-range truncation ---------------------------------------------------

def test_sum_truncation_detected():
    formulas = {(8, 1): "=SUM(A2:A6)"}
    filled = {(r, 1): r for r in range(2, 8)}  # data actually runs to row 7
    hits = fp.detect_sum_truncation(formulas, filled)
    assert len(hits) == 1
    assert hits[0].kind == "sum-truncation"
    assert 7 in hits[0].context["beyond_rows"]


def test_sum_covering_full_block_is_clean():
    formulas = {(8, 1): "=SUM(A2:A7)"}
    filled = {(r, 1): r for r in range(2, 8)}
    assert fp.detect_sum_truncation(formulas, filled) == []


# (c) Hard-coded constants ---------------------------------------------------

def test_hardcoded_amount_flagged():
    hits = fp.detect_hardcoded_constants({(28, 3): "=500000000/1.18"})
    assert len(hits) == 1
    assert 500000000.0 in hits[0].context["literals"]
    assert hits[0].context["has_reference"] is False


def test_percentage_formula_not_flagged():
    assert fp.detect_hardcoded_constants({(3, 3): "=C2*18/100"}) == []
    assert fp.detect_hardcoded_constants({(3, 3): "=SUM(C2:C9)"}) == []


# (d) Constants inside formula columns ---------------------------------------

def test_constant_in_formula_column_detected():
    formulas = {(r, 3): f"=B{r}*10000" for r in (6, 7, 8, 10, 11)}
    values = {(r, 3): 100.0 for r in (6, 7, 8, 10, 11)}
    values[(9, 3)] = 59347612  # pasted-over formula
    hits = fp.detect_constants_in_formula_columns(formulas, values)
    assert [h.cell for h in hits] == ["C9"]


def test_constant_at_block_edge_not_flagged():
    formulas = {(r, 3): f"=B{r}*10000" for r in (6, 7, 8)}
    values = {(9, 3): 12345}  # below the block, not sandwiched
    assert fp.detect_constants_in_formula_columns(formulas, values) == []


# End-to-end on a synthetic workbook ------------------------------------------

def test_analyze_workbook_finds_all_four_kinds(tmp_path):
    path = _wb(tmp_path, {"Sheet1": [
        [10, "=A1*2", "=500000000/1.18"],
        [20, "=A2*2", None],
        [30, "=A3*2", None],
        [40, 999, None],          # constant inside formula column B
        [50, "=A5*2", None],
        [60, "=A6*3", None],      # pattern break in column B
        [None, "=SUM(B1:B5)", None],  # truncated: B6 also filled
    ]})
    hits = fp.analyze_workbook(path)
    kinds = {h.kind for h in hits}
    assert "hard-coded-constant" in kinds
    assert "constant-in-formula-column" in kinds
    assert "pattern-break" in kinds
    assert "sum-truncation" in kinds
