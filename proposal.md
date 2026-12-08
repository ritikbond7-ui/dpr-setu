# DPR-Setu: AI-Enabled Automated Checking for Detailed Project Report (DPR) Appraisal

**Submission to:** NHAI Innovation Hackathon 8.0
**Challenge:** Innovative, AI-enabled solutions for automating the checks involved in reviewing and validating Detailed Project Reports (DPRs) for National Highway projects, to improve the efficiency, consistency and traceability of DPR appraisal.

**Proposer / Team:** Team DHT
**Lead Proposer:** Ritik Raj — B.Tech, Computer Science & Information Technology (Semester 3), GL Bajaj Institute of Technology and Management, Greater Noida

**Submission date:** December 2026 (submission window closing 14 December 2026, 11:00 AM IST)

---

## 1. Problem Understanding

A Detailed Project Report is the single most consequential document in a National Highway project's life. It carries the alignment, the geometric and structural design, the quantities, the cost estimate, the environmental and social clearances, and the justification on which hundreds of crores of public money are sanctioned. Before a DPR can be approved, it must be appraised — checked, line by line and drawing by drawing, against NHAI requirements, Indian Roads Congress (IRC) codes, and internal consistency across its own volumes.

Today, that appraisal is overwhelmingly manual, and it shows four structural problems:

1. **Time.** A DPR runs to thousands of pages across multiple volumes — feasibility and design reports, General Arrangement Drawings (GADs), cross-sections, Bills of Quantities (BOQ), cost estimates, and clearance documents. A thorough manual first pass takes weeks of officer and consultant time, and queues of DPRs wait for that attention.
2. **Inconsistency.** What gets checked, and how strictly, depends on the individual reviewer. The same class of error — a quantity that does not match between the BOQ and the drawings, an estimate line whose arithmetic is wrong, a missing mandatory annexure — can be caught in one appraisal and pass silently in another.
3. **Cross-document errors are the hardest to catch manually.** A DPR is not one document but a family of documents that must agree with each other. Manually reconciling every quantity, chainage, and figure across the report text, the drawings, the BOQ and the estimate is exactly the kind of exhaustive, repetitive cross-referencing that humans are worst at sustaining over thousands of pages — and where consequential errors hide.
4. **Weak traceability.** When a finding is raised, it is often recorded as a general observation. Months later, it is difficult to reconstruct *which* page, table or drawing a finding referred to, whether it was resolved, and who cleared it. The audit trail of the appraisal itself is fragile.

The cost of a missed check is not abstract: it surfaces later as revised estimates, change-of-scope disputes, construction-stage redesign, arbitration, and delay — all far more expensive than catching the discrepancy at the appraisal desk.

**The opportunity:** the majority of first-pass DPR checks are systematic and verifiable — completeness against a checklist, arithmetic, cross-document agreement, presence of mandatory documents and signatures, validity of standards references, and agreement between drawings and tabulated parameters. These are precisely the checks that document AI, computer vision and a deterministic rules engine can perform exhaustively, consistently, and with evidence attached to every finding — leaving the human officer to do what only the officer can do: judge, decide, and take responsibility.

---

## 2. Proposed Solution — DPR-Setu

**DPR-Setu** is an AI-assisted DPR appraisal system that performs an automated, evidence-linked first-pass check of a complete DPR and presents the results to the reviewing officer as a structured findings dashboard.

The name is deliberate: *Setu* (सेतु, "bridge") is what a DPR is meant to become — and DPR-Setu bridges the gap between a thousand-page submission and a confident, traceable appraisal decision.

**Design principle — AI assists, the officer decides.** DPR-Setu does not approve or reject anything. It checks, flags, and proves. Every output is a *finding with evidence*, and the final decision on every finding remains with the human officer. This is essential for a government appraisal process, and the system is designed around it from the first screen to the audit log.

### 2.1 How it works — the workflow

