"""Shared fixtures for the DPR-Setu test suite.

Two fixture styles are used:

* **In-memory corpora** — ``PdfDoc`` / ``WorkbookDoc`` objects built directly
  from Python values, for unit-testing individual check modules against
  small, exactly-known inputs.
* **Generated files** — tiny real PDFs (PyMuPDF) and workbooks (openpyxl)
  written into ``tmp_path``, for testing ingestion and the full pipeline the
  way ``run.py`` drives it.

Nothing here reads the NHAI sample package; every fixture is synthetic.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from dprsetu.ingest import Corpus, PdfDoc, WorkbookDoc
from dprsetu.model import DocumentInfo


# --------------------------------------------------------------------------
# In-memory corpus builders
# --------------------------------------------------------------------------

def pdf_doc(name: str, texts, text_sampled: bool = False) -> PdfDoc:
    """A PdfDoc whose extracted pages are exactly ``texts``."""
    info = DocumentInfo(name=name, rel_path=name, kind="pdf", size_bytes=100,
                        pages=len(texts), text_sampled=text_sampled)
    return PdfDoc(info=info, page_texts=list(texts),
                  page_numbers=list(range(1, len(texts) + 1)))


def wb_doc(name: str, sheets, formula_sheets=None) -> WorkbookDoc:
    """A WorkbookDoc from ``{sheet_name: [row, ...]}`` row lists."""
    info = DocumentInfo(name=name, rel_path=name, kind="xlsx", size_bytes=100,
                        sheets=list(sheets))
    if formula_sheets is None:
        formula_sheets = {k: [list(r) for r in v] for k, v in sheets.items()}
    return WorkbookDoc(info=info, sheets=sheets, formula_sheets=formula_sheets)


def make_corpus(root: str = "/tmp/dpr-setu-test", pdfs=(), workbooks=(),
                documents=None) -> Corpus:
    corpus = Corpus(root=root)
    for doc in pdfs:
        corpus.pdfs[doc.info.name] = doc
    for doc in workbooks:
        corpus.workbooks[doc.info.name] = doc
    if documents is None:
        documents = [d.info for d in pdfs] + [d.info for d in workbooks]
    corpus.documents = list(documents)
    return corpus


# --------------------------------------------------------------------------
# The calibrated estimate-workbook fixture (abstract + RECAP that agree,
# except for one deliberately wrong line amount: item 2, 10 x 1000 != 9000)
# --------------------------------------------------------------------------

ABSTRACT_ROWS = [
    ["Sub Estimate No. 1 : Road Works"],
    ["Sr No", "Description", "Quantity", "Rate", "Amount"],
    [1, "Earthwork in excavation", 100, 50, 5000],
    [2, "Concrete work", 10, 1000, 9000],
    ["Total Rs.", None, None, None, 14000],
    ["Say Rs.", None, None, None, 14000],
]

RECAP_ROWS = [
    ["Recapitulation", "Sub Estimate", "Amount (Rs.)"],
    [None, "Sub Estimate No. 1 : Road Works", 14000],
    [None, "Total Civil Cost", 14000],
    [None, "Labour Cess @ 1%", 140],
    ["(A)", "Total (A)", 14140],
    [None, "GST @ 18%", 2545.2],
]


def estimate_sheets():
    """Fresh copies of the abstract + RECAP sheet row lists."""
    return {
        "Abs-Road": [list(r) for r in ABSTRACT_ROWS],
        "RECAP": [list(r) for r in RECAP_ROWS],
    }


@pytest.fixture()
def estimate_corpus():
    """In-memory corpus holding only the calibrated estimate workbook."""
    return make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", estimate_sheets())])


# --------------------------------------------------------------------------
# Real-file generators (for ingest / pipeline tests)
# --------------------------------------------------------------------------

def write_pdf(path, page_texts):
    """Write a real PDF with one page per string in ``page_texts``."""
    import fitz

    doc = fitz.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()
    return path


def write_workbook(path, sheets):
    """Write a real .xlsx from ``{sheet_name: [row, ...]}``."""
    import openpyxl

    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        ws = book.create_sheet(name)
        for row in rows:
            ws.append(row)
    book.save(str(path))
    return path
