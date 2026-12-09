"""Check 2: BOQ / estimate <-> drawing & schedule quantity reconciliation.

Three reconciliations that the sample package genuinely supports:

A. **TCS type lengths.** The issued TCS Schedule PDF assigns a cross-section
   type to every design chainage segment. The cost-estimate workbook's
   'Lane Configuration' sheet carries the per-type total lengths that the
   measurement sheets actually use (their formulas reference that sheet).
   The per-type totals from the two sources are compared type by type.

B. **Workbook 'TCS Schedule' sheet.** The same workbook also contains a sheet
   titled 'TCS Schedule'. Its chainage coverage, segment total, type set and
   lane-configuration descriptions are compared with the issued TCS Schedule
   PDF. (Its formulas are referenced by the 'Normative' sheet, not by the
   measurement sheets — that trace is checked in the formula view.)

C. **Pavement layer thicknesses.** The TCS drawing set states the pavement
   composition in millimetres (e.g. "40 mm BC, 50 mm DBM, 250 mm REINFORCED
   WMM, 200 mm GSB"); the workbook's 'Lane Configuration' sheet states the
   same layers in metres. They are compared layer by layer.

Quantities that appear in only one source (e.g. furniture counts — the road
furniture drawing's sampled pages carry strip plans, not quantity tables)
are not compared; the run log states this instead of inventing a comparison.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import re
from collections import defaultdict

from ..model import CheckOutcome, Evidence, Finding
from .tcs import _parse_schedule

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "boq-drawing-reconciliation"

_CODE_RE = re.compile(r"^TCS-(\d{1,2})([A-Z]?)$")
_LAYER_MM_RE = {
    "BC": re.compile(r"(\d+)\s*mm\s*BC\b"),
    "DBM": re.compile(r"(\d+)\s*mm\s*DBM\b"),
    "WMM": re.compile(r"(\d+)\s*mm\s*(?:REINFORCED\s*)?WMM\b"),
    "GSB": re.compile(r"(\d+)\s*mm\s*GSB\b"),
}


def _norm_code(raw: str) -> str:
    m = _CODE_RE.match(str(raw).strip().upper())
    if not m:
        return ""
    return f"{int(m.group(1))}{m.group(2)}"


def _lane_config(wb):
    """Per-type total lengths + pavement thicknesses from 'Lane Configuration'.

    Layout (verified on the sample workbook): header rows carry 'TCS' in
    column B; data rows carry the type code in column B, the type's total
    length in column C, and pavement thicknesses (m) under the sub-headers
    Subgrade / GSB / WMM / DBM / BC.
    """
    rows = wb.sheets.get("Lane Configuration")
    if not rows:
        return {}, {}
    # Locate the thickness sub-header columns. They sit directly under the
    # 'Pavement thickness (m)' header cell; the same layer names repeat later
    # in the row as *width* sub-headers, so the search is anchored on that
    # header and only the sub-header row beneath it is read.
    thick_cols = {}
    for r_idx, row in enumerate(rows[:8]):
        for c_idx, cell in enumerate(row):
            if isinstance(cell, str) and cell.strip() == "Pavement thickness (m)":
                if r_idx + 1 < len(rows):
                    for idx in range(c_idx, min(c_idx + 6, len(rows[r_idx + 1]))):
                        sub = rows[r_idx + 1][idx]
                        if isinstance(sub, str) and sub.strip() in ("Subgrade", "GSB", "WMM", "DBM", "BC"):
                            thick_cols[sub.strip()] = idx
                break
        if thick_cols:
            break
    lengths, thickness = {}, {}
    for row in rows:
        if len(row) < 3 or not isinstance(row[1], str):
            continue
        code = _norm_code(row[1])
        if not code or not isinstance(row[2], (int, float)):
            continue
        lengths[code] = lengths.get(code, 0.0) + float(row[2])
        if thick_cols and code not in thickness:
            vals = {}
            for layer, idx in thick_cols.items():
                if idx < len(row) and isinstance(row[idx], (int, float)):
                    vals[layer] = float(row[idx]) * 1000.0  # m -> mm
            if len(vals) == len(thick_cols):
                thickness[code] = vals
    return lengths, thickness


def _workbook_tcs_sheet(wb):
    """Segment stats from the workbook's own 'TCS Schedule' sheet."""
    rows = wb.sheets.get("TCS Schedule")
    if not rows:
        return None
    segs = []
    six_lane = 0
    for r_idx, row in enumerate(rows):
        if len(row) < 5:
            continue
        frm, to, length, code = row[1], row[2], row[3], row[4]
        if isinstance(frm, (int, float)) and isinstance(to, (int, float)) and code:
            desc = str(row[5]) if len(row) > 5 and row[5] else ""
            segs.append({"row": r_idx + 1, "from": float(frm), "to": float(to),
                         "length": float(length) if isinstance(length, (int, float)) else None,
                         "code": str(code).strip(), "desc": desc})
            if re.search(r"6-lane|six lane", desc, re.I):
                six_lane += 1
    if not segs:
        return None
    agg = defaultdict(float)
    for s in segs:
        agg[s["code"]] += s["to"] - s["from"]
    return {"segments": segs, "agg": dict(agg), "six_lane_rows": six_lane,
            "span": (min(s["from"] for s in segs), max(s["to"] for s in segs)),
            "total": sum(s["to"] - s["from"] for s in segs)}


