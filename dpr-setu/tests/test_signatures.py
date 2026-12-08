"""Unit tests for the signature / seal detection check (real PDF files)."""

from dprsetu.checks import signatures
from dprsetu.ingest import build_corpus

from conftest import write_pdf


def test_unsigned_document_flagged_as_verification_prompt(tmp_path):
    write_pdf(tmp_path / "Unsigned Doc.pdf", ["A report page with no sign-off"])
    write_pdf(tmp_path / "Signed Doc.pdf", ["Signed by the consultant, with seal"])
    corpus = build_corpus(str(tmp_path))

    outcome = signatures.run(corpus)

    assert outcome.exercised
    assert len(outcome.findings) == 1
    finding = outcome.findings[0]
    assert finding.severity == "Advisory"
    assert "Unsigned Doc.pdf" in finding.title
    # Wording must stay a verification prompt, never an assertion of "unsigned".
    assert "manual verification advised" in finding.description
    assert "Signed Doc.pdf" in outcome.note


def test_no_pdfs_not_exercised(tmp_path):
    corpus = build_corpus(str(tmp_path))
    outcome = signatures.run(corpus)
    assert not outcome.exercised and outcome.findings == []
