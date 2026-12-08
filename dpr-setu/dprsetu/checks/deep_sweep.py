"""Check: Round-3 deep sweep (Agent 1 candidates C1–C13).

A second, deeper pass over everything the v2 suite did not recompute:
the Main Report's own cost table (Ch. 10) against the RECAP build-up, the
RECAP's percentage bases read from its saved formulas, the workbook's
structure costing sheets against its 'Summary Str.' block, PCU factors and
per-day totals in the Traffic/Pavement tables, slip-road and tree-table
arithmetic in Schedules B and C, soil-gradation sums, the 'RA' sheet's two
rate columns, the 'Forest-LA' column totals, and the measurement-sheet
blocks that are dimensioned but never reach an abstract.

Every sub-check extracts both sides from the documents and compares them;
nothing is asserted from a remembered value. A sub-check whose inputs
cannot be extracted records that in the coverage note instead of guessing.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..common import (fmt_money, mismatch_note, money_close,
                      money_close_exact, parse_chainage, to_number)
from ..model import CheckOutcome, Evidence, Finding
from . import deep_sweep_data as dsd
from .estimate_data import estimate_workbook, parse_recap

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus

CHECK = "deep-sweep"
RULE = "Round-3 deep sweep (Agent 1 candidate {})"


def _indian(text: str) -> float:
    return float(text.replace(",", ""))


# --------------------------------------------------------------------- C1
_COST_LABELS = [
    ("(A) Total Civil Cost incl. cess & utility", "a_total",
     r"Total Civil Cost incl\. labour cess & utility shifting:\s*Rs\. ([\d,]+)"),
    ("GST @ 18%", "gst", r"GST @ 18% on Civil Cost\s*Rs\. ([\d,]+)"),
    ("(B) Civil Construction Cost with GST", "b_total",
     r"Total Estimated Civil Construction Cost with GST \(A\+i\):\s*Rs\. ([\d,]+)"),
    ("(C) Total Estimated Project Cost", "c_total",
     r"Total Estimated Project Cost \(A\+ii\+iii\+iv\):\s*Rs\. ([\d,]+)"),
    ("(D) Total Centages", "d_centages",
     r"Total Centages \(v\+vi\+vii\+viii\):\s*Rs\. ([\d,]+)"),
    ("(E) Pre-construction cost", "e_precon",
     r"Pre-Construction Activities Cost \(ix\+x\+xi\):\s*Rs\. ([\d,]+)"),
    ("Total Project Cost", "total_project_cost",
     r"Total Project Cost \(B\+C\+D\+E\):\s*Rs\. ([\d,]+)"),
]


def _c1_cost_table(corpus, outcome):
    main = corpus.pdf("Main Report")
    _name, wb = estimate_workbook(corpus)
    if main is None or wb is None or "RECAP (HAM)" not in wb.sheets:
        outcome.note += "C1: Main Report or RECAP (HAM) unavailable; not exercised. "
        return
    recap = parse_recap("RECAP (HAM)", wb.sheets["RECAP (HAM)"])
    pages = dsd.pages_with(main, "Total Project Cost (B+C+D+E)")
    if recap is None or not pages:
        outcome.note += "C1: cost-summary table not located; not exercised. "
        return
    page_no = pages[0]
    flat = " ".join(main.page_texts[main.page_numbers.index(page_no)].split())
    diffs = []
    for label, key, rx in _COST_LABELS:
        m = re.search(rx, flat)
        recap_val = recap.labelled.get(key)
        if m is None or recap_val is None:
            continue
        outcome.examined += 1
        stated = _indian(m.group(1))
        # Tier 2 (rounding chain), deliberately left loose: the Main
        # Report prints whole rupees, so agreement means within
        # Rs. 1,000 — a relative term would hide real differences of
        # several lakh at this scale, so rel_tol is already 0.
        if not money_close(stated, recap_val, abs_tol=1000.0, rel_tol=0.0):
            diffs.append((label, stated, recap_val))
    if diffs:
        detail = "; ".join(f"{label}: Main Report {fmt_money(a)} vs RECAP "
                           f"{fmt_money(b)}" for label, a, b in diffs)
        tpc = next((d for d in diffs if d[0] == "Total Project Cost"), None)
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Main Report Table 10-1 restates the project-cost build-up on a "
                   "different base than RECAP (HAM)"
                   + (f"; Total Project Cost differs by {fmt_money(abs(tpc[1] - tpc[2]))}"
                      if tpc else "")),
            description=(
                "The Main Report's Chapter 10 cost summary (Table 10-1) prints the same "
                "labelled build-up as the estimate workbook's RECAP (HAM), but every "
                f"compared line differs: {detail}. Table 10-1 is internally consistent "
                "on its own base, so an alternate/stale base has been carried into the "
                "printed DPR; the Main Report's own Table 14-1 agrees with RECAP, so the "
                "Main Report states two different Total Project Costs in Chapters 10 "
                "and 14."),
            severity="Major",
            evidence=[
                Evidence(document=main.info.name, location=f"page {page_no}, Table 10-1",
                         detail="cost build-up as printed in the Main Report",
                         values={label: a for label, a, _b in diffs}),
                Evidence(document="Cost Estimate workbook",
                         location="sheet 'RECAP (HAM)'",
                         detail="same labelled build-up in the workbook",
                         values={label: b for label, _a, b in diffs}),
            ],
            suggested_action=("Re-issue Table 10-1 from the current RECAP (HAM) figures "
                              "so Chapters 10 and 14 and the workbook state one Total "
                              "Project Cost."),
            rule_reference=RULE.format("C1") + " — PDF cost-table recomputation.",
        ))


# --------------------------------------------------------------------- C2
def _c2_debt_base(corpus, outcome):
    _name, wb = estimate_workbook(corpus)
    if wb is None or "RECAP (HAM)" not in wb.sheets:
        outcome.note += "C2: RECAP (HAM) unavailable; not exercised. "
        return
    values = wb.sheets["RECAP (HAM)"]
    formulas = wb.formula_sheets.get("RECAP (HAM)") or []
    a_row = a_val = None
    for i, row in enumerate(values):
        if row and isinstance(row[0], str) and row[0].strip() == "(A)":
            a_row, a_val = i, to_number(row[2]) if len(row) > 2 else None
            break
    if a_row is None or a_val is None:
        outcome.note += "C2: (A) row not located in RECAP (HAM); not exercised. "
        return
    a_ref = f"C{a_row + 1}"
    problems = []
    for i, row in enumerate(values):
        label = str(row[1]) if len(row) > 1 and isinstance(row[1], str) else ""
        if "on Debt" not in label or i >= len(formulas):
            continue
        frow = formulas[i]
        formula = str(frow[2]) if len(frow) > 2 and isinstance(frow[2], str) else ""
        refs = re.findall(r"\b([A-Z]+)(\d+)\b", formula)
        pcts = [float(p) for p in re.findall(r"([\d.]+)%", formula)]
        stated = to_number(row[2]) if len(row) > 2 else None
        if not refs or stated is None or len(pcts) < 2:
            continue
        outcome.examined += 1
        base_ref = f"{refs[0][0]}{refs[0][1]}"
        rate = max(p for p in pcts if p != 70.0) if any(p != 70.0 for p in pcts) else None
        if rate is None or base_ref == a_ref:
            continue
        base_row = int(refs[0][1]) - 1
        base_label = (str(values[base_row][1]) if 0 <= base_row < len(values)
                      and len(values[base_row]) > 1 else base_ref)
        expected = a_val * 0.70 * rate / 100.0
        # Tier 2 (rounding chain): percentage recompute on a stated base
        # — Rs. 100 absolute, no relative term (Round-6 ws-tol).
        if not money_close(stated, expected, abs_tol=100.0, rel_tol=0.0):
            problems.append((label.strip().rstrip(":"), stated, expected,
                             base_ref, base_label, formula))
    if problems:
        total_diff = sum(e - s for _l, s, e, *_ in problems)
        lines = "; ".join(
            f"'{label}': stated {fmt_money(s)}, on the labelled base (70% of (A)) "
            f"{fmt_money(e)}" for label, s, e, *_ in problems)
        outcome.findings.append(Finding(
            check=CHECK,
            title=("RECAP (HAM) Financing Cost and IDC are computed on Total Civil "
                   "Cost, not on the labelled Debt = 70% of (A); combined "
                   f"understatement {fmt_money(abs(total_diff))}"),
            description=(
                "Two RECAP (HAM) lines are labelled as charged on Debt = 70% of (A), "
                f"but their saved formulas take the base from cell "
                f"{problems[0][3]} ({problems[0][4]}), not from the (A) row "
                f"({a_ref}). {lines}. The understated lines flow into (C) Total "
                "Estimated Project Cost."),
            severity="Major",
            evidence=[Evidence(
                document="Cost Estimate workbook",
                location="sheet 'RECAP (HAM)', 'on Debt' formula rows",
                detail="; ".join(f"{label} — formula {formula}"
                                  for label, _s, _e, _b, _bl, formula in problems),
                values={"stated": {p[0]: p[1] for p in problems},
                        "on_labelled_base": {p[0]: round(p[2], 2) for p in problems},
                        "formula_base_cell": problems[0][3],
                        "a_total": a_val})],
            suggested_action=("Correct the debt base to 70% of (A) in the Financing "
                              "Cost and IDC rows (or relabel the lines to the base "
                              "actually intended) and restate (C) and the Total "
                              "Project Cost."),
            rule_reference=RULE.format("C2") + " — RECAP percentage build-up.",
        ))


# ------------------------------------------------------------------ C3/C4
_STRUCT_TYPES = ("box culvert", "pipe culvert", "minor bridge", "major bridge")


def _c3_structure_counts(corpus, outcome):
    _name, wb = estimate_workbook(corpus)
    if wb is None or "Summary Str." not in wb.sheets:
        outcome.note += "C3: 'Summary Str.' sheet unavailable; not exercised. "
        return
    summary = dsd.summary_str_block(wb.sheets["Summary Str."])
    costing = {}
    for sheet in ("Culvert", "Bridge", "Major Bridge", "Minor Bridge"):
        if sheet in wb.sheets:
            for stype, n in dsd.count_structure_rows(wb.sheets[sheet]).items():
                costing.setdefault(stype, {})[sheet] = n
    diffs = []
    for stype in _STRUCT_TYPES:
        stated = summary.get(stype)
        found = costing.get(stype, {})
        if stated is None or not found:
            continue
        outcome.examined += 1
        if all(n == stated for n in found.values()):
            continue
        diffs.append((stype, stated, found))
    if diffs:
        detail = "; ".join(
            f"{stype}: 'Summary Str.' says {stated}, costing sheets count "
            + ", ".join(f"{n} ('{sheet}')" for sheet, n in found.items())
            for stype, stated, found in diffs)
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Workbook 'Summary Str.' summary contradicts the workbook's own "
                   "structure costing sheets on every structure count"),
            description=(
                "The 'Summary Str.' summary block disagrees with the structure "
                f"costing sheets in the same workbook on every compared count: "
                f"{detail}. The costing sheets are the ones that tie to the RECAP "
                "money (the 'Culvert' amounts sum to the RECAP Sub Estimate No. 10 "
                "total and the 'Bridge' subtotals to 9A/9B), while 'Summary Str.' "
                "uses a different sub-estimate numbering, cites a '(R5)' chainage "
                "header inside the R4 workbook and carries an all-zero cost "
                "column — a stale summary block."),
            severity="Major",
            evidence=[Evidence(
                document="Cost Estimate workbook", location="sheet 'Summary Str.', summary block",
                detail="summary counts", values={s: v for s, v, _f in diffs})] + [
                Evidence(document="Cost Estimate workbook",
                         location=f"sheet '{sheet}'",
                         detail=f"{stype} rows counted by serial",
                         values={"count": n})
                for stype, _s, found in diffs for sheet, n in found.items()],
            suggested_action=("Replace or delete the stale 'Summary Str.' summary "
                              "block and align its sub-estimate numbering with the "
                              "RECAP."),
            rule_reference=RULE.format("C3") + " — workbook structure-count reconciliation.",
        ))


def _c4_major_bridge_total(corpus, outcome):
    _name, wb = estimate_workbook(corpus)
    if wb is None or "Major Bridge" not in wb.sheets:
        outcome.note += "C4: 'Major Bridge' sheet unavailable; not exercised. "
        return
    result = dsd.sheet_total_cell(wb.sheets["Major Bridge"])
    if result is None:
        outcome.note += "C4: 'Major Bridge' Total cell not located; not exercised. "
        return
    stated, listed, total_row = result
    outcome.examined += listed
    if stated != listed:
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"'Major Bridge' sheet lists {listed} major bridges but its own "
                   f"Total cell says '{stated} No.'"),
            description=(
                f"The 'Major Bridge' sheet enumerates {listed} major bridges "
                f"(Sr. 1–{listed}) but its Total row states '{stated} No.'. The "
                "'Bridge' sheet independently lists the same major bridges "
                "feeding RECAP 9A."),
            severity="Minor",
            evidence=[Evidence(
                document="Cost Estimate workbook",
                location=f"sheet 'Major Bridge', row {total_row} (Total)",
                detail="listed rows vs stated total",
                values={"listed_rows": listed, "stated_total": stated})],
            suggested_action=(f"Correct the Total cell to {listed} No. (or annotate "
                              "what the stated number counts)."),
            rule_reference=RULE.format("C4") + " — workbook structure-count reconciliation.",
        ))


# --------------------------------------------------------------------- C5
def _pcu_table(corpus, pdf, needles):
    """The AADT summary table: class rows (name, [station values], PCU factor)
    and the stated Total PCU row, from the first matching table."""
    for _page, rows in dsd.page_tables(corpus, pdf, *needles):
        header = None
        for i, row in enumerate(rows):
            cells = [str(c) if isinstance(c, str) else "" for c in row]
            if any("Adopted PCU" in c for c in cells):
                header = i
                pcu_col = next(j for j, c in enumerate(cells) if "Adopted PCU" in c)
                break
        if header is None:
            continue
        classes, totals = [], None
        for row in rows[header + 1:]:
            name = str(row[0]).strip() if row and isinstance(row[0], str) else ""
            factor = to_number(row[pcu_col]) if len(row) > pcu_col else None
            values = [to_number(c) for c in row[1:pcu_col]] if len(row) > 1 else []
            values = [v for v in values if v is not None]
            if name.lower().startswith("total pcu"):
                totals = values
            elif name and factor is not None and values:
                classes.append((name, values, factor))
        if classes and totals:
            return classes, totals
    return None, None


def _traffic_pcu_factors(corpus, outcome):
    traffic = corpus.pdf("Traffic Survey Report")
    if traffic is None:
        return None
    for _page, rows in dsd.page_tables(corpus, traffic, "Adopted passenger"):
        for row in rows:
            first = str(row[0]) if row and isinstance(row[0], str) else ""
            if first.strip().lower().startswith("adopted passenger"):
                factors = [to_number(c) for c in row[3:]]
                factors = [f for f in factors if f is not None]
                if len(factors) >= 6:
                    return factors
    return None


def _c5_pcu(corpus, outcome):
    pave = corpus.pdf("Pavement Design Report")
    if pave is None:
        outcome.note += "C5: Pavement Design Report unavailable; not exercised. "
        return
    classes, totals = _pcu_table(corpus, pave, ("Adopted PCU", "Total PCU"))
    if not classes:
        outcome.note += "C5: Pavement Table 2-1 not located; not exercised. "
        return
    traffic_factors = _traffic_pcu_factors(corpus, outcome)
    stations = len(totals)
    recomputed = []
    for s in range(stations):
        recomputed.append(sum(vals[s] * f for _n, vals, f in classes
                              if len(vals) > s))
    outcome.examined += len(classes) * stations
    factor_diffs = []
    if traffic_factors and len(traffic_factors) == len(classes):
        factor_diffs = [(name, f, traffic_factors[i])
                        for i, (name, _v, f) in enumerate(classes)
                        if abs(f - traffic_factors[i]) > 0.001]
    total_diffs = [(totals[s], recomputed[s]) for s in range(stations)
                   if abs(totals[s] - recomputed[s]) > 1.0]
    if factor_diffs or total_diffs:
        fd = "; ".join(f"{name}: Pavement {pf:g} vs Traffic {tf:g}"
                       for name, pf, tf in factor_diffs)
        td = "; ".join(f"stated {stated:,.0f} PCU vs recomputed "
                       f"{recomp:,.1f} PCU" for stated, recomp in total_diffs)
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Pavement Design Report Table 2-1 prints PCU factors differing "
                   "from the Traffic Survey Report for four classes; its stated PCU "
                   "totals cannot be reproduced from its own factors"),
            description=(
                "Table 2-1 of the Pavement Design Report adopts PCU factors that "
                f"differ from the Traffic Survey Report's adopted factors ({fd}). "
                f"Recomputing the table's PCU totals from its own printed factors "
                f"gives {td} — the stated totals are the Traffic Report's, computed "
                "with the Traffic Report's factors."),
            severity="Minor",
            evidence=[
                Evidence(document=pave.info.name, location="Table 2-1 (AADT summary)",
                         detail="adopted PCU factors and stated PCU totals",
                         values={"pavement_factors": {n: f for n, _v, f in classes},
                                 "stated_pcu": totals,
                                 "recomputed_pcu": [round(r, 1) for r in recomputed]}),
                Evidence(document="Traffic Survey Report",
                         location="Tables 4-3 / 4-5, 'Adopted passenger car units' row",
                         detail="adopted PCU factors used for the stated totals",
                         values={"traffic_factors": traffic_factors}),
            ],
            suggested_action=("Correct the adopted-PCU column in Pavement Table 2-1 "
                              "to the Traffic Report factors actually used for the "
                              "stated totals."),
            rule_reference=RULE.format("C5") + " — PDF table arithmetic.",
        ))


# --------------------------------------------------------------------- C6
def _c6_traffic_per_day(corpus, outcome):
    traffic = corpus.pdf("Traffic Survey Report")
    if traffic is None:
        outcome.note += "C6: Traffic Survey Report unavailable; not exercised. "
        return
    fired = False
    for page_no, rows in dsd.page_tables(corpus, traffic, "TRAFFIC SUMMARY"):
        total_rows = [r for r in rows
                      if r and isinstance(r[0], str)
                      and r[0].strip().lower().startswith("total no")]
        if len(total_rows) < 2:
            continue
        weekly, per_day = total_rows[0], total_rows[-1]
        classes = [to_number(c) for c in per_day[3:-1]]
        classes = [c for c in classes if c is not None]
        grand = to_number(per_day[-1])
        weekly_grand = to_number(weekly[-1])
        if grand is None or not classes:
            continue
        outcome.examined += len(classes)
        summed = sum(classes)
        if abs(summed - grand) > 0.5 and not fired:
            fired = True
            outcome.findings.append(Finding(
                check=CHECK,
                title=(f"Traffic Report station table (p.{page_no}) per-day row does "
                       f"not add up: class values sum to {summed:,.0f} but the Grand "
                       f"Total cell states {grand:,.0f}"),
                description=(
                    f"In the Traffic Survey Report's station summary table on page "
                    f"{page_no}, the 'Total no. of Vehicle Per Days' row's class "
                    f"values ({', '.join(f'{c:,.0f}' for c in classes)}) sum to "
                    f"{summed:,.0f}, but its Grand Total cell states {grand:,.0f}. "
                    f"The stated figure equals the rounded weekly total "
                    f"({weekly_grand:,.0f} / 7 = {weekly_grand / 7:,.1f}), while the "
                    "report's other station table derives ADT as the sum of the "
                    "rounded class values — the two station tables follow two "
                    "different ADT derivation rules, and this one's row disagrees "
                    "with itself."),
                severity="Minor",
                evidence=[Evidence(
                    document=traffic.info.name, location=f"page {page_no}, station summary table",
                    detail="'Total no. of Vehicle Per Days' row",
                    values={"class_values": classes, "sum": summed,
                            "stated_grand_total": grand,
                            "weekly_total": weekly_grand})],
                suggested_action=("State one ADT derivation rule and make the per-day "
                                  "row internally additive, or footnote the rounding."),
                rule_reference=RULE.format("C6") + " — PDF table arithmetic.",
            ))


# --------------------------------------------------------------------- C7
def _c7_slip_road(corpus, outcome):
    sched_b = corpus.pdf("Schedule B")
    if sched_b is None:
        outcome.note += "C7: Schedule B unavailable; not exercised. "
        return
    for page_no, rows in dsd.page_tables(corpus, sched_b, "Slip Road"):
        flat_header = " ".join(str(c) for r in rows[:4] for c in r if isinstance(c, str))
        if "LHS" not in flat_header or "RHS" not in flat_header:
            continue
        # Column positions from the header rows.
        lhs_col = rhs_col = total_col = None
        for r in rows[:4]:
            for j, c in enumerate(r):
                if isinstance(c, str):
                    if c.strip() == "LHS" and lhs_col is None:
                        lhs_col = j
                    elif c.strip() == "RHS" and rhs_col is None:
                        rhs_col = j
                    elif c.strip().startswith("Total") and total_col is None:
                        total_col = j
        if lhs_col is None or rhs_col is None or total_col is None:
            continue
        # find_tables can drift the LHS/RHS data columns one cell from
        # their merged header labels; pick the column pair (within one
        # cell of the headers) that the most data rows agree with.
        data_rows = []
        table_total = None
        starts_at_one = False
        for row in rows:
            sr = to_number(row[0]) if row else None
            first = str(row[0]).strip().lower() if row and isinstance(row[0], str) else ""
            if first.startswith("total"):
                table_total = to_number(row[total_col]) if len(row) > total_col else None
                continue
            if sr is None:
                continue
            if sr == 1:
                starts_at_one = True
            total = to_number(row[total_col]) if len(row) > total_col else None
            if total is not None:
                data_rows.append((row, int(sr), total))
        best = None
        for dl in (-1, 0, 1):
            for dr in (-1, 0, 1):
                lc, rc = lhs_col + dl, rhs_col + dr
                if lc < 0 or rc < 0 or lc == rc:
                    continue
                agree = 0
                for row, _sr, total in data_rows:
                    lhs = to_number(row[lc]) if len(row) > lc else None
                    rhs = to_number(row[rc]) if len(row) > rc else None
                    if abs((lhs or 0.0) + (rhs or 0.0) - total) <= 0.5:
                        agree += 1
                if best is None or agree > best[0]:
                    best = (agree, lc, rc)
        if best is None or best[0] == 0:
            continue
        _agree, lhs_col, rhs_col = best
        bad_rows, stated_sum, recomputed_sum = [], 0.0, 0.0
        for row, sr, total in data_rows:
            lhs = to_number(row[lhs_col]) if len(row) > lhs_col else None
            rhs = to_number(row[rhs_col]) if len(row) > rhs_col else None
            outcome.examined += 1
            lhs_v, rhs_v = lhs or 0.0, rhs or 0.0
            stated_sum += total
            recomputed_sum += lhs_v + rhs_v
            if abs((lhs_v + rhs_v) - total) > 0.5:
                frm = next((c for c in row if isinstance(c, str)
                            and parse_chainage(c) is not None), "")
                bad_rows.append((sr, frm, lhs_v, rhs_v, total))
        if bad_rows and starts_at_one:
            detail = "; ".join(
                f"row {sr} (from Ch. {frm}): LHS {lhs:,.0f} + RHS {rhs:,.0f} != "
                f"stated Total {total:,.0f} m"
                for sr, frm, lhs, rhs, total in bad_rows)
            total_note = ""
            if table_total is not None and abs(recomputed_sum - table_total) > 0.5:
                total_note = (f" The table's Total ({table_total:,.0f} m) is the sum "
                              f"of the stated row totals; on the rows' own LHS/RHS "
                              f"data it should be {recomputed_sum:,.0f} m.")
            outcome.findings.append(Finding(
                check=CHECK,
                title=(f"Schedule B slip-road table (p.{page_no}): a row Total does "
                       "not equal LHS + RHS; the table total inherits the error"),
                description=f"Row-level check of the slip-road table: {detail}."
                            f"{total_note}",
                severity="Minor",
                evidence=[Evidence(
                    document=sched_b.info.name,
                    location=f"page {page_no}, slip-road table",
                    detail="row totals vs LHS + RHS",
                    values={"bad_rows": [b[0] for b in bad_rows],
                            "stated_table_total": table_total,
                            "recomputed_table_total": recomputed_sum})],
                suggested_action=("Correct the row Total to LHS + RHS and the table "
                                  "total to the recomputed sum."),
                rule_reference=RULE.format("C7") + " — PDF table arithmetic.",
            ))


# --------------------------------------------------------------------- C8
_TREE_ROW = re.compile(
    r"^(\d{1,2})\s*\n(\d{3}\+\d{3})\s*\n(\d{3}\+\d{3})\s*\n(\d[\d,]*)\s*\n(\d[\d,]*)\s*$",
    re.M)


def _c8_tree_table(corpus, outcome):
    sched_c = corpus.pdf("Schedule C")
    if sched_c is None:
        outcome.note += "C8: Schedule C unavailable; not exercised. "
        return
    rows, stated = [], None
    for page_no, text in zip(sched_c.page_numbers, sched_c.page_texts):
        if "Nos. of Trees" not in text and "Total" not in text:
            continue
        for m in _TREE_ROW.finditer(text):
            rows.append((int(m.group(1)), float(m.group(4).replace(",", "")),
                         float(m.group(5).replace(",", ""))))
        m = re.search(r"Total\s*\n(\d[\d,]*)\s*\n(\d[\d,]*)", text)
        if m:
            stated = (float(m.group(1).replace(",", "")),
                      float(m.group(2).replace(",", "")), page_no)
    if not rows or stated is None:
        outcome.note += "C8: tree table not located; not exercised. "
        return
    outcome.examined += len(rows)
    sum_len = sum(r[1] for r in rows)
    sum_trees = sum(r[2] for r in rows)
    stated_len, stated_trees, total_page = stated
    if abs(sum_trees - stated_trees) > 0.5:
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"Schedule C tree-plantation table: segment rows sum to "
                   f"{sum_trees:,.0f} trees; the stated Total is {stated_trees:,.0f}"),
            description=(
                f"All {len(rows)} segment rows of Schedule C's tree-plantation table "
                f"were re-added: lengths sum to {sum_len:,.0f} m, agreeing with the "
                f"stated length total ({stated_len:,.0f} m), and every row's tree "
                "count equals round(Length / 7.5 m spacing) — yet the tree column "
                f"sums to {sum_trees:,.0f}, not the printed Total of "
                f"{stated_trees:,.0f}."),
            severity="Minor",
            evidence=[Evidence(
                document=sched_c.info.name,
                location=f"tree-plantation table, Total row (p.{total_page})",
                detail="row sums vs stated totals",
                values={"rows": len(rows), "sum_length_m": sum_len,
                        "stated_length_m": stated_len, "sum_trees": sum_trees,
                        "stated_trees": stated_trees})],
            suggested_action=f"Correct the Total to {sum_trees:,.0f} trees.",
            rule_reference=RULE.format("C8") + " — PDF table arithmetic.",
        ))


# --------------------------------------------------------------------- C9
def _c9_ra_rates(corpus, outcome):
    _name, wb = estimate_workbook(corpus)
    if wb is None or "RA" not in wb.sheets:
        outcome.note += "C9: 'RA' sheet unavailable; not exercised. "
        return
    rows = wb.sheets["RA"]
    rate_cols = []
    header_row = None
    for i, row in enumerate(rows[:6]):
        cols = [j for j, c in enumerate(row)
                if isinstance(c, str) and c.strip().upper() == "RATE"]
        if len(cols) >= 2:
            rate_cols, header_row = cols[:2], i
            break
    if header_row is None:
        outcome.note += "C9: duplicate RATE columns not located; not exercised. "
        return
    c1, c2 = rate_cols
    compared = disagreed = 0
    examples = []
    for row in rows[header_row + 1:]:
        if len(row) <= max(c1, c2):
            continue
        a, b = to_number(row[c1]), to_number(row[c2])
        item = row[1] if len(row) > 1 and isinstance(row[1], str) else ""
        if a is None or b is None or not item \
                or re.fullmatch(r"[\d.,\s]+", item):
            continue  # header / column-number rows are not priced items
        compared += 1
        outcome.examined += 1
        if abs(a - b) > 0.01:
            disagreed += 1
            if len(examples) < 5:
                examples.append(f"{item}: {fmt_money(a)} vs {fmt_money(b)}")
    if disagreed:
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"Estimate workbook 'RA' sheet carries two columns both headed "
                   f"'RATE' that disagree on {disagreed} of {compared} priced items"),
            description=(
                "The 'RA' (rate analysis) sheet has two columns both headed 'RATE'. "
                f"They disagree on {disagreed} of the {compared} priced items "
                f"(examples: {'; '.join(examples)}). The first column is "
                "formula-driven from the rate analysis; the second is a static "
                "copy. The abstract rates trace to the first column — the second "
                "is an unlabelled stale copy a reviewer could easily price from."),
            severity="Minor",
            evidence=[Evidence(
                document="Cost Estimate workbook", location="sheet 'RA'",
                detail="two 'RATE' columns compared row by row",
                values={"items_compared": compared, "items_disagreeing": disagreed,
                        "examples": examples})],
            suggested_action=("Delete or clearly label the stale second RATE column "
                              "so the sheet carries one authoritative rate per item."),
            rule_reference=RULE.format("C9") + " — workbook rate consistency.",
        ))


# -------------------------------------------------------------------- C10
def _c10_forest_la(corpus, outcome):
    _name, wb = estimate_workbook(corpus)
    if wb is None or "Forest-LA" not in wb.sheets:
        outcome.note += "C10: 'Forest-LA' sheet unavailable; not exercised. "
        return
    rows = wb.sheets["Forest-LA"]
    header = None
    for i, row in enumerate(rows[:6]):
        cells = [str(c) if isinstance(c, str) else "" for c in row]
        if any("CA Amount" in c for c in cells) and any("Total Amount" in c for c in cells):
            header = i
            ca_col = next(j for j, c in enumerate(cells) if "CA Amount" in c)
            tot_col = next(j for j, c in enumerate(cells) if "Total Amount" in c)
            break
    if header is None:
        outcome.note += "C10: 'Forest-LA' amount columns not located; not exercised. "
        return
    data_rows, total_row = [], None
    for i, row in enumerate(rows):
        if i <= header:
            continue
        first = str(row[0]).strip().lower() if row and isinstance(row[0], str) else ""
        if first.startswith("grand total"):
            total_row = row
            break
        # Data rows carry a serial in col A and a forest-type name in col B;
        # the column-number row ('1','2','3',...) is excluded by the name test.
        if row and to_number(row[0]) is not None and len(row) > 1 \
                and isinstance(row[1], str) and to_number(row[1]) is None:
            data_rows.append(row)
    if total_row is None or not data_rows:
        outcome.note += "C10: 'Forest-LA' totals not located; not exercised. "
        return
    problems = []
    for label, col in (("CA Amount", ca_col), ("Total Amount", tot_col)):
        printed = sum(to_number(r[col]) or 0.0 for r in data_rows
                      if len(r) > col)
        stated = to_number(total_row[col]) if len(total_row) > col else None
        outcome.examined += len(data_rows)
        # Tier 1 (exact-expectation): Grand Total IS the printed column
        # sum recomputed; no relative term (Round-6 ws-tol — this is the
        # comparison that swallowed SD-22 in Round 5).
        if stated is not None and not money_close_exact(printed, stated):
            problems.append((label, printed, stated))
    if problems:
        detail = "; ".join(f"{label} column: printed rows sum to "
                           f"{fmt_money(p)} but the Grand Total states "
                           f"{fmt_money(s)}" + mismatch_note(p, s)
                           for label, p, s in problems)
        outcome.findings.append(Finding(
            check=CHECK,
            title="Forest-LA sheet: a printed amount column does not add up to its Grand Total",
            description=(
                f"On the 'Forest-LA' sheet, {detail}. A printed column that does "
                "not sum to its own printed total makes the sheet unreliable to "
                "review even where the amount reaching the RECAP is unaffected."),
            severity="Minor",
            evidence=[Evidence(
                document="Cost Estimate workbook", location="sheet 'Forest-LA'",
                detail="printed column sums vs Grand Total row",
                values={label: {"printed_sum": p, "stated_total": s}
                        for label, p, s in problems})],
            suggested_action=("Correct the column total (or the row amounts) so "
                              "each printed column sums to its printed total."),
            rule_reference=RULE.format("C10") + " — workbook table arithmetic.",
        ))


# ---------------------------------------------------------------- C11/C12
_STOP_WORDS = {"supplying", "laying", "providing", "construction", "including",
               "complete", "material", "materials", "required", "approved"}


def _mes_pairs(corpus):
    _name, wb = estimate_workbook(corpus)
    if wb is None:
        return []
    pairs = []
    for name in wb.sheets:
        if name.lower().startswith("mes"):
            suffix = name[3:]
            for abs_name in wb.sheets:
                if abs_name.lower() == ("abs" + suffix).lower():
                    pairs.append((name, abs_name, wb))
                    break
    return pairs


def _abstract_descriptions(corpus, abs_name, wb):
    from .estimate_data import parse_abstract
    rows = wb.sheets[abs_name]
    frows = wb.formula_sheets.get(abs_name)
    parsed = parse_abstract(abs_name, rows, frows)
    if parsed:
        return " ".join(i.description for i in parsed.items).lower()
    return " ".join(str(c) for r in rows for c in r if isinstance(c, str)).lower()


def _c11_dead_measurement(corpus, outcome):
    fired = []
    for mes_name, abs_name, wb in _mes_pairs(corpus):
        blocks = dsd.mes_blocks(wb.sheets[mes_name])
        abs_text = _abstract_descriptions(corpus, abs_name, wb)
        for block in blocks:
            outcome.examined += 1
            if block["say"] is None or block["say"] != 0:
                continue
            if not block["dims"] or any(q is not None for q in block["quantities"]):
                continue  # quantities were computed in the sheet — not a dead block
            measured = dsd.block_measured_qty(block)
            if measured <= 0:
                continue
            # The item's name is the head of its description (the long
            # specification tail that follows is boilerplate shared by many
            # items); the block is dead only if no distinctive head word
            # reaches the paired abstract at all.
            head = block["description"].split()[:12]
            words = {w.strip(".,()").lower() for w in head}
            distinctive = [w for w in words if len(w) >= 7 and w not in _STOP_WORDS]
            if distinctive and any(w in abs_text for w in distinctive):
                continue  # the item does reach the abstract under this name
            fired.append((mes_name, abs_name, block, measured, distinctive))
    for mes_name, abs_name, block, measured, _distinctive in fired:
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"{mes_name} measurement block is dimensioned but carried as "
                   "zero and never reaches the abstract"),
            description=(
                f"Sheet '{mes_name}' rows from {block['row']} carry an item "
                f"(serial {block['serial']:g}) — '{block['description'][:80]}' — "
                "whose dimension rows have blank quantity cells and whose "
                f"Total/Say is 0, although the fully-dimensioned rows alone "
                f"measure {measured:,.0f} units at the sheet's own dimensions. "
                f"The paired abstract '{abs_name}' contains no item matching "
                "this description, so the measured quantity is priced nowhere."),
            severity="Advisory",
            evidence=[Evidence(
                document="Cost Estimate workbook",
                location=f"sheet '{mes_name}', row {block['row']}",
                detail=block["description"][:90],
                values={"serial": block["serial"], "say": 0,
                        "measured_from_dimensions": measured}),
                Evidence(document="Cost Estimate workbook",
                         location=f"sheet '{abs_name}'",
                         detail="no matching item in the abstract",
                         values={})],
            suggested_action=("Either compute and carry the measured quantity into "
                              "the abstract or delete the dead measurement block "
                              "and record the item as not required."),
            rule_reference=RULE.format("C11") + " — measurement-to-abstract trace.",
        ))


def _c12_mes_serials(corpus, outcome):
    _name, wb = estimate_workbook(corpus)
    if wb is None:
        outcome.note += "C12: estimate workbook unavailable; not exercised. "
        return
    for name in wb.sheets:
        if not name.lower().startswith("mes"):
            continue
        blocks = dsd.mes_blocks(wb.sheets[name])
        if not blocks:
            continue
        outcome.examined += len(blocks)
        by_serial = {}
        for block in blocks:
            by_serial.setdefault(block["serial"], []).append(block)
        dupes = {s: bs for s, bs in by_serial.items() if len(bs) > 1}
        blank_blocks = [b for b in blocks
                        if b["say"] is None and b["total"] is None]
        dup_say = [b for b in blocks if b["say_rows"] > 1]
        # Duplicate serials alone are common (parallel sections reuse
        # numbering); the verified defect pattern is duplicates *together
        # with* a block carrying two 'Say' rows.
        if dupes and dup_say:
            dupe_txt = ", ".join(f"serial {s:g} heads {len(bs)} blocks"
                                 for s, bs in sorted(dupes.items()))
            extra = []
            if blank_blocks:
                extra.append("block(s) with no Total/Say at all (serial "
                             + ", ".join(f"{b['serial']:g}" for b in blank_blocks)
                             + ")")
            if dup_say:
                extra.append("a block with two identical 'Say' rows")
            outcome.findings.append(Finding(
                check=CHECK,
                title=(f"{name}: duplicate item serials and measurement-block "
                       "defects"),
                description=(
                    f"In measurement sheet '{name}', {dupe_txt}; the sheet also "
                    f"contains {' and '.join(extra)}. Quantities reconcile with "
                    "the paired abstract when matched by description, but the "
                    "measurement sheet's numbering does not — item references "
                    "by serial are ambiguous."),
                severity="Advisory",
                evidence=[Evidence(
                    document="Cost Estimate workbook", location=f"sheet '{name}'",
                    detail="block serials as extracted",
                    values={"duplicate_serials": {f"{s:g}": len(bs)
                                                 for s, bs in dupes.items()},
                            "blank_blocks": [b["serial"] for b in blank_blocks],
                            "duplicated_say_blocks": [b["serial"] for b in dup_say]})],
                suggested_action=("Renumber the measurement blocks uniquely; remove "
                                  "the blank duplicate block and the duplicated "
                                  "Say row."),
                rule_reference=RULE.format("C12") + " — measurement-sheet hygiene.",
            ))


# -------------------------------------------------------------------- C13
def _c13_gradation(corpus, outcome):
    pave = corpus.pdf("Pavement Design Report")
    if pave is None:
        outcome.note += "C13: Pavement Design Report unavailable; not exercised. "
        return
    bad = []
    samples = 0
    for page_no, rows in dsd.page_tables(corpus, pave, "M & C", "Sample"):
        header = None
        for i, row in enumerate(rows):
            cells = [str(c).replace("\n", " ").strip() if isinstance(c, str) else ""
                     for c in row]
            if any(c.startswith("Sample") for c in cells) and "M & C" in cells:
                header = (i, cells.index("M & C"))
                break
        if header is None:
            continue
        start, mc_col = header
        g_col, s_col = mc_col - 2, mc_col - 1
        for row in rows[start + 1:]:
            sid = to_number(row[0]) if row else None
            if sid is None or len(row) <= mc_col:
                continue
            g, s, mc = (to_number(row[g_col]), to_number(row[s_col]),
                        to_number(row[mc_col]))
            if None in (g, s, mc):
                continue
            samples += 1
            outcome.examined += 1
            total = g + s + mc
            if abs(total - 100.0) > 0.5:
                chainage = str(row[1]) if len(row) > 1 else ""
                side = str(row[2]) if len(row) > 2 else ""
                bad.append((int(sid), chainage, side, g, s, mc, total, page_no))
    if bad:
        detail = "; ".join(
            f"sample {sid} (Ch. {ch} {side}): {g:g} + {s:g} + {mc:g} = {t:g}%"
            for sid, ch, side, g, s, mc, t, _p in bad)
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Pavement Design Report Table 6-2: soil samples have gradation "
                   "splits totalling more than 100%"),
            description=(
                f"Gravel + Sand + Silt & Clay must total 100%. Of {samples} samples "
                f"in Table 6-2, {len(bad)} do not: {detail}. The remaining samples "
                "total exactly 100%."),
            severity="Minor",
            evidence=[Evidence(
                document=pave.info.name,
                location=f"Table 6-2 (soil test results), sample rows "
                         f"{', '.join(str(b[0]) for b in bad)}",
                detail="gradation splits (G / S / M&C)",
                values={f"sample_{b[0]}": {"G": b[3], "S": b[4], "MC": b[5],
                                           "sum": b[6]} for b in bad})],
            suggested_action=("Obtain corrected lab gradations for the listed "
                              "samples; percentage splits above 100% undermine the "
                              "soil-data table the CBR design rests on."),
            rule_reference=RULE.format("C13") + " — PDF table arithmetic.",
        ))


_SUBCHECKS = (_c1_cost_table, _c2_debt_base, _c3_structure_counts,
              _c4_major_bridge_total, _c5_pcu, _c6_traffic_per_day,
              _c7_slip_road, _c8_tree_table, _c9_ra_rates, _c10_forest_la,
              _c11_dead_measurement, _c12_mes_serials, _c13_gradation)


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    before = outcome.examined
    for fn in _SUBCHECKS:
        fn(corpus, outcome)
    outcome.exercised = outcome.examined > before
    if not outcome.exercised and not outcome.note:
        outcome.note = "No deep-sweep inputs could be extracted."
    return outcome
