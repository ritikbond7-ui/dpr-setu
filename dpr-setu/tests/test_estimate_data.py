"""Unit tests for the estimate-workbook parsers (checks/estimate_data.py)."""

from dprsetu.checks.estimate_data import (norm_sub, parse_abstract,
                                          parse_recap)

from conftest import ABSTRACT_ROWS, RECAP_ROWS


def test_norm_sub():
    assert norm_sub("9 a") == "9A"
    assert norm_sub(" 16 ") == "16"


def test_parse_abstract_reads_items_and_total():
    sheet = parse_abstract("Abs-Road", [list(r) for r in ABSTRACT_ROWS])
    assert sheet is not None
    assert sheet.sub_no == "1"
    assert len(sheet.items) == 2
    assert sheet.items[0].quantity == 100 and sheet.items[0].amount == 5000
    # The stated total closest to the items' sum is the sheet total.
    assert sheet.stated_total == 14000
    assert sheet.say_total == 14000
    assert sheet.items_sum == 14000


def test_parse_abstract_rejects_non_abstract_sheet():
    assert parse_abstract("Notes", [["random"], ["text"]]) is None


def test_parse_abstract_formula_without_cached_value_is_flagged():
    rows = [list(r) for r in ABSTRACT_ROWS]
    rows[2] = [1, "Earthwork in excavation", 100, 50, None]  # no cached amount
    formula_rows = [list(r) for r in rows]
    formula_rows[2] = [1, "Earthwork in excavation", 100, 50, "=C3*D3"]
    sheet = parse_abstract("Abs-Road", rows, formula_rows)
    assert sheet.items[0].amount is None
    assert sheet.items[0].amount_is_formula is True


def test_parse_recap_reads_subs_and_components():
    recap = parse_recap("RECAP", [list(r) for r in RECAP_ROWS])
    assert recap is not None
    assert recap.subs["1"]["amount"] == 14000
    assert recap.labelled["total_civil_cost"] == 14000
    assert recap.labelled["labour_cess"] == 140
    assert recap.labelled["a_total"] == 14140
    assert recap.labelled["gst"] == 2545.2


def test_parse_recap_without_subs_returns_none():
    assert parse_recap("RECAP", [["nothing"], ["here"]]) is None
