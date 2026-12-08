"""Shared extraction helpers for the extended-pass deep sweep.

Two kinds of source are read here:

* **Workbook internals** the v2 parsers did not cover — structure costing
  sheets ('Culvert', 'Bridge', 'Major Bridge', 'Minor Bridge', 'Summary
  Str.'), the 'RA' rate sheet, 'Forest-LA', and the measurement-sheet
  (``Mes-*``) item blocks used by the measurement-to-abstract trace.
* **PDF tables** located by content, not by page number: candidate pages
  are first found in the corpus's extracted page texts, then re-opened
  with PyMuPDF for ``find_tables`` extraction (the same pattern
  ``structures.py`` and ``sweep.py`` already use).
"""

from __future__ import annotations

import os
import re
import warnings
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

warnings.filterwarnings("ignore")
import fitz

from ..common import to_number

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus, PdfDoc


# --------------------------------------------------------------------------
# PDF table access (content-located pages)
# --------------------------------------------------------------------------

def _open(corpus: Corpus, pdf: PdfDoc):
    return fitz.open(os.path.join(corpus.root, pdf.info.rel_path))


def pages_with(pdf: PdfDoc, *needles: str) -> List[int]:
    """1-based page numbers whose extracted text contains all needles."""
    out = []
    for page_no, text in zip(pdf.page_numbers, pdf.page_texts):
        flat = " ".join(text.split())
        if all(n in flat for n in needles):
            out.append(page_no)
    return out


def tables_on_pages(corpus: Corpus, pdf: PdfDoc, page_numbers: List[int]):
    """(page_no, rows) for every table on the given pages of the PDF."""
    if not page_numbers:
        return []
    doc = _open(corpus, pdf)
    out = []
    try:
        for page_no in page_numbers:
            if 1 <= page_no <= doc.page_count:
                for tab in doc[page_no - 1].find_tables().tables:
                    out.append((page_no, tab.extract()))
    finally:
        doc.close()
    return out


def page_tables(corpus: Corpus, pdf: PdfDoc, *needles: str):
    """Tables on the pages of ``pdf`` whose text contains all needles."""
    return tables_on_pages(corpus, pdf, pages_with(pdf, *needles))


# --------------------------------------------------------------------------
# Workbook structure-count sheets
# --------------------------------------------------------------------------

def count_structure_rows(rows) -> Dict[str, int]:
    """Count data rows per structure type in a costing sheet ('Culvert',
    'Bridge', 'Major Bridge', ...). A data row carries a numeric serial in
    column A and the structure type in column C; section-header rows (type
    in column A only) are not counted."""
    counts: Dict[str, int] = {}
    for row in rows:
        if len(row) < 3:
            continue
        serial = to_number(row[0])
        stype = row[2]
        if serial is not None and isinstance(stype, str) and stype.strip():
            key = " ".join(stype.split()).strip().lower()
            counts[key] = counts.get(key, 0) + 1
    return counts


def summary_str_block(rows) -> Dict[str, int]:
    """The 'Summary Str.' summary block: (structure type -> Nos.) read from
    the block headed 'Type of Structure' / 'Nos. of Structure'."""
    header = None
    for i, row in enumerate(rows):
        cells = [str(c).strip().lower() if isinstance(c, str) else "" for c in row]
        if "nos. of structure" in cells:
            header = (i, cells.index("nos. of structure"))
            break
    if header is None:
        return {}
    start, count_col = header
    type_col = None
    for idx, cell in enumerate(rows[start]):
        if isinstance(cell, str) and cell.strip().lower() == "type of structure":
            type_col = idx
            break
    if type_col is None:
        return {}
    out: Dict[str, int] = {}
    for row in rows[start + 1:]:
        if len(row) <= max(type_col, count_col):
            continue
        stype, count = row[type_col], to_number(row[count_col])
        if isinstance(stype, str) and stype.strip() and count is not None:
            out[" ".join(stype.split()).strip().lower()] = int(count)
    return out


def sheet_total_cell(rows) -> Optional[Tuple[int, int, int]]:
    """(stated_total, listed_rows, total_row) for a costing sheet that ends
    in a 'Total' row carrying a '<n> No.' cell, or None."""
    header_idx = None
    for i, row in enumerate(rows):
        if any(isinstance(c, str) and c.strip().lower().startswith("sr")
               for c in row[:1]):
            header_idx = i
            break
    listed = 0
    for i, row in enumerate(rows):
        if header_idx is not None and i <= header_idx:
            continue
        first = str(row[0]).strip().lower() if row and isinstance(row[0], str) else ""
        if first == "total":
            for cell in row:
                if isinstance(cell, str):
                    m = re.search(r"(\d+)\s*No", cell)
                    if m:
                        return int(m.group(1)), listed, i + 1
            return None
        if row and to_number(row[0]) is not None:
            listed += 1
    return None


# --------------------------------------------------------------------------
# Measurement-sheet (Mes-*) item blocks
# --------------------------------------------------------------------------

def _is_block_header(row) -> bool:
    """A measurement block header: serial in column A, long description in
    column B."""
    if len(row) < 2:
        return False
    serial = to_number(row[0])
    return (serial is not None and 0 < serial <= 99
            and isinstance(row[1], str) and len(row[1].strip()) >= 20)


def mes_blocks(rows) -> List[dict]:
    """Split a measurement sheet into item blocks.

    Each block: serial, description, dimension rows (label + the numeric
    dimension cells in columns D..H), quantity cells (column I) as stated,
    and the block's Total / Say values (column I of the rows whose label
    cell in column H reads 'Total' / 'Say').
    """
    blocks: List[dict] = []
    current: Optional[dict] = None
    for idx, row in enumerate(rows):
        if _is_block_header(row):
            current = {"serial": to_number(row[0]), "description": row[1].strip(),
                       "row": idx + 1, "dims": [], "quantities": [],
                       "say": None, "total": None, "say_rows": 0}
            blocks.append(current)
            continue
        if current is None or len(row) < 9:
            continue
        label = str(row[7]).strip().lower() if isinstance(row[7], str) else ""
        qty = to_number(row[8])
        if label == "say":
            current["say"] = qty
            current["say_rows"] += 1
            continue
        if label.startswith("total"):
            current["total"] = qty
            continue
        dims = [to_number(c) for c in row[3:8]]
        dims = [d for d in dims if d is not None]
        has_label = any(isinstance(c, str) and c.strip() for c in row[2:4])
        if has_label and dims:
            current["dims"].append(dims)
            current["quantities"].append(qty)
    return blocks


def block_measured_qty(block: dict) -> float:
    """Quantity implied by a block's fully-dimensioned rows: product of the
    dimension cells of every row carrying at least three dimensions
    (Nos x L x W [x D]). Rows missing a dimension cannot be measured and
    are excluded."""
    total = 0.0
    for dims in block["dims"]:
        if len(dims) >= 3:
            qty = 1.0
            for d in dims:
                qty *= d
            total += qty
    return total
