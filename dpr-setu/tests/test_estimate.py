"""Unit tests for the estimate-arithmetic check."""

from dprsetu.checks import estimate

from conftest import estimate_sheets, make_corpus, wb_doc


def test_wrong_line_amount_is_flagged(estimate_corpus):
    outcome = estimate.run(estimate_corpus)
    assert outcome.exercised
    line = [f for f in outcome.findings if "quantity x rate" in f.title]
    assert len(line) == 1
    ev = line[0].evidence[0]
    assert ev.values["quantity"] == 10 and ev.values["rate"] == 1000
    assert ev.values["stated_amount"] == 9000
    assert ev.values["recomputed_amount"] == 10000


def test_clean_abstract_has_no_findings():
    sheets = estimate_sheets()
    sheets["Abs-Road"][3] = [2, "Concrete work", 10, 1000, 10000]  # fix the line
    sheets["Abs-Road"][4] = ["Total Rs.", None, None, None, 15000]
    sheets["Abs-Road"][5] = ["Say Rs.", None, None, None, 15000]
    outcome = estimate.run(make_corpus(
        workbooks=[wb_doc("Cost Estimate.xlsx", sheets)]))
    assert outcome.exercised and outcome.findings == []


def test_stated_total_mismatch_is_flagged():
    sheets = estimate_sheets()
    sheets["Abs-Road"][4] = ["Total Rs.", None, None, None, 99999]  # wrong total
    outcome = estimate.run(make_corpus(
        workbooks=[wb_doc("Cost Estimate.xlsx", sheets)]))
    totals = [f for f in outcome.findings if "sum of its line amounts" in f.title]
    assert len(totals) == 1
    assert totals[0].evidence[0].values["stated_total"] == 99999
    assert totals[0].evidence[0].values["sum_of_line_amounts"] == 14000


def test_no_estimate_workbook_not_exercised():
    outcome = estimate.run(make_corpus())
    assert not outcome.exercised and "No cost-estimate workbook" in outcome.note
