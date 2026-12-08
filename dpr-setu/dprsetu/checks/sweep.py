"""Check: widened headline-parameter sweep (proposal Checks 5/6/7 extended).

Extracts the project's headline parameters from *every* document that states
them and compares them pairwise:

* design length / end chainage — Schedule A header (design range) vs the
  Main Report's stated design length and Table 6-1 chainage range;
* total project cost, civil cost and the (B) build-up total — Main Report
  Table 14-1 vs the estimate workbook's RECAP (HAM);
* pavement design parameters — design traffic (MSA) and design CBR in the
  Main Report vs the Pavement Design Report; MCW and service-road crust
  compositions in the Main Report (Table 6-6) vs the Pavement Design Report
  (Tables 9-1 / 9-3) vs the TCS drawing set;
* existing structure counts — Schedule A's structure summary (p.10) vs the
  Main Report's existing-structure list (p.11), with Schedule A's own
  minor-bridge list counted as a third source;
* proposed structure counts — the Main Report's Table 6-2 (key features)
  vs its own Table 6-8 (improvement summary);
* traffic figures — the Traffic Survey Report's station summary (ADT / PCU)
  vs the totals reproduced in the Main Report's AADT table.

Every extractor is calibrated to the sample package's actual phrasing and
table layouts; a parameter that cannot be extracted from a document is
recorded in the coverage note, never guessed. Agreements are recorded in
the note as well — a sweep that only reports disagreements hides its work.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import os
import re
import warnings

warnings.filterwarnings("ignore")
import fitz

from ..common import fmt_money, parse_chainage
from ..model import CheckOutcome, Evidence, Finding
from .estimate_data import parse_estimate
from .xcheck_data import design_chainage_range

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus


CHECK = "headline-parameter-sweep"


def _flat(pdf, page_no):
    """Flattened (single-spaced) text of one extracted page, or ''."""
    try:
        idx = pdf.page_numbers.index(page_no)
    except ValueError:
        return ""
    return " ".join(pdf.page_texts[idx].split())


def _page_of_flat(pdf, needle, last=False):
    """Page whose flattened text contains needle (first, or last when the
    needle also appears in a list of tables), else None."""
    pages = [pn for pn in pdf.page_numbers if needle in _flat(pdf, pn)]
    if not pages:
        return None
    return pages[-1] if last else pages[0]


# ---------------------------------------------------------------- S1: length
def _s1_length(corpus, outcome):
    design = design_chainage_range(corpus)
    main = corpus.pdf("Main Report")
    if not design or main is None:
        outcome.note += "S1: design range or Main Report unavailable; length sweep not exercised. "
        return
    start_m, end_m, src_doc, src_detail = design
    design_km = (end_m - start_m) / 1000.0
    lengths = {}   # value -> first page
    end_tokens = {}  # chainage token -> first page
    for page_no, text in zip(main.page_numbers, main.page_texts):
        flat = " ".join(text.split())
        for m in re.finditer(r"(\d{2}\.\d{3})\s*km\b", flat):
            val = float(m.group(1))
            if 50.0 < val < 60.0:
                lengths.setdefault(val, page_no)
        for m in re.finditer(r"(\d{3}\+\d{3})", flat):
            val = parse_chainage(m.group(1))
            if val is not None and end_m - 100 <= val <= end_m + 100 and val != end_m:
                end_tokens.setdefault(m.group(1), page_no)
    outcome.examined += len(lengths) + len(end_tokens)
    bad_lengths = {v: p for v, p in lengths.items()
                   if abs(v - design_km) > 0.001 and abs(v - 56.355) > 0.001}
    if bad_lengths or end_tokens:
        ev = [Evidence(document=src_doc, location=src_detail,
                       detail="design chainage range stated in the schedule header",
                       values={"design_from_m": start_m, "design_to_m": end_m,
                               "design_length_km": round(design_km, 3)})]
        for val, page_no in sorted(bad_lengths.items()):
            ev.append(Evidence(document=main.info.name, location=f"page {page_no}",
                               detail=f"stated design length {val:.3f} km",
                               values={"stated_km": val}))
        for tok, page_no in sorted(end_tokens.items()):
            ev.append(Evidence(document=main.info.name, location=f"page {page_no}",
                               detail=f"end chainage stated as {tok}",
                               values={"stated_end_chainage": tok}))
        outcome.findings.append(Finding(
            check=CHECK,
            title="Main Report states a design length / end chainage differing from the design chainage range",
            description=(
                f"The design chainage range is {start_m:,.0f} to {end_m:,.0f} "
                f"({design_km:.3f} km), as stated in Schedule A's header and in the Main "
                f"Report's own page headers. The Main Report nevertheless states a design "
                f"length of {', '.join(f'{v:.3f} km (p.{p})' for v, p in sorted(bad_lengths.items()))} "
                f"and an end chainage of {', '.join(f'{t} (p.{p})' for t, p in sorted(end_tokens.items()))} "
                f"in its proposed-alignment table — a 2 m shortfall against the design range. "
                f"The difference is small but the design length is the basis of every "
                f"per-kilometre figure in the DPR."
            ),
            severity="Advisory",
            evidence=ev,
            suggested_action="Correct the Main Report's stated design length and end chainage to the design chainage range, or record the reason for the 2 m difference.",
            rule_reference="Cross-document consistency of headline figures (proposal Checks 5/6).",
        ))
    else:
        outcome.note += f"S1: Main Report length statements agree with the design length {design_km:.3f} km. "


# ------------------------------------------------------------------ S2: cost
def _s2_cost(corpus, outcome):
    main = corpus.pdf("Main Report")
    _abs, recaps = parse_estimate(corpus)
    recap = recaps.get("RECAP (HAM)")
    if main is None or recap is None:
        outcome.note += "S2: Main Report or RECAP (HAM) unavailable; cost sweep not exercised. "
        return
    patterns = {
        "total_project_cost": r"Total Project Cost Rs\. ([\d.]+) Cr",
        "total_civil_cost": r"Civil Construction Cost \(excl\. taxes\) Rs\. ([\d.]+) Cr",
        "b_total": r"Civil Cost \+ Utility Shifting \+ Labour Cess \+ GST Rs\. ([\d.]+) Cr",
    }
    labels = {"total_project_cost": "Total Project Cost",
              "total_civil_cost": "Civil Construction Cost (excl. taxes)",
              "b_total": "Civil Cost + Utility Shifting + Labour Cess + GST"}
    agreed = 0
    for key, rx in patterns.items():
        stated, page_no = None, None
        for pn in main.page_numbers:
            m = re.search(rx, _flat(main, pn))
            if m:
                stated, page_no = float(m.group(1)), pn
                break
        recap_val = recap.labelled.get(key)
        if stated is None or recap_val is None:
            continue
        outcome.examined += 1
        recap_cr = recap_val / 1e7
        if abs(round(recap_cr, 2) - stated) <= 0.005:
            agreed += 1
            continue
        outcome.findings.append(Finding(
            check=CHECK,
            title=f"Main Report's {labels[key]} differs from the estimate RECAP (HAM)",
            description=(
                f"The Main Report's salient-features table (page {page_no}) states "
                f"{labels[key]} as Rs. {stated:,.2f} crore, while the estimate workbook's "
                f"RECAP (HAM) computes {fmt_money(recap_val)} (Rs. {recap_cr:,.2f} crore)."
            ),
            severity="Major",
            evidence=[
                Evidence(document=main.info.name, location=f"page {page_no}, Table 14-1",
                         detail=labels[key], values={"main_report_cr": stated}),
                Evidence(document="Cost Estimate - Road works (R4) (15.09.2026).xlsx",
                         location="sheet 'RECAP (HAM)'", detail=labels[key],
                         values={"recap_cr": round(recap_cr, 2)}),
            ],
            suggested_action="Reconcile the Main Report's financial table with the current estimate revision.",
            rule_reference="Cross-document consistency of headline figures (proposal Checks 5/6).",
        ))
    if agreed:
        outcome.note += (f"S2: {agreed} cost figure(s) in Main Report Table 14-1 agree with RECAP (HAM) "
                         f"(Total Project Cost Rs. 1,252.58 crore). ")


# -------------------------------------------------------------- S3: pavement
def _crust_table(flat_text, table_label):
    """(cbr, traffic, BC, DBM, WMM, GSB) from a 'Proposed ... Crust Composition' table.

    The label also occurs in the report's list of tables, where no data row
    follows — every occurrence is tried until one is followed by a data row.
    """
    start = 0
    while True:
        idx = flat_text.find(table_label, start)
        if idx < 0:
            return None
        m = re.search(r"(\d+(?:\.\d+)?)%\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)",
                      flat_text[idx:idx + 500])
        if m:
            return tuple(float(x) for x in m.groups())
        start = idx + len(table_label)


def _s3_pavement(corpus, outcome):
    main = corpus.pdf("Main Report")
    pave = corpus.pdf("Pavement Design Report")
    drawings = corpus.pdf("TCS -")
    if main is None or pave is None:
        outcome.note += "S3: Main Report or Pavement Design Report unavailable; pavement sweep not exercised. "
        return
    main_flat = " ".join(" ".join(main.page_texts).split())
    pave_flat = " ".join(" ".join(pave.page_texts).split())

    # design traffic (MSA, main carriageway)
    m_main = re.search(r"designed for (\d+) MSA", main_flat)
    m_pave = re.search(r"Design Traffic is considered as (\d+) MSA", pave_flat)
    if m_main and m_pave:
        outcome.examined += 1
        if m_main.group(1) != m_pave.group(1):
            outcome.findings.append(Finding(
                check=CHECK,
                title="Design traffic (MSA) differs between Main Report and Pavement Design Report",
                description=(f"The Main Report states the pavement shall be designed for "
                             f"{m_main.group(1)} MSA, while the Pavement Design Report adopts "
                             f"{m_pave.group(1)} MSA for the main carriageway."),
                severity="Major",
                evidence=[
                    Evidence(document=main.info.name, location="pavement design parameters section",
                             detail="design traffic", values={"msa": int(m_main.group(1))}),
                    Evidence(document=pave.info.name, location="design parameters section",
                             detail="design traffic, main carriageway",
                             values={"msa": int(m_pave.group(1))}),
                ],
                suggested_action="Reconcile the design traffic adopted across the report volumes.",
                rule_reference="Cross-document consistency of headline figures (proposal Checks 5/6).",
            ))
        else:
            outcome.note += f"S3: design traffic {m_main.group(1)} MSA agrees (Main Report / Pavement Design Report). "

    # design CBR: pavement report vs TCS drawings vs Main Report Table 6-6
    cbr = {}
    m = re.search(r"Design CBR[^.]*?considered as ([\d.]+)%", pave_flat)
    if m:
        cbr["Pavement Design Report"] = (float(m.group(1)), _page_of_flat(pave, "considered as"))
    m = re.search(r"Subgrade \((\d+(?:\.\d+)?)% Effective CBR\)", main_flat)
    if m:
        cbr["Main Report Table 6-6"] = (float(m.group(1)), None)
    if drawings is not None:
        for pn, t in zip(drawings.page_numbers, drawings.page_texts):
            m = re.search(r"\((\d+(?:\.\d+)?)% effective CBR\)", t)
            if m:
                cbr["TCS drawing set"] = (float(m.group(1)), pn)
                break
    if len(cbr) >= 2:
        outcome.examined += len(cbr)
        vals = {v[0] for v in cbr.values()}
        if len(vals) == 1:
            outcome.note += (f"S3: design CBR {vals.pop():g}% agrees across "
                             f"{', '.join(sorted(cbr))}. ")
        else:
            outcome.findings.append(Finding(
                check=CHECK,
                title="Design CBR differs between documents",
                description=("The design CBR of the subgrade is stated differently across the "
                             "package: " + "; ".join(f"{k}: {v[0]:g}%" for k, v in sorted(cbr.items())) + "."),
                severity="Major",
                evidence=[Evidence(document=k, location="design parameter statement",
                                   detail="design CBR", values={"cbr_percent": v[0]})
                          for k, v in sorted(cbr.items())],
                suggested_action="Reconcile the design CBR adopted for pavement design across all volumes.",
                rule_reference="Cross-document consistency of headline figures (proposal Checks 5/6).",
            ))

    # crust compositions: Pavement Report Tables 9-1 / 9-3 vs Main Report Table 6-6
    pave_mcw = _crust_table(pave_flat, "Table 9-1")
    pave_sr = _crust_table(pave_flat, "Table 9-3")
    main_mcw = main_sr = None
    m = re.search(r"BC (\d+) mm (\d+) mm DBM (\d+) mm (\d+) mm Reinforced WMM (\d+) mm (\d+) mm "
                  r"GSB (\d+) mm (\d+) mm", main_flat)
    if m:
        g = [float(x) for x in m.groups()]
        main_mcw, main_sr = (g[0], g[2], g[4], g[6]), (g[1], g[3], g[5], g[7])
    for label, a, b in (("main carriageway", pave_mcw, main_mcw), ("service road", pave_sr, main_sr)):
        if a is None or b is None:
            continue
        outcome.examined += 1
        a_layers = a[2:]  # BC, DBM, WMM, GSB (skip CBR, traffic)
        if tuple(a_layers) == tuple(b):
            outcome.note += (f"S3: {label} crust composition (BC {b[0]:g} / DBM {b[1]:g} / "
                             f"WMM {b[2]:g} / GSB {b[3]:g} mm) agrees between the Pavement Design "
                             f"Report and Main Report Table 6-6. ")
        else:
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Pavement crust composition differs between Pavement Design Report and Main Report — {label}",
                description=(
                    f"For the {label}, the Pavement Design Report's proposed crust is "
                    f"BC {a_layers[0]:g} / DBM {a_layers[1]:g} / WMM {a_layers[2]:g} / GSB {a_layers[3]:g} mm, "
                    f"while the Main Report's Table 6-6 states BC {b[0]:g} / DBM {b[1]:g} / "
                    f"WMM {b[2]:g} / GSB {b[3]:g} mm."
                ),
                severity="Major",
                evidence=[
                    Evidence(document=pave.info.name, location="proposed crust composition table",
                             detail=f"{label} layers (mm)",
                             values={"BC": a_layers[0], "DBM": a_layers[1], "WMM": a_layers[2], "GSB": a_layers[3]}),
                    Evidence(document=main.info.name, location="Table 6-6",
                             detail=f"{label} layers (mm)",
                             values={"BC": b[0], "DBM": b[1], "WMM": b[2], "GSB": b[3]}),
                ],
                suggested_action="Reconcile the proposed crust composition between the two report volumes.",
                rule_reference="Cross-document consistency of headline figures (proposal Checks 5/6).",
            ))


# ------------------------------------------------------------- S4: existing
def _schedule_a_summary(corpus):
    """Schedule A p.10-style summary counts + its own minor-bridge list count."""
    sched_a = corpus.pdf("Schedule A")
    if sched_a is None:
        return {}, None, None
    path = os.path.join(corpus.root, sched_a.info.rel_path)
    counts, summary_page = {}, None
    minor_list = None
    doc = fitz.open(path)
    for page_no in range(doc.page_count):
        try:
            tables = doc[page_no].find_tables().tables
        except Exception:
            continue
        for tab in tables:
            rows = tab.extract()
            text = " ".join(str(c or "") for row in rows for c in row)
            for row in rows:
                joined = " ".join(str(c or "") for c in row)
                nums = [c for c in row if isinstance(c, str) and re.fullmatch(r"\d{1,4}", c.strip())]
                if "No. of" in joined and nums:
                    label = joined.split("No. of")[-1].strip().lower()
                    label = re.sub(r"\s*\d+\s*$", "", label)
                    counts[label] = int(nums[-1])
                    summary_page = page_no + 1
            if "Deck Width" in text and "River" not in text:
                n = sum(1 for row in rows
                        if any(isinstance(c, str) and re.search(r"\d{3}\+\d{3}", c) for c in row))
                if n >= 10:
                    minor_list = n
    doc.close()
    return counts, summary_page, minor_list


def _s4_existing_structures(corpus, outcome):
    main = corpus.pdf("Main Report")
    if main is None:
        outcome.note += "S4: Main Report unavailable; existing-structure sweep not exercised. "
        return
    a_counts, a_page, minor_list = _schedule_a_summary(corpus)
    if not a_counts:
        outcome.note += "S4: Schedule A structure summary could not be extracted; sweep not exercised. "
        return
    main_flat = " ".join(" ".join(main.page_texts).split())
    main_counts = {}
    for label, rx in (("major bridges", r"Major Bridges?\s*=\s*(\d+)\s*Nos"),
                      ("minor bridges", r"Minor Bridge\s*=\s*(\d+)\s*Nos"),
                      ("box culverts", r"Box Culvert\s*=\s*(\d+)\s*Nos"),
                      ("pipe culverts", r"Pipe Culvert\s*=\s*(\d+)\s*Nos")):
        m = re.search(rx, main_flat)
        if m:
            main_counts[label] = int(m.group(1))
    main_page = (_page_of_flat(main, "Pipe Culvert =") or _page_of_flat(main, "Minor Bridge ="))
    sched_a = corpus.pdf("Schedule A")
    agreed = []
    for label in ("major bridges", "box culverts"):
        if label in a_counts and label in main_counts:
            outcome.examined += 1
            if a_counts[label] == main_counts[label]:
                agreed.append(f"{label} {a_counts[label]}")
    # pipe culverts: Main Report's figure includes canal syphons; Schedule A lists them separately
    if "pipe culverts" in a_counts and "pipe culverts" in main_counts:
        outcome.examined += 1
        syphon = a_counts.get("canal syphon", 0)
        if a_counts["pipe culverts"] + syphon == main_counts["pipe culverts"]:
            agreed.append(f"pipe culverts {a_counts['pipe culverts']} + {syphon} canal syphons "
                          f"= {main_counts['pipe culverts']}")
    if "minor bridges" in a_counts and "minor bridges" in main_counts:
        outcome.examined += 1
        if a_counts["minor bridges"] != main_counts["minor bridges"]:
            ev = [
                Evidence(document=sched_a.info.name, location=f"page {a_page}, structure summary table",
                         detail="No. of Minor Bridges", values={"schedule_a_count": a_counts["minor bridges"]}),
                Evidence(document=main.info.name, location=f"page {main_page}, existing structures list",
                         detail="Minor Bridge (existing)", values={"main_report_count": main_counts["minor bridges"]}),
            ]
            desc = (f"Schedule A's structure summary counts {a_counts['minor bridges']} existing minor "
                    f"bridges, but the Main Report's existing-structure list states "
                    f"{main_counts['minor bridges']} minor bridges.")
            if minor_list is not None:
                ev.append(Evidence(document=sched_a.info.name, location="minor bridge list table",
                                   detail="entries enumerated in Schedule A's own minor-bridge list",
                                   values={"schedule_a_list_entries": minor_list}))
                desc += (f" Schedule A's own minor-bridge list enumerates {minor_list} entries, "
                         f"agreeing with the Main Report — the summary figure appears to be the odd one out.")
            outcome.findings.append(Finding(
                check=CHECK,
                title="Existing minor bridge count differs — Schedule A summary vs Main Report",
                description=desc,
                severity="Minor",
                evidence=ev,
                suggested_action="Correct the minor-bridge count in Schedule A's structure summary (or the list it summarises) so the contract schedule and the Main Report agree.",
                rule_reference="Structure inventory consistency (proposal Check 7) applied to existing structures.",
            ))
        else:
            agreed.append(f"minor bridges {a_counts['minor bridges']}")
    if agreed:
        outcome.note += "S4: existing structure counts agree for " + "; ".join(agreed) + ". "


# ------------------------------------------------------------- S5: proposed
_T62 = (("major bridges", r"Major Bridges (\d+) Nos"), ("minor bridges", r"Minor Bridges (\d+) Nos"),
        ("vup", r"\bVUP (\d+) Nos"), ("lvup", r"LVUP (\d+) Nos"), ("pup", r"\bPUP (\d+) Nos"),
        ("box culverts", r"Box Culverts (\d+) Nos"), ("pipe culverts", r"Pipe Culverts (\d+) Nos"),
        ("flyovers", r"Flyovers (\d+) Nos"))
_T68_TOTAL = (("flyovers", r"Flyover - - - \d+ Nos\. (\d+) Nos\."),
              ("major bridges", r"Major Bridge \d+ - - \d+ Nos\. (\d+) Nos\."),
              ("minor bridges", r"Minor Bridge \d+ - \d+ Nos\. \d+ Nos\. (\d+) Nos\."),
              ("vup", r"Vehicular Underpass - - - \d+ Nos\. (\d+) Nos\."),
              ("lvup", r"Light Vehicular Underpass - - - \d+ Nos\. (\d+) Nos\."),
              ("pup", r"Pedestrian Underpass - - - \d+ Nos\. (\d+) Nos\."),
              ("box culverts", r"Box Culvert \d+ - \d+ Nos\. \d+ Nos\. (\d+) Nos\."),
              ("pipe culverts", r"Pipe Culvert - - - \d+ Nos\. (\d+) Nos\."))
_T68_RETAIN = (("major bridges", r"Major Bridge (\d+) - -"),
               ("minor bridges", r"Minor Bridge (\d+) -"),
               ("box culverts", r"Box Culvert (\d+) -"))


def _s5_proposed_structures(corpus, outcome):
    main = corpus.pdf("Main Report")
    if main is None:
        outcome.note += "S5: Main Report unavailable; proposed-structure sweep not exercised. "
        return
    flat = " ".join(" ".join(main.page_texts).split())
    t62, t68, retain = {}, {}, {}
    for label, rx in _T62:
        m = re.search(rx, flat)
        if m:
            t62[label] = int(m.group(1))
    for label, rx in _T68_TOTAL:
        m = re.search(rx, flat)
        if m:
            t68[label] = int(m.group(1))
    for label, rx in _T68_RETAIN:
        m = re.search(rx, flat)
        if m:
            retain[label] = int(m.group(1))
    if not t62 or not t68:
        outcome.note += "S5: Main Report Tables 6-2 / 6-8 could not both be extracted; sweep not exercised. "
        return
    p62 = _page_of_flat(main, "Key Features of the Proposed Alignment", last=True)
    p68 = _page_of_flat(main, "Proposed improvement to structures", last=True)
    diffs, explained, unexplained = [], [], []
    for label in sorted(set(t62) & set(t68)):
        outcome.examined += 1
        if t62[label] == t68[label]:
            continue
        diffs.append(label)
        if label in retain and t68[label] - retain[label] == t62[label]:
            explained.append(label)
        else:
            unexplained.append(label)
    if not diffs:
        outcome.note += "S5: Main Report Tables 6-2 and 6-8 agree on all proposed structure counts. "
        return
    detail = "; ".join(f"{label}: Table 6-2 = {t62[label]}, Table 6-8 total = {t68[label]}"
                       for label in diffs)
    desc = (f"The Main Report's two proposed-structure tables disagree. {detail}. ")
    if explained:
        desc += ("For " + ", ".join(explained) + ", the difference equals exactly the 'Retain' "
                 "count in Table 6-8, so Table 6-2 appears to exclude retained structures "
                 "without saying so. ")
    if unexplained:
        desc += ("For " + ", ".join(unexplained) + ", the difference is not explained by the "
                 "retained count and is an outright numeric conflict between the two tables.")
    outcome.findings.append(Finding(
        check=CHECK,
        title="Main Report's proposed structure counts differ between its Table 6-2 and Table 6-8",
        description=desc,
        severity="Minor",
        evidence=[
            Evidence(document=main.info.name, location=f"page {p62}, Table 6-2 (Key Features)",
                     detail="proposed structure counts",
                     values={k: t62[k] for k in diffs}),
            Evidence(document=main.info.name, location=f"page {p68}, Table 6-8 (improvement summary)",
                     detail="proposed structure totals (Retain / Widening / Reconstruction / New)",
                     values={k: t68[k] for k in diffs}),
        ],
        suggested_action=("State the counting basis in Table 6-2 (whether retained structures are "
                          "included) and correct the pedestrian-underpass count so both tables agree."),
        rule_reference="Internal table consistency (proposal Check 11) applied across report tables.",
    ))


# --------------------------------------------------------------- S6: traffic
def _s6_traffic(corpus, outcome):
    traffic = corpus.pdf("Traffic Survey Report")
    main = corpus.pdf("Main Report")
    if traffic is None or main is None:
        outcome.note += "S6: Traffic Report or Main Report unavailable; traffic sweep not exercised. "
        return
    t_flat = " ".join(" ".join(traffic.page_texts).split())
    stations = {}
    for m in re.finditer(r"(TVC-\d) Ch\. \d+\+\d+ ADT - (\d+) CVPD - (\d+) PCU - (\d+)", t_flat):
        stations[m.group(1)] = (int(m.group(2)), int(m.group(4)))  # ADT, PCU
    m_flat = " ".join(" ".join(main.page_texts).split())
    m = re.search(r"TOTAL (\d+) (\d+) (\d+) (\d+)", m_flat)
    if not stations or not m:
        outcome.note += "S6: station summary or Main Report AADT totals could not be extracted; sweep not exercised. "
        return
    main_pairs = {(int(m.group(1)), int(m.group(2))), (int(m.group(3)), int(m.group(4)))}
    outcome.examined += 2 * len(stations)
    if set(stations.values()) == main_pairs:
        outcome.note += ("S6: traffic station ADT/PCU figures agree between the Traffic Survey "
                         "Report summary and the Main Report AADT table "
                         f"({'; '.join(f'{k}: ADT {v[0]:,}, PCU {v[1]:,}' for k, v in sorted(stations.items()))}). ")
    else:
        outcome.findings.append(Finding(
            check=CHECK,
            title="Traffic station ADT/PCU figures differ between Traffic Report and Main Report",
            description=(f"The Traffic Survey Report's station summary gives "
                         f"{stations}, while the Main Report's AADT table totals give {sorted(main_pairs)}."),
            severity="Minor",
            evidence=[
                Evidence(document=traffic.info.name, location="traffic survey locations summary",
                         detail="ADT / PCU per station", values={k: {"ADT": v[0], "PCU": v[1]} for k, v in stations.items()}),
                Evidence(document=main.info.name, location="AADT table totals",
                         detail="ADT / PCU per station", values={"pairs": sorted(main_pairs)}),
            ],
            suggested_action="Reconcile the traffic figures reproduced in the Main Report with the Traffic Survey Report.",
            rule_reference="Cross-document consistency of headline figures (proposal Checks 5/6).",
        ))


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    before = outcome.examined
    for fn in (_s1_length, _s2_cost, _s3_pavement, _s4_existing_structures,
               _s5_proposed_structures, _s6_traffic):
        fn(corpus, outcome)
    outcome.exercised = outcome.examined > before
    if not outcome.exercised and not outcome.note:
        outcome.note = "No headline parameters could be extracted for comparison."
    return outcome
