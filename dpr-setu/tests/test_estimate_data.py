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


def test_parse_abstract_total_label_in_rate_column():
    """Abs-Junction layout: the 'Total' / 'Say' labels sit in the Rate
    column (index 5), not in the first columns. The parser must still find
    the stated total — otherwise every RECAP-vs-abstract comparison for
    that sub-estimate silently never runs."""
    rows = [
        [None, "Sub Estimate No. 14 : Junction Development"],
        ["Sr. No.", "Quantity", "Unit.", "Reference", "Description of Items",
         "Rate", "Per", "Amount"],
        [1, 100, "Cum", "2.5", "Dismantling of flexible pavements", 50, "Cum", 5000],
        [2, 200, "Cum", "3.18", "Construction of sub-grade", 25, "Cum", 5000],
        [None, None, None, None, None, "Total", 10000, None],
        [None, None, None, None, None, "Say", 10000, None],
    ]
    sheet = parse_abstract("Abs-Junction", rows)
    assert sheet is not None
    assert sheet.sub_no == "14"
    assert sheet.stated_total == 10000
    assert sheet.say_total == 10000
    assert sheet.items_sum == 10000


def test_parse_abstract_long_description_is_not_a_total_row():
    """An item description containing the words 'total mix' must not be
    mistaken for a total row (labels are short cells only)."""
    rows = [
        [None, "Sub Estimate No. 2 : Road Work"],
        ["Sr. No.", "Description of Items", "Quantity", "Rate", "Amount"],
        [1, "Bituminous binder @ 4.0 per cent by weight of total mix", 100, 50, 5000],
        ["Total Rs.", None, None, None, 5000],
    ]
    sheet = parse_abstract("Abs-Road", rows)
    assert sheet is not None
    assert len(sheet.items) == 1
    assert sheet.stated_total == 5000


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
