"""Check: package completeness (Proposal Check 1).

The sample package is inventoried against the document families a DPR
submission of this kind is expected to contain. Two tiers:

  * *Core* families — main report, technical schedules, TCS schedule and
    drawings, plan & profile, cost estimate, traffic study, pavement design,
    alignment data. Absence of a core family would be Major; in this package
    all core families are present (asserted from the inventory, so the check
    fails loudly if that ever changes).
  * *Supporting* families — structure (GAD) drawings, environmental
    clearance, land-acquisition plan, geotechnical investigation, utility
    shifting plan. Absence is reported as Advisory, worded strictly as
    "not found in the sample package provided", because a hackathon sample
    may legitimately be a subset of a full DPR.

A file whose name matches a family but whose extraction failed (corrupt /
unreadable) does **not** count as present: the family is reported as
"present but unreadable" at the family's tier severity, so a corrupt file
can never masquerade as a submitted component.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..model import CheckOutcome, Evidence, Finding

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "completeness"

CORE = {
    "Main DPR report": ("main report",),
    "Technical schedules (A-D)": ("schedule a", "schedule b", "schedule c", "schedule d"),
    "TCS schedule": ("tcs schedule",),
    "TCS drawings": ("tcs -", "tcs-"),
    "Plan & profile drawings": ("plan & profile",),
    "Cost estimate workbook": ("cost estimate",),
    "Traffic survey report": ("traffic",),
    "Pavement design report": ("pavement",),
    "Alignment data": ("alignment", "curve reports"),
}

SUPPORTING = {
    "Structure (GAD) drawings for bridges / grade separators": ("gad", "general arrangement", "structure drawing"),
    "Environmental clearance / EIA documentation": ("environmental clearance", "eia", "moef"),
    "Land acquisition plan / LA schedules": ("land acquisition", "la plan"),
    "Geotechnical / soil investigation report": ("geotechnical", "soil investigation", "bore log"),
    "Utility shifting plan": ("utility shifting",),
}


def _readable(doc) -> bool:
    """A document counts as present only if its extraction succeeded.

    Ingestion records a failed extraction in the document's notes; a file
    that is in the folder but could not be read must not count as a present
    DPR component (QA defect R3).
    """
    return not doc.notes.startswith("EXTRACTION FAILED")


def _present(corpus, keywords) -> bool:
    names = [d.name.lower() for d in corpus.documents if _readable(d)]
    return any(any(k in n for k in keywords) for n in names)


def _unreadable_match(corpus, keywords):
    """First package file matching a family whose extraction failed, or None."""
    for doc in corpus.documents:
        if not _readable(doc) and any(k in doc.name.lower() for k in keywords):
            return doc
    return None


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=True)
    inventory = "; ".join(sorted(d.name for d in corpus.documents))
    unreadable_families = 0
    for label, keywords in CORE.items():
        outcome.examined += 1
        if _present(corpus, keywords):
            continue
        bad = _unreadable_match(corpus, keywords)
        if bad is not None:
            unreadable_families += 1
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Core DPR component present but unreadable: {label}",
                description=(
                    f"The package contains '{bad.name}', which matches {label}, but the file "
                    f"could not be read ({bad.notes}), so its contents could not be reviewed. "
                    "It is counted as not present for appraisal purposes until a readable "
                    "copy is supplied."
                ),
                severity="Major",
                evidence=[Evidence(
                    document=bad.name, location="whole package",
                    detail=f"present in the package but extraction failed: {bad.notes}",
                    values={"component": label, "readable": False})],
                suggested_action=f"Replace '{bad.name}' with a readable copy of the {label} and re-run the review.",
                rule_reference="Mandatory document completeness (proposal Check 1).",
            ))
            continue
        outcome.findings.append(Finding(
            check=CHECK,
            title=f"Core DPR component missing from the package: {label}",
            description=f"No file in the package matches {label}.",
            severity="Major",
            evidence=[Evidence(
                document="(package inventory)", location="whole package",
                detail=inventory, values={"missing_component": label})],
            suggested_action=f"Include the {label} in the DPR submission.",
            rule_reference="Mandatory document completeness (proposal Check 1).",
        ))
    for label, keywords in SUPPORTING.items():
        outcome.examined += 1
        if _present(corpus, keywords):
            continue
        bad = _unreadable_match(corpus, keywords)
        if bad is not None:
            unreadable_families += 1
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Supporting document present but unreadable: {label}",
                description=(
                    f"The package contains '{bad.name}', which matches {label}, but the file "
                    f"could not be read ({bad.notes}), so its contents could not be reviewed."
                ),
                severity="Advisory",
                evidence=[Evidence(
                    document=bad.name, location="whole package",
                    detail=f"present in the package but extraction failed: {bad.notes}",
                    values={"component": label, "readable": False})],
                suggested_action=f"Replace '{bad.name}' with a readable copy of the {label}.",
                rule_reference="Mandatory document completeness (proposal Check 1).",
            ))
            continue
        outcome.findings.append(Finding(
            check=CHECK,
            title=f"Supporting document not found in the sample package: {label}",
            description=(
                f"No file in the sample package provided for this review matches {label}. "
                "This is recorded as an observation on the sample package; a full DPR "
                "submission is expected to contain it (or a reference to where it is filed)."
            ),
            severity="Advisory",
            evidence=[Evidence(
                document="(package inventory)", location="whole package",
                detail=inventory, values={"missing_component": label})],
            suggested_action=f"Confirm whether the {label} forms part of the full DPR and include it in the submission index.",
            rule_reference="Mandatory document completeness (proposal Check 1).",
        ))
    outcome.note = (f"Package inventory: {len(corpus.documents)} files. Core families present: "
                    f"{sum(1 for k in CORE if _present(corpus, CORE[k]))}/{len(CORE)}; "
                    f"supporting families present: "
                    f"{sum(1 for k in SUPPORTING if _present(corpus, SUPPORTING[k]))}/{len(SUPPORTING)}.")
    if unreadable_families:
        outcome.note += (f" Families present but unreadable (extraction failed, "
                         f"counted as not present): {unreadable_families}.")
    return outcome
