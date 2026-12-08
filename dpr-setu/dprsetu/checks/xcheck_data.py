"""Cross-document reference helpers shared by several checks.

Currently: the project design chainage range, which several documents state
independently — Schedule A states it in its header ("Design Ch. 116+670 to
Design Ch. 172+900"), and the alignment reports imply it from their first and
last stations. The first source that parses wins, and the source is always
reported with the value so a finding can cite it.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Optional, Tuple

from ..common import parse_chainage

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus

_DESIGN_RE = re.compile(
    r"Design Ch\.?\s*(\d{3}\+\d{3})\s*to\s*Design Ch\.?\s*(\d{3}\+\d{3})", re.I)


def design_chainage_range(corpus: Corpus) -> Optional[Tuple[float, float, str, str]]:
    """(start_m, end_m, source_document, source_detail) or None."""
    for name, pdf in corpus.pdfs.items():
        for page_no, text in zip(pdf.page_numbers, pdf.page_texts):
            m = _DESIGN_RE.search(" ".join(text.split()))
            if m:
                start = parse_chainage(m.group(1))
                end = parse_chainage(m.group(2))
                if start is not None and end is not None and end > start:
                    return start, end, name, f"page {page_no}, project header"
    return None
