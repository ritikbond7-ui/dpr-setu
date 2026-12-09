"""Unit tests for the formula_eval arithmetic evaluator."""

from dprsetu.checks.formula_eval import evaluate_formula


def _resolve(vals):
    def resolve(sheet, coord):
        return vals.get((sheet, coord))
    return resolve


def test_plain_arithmetic_and_percent():
    r = _resolve({("S", "C21"): 1000.0})
    assert evaluate_formula("=+C21*1%", "S", r) == 10.0
    assert evaluate_formula("=C21+C21*18%", "S", r) == 1180.0
    assert evaluate_formula("=500000000/1.18", "S", r) == 500000000 / 1.18
    assert evaluate_formula("=(2+3)*4", "S", r) == 20.0


def test_sum_range_and_cross_sheet():
    vals = {("S", "C4"): 10.0, ("S", "C5"): None, ("S", "C6"): "text",
            ("Abs-Drain", "G12"): 316282902.0}
    r = _resolve(vals)
    assert evaluate_formula("=SUM(C4:C6)", "S", r) == 10.0
    assert evaluate_formula("=+'Abs-Drain'!G12", "S", r) == 316282902.0


def test_round_family_excel_semantics():
    r = _resolve({})
    assert evaluate_formula("=ROUND(2.5,0)", "S", r) == 3.0
    assert evaluate_formula("=ROUND(-2.5,0)", "S", r) == -3.0
    # ROUNDUP with a fractional digit count truncates the count, as Excel does.
    assert evaluate_formula("=ROUNDUP(168070653.64,0.01)", "S", r) == 168070654.0
    assert evaluate_formula("=ROUNDDOWN(2.9,0)", "S", r) == 2.0


def test_error_precedent_fails_evaluation():
    r = _resolve({("S", "C1"): "#REF!", ("S", "C2"): 5.0})
    assert evaluate_formula("=SUM(C1:C2)", "S", r) is None
    assert evaluate_formula("=C1*2", "S", r) is None


def test_unsupported_constructs_return_none():
    r = _resolve({("S", "C1"): 5.0})
    assert evaluate_formula("=VLOOKUP(C1,A:B,2)", "S", r) is None
    assert evaluate_formula("=#REF!", "S", r) is None
    assert evaluate_formula("=LET(x,1,x)", "S", r) is None
    assert evaluate_formula("not a formula", "S", r) is None


def test_bare_ref_returns_resolved_value_even_text():
    r = _resolve({("Mes-X", "A5"): "Sub Estimate No. 7 : Foo"})
    assert evaluate_formula("=+'Mes-X'!A5", "S", r) == "Sub Estimate No. 7 : Foo"
