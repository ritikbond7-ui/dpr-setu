"""Unit tests for the round-2 auto-recognition adapter: a foreign BOQ
layout (state-PWD TENDER_ITEM_UPLOAD shape) must be recognised and
parsed with no manual mapping, and the estimate-arithmetic rules must
exercise on it. The DPR-family recognition routes must stay preferred.
"""

from dprsetu.checks import estimate
from dprsetu.checks.estimate_data import (estimate_workbook, parse_boq_sheet,
                                          parse_estimate)

from conftest import estimate_sheets, make_corpus, wb_doc

HDR = ["SERIAL No.", "Department", "SOR", "Year", "Item Code", "Description",
       "UOM", "Rate", "Quantity", "Amount", "Ref Serial No"]


def _boq_rows(amount2=3407762, total=4378774, say=43.78774):
    rows = [[None] * 11 for _ in range(9)]
    rows.append(["NIT SCHEDULE FOR UPGRADATION OF A STATE HIGHWAY SECTION "
                 "LENGTH 50.00 KM"] + [None] * 10)
    rows.append(list(HDR))
    rows.append([1, "PWD", "PWD ROAD", 2026, 2.4, "Clearing and grubbing",
                 "Hect.", 52065, 18.65, 971012, 0])
    rows.append([2, "PWD", "PWD ROAD", 2026, "3.2", "Excavation in soil",
                 "Cum", 88, 38724.57, amount2, 0])
    rows.append([3, "PWD", "PWD ROAD", 2026, 2.25, "Parent row", "MT",
                 None, 0, 0, 0])
    rows.append([None, None, None, None, None, None, "Total For work Rs.-",
                 None, None, total, None])
    rows.append([None, None, None, None, None, None, None, None, "Say Rs. -",
                 say, None])
    return rows


def _boq_formulas(rows):
    fs = [list(r) for r in rows]
    fs[13] = [None, None, None, None, None, None, "Total For work Rs.-",
              None, None, "=SUM(J12:J14)", None]
    fs[14] = [None, None, None, None, None, None, None, None, "Say Rs. -",
              "=+J14/100000", None]
    return fs


def _corpus(rows=None, formulas=None):
    rows = rows if rows is not None else _boq_rows()
    sheets = {"TENDER_ITEM_UPLOAD": rows,
              "REFERENCE": [["Code", "Meaning"], ["2.4", "clearing"]]}
    fs = {"TENDER_ITEM_UPLOAD": formulas if formulas is not None
          else _boq_formulas(rows),
          "REFERENCE": [["Code", "Meaning"], ["2.4", "clearing"]]}
    return make_corpus(workbooks=[wb_doc("BOQ_999.xlsx", sheets,
                                         formula_sheets=fs)])


def test_foreign_workbook_recognised():
    name, wb = estimate_workbook(_corpus())
    assert name == "BOQ_999.xlsx" and wb is not None


def test_boq_sheet_parses_items_total_and_say_in_rupees():
    rows = _boq_rows()
    sheet = parse_boq_sheet("TENDER_ITEM_UPLOAD", rows, _boq_formulas(rows))
    assert sheet is not None
    assert len(sheet.items) == 3
    assert sheet.stated_total == 4378774
    # Say is stated in lakhs via '=+J../100000' -> converted to rupees.
    assert sheet.say_total == 4378774.0


def test_estimate_rules_exercise_clean_on_foreign_boq():
    abstracts, recaps = parse_estimate(_corpus())
    assert len(abstracts) == 1 and recaps == {}
    outcome = estimate.run(_corpus())
    assert outcome.exercised and outcome.findings == []
    assert outcome.examined == 3  # 2 priced lines + the stated-total test


def test_foreign_boq_line_defect_caught():
    outcome = estimate.run(_corpus(rows=_boq_rows(amount2=3407700)))
    hits = [f for f in outcome.findings if "quantity x rate" in f.title]
    assert len(hits) == 1


def test_recap_route_still_preferred():
    sheets = estimate_sheets()
    sheets["TENDER_ITEM_UPLOAD"] = _boq_rows()
    corpus = make_corpus(workbooks=[
        wb_doc("BOQ_999.xlsx", {"TENDER_ITEM_UPLOAD": _boq_rows()}),
        wb_doc("Cost Estimate.xlsx", sheets)])
    name, _wb = estimate_workbook(corpus)
    assert name == "Cost Estimate.xlsx"
    abstracts, _recaps = parse_estimate(corpus)
    assert [a.sheet for a in abstracts] == ["Abs-Road"]
