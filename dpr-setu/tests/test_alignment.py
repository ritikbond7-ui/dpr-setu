"""Unit tests for the alignment-validation check."""

from dprsetu.checks import alignment

from conftest import make_corpus, wb_doc


def _hcr_row(sr, radius, start, end, speed, length, etype="Curve"):
    row = [None] * 17
    row[0] = sr
    row[7] = radius
    row[9] = start
    row[10] = end
    row[12] = speed
    row[15] = etype
    row[16] = length
    return row


def _corpus(hcr_rows, profile_rows=None):
    sheets = {"HCR": hcr_rows}
    if profile_rows is not None:
        sheets["Profile Check"] = profile_rows
    return make_corpus(workbooks=[wb_doc("Curve Reports.xlsx", sheets)])


def test_ruling_min_radius_formula():
    # R = V^2 / (127 * (e + f)) with e = 0.07, f = 0.15 -> at 100 km/h ~ 357.9 m
    assert abs(alignment._ruling_min_radius(100.0) - 357.9) < 0.5


def test_element_length_mismatch_flagged():
    rows = [_hcr_row(1, 10000, "100+000", "100+500", "100 km/h", 400)]
    outcome = alignment.run(_corpus(rows))
    hits = [f for f in outcome.findings if "element length mismatch" in f.title]
    assert len(hits) == 1


def test_radius_below_ruling_minimum_flagged():
    rows = [_hcr_row(1, 200, "100+000", "100+500", "100 km/h", 500)]
    outcome = alignment.run(_corpus(rows))
    hits = [f for f in outcome.findings if "below ruling minimum" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"


def test_station_discontinuity_flagged():
    rows = [
        _hcr_row(1, 10000, "100+000", "100+500", "100 km/h", 500),
        _hcr_row(2, 10000, "100+600", "101+000", "100 km/h", 400),
    ]
    outcome = alignment.run(_corpus(rows))
    hits = [f for f in outcome.findings if "Station discontinuity" in f.title]
    assert len(hits) == 1


def test_clean_alignment_has_no_findings():
    rows = [
        _hcr_row(1, 10000, "100+000", "100+500", "100 km/h", 500),
        _hcr_row(2, 10000, "100+500", "101+000", "100 km/h", 500),
    ]
    outcome = alignment.run(_corpus(rows))
    assert outcome.exercised and outcome.findings == []


def test_low_k_value_grouped_as_advisory():
    profile = [[1, None, None, None, None, 50.0, None, None, None,
                "Crest", None, 100]]  # K=50 < crest table minimum 135 @100
    outcome = alignment.run(_corpus([], profile_rows=profile))
    hits = [f for f in outcome.findings if "K below" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_k_falls_back_to_numeric_column_when_text_form_broken():
    # Profile Check carries a text K column (index 5) and a numeric K
    # column (index 8). If the text form holds a broken formula result,
    # the numeric column is used instead of skipping the row.
    profile = [[1, None, None, None, None, "#NAME?", None, None, 50.0,
                "Crest", None, 100]]
    outcome = alignment.run(_corpus([], profile_rows=profile))
    hits = [f for f in outcome.findings if "K below" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"
