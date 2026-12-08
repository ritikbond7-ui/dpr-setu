"""Smoke + graceful-failure tests for the full pipeline via run.py."""

import json
import os
import subprocess
import sys

from conftest import estimate_sheets, write_pdf, write_workbook

RUN_PY = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "run.py")


def _run_cli(data_dir, out_dir):
    return subprocess.run(
        [sys.executable, RUN_PY, "--data", str(data_dir), "--out", str(out_dir)],
        capture_output=True, text=True, timeout=300)


def test_pipeline_on_tiny_synthetic_dpr(tmp_path):
    data = tmp_path / "dpr"
    data.mkdir()
    write_pdf(data / "Main Report.pdf", ["A tiny synthetic DPR main report"])
    write_workbook(data / "Cost Estimate.xlsx", estimate_sheets())
    out = tmp_path / "out"

    proc = _run_cli(data, out)

    assert proc.returncode == 0, proc.stderr
    payload = json.loads((out / "findings.json").read_text())
    assert payload["summary"]["documents_parsed"] == 2
    assert payload["summary"]["documents_failed"] == 0
    assert payload["summary"]["values_examined"] > 0
    # The fixture's one wrong line amount (10 x 1000 != 9000) is found.
    titles = [f["title"] for f in payload["findings"]]
    assert any("quantity x rate" in t for t in titles)
    for name in ("findings-report.md", "dashboard.html", "run-log.txt"):
        assert (out / name).exists()


def test_empty_folder_is_a_clean_error(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    proc = _run_cli(empty, tmp_path / "out")
    assert proc.returncode == 2
    assert "no documents found" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_missing_folder_is_a_clean_error(tmp_path):
    proc = _run_cli(tmp_path / "does-not-exist", tmp_path / "out")
    assert proc.returncode == 2
    assert "data folder not found" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_corrupt_only_folder_is_a_clean_error(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "broken.pdf").write_bytes(b"not a pdf")
    proc = _run_cli(data, tmp_path / "out")
    assert proc.returncode == 2
    assert "could not read" in proc.stderr
    assert "none of the files" in proc.stderr
    assert "Traceback" not in proc.stderr
