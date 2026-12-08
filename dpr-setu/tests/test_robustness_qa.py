"""Regression tests for the QA (final-pass) robustness defects R1–R3.

R1: a document whose extraction failed must not make any check crash
    (the estimate-arithmetic check previously leaked ``StopIteration``
    into the run log as "check crashed").
R2: the parsed-document count must count only successfully extracted
    documents; failed documents are reported separately.
R3: the completeness check must not count a corrupt/unreadable file as a
    present DPR family on filename alone — it is "present but unreadable".
"""

import json
import os
import subprocess
import sys

from dprsetu.checks import completeness, estimate
from dprsetu.ingest import build_corpus
from dprsetu.model import DocumentInfo
from dprsetu.report import write_reports

from conftest import make_corpus, write_pdf

RUN_PY = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "run.py")
FAILED_NOTE = "EXTRACTION FAILED: FileDataError('cannot open file')"


def _run_cli(data_dir, out_dir):
    return subprocess.run(
        [sys.executable, RUN_PY, "--data", str(data_dir), "--out", str(out_dir)],
        capture_output=True, text=True, timeout=300)


def _mixed_folder(tmp_path):
    """One readable PDF + one corrupt PDF."""
    data = tmp_path / "data"
    data.mkdir()
    write_pdf(data / "Main Report.pdf", ["Main Report, signed and sealed"])
    (data / "broken.pdf").write_bytes(b"this is not a pdf at all")
    return data


# --------------------------------------------------------------------- R1

def test_estimate_check_survives_failed_document(tmp_path):
    corpus = build_corpus(str(_mixed_folder(tmp_path)))
    outcome = estimate.run(corpus)  # must not raise
    assert not outcome.exercised
    assert "No cost-estimate workbook" in outcome.note


def test_no_check_crashes_on_mixed_folder(tmp_path):
    out = tmp_path / "out"
    proc = _run_cli(_mixed_folder(tmp_path), out)
    assert proc.returncode == 0
    assert "Traceback" not in proc.stderr
    log = (out / "run-log.txt").read_text()
    assert "crashed" not in log
    assert "StopIteration" not in log


def test_no_check_crashes_with_corrupt_workbook(tmp_path):
    """A corrupt estimate workbook is excluded; every check degrades to a
    coverage note instead of a crash entry."""
    data = tmp_path / "data"
    data.mkdir()
    write_pdf(data / "Main Report.pdf", ["Main Report, signed and sealed"])
    (data / "Cost Estimate.xlsx").write_bytes(b"not a workbook")
    out = tmp_path / "out"
    proc = _run_cli(data, out)
    assert proc.returncode == 0
    assert "Traceback" not in proc.stderr
    log = (out / "run-log.txt").read_text()
    assert "crashed" not in log
    payload = json.loads((out / "findings.json").read_text())
    assert payload["summary"]["documents_failed"] == 1


# --------------------------------------------------------------------- R2

def test_parsed_count_excludes_failed_documents(tmp_path):
    corpus = build_corpus(str(_mixed_folder(tmp_path)))
    summary = write_reports(str(tmp_path / "out"), corpus, [], 0.1, 0)
    assert summary["documents_parsed"] == 1
    assert summary["documents_failed"] == 1


def test_cli_summary_distinguishes_parsed_and_failed(tmp_path):
    out = tmp_path / "out"
    proc = _run_cli(_mixed_folder(tmp_path), out)
    assert proc.returncode == 0
    assert "Documents parsed : 1" in proc.stdout
    assert "Documents skipped: 1" in proc.stdout
    payload = json.loads((out / "findings.json").read_text())
    assert payload["summary"]["documents_parsed"] == 1
    assert payload["summary"]["documents_failed"] == 1
    log = (out / "run-log.txt").read_text()
    assert "skipped (extraction failed): broken.pdf" in log


# --------------------------------------------------------------------- R3

def test_corrupt_schedule_d_is_present_but_unreadable():
    docs = [DocumentInfo(name="Schedule D.pdf", rel_path="Schedule D.pdf",
                         kind="pdf", size_bytes=10, notes=FAILED_NOTE)]
    outcome = completeness.run(make_corpus(documents=docs))
    unreadable = [f for f in outcome.findings if "present but unreadable" in f.title]
    assert len(unreadable) == 1
    assert "Technical schedules" in unreadable[0].title
    assert unreadable[0].severity == "Major"
    # ... and the family is NOT also reported as simply missing, nor counted present.
    assert not any("missing from the package: Technical schedules" in f.title
                   for f in outcome.findings)
    assert "Core families present: 0/9" in outcome.note
    assert "present but unreadable" in outcome.note


def test_readable_schedule_d_counts_as_present():
    docs = [DocumentInfo(name="Schedule D.pdf", rel_path="Schedule D.pdf",
                         kind="pdf", size_bytes=10)]
    outcome = completeness.run(make_corpus(documents=docs))
    assert not any("Technical schedules" in f.title for f in outcome.findings)
    assert "Core families present: 1/9" in outcome.note


def test_cli_corrupt_schedule_d_flagged(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    write_pdf(data / "Main Report.pdf", ["Main Report, signed and sealed"])
    (data / "Schedule D.pdf").write_bytes(b"garbage, not a pdf")
    out = tmp_path / "out"
    proc = _run_cli(data, out)
    assert proc.returncode == 0
    assert "Traceback" not in proc.stderr
    payload = json.loads((out / "findings.json").read_text())
    titles = [f["title"] for f in payload["findings"]
              if f["check"] == "completeness"]
    assert any("present but unreadable: Technical schedules" in t
               for t in titles)
    assert payload["summary"]["documents_parsed"] == 1
    assert payload["summary"]["documents_failed"] == 1
