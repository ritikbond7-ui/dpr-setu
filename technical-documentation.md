# DPR-Setu — Technical Documentation

**NHAI Innovation Hackathon 8.0 · Deliverable 4 (technical documentation)**
Team DHT (Ritik Raj, solo) · Companion to the DPR-Setu concept note and the
working prototype (`dpr-setu/`), whose real outputs on the official sample
DPR package are the findings report, dashboard and data file in this
repository (current release: v6).

---

## 1. Architecture

DPR-Setu is a deterministic document-checking pipeline. It contains **no
machine-learning model and makes no network calls**: every check is an
explicit, inspectable rule over values extracted from the DPR documents.
This is a deliberate design choice for appraisal work — a finding an officer
cannot re-derive by hand from the cited page/sheet/row is a finding that
should not exist.

```
DPR package (folder)
      │
      ▼
Ingestion (dprsetu/ingest.py)
  • PDFs → per-page text (PyMuPDF); tables where a check needs them
  • Workbooks → cached values + formula view (openpyxl, read-only)
  • KMZ → coordinate geometry (geographic vs projected auto-detected)
  • Every artefact keeps provenance: file, page, sheet, row
      │
      ▼
Corpus (structured, in-memory)
      │
      ▼
Check suite (dprsetu/checks/) — one module per check family,
each returns findings + a coverage record (exercised? items examined?)
      │
      ▼
Reports (dprsetu/report.py)
  findings.json · findings-report.md · dashboard.html · run-log.txt
```

**Evidence rule (enforced in code):** the `Finding` dataclass refuses to be
constructed with an empty evidence list. Every finding carries severity,
check name, description, at least one evidence item (document, location,
extracted values), a rule reference, and a suggested compliance action.

**Large-file policy:** in the pipeline pass, drawing PDFs above 30 MB (the
sample package contains 373 MB and 294 MB drawing files) are text-sampled
(first 5 + last 2 pages) and the sampling is recorded on the document record
and in the run log — never silently. The deep-check pass then closed that
gap: both giant drawing PDFs were fully text-extracted by streaming, one page
at a time, taking total PDF coverage to **650 of 650 pages (100%)**. What
remains unverified is the drawings' vector geometry itself (see Section 5).

## 2. Validation logic, per check

