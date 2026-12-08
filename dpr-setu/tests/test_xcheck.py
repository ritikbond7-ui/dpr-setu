"""Unit tests for the headline cross-check and its shared data helper."""

from dprsetu.checks import xcheck
from dprsetu.checks.xcheck_data import design_chainage_range

from conftest import make_corpus, pdf_doc

HEADER = "Design Ch. 116+670 to Design Ch. 172+900"  # design length 56.230 km


def test_design_chainage_range_extraction():
    corpus = make_corpus(pdfs=[pdf_doc("Schedule A.pdf", [HEADER])])
    result = design_chainage_range(corpus)
    assert result is not None
    start, end, doc, _detail = result
    assert (start, end) == (116670.0, 172900.0)
    assert doc == "Schedule A.pdf"


def test_design_chainage_range_absent():
    corpus = make_corpus(pdfs=[pdf_doc("Other.pdf", ["no header here"])])
    assert design_chainage_range(corpus) is None


def test_stated_length_matching_neither_is_advisory():
    text = HEADER + "\nThe project length is 55.000 km."
    corpus = make_corpus(pdfs=[pdf_doc("Schedule A.pdf", [text])])
    outcome = xcheck.run(corpus)
    assert outcome.exercised and len(outcome.findings) == 1
    assert outcome.findings[0].severity == "Advisory"
    assert outcome.findings[0].evidence[0].values["stated_km"] == 55.0


def test_stated_length_matching_design_is_clean():
    text = HEADER + "\nThe design length is 56.230 km."
    corpus = make_corpus(pdfs=[pdf_doc("Schedule A.pdf", [text])])
    outcome = xcheck.run(corpus)
    assert outcome.findings == []


def test_nothing_extractable_not_exercised():
    outcome = xcheck.run(make_corpus())
    assert not outcome.exercised
