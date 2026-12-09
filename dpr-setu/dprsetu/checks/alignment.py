"""Check: alignment data validation (proposal Checks 6/8 applied to the
alignment deliverables).

Three deterministic validations over the consultant's Curve Reports workbook
and the alignment KMZ:

* **Horizontal curves (HCR sheet)** — element station continuity and element
  length arithmetic; curve radius against the ruling minimum radius for the
  element's design speed, R = V^2 / (127 * (e + f)) with e = 0.07, f = 0.15.
* **Vertical curves (Profile Check sheet)** — K values against the commonly
  used IRC design-table minima (crest K from stopping sight distance; sag K
  from headlight sight distance). These are reported grouped, as Advisory:
  a K below the table value can be legitimate (intermediate sight distance,
  design exception), so the officer verifies — the check's job is to list
  exactly which PVIs to look at.
* **KMZ geometry** — the file is a CAD export with thousands of entities.
  The check measures every polyline (geodesic for lon/lat data, planar for
  projected data) and reports the longest and the one closest to the design
  length in the run note; it raises a finding only if a plausible centreline
  candidate deviates from the design length by more than 5%.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..common import parse_chainage, to_number
from ..model import CheckOutcome, Evidence, Finding
from .xcheck_data import design_chainage_range

if TYPE_CHECKING:  # annotation only; avoids a runtime import cycle
    from ..ingest import Corpus

CHECK = "alignment-validation"
WB_HINT = "Curve Reports"

# Commonly used IRC design-table minimum K values (crest, sag) by speed.
_K_TABLE = {100: (135.0, 51.0), 80: (77.0, 30.0), 65: (47.0, 20.0), 50: (24.0, 12.0)}


def _sheet(corpus, *hints):
    for wb_name, wb in corpus.workbooks.items():
        if any(h.lower() in wb_name.lower() for h in hints):
            for name, rows in wb.sheets.items():
                yield wb_name, name, rows


def _parse_hcr(corpus):
    """HCR sheet layout (verified against the sample workbook):
    col 0 Sr, col 7 Radius ('8696.348m'), col 9 Start Station, col 10 End
    Station, col 12 Design Speed ('100 km/h'), col 15 Type, col 16 Length."""
    elements = []
    for wb_name, name, rows in _sheet(corpus, WB_HINT):
        if not name.strip().upper().startswith("HCR") or "DATA" in name.upper():
            continue
        blank_run = 0
        for r, row in enumerate(rows):
            sr = to_number(row[0]) if row else None
            if sr is None:
                blank_run += 1
                if elements and blank_run > 60:
                    break
                continue
            blank_run = 0
            start = parse_chainage(row[9]) if len(row) > 9 else None
            end = parse_chainage(row[10]) if len(row) > 10 else None
            radius = to_number(row[7]) if len(row) > 7 else None
            speed = to_number(row[12]) if len(row) > 12 else None
            etype = str(row[15]) if len(row) > 15 and isinstance(row[15], str) else ""
            length = to_number(row[16]) if len(row) > 16 else None
            if start is not None and end is not None:
                elements.append({"row": r + 1, "sr": sr, "start": start, "end": end,
                                 "radius": radius, "speed": speed, "type": etype,
                                 "length": length, "sheet": name, "wb": wb_name})
    elements.sort(key=lambda e: e["start"])
    return elements


def _ruling_min_radius(speed_kmph: float) -> float:
    return speed_kmph ** 2 / (127.0 * (0.07 + 0.15))


def _check_hcr(corpus, outcome: CheckOutcome):
    elements = _parse_hcr(corpus)
    if not elements:
        return elements
    outcome.exercised = True
    for el in elements:
        outcome.examined += 1
        if el["length"] is not None and abs((el["end"] - el["start"]) - el["length"]) > 1.0:
            outcome.findings.append(Finding(
                check=CHECK,
                title=f"Alignment element length mismatch — element {int(el['sr'])}",
                description=(f"Element {int(el['sr'])} ({el['type']}) runs {el['start']:,.2f} to "
                             f"{el['end']:,.2f} ({el['end'] - el['start']:,.2f} m) but its stated "
                             f"length is {el['length']:,.2f} m."),
                severity="Minor",
                evidence=[Evidence(document=el["wb"], location=f"sheet '{el['sheet']}', row {el['row']}",
                                   detail=f"element {int(el['sr'])}",
                                   values={"start_m": el["start"], "end_m": el["end"],
                                           "stated_length_m": el["length"]})],
                suggested_action="Correct the element length or its station limits in the alignment report.",
                rule_reference="Chainage / length consistency (proposal Check 6).",
            ))
        if el["radius"] and el["speed"]:
            r_min = _ruling_min_radius(el["speed"])
            if 0 < el["radius"] < r_min * 0.98:
                outcome.findings.append(Finding(
                    check=CHECK,
                    title=f"Curve radius below ruling minimum — element {int(el['sr'])}",
                    description=(f"Element {int(el['sr'])} has radius {el['radius']:,.1f} m at a "
                                 f"design speed of {el['speed']:.0f} km/h. The ruling minimum "
                                 f"radius R = V^2/(127(e+f)) with e=0.07, f=0.15 is {r_min:,.0f} m."),
                    severity="Major",
                    evidence=[Evidence(document=el["wb"], location=f"sheet '{el['sheet']}', row {el['row']}",
                                       detail=f"element {int(el['sr'])}",
                                       values={"radius_m": el["radius"], "design_speed_kmph": el["speed"],
                                               "ruling_min_radius_m": round(r_min, 1)})],
                    suggested_action="Justify the sub-minimum radius with a design exception or revise the alignment.",
                    rule_reference="Standards / design-parameter validation (proposal Check 8, indicative formula).",
                ))
    for prev, cur in zip(elements, elements[1:]):
        outcome.examined += 1
        if abs(cur["start"] - prev["end"]) > 1.0:
            outcome.findings.append(Finding(
                check=CHECK,
                title="Station discontinuity in horizontal alignment report",
                description=(f"Element {int(prev['sr'])} ends at {prev['end']:,.2f} but element "
                             f"{int(cur['sr'])} starts at {cur['start']:,.2f}."),
                severity="Minor",
                evidence=[Evidence(document=cur["wb"], location=f"sheet '{cur['sheet']}', rows {prev['row']}/{cur['row']}",
                                   detail="consecutive elements",
                                   values={"previous_end_m": prev["end"], "next_start_m": cur["start"]})],
                suggested_action="Correct the stationing so the alignment elements are continuous.",
                rule_reference="Chainage / length consistency (proposal Check 6).",
            ))
    return elements


def _check_k_values(corpus, outcome: CheckOutcome):
    groups = {}
    for wb_name, name, rows in _sheet(corpus, WB_HINT):
        if "profile" not in name.lower():
            continue
        for r, row in enumerate(rows):
            if len(row) < 12:
                continue
            pvi = to_number(row[0])
            k = to_number(row[5])
            if k is None and len(row) > 8:
                # The Profile Check sheet carries two K columns: a text
                # form (column F) and a numeric form (column I). When the
                # text form is unusable (e.g. a broken formula result),
                # fall back to the numeric column rather than skipping
                # the row entirely.
                k = to_number(row[8])
            curve_type = str(row[9]).strip().lower() if len(row) > 9 and isinstance(row[9], str) else ""
            speed = to_number(row[11]) if len(row) > 11 else None
            if pvi is None or k is None or speed is None or curve_type not in ("crest", "sag"):
                continue
            outcome.examined += 1
            outcome.exercised = True
            band = min(_K_TABLE, key=lambda s: abs(s - speed))
            if abs(band - speed) > 10:
                continue
            minimum = _K_TABLE[band][0] if curve_type == "crest" else _K_TABLE[band][1]
            if k < minimum:
                groups.setdefault((curve_type, band), []).append(
                    {"pvi": int(pvi), "k": k, "row": r + 1, "wb": wb_name, "sheet": name})
    for (curve_type, band), items in sorted(groups.items()):
        minimum = _K_TABLE[band][0] if curve_type == "crest" else _K_TABLE[band][1]
        listing = ", ".join(f"PVI {i['pvi']} (K={i['k']:.1f})" for i in items[:25])
        outcome.findings.append(Finding(
            check=CHECK,
            title=(f"{len(items)} {curve_type} vertical curve(s) with K below the commonly used "
                   f"IRC design-table minimum at {band} km/h"),
            description=(
                f"{len(items)} {curve_type} curve(s) have K below {minimum:.0f}, the commonly used "
                f"IRC design-table minimum K for {band} km/h: {listing}. A lower K can be "
                "legitimate (intermediate sight distance or a documented design exception), so "
                "these are listed for the officer's verification rather than asserted as defects."
            ),
            severity="Advisory",
            evidence=[Evidence(document=items[0]["wb"], location=f"sheet '{items[0]['sheet']}'",
                               detail=f"{curve_type} curves below table K",
                               values={"count": len(items), "indicative_min_k": minimum,
                                       "pvis": [i["pvi"] for i in items[:25]]})],
            suggested_action="Verify each listed PVI against the current IRC code and the design-exception register, if any.",
            rule_reference="Standards / design-parameter validation (indicative IRC design-table K values).",
        ))


def _check_kmz(corpus, outcome: CheckOutcome, design):
    kmz = next((k for k in corpus.kmz_geometries), None)
    if kmz is None or design is None:
        return
    design_len = design[1] - design[0]
    lines = kmz["line_lengths_m"]
    candidates = [l for l in lines if l > 1000]
    if not candidates:
        outcome.note += "KMZ contains no polyline longer than 1 km. "
        return
    longest = max(lines)
    closest = min(candidates, key=lambda l: abs(l - design_len))
    outcome.note += (f"KMZ geometry ({kmz['coordinate_system']}): {kmz['blocks']} coordinate "
                     f"blocks; longest polyline {longest:,.0f} m; polyline closest to the design "
                     f"length measures {closest:,.0f} m vs design {design_len:,.0f} m. ")
    if abs(closest - design_len) <= 0.25 * design_len and abs(closest - design_len) > 0.05 * design_len:
        outcome.findings.append(Finding(
            check=CHECK,
            title="KMZ centreline length deviates from the design length",
            description=(f"The KMZ polyline closest to the design length measures "
                         f"{closest:,.0f} m against a design length of {design_len:,.0f} m "
                         f"({100 * (closest - design_len) / design_len:+.1f}%)."),
            severity="Advisory",
            evidence=[Evidence(document="Alignment KMZ", location="geometry",
                               detail="closest polyline",
                               values={"kmz_length_m": round(closest, 1), "design_length_m": design_len})],
            suggested_action="Verify the KMZ centreline against the design chainage range.",
            rule_reference="Chainage / length consistency (proposal Check 6).",
        ))


def run(corpus: Corpus) -> CheckOutcome:
    outcome = CheckOutcome(check=CHECK, exercised=False)
    elements = _check_hcr(corpus, outcome)
    _check_k_values(corpus, outcome)
    design = design_chainage_range(corpus)
    if elements and design:
        outcome.examined += 1
        first, last = elements[0], elements[-1]
        if abs(first["start"] - design[0]) > 5 or abs(last["end"] - design[1]) > 5:
            outcome.findings.append(Finding(
                check=CHECK,
                title="Alignment report stations do not span the design chainage range",
                description=(f"The horizontal alignment report runs {first['start']:,.0f} to "
                             f"{last['end']:,.2f}, while the design chainage range is "
                             f"{design[0]:,.0f} to {design[1]:,.0f}."),
                severity="Major",
                evidence=[Evidence(document=first["wb"], location=f"sheet '{first['sheet']}', first / last elements",
                                   detail="alignment extent",
                                   values={"alignment_start": first["start"], "alignment_end": last["end"],
                                           "design_start": design[0], "design_to": design[1]})],
                suggested_action="Reconcile the alignment report's extent with the design chainage range.",
                rule_reference="Chainage / length consistency (proposal Check 6).",
            ))
    _check_kmz(corpus, outcome, design)
    return outcome
