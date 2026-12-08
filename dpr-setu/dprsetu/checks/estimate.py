"""Check: estimate arithmetic verification (Proposal Check 3 + Check 11).

For every abstract sheet in the cost-estimate workbook:
  * each line item with quantity, rate and amount stated is recomputed
    (quantity x rate) and compared with the stated amount;
  * the sum of line amounts is compared with the sheet's stated ``Total Rs.``;
  * the ``Say Rs.`` rounded figure is compared with the stated total.

Items whose amount cell holds a formula with no cached value in the file are
counted as *unverifiable* and never produce findings — DPR-Setu does not
assert an error it cannot see.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..common import (fmt_money, mismatch_note, money_close_exact,
                      money_mismatch_kind)
from ..model import CheckOutcome, Evidence, Finding
from .estimate_data import estimate_workbook, parse_estimate

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "estimate-arithmetic"
MAX_ITEM_FINDINGS_PER_SHEET = 10


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    abstracts, _recaps = parse_estimate(corpus)
    wb_name, _wb = estimate_workbook(corpus)
    if wb_name is None:
        outcome.note = "No cost-estimate workbook with abstract sheets found in the package."
        return outcome
    outcome.exercised = True
    for sheet in abstracts:
        checked = 0
        unverifiable = 0
        item_findings = 0
        sum_amounts = 0.0
        for item in sheet.items:
            if item.amount is not None:
                sum_amounts += item.amount
            if item.quantity is None or item.rate is None:
                continue
            if item.amount is None:
                if not item.amount_is_formula:
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=f"Amount not stated for a priced item — {sheet.sheet}",
                        description=(
                            f"Item Sr. {item.sr:g} in abstract sheet '{sheet.sheet}' states a "
                            f"quantity ({item.quantity:g}) and a rate ({fmt_money(item.rate)}) but "
                            "no amount, so the line cannot be verified and may be missing from the total."
                        ),
                        severity="Advisory",
                        evidence=[Evidence(
                            document=wb_name,
                            location=f"sheet '{sheet.sheet}', row {item.row}",
                            detail=item.description or "item description blank",
                            values={"quantity": item.quantity, "rate": item.rate, "amount": None},
                        )],
                        suggested_action="State the amount for this item or record explicitly that it is a zero / no-cost item.",
                        rule_reference="Estimate line must carry quantity x rate = amount (proposal Check 3).",
                    ))
                else:
                    unverifiable += 1
                continue
            checked += 1
            expected = item.quantity * item.rate
            # Tier 1 (exact-expectation): amount IS quantity x rate
            # recomputed; no relative term (tiered tolerance).
            if not money_close_exact(expected, item.amount, abs_tol=1.0):
                diff = item.amount - expected
                severity = "Major" if abs(diff) > 10000 or abs(diff) > 0.01 * max(1.0, abs(expected)) else "Minor"
                if item_findings < MAX_ITEM_FINDINGS_PER_SHEET:
                    outcome.findings.append(Finding(
                        check=CHECK,
                        title=f"Line amount does not equal quantity x rate — {sheet.sheet} item {item.sr:g}",
                        description=(
                            f"Abstract sheet '{sheet.sheet}', item Sr. {item.sr:g}: stated amount "
                            f"{fmt_money(item.amount)} but quantity {item.quantity:g} x rate "
                            f"{fmt_money(item.rate)} = {fmt_money(expected)} (difference {fmt_money(diff)})."
                            + mismatch_note(expected, item.amount)
                        ),
                        severity=severity,
                        evidence=[Evidence(
                            document=wb_name,
                            location=f"sheet '{sheet.sheet}', row {item.row}",
                            detail=item.description or "—",
                            values={"quantity": item.quantity, "rate": item.rate,
                                    "stated_amount": item.amount, "recomputed_amount": round(expected, 2)},
                        )],
                        suggested_action="Correct the amount (or the quantity / rate) for this line and re-issue the abstract.",
                        rule_reference="Estimate arithmetic: amount = quantity x rate (proposal Check 3).",
                    ))
                item_findings += 1
        outcome.examined += checked
        if unverifiable:
            outcome.note += (f"{sheet.sheet}: {unverifiable} item(s) carry formulas without cached "
                             "values and were counted as unverifiable, not as errors. ")
        if sheet.stated_total is not None:
            outcome.examined += 1
            # Tier 1 (exact-expectation): stated total IS the sum of the
            # line amounts recomputed; no relative term (tiered tolerance).
            if not money_close_exact(sum_amounts, sheet.stated_total):
                diff = sheet.stated_total - sum_amounts
                severity = "Major" if abs(diff) > 0.01 * max(1.0, abs(sheet.stated_total)) else "Minor"
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"Abstract total does not equal the sum of its line amounts — {sheet.sheet}",
                    description=(
                        f"Abstract sheet '{sheet.sheet}' states a total of {fmt_money(sheet.stated_total)} "
                        f"but its {len(sheet.items)} line amounts add up to {fmt_money(sum_amounts)} "
                        f"(difference {fmt_money(diff)})."
                        + mismatch_note(sum_amounts, sheet.stated_total)
                    ),
                    severity=severity,
                    evidence=[Evidence(
                        document=wb_name,
                        location=f"sheet '{sheet.sheet}', row {sheet.total_row} (Total Rs.)",
                        detail=f"Sub Estimate No. {sheet.sub_estimate_no}: {sheet.sub_estimate_title}",
                        values={"stated_total": sheet.stated_total,
                                "sum_of_line_amounts": round(sum_amounts, 2),
                                "mismatch_kind": money_mismatch_kind(
                                    sum_amounts, sheet.stated_total)},
                    )],
                    suggested_action="Reconcile the abstract: either a line amount is wrong or the total was carried from an earlier revision.",
                    rule_reference="Internal table consistency: summary total = sum of details (proposal Check 11).",
                ))
        if sheet.say_total is not None and sheet.stated_total is not None:
            if abs(sheet.say_total - sheet.stated_total) > 1.0:
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"'Say Rs.' figure differs from the abstract total — {sheet.sheet}",
                    description=(
                        f"Abstract sheet '{sheet.sheet}': 'Say Rs.' is {fmt_money(sheet.say_total)} "
                        f"while 'Total Rs.' is {fmt_money(sheet.stated_total)}."
                        + mismatch_note(sheet.stated_total, sheet.say_total)
                    ),
                    severity="Minor",
                    evidence=[Evidence(
                        document=wb_name,
                        location=f"sheet '{sheet.sheet}'",
                        detail=f"Sub Estimate No. {sheet.sub_estimate_no}: {sheet.sub_estimate_title}",
                        values={"total": sheet.stated_total, "say": sheet.say_total},
                    )],
                    suggested_action="Make the rounded 'Say' figure equal to the rounded total.",
                    rule_reference="Internal table consistency (proposal Check 11).",
                ))
    return outcome
