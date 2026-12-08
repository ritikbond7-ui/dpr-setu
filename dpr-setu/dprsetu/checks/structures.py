"""Check: structure inventory consistency (Proposal Check 7).

Schedule A carries a summary table of the structures on the site ("No. of
Major Bridges 01, No. of Minor Bridges 20, No. of Pipe Culverts 69, ...").
Schedule B carries the corresponding development details. This check extracts
the summary counts from Schedule A's tables (PyMuPDF table extraction) and
counts the per-category entries in Schedule B's tables, then compares them
category by category.

Because the two schedules present the inventory in different forms (Schedule
B may list only structures proposed for works, in tables whose layout the
extractor reads imperfectly), a mismatch is reported as **Advisory** with the
extraction method stated — it is a prompt for the officer to verify, not an
assertion of error. If either side cannot be extracted at all, the check
reports itself as *not exercised* rather than guessing a count.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import os
import re
import warnings

warnings.filterwarnings("ignore")
import fitz

from ..model import CheckOutcome, Evidence, Finding

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "structure-inventory"

CATEGORIES = {
    "major bridge": ("major bridge",),
    "minor bridge": ("minor bridge",),
    "box culvert": ("box culvert",),
    "pipe culvert": ("pipe culvert",),
    "slab culvert": ("slab culvert",),
    "grade separator": ("grade separator",),
    "canal syphon": ("canal syphon", "canal siphon"),
}


def _tables(path):
    doc = fitz.open(path)
    for page_no in range(doc.page_count):
        try:
            for tab in doc[page_no].find_tables().tables:
                yield page_no + 1, tab.extract()
        except Exception:
            continue
    doc.close()


def _count_from_schedule_a(path):
    """Summary rows of the form 'No. of <category>' with an integer count."""
    counts, pages = {}, {}
    for page_no, rows in _tables(path):
        for row in rows:
            if not row:
                continue
            label = " ".join(str(c or "") for c in row).lower()
            for cat, keys in CATEGORIES.items():
                if cat in counts:
                    continue
                if any(k in label for k in keys) and ("no." in label or "number" in label):
                    nums = [c for c in row
                            if isinstance(c, str) and re.fullmatch(r"\d{1,4}", c.strip())]
                    if nums:
                        counts[cat] = int(nums[-1])
                        pages[cat] = page_no
    return counts, pages


def _count_from_schedule_b(path):
    """Count table rows in Schedule B that name the category and a chainage."""
    counts = {cat: 0 for cat in CATEGORIES}
    seen = set()
    for page_no, rows in _tables(path):
        for row in rows:
            if not row:
                continue
            text = " ".join(str(c or "") for c in row).lower()
            key = (page_no, text[:80])
            if key in seen:
                continue
            seen.add(key)
            for cat, keys in CATEGORIES.items():
                if any(k in text for k in keys) and re.search(r"\d{3}\+\d{3}", text):
                    counts[cat] += 1
    return {c: n for c, n in counts.items() if n > 0}


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    sched_a = corpus.pdf("Schedule A")
    sched_b = corpus.pdf("Schedule B")
    if sched_a is None or sched_b is None:
        outcome.note = "Schedule A or Schedule B not found in the package."
        return outcome
    a_path = os.path.join(corpus.root, sched_a.info.rel_path)
    b_path = os.path.join(corpus.root, sched_b.info.rel_path)
    a_counts, a_pages = _count_from_schedule_a(a_path)
    b_counts = _count_from_schedule_b(b_path)
    if not a_counts:
        outcome.note = ("Schedule A's structure summary table could not be extracted reliably "
                        "with table extraction; check not exercised rather than guessed.")
        return outcome
    if not b_counts:
        outcome.note = (f"Schedule A summary extracted ({a_counts}) but Schedule B's structure "
                        "lists could not be extracted reliably; comparison not exercised.")
        return outcome
    outcome.exercised = True
    for cat, a_n in sorted(a_counts.items()):
        b_n = b_counts.get(cat)
        outcome.examined += 1
        if b_n is None or a_n == b_n:
            continue
        outcome.findings.append(Finding(
            check=CHECK,
            title=f"Structure count may differ between Schedule A and Schedule B — {cat}",
            description=(
                f"Schedule A's summary counts {a_n} {cat}(s), while {b_n} entr(ies) identified "
                f"as {cat} could be extracted from Schedule B's tables. The two schedules "
                "present the inventory differently (Schedule B may list only structures "
                "proposed for works), so this extraction-based count is flagged for manual "
                "verification rather than asserted as an error."
            ),
            severity="Advisory",
            evidence=[
                Evidence(document=sched_a.info.name,
                         location=f"page {a_pages.get(cat)}, structure summary table",
                         detail=f"No. of {cat}", values={"schedule_a_count": a_n}),
                Evidence(document=sched_b.info.name, location="structure lists (tables)",
                         detail=f"{cat} entries with chainages extracted",
                         values={"schedule_b_extracted_count": b_n}),
            ],
            suggested_action=f"Verify the {cat} inventory against Schedule B's lists manually.",
            rule_reference="Structure inventory consistency (proposal Check 7).",
        ))
    if not outcome.findings:
        outcome.note = (f"Schedule A summary {a_counts} agrees with the counts extracted from "
                        f"Schedule B {b_counts} on all compared categories.")
    return outcome
