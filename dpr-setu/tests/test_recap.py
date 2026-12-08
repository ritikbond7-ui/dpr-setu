"""Unit tests for the RECAP consistency check."""

from dprsetu.checks import recap

from conftest import estimate_sheets, make_corpus, wb_doc


def _run_with_recap_rows(rows):
    sheets = estimate_sheets()
    sheets["RECAP"] = rows
    return recap.run(make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", sheets)]))


def test_consistent_recap_has_no_findings(estimate_corpus):
    outcome = recap.run(estimate_corpus)
    assert outcome.exercised and outcome.findings == []


def test_recap_amount_differing_from_abstract_is_major():
    from conftest import RECAP_ROWS
    rows = [list(r) for r in RECAP_ROWS]
    rows[1] = [None, "Sub Estimate No. 1 : Road Works", 15000]  # abstract says 14000
    outcome = _run_with_recap_rows(rows)
    hits = [f for f in outcome.findings
            if f.title.startswith("RECAP amount differs from abstract total")]
    assert len(hits) == 1 and hits[0].severity == "Major"


def test_wrong_labour_cess_is_flagged():
    from conftest import RECAP_ROWS
    rows = [list(r) for r in RECAP_ROWS]
    rows[3] = [None, "Labour Cess @ 1%", 999]  # 1% of 14000 is 140
    outcome = _run_with_recap_rows(rows)
    hits = [f for f in outcome.findings if "Labour Cess is not 1%" in f.title]
    assert len(hits) == 1
    assert hits[0].evidence[0].values["expected_cess"] == 140.0


def test_recap_line_without_supporting_sheet_is_advisory():
    from conftest import RECAP_ROWS
    rows = [list(r) for r in RECAP_ROWS]
    rows.insert(2, [None, "Sub Estimate No. 7 : Mystery Works", 5000])
    outcome = _run_with_recap_rows(rows)
    hits = [f for f in outcome.findings if "no supporting sheet" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_no_recap_not_exercised():
    outcome = recap.run(make_corpus())
    assert not outcome.exercised


# ---------------------------------------------------------------
# extended-pass framing correction: the RECAP sub-estimate group is a
# numbering collision, not a shortfall (technical documentation §3).
# ---------------------------------------------------------------

def _abstract_sheet(no, name, total):
    return [
        [f"Sub Estimate No. {no} : {name}"],
        ["Sr No", "Description", "Quantity", "Rate", "Amount"],
        [1, f"{name} work", 1, total, total],
        ["Total Rs.", None, None, None, total],
        ["Say Rs.", None, None, None, total],
    ]


def _collision_sheets():
    return {
        "ABS Breast Wall": _abstract_sheet(11, "Breast Wall", 1000),
        "ABS Toe Wall": _abstract_sheet(11, "Toe Wall", 2000),
        "ABS Retaining": _abstract_sheet(12, "Retaining Wall", 5000),
        "RECAP": [
            ["Recapitulation", "Sub Estimate", "Amount (Rs.)"],
            [None, "Sub Estimate No. 12: Breast wall", 1000],
            [None, "Total Civil Cost", 1000],
        ],
    }


def test_recap_numbering_collision_framing():
    from conftest import wb_doc
    corpus = make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx",
                                           _collision_sheets())])
    outcome = recap.run(corpus)
    hits = [f for f in outcome.findings if "numbering collision" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"
    assert "Breast" in hits[0].description
    assert "booked nowhere" in hits[0].description  # Retaining, the real No. 12
    # The generic mismatch framing must not also fire for this line.
    assert not any(f.title.startswith("RECAP amount differs")
                   for f in outcome.findings)
