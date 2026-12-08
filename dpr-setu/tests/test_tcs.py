"""Unit tests for the TCS schedule check."""

from dprsetu.checks import tcs

from conftest import make_corpus, pdf_doc

# PyMuPDF-style column-wise text: From / To / Length / type / description,
# one segment after another. Segments 1-2 are contiguous; segment 3 leaves
# a 500 m gap after segment 2.
SCHEDULE_TEXT = "\n".join([
    "100+000", "100+500", "500", "TCS-1", "Main carriageway",
    "100+500", "101+000", "500", "TCS-1", "Main carriageway",
    "101+500", "102+000", "500", "TCS-2", "Service road",
])


def _corpus(drawings_text=None):
    pdfs = [pdf_doc("NH 753B TCS Schedule.pdf", [SCHEDULE_TEXT])]
    if drawings_text is not None:
        pdfs.append(pdf_doc("TCS - Drawings.pdf", [drawings_text]))
    return make_corpus(pdfs=pdfs)


def test_parse_schedule_reads_segments():
    rows = tcs._parse_schedule(SCHEDULE_TEXT)
    assert len(rows) == 3
    assert rows[0]["from"] == 100000 and rows[0]["to"] == 100500
    assert rows[2]["code"] == "2"


def test_gap_between_segments_is_major():
    outcome = tcs.run(_corpus())
    assert outcome.exercised
    gaps = [f for f in outcome.findings if f.title.startswith("Gap in TCS")]
    assert len(gaps) == 1 and gaps[0].severity == "Major"
    assert gaps[0].evidence[0].values == {"previous_to_m": 101000.0,
                                          "next_from_m": 101500.0}


def test_unused_drawing_type_is_advisory():
    outcome = tcs.run(_corpus(drawings_text="TCS-1\nTCS-2\nTCS-3"))
    hits = [f for f in outcome.findings if "never used in the TCS schedule" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_missing_schedule_not_exercised():
    outcome = tcs.run(make_corpus())
    assert not outcome.exercised and "not found" in outcome.note
