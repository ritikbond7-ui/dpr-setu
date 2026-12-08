"""Core data model for DPR-Setu.

A *Finding* is the single output unit of every check. It always carries:
  - a severity (Critical / Major / Minor / Advisory),
  - the check that produced it,
  - a plain-language description,
  - structured evidence: document, location (page / sheet / row / table),
    the values that were extracted and compared,
  - and a suggested compliance action for the DPR consultant / reviewing officer.

Nothing in this model allows a finding without evidence: ``Finding`` requires a
non-empty evidence list.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

SEVERITIES = ("Critical", "Major", "Minor", "Advisory")

_counter = itertools.count(1)


@dataclass
class Evidence:
    """One piece of traceable evidence behind a finding."""

    document: str                       # file name (as supplied in the DPR package)
    location: str                       # e.g. "page 3", "sheet 'Abs-Drain', row 10"
    detail: str                         # what was found there
    values: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Finding:
    """A single review observation produced by a check."""

    check: str                          # check id, e.g. "estimate-arithmetic"
    title: str                          # short headline
    description: str                    # what is wrong / inconsistent
    severity: str                       # one of SEVERITIES
    evidence: List[Evidence]            # at least one item, enforced below
    suggested_action: str               # suggested compliance action
    rule_reference: Optional[str] = None  # requirement / logic the check applies
    clause_ref: Optional[str] = None    # verified IRC/MoRTH/MCA clause (clause map);
                                        # None where no citable clause exists — never invented
    id: str = field(default_factory=lambda: f"F-{next(_counter):03d}")

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")
        if not self.evidence:
            raise ValueError("a finding must carry at least one piece of evidence")

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d


@dataclass
class DocumentInfo:
    """Inventory + extraction record for one file in the DPR package."""

    name: str
    rel_path: str
    kind: str                           # pdf / xlsx / kmz / pptx / other
    size_bytes: int
    pages: Optional[int] = None         # PDFs / PPT slides
    sheets: Optional[List[str]] = None  # workbooks
    text_sampled: bool = False          # True when only part of the file was text-extracted
    notes: str = ""


@dataclass
class CheckOutcome:
    """What one check did: whether it ran, how much it examined, what it found."""

    check: str
    exercised: bool
    examined: int = 0                   # number of items / rows / values examined
    findings: List[Finding] = field(default_factory=list)
    note: str = ""                      # why not exercised, or a coverage note

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["findings"] = [f.to_dict() for f in self.findings]
        return d
