"""Shared extraction helpers for the cost-estimate workbook.

The estimate workbook is the heart of the arithmetic checks, so its parsing
rules are calibrated carefully against the real file:

* Abstract sheets are titled "Sub Estimate No. <n> : <name>" in their first
  rows. The number may carry a letter suffix (9A, 9B, 16A) and is kept as a
  string — collapsing 9A and 9B into "9" loses a whole bridge.
* An abstract may contain an intermediate "Total Rs." row part-way down
  (Abs-Bus Bay does), with more items after it. The parser therefore never
  stops at the first Total row: it collects every item row, and takes the
  stated total as the Total-row value *closest to the sum of the items* —
  the only candidate that can actually be the sheet's total.
* Total / Say labels are recognised wherever they sit in the row
  (``_row_label``): Abs-Junction prints a bare "Total" in its Rate column
  and Abs-Furniture prints "Total Rs." there too, so scanning only the
  first two columns silently left those sheets with no stated total and
  disabled every comparison that needs one.
* Cells hold cached values from the consultant's Excel. A formula whose
  cached value is missing reads as None; the item is then marked
  ``amount_is_formula`` so checks count it as *unverifiable*, never as an
  error.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional

from ..common import is_error_value, to_number

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus

_SUB_RE = re.compile(r"Sub\s*Estimate\s*No\.?\s*(\d+\s*[A-Za-z]?)", re.I)


def norm_sub(raw: str) -> str:
    """Normalise a sub-estimate number for comparison ('9 a' -> '9A')."""
    return re.sub(r"\s+", "", raw).upper()


@dataclass
class AbstractItem:
    """One priced line of an abstract sheet (values as cached in the file)."""
    sr: Optional[float]
    quantity: Optional[float]
    rate: Optional[float]
    amount: Optional[float]
    row: int
    description: str = ""
    amount_is_formula: bool = False


@dataclass
class AbstractSheet:
    """A parsed abstract sheet: its items plus the totals it states."""

    sheet: str
    sub_no: Optional[str]
    title: str
    items: List[AbstractItem] = field(default_factory=list)
    stated_total: Optional[float] = None
    total_row: Optional[int] = None
    say_total: Optional[float] = None

    # Compatibility aliases (both naming styles are used across the checks).
    @property
    def sub_estimate_no(self):
        return self.sub_no

    @property
    def sub_estimate_title(self):
        return self.title

    @property
    def say(self):
        return self.say_total

    @property
    def items_sum(self) -> float:
        return sum(i.amount for i in self.items if i.amount is not None)


@dataclass
class RecapSheet:
    """A parsed RECAP sheet: sub-estimate lines plus labelled component totals."""

    sheet: str
    subs: Dict[str, dict] = field(default_factory=dict)       # no -> {amount, row, label}
    labelled: Dict[str, float] = field(default_factory=dict)  # key -> amount
    labelled_rows: Dict[str, int] = field(default_factory=dict)
    final_label: str = ""                                     # text of the final total row


def estimate_workbook(corpus: Corpus):
    """(name, WorkbookDoc) of the cost-estimate workbook, or (None, None)."""
    for name, wb in corpus.workbooks.items():
        if any(s.strip().upper().startswith("RECAP") for s in wb.sheets):
            return name, wb
    for name, wb in corpus.workbooks.items():
        if "cost estimate" in name.lower():
            return name, wb
    # Foreign packages (no RECAP sheet, no 'cost estimate' name): recognise
    # a workbook by a generically detectable BOQ item table, so a tender
    # BOQ from another PWD system can still be checked (round-2 adapter).
    for name, wb in corpus.workbooks.items():
        if any(_boq_header(rows) for rows in wb.sheets.values()):
            return name, wb
    return None, None


def declared_sub_numbers(corpus: Corpus) -> Dict[str, List[str]]:
    """Sub-estimate numbers declared in the title rows of *any* sheet of the
    estimate workbook (abstracts, measurement sheets, summary sheets alike),
    mapped to the sheet names declaring them. Used for coverage: a RECAP line
    is 'covered' if some sheet declares its number."""
    _name, wb = estimate_workbook(corpus)
    declared: Dict[str, List[str]] = {}
    if wb is None:
        return declared
    for sheet_name, rows in wb.sheets.items():
        for row in rows[:6]:
            hit = None
            for cell in row:
                if isinstance(cell, str):
                    m = _SUB_RE.search(cell)
                    if m:
                        hit = norm_sub(m.group(1))
                        break
            if hit:
                declared.setdefault(hit, []).append(sheet_name)
                break
    return declared


def _row_label(row) -> Optional[str]:
    """The row's label cell, normalised, or None.

    Abstract sheets do not all put their "Total" / "Say" labels in the
    first columns: in this DPR family Abs-Junction and Abs-Furniture print
    the label in the Rate column with the value beside it. A cell counts
    as a label only when it is short (<= 24 chars) — item descriptions are
    long sentences and can contain words like "total" without being a
    total row.
    """
    for c in row:
        if isinstance(c, str):
            t = re.sub(r"\s+", " ", c.strip().lower())
            if t and len(t) <= 24:
                return t
    return None


def _header_row(rows) -> Optional[int]:
    for i, row in enumerate(rows):
        joined = " ".join(str(c).lower() if isinstance(c, str) else "" for c in row)
        if "sr" in joined and "amount" in joined and ("quantity" in joined or "qty" in joined):
            return i
    return None


def _boq_header(rows):
    """Detect a generic BOQ / estimate item-table header (foreign layouts).

    A header row names Quantity, Rate and Amount columns (serial and
    description columns are picked up when present). This is deliberately
    separate from ``_header_row``: that detector is calibrated to the DPR
    family this pipeline was built on, while this one exists so a tender
    BOQ from another system (e.g. a state PWD's TENDER_ITEM_UPLOAD sheet,
    header row 11: SERIAL No. | ... | Rate | Quantity | Amount) can be
    recognised without any manual column mapping. Returns
    (row_index, {qty, rate, amount, sr, desc}) or None.
    """
    for i, row in enumerate(rows[:40]):
        col = {}
        for idx, cell in enumerate(row):
            if not isinstance(cell, str):
                continue
            t = " ".join(cell.lower().split())
            if "quantity" in t or t == "qty":
                col.setdefault("qty", idx)
            elif t == "rate" or t.startswith("rate ") or t.startswith("rate("):
                col.setdefault("rate", idx)
            elif "amount" in t:
                col.setdefault("amount", idx)
            elif t.startswith("sr") or "serial" in t:
                col.setdefault("sr", idx)
            elif "description" in t:
                col.setdefault("desc", idx)
        if {"qty", "rate", "amount"} <= set(col):
            return i, col
    return None


def _say_in_rupees(raw, say_row, amt_idx, formula_rows, sheet):
    """A 'Say' figure may be stated in a smaller unit than rupees (the
    CHEPS BOQ states it in lakhs: ``=+J75/100000``). Determine the scale
    from the Say cell's own formula when it divides or multiplies by a
    power of ten; otherwise infer the unique power-of-ten scale that
    makes the figure agree with the sheet's own total (a Say figure is
    the total rounded in its stated unit, so exactly one scale can
    agree). Returns the figure in rupees."""
    if formula_rows is not None and say_row is not None \
            and say_row - 1 < len(formula_rows):
        frow = formula_rows[say_row - 1]
        f = frow[amt_idx] if amt_idx < len(frow) else None
        if isinstance(f, str):
            m = re.search(r"/\s*(100000|1000)\b", f)
            if m:
                return raw * int(m.group(1))
            m = re.search(r"\*\s*(100000|1000)\b", f)
            if m:
                return raw / int(m.group(1))
    total = sheet.stated_total if sheet.stated_total is not None else sheet.items_sum
    if total:
        for scale in (1, 1000, 100000):
            if abs(raw * scale - total) <= max(2.0, 0.005 * scale):
                return raw * scale
    return raw


def parse_boq_sheet(name: str, rows, formula_rows=None) -> Optional[AbstractSheet]:
    """Parse a foreign BOQ / estimate sheet (generic header detection)
    into an AbstractSheet, so the estimate-arithmetic rules exercise on
    it without manual mapping. Mirrors parse_abstract's structure: item
    rows under the header, a Total row (label starting 'total', value in
    the Amount column), and a 'Say' row (unit-aware, see _say_in_rupees).
    Returns None when the sheet is not a recognisable item table."""
    found = _boq_header(rows)
    if not found:
        return None
    hdr, col = found
    title = ""
    for row in rows[:hdr]:
        for cell in row:
            if isinstance(cell, str) and len(cell.strip()) > 25:
                title = cell.strip()
                break
        if title:
            break
    sheet = AbstractSheet(sheet=name, sub_no=None, title=title or name)
    total_candidates = []
    say_raw, say_row = None, None
    for r in range(hdr + 1, len(rows)):
        row = rows[r]
        if any(isinstance(c, str) and _SUB_RE.search(c) for c in row):
            break

        def cell(key):
            idx = col.get(key)
            return to_number(row[idx]) if idx is not None and idx < len(row) else None

        label = None
        for c in row:
            if isinstance(c, str):
                t = " ".join(c.split()).lower()
                if t and len(t) <= 30:
                    label = t
                    break
        amount = cell("amount")
        if label is not None and label.startswith("total"):
            if amount is not None and amount > 0:
                total_candidates.append((r + 1, amount))
            continue
        if label is not None and label.startswith("say"):
            if amount is not None:
                say_raw, say_row = amount, r + 1
            continue
        sr, qty, rate = cell("sr"), cell("qty"), cell("rate")
        if sr is None and qty is None:
            continue
        desc = ""
        for c in row:
            if isinstance(c, str) and len(c) > len(desc):
                desc = c
        is_formula = False
        if amount is None and formula_rows is not None and r < len(formula_rows):
            fcell = formula_rows[r][col["amount"]] if col["amount"] < len(formula_rows[r]) else None
            is_formula = isinstance(fcell, str) and fcell.startswith("=")
        sheet.items.append(AbstractItem(sr=sr, quantity=qty, rate=rate, amount=amount,
                                        row=r + 1, description=desc[:90],
                                        amount_is_formula=is_formula))
    if len(sheet.items) < 3:
        return None
    if total_candidates:
        if sheet.items_sum > 0:
            sheet.total_row, sheet.stated_total = min(
                total_candidates, key=lambda rv: abs(rv[1] - sheet.items_sum))
        else:
            sheet.total_row, sheet.stated_total = max(total_candidates, key=lambda rv: rv[1])
    if say_raw is not None:
        sheet.say_total = _say_in_rupees(say_raw, say_row, col["amount"],
                                         formula_rows, sheet)
    return sheet


def parse_abstract(name: str, rows, formula_rows=None) -> Optional[AbstractSheet]:
    """Parse one abstract sheet. Returns None if it is not an abstract."""
    sub_no, title = None, ""
    for row in rows[:6]:
        for cell in row:
            if isinstance(cell, str):
                m = _SUB_RE.search(cell)
                if m:
                    sub_no, title = norm_sub(m.group(1)), cell.strip()
                    break
        if sub_no:
            break
    hdr = _header_row(rows)
    if hdr is None:
        return None
    col = {}
    for idx, cell in enumerate(rows[hdr]):
        t = str(cell).lower() if isinstance(cell, str) else ""
        if "quantity" in t or t.strip() == "qty":
            col.setdefault("qty", idx)
        elif t.strip().startswith("sr"):
            col.setdefault("sr", idx)
        elif "rate" in t:
            col.setdefault("rate", idx)
        elif "amount" in t:
            col.setdefault("amount", idx)
    if not {"qty", "amount"} <= set(col):
        return None

    sheet = AbstractSheet(sheet=name, sub_no=sub_no, title=title)
    total_candidates = []
    for r in range(hdr + 1, len(rows)):
        row = rows[r]
        # A second "Sub Estimate No." title starts a new section (e.g.
        # Abs-Toll carries a second abstract for the Administrative Building);
        # only the first section belongs to this sheet's declared number.
        if any(isinstance(c, str) and _SUB_RE.search(c) for c in row):
            break
        # Skip the column-number row some abstracts carry under the header
        # ("1 | 2 | 3 | 4 | 5 | 6 | 7") — it is not an item.
        numeric_cells = [(idx + 1, to_number(c)) for idx, c in enumerate(row)]
        if sum(1 for pos, v in numeric_cells if v is not None and v == pos) >= 4:
            continue
        label = _row_label(row)
        if label is not None and (label == "total" or label.startswith("total rs")
                                  or label.startswith("total amount")):
            for c in row:
                v = to_number(c)
                if v is not None and v > 0:
                    total_candidates.append((r + 1, v))
            continue
        if label is not None and label.startswith("say") and "per km" not in label:
            nums = [n for n in (to_number(c) for c in row) if n]
            if nums:
                sheet.say_total = max(nums)
            continue
        def cell(key):
            idx = col.get(key)
            return to_number(row[idx]) if idx is not None and idx < len(row) else None
        sr, qty, rate, amount = cell("sr"), cell("qty"), cell("rate"), cell("amount")
        if sr is None and qty is None:
            # Not an item row (totals are handled above; this also filters
            # trailing "CC / certified" rows that repeat the total).
            continue
        desc = ""
        for c in row:
            if isinstance(c, str) and len(c) > len(desc):
                desc = c
        is_formula = False
        if amount is None and formula_rows is not None and r < len(formula_rows):
            fcell = formula_rows[r][col["amount"]] if col["amount"] < len(formula_rows[r]) else None
            is_formula = isinstance(fcell, str) and fcell.startswith("=")
        sheet.items.append(AbstractItem(sr=sr, quantity=qty, rate=rate, amount=amount,
                                        row=r + 1, description=desc[:90],
                                        amount_is_formula=is_formula))
    if total_candidates:
        if sheet.items_sum > 0:
            sheet.total_row, sheet.stated_total = min(
                total_candidates, key=lambda rv: abs(rv[1] - sheet.items_sum))
        else:
            sheet.total_row, sheet.stated_total = max(total_candidates, key=lambda rv: rv[1])
    return sheet


def parse_recap(name: str, rows) -> Optional[RecapSheet]:
    """Parse a RECAP sheet.

    The sheet carries several amount columns (current Amount (Rs.), the same
    in crores, Old Amount, Diff, ...). Amounts are therefore read from the
    *Amount (Rs.) column identified in the header row* — never as the maximum
    numeric in the row, which would pick up a previous revision's amount.
    Component rows (A)–(E) are identified by their letter marker cell.
    """
    recap = RecapSheet(sheet=name)
    amt_col = 2  # default: the layout used by this DPR family
    for row in rows[:6]:
        for idx, cell in enumerate(row):
            if isinstance(cell, str) and "amount" in cell.lower() and "rs" in cell.lower() \
                    and "cr" not in cell.lower():
                amt_col = idx
                break

    def amount_of(row):
        if amt_col < len(row):
            v = to_number(row[amt_col])
            if v is not None:
                return v
        return None

    for r, row in enumerate(rows):
        text = " ".join(str(c) for c in row if isinstance(c, str))
        label = str(row[1]) if len(row) > 1 and isinstance(row[1], str) else text
        marker = str(row[0]).strip() if row and isinstance(row[0], str) else ""
        low = label.lower()
        amount = amount_of(row)
        m = _SUB_RE.search(text)
        if m and amount is not None:
            key = norm_sub(m.group(1))
            recap.subs[key] = {"amount": amount, "row": r + 1, "label": text.strip()[:110]}
            continue
        if amount is None:
            continue
        lab, lrows = recap.labelled, recap.labelled_rows
        # Letter-marker rows first: the (A) row's label itself mentions
        # "labour cess", so text matching must not see it before the marker.
        if marker == "(A)":
            lab["a_total"] = amount; lrows["a_total"] = r + 1
        elif marker == "(B)":
            lab["b_total"] = amount; lrows["b_total"] = r + 1
        elif marker == "(C)":
            lab["c_total"] = amount; lrows["c_total"] = r + 1
        elif marker == "(D)":
            lab["d_centages"] = amount; lrows["d_centages"] = r + 1
        elif marker == "(E)":
            lab["e_precon"] = amount; lrows["e_precon"] = r + 1
        elif "labour cess" in low or "labor cess" in low:
            lab.setdefault("labour_cess", amount); lrows.setdefault("labour_cess", r + 1)
        elif "gst" in low and ("%" in label or "@" in label):
            # First GST row wins — later centage rows mention GST too
            # (e.g. "O&M @ 2.5% of (A) with GST") and must not overwrite it.
            lab.setdefault("gst", amount); lrows.setdefault("gst", r + 1)
        elif "utility shifting" in low and amount > 0:
            if amount > lab.get("utility", 0):
                lab["utility"] = amount; lrows["utility"] = r + 1
        elif low.strip().startswith("total civil cost") and "incl" not in low:
            lab.setdefault("total_civil_cost", amount)
            lrows.setdefault("total_civil_cost", r + 1)
        elif "total project cost (" in low:
            lab["total_project_cost"] = amount; lrows["total_project_cost"] = r + 1
            recap.final_label = text.strip()[:120]
    return recap if recap.subs else None


def parse_estimate(corpus: Corpus):
    """Returns (abstracts, recaps) parsed from the estimate workbook."""
    _name, wb = estimate_workbook(corpus)
    abstracts: List[AbstractSheet] = []
    recaps: Dict[str, RecapSheet] = {}
    if wb is None:
        return abstracts, recaps
    # Generic mode: the workbook was recognised by its BOQ item table
    # alone (no RECAP sheet, no 'cost estimate' name) — a foreign tender
    # BOQ. Only then are non-family sheets offered to the generic parser;
    # on DPR-family packages nothing changes.
    generic = not any(s.strip().upper().startswith("RECAP") for s in wb.sheets) \
        and "cost estimate" not in (_name or "").lower()
    for sheet_name, rows in wb.sheets.items():
        if sheet_name.strip().lower().startswith("abs"):
            parsed = parse_abstract(sheet_name, rows, wb.formula_sheets.get(sheet_name))
            if parsed:
                abstracts.append(parsed)
                continue
        if sheet_name.strip().upper().startswith("RECAP"):
            parsed = parse_recap(sheet_name, rows)
            if parsed:
                recaps[sheet_name] = parsed
                continue
        if generic:
            parsed = parse_boq_sheet(sheet_name, rows,
                                     wb.formula_sheets.get(sheet_name))
            if parsed:
                abstracts.append(parsed)
    return abstracts, recaps


def scan_error_cells(corpus: Corpus):
    """All spreadsheet error literals (#REF!, #VALUE!, ...) per (workbook, sheet)."""
    result = {}
    for wb_name, wb in corpus.workbooks.items():
        for sheet_name, rows in wb.sheets.items():
            hits = []
            for r, row in enumerate(rows):
                for c, cell in enumerate(row):
                    if is_error_value(cell):
                        hits.append((r + 1, c + 1, str(cell)))
            if hits:
                result[(wb_name, sheet_name)] = hits
    return result
