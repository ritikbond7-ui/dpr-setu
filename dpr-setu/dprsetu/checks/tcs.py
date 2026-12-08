"""Check: Typical Cross-Section (TCS) schedule validation.

The TCS schedule assigns a cross-section type (TCS-1, TCS-7A, ...) to every
chainage segment of the project. This check verifies, from the schedule PDF:

* segment length arithmetic (To - From = stated Length),
* continuity — no gaps or overlaps between consecutive segments,
* coverage — the segments together span the design chainage range,
* type cross-reference — every TCS type used in the schedule is defined in
  the TCS drawing set, and vice versa. Drawing titles write variants in
  parentheses ("TCS-7 (A)"), which the extractor normalises to "7A".
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import re

from ..common import parse_chainage
from ..model import CheckOutcome, Evidence, Finding
from .xcheck_data import design_chainage_range

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "tcs-schedule"
# Variant letter counts only when parenthesised ("TCS-7 (A)") or attached
# directly to the number ("TCS-7A") — never the first letter of the next word
# in the drawing title ("TCS-1\nMEDIA ..." is TCS-1, not "TCS-1M").
_TCS_RE = re.compile(r"TCS[-\s]*(\d{1,2})(?:\s*\(\s*([A-Z])\s*\)|([A-Z])\b)?")


def _code(num: str, letter) -> str:
    return f"{int(num)}{letter or ''}"


def _match_code(m) -> str:
    return _code(m.group(1), m.group(2) or m.group(3))


_SEG_RE = re.compile(
    r"(\d{3}\+\d{3})\s*\n(\d{3}\+\d{3})\s*\n(\d[\d,]*)\s*\n"
    r"(TCS[-\s]*\d{1,2}\s*\(?\s*[A-Z]?\s*\)?)\s*\n([^\n]*)")


def _parse_schedule(text: str):
    """PyMuPDF extracts the schedule table column-wise, so each segment is a
    run of lines: From / To / Length / TCS code / description."""
    rows = []
    for m in _SEG_RE.finditer(text):
        frm, to = parse_chainage(m.group(1)), parse_chainage(m.group(2))
        length = parse_chainage(m.group(3))
        cm = _TCS_RE.search(m.group(4))
        if frm is None or to is None or not cm:
            continue
        rows.append({"from": frm, "to": to, "length": length,
                     "code": _match_code(cm),
                     "desc": m.group(5).strip()})
    rows.sort(key=lambda r: r["from"])
    return rows


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    sched = corpus.pdf("TCS Schedule")
    if sched is None:
        outcome.note = "TCS schedule PDF not found in the package."
        return outcome
    rows = _parse_schedule("\n".join(sched.page_texts))
    if len(rows) < 3:
        outcome.note = f"Only {len(rows)} TCS segments could be parsed; check not exercised."
        return outcome
    outcome.exercised = True
    doc = sched.info.name

    for r in rows:
        outcome.examined += 1
        if r["length"] is not None and abs((r["to"] - r["from"]) - r["length"]) > 1.0:
            outcome.findings.append(Finding(
                check=CHECK,
                title="TCS segment length does not equal To - From",
                description=(
                    f"Segment {r['from']:,.0f} to {r['to']:,.0f} is stated as "
                    f"{r['length']:,.0f} m long, but To - From = {r['to'] - r['from']:,.0f} m."
                ),
                severity="Minor",
                evidence=[Evidence(document=doc, location="TCS schedule table",
                                   detail=f"TCS-{r['code']}: {r['desc'][:60]}",
                                   values={"from_m": r["from"], "to_m": r["to"],
                                           "stated_length_m": r["length"]})],
                suggested_action="Correct the segment length or its end chainages in the TCS schedule.",
                rule_reference="Internal table consistency (notice area iv).",
            ))

    for prev, cur in zip(rows, rows[1:]):
        outcome.examined += 1
        if cur["from"] > prev["to"] + 1.0:
            outcome.findings.append(Finding(
                check=CHECK,
                title="Gap in TCS schedule chainage coverage",
                description=(f"No cross-section is assigned between chainage {prev['to']:,.0f} "
                             f"and {cur['from']:,.0f} — a gap of {cur['from'] - prev['to']:,.0f} m."),
                severity="Major",
                evidence=[Evidence(document=doc, location="TCS schedule table",
                                   detail="consecutive segments",
                                   values={"previous_to_m": prev["to"], "next_from_m": cur["from"]})],
                suggested_action="Assign a TCS type to the uncovered chainage range.",
                rule_reference="Chainage / length consistency (proposal Check 6).",
            ))
        elif cur["from"] < prev["to"] - 1.0:
            outcome.findings.append(Finding(
                check=CHECK,
                title="Overlap in TCS schedule chainage coverage",
                description=(f"Segments overlap between chainage {cur['from']:,.0f} and "
                             f"{prev['to']:,.0f} — an overlap of {prev['to'] - cur['from']:,.0f} m "
                             "would double-count that length."),
                severity="Major",
                evidence=[Evidence(document=doc, location="TCS schedule table",
                                   detail="consecutive segments",
                                   values={"previous_to_m": prev["to"], "next_from_m": cur["from"]})],
                suggested_action="Correct the segment boundaries so each chainage has exactly one TCS type.",
                rule_reference="Chainage / length consistency (proposal Check 6).",
            ))

    design = design_chainage_range(corpus)
    if design:
        outcome.examined += 1
        start_gap = rows[0]["from"] - design[0]
        end_gap = design[1] - rows[-1]["to"]
        if abs(start_gap) > 5 or abs(end_gap) > 5:
            outcome.findings.append(Finding(
                check=CHECK,
                title="TCS schedule does not span the full design chainage range",
                description=(
                    f"The TCS schedule runs {rows[0]['from']:,.0f} to {rows[-1]['to']:,.0f}, while "
                    f"the design chainage range is {design[0]:,.0f} to {design[1]:,.0f}."
                ),
                severity="Major",
                evidence=[Evidence(document=doc, location="TCS schedule, first/last segment",
                                   detail="schedule extent",
                                   values={"schedule_from": rows[0]["from"], "schedule_to": rows[-1]["to"],
                                           "design_from": design[0], "design_to": design[1]})],
                suggested_action="Extend or correct the TCS schedule to cover the full design length.",
                rule_reference="Chainage / length consistency (proposal Check 6).",
            ))

    drawings = corpus.pdf("TCS -")
    if drawings is not None:
        defined = {_match_code(m)
                   for m in _TCS_RE.finditer("\n".join(drawings.page_texts))}
        used = {r["code"] for r in rows}
        outcome.examined += len(used | defined)
        for code in sorted(used - defined):
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"TCS-{code} is used in the schedule but not defined in the TCS drawing set",
                description=(f"The TCS schedule assigns TCS-{code} to project chainages, but no "
                             f"drawing titled TCS-{code} appears in the TCS drawing set."),
                severity="Major",
                evidence=[Evidence(document=doc, location="TCS schedule table",
                                   detail=f"TCS-{code} used",
                                   values={"code": code}),
                          Evidence(document=drawings.info.name, location="drawing titles",
                                   detail=f"defined types: {', '.join(sorted(defined))}",
                                   values={})],
                suggested_action=f"Add the TCS-{code} drawing to the drawing set or correct the schedule.",
                rule_reference="Report-drawing parameter agreement (proposal Check 5).",
            ))
        for code in sorted(defined - used):
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"TCS-{code} drawing is supplied but never used in the TCS schedule",
                description=(f"A drawing for TCS-{code} is included in the TCS drawing set, but the "
                             "schedule never assigns it to any chainage."),
                severity="Advisory",
                evidence=[Evidence(document=drawings.info.name, location="drawing titles",
                                   detail=f"TCS-{code} defined", values={"code": code})],
                suggested_action="Confirm whether this cross-section is still required; remove or schedule it.",
                rule_reference="Report-drawing parameter agreement (proposal Check 5).",
            ))
    outcome.note = f"{len(rows)} TCS segments parsed."
    return outcome
