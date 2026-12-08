"""Shared extraction helpers for the extended-pass text-consistency sweep.

Two sources the v2 suite did not parse:

* **The PPTX deck** — read directly from the zip: slide texts (all
  ``<a:t>`` runs joined) and slide tables (``<a:tbl>`` rows of ``<a:tc>``
  cell texts), in slide order.
* **TCS drawing titles** — the drawings PDF is re-opened with PyMuPDF and
  each page's title block parsed for its TCS code and title text (the
  corpus's sampled page text is not relied on for title blocks).
"""

from __future__ import annotations

import os
import re
import warnings
import zipfile
from typing import TYPE_CHECKING, Dict, List, Optional
from xml.etree import ElementTree as ET

warnings.filterwarnings("ignore")
import fitz

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus, PdfDoc

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _slide_sort_key(name: str) -> int:
    m = re.search(r"slide(\d+)\.xml$", name)
    return int(m.group(1)) if m else 0


def pptx_slides(path: str) -> List[dict]:
    """Slides of a .pptx in deck order: {"number", "text", "tables"} where
    tables is a list of tables, each a list of rows of cell strings."""
    slides = []
    with zipfile.ZipFile(path) as zf:
        names = sorted((n for n in zf.namelist()
                        if re.search(r"ppt/slides/slide\d+\.xml$", n)),
                       key=_slide_sort_key)
        for name in names:
            root = ET.fromstring(zf.read(name))
            text = " ".join(t.text or "" for t in root.iter(f"{_A}t"))
            tables = []
            for tbl in root.iter(f"{_A}tbl"):
                rows = []
                for tr in tbl.iter(f"{_A}tr"):
                    row = []
                    for tc in tr.iter(f"{_A}tc"):
                        row.append(" ".join(t.text or ""
                                            for t in tc.iter(f"{_A}t")).strip())
                    rows.append(row)
                tables.append(rows)
            slides.append({"number": _slide_sort_key(name),
                           "text": " ".join(text.split()), "tables": tables})
    return slides


def find_pptx(corpus: Corpus) -> Optional[str]:
    """Absolute path of the package's presentation, if one was parsed."""
    for doc in corpus.documents:
        rel = getattr(doc, "rel_path", "")
        if rel.lower().endswith((".pptx", ".ppt")):
            return os.path.join(corpus.root, rel)
    return None


_DRAW_CODE = re.compile(r"TCS-\s*(\d+)\s*\(\s*([A-Z])\s*\)")
_DRAW_TITLE = re.compile(
    r"TCS TITLE\s*:\s*NOTES\s*:\s*TCS LOCATION:\s*\d+\s*(.+?)(?:\s*1\)|$)", re.S)


def drawing_titles(corpus: Corpus, pdf: PdfDoc) -> Dict[str, str]:
    """TCS type code (e.g. '13B') -> title-block description, read from the
    drawings PDF page by page. First title seen per type wins."""
    doc = fitz.open(os.path.join(corpus.root, pdf.info.rel_path))
    titles: Dict[str, str] = {}
    try:
        for page in doc:
            text = page.get_text()
            cm = _DRAW_CODE.search(text)
            tm = _DRAW_TITLE.search(text)
            if cm and tm:
                code = f"{cm.group(1)}{cm.group(2)}"
                titles.setdefault(code, " ".join(tm.group(1).split()))
    finally:
        doc.close()
    return titles