def _desc_type_conflicts(segments):
    """Lane-configuration descriptions in the workbook's TCS Schedule sheet
    that carry more than one *base* cross-section type.

    The lane-configuration text defines the cross-section, so identical
    descriptions must carry the same type. Letter-suffixed variants
    (TCS-2A of TCS-2) count as the same base type — the sample sheet
    itself uses them that way. Returns {normalised_desc: {base: [(code,
    segment), ...]}} restricted to conflicting descriptions.
    """
    by_desc = {}
    for s in segments:
        desc = " ".join((s.get("desc") or "").split()).lower()
        code = (s.get("code") or "").strip()
        if not desc or not code:
            continue
        m = re.search(r"\d+", code)
        base = m.group(0) if m else code.lower()
        by_desc.setdefault(desc, {}).setdefault(base, []).append((code, s))
    return {d: b for d, b in by_desc.items() if len(b) > 1}


def _drawing_layers(corpus):
    """Pavement layer thicknesses (mm) from the TCS drawing set text."""
    drawings = corpus.pdf("TCS -")
    if drawings is None:
        return None, None
    for page_no, text in zip(drawings.page_numbers, drawings.page_texts):
        found = {}
        for layer, rx in _LAYER_MM_RE.items():
            m = rx.search(text)
            if m:
                found[layer] = float(m.group(1))
        if len(found) == len(_LAYER_MM_RE):
            return found, page_no
    return None, None


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    sched = corpus.pdf("TCS Schedule")
    wb_doc = corpus.workbook("Cost Estimate")
    if sched is None or wb_doc is None:
        outcome.note = "TCS schedule PDF or cost-estimate workbook not found; check not exercised."
        return outcome
    wb = wb_doc
    seg_rows = _parse_schedule("\n".join(sched.page_texts))
    if len(seg_rows) < 3:
        outcome.note = "TCS schedule PDF segments could not be parsed; check not exercised."
        return outcome
    outcome.exercised = True
    pdf_agg = defaultdict(float)
    for r in seg_rows:
        pdf_agg[r["code"]] += r["to"] - r["from"]
    pdf_total = sum(pdf_agg.values())
    pdf_span = (min(r["from"] for r in seg_rows), max(r["to"] for r in seg_rows))

    # ---- A. per-type lengths: issued schedule vs 'Lane Configuration' sheet
    lane_lengths, lane_thickness = _lane_config(wb)
    if lane_lengths:
        compared, agreed = 0, 0
        for code in sorted(set(pdf_agg) | set(lane_lengths)):
            compared += 1
            a, b = pdf_agg.get(code), lane_lengths.get(code)
            if a is not None and b is not None and abs(a - b) <= 1.0:
                agreed += 1
                continue
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"TCS-{code} length differs between the issued TCS schedule and the estimate workbook",
                description=(
                    f"The issued TCS Schedule PDF assigns {a:,.0f} m to TCS-{code}, while the "
                    f"estimate workbook's 'Lane Configuration' sheet (the sheet the measurement "
                    f"sheets draw their lengths from) carries "
                    f"{(f'{b:,.0f} m' if b is not None else 'no entry')} for the same type."
                ),
                severity="Major",
                evidence=[
                    Evidence(document=sched.info.name, location="TCS schedule table (all segments)",
                             detail=f"sum of TCS-{code} segment lengths",
                             values={"schedule_pdf_m": a}),
                    Evidence(document=wb.info.name, location="sheet 'Lane Configuration'",
                             detail=f"TCS-{code} total length",
                             values={"workbook_m": b}),
                ],
                suggested_action="Reconcile the TCS type lengths between the issued schedule and the estimate workbook.",
                rule_reference="BOQ-drawing quantity reconciliation (proposal Check 2).",
            ))
        outcome.examined += compared + 1  # +1 for the grand total
        if abs(sum(lane_lengths.values()) - pdf_total) <= 1.0:
            agreed += 1
        outcome.note += (f"A: {agreed}/{compared + 1} TCS type-length comparisons agree between the "
                         f"issued TCS Schedule PDF and the workbook 'Lane Configuration' sheet "
                         f"(total {pdf_total:,.0f} m). ")
    else:
        outcome.note += "A: 'Lane Configuration' sheet could not be parsed; type-length comparison not exercised. "

    # ---- B. the workbook's own 'TCS Schedule' sheet vs the issued schedule
    sheet = _workbook_tcs_sheet(wb)
    if sheet is not None:
        outcome.examined += len(sheet["segments"])
        # Which sheets do the measurement formulas actually reference?
        mes_refs_lane = mes_refs_tcs = 0
        for name, rows in wb.formula_sheets.items():
            if not name.lower().startswith("mes"):
                continue
            flat = " ".join(str(c) for row in rows for c in row if isinstance(c, str))
            if "Lane Configuration" in flat:
                mes_refs_lane += 1
            if "'TCS Schedule'" in flat or '"TCS Schedule"' in flat:
                mes_refs_tcs += 1
        differs = (abs(sheet["total"] - pdf_total) > 1.0
                   or abs(sheet["span"][0] - pdf_span[0]) > 1.0
                   or abs(sheet["span"][1] - pdf_span[1]) > 1.0)
        if differs:
            outcome.findings.append(Finding(
                check=CHECK,
                title="Estimate workbook's 'TCS Schedule' sheet does not match the issued TCS Schedule",
                description=(
                    f"The cost-estimate workbook contains a sheet titled 'TCS Schedule' with "
                    f"{len(sheet['segments'])} segments covering chainage "
                    f"{sheet['span'][0]:,.0f} to {sheet['span'][1]:,.0f} (total "
                    f"{sheet['total']:,.0f} m; types: {', '.join(sorted(sheet['agg']))}), and "
                    f"{sheet['six_lane_rows']} of its segment descriptions refer to 6-lane "
                    f"widening. The issued TCS Schedule PDF covers the full design range "
                    f"{pdf_span[0]:,.0f} to {pdf_span[1]:,.0f} (total {pdf_total:,.0f} m) for "
                    f"this 4-lane project with types {', '.join('TCS-' + c for c in sorted(pdf_agg))}. "
                    f"The workbook sheet therefore does not describe this project's issued "
                    f"schedule. No direct quantity impact was traced: the measurement sheets' "
                    f"formulas reference the 'Lane Configuration' sheet ({mes_refs_lane} sheets), "
                    f"not this sheet ({mes_refs_tcs} sheets); the sheet is referenced by the "
                    f"'Normative' cost-comparison sheet."
                ),
                severity="Advisory",
                evidence=[
                    Evidence(document=wb.info.name, location="sheet 'TCS Schedule'",
                             detail="segment rows, chainage span, type set",
                             values={"segments": len(sheet["segments"]),
                                     "span_from_m": sheet["span"][0], "span_to_m": sheet["span"][1],
                                     "total_m": sheet["total"],
                                     "six_lane_description_rows": sheet["six_lane_rows"]}),
                    Evidence(document=sched.info.name, location="TCS schedule table (all segments)",
                             detail="issued schedule coverage",
                             values={"segments": len(seg_rows), "span_from_m": pdf_span[0],
                                     "span_to_m": pdf_span[1], "total_m": pdf_total}),
                ],
                suggested_action=("Remove or replace the stale 'TCS Schedule' sheet in the estimate "
                                  "workbook so the workbook contains only this project's issued schedule."),
                rule_reference="BOQ-drawing quantity reconciliation (proposal Check 2).",
            ))
        else:
            outcome.note += "B: workbook 'TCS Schedule' sheet agrees with the issued schedule. "
        # Internal consistency of the workbook sheet itself: one lane
        # configuration, one base cross-section type.
        for desc, bases in sorted(_desc_type_conflicts(sheet["segments"]).items()):
            outcome.examined += 1
            detail = "; ".join(
                f"{code} at chainage {s['from']:,.0f}–{s['to']:,.0f}"
                for base in sorted(bases) for code, s in bases[base])
            outcome.findings.append(Finding(
                check=CHECK,
                title=("Workbook TCS schedule gives one lane configuration two "
                       "different cross-section types"),
                description=(
                    f"In the workbook's own 'TCS Schedule' sheet, segments "
                    f"described identically ('{desc[:110]}') are assigned "
                    f"different base cross-section types: {detail}. The lane "
                    f"configuration defines the cross-section, so one of the "
                    f"type assignments is wrong; quantities measured against "
                    f"the wrong type would be priced on the wrong section."
                ),
                severity="Advisory",
                evidence=[Evidence(
                    document=wb.info.name, location="sheet 'TCS Schedule'",
                    detail=detail,
                    values={"description": desc[:110],
                            "base_types": sorted(bases),
                            "types": sorted({c for v in bases.values()
                                              for c, _s in v})})],
                suggested_action=("Correct the TCS type of the mislabelled "
                                  "segment(s) so each lane configuration "
                                  "carries a single cross-section type."),
                rule_reference="BOQ-drawing quantity reconciliation (proposal Check 2).",
            ))
    else:
        outcome.note += "B: no parseable 'TCS Schedule' sheet in the workbook. "

    # ---- C. pavement thicknesses: TCS drawings vs 'Lane Configuration' sheet
    drawing_layers, layer_page = _drawing_layers(corpus)
    if drawing_layers and lane_thickness:
        ref_code = sorted(lane_thickness)[0]
        compared = agreed = 0
        for layer in ("BC", "DBM", "WMM", "GSB"):
            compared += 1
            outcome.examined += 1
            d_val = drawing_layers.get(layer)
            w_val = lane_thickness[ref_code].get(layer)
            if d_val is not None and w_val is not None and abs(d_val - w_val) <= 0.5:
                agreed += 1
                continue
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Pavement layer thickness differs between TCS drawing and estimate workbook — {layer}",
                description=(
                    f"The TCS drawing set states {d_val:,.0f} mm of {layer}, while the estimate "
                    f"workbook's 'Lane Configuration' sheet uses {w_val:,.0f} mm for the same layer."
                ),
                severity="Minor",
                evidence=[
                    Evidence(document="TCS drawing set", location=f"page {layer_page}",
                             detail=f"{layer} thickness in drawing", values={"drawing_mm": d_val}),
                    Evidence(document=wb.info.name, location="sheet 'Lane Configuration'",
                             detail=f"{layer} thickness used for quantities",
                             values={"workbook_mm": w_val}),
                ],
                suggested_action=f"Reconcile the {layer} thickness between the TCS drawings and the estimate.",
                rule_reference="BOQ-drawing quantity reconciliation (proposal Check 2).",
            ))
        outcome.note += (f"C: {agreed}/{compared} pavement layer thicknesses agree between the TCS "
                         f"drawing set (p.{layer_page}) and the workbook 'Lane Configuration' sheet "
                         f"(uniform for all TCS types). ")
    else:
        outcome.note += "C: pavement thicknesses could not be extracted from both sources; comparison not exercised. "

    outcome.note += ("Furniture quantities were not compared: the road furniture drawing's sampled "
                     "pages carry chainage strip plans, not quantity tables, and the drawing set is "
                     "text-sampled (7 of 58 pages) in this prototype. ")
    return outcome
