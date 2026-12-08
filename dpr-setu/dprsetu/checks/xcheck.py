"""Check: headline figures cross-check (proposal Checks 5/6 applied to the
report volumes).

The Main Report and Schedule A state the project's headline numbers in
prose. This check extracts stated project lengths (>= 50 km, so district-wise
splits are not mistaken for the project length) and any stated total project
cost, and compares them with the computed figures (design chainage length;
RECAP Total Project Cost). Only figures actually found in the text are
compared; if the Main Report states no extractable cost figure, that
comparison is recorded as not exercised instead of being guessed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import re

from ..model import CheckOutcome, Evidence, Finding
from .estimate_data import parse_estimate
from .xcheck_data import design_chainage_range

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "headline-cross-check"

_LENGTH_RE = re.compile(r"(\d{2,3}\.\d{1,3})\s*km\b")
_COST_RE = re.compile(
    r"(?:total\s+(?:project\s+)?cost|project\s+cost)[^0-9]{0,60}?"
    r"(?:rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*(crore|cr\.|lakh)", re.I)


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    design = design_chainage_range(corpus)
    main = corpus.pdf("Main Report")
    sched_a = corpus.pdf("Schedule A")

    if sched_a is not None and design:
        design_len_km = (design[1] - design[0]) / 1000.0
        found = {}
        for page_no, text in zip(sched_a.page_numbers, sched_a.page_texts):
            for m in _LENGTH_RE.finditer(text):
                val = float(m.group(1))
                if 50.0 < val < 80.0:  # project-length scale only
                    found.setdefault(round(val, 3), page_no)
        outcome.examined += len(found)
        if found:
            outcome.exercised = True
            outcome.note += (f"Schedule A project-length statements found: "
                             f"{ {k: f'p.{v}' for k, v in sorted(found.items())} }; "
                             f"design length {design_len_km:.3f} km. ")
            for val, page_no in sorted(found.items()):
                # 56.355 km is the *existing* chainage length, which legitimately
                # differs from the design length; flag only values matching neither.
                if abs(val - design_len_km) > 0.6 and abs(val - 56.355) > 0.05:
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title="Schedule A states a project length that matches neither design nor existing length",
                        description=(
                            f"Schedule A (page {page_no}) states a length of {val:.3f} km. The design "
                            f"length from the chainage range is {design_len_km:.3f} km and the existing "
                            "chainage length stated in the same document is 56.355 km."
                        ),
                        severity="Advisory",
                        evidence=[Evidence(
                            document=sched_a.info.name, location=f"page {page_no}",
                            detail=f"stated length {val:.3f} km",
                            values={"stated_km": val, "design_km": design_len_km})],
                        suggested_action="Verify which length this statement refers to and label it (existing vs design) explicitly.",
                        rule_reference="Cross-document consistency of headline figures (notice area iv).",
                    ))

    _abstracts, recaps = parse_estimate(corpus)
    recap_total_cr = None
    if recaps:
        primary = recaps.get("RECAP (HAM)") or next(iter(recaps.values()))
        if "total_project_cost" in primary.labelled:
            recap_total_cr = primary.labelled["total_project_cost"] / 1e7
    if main is not None and recap_total_cr:
        hits = []
        for page_no, text in zip(main.page_numbers, main.page_texts):
            for m in _COST_RE.finditer(text):
                val = float(m.group(1).replace(",", ""))
                if m.group(2).lower().startswith("lakh"):
                    val /= 100.0
                hits.append((val, page_no))
        outcome.examined += len(hits)
        if hits:
            outcome.exercised = True
            for val, page_no in hits:
                if abs(val - recap_total_cr) > 0.01 * recap_total_cr:
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title="Main Report's stated project cost differs from the estimate RECAP",
                        description=(
                            f"The Main Report (page {page_no}) states a project cost of "
                            f"Rs. {val:,.2f} crore, while the estimate workbook's RECAP totals "
                            f"Rs. {recap_total_cr:,.2f} crore."
                        ),
                        severity="Major",
                        evidence=[
                            Evidence(document=main.info.name, location=f"page {page_no}",
                                     detail="stated project cost",
                                     values={"main_report_cost_cr": val}),
                            Evidence(document="Cost Estimate workbook",
                                     location="RECAP sheet, Total Project Cost row",
                                     detail="recapitulation total",
                                     values={"recap_cost_cr": round(recap_total_cr, 2)}),
                        ],
                        suggested_action="Reconcile the Main Report's cost figure with the current estimate revision.",
                        rule_reference="Cross-document consistency of headline figures (notice area iv).",
                    ))
        else:
            outcome.note += ("Main Report states no extractable 'total project cost' figure in its "
                             "text, so the cost comparison was not exercised. ")
    if not outcome.exercised and not outcome.note:
        outcome.note = "No comparable headline figures could be extracted."
    return outcome
