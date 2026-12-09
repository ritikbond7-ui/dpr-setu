"""Unit tests for the BOQ <-> drawing reconciliation check (Check 2)."""

from dprsetu.checks import boq_drawing

from conftest import make_corpus, pdf_doc, wb_doc

# Contiguous schedule: TCS-1 covers 1000 m, TCS-2 covers 500 m.
SCHEDULE_TEXT = "\n".join([
    "100+000", "100+500", "500", "TCS-1", "Main carriageway",
    "100+500", "101+000", "500", "TCS-1", "Main carriageway",
    "101+000", "101+500", "500", "TCS-2", "Service road",
])


def _corpus(lane_rows):
    return make_corpus(
        pdfs=[pdf_doc("NH 753B TCS Schedule.pdf", [SCHEDULE_TEXT])],
        workbooks=[wb_doc("Cost Estimate.xlsx",
                          {"Lane Configuration": lane_rows})],
    )


def test_norm_code():
    assert boq_drawing._norm_code("TCS-7A") == "7A"
    assert boq_drawing._norm_code("tcs-3") == "3"
    assert boq_drawing._norm_code("not a code") == ""


def test_type_length_mismatch_is_major():
    # Workbook carries 900 m of TCS-1 where the issued schedule assigns 1000 m.
    outcome = boq_drawing.run(_corpus([[None, "TCS-1", 900.0],
                                       [None, "TCS-2", 500.0]]))
    assert outcome.exercised
    hits = [f for f in outcome.findings if "TCS-1 length differs" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"
    assert hits[0].evidence[0].values["schedule_pdf_m"] == 1000.0
    assert hits[0].evidence[1].values["workbook_m"] == 900.0


def test_agreeing_lengths_produce_no_finding():
    outcome = boq_drawing.run(_corpus([[None, "TCS-1", 1000.0],
                                       [None, "TCS-2", 500.0]]))
    assert outcome.exercised and outcome.findings == []


def test_missing_inputs_not_exercised():
    outcome = boq_drawing.run(make_corpus())
    assert not outcome.exercised


# ---------------------------------------------------------------
# Round-2: workbook TCS Schedule internal consistency — one lane
# configuration, one base cross-section type.
# ---------------------------------------------------------------

def _seg(frm, to, code, desc):
    return {"row": 1, "from": float(frm), "to": float(to), "length": None,
            "code": code, "desc": desc}


def test_desc_type_conflicts_variants_agree():
    segs = [_seg(0, 100, "TCS-2", "VUP approach"),
            _seg(100, 200, "TCS-2A", "VUP approach"),
            _seg(200, 300, "TCS-1", "Open country widening")]
    assert boq_drawing._desc_type_conflicts(segs) == {}


def test_desc_type_conflicts_catches_type_swap():
    segs = [_seg(0, 100, "TCS-1", "Open country widening"),
            _seg(100, 200, "TCS-3", "Open country widening"),
            _seg(200, 300, "TCS-3", "Built-up widening")]
    conflicts = boq_drawing._desc_type_conflicts(segs)
    assert list(conflicts) == ["open country widening"]
    assert sorted(conflicts["open country widening"]) == ["1", "3"]
