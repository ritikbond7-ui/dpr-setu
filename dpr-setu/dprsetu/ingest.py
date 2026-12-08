"""Ingestion: walk a DPR package folder and extract text / tables / workbook
values into a :class:`Corpus` that the checks consume.

Design notes
------------
* PDFs up to ``FULL_TEXT_LIMIT`` bytes are text-extracted page by page.
  Larger drawing PDFs (the sample package contains 373 MB / 294 MB drawing
  files) are *sampled*: page count + first/last pages of text. This is a
  documented limitation of the prototype, not a silent shortcut — the
  ``DocumentInfo.text_sampled`` flag records it and the run log reports it.
* Workbooks are read with openpyxl in read-only, data-only mode (cached
  values). A second, formula view is kept so checks can tell a real blank
  apart from a formula whose cached value is missing.
* Every extracted artefact keeps its provenance (file, page, sheet, row).
"""

from __future__ import annotations

import math
import os
import re
import warnings
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional

warnings.filterwarnings("ignore")

import fitz  # PyMuPDF
import openpyxl

from .model import DocumentInfo

FULL_TEXT_LIMIT = 30 * 1024 * 1024  # 30 MB
SAMPLE_HEAD_PAGES = 5
SAMPLE_TAIL_PAGES = 2


@dataclass
class PdfDoc:
    """A PDF after extraction: its inventory record plus per-page text."""

    info: DocumentInfo
    page_texts: List[str] = field(default_factory=list)  # text per extracted page
    page_numbers: List[int] = field(default_factory=list)  # 1-based page no. per entry

    @property
    def text(self) -> str:
        return "\n".join(self.page_texts)

    def page_of(self, needle: str) -> Optional[int]:
        """1-based page number of the first extracted page containing needle."""
        for num, txt in zip(self.page_numbers, self.page_texts):
            if needle in txt:
                return num
        return None


@dataclass
class WorkbookDoc:
    """A workbook after extraction: cached values plus the formula view."""

    info: DocumentInfo
    sheets: Dict[str, List[list]] = field(default_factory=dict)          # values view
    formula_sheets: Dict[str, List[list]] = field(default_factory=dict)  # formula view


@dataclass
class Corpus:
    """Everything extracted from one DPR package; the checks' only input."""

    root: str
    documents: List[DocumentInfo] = field(default_factory=list)
    pdfs: Dict[str, PdfDoc] = field(default_factory=dict)        # key: file name
    workbooks: Dict[str, WorkbookDoc] = field(default_factory=dict)
    kmz_length_m: Optional[float] = None
    kmz_points: int = 0
    kmz_geometries: List[dict] = field(default_factory=list)  # per-KMZ geometry summary

    def pdf(self, name_contains: str) -> Optional[PdfDoc]:
        for name, doc in self.pdfs.items():
            if name_contains.lower() in name.lower():
                return doc
        return None

    def workbook(self, name_contains: str) -> Optional[WorkbookDoc]:
        for name, doc in self.workbooks.items():
            if name_contains.lower() in name.lower():
                return doc
        return None


def _extract_pdf(path: str, info: DocumentInfo) -> PdfDoc:
    doc = fitz.open(path)
    info.pages = doc.page_count
    if getattr(doc, "is_repaired", False):
        # The parser had to repair this file: content may be missing, and the
        # run must say so instead of claiming a clean parse (DEFECT-RT-04).
        info.notes = (
            "File damage detected: the PDF parser repaired this file while "
            "opening it, so some content may be missing. Treat results for "
            "this document as partial."
        )
    out = PdfDoc(info=info)
    if info.size_bytes <= FULL_TEXT_LIMIT:
        pages = range(doc.page_count)
    else:
        head = range(min(SAMPLE_HEAD_PAGES, doc.page_count))
        tail = range(max(0, doc.page_count - SAMPLE_TAIL_PAGES), doc.page_count)
        pages = sorted(set(head) | set(tail))
        info.text_sampled = True
        info.notes = (
            f"Large file ({info.size_bytes/1e6:.0f} MB): text sampled from "
            f"{len(pages)} of {doc.page_count} pages (head + tail)."
        )
    for i in pages:
        out.page_texts.append(doc[i].get_text())
        out.page_numbers.append(i + 1)
    doc.close()
    return out


