"""Unit tests for dprsetu.model — the evidence-linked finding contract."""

import pytest

from dprsetu.model import CheckOutcome, Evidence, Finding, SEVERITIES


def _finding(**overrides):
    kwargs = dict(
        check="test-check", title="A finding", description="Something differs.",
        severity="Minor",
        evidence=[Evidence(document="doc.pdf", location="page 1",
                           detail="value seen", values={"x": 1})],
        suggested_action="Fix it.",
    )
    kwargs.update(overrides)
    return Finding(**kwargs)


def test_finding_happy_path_and_ids_unique():
    a, b = _finding(), _finding()
    assert a.id != b.id
    assert a.to_dict()["evidence"][0]["values"] == {"x": 1}


def test_finding_requires_evidence():
    with pytest.raises(ValueError):
        _finding(evidence=[])


@pytest.mark.parametrize("severity", SEVERITIES)
def test_all_severities_accepted(severity):
    assert _finding(severity=severity).severity == severity


def test_unknown_severity_rejected():
    with pytest.raises(ValueError):
        _finding(severity="Blocker")


def test_check_outcome_defaults():
    outcome = CheckOutcome(check="c", exercised=False)
    assert outcome.examined == 0 and outcome.findings == [] and outcome.note == ""
