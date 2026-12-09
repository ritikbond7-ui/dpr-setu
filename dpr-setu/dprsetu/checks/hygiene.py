"""Check: workbook hygiene (Proposal Check 12 + error scan).

Three deterministic sweeps over every workbook in the package:

1. **Spreadsheet error values** (#REF!, #VALUE!, #DIV/0!, #N/A ...) — a cell
   showing an error literal means a broken formula shipped inside the DPR.
   Errors in cost-critical sheets (abstracts, RECAPs, the TCS sheet) are
   reported individually as Minor; errors elsewhere are grouped into one
   Advisory per workbook so the report stays readable.
2. **Duplicate sub-estimate declarations** — two abstract sheets declaring
   the same sub-estimate number with different totals (a stale variant is a
   classic double-counting risk).
3. **Duplicate item serial numbers** within one abstract, and **gaps in the
   RECAP's sub-estimate numbering**.
4. **Error-literal formulas in RECAP sheets** — a formula cell whose
   formula *is* an error literal (``=#REF!``) is a reference destroyed by
   an edit; the cached-value scan (sweep 1) sees only the downstream
   error values, not the destroyed cell itself.
5. **Stale sub-estimate declaration titles** — a title cell fed by a
   formula from another sheet's title (abstract titles commonly pull the
   measurement sheet's title) whose cached text declares a different
   sub-estimate number than the source sheet now carries: the two sheets
   were edited out of step.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import re
from collections import Counter, defaultdict

from ..common import fmt_money
from ..model import CheckOutcome, Evidence, Finding
from .estimate_data import (estimate_workbook, norm_sub, parse_estimate,
                            parse_recap, scan_error_cells, _SUB_RE)

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "workbook-hygiene"


def _recap_booking(recaps, group, declared_no):
    """If a RECAP books one of the duplicate group's totals under a
    *different* sub-estimate number (same descriptive name), return
    (member, recap_name, booked_no, line_label); else None."""
    from ..common import money_close_exact
    from .recap import _label_name
    for recap_name, recap in recaps.items():
        for line_no, line in recap.subs.items():
            if line_no == declared_no:
                continue
            for member in group:
                # Identity test (RECAP books this exact total): Tier 1.
                if money_close_exact(member.stated_total, line["amount"]) and \
                        _label_name(member.title) == _label_name(line["label"]):
                    return member, recap_name, line_no, line["label"]
    return None


def _is_cost_critical(sheet: str) -> bool:
    s = sheet.strip().lower()
    return s.startswith("abs") or s.startswith("recap") or "tcs" in s


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=True)
    abstracts, _recaps = parse_estimate(corpus)
    wb_name, wb = estimate_workbook(corpus)
    wb_name = wb_name or "(workbooks)"

    # 1) Error values ---------------------------------------------------------
    errors = scan_error_cells(corpus)
    other = defaultdict(list)  # workbook -> [(sheet, count)]
    for (book, sheet), hits in sorted(errors.items()):
        outcome.examined += len(hits)
        if _is_cost_critical(sheet):
            examples = "; ".join(f"R{r}C{c} {v}" for r, c, v in hits[:6])
            if len(hits) > 6:  # say so wherever a list is truncated (QA fix)
                examples += f" (first 6 of {len(hits)} shown)"
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Spreadsheet error values in cost sheet '{sheet}'",
                description=(
                    f"Sheet '{sheet}' of {book} contains {len(hits)} cell(s) holding spreadsheet "
                    f"error values (broken formulas): {examples}. Any total depending on these "
                    "cells is unreliable."
                ),
                severity="Minor",
                evidence=[Evidence(document=book, location=f"sheet '{sheet}'",
                                   detail=examples, values={"error_cells": len(hits)})],
                suggested_action="Repair the broken formulas and re-issue the workbook with all cells calculating.",
                rule_reference="Workbook integrity scan.",
            ))
        else:
            other[book].append((sheet, len(hits)))
    for book, sheets in other.items():
        total = sum(n for _, n in sheets)
        listing = ", ".join(f"{s} ({n})" for s, n in sheets)
        outcome.findings.append(Finding(
            check=CHECK,
            title=f"Spreadsheet error values in supporting sheets of {book}",
            description=(f"{total} error-value cell(s) across supporting sheets: {listing}. "
                         "These do not feed the cost totals directly but indicate broken formulas "
                         "in the submitted workbooks."),
            severity="Advisory",
            evidence=[Evidence(document=book, location="supporting sheets",
                               detail=listing, values={"error_cells": total})],
            suggested_action="Repair or clear the broken formulas before submission.",
            rule_reference="Workbook integrity scan.",
        ))

    # 2) Duplicate sub-estimate declarations ----------------------------------
    # Where one of the duplicates is in fact the sheet a RECAP books under a
    # *different* number, the verified root cause is a numbering collision
    # (technical documentation §3), and the finding says so instead of
    # calling the live sheet a stale variant (QA framing correction).
    recaps = _recaps
    by_no = defaultdict(list)
    for ab in abstracts:
        if ab.sub_no and ab.stated_total is not None:
            by_no[ab.sub_no].append(ab)
    for no, group in sorted(by_no.items()):
        if len(group) > 1:
            totals = {round(g.stated_total, 2) for g in group}
            if len(totals) > 1:
                outcome.examined += 1
                detail = "; ".join(f"{g.sheet} ({g.title}) = {fmt_money(g.stated_total)}"
                                   for g in group)
                booked = _recap_booking(recaps, group, no)
                if booked is not None:
                    member, recap_name, line_no, line_label = booked
                    displaced = next(
                        (ab for ab in abstracts
                         if ab.sub_no == line_no and ab is not member), None)
                    displaced_txt = (
                        f" Meanwhile the abstract that declares No. {line_no}, "
                        f"'{displaced.sheet}' ({displaced.title}, "
                        f"{fmt_money(displaced.stated_total)}), is booked nowhere "
                        "in the RECAP." if displaced is not None else "")
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=(f"Sub-estimate numbering collision — two abstract "
                               f"sheets declare Sub Estimate No. {no}"),
                        description=(
                            f"Sheets {', '.join(g.sheet for g in group)} both declare Sub "
                            f"Estimate No. {no} with different totals: {detail}. This is a "
                            f"numbering collision, not a stale sheet: '{member.sheet}' is a "
                            f"live abstract whose total ({fmt_money(member.stated_total)}) is "
                            f"exactly the amount {recap_name} books under Sub Estimate "
                            f"No. {line_no} ('{line_label}').{displaced_txt} No. {no} "
                            "therefore has two abstracts, while the No. "
                            f"{line_no} abstract cannot be traced into the RECAP under "
                            "its own number."
                        ),
                        severity="Major",
                        evidence=[Evidence(document=wb_name,
                                           location=f"sheet '{g.sheet}', row {g.total_row}",
                                           detail=g.title,
                                           values={"stated_total": g.stated_total})
                                  for g in group],
                        suggested_action=(
                            f"Resolve the numbering collision: renumber '{member.sheet}' "
                            f"to No. {line_no} (the number the RECAP books it under) and "
                            f"give the abstract that declares No. {line_no} its own "
                            "sub-estimate number with a RECAP line, so each number has "
                            "exactly one abstract."),
                        rule_reference="Duplicate / double-count detection (proposal Check 12).",
                    ))
                    continue
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"Two abstract sheets declare Sub Estimate No. {no} with different totals",
                    description=(
                        f"Sheets {', '.join(g.sheet for g in group)} all declare Sub Estimate "
                        f"No. {no} but state different totals: {detail}. Only one can feed the "
                        "RECAP; the other is a stale or parallel variant that creates a "
                        "double-counting risk and a numbering conflict."
                    ),
                    severity="Major",
                    evidence=[Evidence(document=wb_name, location=f"sheet '{g.sheet}', row {g.total_row}",
                                       detail=g.title,
                                       values={"stated_total": g.stated_total}) for g in group],
                    suggested_action=(f"Renumber or remove the stale variant for Sub Estimate No. {no} "
                                      "so each sub-estimate has exactly one abstract."),
                    rule_reference="Duplicate / double-count detection (proposal Check 12).",
                ))

    # 3a) Duplicate serial numbers inside an abstract --------------------------
    for ab in abstracts:
        srs = [i.sr for i in ab.items if i.sr is not None]
        dupes = [s for s, n in Counter(srs).items() if n > 1]
        outcome.examined += len(srs)
        if dupes:
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Duplicate item serial numbers in abstract '{ab.sheet}'",
                description=(f"Abstract '{ab.sheet}' ({ab.title}) reuses item serial "
                             f"number(s) {', '.join(str(int(d)) for d in sorted(dupes))}; item "
                             "references from other documents become ambiguous."),
                severity="Minor",
                evidence=[Evidence(document=wb_name, location=f"sheet '{ab.sheet}'",
                                   detail=ab.title,
                                   values={"duplicate_serials": [int(d) for d in sorted(dupes)]})],
                suggested_action="Renumber the items in this abstract uniquely.",
                rule_reference="Internal table consistency (notice area iv).",
            ))

    # 3b) RECAP numbering gaps ---------------------------------------------------
    if wb is not None:
        for name, rows in wb.sheets.items():
            if name.strip().upper().startswith("RECAP"):
                parsed = parse_recap(name, rows)
                if not parsed:
                    continue
                plain = sorted({int("".join(ch for ch in k if ch.isdigit()))
                                for k in parsed.subs if k and k[0].isdigit()})
                if plain:
                    missing = [n for n in range(min(plain), max(plain) + 1) if n not in plain]
                    outcome.examined += 1
                    if missing:
                        outcome.findings.append(Finding(
                            check=CHECK,
                            title=f"RECAP sub-estimate numbering skips No. {', '.join(map(str, missing))} — {name}",
                            description=(f"The RECAP sheet '{name}' lists sub-estimates "
                                         f"{min(plain)}–{max(plain)} but has no line for No. "
                                         f"{', '.join(map(str, missing))}. Either a sub-estimate "
                                         "was dropped or the numbering was not updated after a revision."),
                            severity="Advisory",
                            evidence=[Evidence(document=wb_name, location=f"sheet '{name}'",
                                               detail="sub-estimate lines",
                                               values={"missing_numbers": missing})],
                            suggested_action="Confirm whether the missing sub-estimate number is intentional and document it.",
                            rule_reference="Mandatory document completeness (proposal Check 1).",
                        ))
    # 4) Error-literal formulas in RECAP sheets --------------------------------
    _ERROR_LITERALS = {"#REF!", "#N/A", "#VALUE!", "#DIV/0!", "#NAME?",
                       "#NUM!", "#NULL!"}
    for book, wbk in corpus.workbooks.items():
        for sheet, frows in (wbk.formula_sheets or {}).items():
            if not sheet.strip().lower().startswith("recap"):
                continue
            hits = []
            for ri, row in enumerate(frows):
                for ci, cell in enumerate(row):
                    outcome.examined += 1
                    if isinstance(cell, str) and cell.startswith("="):
                        body = cell[1:].strip().lstrip("+").strip()
                        if body in _ERROR_LITERALS or "#REF!" in cell:
                            hits.append((ri + 1, ci + 1, cell))
            if hits:
                listing = "; ".join(f"R{r}C{c} (formula '{f}')" for r, c, f in hits[:6])
                if len(hits) > 6:
                    listing += f" (first 6 of {len(hits)} shown)"
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"Broken formula (error literal) in RECAP sheet '{sheet}'",
                    description=(
                        f"Sheet '{sheet}' of {book} contains {len(hits)} formula "
                        f"cell(s) whose formula itself is an error literal: "
                        f"{listing}. The reference the formula pointed to was "
                        "destroyed by an edit, so the cell can never calculate; "
                        "the cached-value error scan sees only the downstream "
                        "cells this breakage poisons."
                    ),
                    severity="Minor",
                    evidence=[Evidence(document=book, location=f"sheet '{sheet}'",
                                       detail=listing,
                                       values={"error_formula_cells": len(hits),
                                               "cells": [f"R{r}C{c}" for r, c, _f in hits]})],
                    suggested_action=("Restore the destroyed reference in the "
                                      "RECAP formula and recalculate the workbook."),
                    rule_reference="Workbook integrity scan.",
                ))

    # 5) Stale sub-estimate declaration titles ---------------------------------
    _SINGLE_REF_RE = re.compile(
        r"^=\+?(?:'([^']+)'|([A-Za-z0-9_ .]+))!\$?([A-Z]{1,3})\$?(\d+)$")

    def _col_idx(letters: str) -> int:
        n = 0
        for ch in letters:
            n = n * 26 + (ord(ch) - 64)
        return n - 1

    if wb is not None:
        for sheet, rows in wb.sheets.items():
            frows = (wb.formula_sheets or {}).get(sheet) or []
            for ri, row in enumerate(rows[:8]):
                if ri >= len(frows):
                    break
                for ci, cell in enumerate(row):
                    if not (isinstance(cell, str) and _SUB_RE.search(cell)):
                        continue
                    f = frows[ri][ci] if ci < len(frows[ri]) else None
                    m = _SINGLE_REF_RE.match(f.strip()) if isinstance(f, str) else None
                    if not m:
                        continue
                    src_sheet = m.group(1) or m.group(2)
                    src_rows = wb.sheets.get(src_sheet) or []
                    srow, scol = int(m.group(4)) - 1, _col_idx(m.group(3))
                    src_text = src_rows[srow][scol] if 0 <= srow < len(src_rows) \
                        and 0 <= scol < len(src_rows[srow]) else None
                    if not isinstance(src_text, str):
                        continue
                    sm = _SUB_RE.search(src_text)
                    if not sm:
                        continue
                    here_no = norm_sub(_SUB_RE.search(cell).group(1))
                    src_no = norm_sub(sm.group(1))
                    outcome.examined += 1
                    if here_no == src_no:
                        continue
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=(f"Sub-estimate declaration is stale — '{sheet}' "
                               f"title disagrees with '{src_sheet}'"),
                        description=(
                            f"The title of sheet '{sheet}' reads '{cell.strip()}' "
                            f"(Sub Estimate No. {here_no}), but the title cell is a "
                            f"formula pulling the title from '{src_sheet}' "
                            f"({m.group(3)}{m.group(4)}), which now reads "
                            f"'{src_text.strip()}' (Sub Estimate No. {src_no}). "
                            "The source sheet was renumbered without the workbook "
                            "being recalculated, so the two sheets declare "
                            "different sub-estimate numbers for the same work."
                        ),
                        severity="Minor",
                        evidence=[Evidence(
                            document=wb_name, location=f"sheet '{sheet}', row {ri + 1}",
                            detail=cell.strip(),
                            values={"declared_here": here_no,
                                    "declared_at_source": src_no,
                                    "source": f"{src_sheet}!{m.group(3)}{m.group(4)}",
                                    "source_title": src_text.strip()})],
                        suggested_action=(
                            "Recalculate the workbook so the pulled title matches "
                            "its source sheet, or correct the renumbering so both "
                            "sheets declare the same sub-estimate number."),
                        rule_reference="Duplicate / double-count detection (proposal Check 12).",
                    ))
    return outcome