def _extract_workbook(path: str, info: DocumentInfo) -> WorkbookDoc:
    wb = WorkbookDoc(info=info)
    for data_only, store in ((True, wb.sheets), (False, wb.formula_sheets)):
        book = openpyxl.load_workbook(path, read_only=True, data_only=data_only)
        info.sheets = book.sheetnames
        for ws in book.worksheets:
            store[ws.title] = [list(row) for row in ws.iter_rows(values_only=True)]
        book.close()
    return wb


def _kmz_geometry(path: str) -> dict:
    """Measure every coordinate line in a KMZ/KML.

    CAD-exported KMZ files may hold projected coordinates (metres) instead of
    lon/lat degrees. The coordinate system is detected from the value ranges:
    geographic data gets geodesic (haversine) lengths, projected data gets
    planar lengths. Returns per-line lengths so checks can look for a
    centreline candidate instead of summing thousands of CAD entities.
    """
    if path.lower().endswith(".kmz"):
        zf = zipfile.ZipFile(path)
        names = [n for n in zf.namelist() if n.lower().endswith(".kml")]
        raw = zf.read(names[0]).decode("utf-8", "ignore") if names else ""
    else:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            raw = fh.read()
    blocks_pts = []
    points = 0
    max_x = max_y = 0.0
    for block in re.findall(r"<coordinates>(.*?)</coordinates>", raw, re.S):
        pts = []
        for tok in block.split():
            parts = tok.split(",")
            if len(parts) >= 2:
                try:
                    x, y = float(parts[0]), float(parts[1])
                except ValueError:
                    continue
                pts.append((x, y))
                max_x = max(max_x, abs(x))
                max_y = max(max_y, abs(y))
        points += len(pts)
        if len(pts) >= 2:
            blocks_pts.append(pts)
    geographic = max_x <= 180.0 and max_y <= 90.0
    lengths = []
    for pts in blocks_pts:
        total = 0.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if geographic:
                p1, p2 = math.radians(y1), math.radians(y2)
                dl = math.radians(y2 - y1)
                dn = math.radians(x2 - x1)
                a = math.sin(dl / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dn / 2) ** 2
                total += 6371000.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
            else:
                total += math.hypot(x2 - x1, y2 - y1)
        lengths.append(total)
    return {"blocks": len(blocks_pts), "points": points,
            "line_lengths_m": lengths,
            "coordinate_system": "geographic (lon/lat)" if geographic else "projected (planar, metres)"}


def build_corpus(root: str) -> Corpus:
    corpus = Corpus(root=root)
    for dirpath, _dirs, files in os.walk(root):
        for fn in sorted(files):
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root)
            ext = os.path.splitext(fn)[1].lower()
            kind = {".pdf": "pdf", ".xlsx": "xlsx", ".kmz": "kmz", ".kml": "kml",
                    ".pptx": "pptx"}.get(ext, "other")
            info = DocumentInfo(name=fn, rel_path=rel, kind=kind,
                                size_bytes=os.path.getsize(path))
            corpus.documents.append(info)
            try:
                if kind == "pdf":
                    corpus.pdfs[fn] = _extract_pdf(path, info)
                elif kind == "xlsx":
                    corpus.workbooks[fn] = _extract_workbook(path, info)
                elif kind in ("kmz", "kml"):
                    geom = _kmz_geometry(path)
                    geom["name"] = fn
                    corpus.kmz_geometries.append(geom)
                    corpus.kmz_points += geom["points"]
                    corpus.kmz_length_m = sum(geom["line_lengths_m"])
                    info.notes = (f"Alignment geometry ({geom['coordinate_system']}): "
                                  f"{geom['blocks']} coordinate blocks, {geom['points']} points.")
                elif kind == "pptx":
                    zf = zipfile.ZipFile(path)
                    slides = [n for n in zf.namelist()
                              if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
                    info.pages = len(slides)
                    info.notes = "Presentation file; inventoried, not text-checked in this prototype."
            except Exception as exc:  # a corrupt file must not kill the run
                # Plain-language reason only; never leak a raw exception repr
                # into user-facing output (DEFECT-RT-05).
                _plain = {
                    "FileDataError": "not a readable file of its declared type",
                    "FileNotFoundError": "file not found",
                    "PermissionError": "file could not be opened (permission)",
                    "IsADirectoryError": "path is a folder, not a file",
                }.get(type(exc).__name__, "file could not be read")
                info.notes = f"EXTRACTION FAILED: {_plain}."
    return corpus
