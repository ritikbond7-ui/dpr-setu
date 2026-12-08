"""Unit tests for the extended-pass text-consistency check (Cross-check candidates).

Sub-checks that need real PDF table extraction (A2-02's survey tables,
A2-07's lane table) are covered by the full-sample v3 run; the tests here
cover the text- and deck-based sub-checks with synthetic fixtures,
including a hand-built minimal .pptx.
"""

import zipfile

from dprsetu.checks import text_consistency as tc
from dprsetu.model import DocumentInfo

from conftest import make_corpus, pdf_doc, write_pdf

_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _slide_xml(texts, tables):
    body = []
    for text in texts:
        body.append(f"<p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p>"
                    "</p:txBody></p:sp>")
    for table in tables:
        rows = "".join(
            "<a:tr>" + "".join(
                f"<a:tc><a:txBody><a:p><a:r><a:t>{cell}</a:t></a:r></a:p>"
                "</a:txBody></a:tc>" for cell in row) + "</a:tr>"
            for row in table)
        body.append(f"<p:graphicFrame><a:graphic><a:graphicData><a:tbl>{rows}"
                    "</a:tbl></a:graphicData></a:graphic></p:graphicFrame>")
    return (f'<p:sld xmlns:a="{_A_NS}" xmlns:p="{_P_NS}" xmlns:r="{_R_NS}">'
            f"<p:cSld><p:spTree>{''.join(body)}</p:spTree></p:cSld></p:sld>")


def _write_pptx(path, slides):
    with zipfile.ZipFile(str(path), "w") as zf:
        for i, (texts, tables) in enumerate(slides, start=1):
            zf.writestr(f"ppt/slides/slide{i}.xml", _slide_xml(texts, tables))
    return path


def _pptx_corpus(tmp_path, slides, extra_pdfs=()):
    _write_pptx(tmp_path / "deck.pptx", slides)
    info = DocumentInfo(name="PATSC PPT.pptx", rel_path="deck.pptx",
                        kind="pptx", size_bytes=100)
    return make_corpus(root=str(tmp_path), pdfs=list(extra_pdfs),
                       documents=[info] + [d.info for d in extra_pdfs])


def _titles(outcome):
    return [f.title for f in outcome.findings]


# ------------------------------------------------------------------ A2-01
def test_a201_two_manuals_designated_is_major():
    text = ("IRC SP:73-2018 referred to as the Manual for two laning. "
            "IRC SP:84-2019, referred to herein as Manual for four laning.")
    corpus = make_corpus(pdfs=[pdf_doc("Schedule D.pdf", [text])])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "two different IRC manuals" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"


def test_a201_single_manual_is_clean():
    text = "IRC SP:84-2019, referred to herein as the Manual."
    corpus = make_corpus(pdfs=[pdf_doc("Schedule D.pdf", [text])])
    outcome = tc.run(corpus)
    assert not any("IRC manuals" in t for t in _titles(outcome))


# ------------------------------------------------------------------ A2-04
def _axle_text(day):
    return (f"The axle load survey was conducted for a 24-hour period on "
            f"{day} April 2026 at two stations.")


def test_a204_axle_date_mismatch_is_minor():
    corpus = make_corpus(pdfs=[
        pdf_doc("Traffic Survey Report.pdf", [_axle_text("23rd")]),
        pdf_doc("Pavement Design Report.pdf", [_axle_text("22nd")]),
    ])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "Axle-load survey date" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


def test_a204_axle_date_agreeing_is_clean():
    corpus = make_corpus(pdfs=[
        pdf_doc("Traffic Survey Report.pdf", [_axle_text("23rd")]),
        pdf_doc("Pavement Design Report.pdf", [_axle_text("23rd")]),
    ])
    outcome = tc.run(corpus)
    assert not any("Axle-load survey date" in t for t in _titles(outcome))


# ------------------------------------------------------------------ A2-05
def test_a205_two_survey_windows_is_minor():
    corpus = make_corpus(pdfs=[pdf_doc("Traffic Survey Report.pdf", [
        "The survey was conducted from 7th March to 14th March 2026.",
        "Counts were taken from 7th January to 14th March.",
    ])])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "survey window" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


# ------------------------------------------------------------------ A2-06
def test_a206_foreign_regression_state_is_minor():
    text = ("Growth rates were derived from regression of vehicles of Assam. "
            "The project is in Gujarat. Gujarat Gujarat Gujarat.")
    corpus = make_corpus(pdfs=[pdf_doc("Main Report.pdf", [text])])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "regression" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


