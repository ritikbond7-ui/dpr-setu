"""Check 9: signature / seal presence detection (text-layer level).

For every PDF in the package this check searches the extracted text layer
for signature evidence — the words 'signed' / 'signature' / 'signatory',
'seal', 'Sd/-', 'for and on behalf', 'digitally signed' — and inspects the
PDF itself for an embedded digital signature (PyMuPDF signature flags).

A document with **no** signature evidence in its text layer and no embedded
digital signature is reported as an **Advisory** finding, worded honestly:
a scanned ink signature or stamp is an image and cannot appear in the text
layer, so the finding asks for manual verification rather than asserting
that the document is unsigned.

Only fully text-extracted documents are flagged. The two very large drawing
PDFs are text-sampled in this prototype (head + tail pages), so they are
examined and reported in the coverage note but not flagged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import os
import re

import fitz

from ..model import CheckOutcome, Evidence, Finding

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "signature-seal-detection"

_MARKERS = [
    r"\bsigned\b", r"signature", r"signatory", r"\bseal\b", r"sd/-", r"\(sd\)",
    r"for and on behalf", r"digitally signed",
]
_MARKER_RES = [re.compile(rx, re.I) for rx in _MARKERS]


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    sampled_unflagged = []
    for name, pdf in sorted(corpus.pdfs.items()):
        outcome.examined += 1
        outcome.exercised = True
        hits = set()
        for text in pdf.page_texts:
            for rx in _MARKER_RES:
                if rx.search(text):
                    hits.add(rx.pattern)
        sigflags = None
        try:
            doc = fitz.open(os.path.join(corpus.root, pdf.info.rel_path))
            sigflags = doc.get_sigflags()
            doc.close()
        except Exception:
            sigflags = None
        has_digital = isinstance(sigflags, int) and sigflags > 0
        if hits or has_digital:
            outcome.note += f"{name}: signature evidence found ({sorted(hits) or 'digital signature'}). "
            continue
        if pdf.info.text_sampled:
            sampled_unflagged.append(name)
            continue
        detail_bits = [f"text layer of all {pdf.info.pages} pages searched; no signature markers found",
                       "no embedded digital signature in the PDF"]
        if name.startswith("NH 753B TCS"):
            detail_bits.append("drawing title blocks carry typed drawn-by / checked-by / "
                               "designed-by initials only")
        if "Main Report" in name:
            detail_bits.append("document is the Draft DPR (R1)")
        outcome.findings.append(Finding(
            check=CHECK,
            title=f"No signature block detectable in text layer — {name}",
            description=(
                f"No signature block detectable in text layer — may be a scanned stamp; "
                f"manual verification advised. The text layer of '{name}' contains no "
                f"'signed' / signature / seal / signatory marker on any page and the PDF "
                f"carries no embedded digital signature. A scanned ink signature or rubber "
                f"stamp is an image and would not appear in the text layer, so this is a "
                f"verification prompt, not an assertion that the signed original lacks a signature."
            ),
            severity="Advisory",
            evidence=[Evidence(document=name, location="whole document (text layer)",
                               detail="; ".join(detail_bits),
                               values={"pages": pdf.info.pages,
                                       "signature_markers_found": 0,
                                       "digital_signature": False})],
            suggested_action=("Verify the signed original of this document for the consultant's / "
                              "authority's signature and seal; if the submission is a draft, obtain "
                              "the signed final version for the appraisal record."),
            rule_reference="Signature / approval-block detection (proposal Check 9).",
        ))
    if sampled_unflagged:
        outcome.note += ("Not flagged (text-sampled prototype coverage, head + tail pages only): "
                         + "; ".join(sampled_unflagged) + ". ")
    return outcome
