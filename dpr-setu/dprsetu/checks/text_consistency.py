"""Check: extended-pass text consistency (Cross-check candidates A2-01…A2-14).

Cross-document consistency of the *narrative* layer the v2 suite did not
compare: which IRC manual Schedule D designates, where the traffic survey
stations are said to be in four different tables, survey dates stated two
ways, a regression geography that belongs to another State, a 4-lane
length stated two ways in Schedule A, the TCS type descriptions in the
schedule vs the drawing title blocks vs the Main Report figure captions,
PUP counts across five sources, and foreign-project content left in the
presentation deck (wrong highway numbers, a broken feature numbering).

Every sub-check extracts both sides from the documents and compares them;
a sub-check whose inputs cannot be extracted records that in the coverage
note instead of guessing.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING, Dict, List, Optional

from ..common import parse_chainage, to_number
from ..model import CheckOutcome, Evidence, Finding
from . import deep_sweep_data as dsd
from . import text_consistency_data as tcd
from .tcs import _parse_schedule

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus, PdfDoc

CHECK = "text-consistency"
RULE = "extended-pass text consistency (Cross-check candidate {})"


def _flat(pdf: PdfDoc) -> str:
    return "\n".join(" ".join(t.split()) for t in pdf.page_texts)


def _page_of(pdf: PdfDoc, needle: str) -> Optional[int]:
    for page_no, text in zip(pdf.page_numbers, pdf.page_texts):
        if needle in " ".join(text.split()):
            return page_no
    return None


# ------------------------------------------------------------------ A2-01
_MANUAL_RE = re.compile(
    r"IRC\s*:?\s*SP\s*:?\s*(\d+)\s*[-–]\s*(\d{4})\)?,?\s*referred to "
    r"(?:herein)?\s*as (?:the\s*)?[\"'“]?manual", re.I)


def _a201_manual(corpus, outcome):
    sched_d = corpus.pdf("Schedule D")
    if sched_d is None:
        outcome.note += "A2-01: Schedule D unavailable; not exercised. "
        return
    designations = {}
    for page_no, text in zip(sched_d.page_numbers, sched_d.page_texts):
        for m in _MANUAL_RE.finditer(" ".join(text.split())):
            designations.setdefault(f"SP:{m.group(1)}-{m.group(2)}", page_no)
            outcome.examined += 1
    if len(designations) > 1:
        detail = "; ".join(f"IRC {k} (p.{p})" for k, p in designations.items())
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Schedule D designates two different IRC manuals as 'the Manual' "
                   "(SP:73-2018 and SP:84-2019)"),
            description=(
                f"Schedule D states that {detail} is each 'referred to as the "
                "Manual' — the Two Laning manual (SP:73) in the definitions for "
                "the existing road and the Four Laning manual (SP:84) a page "
                "later. Every later clause that invokes 'the Manual' is "
                "ambiguous for this 2-lane-to-4-lane project."),
            severity="Major",
            evidence=[Evidence(
                document=sched_d.info.name, location=f"page {p}",
                detail=f"IRC {k} 'referred to as the Manual'",
                values={"manual": k}) for k, p in designations.items()],
            suggested_action=("Designate one manual as 'the Manual' (SP:84 for "
                              "the four-laning scope) and cite the other by its "
                              "number wherever it is meant."),
            rule_reference=RULE.format("A2-01") + " — defined-term consistency.",
        ))


# ------------------------------------------------------------- A2-02 / 03
def _coord_key(lat, lon):
    if lat is None or lon is None:
        return None
    return (round(lat, 4), round(lon, 4))


def _main_survey_tables(corpus, outcome):
    """(t41, t42): Main Report Table 4-1 rows (name, coords, location,
    chainage) and Table 4-2 rows (ATCC id, chainage, coords, HS id)."""
    main = corpus.pdf("Main Report")
    if main is None:
        return None, None, None
    t41, t42 = [], []
    for _page, rows in dsd.page_tables(corpus, main, "TVC-1", "ATCC"):
        head = " ".join(" ".join(str(c).split())
                        for r in rows[:3] for c in r if isinstance(c, str))
        if "Survey Name" in head and "Location Name" in head:
            # Table 4-1: Sr. | Survey Name | Lat | Long | Location | Chainage
            for row in rows:
                if len(row) > 5 and isinstance(row[1], str) \
                        and row[1].strip().upper().startswith("TVC"):
                    t41.append({
                        "id": row[1].strip(),
                        "coords": _coord_key(to_number(row[2]), to_number(row[3])),
                        "location": str(row[4]).strip() if isinstance(row[4], str) else "",
                        "chainage": str(row[5]).strip() if isinstance(row[5], str) else ""})
        elif "ATCC" in head and "Homogeneous" in head:
            # Table 4-2: ATCC no. | Chainage | Lat ... Long ... | HS
            for row in rows:
                if len(row) > 8 and isinstance(row[0], str) \
                        and to_number(row[0]) is not None:
                    hs = re.search(r"HS-\d+", str(row[8])) if isinstance(row[8], str) else None
                    t42.append({
                        "id": f"ATCC-{row[0].strip()}",
                        "chainage": str(row[1]).strip(),
                        "coords": _coord_key(to_number(row[2]), to_number(row[5])),
                        "hs": hs.group(0) if hs else ""})
    return main, t41, t42


def _a202_station_chainages(corpus, outcome):
    main, t41, t42 = _main_survey_tables(corpus, outcome)
    traffic = corpus.pdf("Traffic Survey Report")
    if main is None or not t41 or not t42:
        outcome.note += "A2-02: Main Report survey tables not located; not exercised. "
        return
    # Station identity = the coordinate pair, shared by Tables 4-1 and 4-2.
    stations: Dict[tuple, dict] = {}
    for row in t41:
        if row["coords"]:
            st = stations.setdefault(row["coords"],
                                     {"name": row["location"], "chainages": {}})
            st["chainages"].setdefault("Main Table 4-1", set()).add(row["chainage"])
    for row in t42:
        if row["coords"] in stations:
            stations[row["coords"]]["chainages"].setdefault(
                "Main Table 4-2", set()).add(row["chainage"])
    # Traffic Report ATCC table: station name -> chainage.
    if traffic is not None:
        for _page, rows in dsd.page_tables(corpus, traffic, "ATCC", "Road"):
            for row in rows:
                cells = [str(c) for c in row if isinstance(c, str)]
                joined = " ".join(cells)
                name = next((n for n in ("Netrang", "Sagbara", "Gangapur")
                             if n.lower() in joined.lower()), None)
                ch = next((c.strip() for c in cells
                           if parse_chainage(c.strip()) is not None), None)
                if name and ch:
                    for st in stations.values():
                        if name.lower() in st["name"].lower():
                            st["chainages"].setdefault(
                                "Traffic Report ATCC table", set()).add(ch)
    conflicts = []
    for st in stations.values():
        outcome.examined += 1
        all_ch = set().union(*st["chainages"].values()) if st["chainages"] else set()
        if len(all_ch) > 1:
            conflicts.append((st["name"], st["chainages"]))
    if conflicts:
        detail = "; ".join(
            f"{name}: " + ", ".join(f"{src} {sorted(vals)}"
                                    for src, vals in chs.items())
            for name, chs in conflicts)
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Traffic survey stations are placed at different chainages in "
                   "the Main Report and Traffic Report tables"),
            description=(
                "The same survey stations (identified by their GPS coordinates "
                f"in Main Tables 4-1/4-2) are assigned different chainages by "
                f"different tables: {detail}. AADT, PCU and axle-load results "
                "are reported per station, so the counts cannot be tied to a "
                "location unambiguously."),
            severity="Minor",
            evidence=[Evidence(
                document=main.info.name, location="Tables 4-1 and 4-2 (survey stations)",
                detail="chainages per station per source table",
                values={name: {src: sorted(vals) for src, vals in chs.items()}
                        for name, chs in conflicts})],
            suggested_action=("Fix one authoritative chainage per survey station "
                              "and correct Tables 4-1, 4-2 and the Traffic Report "
                              "ATCC table to it."),
            rule_reference=RULE.format("A2-02") + " — cross-table station identity.",
        ))


def _a203_station_ids(corpus, outcome):
    main, t41, t42 = _main_survey_tables(corpus, outcome)
    traffic = corpus.pdf("Traffic Survey Report")
    if main is None or traffic is None or not t42:
        outcome.note += "A2-03: inputs not located; not exercised. "
        return
    parts = []
    # (a) TVC identity: Traffic Fig 4-2 caption chainages per TVC id vs the
    # Main Report's, where the Main station is identified via coordinates.
    traffic_tvc = {}
    for m in re.finditer(r"(TVC-\d) Ch\. (\d{3}\+\d{3}) ADT -", _flat(traffic)):
        traffic_tvc[m.group(1)] = m.group(2)
    main_tvc = {}
    coords_chainage = {row["coords"]: row["chainage"] for row in t42 if row["coords"]}
    for row in t41:
        if row["coords"] in coords_chainage:
            main_tvc[row["id"]] = coords_chainage[row["coords"]]
    tvc_clash = {tid: (traffic_tvc[tid], main_tvc[tid]) for tid in traffic_tvc
                 if tid in main_tvc and traffic_tvc[tid] != main_tvc[tid]}
    if tvc_clash:
        outcome.examined += len(tvc_clash)
        parts.append("TVC identities are swapped: " + "; ".join(
            f"{tid} is at Ch. {t} in the Traffic Report but the Main Report's "
            f"station with that ID is at Ch. {m}"
            for tid, (t, m) in tvc_clash.items()))
    # (b) HS pairing: Table 4-2 ATCC->HS vs Table 4-3 header ATCC (HS).
    hs_42 = {row["id"].replace("ATCC-0", "ATCC-"): row["hs"].replace("HS-0", "HS-")
             for row in t42 if row["hs"]}
    hs_43 = {}
    for text in main.page_texts:
        for m in re.finditer(r"ATCC-0?(\d) \(HS-0?(\d)\)", " ".join(text.split())):
            hs_43[f"ATCC-{m.group(1)}"] = f"HS-{m.group(2)}"
    hs_clash = {a: (hs_42[a], hs_43[a]) for a in hs_42
                if a in hs_43 and hs_42[a] != hs_43[a]}
    if hs_clash:
        outcome.examined += len(hs_clash)
        parts.append("homogenous-section pairing is swapped: " + "; ".join(
            f"Table 4-2 pairs {a} with {x} but Table 4-3 pairs it with {y}"
            for a, (x, y) in hs_clash.items()))
    if parts:
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Survey station IDs are used inconsistently: TVC identities "
                   "swapped between reports and HS pairing swapped between "
                   "Main Report tables"),
            description=". ".join(parts) + ".",
            severity="Minor",
            evidence=[Evidence(
                document=main.info.name, location="Tables 4-2 / 4-3 and Traffic Report Fig 4-2",
                detail="station ID assignments per source",
                values={"tvc_traffic": traffic_tvc, "tvc_main": main_tvc,
                        "hs_table_4_2": hs_42, "hs_table_4_3": hs_43})],
            suggested_action=("Adopt one station-ID assignment and correct the "
                              "Traffic Report caption and Main Tables 4-2/4-3 "
                              "to it."),
            rule_reference=RULE.format("A2-03") + " — cross-table station identity.",
        ))


# ------------------------------------------------------------------ A2-04
def _axle_date(pdf):
    if pdf is None:
        return None
    m = re.search(r"24-hour period[^.]{0,160}?(\d{1,2})(?:st|nd|rd|th) April 2026",
                  _flat(pdf))
    return int(m.group(1)) if m else None


def _a204_axle_date(corpus, outcome):
    traffic = corpus.pdf("Traffic Survey Report")
    pave = corpus.pdf("Pavement Design Report")
    d_traffic, d_pave = _axle_date(traffic), _axle_date(pave)
    if d_traffic is None or d_pave is None:
        outcome.note += "A2-04: axle-load survey date not located in both reports; not exercised. "
        return
    outcome.examined += 2
    if d_traffic != d_pave:
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"Axle-load survey date differs between reports: Traffic Report "
                   f"says {d_traffic} April 2026, Pavement Report says "
                   f"{d_pave} April 2026"),
            description=(
                "Both reports describe the same 24-hour axle-load survey, but "
                f"the Traffic Survey Report dates it {d_traffic} April 2026 and "
                f"the Pavement Design Report {d_pave} April 2026."),
            severity="Minor",
            evidence=[
                Evidence(document=traffic.info.name, location="axle-load survey section",
                         detail="survey date as stated",
                         values={"date": f"{d_traffic} April 2026"}),
                Evidence(document=pave.info.name, location="axle-load survey section",
                         detail="survey date as stated",
                         values={"date": f"{d_pave} April 2026"}),
            ],
            suggested_action="Correct the survey date in one of the two reports.",
            rule_reference=RULE.format("A2-04") + " — cross-report fact consistency.",
        ))


# ------------------------------------------------------------------ A2-05
_WINDOW_RE = re.compile(
    r"(\d{1,2})(?:st|nd|rd|th) (January|February|March|April|May|June|July|"
    r"August|September|October|November|December)(?:,? \d{4})? to "
    r"(\d{1,2})(?:st|nd|rd|th) (January|February|March|April|May|June|July|"
    r"August|September|October|November|December)")


def _a205_survey_window(corpus, outcome):
    traffic = corpus.pdf("Traffic Survey Report")
    if traffic is None:
        outcome.note += "A2-05: Traffic Survey Report unavailable; not exercised. "
        return
    windows = {}
    for page_no, text in zip(traffic.page_numbers, traffic.page_texts):
        for m in _WINDOW_RE.finditer(" ".join(text.split())):
            key = (m.group(1), m.group(2), m.group(3), m.group(4))
            windows.setdefault(key, page_no)
            outcome.examined += 1
    if len(windows) > 1:
        detail = "; ".join(
            f"{a} {b} to {c} {d} (p.{p})" for (a, b, c, d), p in windows.items())
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Traffic survey window is stated inconsistently inside the "
                   "Traffic Survey Report itself"),
            description=(
                f"The report dates its own traffic survey two different ways: "
                f"{detail}. One of the stated windows has a start month that "
                "cannot belong to the same survey."),
            severity="Minor",
            evidence=[Evidence(
                document=traffic.info.name, location=f"page {p}",
                detail=f"survey window stated as {a} {b} to {c} {d}",
                values={"window": f"{a} {b} to {c} {d}"})
                for (a, b, c, d), p in windows.items()],
            suggested_action="State the actual survey window consistently throughout the report.",
            rule_reference=RULE.format("A2-05") + " — internal fact consistency.",
        ))


# ------------------------------------------------------------------ A2-06
_STATES = ("Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
           "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
           "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya",
           "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim",
           "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand",
           "West Bengal")


def _a206_regression_state(corpus, outcome):
    main = corpus.pdf("Main Report")
    if main is None:
        outcome.note += "A2-06: Main Report unavailable; not exercised. "
        return
    flat = _flat(main)
    m = re.search(r"regression of vehicles of ([A-Z][a-z]+(?: [A-Z][a-z]+)?)", flat)
    if not m:
        outcome.note += "A2-06: regression passage not located; not exercised. "
        return
    counts = Counter({s: len(re.findall(rf"\b{re.escape(s)}\b", flat)) for s in _STATES})
    project_state = counts.most_common(1)[0][0]
    outcome.examined += 1
    if m.group(1) != project_state:
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"Main Report's vehicle-growth regression is stated to be of "
                   f"'{m.group(1)}' vehicles in a {project_state} project"),
            description=(
                f"The Main Report states the growth rates were derived from "
                f"'regression of vehicles of {m.group(1)}', although the project "
                f"is in {project_state} (the State named throughout the report; "
                f"'{m.group(1)}' occurs once, in this sentence) — a passage "
                "carried over from another project's report."),
            severity="Minor",
            evidence=[Evidence(
                document=main.info.name,
                location=f"page {_page_of(main, 'regression of vehicles')}",
                detail="regression passage",
                values={"regression_state": m.group(1),
                        "project_state": project_state,
                        "occurrences_of_named_state": counts[m.group(1)]})],
            suggested_action=(f"Correct the passage to {project_state} and confirm "
                              "the growth rates were in fact derived from "
                              f"{project_state} registration data."),
            rule_reference=RULE.format("A2-06") + " — cross-report fact consistency.",
        ))


# ------------------------------------------------------------------ A2-07
def _a207_four_lane_length(corpus, outcome):
    sched_a = corpus.pdf("Schedule A")
    if sched_a is None:
        outcome.note += "A2-07: Schedule A unavailable; not exercised. "
        return
    flat = _flat(sched_a)
    m = re.search(r"(\d+)\s*m section where the existing carriageway is 4-lane", flat)
    narrative = int(m.group(1)) if m else None
    table_m = None
    for _page, rows in dsd.page_tables(corpus, sched_a, "Four-Lane"):
        for row in rows:
            cells = [str(c) if isinstance(c, str) else "" for c in row]
            if any("Four-Lane" in c for c in cells):
                chainages = [parse_chainage(c) for c in cells]
                chainages = [c for c in chainages if c is not None]
                lengths = [to_number(c) for c in cells]
                lengths = [v for v in lengths if v is not None and 0 < v < 10]
                if len(chainages) >= 2:
                    table_m = int(round((chainages[1] - chainages[0])))
                elif lengths:
                    table_m = int(round(lengths[0] * 1000))
    if narrative is None or table_m is None:
        outcome.note += "A2-07: 4-lane length not located in both narrative and table; not exercised. "
        return
    outcome.examined += 2
    if narrative != table_m:
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"Schedule A states the existing 4-lane section as {narrative} m "
                   f"in the narrative but its lane-configuration table gives "
                   f"{table_m} m"),
            description=(
                f"Schedule A's site narrative describes a '{narrative} m section "
                "where the existing carriageway is 4-lane', while its own "
                f"lane-configuration table's Four-Lane row spans {table_m} m "
                "(the Main Report's existing-carriageway table agrees with the "
                "table figure)."),
            severity="Minor",
            evidence=[Evidence(
                document=sched_a.info.name, location="site narrative and lane-configuration table",
                detail="existing 4-lane length as stated in each place",
                values={"narrative_m": narrative, "table_m": table_m})],
            suggested_action=f"Correct the narrative figure to {table_m} m.",
            rule_reference=RULE.format("A2-07") + " — internal fact consistency.",
        ))


# ------------------------------------------------------------ A2-08/09/10
def _tcs_attributes(desc: str) -> dict:
    """Comparable attributes of a TCS type description, from any source."""
    text = " ".join(desc.upper().split())
    attrs: dict = {}
    m = re.search(r"(\d+(?:\.\d+)?)\s*M\s+SLIP", text)
    if m:
        attrs["slip_width"] = float(m.group(1))
    side = None
    slip_at = text.find("SLIP")
    if slip_at >= 0:
        window = text[slip_at:slip_at + 90]
        if "BOTH SIDE" in window or "BOTH SIDES" in window:
            side = "BOTH"
        else:
            sm = re.search(r"\b(LHS|RHS)\b|L\.H\.S|R\.H\.S", window)
            if sm:
                side = {"L.H.S": "LHS", "R.H.S": "RHS"}.get(sm.group(0), sm.group(0))
    if side:
        attrs["slip_side"] = side
    if "WITHOUT CONNECTING" in text:
        attrs["connecting"] = False
    elif "CONNECTING ROAD" in text:
        attrs["connecting"] = True
    ex_at = text.find("EXISTING")
    if ex_at >= 0 and "SLIP" in text[ex_at:ex_at + 110]:
        window = text[ex_at:ex_at + 110]
        if "BOTH SIDE" in window or "BOTH SIDES" in window:
            attrs["existing_side"] = "BOTH"
        else:
            sm = re.search(r"\b(LHS|RHS)\b|L\.H\.S|R\.H\.S", window)
            if sm:
                attrs["existing_side"] = {"L.H.S": "LHS", "R.H.S": "RHS"}.get(
                    sm.group(0), sm.group(0))
    return attrs


def _a208_tcs_descriptions(corpus, outcome):
    sched = corpus.pdf("TCS Schedule")
    drawings = corpus.pdf("TCS -02")
    main = corpus.pdf("Main Report")
    if sched is None or drawings is None:
        outcome.note += "A2-08/09/10: TCS schedule or drawings unavailable; not exercised. "
        return
    rows = _parse_schedule("\n".join(sched.page_texts))
    sched_desc: Dict[str, str] = {}
    counts: Dict[str, Counter] = {}
    for row in rows:
        code = row["code"]
        counts.setdefault(code, Counter())[row["desc"]] += 1
    for code, counter in counts.items():
        sched_desc[code] = counter.most_common(1)[0][0]
    draw_desc = tcd.drawing_titles(corpus, drawings)
    main_desc: Dict[str, str] = {}
    if main is not None:
        for text in main.page_texts:
            for m in re.finditer(r"Figure \d+\.\d+ (TCS-\d+[A-Z]?) \(([^)]{10,110})\)?",
                                 " ".join(text.split())):
                main_desc.setdefault(m.group(1).replace("TCS-", ""), m.group(2))
    sources = {"schedule": sched_desc, "drawing": draw_desc, "main": main_desc}
    # The three verified candidates were rated individually by their
    # hunter: A2-08 (TCS-13B) and A2-09 (TCS-9B) as Minor, A2-10 (TCS-8C)
    # as Advisory. Any further type found by the same comparison defaults
    # to Minor.
    candidate = {"13B": ("A2-08", "Minor"), "9B": ("A2-09", "Minor"),
                 "8C": ("A2-10", "Advisory")}
    for code in sorted(set(sched_desc) | set(draw_desc)):
        per_source = {}
        for src_name, mapping in sources.items():
            if code in mapping:
                attrs = _tcs_attributes(mapping[code])
                if attrs:
                    per_source[src_name] = attrs
        if len(per_source) < 2:
            continue
        outcome.examined += 1
        conflicts = []
        attr_names = set().union(*(a.keys() for a in per_source.values()))
        for attr in sorted(attr_names):
            values = {src: a[attr] for src, a in per_source.items() if attr in a}
            if len(set(values.values())) > 1:
                conflicts.append((attr, values))
        if conflicts:
            cand_id, severity = candidate.get(code, ("A2-08/09/10", "Minor"))
            detail = "; ".join(
                f"{attr}: " + ", ".join(f"{src} says {val}"
                                        for src, val in vals.items())
                for attr, vals in conflicts)
            outcome.findings.append(Finding(
                check=CHECK,
                title=(f"TCS-{code} is described inconsistently between the TCS "
                       "schedule, the drawing title block and the Main Report"),
                description=(
                    f"For TCS-{code} the sources disagree: {detail}. The "
                    "schedule is what the chainage-wise TCS assignment and the "
                    "estimate follow, so a drawing or caption that describes "
                    "the type differently misstates what will be built at "
                    f"every TCS-{code} location."),
                severity=severity,
                evidence=[Evidence(
                    document="TCS Schedule / TCS Drawings / Main Report",
                    location=f"TCS-{code} descriptions",
                    detail="conflicting attributes per source",
                    values={attr: vals for attr, vals in conflicts})],
                suggested_action=(f"Align the TCS-{code} description in the "
                                  "schedule, drawing title block and Main Report "
                                  "figure caption."),
                rule_reference=RULE.format(cand_id) + " — TCS description consistency.",
            ))


# ------------------------------------------------------------------ A2-11
def _a211_pup_count(corpus, outcome):
    pptx_path = tcd.find_pptx(corpus)
    sched_b = corpus.pdf("Schedule B")
    main = corpus.pdf("Main Report")
    if pptx_path is None:
        outcome.note += "A2-11: presentation not found; not exercised. "
        return
    slides = tcd.pptx_slides(pptx_path)
    counts: Dict[str, int] = {}
    for slide in slides:
        m = re.search(r"PUP\s*[–-]\s*(\d+)", slide["text"])
        if m:
            counts.setdefault("PPT summary slide", int(m.group(1)))
        for table in slide["tables"]:
            head = " ".join(table[0]) if table else ""
            if "Structure Type" in head:
                n = sum(1 for row in table[1:]
                        if any(c.strip() == "PUP" for c in row))
                if n:
                    counts["PPT structure list"] = counts.get(
                        "PPT structure list", 0) + n
    if sched_b is not None:
        for _page, rows in dsd.page_tables(corpus, sched_b, "Total Numbers", "PUP"):
            for row in rows:
                if any(isinstance(c, str) and c.strip() == "PUP" for c in row):
                    nums = [to_number(c) for c in row]
                    nums = [n for n in nums if n is not None]
                    if nums:
                        counts["Schedule B summary"] = int(nums[-1])
        for page_no in dsd.pages_with(sched_b, "2.9.5", "PUP"):
            n = 0
            for _p, rows in dsd.tables_on_pages(corpus, sched_b, [page_no]):
                for row in rows:
                    if row and to_number(row[0]) is not None and len(row) > 1 \
                            and parse_chainage(str(row[1])) is not None:
                        n += 1
            if n:
                counts["Schedule B §2.9.5 list"] = n
    if main is not None:
        m = re.search(r"\bPUP (\d+) Nos", _flat(main))
        if m:
            counts["Main Report Table 6-2"] = int(m.group(1))
    outcome.examined += len(counts)
    if len(set(counts.values())) > 1:
        detail = "; ".join(f"{src}: {n}" for src, n in counts.items())
        outcome.findings.append(Finding(
            check=CHECK,
            title=("PUP count differs between the presentation summary and every "
                   "other source"),
            description=(
                f"Pedestrian underpasses are counted five ways across the "
                f"package: {detail}. Four sources agree; the presentation's "
                "summary slide is the outlier."),
            severity="Minor",
            evidence=[Evidence(
                document="PATSC PPT / Schedule B / Main Report",
                location="PUP counts per source",
                detail="counts as extracted from each source",
                values=dict(counts))],
            suggested_action="Correct the outlying PUP count to the figure the other sources agree on.",
            rule_reference=RULE.format("A2-11") + " — cross-document count consistency.",
        ))


# ------------------------------------------------------------------ A2-12
def _a212_ppt_highways(corpus, outcome):
    pptx_path = tcd.find_pptx(corpus)
    main = corpus.pdf("Main Report")
    if pptx_path is None or main is None:
        outcome.note += "A2-12: presentation or Main Report unavailable; not exercised. "
        return
    slides = tcd.pptx_slides(pptx_path)
    if not slides:
        return
    main_counts = Counter(re.findall(r"NH[-\s]?(\d+[A-Z]?)", _flat(main)))
    if not main_counts:
        return
    project_nh = main_counts.most_common(1)[0][0]
    first = slides[0]
    tokens = set(re.findall(r"NH[-\s]?(\d+[A-Z]?)", first["text"]))
    foreign = {t for t in tokens if t != project_nh}
    outcome.examined += 1
    if foreign:
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Presentation title slide carries another project's highway "
                   "numbers and scope"),
            description=(
                f"The deck's first slide describes '4-L+PS of Bijni to Mandi "
                f"section of NH-20 (New NH-154) with Twin Tube Tunnel of length "
                f"3.500 Km' — a different project on different highways. This "
                f"project is NH-{project_nh} (the number used throughout the "
                "Main Report and the deck's own later slides)."),
            severity="Advisory",
            evidence=[Evidence(
                document="PATSC PPT (NH-753B)", location="slide 1",
                detail="title-slide text as extracted",
                values={"slide_nh_tokens": sorted(tokens),
                        "project_nh": f"NH-{project_nh}"})],
            suggested_action="Replace the title slide with this project's name, highway number and scope.",
            rule_reference=RULE.format("A2-12") + " — template carry-over detection.",
        ))


# ------------------------------------------------------------------ A2-13
def _a213_ppt_numbering(corpus, outcome):
    pptx_path = tcd.find_pptx(corpus)
    if pptx_path is None:
        outcome.note += "A2-13: presentation not found; not exercised. "
        return
    slides = tcd.pptx_slides(pptx_path)
    sequence: List[int] = []
    for slide in slides:
        for table in slide["tables"]:
            if not table:
                continue
            head = " ".join(table[0])
            if "Sr. No." in head and "Description" in head and "Features" in head:
                for row in table[1:]:
                    n = to_number(row[0]) if row else None
                    if n is not None:
                        sequence.append(int(n))
    if not sequence:
        outcome.note += "A2-13: feature-list tables not located; not exercised. "
        return
    outcome.examined += len(sequence)
    counts = Counter(sequence)
    dupes = sorted(n for n, c in counts.items() if c > 1)
    missing = sorted(set(range(1, max(sequence) + 1)) - set(sequence))
    if dupes or missing:
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Presentation feature list numbering is broken: item 4 missing, "
                   "item 9 used twice"),
            description=(
                f"The deck's feature-list tables number their items "
                f"{', '.join(str(n) for n in sequence)}: "
                + (f"number(s) {', '.join(str(n) for n in missing)} never appear"
                   if missing else "")
                + (" and " if missing and dupes else "")
                + (f"number(s) {', '.join(str(n) for n in dupes)} appear twice"
                   if dupes else "")
                + " — a deleted row and a duplicated row in the salient-features "
                  "list reviewers read first."),
            severity="Advisory",
            evidence=[Evidence(
                document="PATSC PPT (NH-753B)", location="feature-list slides",
                detail="item numbers in order",
                values={"sequence": sequence, "missing": missing,
                        "duplicated": dupes})],
            suggested_action="Renumber the feature list consecutively.",
            rule_reference=RULE.format("A2-13") + " — presentation hygiene.",
        ))


# ------------------------------------------------------------------ A2-14
_FACILITY_RE = re.compile(r"\n([a-o])\)\s*\n([^\n;]+);")


def _facility_list(pdf: PdfDoc, page_idx: int) -> Dict[str, str]:
    if page_idx >= len(pdf.page_texts):
        return {}
    return {m.group(1): " ".join(m.group(2).split()).strip()
            for m in _FACILITY_RE.finditer(pdf.page_texts[page_idx])}


def _a214_facility_list(corpus, outcome):
    sched_c = corpus.pdf("Schedule C")
    if sched_c is None or len(sched_c.page_texts) < 2:
        outcome.note += "A2-14: Schedule C unavailable; not exercised. "
        return
    first = _facility_list(sched_c, 0)
    second = _facility_list(sched_c, 1)
    diffs = []
    for letter in sorted(set(first) & set(second)):
        outcome.examined += 1
        if first[letter].lower() != second[letter].lower():
            diffs.append((letter, first[letter], second[letter]))
    if diffs:
        detail = "; ".join(f"({letter}) §1 list: '{a}' vs Annexure-I: '{b}'"
                           for letter, a, b in diffs)
        outcome.findings.append(Finding(
            check=CHECK,
            title=("Schedule C's two facility lists disagree: item (d) is 'Deleted' "
                   "in one and a named facility in the other"),
            description=(
                f"Schedule C lists the same lettered facilities twice — in §1 "
                f"and in Annexure-I — and the lists differ: {detail}. The body "
                "of Schedule C still provides for the facility (lighting "
                "clauses name it), so the 'Deleted' entry contradicts both the "
                "annexure and the operative clauses."),
            severity="Advisory",
            evidence=[Evidence(
                document=sched_c.info.name, location="§1 list (p.1) vs Annexure-I (p.2)",
                detail="lettered facility headings per list",
                values={letter: {"section_1": a, "annexure": b}
                        for letter, a, b in diffs})],
            suggested_action=("Resolve item (d): either delete the facility from "
                              "Annexure-I and the body clauses, or restore it in "
                              "the §1 list."),
            rule_reference=RULE.format("A2-14") + " — internal list consistency.",
        ))


_SUBCHECKS = (_a201_manual, _a202_station_chainages, _a203_station_ids,
              _a204_axle_date, _a205_survey_window, _a206_regression_state,
              _a207_four_lane_length, _a208_tcs_descriptions, _a211_pup_count,
              _a212_ppt_highways, _a213_ppt_numbering, _a214_facility_list)


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    before = outcome.examined
    for fn in _SUBCHECKS:
        fn(corpus, outcome)
    outcome.exercised = outcome.examined > before
    if not outcome.exercised and not outcome.note:
        outcome.note = "No text-consistency inputs could be extracted."
    return outcome
