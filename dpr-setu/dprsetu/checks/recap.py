"""Check: RECAP <-> abstract reconciliation (Proposal Checks 3 & 4).

Layer 1 — for every RECAP sub-estimate line, find the abstract sheet(s)
declaring the same sub-estimate number and compare totals. Where two
abstracts declare the same number with different totals, the candidate whose
total is closest to the RECAP is used for the comparison and the other is
reported by the hygiene check as a duplicate declaration. Where the RECAP
amount instead equals the total of an abstract declaring a *different*
number under the same name, the finding is framed as what it is — a
sub-estimate **numbering collision** (the Breast Wall / Retaining Wall case
documented in the technical documentation §3), not as an amount shortfall.

Layer 2 — recompute the RECAP's own arithmetic from its *current* Amount
(Rs.) column: sum of sub-estimates vs Total Civil Cost; Labour Cess = 1% of
civil cost; (A) = civil + cess + utility; GST = 18% of (A); and the final
Total Project Cost tested against the formula printed in its own label —
if the amount equals the labelled sum *minus one component*, the label (or
the total) is wrong, and both computations are shown.

Layer 3 — verify every RECAP amount against the computation the sheet
itself declares, reading the *formula view* as well as the cached values:

* a cell that still carries a formula must carry the value that formula
  produces from the workbook's current values (a stale cache, or a formula
  edited without the amount following, is reported) — single-reference
  feeder cells are Layer 1's domain and are skipped here;
* a cell whose formula has been replaced by a hard-coded constant is
  tested against the computation its label declares: a rate line
  ("Contingencies @ 1% on (A)") against that rate applied to the labelled
  base, and a total whose label lists roman-numeral components
  ("Total Centages (ii+iii+iv+v)") against the sum of those components.

Precedents whose cached value is an error string are recomputed from
their own formulas (``formula_eval``), so a broken cache upstream does
not mask a wrong constant downstream.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import re

from ..common import (fmt_money, is_error_value, mismatch_note,
                      money_close_chain, money_close_exact,
                      money_mismatch_kind, to_number)
from ..model import CheckOutcome, Evidence, Finding
from .estimate_data import declared_sub_numbers, estimate_workbook, parse_estimate
from .formula_eval import evaluate_formula

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "recap-consistency"

_COMPONENT_KEYS = {"A": "a_total", "B": "b_total", "C": "c_total",
                   "D": "d_centages", "E": "e_precon"}


# ----------------------------------------------------------------------
# Layer 3: formula / label recompute of individual RECAP amounts.
# ----------------------------------------------------------------------

_SINGLE_REF_RE = re.compile(
    r"^=\+?(?:'[^']+'|[A-Za-z0-9_.]+)!\$?[A-Za-z]{1,3}\$?\d+$"
    r"|^=\+?\$?[A-Za-z]{1,3}\$?\d+$")
_RATE_LABEL_RE = re.compile(r"@\s*([\d.]+)\s*%\s*(?:on|of)\s*\(([A-E])\)", re.I)
_NUMERAL = r"(?:i{1,3}|iv|v|vi{0,3}|ix|x|xi{0,3})"
_SUM_LABEL_RE = re.compile(r"\((" + _NUMERAL + r"(?:\+" + _NUMERAL + r")*)\)")
_MARKER_LETTER_RE = re.compile(r"\(([A-E])\)")
_MARKER_NUMERAL_RE = re.compile(_NUMERAL)


def _col_letter(idx0: int) -> str:
    """0-based column index -> spreadsheet letters."""
    out, n = "", idx0 + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


class _RecapResolver:
    """``formula_eval`` resolver over a WorkbookDoc.

    Returns the cached value when it is usable; when the cache holds an
    error string (or nothing), the value the cell's own formula produces
    is computed recursively (cycle-guarded, memoised) — so a precedent
    whose cache is broken does not make every downstream amount
    unverifiable.
    """

    def __init__(self, wb):
        self.sheets = wb.sheets
        self.formulas = wb.formula_sheets or {}
        self.memo = {}
        self.busy = set()

    def resolve(self, sheet, coord):
        key = (sheet, coord)
        if key in self.memo:
            return self.memo[key]
        m = re.fullmatch(r"([A-Z]+)(\d+)", coord or "")
        if not m:
            return None
        col = 0
        for ch in m.group(1):
            col = col * 26 + (ord(ch) - 64)
        r, c = int(m.group(2)) - 1, col - 1
        rows = self.sheets.get(sheet) or []
        cached = rows[r][c] if 0 <= r < len(rows) and 0 <= c < len(rows[r]) else None
        if isinstance(cached, bool):
            return None
        if isinstance(cached, (int, float)):
            return float(cached)
        if isinstance(cached, str) and cached.strip() and not is_error_value(cached):
            return cached
        frows = self.formulas.get(sheet) or []
        f = frows[r][c] if 0 <= r < len(frows) and 0 <= c < len(frows[r]) else None
        if isinstance(f, str) and f.startswith("=") and key not in self.busy:
            self.busy.add(key)
            try:
                v = evaluate_formula(f, sheet, self.resolve)
            finally:
                self.busy.discard(key)
            if isinstance(v, (int, float)):
                self.memo[key] = float(v)
            return v
        return None


def _recompute_severity(stated: float, expected: float) -> str:
    diff = abs(stated - expected)
    return "Major" if diff > 10000 or (expected and diff > 0.01 * abs(expected)) \
        else "Minor"


def _layer3_recompute(wb_name, wb, recap_name, outcome: CheckOutcome) -> None:
    """Layer 3 (see module docstring): per-cell recompute of RECAP amounts."""
    if wb is None:
        return
    rows = wb.sheets.get(recap_name) or []
    frows = wb.formula_sheets.get(recap_name) or []
    amt_col = 2  # same Amount (Rs.) detection as parse_recap
    for row in rows[:6]:
        for idx, cell in enumerate(row):
            if isinstance(cell, str) and "amount" in cell.lower() \
                    and "rs" in cell.lower() and "cr" not in cell.lower():
                amt_col = idx
                break
    resolver = _RecapResolver(wb)
    letter_row, numeral_row = {}, {}
    for r, row in enumerate(rows):
        if not row or not isinstance(row[0], str):
            continue
        mk = row[0].strip()
        m = _MARKER_LETTER_RE.fullmatch(mk)
        if m:
            letter_row[m.group(1)] = r
        else:
            tok = mk.lower().rstrip(".")
            if _MARKER_NUMERAL_RE.fullmatch(tok):
                numeral_row[tok] = r

    def amount_at(r):
        return resolver.resolve(recap_name, f"{_col_letter(amt_col)}{r + 1}")

    for r, row in enumerate(rows):
        if amt_col >= len(row):
            continue
        stated = to_number(row[amt_col])
        if stated is None:
            continue
        label = str(row[1]) if len(row) > 1 and isinstance(row[1], str) else ""
        fcell = frows[r][amt_col] if r < len(frows) and amt_col < len(frows[r]) else None
        has_formula = isinstance(fcell, str) and fcell.startswith("=")
        loc = f"sheet '{recap_name}', row {r + 1}"
        if has_formula:
            if _SINGLE_REF_RE.match(fcell.strip()):
                continue  # feeder / identity cell: Layer 1's domain
            recomputed = evaluate_formula(fcell, recap_name, resolver.resolve)
            if not isinstance(recomputed, (int, float)):
                continue
            outcome.examined += 1
            if money_close_exact(stated, recomputed):
                continue
            outcome.findings.append(Finding(
                check=CHECK,
                title=(f"RECAP amount disagrees with the value its own formula "
                       f"produces — {recap_name} row {r + 1}"),
                description=(
                    f"{recap_name} row {r + 1} ('{label}') carries "
                    f"{fmt_money(stated)} in the Amount column, but its own "
                    f"formula ({fcell}) evaluates to {fmt_money(recomputed)} "
                    f"from the workbook's current values (difference "
                    f"{fmt_money(stated - recomputed)})."
                    + mismatch_note(recomputed, stated)),
                severity=_recompute_severity(stated, recomputed),
                evidence=[Evidence(document=wb_name, location=loc, detail=label,
                                   values={"stated": stated,
                                           "recomputed": recomputed,
                                           "formula": fcell})],
                suggested_action=("Recalculate the workbook and correct whichever "
                                  "of the formula or the carried amount is wrong, "
                                  "so the RECAP amount is the value its formula "
                                  "produces."),
                rule_reference="Estimate arithmetic (proposal Check 3).",
            ))
            continue
        # No formula: the amount is a hard-coded constant. Test it against
        # the computation its own label declares.
        low = label.lower()
        m = _RATE_LABEL_RE.search(label)
        if m and "p.a." not in low and "with gst" not in low and "for " not in low:
            base_r = letter_row.get(m.group(2).upper())
            base = amount_at(base_r) if base_r is not None else None
            if isinstance(base, (int, float)):
                expected = float(m.group(1)) / 100.0 * base
                outcome.examined += 1
                if not money_close_exact(stated, expected):
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=(f"RECAP amount disagrees with the rate declared in "
                               f"its own label — {recap_name} row {r + 1}"),
                        description=(
                            f"{recap_name} row {r + 1} ('{label}') is a hard-coded "
                            f"amount of {fmt_money(stated)} — the cell carries no "
                            f"formula. Its label declares {m.group(1)}% on "
                            f"({m.group(2).upper()}), and ({m.group(2).upper()}) is "
                            f"{fmt_money(base)}, so the line should be "
                            f"{fmt_money(expected)} (difference "
                            f"{fmt_money(stated - expected)})."
                            + mismatch_note(expected, stated)),
                        severity=_recompute_severity(stated, expected),
                        evidence=[Evidence(document=wb_name, location=loc, detail=label,
                                           values={"stated": stated,
                                                   "expected": expected,
                                                   "rate_percent": float(m.group(1)),
                                                   "base_marker": m.group(2).upper(),
                                                   "base_amount": base})],
                        suggested_action=("Restore the formula or correct the "
                                          "hard-coded amount so the line equals "
                                          "the rate its label declares, applied to "
                                          "the labelled base."),
                        rule_reference="Estimate arithmetic (proposal Check 3).",
                    ))
            continue
        m = _SUM_LABEL_RE.search(label)
        if m:
            parts = []
            ok = True
            for tok in m.group(1).split("+"):
                comp_r = numeral_row.get(tok)
                v = amount_at(comp_r) if comp_r is not None else None
                if not isinstance(v, (int, float)):
                    ok = False
                    break
                parts.append(v)
            if ok:
                expected = sum(parts)
                outcome.examined += 1
                if not money_close_exact(stated, expected):
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=(f"RECAP total disagrees with the sum of its "
                               f"labelled components — {recap_name} row {r + 1}"),
                        description=(
                            f"{recap_name} row {r + 1} ('{label}') is a hard-coded "
                            f"total of {fmt_money(stated)} — the cell carries no "
                            f"formula. Its label lists components "
                            f"({m.group(1)}), which sum to {fmt_money(expected)} "
                            f"(difference {fmt_money(stated - expected)})."
                            + mismatch_note(expected, stated)),
                        severity=_recompute_severity(stated, expected),
                        evidence=[Evidence(document=wb_name, location=loc, detail=label,
                                           values={"stated": stated,
                                                   "recomputed_sum": expected,
                                                   "components": m.group(1)})],
                        suggested_action=("Restore the SUM formula or correct the "
                                          "hard-coded total so it equals the sum "
                                          "of the components its label lists."),
                        rule_reference="Estimate arithmetic (proposal Check 3).",
                    ))


def _label_name(text: str) -> str:
    """Descriptive name of a sub-estimate label/title, number stripped:
    'Sub Estimate No. 12 : Breast wall' -> 'breast wall'."""
    name = re.sub(r"Sub\s*Estimate\s*No\.?\s*\d+\s*[A-Za-z]?\s*:?", "", text or "",
                  flags=re.I)
    return " ".join(name.split()).strip().lower()


def _cross_booked(abstracts, line, exclude_no):
    """The abstract whose total the RECAP line actually books, if it declares
    a different number: same descriptive name as the RECAP label and a total
    equal to the RECAP amount. None when no such abstract exists."""
    want = _label_name(line["label"])
    if not want:
        return None
    for ab in abstracts:
        if ab.sub_no == exclude_no or ab.stated_total is None:
            continue
        # Identity test ("equals, to the rupee"): Tier 1 exact band.
        if _label_name(ab.title) == want and money_close_exact(
                ab.stated_total, line["amount"]):
            return ab
    return None


def _collision_finding(wb_name, recap_name, line, no, booked, displaced,
                       abstracts) -> Finding:
    """The numbering-collision framing for a RECAP line whose amount belongs
    to a differently-numbered abstract (see module docstring / QA framing
    correction for the former F-007/F-010 findings)."""
    name = _label_name(line["label"]) or line["label"]
    others = [ab.sheet for ab in abstracts
              if ab.sub_no == booked.sub_no and ab.sheet != booked.sheet]
    shared = (f" No. {booked.sub_no} is itself declared by two abstracts "
              f"('{booked.sheet}' and '{others[0]}')." if others else "")
    description = (
        f"This is a sub-estimate numbering collision, not a missing amount. "
        f"RECAP ({recap_name}) carries {fmt_money(line['amount'])} for Sub "
        f"Estimate No. {no} ('{name}'), and that amount equals, to the rupee, "
        f"the total of abstract sheet '{booked.sheet}' ({booked.title}) — but "
        f"that sheet declares itself Sub Estimate No. {booked.sub_no}, not "
        f"{no}. The abstract that does declare No. {no}, '{displaced.sheet}' "
        f"({displaced.title}, total {fmt_money(displaced.stated_total)}), is "
        f"booked nowhere in the RECAP.{shared} Every rupee is present; the "
        f"numbers attached to the abstracts and the RECAP disagree, so the "
        f"'{displaced.title}' estimate cannot be traced into the project cost "
        "through the RECAP."
    )
    return Finding(
        check=CHECK,
        title=(f"Sub-estimate numbering collision — RECAP books '{name}' at "
               f"No. {no}, its abstract declares No. {booked.sub_no} — {recap_name}"),
        description=description,
        severity="Major",
        evidence=[
            Evidence(document=wb_name, location=f"sheet '{recap_name}', row {line['row']}",
                     detail=line["label"], values={"recap_amount": line["amount"]}),
            Evidence(document=wb_name, location=f"sheet '{booked.sheet}', row {booked.total_row}",
                     detail=booked.title,
                     values={"abstract_total": booked.stated_total,
                             "declared_sub_no": booked.sub_no}),
            Evidence(document=wb_name, location=f"sheet '{displaced.sheet}', row {displaced.total_row}",
                     detail=displaced.title,
                     values={"abstract_total": displaced.stated_total,
                             "declared_sub_no": displaced.sub_no}),
        ],
        suggested_action=(
            f"Resolve the numbering collision: renumber '{booked.sheet}' to "
            f"No. {no} (the number the RECAP books its total under) and give "
            f"'{displaced.sheet}' its own sub-estimate number with a RECAP "
            "line, so every abstract's declared number matches the RECAP."),
        rule_reference="BOQ-estimate consistency (proposal Check 4).",
    )


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    abstracts, recaps = parse_estimate(corpus)
    if not recaps:
        outcome.note = "No RECAP sheet could be parsed in the estimate workbook."
        return outcome
    outcome.exercised = True
    wb_name, wb = estimate_workbook(corpus)
    declared = declared_sub_numbers(corpus)
    by_no = {}
    for ab in abstracts:
        if ab.sub_no and ab.stated_total is not None:
            by_no.setdefault(ab.sub_no, []).append(ab)

    for recap_name, recap in recaps.items():
        subs, labelled, lrows = recap.subs, recap.labelled, recap.labelled_rows

        # ---- Layer 1: abstract totals vs RECAP lines
        for no, line in sorted(subs.items()):
            candidates = by_no.get(no, [])
            outcome.examined += 1
            if not candidates:
                base = "".join(ch for ch in no if ch.isdigit())
                if no not in declared and base not in declared:
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=f"RECAP Sub Estimate No. {no} has no supporting sheet in the workbook",
                        description=(
                            f"{recap_name} carries {fmt_money(line['amount'])} for Sub Estimate "
                            f"No. {no} ({line['label']}), but no sheet in the workbook declares "
                            "that sub-estimate number in its title, so the amount cannot be "
                            "traced to a supporting abstract or summary sheet."
                        ),
                        severity="Advisory",
                        evidence=[Evidence(document=wb_name,
                                           location=f"sheet '{recap_name}', row {line['row']}",
                                           detail=line["label"],
                                           values={"recap_amount": line["amount"]})],
                        suggested_action=f"Add or identify the supporting sheet for Sub Estimate No. {no}.",
                        rule_reference="BOQ-estimate consistency (proposal Check 4).",
                    ))
                continue
            best = min(candidates, key=lambda ab: abs(ab.stated_total - line["amount"]))
            # Tier 1 (exact-expectation): the RECAP line IS the abstract
            # total carried over; no relative term (tiered tolerance).
            if not money_close_exact(best.stated_total, line["amount"]):
                # Before reporting a plain mismatch, test the numbering-
                # collision explanation (verified root cause on the sample
                # package, technical documentation §3): the RECAP amount may
                # equal, to the rupee, the total of an abstract that declares
                # a *different* sub-estimate number but the same name as the
                # RECAP line's label. Then every rupee is present — the
                # numbers attached to the abstracts are what disagree.
                booked = _cross_booked(abstracts, line, exclude_no=no)
                if booked is not None:
                    outcome.findings.append(_collision_finding(
                        wb_name, recap_name, line, no, booked, best, abstracts))
                else:
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=f"RECAP amount differs from abstract total — Sub Estimate No. {no}",
                        description=(
                            f"RECAP ({recap_name}) carries {fmt_money(line['amount'])} for Sub "
                            f"Estimate No. {no}, but abstract sheet '{best.sheet}' "
                            f"({best.title}) states a total of {fmt_money(best.stated_total)} "
                            f"(difference {fmt_money(line['amount'] - best.stated_total)})."
                            + mismatch_note(best.stated_total, line["amount"])
                        ),
                        severity="Major",
                        evidence=[
                            Evidence(document=wb_name, location=f"sheet '{recap_name}', row {line['row']}",
                                     detail=line["label"], values={"recap_amount": line["amount"]}),
                            Evidence(document=wb_name, location=f"sheet '{best.sheet}', row {best.total_row}",
                                     detail=best.title, values={"abstract_total": best.stated_total,
                                                                "mismatch_kind": money_mismatch_kind(
                                                                    best.stated_total, line["amount"])}),
                        ],
                        suggested_action=(f"Reconcile Sub Estimate No. {no}: correct the RECAP or the "
                                          "abstract so both carry the same amount."),
                        rule_reference="BOQ-estimate consistency (proposal Check 4).",
                    ))

        # ---- Layer 2: RECAP internal arithmetic
        total_subs = sum(l["amount"] for l in subs.values())
        outcome.examined += 1
        civil = labelled.get("total_civil_cost")
        # Tier 1: civil cost IS the sum of the stated sub-estimate lines.
        # (Was rel_tol=1e-5 — ≈₹23,500 of slack at sample scale.)
        if civil is not None and not money_close_exact(total_subs, civil):
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Total Civil Cost does not equal the sum of sub-estimates — {recap_name}",
                description=(
                    f"{recap_name} states a Total Civil Cost of {fmt_money(civil)} but the "
                    f"{len(subs)} sub-estimate lines in the same sheet sum to "
                    f"{fmt_money(total_subs)} (difference {fmt_money(civil - total_subs)})."
                    + mismatch_note(total_subs, civil)
                ),
                severity="Major",
                evidence=[Evidence(document=wb_name,
                                   location=f"sheet '{recap_name}', row {lrows.get('total_civil_cost')}",
                                   detail="Total Civil Cost row",
                                   values={"stated": civil, "recomputed": total_subs})],
                suggested_action="Recompute the RECAP from the sub-estimate lines and correct the stale total.",
                rule_reference="Estimate arithmetic (proposal Check 3).",
            ))
        cess = labelled.get("labour_cess")
        if civil is not None and cess is not None:
            outcome.examined += 1
            # Tier 2 (rounding chain): 1% of a crore-scale base, stated
            # value rounded in the sheet — ₹100 absolute, no relative term.
            if not money_close_chain(cess, 0.01 * civil, abs_tol=100.0):
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"Labour Cess is not 1% of Total Civil Cost — {recap_name}",
                    description=f"Labour Cess is stated as {fmt_money(cess)}; 1% of the Total "
                                f"Civil Cost ({fmt_money(civil)}) is {fmt_money(0.01 * civil)}.",
                    severity="Minor",
                    evidence=[Evidence(document=wb_name, location=f"sheet '{recap_name}', row {lrows.get('labour_cess')}",
                                       detail="Labour Cess row",
                                       values={"stated_cess": cess, "expected_cess": round(0.01 * civil, 2)})],
                    suggested_action="Correct the Labour Cess line to 1% of the Total Civil Cost.",
                    rule_reference="Estimate arithmetic (proposal Check 3).",
                ))
        a_total = labelled.get("a_total")
        utility = labelled.get("utility")
        if a_total is not None and civil is not None and cess is not None:
            outcome.examined += 1
            expected_a = civil + cess + (utility or 0.0)
            # Tier 2 (rounding chain): sum of already-rounded components.
            if not money_close_chain(a_total, expected_a, abs_tol=100.0):
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"(A) total does not equal civil cost + cess + utility — {recap_name}",
                    description=f"(A) is stated as {fmt_money(a_total)}; civil + cess + utility "
                                f"recomputes to {fmt_money(expected_a)}.",
                    severity="Major",
                    evidence=[Evidence(document=wb_name, location=f"sheet '{recap_name}', row {lrows.get('a_total')}",
                                       detail="(A) total row",
                                       values={"stated": a_total, "recomputed": expected_a})],
                    suggested_action="Correct the (A) total or its components.",
                    rule_reference="Estimate arithmetic (proposal Check 3).",
                ))
        gst = labelled.get("gst")
        if gst is not None and a_total is not None:
            outcome.examined += 1
            # Tier 2 (rounding chain): 18% of a crore-scale base — ₹1,000
            # absolute, no relative term (the old default rel_tol silently
            # widened this allowance to ≈₹75,000).
            if not money_close_chain(gst, 0.18 * a_total, abs_tol=1000.0):
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"GST is not 18% of (A) — {recap_name}",
                    description=f"GST is stated as {fmt_money(gst)}; 18% of (A) "
                                f"({fmt_money(a_total)}) is {fmt_money(0.18 * a_total)}.",
                    severity="Minor",
                    evidence=[Evidence(document=wb_name, location=f"sheet '{recap_name}', row {lrows.get('gst')}",
                                       detail="GST row",
                                       values={"stated_gst": gst, "expected_gst": round(0.18 * a_total, 2)})],
                    suggested_action="Correct the GST line to 18% of (A).",
                    rule_reference="Estimate arithmetic (proposal Check 3).",
                ))
        # Final total vs the formula printed in its own label, e.g. "(B+C+D+E)".
        final = labelled.get("total_project_cost")
        if final is not None and recap.final_label:
            outcome.examined += 1
            paren = re.search(r"\(([^)]*)\)", recap.final_label)
            letters = [ch for ch in (paren.group(1) if paren else "") if ch in _COMPONENT_KEYS]
            components = {ch: labelled.get(_COMPONENT_KEYS[ch]) for ch in letters}
            if letters and all(v is not None for v in components.values()):
                labelled_sum = sum(components.values())
                # Tier 2 (rounding chain): sum of rounded components.
                if not money_close_chain(final, labelled_sum, abs_tol=100.0):
                    # Which single component, if dropped, reproduces the amount?
                    dropped = [ch for ch in letters
                               if money_close_chain(final, labelled_sum - components[ch], abs_tol=100.0)]
                    if dropped:
                        kept = "+".join(ch for ch in letters if ch != dropped[0])
                        outcome.findings.append(Finding(
                            check=CHECK,
                            title=(f"Total Project Cost equals {kept}, not the labelled "
                                   f"{'+'.join(letters)} — {recap_name}"),
                            description=(
                                f"The final row is labelled 'Total Project Cost "
                                f"({'+'.join(letters)})' = {fmt_money(labelled_sum)}, but the "
                                f"amount printed is {fmt_money(final)}, which equals "
                                f"{kept} = {fmt_money(labelled_sum - components[dropped[0]])}. "
                                f"Component ({dropped[0]}) is therefore either double-counted "
                                "in the label or missing from the total."
                            ),
                            severity="Major",
                            evidence=[Evidence(
                                document=wb_name,
                                location=f"sheet '{recap_name}', row {lrows.get('total_project_cost')}",
                                detail=recap.final_label,
                                values={"stated_final": final,
                                        "labelled_formula": "+".join(letters),
                                        "labelled_sum": labelled_sum,
                                        "equals": kept})],
                            suggested_action="Correct the label or the total so the final project cost is unambiguous.",
                            rule_reference="Estimate arithmetic (proposal Check 3).",
                        ))
        # ---- Layer 3: per-cell formula / label recompute
        _layer3_recompute(wb_name, wb, recap_name, outcome)
    return outcome
