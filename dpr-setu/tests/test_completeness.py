"""Unit tests for the completeness check (package inventory vs families)."""

from dprsetu.checks import completeness
from dprsetu.model import DocumentInfo

from conftest import make_corpus

ALL_FAMILIES = [
    "Main Report.pdf", "Schedule A.pdf", "TCS Schedule.pdf", "TCS - Drawings.pdf",
    "Plan & Profile.pdf", "Cost Estimate.xlsx", "Traffic Survey.pdf",
    "Pavement Design.pdf", "Alignment Data.pdf", "GAD Drawings.pdf",
    "Environmental Clearance.pdf", "Land Acquisition Plan.pdf",
    "Geotechnical Report.pdf", "Utility Shifting Plan.pdf",
]


def _corpus_with_names(names):
    docs = [DocumentInfo(name=n, rel_path=n, kind="pdf", size_bytes=1)
            for n in names]
    return make_corpus(documents=docs)


def test_complete_package_has_no_findings():
    outcome = completeness.run(_corpus_with_names(ALL_FAMILIES))
    assert outcome.exercised and outcome.findings == []
    assert outcome.examined == len(completeness.CORE) + len(completeness.SUPPORTING)


def test_empty_package_flags_every_family():
    outcome = completeness.run(_corpus_with_names([]))
    majors = [f for f in outcome.findings if f.severity == "Major"]
    advisories = [f for f in outcome.findings if f.severity == "Advisory"]
    assert len(majors) == len(completeness.CORE)
    assert len(advisories) == len(completeness.SUPPORTING)
    # Supporting absences are worded as observations on the sample package.
    assert all("sample package" in f.title for f in advisories)
