"""Tests for run.py curation: the verified non-error structure-inventory
Advisories are withheld by default and restored with --raw."""

import importlib.util
import json
import os
import subprocess
import sys

from dprsetu.model import CheckOutcome, Evidence, Finding

_HERE = os.path.dirname(os.path.abspath(__file__))
_RUN_PY = os.path.join(os.path.dirname(_HERE), "run.py")
_spec = importlib.util.spec_from_file_location("dprsetu_run", _RUN_PY)
run_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_module)

WITHHELD_TITLES = [
    "Structure count may differ between Schedule A and Schedule B — major bridge",
    "Structure count may differ between Schedule A and Schedule B — minor bridge",
    "Structure count may differ between Schedule A and Schedule B — pipe culvert",
]


def _finding(check, title):
    return Finding(check=check, title=title, description="d", severity="Advisory",
                   evidence=[Evidence("doc.pdf", "page 1", "detail")],
                   suggested_action="verify", rule_reference="rule")


def test_curation_withholds_exactly_the_three_verified_non_errors():
    outcome = CheckOutcome(check="structure-inventory", exercised=True)
    outcome.findings = [_finding("structure-inventory", t) for t in WITHHELD_TITLES]
    outcome.findings.append(_finding(
        "structure-inventory",
        "Structure count may differ between Schedule A and Schedule B — box culvert"))
    other = CheckOutcome(check="estimate-arithmetic", exercised=True)
    other.findings = [_finding("estimate-arithmetic", "Line amount mismatch")]

    withheld = run_module.apply_curation([outcome, other])

    assert [f.title for f in withheld] == WITHHELD_TITLES
    # A structure finding outside the verified list is NOT withheld.
    assert [f.title for f in outcome.findings] == [
        "Structure count may differ between Schedule A and Schedule B — box culvert"]
    assert len(other.findings) == 1


def test_curation_is_a_no_op_without_the_withheld_titles():
    outcome = CheckOutcome(check="estimate-arithmetic", exercised=True)
    outcome.findings = [_finding("estimate-arithmetic", "Line amount mismatch")]
    assert run_module.apply_curation([outcome]) == []
    assert len(outcome.findings) == 1


def _run_cli(data_dir, out_dir, *extra):
    return subprocess.run(
        [sys.executable, _RUN_PY, "--data", str(data_dir), "--out", str(out_dir),
         *extra],
        capture_output=True, text=True, timeout=300)


def test_cli_default_run_records_curation_and_raw_does_not(tmp_path):
    from conftest import estimate_sheets, write_pdf, write_workbook
    data = tmp_path / "dpr"
    data.mkdir()
    write_pdf(data / "Main Report.pdf", ["A tiny synthetic DPR main report"])
    write_workbook(data / "Cost Estimate.xlsx", estimate_sheets())

    out_default = tmp_path / "out-default"
    proc = _run_cli(data, out_default)
    assert proc.returncode == 0, proc.stderr
    assert "Curation" in proc.stdout
    payload = json.loads((out_default / "findings.json").read_text())
    assert payload["summary"]["curation"] == "curated"
    assert payload["summary"]["findings_withheld"] == 0  # nothing to withhold here

    out_raw = tmp_path / "out-raw"
    proc = _run_cli(data, out_raw, "--raw")
    assert proc.returncode == 0, proc.stderr
    assert "Curation" not in proc.stdout
    payload = json.loads((out_raw / "findings.json").read_text())
    assert payload["summary"]["curation"] == "raw (curation disabled)"
