"""Unit tests for RECAP Layer 3: per-cell formula / label recompute.

The fixture mirrors the sample RECAP family's shape (sub line feeding a
civil total, cess, an (A) total, and a centages block whose lines are
declared as rates on (A) under roman-numeral markers with a labelled
sum total) — small enough that every expected value is known exactly.
"""

from dprsetu.checks import recap

from conftest import ABSTRACT_ROWS, make_corpus, wb_doc

# values view (row, [marker, label, amount])
ROWS = [
    ["Recapitulation", "Sub Estimate", "Amount (Rs.)"],
    [None, "Sub Estimate No. 1 : Road Works", 14000],
    [None, "Total Civil Cost", 14000],
    [None, "Labour Cess @ 1%", 140],
    ["(A)", "Total (A)", 14140],
    ["v", "Contingencies @ 1% on (A)", 141.4],
    ["vi", "Supervision Charges @ 1% on (A)", 141.4],
    ["(C)", "Total Centages (v+vi)", 282.8],
]
# formula view for the same rows
FORMULAS = [
    ["Recapitulation", "Sub Estimate", "Amount (Rs.)"],
    [None, "Sub Estimate No. 1 : Road Works", "='Abs-Road'!E5"],
    [None, "Total Civil Cost", "=SUM(C2:C2)"],
    [None, "Labour Cess @ 1%", "=+C3*1%"],
    ["(A)", "Total (A)", "=C3+C4"],
    ["v", "Contingencies @ 1% on (A)", "=+C5*1%"],
    ["vi", "Supervision Charges @ 1% on (A)", "=+C5*1%"],
    ["(C)", "Total Centages (v+vi)", "=SUM(C6:C7)"],
]


def _corpus(rows=None, formulas=None):
    sheets = {"Abs-Road": [list(r) for r in ABSTRACT_ROWS],
              "RECAP": rows if rows is not None else [list(r) for r in ROWS]}
    fsheets = {"Abs-Road": [list(r) for r in ABSTRACT_ROWS],
               "RECAP": formulas if formulas is not None
               else [list(r) for r in FORMULAS]}
    return make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", sheets,
                                         formula_sheets=fsheets)])


def _layer3(outcome):
    return [f for f in outcome.findings
            if "own formula produces" in f.title
            or "rate declared in its own label" in f.title
            or "sum of its labelled components" in f.title]


def test_consistent_recap_layer3_silent():
    outcome = recap.run(_corpus())
    assert _layer3(outcome) == []


def test_formula_amount_mismatch_flagged():
    rows = [list(r) for r in ROWS]
    rows[3][2] = 999  # cess cached value no longer matches =+C3*1%
    outcome = recap.run(_corpus(rows=rows))
    hits = [f for f in _layer3(outcome)
            if "own formula produces" in f.title and "row 4" in f.title]
    assert len(hits) == 1
    assert hits[0].evidence[0].values["recomputed"] == 140.0


def test_constant_rate_line_flagged():
    # SD-19 pattern: the formula is replaced by a hard-coded constant at
    # 10x the labelled rate on (A).
    rows = [list(r) for r in ROWS]
    formulas = [list(r) for r in FORMULAS]
    rows[5][2] = 1414.0
    formulas[5][2] = 1414.0
    outcome = recap.run(_corpus(rows=rows, formulas=formulas))
    hits = [f for f in _layer3(outcome) if "rate declared" in f.title]
    assert len(hits) == 1
    assert hits[0].severity == "Major"
    assert hits[0].evidence[0].values["expected"] == 141.4


def test_constant_labelled_sum_flagged():
    # SD-26 pattern: the centages total's SUM formula is replaced by a
    # constant differing by a few rupees from the components' sum.
    rows = [list(r) for r in ROWS]
    formulas = [list(r) for r in FORMULAS]
    rows[7][2] = 285.3  # Rs 2.50 above the components' sum: past the Rs 2
    formulas[7][2] = 285.3  # exact band, small in relative terms -> Minor
    outcome = recap.run(_corpus(rows=rows, formulas=formulas))
    hits = [f for f in _layer3(outcome) if "labelled components" in f.title]
    assert len(hits) == 1
    assert hits[0].severity == "Minor"
    assert hits[0].evidence[0].values["recomputed_sum"] == 282.8


def test_broken_precedent_recomputed_from_its_formula():
    # (A)'s cached value is an error string; the rate line's expectation
    # must still be computable from (A)'s own formula.
    rows = [list(r) for r in ROWS]
    formulas = [list(r) for r in FORMULAS]
    rows[4][2] = "#NAME?"
    rows[5][2] = 1414.0
    formulas[5][2] = 1414.0
    outcome = recap.run(_corpus(rows=rows, formulas=formulas))
    hits = [f for f in _layer3(outcome) if "rate declared" in f.title]
    assert len(hits) == 1