1. **Upload.** The DPR is uploaded as submitted — PDF volumes, drawings, BOQ/estimate spreadsheets, and clearance documents. No re-formatting is demanded of the DPR consultant.
2. **Ingestion and structuring.** Each document is OCR-processed and parsed section-wise. The system builds a structured model of the DPR: chapters, tables, quantities, chainages, structures, estimate line items, annexures, and drawing parameters.
3. **Automated first-pass checks.** The checks engine (Section 3) runs completeness, consistency, arithmetic, standards and drawing checks across the entire submission — exhaustively, in hours rather than weeks.
4. **Findings dashboard.** The officer sees only what needs human attention: each finding with its severity, the exact evidence (document, page, section, table or drawing reference), the rule or standard it was checked against, and the conflicting values side by side.
5. **Officer review and disposition (full system — Phase 1).** The officer accepts, rejects, or seeks clarification on each finding. Every disposition is recorded — who, when, and on what basis.
6. **Exportable appraisal note (full system — Phase 1).** The system generates a draft appraisal note from the reviewed findings, with the complete audit trail attached, ready for the officer's signature and the file.

> **Phase marker — vision vs. Phase-0 prototype reality:** Steps 1–4 describe what the Phase-0 prototype does today: it ingests the package as submitted, runs the automated checks, and produces the evidence-linked findings worklist (dashboard, JSON, Markdown report and run log). Steps 5–6 describe the **full-system vision**. The prototype dashboard already records officer dispositions (Accepted / Returned for correction / Rejected / Clarification sought / Noted, plus a free-text remark — stored locally in the officer's browser) and already generates a consultant Observation Sheet from the reviewed findings; what remains **Phase-1** work (see Section 6 and the technical documentation, Section 6) is the server-side disposition workflow — authenticated multi-officer recording with who/when/basis audit trail — and the signed, exportable draft appraisal note built on it.

### 2.2 What makes it different from a document viewer or a generic chatbot

- It checks **across** documents, not just within one — the BOQ against the drawings, the estimate against the BOQ, the report text against both.
- Its findings are **deterministic where the check is deterministic**: arithmetic and quantity reconciliation are done by a rules engine, not by a language model's opinion. AI is used where judgement-like extraction is needed (parsing unstructured sections, reading drawings), and every AI-extracted value used in a check is shown with its source location so the officer can verify it in one click.
- It is **grounded in the standards**: the checklist and rules are derived from NHAI requirements and IRC codes, and the retrieval layer (RAG) lets the system cite the specific guideline clause behind a finding rather than asserting it.

---

## 3. Key Automated Checks

The checks engine runs the following checks on every submission. This is the concrete core of the proposal — each check is specific, testable, and produces an evidence-linked finding.

| # | Check | What DPR-Setu verifies | Evidence attached |
|---|-------|------------------------|-------------------|
| 1 | **Mandatory document completeness** | All volumes/annexures required for the project category are present (feasibility/design report, GADs, cross-sections, BOQ, estimate, land acquisition plan, environmental/forest/wildlife clearances, utility shifting plan, traffic study) | Submission index vs. requirement checklist; missing items listed by name |
| 2 | **BOQ–drawing quantity reconciliation** | Quantities of major items (earthwork, pavement layers, concrete, steel) in the BOQ agree, within a defined tolerance, with quantities derived from drawings and cross-sections | BOQ line, drawing/cross-section reference, both values, variance % |
| 3 | **Estimate arithmetic verification** | Every estimate line: quantity × rate = amount; sub-totals, totals, contingencies and departmental charges recompute correctly | Line-by-line recomputation sheet; mismatched lines flagged with expected vs. stated value |
| 4 | **BOQ–estimate consistency** | Every BOQ item appears in the estimate with the same quantity and unit; rates are consistent for identical items across packages/sections | Item-wise cross-reference table; orphan or mismatched items flagged |
| 5 | **Report–drawing parameter agreement** | Key design parameters stated in the report text (carriageway width, formation width, design speed, pavement composition, structure lengths/spans) match the values extracted from the GADs and typical cross-section drawings | Report page/section vs. drawing number; conflicting values side by side |
| 6 | **Chainage and length consistency** | Project length, start/end chainages, and section lengths agree across the alignment report, drawings, BOQ and estimate; no gaps or overlaps in chainage ranges | Chainage map across documents; gaps/overlaps highlighted |
| 7 | **Structure inventory consistency** | Every bridge/culvert/underpass listed in the structure schedule appears in the drawings and is priced in the BOQ/estimate — and vice versa | Three-way match table (schedule ↔ drawings ↔ BOQ); unmatched structures flagged |
| 8 | **Standards reference validation** | IRC codes, MoRTH specifications and NHAI circulars cited in the DPR exist, are current (not superseded editions), and are appropriate to the item they are cited for | Citation list with edition/status of each referenced standard |
| 9 | **Missing signature / approval block detection** | Title blocks and certificates on drawings and report volumes carry the required signatures, seals, names and dates of the consultant and proof-checking authority | Drawing/page image reference; missing elements listed per sheet |
| 10 | **Clearance and annexure cross-check** | Clearances claimed in the main report (environment, forest, wildlife, railway/utility approvals) are actually attached as annexures and are in the name of the correct project/stretch | Claim location in report vs. attached document; name/stretch mismatch flagged |
| 11 | **Internal table consistency** | Totals in summary tables equal the sum of their detailed tables (e.g., land requirement summary vs. village-wise schedule; cost summary vs. detailed estimate) | Summary cell vs. recomputed total; variance flagged |
| 12 | **Duplicate / double-count detection** | The same work item, structure or land parcel is not priced twice under different heads or in overlapping chainage ranges | Suspected duplicate pairs with locations in both documents |

Checks 1, 3, 4, 6, 9, 11 and 12 are fully deterministic once extraction is done. Checks 2, 5 and 7 combine computer-vision extraction from drawings with deterministic comparison. Checks 8 and 10 combine document intelligence with a maintained reference database. Every check is configurable: tolerances, mandatory-document lists and severity levels are set by the appraisal authority, not hard-coded by the vendor.

---

## 4. System Architecture

```
                        ┌────────────────────────────────────────────┐
                        │            REVIEWER DASHBOARD               │
                        │  findings • evidence viewer • disposition   │
                        │  draft appraisal note • audit trail         │
                        └───────────────────▲────────────────────────┘
                                            │
                        ┌───────────────────┴────────────────────────┐
                        │           CHECKS ORCHESTRATOR               │
                        │  runs check suite • severity • reporting    │
                        └───────▲───────────────────────▲────────────┘
                                │                       │
              ┌─────────────────┴─────────┐   ┌─────────┴──────────────────┐
              │      RULES ENGINE          │   │   AI / DOCUMENT SERVICES    │
              │ arithmetic • reconciliation│   │ OCR • section parsing       │
              │ completeness • tolerance   │   │ table extraction • RAG over │
              │ checks (deterministic)     │   │ IRC/NHAI guidelines         │
              └─────────────────▲─────────┘   │ CV on drawings: GAD params, │
                                │             │ cross-sections, title blocks│
                                │             └─────────▲──────────────────┘
                                │                       │
                        ┌───────┴───────────────────────┴────────────┐
                        │         STRUCTURED DPR DATA MODEL           │
                        │ documents • sections • tables • quantities  │
                        │ chainages • structures • estimate lines     │
                        │ (every value carries its source location)   │
                        └───────────────────▲────────────────────────┘
                                            │
                        ┌───────────────────┴────────────────────────┐
                        │               INGESTION                     │
                        │ DPR PDFs • drawings • BOQ/estimate sheets   │
                        │ clearance documents • version handling      │
                        └────────────────────────────────────────────┘

        Cross-cutting: role-based access • full audit log • on-prem / VPC
        deployment option • guideline & standards reference database
```

**Technology stack (proposed):**

- **Backend and processing:** Python; document-processing and task-queue infrastructure for large, multi-volume submissions.
- **Document intelligence:** OCR for scanned pages and drawings; layout-aware parsing for section, table and title-block extraction; structured extraction into the DPR data model.
- **AI layer:** Large-language-model-based extraction and summarisation for unstructured sections, with **Retrieval-Augmented Generation (RAG)** over a curated corpus of IRC codes, MoRTH specifications and NHAI circulars — so guideline references in findings are retrieved and cited, not generated from memory.
- **Computer vision:** Drawing analysis to extract key parameters from GADs and typical cross-sections (dimensions, annotations, structure schedules) and to inspect title blocks for signatures/seals.
- **Rules engine:** A separate, deterministic, fully testable module for arithmetic, reconciliation and completeness checks. This separation is a deliberate trust decision: numbers are checked by code, not by a model's judgement.
- **Frontend:** A web dashboard for findings review, evidence viewing and disposition, designed for officers, not engineers.
- **Deployment and security:** DPRs are sensitive government documents. DPR-Setu is designed for deployment **inside NHAI's own infrastructure (on-premises or a government VPC)** so documents need never leave the authority's environment. Role-based access, encryption in transit and at rest, and a complete audit log of every view, finding and disposition are built in, not added later.

---

## 5. Innovation — DPR-Setu vs. the Current Process

| Aspect | Manual appraisal today | With DPR-Setu |
|--------|------------------------|---------------|
| First-pass coverage | Sampled by necessity; reviewer-dependent | Exhaustive: every line, table and drawing in the check suite, every time |
| Cross-document reconciliation | Heroic manual effort; often partial | Automatic across report, drawings, BOQ and estimate |
| Consistency of checking | Varies by reviewer and workload | Identical check suite and tolerances for every DPR |
| Findings | Narrative observations | Structured findings, each linked to its exact evidence |
| Traceability | Difficult to reconstruct later | Complete audit trail: check, evidence, disposition, officer, timestamp |
| Officer time | Spent on mechanical checking | Spent on judgement — only flagged findings need attention |
| Turnaround | Weeks for a first pass | Target: automated first-pass report within hours of upload (see Section 7) |

The innovation is not "using AI" in the abstract. It is the specific combination of (a) a structured data model of the entire DPR in which every value knows its source, (b) a deterministic rules engine for the checks that must be exact, (c) computer vision applied to highway drawings, and (d) an evidence-and-disposition workflow that fits how government appraisal actually works and keeps the officer in command.

---

## 6. Implementation Roadmap

### Phase 0 — Hackathon demonstration (what can be shown now / in the evaluation window)

A working prototype demonstrating the end-to-end idea on a sample DPR package — **built and run on the official NHAI sample DPR (NH-753B): 15 documents parsed, 3,709 items examined by the pipeline, and — after a deep-check pass that read all 650 PDF pages, scanned 154,858 estimate-workbook cells and recalculated 84,287 formulas — 99 evidence-linked findings (0 Critical, 15 Major, 50 Minor, 34 Advisory) — 68 distinct root causes** (see the technical documentation for the full measured run):

- Ingestion of the full sample DPR set (report PDFs, technical schedules, TCS schedule and drawings, the cost-estimate workbook, alignment reports and KMZ geometry).
- Live checks from Section 3 — of the 12 concept-note checks, 10 are exercised by the prototype's 11 check families; Check 10 (clearance cross-check) is not implemented as a cross-check — only the completeness check's document-presence observation touches the topic; Check 8 runs in indicative/advisory form. The checks actually exercised are: mandatory-document completeness (Check 1), BOQ–drawing quantity reconciliation (Check 2, text-layer quantities — 20/20 TCS type lengths and 4/4 pavement thicknesses verified against the estimate workbook), estimate arithmetic verification (Check 3), BOQ–estimate consistency (Check 4), chainage/length consistency (Check 6), structure-inventory comparison (Check 7, advisory-grade), standards-parameter screening (Check 8, in indicative/advisory form), signature/title-block detection (Check 9, text-layer, worded as verification prompts), internal table consistency (Check 11), and duplicate/double-count detection (Check 12) — delivered through the prototype's 11 check families, including a TCS-schedule validation family and a cross-document headline-parameter sweep (costs, design traffic, CBR, crust compositions, structure counts, traffic figures), with verified IRC/MoRTH clause references attached to findings wherever a citable clause exists. Check 5 (report–drawing parameter agreement) has no standalone family in the prototype — the cross-section quantities that are compared are compared under Check 2 — and its full form is Phase-1 work, as is Check 10.
- A findings dashboard showing evidence-linked findings, with findings exported as JSON, a Markdown report and a run log.
- A deep-check pass (six additional deep checks: drawings coverage, workbook forensics, structures deep check, traffic & pavement recomputation, alignment recomputation, financial recomputation) that closed the prototype's drawing-sampling gap — all 650 PDF pages read — and re-derived the full money chain, restating the sample DPR's Total Project Cost (HAM) at a corrected **Rs. 1,256.67 crore** against the printed Rs. 1,252.58 crore. An independent red team re-verified 25 findings (20 PASS, 5 PARTIAL on evidence labelling only, 0 FAIL). An external-review and validation pass then worked through a 42-point external review (two open verifications settled against the source workbook, three IRC:37 clause numbers corrected against the code text, five new findings from new analysis) and tested the checker itself: 39 known defects seeded into copies of the package gave a measured recall of 25.6% overall (40.9% in the defect classes the coded checks are designed to catch) with 2 false positives, both recalculation variance — the limits are stated openly in the findings report. A final completion pass then redesigned the money-comparison tolerance the seeded test had indicted (tiered bands plus digit-relation detection) and re-ran the identical suite: recall 13/39 = 33.3% (designed class 12/22 = 54.5%; money digit-swaps 3/10, from 0/10), the same 2 recalculation-variance false positives, and a real-data regression identical to the review-pass pipeline run (zero deltas). The final pass also completed the drawing-side structure inventory by raster/OCR reading (249 structures; 180 of 181 Schedule B entries located in the drawings; 149/149 headline classes — lifting the review-pass 'not provable' limitation) and finished the quantity recompute, adding four findings (two Major: rigid-section GSB billed twice, Rs. 60,78,408; service-road U-Turn quantities never abstracted, Rs. 1,51,10,565). All 174 code tests pass.

### Phase 1 — Pilot build (indicative: 8–12 weeks from pilot approval)

- Full ingestion pipeline for multi-volume DPRs, including scanned documents.
- Check 2 (BOQ–drawing quantity reconciliation) and Check 9 (signature/title-block detection) deepened from their prototype text-layer forms to full vector-drawing and scanned-page (OCR) coverage; Check 5 (report–drawing parameter agreement) built out in full — in the prototype its cross-section comparisons sit inside Check 2, with no standalone family — and Checks 7 and 8 deepened from their prototype forms (full drawing-parameter extraction, three-way structure match, code-referenced standards validation).
- RAG layer over the applicable IRC/MoRTH/NHAI guideline corpus; standards reference validation (Check 8) and clearance cross-check (Check 10) in full.
- Deployment inside a controlled environment; pilot on a small set of real, already-appraised DPRs to measure detection quality against known appraisal outcomes (with NHAI's permission and data controls).

### Phase 2 — Hardening and scale (indicative: following 3–6 months)

- Computer-vision extraction broadened across drawing types; tolerance and severity configuration per project category.
- Integration points with NHAI's existing project/document systems, as directed by NHAI.
- Performance and security hardening, user training material, and a feedback loop by which officers' dispositions improve check configuration.

All timelines beyond Phase 0 are indicative estimates for planning discussion, not commitments; scope and schedule for any pilot would be fixed jointly with NHAI.

---

## 7. Expected Impact — Targets, Not Claims

DPR-Setu has not yet been deployed on live NHAI DPRs, and this proposal claims no achieved results. The following are **design targets** to be validated in a pilot against already-appraised DPRs:

| Outcome | Target (to be pilot-validated) |
|---------|--------------------------------|
| Automated first-pass report turnaround | Within **hours** of a complete DPR upload, against a manual first pass measured in weeks |
| Coverage of mechanical checks | **100%** of lines/tables/drawings in the defined check suite, on every submission |
| Officer review effort | Concentrated on flagged findings only; target a **major reduction (indicatively 50–70%)** in officer hours spent on mechanical checking, redeployed to judgement and site/design review |
| Finding quality | Every finding evidence-linked; target **zero untraceable findings** |
| Consistency | Identical findings for identical input — the same DPR checked twice produces the same report |
| Downstream value | Earlier detection of quantity/estimate discrepancies, with the expected effect of fewer revised estimates and change-of-scope disputes during construction (to be measured, not assumed) |

---

## 8. Risks and Mitigations

| Risk | Mitigation |
|------|------------|
| **Extraction errors** — OCR/CV misreads a value, causing a false finding | Every AI-extracted value is displayed with its source location; findings show both conflicting values so a false flag is dismissed in one click; deterministic checks run only on verified extractions; confidence scores shown per finding |
| **False confidence** — officers over-trust the system | DPR-Setu is positioned and labelled as a *first-pass assistant*; the dashboard distinguishes "checked and clear" from "not checkable automatically"; final decision is structurally the officer's — the system has no approve function |
| **Document variability** — DPR formats differ across consultants | Ingestion is format-tolerant by design; the structured data model is the contract, not any one template; pilot phase explicitly samples DPRs from multiple consultants |
| **Data security and confidentiality** | On-premises / government-VPC deployment; documents need not leave NHAI infrastructure; role-based access, encryption, and full audit logging; no DPR data used to train external models |
| **Guideline currency** — IRC/NHAI standards are revised | The standards reference database is a maintained, versioned component; each check records the guideline edition it ran against, so past appraisals remain interpretable |
| **Adoption** — a tool officers do not trust will not be used | Findings are evidence-first and dismissible; dispositions feed back into configuration; the exportable note matches the format officers already produce |

---

## 9. Scalability Beyond Highways

Nothing in the architecture is highway-specific except the check configuration and the guideline corpus. The same pipeline — ingest, structure, reconcile across documents, verify arithmetic, check completeness, produce evidence-linked findings — applies to DPRs and estimates in railways, irrigation and water resources, urban infrastructure, power, and buildings. A successful NHAI pilot creates a reusable appraisal platform for infrastructure government-wide, with each sector onboarded by configuring its own checklists, tolerances and standards corpus.

---

## 10. About the Proposer

**Ritik Raj** is a B.Tech (Computer Science & Information Technology) student at GL Bajaj Institute of Technology and Management, Greater Noida, working under the team name **Team DHT**, with a focus on applied AI — building systems that check documents and claims against evidence.

His relevant, demonstrated work is **SachCheck**, an AI-based document and fact-verification system (live at sachcheck-dht4.vercel.app) that examines submitted content/documents and returns evidence-based verification findings. SachCheck placed **3rd among 17 teams at the GL Bajaj Hack Day (October 2026)**. DPR-Setu grows directly out of that ground: SachCheck demonstrated document trust and verification on public-facing documents; DPR-Setu applies the same discipline — structured extraction, cross-checking, and evidence-linked findings — to the far more consequential problem of infrastructure DPR appraisal, with a deterministic rules engine added wherever the check must be exact.

---

## 11. Closing

DPR appraisal is a high-stakes, high-volume checking problem, and its hardest parts — exhaustive cross-document reconciliation, arithmetic verification, completeness against standards — are exactly the parts that software can now do completely, consistently, and with proof. DPR-Setu does not propose to replace the appraising officer; it proposes to give that officer, for the first time, a first pass that has genuinely read everything, checked it the same way every time, and can show its evidence for every line it flags.

We request the opportunity to demonstrate the Phase 0 prototype and to discuss a controlled pilot on already-appraised DPRs, so that DPR-Setu's targets can be tested against NHAI's own record.

**Team DHT**
Ritik Raj — GL Bajaj Institute of Technology and Management, Greater Noida
