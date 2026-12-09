"""Unit tests for the workbook-hygiene check."""

from dprsetu.checks import hygiene

from conftest import estimate_sheets, make_corpus, wb_doc


def _run(sheets):
    return hygiene.run(make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", sheets)]))


def test_error_value_in_cost_sheet_is_minor():
    sheets = estimate_sheets()
    sheets["Abs-Road"].append([3, "Broken item", 1, 1, "#REF!"])
    outcome = _run(sheets)
    hits = [f for f in outcome.findings if "error values in cost sheet" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


def test_error_value_in_supporting_sheet_is_advisory():
    sheets = estimate_sheets()
    sheets["Notes"] = [["see cell"], ["#VALUE!"]]
    outcome = _run(sheets)
    hits = [f for f in outcome.findings if "supporting sheets" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_duplicate_item_serials_flagged():
    sheets = estimate_sheets()
    sheets["Abs-Road"].insert(4, [2, "Duplicate serial item", 1, 10, 10])
    sheets["Abs-Road"][5] = ["Total Rs.", None, None, None, 14010]
    outcome = _run(sheets)
    hits = [f for f in outcome.findings if "Duplicate item serial numbers" in f.title]
    assert len(hits) == 1
    assert hits[0].evidence[0].values["duplicate_serials"] == [2]


def test_clean_workbook_has_no_findings():
    outcome = _run(estimate_sheets())
    assert outcome.findings == []


# ---------------------------------------------------------------
# extended-pass framing corrections (QA): truncation notes on truncated
# error-cell lists, and the duplicate-declaration collision framing.
# ---------------------------------------------------------------

def _abstract_sheet(no, name, total):
    return [
        [f"Sub Estimate No. {no} : {name}"],
        ["Sr No", "Description", "Quantity", "Rate", "Amount"],
        [1, f"{name} work", 1, total, total],
        ["Total Rs.", None, None, None, total],
        ["Say Rs.", None, None, None, total],
    ]


def test_error_cell_list_truncation_is_noted():
    sheets = estimate_sheets()
    for i in range(8):
        sheets["Abs-Road"].append([10 + i, "Broken item", 1, 1, "#REF!"])
    outcome = _run(sheets)
    hits = [f for f in outcome.findings if "error values in cost sheet" in f.title]
    assert len(hits) == 1
    assert "(first 6 of 8 shown)" in hits[0].description


def test_duplicate_declaration_collision_framing():
    sheets = {
        "ABS Breast Wall": _abstract_sheet(11, "Breast Wall", 1000),
        "ABS Toe Wall": _abstract_sheet(11, "Toe Wall", 2000),
        "ABS Retaining": _abstract_sheet(12, "Retaining Wall", 5000),
        "RECAP": [
            ["Recapitulation", "Sub Estimate", "Amount (Rs.)"],
            [None, "Sub Estimate No. 12: Breast wall", 1000],
            [None, "Total Civil Cost", 1000],
        ],
    }
    outcome = _run(sheets)
    hits = [f for f in outcome.findings if "numbering collision" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"
    assert "not a stale sheet" in hits[0].description


def test_duplicate_declaration_without_recap_match_stays_generic():
    sheets = {
        "ABS Breast Wall": _abstract_sheet(11, "Breast Wall", 1000),
        "ABS Toe Wall": _abstract_sheet(11, "Toe Wall", 2000),
        "RECAP": [["Recapitulation", "Sub Estimate", "Amount (Rs.)"]],
    }
    outcome = _run(sheets)
    hits = [f for f in outcome.findings
            if f.title.startswith("Two abstract sheets declare")]
    assert len(hits) == 1 and hits[0].severity == "Major"


# ---------------------------------------------------------------
# Round-2 sweeps: error-literal formulas in RECAP sheets, and stale
# sub-estimate declaration titles fed by formula from a source sheet.
# ---------------------------------------------------------------

def test_error_literal_formula_in_recap_flagged():
    sheets = estimate_sheets()
    formulas = {k: [list(r) for r in v] for k, v in sheets.items()}
    formulas["RECAP"][5][2] = "=#REF!"
    outcome = hygiene.run(make_corpus(workbooks=[
        wb_doc("Cost Estimate.xlsx", sheets, formula_sheets=formulas)]))
    hits = [f for f in outcome.findings if "error literal" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"
    assert hits[0].evidence[0].values["cells"] == ["R6C3"]


def test_error_literal_formula_outside_recap_not_in_this_sweep():
    sheets = estimate_sheets()
    formulas = {k: [list(r) for r in v] for k, v in sheets.items()}
    formulas["Abs-Road"][2][4] = "=#REF!"
    outcome = hygiene.run(make_corpus(workbooks=[
        wb_doc("Cost Estimate.xlsx", sheets, formula_sheets=formulas)]))
    assert [f for f in outcome.findings if "error literal" in f.title] == []


def test_stale_declaration_title_flagged():
    sheets = estimate_sheets()
    sheets["Mes-Road"] = [["Sub Estimate No. 9 : Road Works"]]
    sheets["Abs-Road"][0] = [None, "Sub Estimate No. 1 : Road Works"]
    formulas = {k: [list(r) for r in v] for k, v in sheets.items()}
    formulas["Abs-Road"][0] = [None, "=+'Mes-Road'!A1"]
    outcome = hygiene.run(make_corpus(workbooks=[
        wb_doc("Cost Estimate.xlsx", sheets, formula_sheets=formulas)]))
    hits = [f for f in outcome.findings if "declaration is stale" in f.title]
    assert len(hits) == 1
    assert hits[0].evidence[0].values["declared_here"] == "1"
    assert hits[0].evidence[0].values["declared_at_source"] == "9"


def test_agreeing_declaration_title_silent():
    sheets = estimate_sheets()
    sheets["Mes-Road"] = [["Sub Estimate No. 1 : Road Works"]]
    sheets["Abs-Road"][0] = [None, "Sub Estimate No. 1 : Road Works"]
    formulas = {k: [list(r) for r in v] for k, v in sheets.items()}
    formulas["Abs-Road"][0] = [None, "=+'Mes-Road'!A1"]
    outcome = hygiene.run(make_corpus(workbooks=[
        wb_doc("Cost Estimate.xlsx", sheets, formula_sheets=formulas)]))
    assert [f for f in outcome.findings if "declaration is stale" in f.title] == []