# ------------------------------------------------------------ A2-08/09/10
def test_tcs_attributes_extraction():
    sched = tc._tcs_attributes(
        "RS Wall Approach with 5.5m Connecting Road on RHS")
    draw = tc._tcs_attributes(
        "4-LANE CARRIAGEWAY VUP APPROACH WITH FULL HEIGHT RE WALL "
        "WITHOUT CONNECTING ROAD")
    assert sched["connecting"] is True
    assert draw["connecting"] is False
    attrs = tc._tcs_attributes(
        "Two-Lane Flyover with 5.50m Slip Road on LHS and Two-Lane at "
        "Grade Carriageway on RHS")
    assert attrs["slip_width"] == 5.5 and attrs["slip_side"] == "LHS"
    both = tc._tcs_attributes(
        "4-LANE VUP APPROACH WITH SLIP ROAD ON BOTH SIDE")
    assert both["slip_side"] == "BOTH"


def test_a208_conflicting_tcs_description_is_minor(tmp_path):
    from dprsetu.ingest import PdfDoc

    schedule = pdf_doc("TCS Schedule.pdf", [
        "123+000\n123+500\n500\nTCS-9 (B)\n"
        "RS Wall Approach with 5.5m Connecting Road on RHS"])
    write_pdf(tmp_path / "drawings.pdf", [
        "TCS- 9 (B)\nTCS TITLE : NOTES : TCS LOCATION: 9\n"
        "4-LANE VUP APPROACH WITH FULL HEIGHT RE WALL\n"
        "WITHOUT CONNECTING ROAD 1) Notes follow"])
    info = DocumentInfo(name="NH 753B TCS -02-09-2026.pdf",
                        rel_path="drawings.pdf", kind="pdf", size_bytes=100,
                        pages=1, text_sampled=False)
    drawings = PdfDoc(info=info, page_texts=["unused"], page_numbers=[1])
    corpus = make_corpus(root=str(tmp_path), pdfs=[schedule, drawings])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "TCS-9B" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


# ------------------------------------------------------------------ A2-11
def test_a211_pup_count_outlier_is_minor(tmp_path):
    gss_table = [["Sr. No.", "Structure Type", "Chainage"],
                 ["1", "PUP", "130+000"], ["2", "PUP", "131+000"],
                 ["3", "VUP", "132+000"]]
    slides = [(["Salient Features", "PUP – 13"], []),
              ([], [gss_table])]
    main = pdf_doc("Main Report.pdf", ["PUP 2 Nos as per Table 6-2"])
    corpus = _pptx_corpus(tmp_path, slides, extra_pdfs=[main])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "PUP count differs" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"
    assert hits[0].evidence[0].values["PPT summary slide"] == 13
    assert hits[0].evidence[0].values["Main Report Table 6-2"] == 2


# ------------------------------------------------------------------ A2-12
def test_a212_foreign_highway_on_title_slide_is_advisory(tmp_path):
    slides = [(["4-L+PS of Bijni to Mandi section of NH-20 "
                 "(New NH-154) with Twin Tube Tunnel"], [])]
    main = pdf_doc("Main Report.pdf", ["NH-753B NH-753B NH-753B project"])
    corpus = _pptx_corpus(tmp_path, slides, extra_pdfs=[main])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "another project's highway" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


# ------------------------------------------------------------------ A2-13
def test_a213_broken_feature_numbering_is_advisory(tmp_path):
    table = [["Sr. No.", "Description", "Features"],
             ["1", "a", "x"], ["2", "b", "x"], ["3", "c", "x"],
             ["5", "d", "x"], ["6", "e", "x"], ["7", "f", "x"],
             ["8", "g", "x"], ["9", "h", "x"], ["9", "i", "x"],
             ["10", "j", "x"]]
    corpus = _pptx_corpus(tmp_path, [([], [table])])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "numbering is broken" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"
    assert hits[0].evidence[0].values["missing"] == [4]
    assert hits[0].evidence[0].values["duplicated"] == [9]


def test_a213_clean_numbering_is_clean(tmp_path):
    table = [["Sr. No.", "Description", "Features"],
             ["1", "a", "x"], ["2", "b", "x"], ["3", "c", "x"]]
    corpus = _pptx_corpus(tmp_path, [([], [table])])
    outcome = tc.run(corpus)
    assert not any("numbering is broken" in t for t in _titles(outcome))


# ------------------------------------------------------------------ A2-14
def test_a214_facility_lists_differing_is_advisory():
    page1 = "Intro\na)\nRoad Furniture;\nb)\nRest Areas;\nd)\nDeleted;\n"
    page2 = "Intro\na)\nRoad Furniture;\nb)\nRest Areas;\nd)\nViewpoint;\n"
    corpus = make_corpus(pdfs=[pdf_doc("Schedule C.pdf", [page1, page2])])
    outcome = tc.run(corpus)
    hits = [f for f in outcome.findings if "facility lists disagree" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_no_inputs_not_exercised():
    outcome = tc.run(make_corpus())
    assert outcome.findings == []