| # | Check family (module) | Proposal check(s) | Logic |
|---|---|---|---|
| 1 | Package completeness (`completeness`) | Check 1 | Package inventory matched against the document families a DPR of this kind must contain. Core families (main report, Schedules A–D, TCS schedule + drawings, plan & profile, estimate, traffic, pavement, alignment): absence = Major. Supporting families (structure GAD drawings, environmental clearance, land-acquisition plan, geotechnical report, utility plan): absence = Advisory, worded strictly as "not found in the sample package provided". |
| 2 | TCS schedule (`tcs-schedule`) | Check 6 (chainage and length consistency) | 126 segments parsed from the schedule PDF: segment length = To − From; consecutive-segment gaps/overlaps; schedule extent vs the design chainage range; every TCS type used is cross-checked against the drawing set's titles (variants normalised: "TCS-7 (A)" ≡ TCS-7A) and vice versa. |
| 3 | BOQ–drawing reconciliation (`boq-drawing-reconciliation`) | Check 2 | Quantities that genuinely appear in both a drawing/schedule and the estimate workbook are compared: TCS type lengths (issued TCS Schedule PDF vs the workbook 'Lane Configuration' sheet the measurement formulas actually use) and pavement layer thicknesses (TCS drawing set vs workbook). On the sample package: 20/20 type lengths and 4/4 thicknesses agree; the check additionally surfaced a stale in-workbook 'TCS Schedule' sheet that does not describe this project (Advisory). Furniture quantities are not compared — the furniture drawing's pages carry chainage strip plans, not quantity tables (documented in the run log; the deep-check pass's full extraction of all 58 pages confirmed no quantity tables are present). |
| 4 | Estimate arithmetic (`estimate-arithmetic`) | Check 3 | For every abstract sheet: each line with quantity, rate and amount is recomputed (quantity × rate) and compared (tolerance: max(Rs. 1, 0.05%)); the sum of line amounts is compared with the stated "Total Rs."; "Say Rs." is compared with the total. The stated total is taken as the Total-row value closest to the sum of the items (abstracts can carry intermediate totals). Items whose amount is a formula *without a cached value* are counted unverifiable, never flagged. Column-number rows ("1\|2\|3…") and multi-section sheets are handled explicitly. |
| 5 | RECAP consistency (`recap-consistency`) | Check 4 (with Check 3 arithmetic applied to the RECAP's own build-up) | Layer 1: each RECAP sub-estimate line is matched to the abstract sheet(s) declaring that sub-estimate number (string keys — 9A and 9B are different bridges) and totals are compared. Layer 2: the RECAP's own arithmetic is recomputed from its **current Amount (Rs.) column** (identified from the header row — the sheets also carry Old Amount / Diff columns from earlier revisions, which are never read as current): sum of sub-estimates vs Total Civil Cost; Labour Cess = 1% of civil cost; (A) = civil + cess + utility; GST = 18% of (A); and the final Total Project Cost is tested against the formula printed in its own label — if the amount equals the labelled sum minus exactly one component, that is reported with both computations. |
| 6 | Workbook hygiene (`workbook-hygiene`) | Check 12 (duplicate / double-count detection; duplicate declarations, duplicate serials and RECAP numbering gaps) | Spreadsheet error literals (#REF!, #VALUE!, #N/A …) per sheet — individually Minor in cost-critical sheets (abstracts, RECAPs, TCS sheet), grouped Advisory elsewhere; duplicate sub-estimate declarations with different totals; duplicate item serial numbers within an abstract; gaps in RECAP sub-estimate numbering. |
| 7 | Alignment validation (`alignment-validation`) | Check 8, in indicative/advisory form (standards-parameter screening; also alignment geometry supporting Check 6) | Horizontal curve report: element continuity, element length arithmetic, radius vs ruling minimum R = V²/(127·(e+f)), e = 0.07, f = 0.15. Vertical curves: K values grouped against the commonly used IRC design-table minima (100 km/h: crest 135 / sag 51; 80: 77/30; 65: 47/20; 50: 24/12) and reported as grouped **Advisory** verification lists — a lower K can be legitimate (intermediate sight distance, design exception), so the check lists exactly which PVIs to verify rather than asserting violations. KMZ: every polyline measured; the export proved to be a CAD dump (10,317 blocks) with no identifiable single centreline, which is reported as a coverage note, not a finding. |
| 8 | Structure inventory (`structure-inventory`) | Check 7 | Schedule A's summary counts (p.10: major bridges 1, minor bridges 20, box culverts 21, pipe culverts 69, …) compared with counts extracted from Schedule B's tables. Because the two schedules present the inventory in different forms, mismatches are Advisory prompts for manual verification, with the extraction method stated. |
| 9 | Headline cross-check (`headline-cross-check`) | Checks 6 and 11 (headline length/cost statements vs the documents' own totals) | Project-length statements (≥ 50 km only, so district splits are excluded) and any stated total project cost in the report prose, compared with the computed design length and the RECAP total. If no cost figure is extractable, the comparison records itself as not exercised. |
| 10 | Headline parameter sweep (`headline-parameter-sweep`) | Check 11 (internal table consistency; also cross-document parameter agreement supporting Checks 6 and 7) | Headline parameters — cost figures, design traffic (MSA), subgrade CBR, carriageway/service-road crust compositions, existing structure counts, traffic-station ADT/PCU — are extracted from every document that states them (Main Report, Traffic Report, Pavement Design Report, Schedules, TCS drawings, estimate) and compared pairwise. On the sample package the sweep produced 3 findings (including a Main Report internal table-vs-table structure-count conflict and a 2 m design-length discrepancy) and recorded 7 multi-document agreements (costs 3/3, 75 MSA, CBR 10%, both crust compositions, structure counts, ADT/PCU at both stations). |
| 11 | Signature/seal detection (`signature-seal-detection`) | Check 9 | The text layer of **all pages of every fully extracted PDF** is searched for signature-block markers, and embedded digital-signature flags are read. The 2 text-sampled drawing PDFs are excluded from this search and that exclusion is disclosed. Documents with no detectable signature evidence are reported as Advisory, worded strictly as "no signature block detectable in text layer — may be a scanned stamp; manual verification advised". On the sample package: 9 of 11 PDFs flagged; the 2 giant drawing PDFs were excluded from this search in the pipeline pass and that exclusion is disclosed (their full text, extracted in the deep-check pass, was not signature-screened). |

### 2.1 The six deep checks

The deep-check pass added six deep checks, run as specialist passes over the fully
extracted corpus (19 check modules in total, reported through the 13
families above where they belong):

| Deep check | What it re-performed |
|---|---|
| Drawings coverage (`drawings-coverage`) | Full streaming extraction of the Plan & Profile (83 pp) and Road Furniture (58 pp) PDFs; chainage continuity Ch. 116+670–172+900 verified with no gap; 239 HIP blocks extracted, 98 unique HIP radii cross-checked against the Curve Reports workbook — 98/98 agree |
| Workbook forensics (`workbook-forensics`) | All 154,858 cells of the Cost Estimate workbook scanned; 84,287 formulas recalculated in LibreOffice (zero stale cached values); hidden sheets (42 of 74), hard-coded totals inside formulas, and external links inventoried |
| Structures deep check (`structures-deep-check`) | Schedule A / Schedule B structure populations re-derived list by list; Schedule B lists reconciled entry by entry against Main Report Table 6-8 |
| Traffic & pavement recomputation (`traffic-pavement-recomputation`) | MSA projection and vehicle damage factors recomputed from the project's own survey inputs; adopted 75 MSA not reproducible (67.30 MSA for 20 years; 72.72 MSA through 2048) |
| Alignment recomputation (`alignment-recomputation`) | All 343 horizontal alignment elements, 130 vertical curves and 100 superelevation groups recomputed from the Curve Reports workbook |
| Financial recomputation (`financial-recomputation`) | The full money chain re-added line by line: sub-estimates → RECAP (HAM) and RECAP (EPC) (all 17 RECAP lines traced in both modes) → Main Report Tables 10-1 and 14-1; corrected Total Project Cost (HAM) Rs. 1,256.67 crore (Section 3) |

No check family maps to proposal Check 10 (clearance and annexure
cross-check) or to a standalone Check 5 (report–drawing parameter
agreement); see the closing paragraph of this section for their status.

Checks 2 and 9 are implemented in the prototype in the text-layer forms
described above; their full vector-drawing / scanned-image forms remain
Phase-1 work (Section 6). Of the 12 concept-note checks, 10 are exercised
by the prototype's 13 reporting families (19 check modules with the deep-check pass's
deep checks); Check 10 (clearance cross-check) is
not implemented as a cross-check — only the completeness check's
document-presence observation touches the topic; Check 8 runs in
indicative/advisory form. The prototype makes no claim otherwise.
Findings carry a `clause_ref` to the governing IRC/MoRTH provision wherever
the verified clause map (research annex) provides one; families with no
citable clause (RECAP reconciliation, workbook hygiene, estimate arithmetic,
signature detection) carry `clause_ref: null` — no clause is ever inferred.

## 3. Measured performance on the official sample package

Real runs, 8 Dec 2026, on the NHAI sample DPR (NH-753B, 4-laning,
GJ/MH Border–Netrang; design length 56.230 km; printed total project cost
Rs. 1,252.58 crore — corrected Rs. 1,256.67 crore, see below). Command:
`python3 run.py --data <package> --out <out>` on a small shared VM
(1.5 vCPU) that was simultaneously busy; a dedicated machine will be faster.
The v4 figures combine the pipeline run (3,709 items) with the deep-check pass's exhaustive coverage.

| Metric | Measured |
|---|---|
| Documents parsed | 15 (11 PDF, 2 XLSX, 1 KMZ, 1 PPTX inventoried) |
| PDF pages covered | **650 of 650 (100%)** — pipeline pass text-samples the 2 large drawing PDFs (7 of 83 and 7 of 58 pages, flagged); the deep-check pass fully extracted both |
| Workbook sheets parsed | 84 (74 estimate + 10 curve reports) |
| Items examined across all checks (pipeline) | 3,709 |
| — of which: TCS segments / pairs | 126 segments, 271 segment checks |
| — alignment elements & PVIs | 816 |
| — workbook hygiene items | 1,549 |
| — estimate lines verified | 141 |
| — BOQ–drawing comparisons | 77 (20 TCS type lengths, 4 layer thicknesses, sheet-level reconciliation) |
| — headline sweep comparisons | 28 |
| — documents signature-screened | 11 |
| Deep-check coverage | Workbook cells scanned **154,858**; formulas recalculated **84,287** (LibreOffice — zero stale cached values); horizontal alignment elements recomputed **343/343**; vertical curves recomputed **130/130**; superelevation groups checked **100/100**; RECAP lines traced **17 × 2 (HAM + EPC)** |
| Findings (v6) | **99 — Critical 0, Major 15, Minor 50, Advisory 34; 68 distinct root causes** (v5: 95; v4.1: 91; v4: 102; v3: 74 — the review pass settled two open verifications against source, merged one pair, applied a written severity rubric, corrected three IRC:37 clause numbers and added five new findings; the final pass added the tolerance redesign, the completed drawing-side inventory, the finished quantity recompute (+4 findings, F-096–F-099) and the cost-chain chart; v5 → v6 mapping is append-only, in the validation notes) |
| Checks exercised | 13 reporting families / 19 check modules (including the six deep checks, Section 2.1). Of the 12 concept-note checks, 10 are exercised by the prototype; Check 10 (clearance cross-check) is not implemented as a cross-check — only the completeness check's document-presence observation touches the topic; Check 8 runs in indicative/advisory form |
| Wall-clock run time | Pipeline pass 176.6 s on the shared VM (ingestion-dominated; checks themselves are seconds); the deep-check pass ran as separate specialist passes |

### Example findings (v6, from `round6/v6-run/findings.json`)

1. **Major — Utility Shifting booked on a hard-coded figure (F-063, new in
   v4).** RECAP books Utility Shifting from a hard-coded Rs. 50 crore inside
   the formula (`=500000000/1.18`), while the workbook's own UTILITY sheet
   totals Rs. 10.00 crore — a gap of Rs. 32.37 crore on the (A) base.
2. **Major — Hidden duplicate sheet (F-064, new in v4).** The hidden,
   misspelled sheet 'Grade Seperator' totals Rs. 415.70 crore, against the
   live 'Grade Separator' sheet feeding RECAP at Rs. 66.77 crore.
3. **Major — Design traffic not reproducible (F-076, new in v4).** The
   adopted 75 MSA recomputes to 67.30 MSA for a 20-year design life (72.72
   MSA through 2048) from the project's own inputs; Main Report Table 4-6
   itself states 72.72 MSA.
4. **Major — Wrong financing base; corrected headline (F-036).** RECAP (HAM)
   computes Financing Cost and IDC on Total Civil Cost, not on the labelled
   Debt = 70% of (A) (combined understatement Rs. 4,09,27,800.66). Correcting
   it restates the Total Project Cost (HAM): **Rs. 1,256.67 crore**, against
   the printed Rs. 1,252.58 crore.
5. **Major — Sub-estimate numbering collision (F-007/F-010/F-023 — one root
   cause, three findings).** RECAP carries Rs. 1,27,23,848.00 for Sub
   Estimate No. 12, which equals the 'ABS Breast Wall' abstract total — but
   that sheet declares Sub Estimate No. 11, a number 'ABS Toe Wall' also
   declares; the abstract that declares No. 12 ('ABS Retaining',
   Rs. 58,20,86,314.70) is booked nowhere in the RECAP.
6. **Major — Final total label (F-009).** "The final row is labelled 'Total
   Project Cost (B+C+D+E)' = Rs. 22,44,19,78,937.60, but the amount printed
   is Rs. 12,52,58,10,372.64, which equals C+D+E." Evidence: RECAP (HAM)
   row 45.
7. **Major — Two design speeds (F-083, new in v4).** The Curve Reports
   workbook states two different design speeds for 29 vertical-curve PVIs;
   for 16 of them the K-value adequacy verdict flips with the speed used.
8. **Minor — Structure count, three-way conflict (F-032).** Schedule A's
   summary (p.10) states 20 existing minor bridges; the Main Report (p.11)
   states 21; and Schedule A's own minor-bridge list (p.7) enumerates 21
   entries — the Schedule A summary is the odd one out.
9. **Major — Rigid-section GSB billed twice (F-096, new in the final pass).** The
   TCS-13A/13B GSB rows (3,360 cum) sit inside Abs-MCW(RE) item 8's block
   total and are booked again as item 15 — Rs. 60,78,408 priced twice.
10. **Major — Service-road U-Turn quantities never abstracted (F-097, new
    in the final pass).** In Mes-SR(RE) items 7, 10 and 12 the Total formulas' SUM
    ranges end one row before the U-Turn row; Rs. 1,51,10,565 of measured
    GSB, WMM and tack coat never reaches Abs-SR(RE).

Equally important, the suite **verified as consistent**: all 141 estimate
line amounts and abstract totals that could be read; the RECAP build-up
(civil cost = sum of 17 sub-estimate lines; cess 1%; (A); GST 18%) in both
RECAP (HAM) and RECAP (EPC); all 126 TCS segments (arithmetic, continuity,
full design-range coverage, every type defined in the drawing set); the
horizontal alignment report (continuity, lengths, radii, extent); Schedule
A's stated lengths (56.230 km design / 56.355 km existing) against the
design chainage range; all 20 TCS type lengths and all 4 pavement layer
thicknesses between the issued schedule/drawings and the estimate workbook;
project costs in Main Report Table 14-1 (3/3 figures, Rs. 1,252.58 crore
HAM total as printed — the corrected figure, Rs. 1,256.67 crore, follows
from finding F-036); subgrade CBR 10% across the Main Report, Pavement
Design Report and TCS drawings; both crust compositions; all 98 unique HIP
radii between the drawings and the Curve Reports workbook; Schedule A's and
Schedule B's structure counts *within* each schedule (Schedule A = existing
inventory, Schedule B = proposed works — the v3 cross-schedule comparison,
findings F-034/F-035/F-036 (v3/v4 numbering), were withdrawn in the deep-check pass as non-errors); and
traffic ADT/PCU at both count stations. One nuance is recorded plainly: the
design traffic of 75 MSA is *stated consistently* in the Main Report and the
Pavement Design Report, but it is not *reproducible* from the project's own
projection inputs (F-076) — agreement between documents and correctness of
derivation are different things, and the suite reports them separately.

## 4. How accuracy and performance would be assessed

* **Precision (false-positive control):** every finding is evidence-linked,
  so an officer can confirm or reject it in seconds; the pilot metric is the
  share of findings confirmed on manual verification. During development,
  four successive runs were audited finding-by-finding against the source
  documents and parser false positives (wrong amount column, misread table
  layouts) were eliminated by fixing the extraction rules — the run reported
  here is the audited one. The design target for appraisal use is ≥ 95%
  confirmed findings for Major/Minor severities; Advisory items are
  explicitly framed as verification prompts and measured separately.
* **Recall (coverage):** measured per check as items examined vs items
  present (e.g. 126/126 TCS segments; all abstract lines with cached
  values). Items that cannot be read (formulas without cached values,
  sampled drawing pages) are counted and reported, so coverage is never
  overstated.
* **Performance:** the pipeline pass processes the full sample package in
  176.6 s on a 1.5-vCPU VM; run time is dominated by PDF/workbook ingestion
  and scales roughly linearly with package size. The check phase itself is
  O(items). The deep-check pass ran as separate specialist passes
  (streaming extraction of the giant drawing PDFs, full-workbook
  recalculation in LibreOffice).
* **Independent red team:** 25 findings were independently
  re-verified against the source documents — PASS 20, PARTIAL 5, FAIL 0; all
  five PARTIAL verdicts concerned evidence labelling only and have been
  corrected. The red team also stress-tested the tool: two robustness
  defects it found (RT-04 — a damaged PDF could be silently repaired and
  reported as a full-success run; RT-05 — raw exception text leaking into
  user-facing error messages) were fixed in the code and re-verified, so
  damaged-PDF runs now carry an explicit partial-data warning and error
  messages are plain-language. All 174 code tests pass (149 through the review pass; 25 tolerance-tier tests added in the final pass).
* **Regression method:** the sample package's audited findings form a golden
  set — any parser change must reproduce them (or produce a documented,
  manually verified difference) before release.

### External-review validation (measured, 8 Dec 2026)

- **Seeded-defect test:** 39 known defects injected into copies of the sample package (originals verified untouched). Coded-pipeline recall 10/39 = 25.6% overall; 9/22 = 40.9% in the defect classes the checks are designed to catch; 2 false positives, both LibreOffice recalculation variance, none from check logic. Exposed limits: the money-reconciliation tolerance (max(Rs. 2, 0.05%)) swallows crore-scale digit swaps, and the hard-coded-constant pattern had zero recall in the coded pipeline — it is now shipped as code (`dprsetu/formula_patterns.py`, 10 tests).
- **Rules register:** 68 rules — 34 generic (portable to any DPR in the same MoRTH/IRC formats), 34 package-specific. No second real DPR was available; portability claims are limited accordingly.
- **Clause audit:** 10 distinct cited clause entries — 7 verified against primary text, 2 verified after correction (IRC:37 design period Cl. 4.3, VDF Cl. 4.4, reliability §3.7), 1 secondary-only (MoRTH Cl. 305.8, flagged wherever cited).
- **Reproducibility:** full pipeline runtime 175.7 s on the original package (v5 code) and 180.6 s with the v6 code, whose output on the real package is finding-for-finding identical to the review-pass pipeline run (zero deltas from the tolerance tightening); SHA-256 manifest of all 15 inputs recorded in the findings report (Appendix C); report and dashboard are both generated from the single frozen `findings.json`, and the report builder refuses to run if any finding has an empty action or rule field.
- **Methodology, stated plainly:** in the deep-check passes, an AI model proposes candidate findings; deterministic code verifies each candidate against the source documents before admission; the officer decides. No finding rests on a language model's say-so.

### Final verification & completion (measured, 8 Dec 2026)

- **Tolerance redesign:** the single loose money band (max(Rs. 2, 0.05%)) was replaced by tiered comparison — Tier 1 exact-expectation (Rs. 2, no relative term) for same-number recomputations, Tier 2 rounding-chain with the documented absolute allowances (Rs. 100–Rs. 1,000) now actually binding — plus a digit-relation classifier (transposition / substitution / permutation on paise digit strings) that only annotates mismatches the tier band has already rejected. Deep-sweep C1 was deliberately left loose (print rounding is a genuine rounding chain). 25 new tests; suite total **174, all passing**, no existing test adjusted.
- **Seeded-defect re-run (identical 39-defect manifest):** caught **13/39 = 33.3%** (review pass: 10/39 = 25.6%); designed-to-catch class **12/22 = 54.5%** (was 9/22 = 40.9%); money digit-swap class **3/10** (was 0/10 — SD-04, SD-05, SD-22, all Tier-1 sites, two with the transposition annotation); false positives **2, the same two as the review pass, both LibreOffice recalculation variance, 0 from check logic**. Honest limit: the remaining predicted money-swap catches (SD-01/02/06/27/28) did not materialise because the LibreOffice recalculation that injection requires destroys the comparison's other side (abstract totals/rate cells become unparseable in both test arms); SD-03's abstract total does not parse even on the originals (parse-mapping gap). The seeded test therefore cannot credit those catches, and they are not claimed.
- **C1 drawing-side inventory (limitation lifted):** the Plan & Profile structure-detail tables (rotated strips the text layer interleaves) were rasterised and OCR-read, cross-checked by an independent spatial text-layer pass: **249 structures inventoried; 180 of 181 Schedule B entries located in the drawings (149/149 headline classes)**, every located entry agreeing on chainage (±10 m) and class; all seven apparent discrepancies disproved on double verification. Residual: minor bridge 135+100 sits in a tilted table that defeated both passes (extraction limit, not evidence of omission); one existing retained bridge at Ch. 162+850 is recorded as an observation, not a finding.
- **C2 remainder (quantity recompute):** schedule-only theoretical volumes reproduce the MCW abstracts exactly at net length (11 of 13 components reconcile on their documented basis); service-road theoretical volumes reconcile exactly for both rigid layers and 12 of 15 Mes→abstract items reconcile exactly. Four new findings (F-096–F-099) and per-layer Rs. quantification of the F-091 length gap (appended to that finding's evidence).

## 5. Limitations (honest)

1. Drawing PDFs > 30 MB are text-sampled by the pipeline pass; the deep-check pass
   deep-check pass fully text-extracted both (650/650 pages), but the drawings'
   *vector geometry* (carriageway geometry, sign pictograms and symbols) is
   still not machine-verified — only text labels are. Toll fee amounts on
   the Road Furniture toll boards are not in the text layer (headers and
   vehicle classes extract; no rupee values do), so fee correctness remains
   unverified and is recorded as unverified, not as a finding. Check 9
   cannot detect scanned-image signatures or physical seals — its findings
   are worded as verification prompts for that reason.
2. Workbook values are the file's *cached* values; a workbook saved by a
   tool that does not refresh cached values can hide amounts (counted as
   unverifiable, never flagged). The the deep-check pass recalculation of all 84,287
   formulas in LibreOffice found zero stale cached values in this package,
   which closes the concern for this package only.
3. Within the estimate abstracts, quantity × rate was re-performed on the
   141 pipeline-verified items, not line by line across every abstract; the
   deep-check pass instead recalculated every workbook formula and traced every
   RECAP line. Three v3 findings (numbered F-034, F-035, F-036 in v3/v4) were withdrawn in
   the deep-check pass as non-errors (Schedule A = existing inventory vs Schedule B =
   proposed works); the withdrawals and their reasons are recorded in
   `findings.json` and in the report's limitations, not hidden.
4. Schedule B structure counting is table-extraction based; the deep-check pass
   structures deep check re-derived the lists entry by entry, but residual
   extraction risk is why cross-document structure prompts stay at the
   severity the evidence supports, with the method stated.
5. IRC K-value minima are the commonly used design-table values; the
   applicable code edition and design exceptions are the officer's to
   confirm. Radius screening uses the ruling-minimum formula only.
6. The KMZ in the sample package is a CAD entity dump; no centreline could
   be identified reliably, so no geometric finding is asserted.
7. Parsers are calibrated to this consultant's formats. Other consultants'
   templates will need parser calibration — the architecture (provenance-
   carrying corpus + per-check modules) is built for exactly that.

## 6. Further development

* Full vector-drawing ingestion (plan & profile, GADs) deepening Check 2 to
  all drawing quantities; OCR for scanned volumes so Check 9 covers
  scanned signature pages.
* A standards knowledge layer (IRC/MoRTH clauses — the verified clause map
  already powers `clause_ref` on six check families) extended so Check 8
  cites clause numbers, and clearance cross-checks (Check 10) read the
  clearance letters themselves.
* Server-side officer disposition workflow (the prototype dashboard already
  records dispositions and remarks locally in the officer's browser and
  exports a consultant Observation Sheet; Phase 1 adds authenticated,
  multi-officer recording — accept / return to consultant / waive with
  reason) feeding a per-consultant quality record.
* Parser calibration packs per consultant template family, with the golden-
  set regression method of Section 4 applied to each.
* Performance: streaming ingestion and per-document parallelism (the current
  prototype is deliberately sequential).

---

*Sample DPR data © NHAI / its consultants, used only for this hackathon as
permitted by the notice; this document quotes only derived findings with
document references, as the notice requires.*
