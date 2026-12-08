"""Unit tests for the structure-inventory check.

The Schedule A/B table extraction itself is exercised against the sample
package by the full-pipeline regression; here the comparison logic is
tested with the two extractors stubbed to known counts.
"""

from dprsetu.checks import structures

from conftest import make_corpus, pdf_doc


def _corpus():
    return make_corpus(pdfs=[pdf_doc("Schedule A.pdf", ["a"]),
                             pdf_doc("Schedule B.pdf", ["b"])])


def test_missing_schedules_not_exercised():
    outcome = structures.run(make_corpus())
    assert not outcome.exercised and "not found" in outcome.note


def test_count_mismatch_is_advisory(monkeypatch):
    monkeypatch.setattr(structures, "_count_from_schedule_a",
                        lambda path: ({"major bridge": 2}, {"major bridge": 4}))
    monkeypatch.setattr(structures, "_count_from_schedule_b",
                        lambda path: {"major bridge": 3})
    outcome = structures.run(_corpus())
    assert outcome.exercised and len(outcome.findings) == 1
    finding = outcome.findings[0]
    assert finding.severity == "Advisory"  # extraction-based: a prompt, not an assertion
    assert finding.evidence[0].values["schedule_a_count"] == 2
    assert finding.evidence[1].values["schedule_b_extracted_count"] == 3


def test_agreeing_counts_produce_no_finding(monkeypatch):
    monkeypatch.setattr(structures, "_count_from_schedule_a",
                        lambda path: ({"major bridge": 2}, {"major bridge": 4}))
    monkeypatch.setattr(structures, "_count_from_schedule_b",
                        lambda path: {"major bridge": 2})
    outcome = structures.run(_corpus())
    assert outcome.exercised and outcome.findings == []
    assert "agrees" in outcome.note
