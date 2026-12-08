"""the review pass fix A2: build-time validation — empty officer-facing field = error."""
import pytest

from dprsetu.model import Evidence, Finding
from dprsetu.report import validate_findings


def _finding(**over):
    kw = dict(
        check="estimate-arithmetic",
        title="A finding",
        description="What is wrong, with numbers.",
        severity="Minor",
        evidence=[Evidence(document="d.xlsx", location="sheet 'X', row 1",
                           detail="value differs")],
        suggested_action="Correct the sheet and re-issue.",
        rule_reference="Cross-foot: totals must equal the sum of lines.",
    )
    kw.update(over)
    return Finding(**kw)


def test_complete_finding_passes():
    validate_findings([_finding()])


def test_empty_action_is_a_build_error():
    with pytest.raises(ValueError, match="empty suggested_action"):
        validate_findings([_finding(suggested_action="  ")])


def test_empty_rule_is_a_build_error():
    with pytest.raises(ValueError, match="empty rule_reference"):
        validate_findings([_finding(rule_reference="")])
