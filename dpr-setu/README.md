# DPR-Setu — Automated DPR Checker (Prototype)

> **Curation note:** default pipeline output is **curated** — 3
> structure-inventory Advisories that were verified on re-examination to be
> non-errors (Schedule A lists the existing inventory, Schedule B the
> proposed works; each reconciles internally) are withheld by default and
> recorded in the `withdrawn` array of the curated findings file. Run with
> `--raw` to reproduce them for audit. The submission set remains the
> **frozen, curated `findings.json`** (99 findings for the NH-753B sample
> DPR), which additionally includes the deep-check passes; a fresh pipeline
> run emits the coded-check subset of that set, with no known non-errors.

DPR-Setu is a deterministic, evidence-linked checker for highway Detailed
Project Reports (DPRs), built for **NHAI Innovation Hackathon 8.0**
(challenge: AI-enabled automation of checks in the review/validation of DPRs
for National Highway projects). It reads a DPR package — report PDFs,
technical schedules, drawing PDFs, the cost-estimate workbook, alignment
reports and KMZ geometry — runs a suite of validation checks, and produces a
findings report in which **every finding traces to values actually extracted
from the documents** (document, page / sheet / row, and the conflicting
values). DPR-Setu assists the reviewing officer; the officer decides.

No LLMs, no network calls, no unsupported assertions: extraction is
deterministic (PyMuPDF + openpyxl) and every check is an explicit rule.

## Quick start

```bash
cd dpr-setu
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py --data <folder-with-DPR-package> --out <output-folder>
```

Run the test suite (synthetic fixtures only; no sample data needed):

```bash
.venv/bin/python -m pytest tests/ -q
```

Outputs written to the output folder:

| File | Contents |
|---|---|
| `findings.json` | Machine-readable findings, check coverage and run summary |
| `findings-report.md` | Human-readable findings report (Markdown) |
| `dashboard.html` | Self-contained HTML dashboard (severity counts, findings, coverage) |
| `run-log.txt` | Documents parsed/skipped, items examined, findings per severity, per-check notes |

### Exit codes and graceful failure

| Situation | Behaviour |
|---|---|
| Run completes (findings are a normal result) | exit `0` |
| Data folder missing / not a folder | plain-language error on stderr, exit `2` |
| Data folder empty | "no documents found" message naming what DPR-Setu needs, exit `2` |
| One file corrupt / unreadable | warning on stderr naming the file, the file is **skipped and excluded from every check**, the exclusion is recorded in the run log and in `findings.json` (`documents_failed`), and the run continues |
| Every file unreadable | clear "none of the files could be read" message, exit `2` |
| Unexpected failure anywhere | caught at the entry point; plain-language message, exit `2` |

No situation produces a raw Python traceback. A check that cannot run on the
data present reports itself as *not exercised* with the reason, rather than
crashing or inventing coverage. "Documents parsed" counts only documents
whose extraction succeeded; a file that matches a DPR component by name but
failed extraction is reported by the completeness check as **present but
unreadable**, never as present.

## Architecture

```mermaid
flowchart TD
    A[DPR package folder<br/>PDFs · XLSX · KMZ · PPTX] --> B[ingest.py<br/>build_corpus → Corpus]
    B -->|PDF text per page| C[checks/ — 13 check families]
    B -->|workbook values + formula views| C
    B -->|KMZ geometry| C
    C --> D[model.py<br/>Finding + Evidence + CheckOutcome]
    D --> E[report.py]
    E --> F[findings.json]
    E --> G[findings-report.md]
    E --> H[dashboard.html]
    E --> I[run-log.txt]
    R[run.py — entry point<br/>check registry + clause refs] --> B
    R --> C
    R --> E
```

```
run.py                  single entry point (--data / --out); owns the check
                        registry (CHECKS) and the verified clause-reference
                        map (CLAUSE_REFS). A check family absent from
                        CLAUSE_REFS has NO citable clause — its findings keep
                        clause_ref = null rather than carrying an invented
                        citation.
dprsetu/
  ingest.py             package walk -> Corpus (PDF text per page, workbook
                        values + formula views, KMZ geometry). Large drawing
                        PDFs (>30 MB) are text-sampled (head+tail pages) and
                        flagged as such — a stated limitation, never silent.
                        A file that fails extraction is inventoried with an
                        "EXTRACTION FAILED" note and excluded from the Corpus
                        views the checks read.
  model.py              Finding / Evidence / CheckOutcome dataclasses.
                        A Finding cannot exist without evidence.
  common.py             chainage parsing (116+670), Indian money formatting,
                        tolerance comparison, error-literal detection.
  report.py             findings.json / findings-report.md / dashboard.html /
                        run-log.txt generation. Adds no assertions of its own.
  checks/               one module per check family, each exposing
                        run(corpus) -> CheckOutcome (see catalogue below),
                        plus two shared-parser modules (estimate_data.py,
                        xcheck_data.py).
  tests/                pytest suite: unit tests per check module on small
                        synthetic fixtures (tiny PDFs / workbooks generated
                        in the test setup), ingestion and model tests, a
                        full-pipeline smoke test, graceful-failure tests and
                        the QA robustness regressions (R1–R3).
```

### Adding a new check family

1. Create `dprsetu/checks/<name>.py`: module docstring (what it checks, the
   honesty limits of its extraction), a `CHECK = "<check-id>"` constant, and
   `run(corpus) -> CheckOutcome`. Shared parsers go in a `<name>_data.py`
   sibling, following `estimate_data.py` / `xcheck_data.py`.
2. Add the module to `CHECKS` in `run.py` — and to `CLAUSE_REFS` only if a
   verified clause exists for the family.
3. Add `tests/test_<name>.py` following the existing fixture pattern.

That is the whole plug-in contract; there is no other registration.

## Check catalogue

Notice areas (from the Hackathon 8.0 problem statement): **(i)** automated
information extraction, **(ii)** technical validation, **(iii)** technical
schedule validation, **(iv)** completeness and consistency checks,
**(v)** automated generation of review observations.

| # | Check family (id) | What it checks | Inputs | Notice areas |
|---|---|---|---|---|
| 1 | Package completeness (`completeness`) | Package inventory vs the document families a DPR submission is expected to contain — core families (absence = Major) and supporting families (absence = Advisory, worded as an observation on the sample package). A matching file that failed extraction is reported as *present but unreadable*, not as present. | File inventory + extraction status | iv, v |
| 2 | TCS schedule validation (`tcs-schedule`) | Typical Cross-Section schedule: segment length arithmetic (To − From = stated Length), chainage continuity (gaps/overlaps), coverage of the design chainage range, and schedule ↔ drawing type cross-reference (types used but not defined, and defined but never used). | TCS Schedule PDF, TCS drawing set, design chainage range | iii, iv |
| 3 | BOQ–drawing reconciliation (`boq-drawing-reconciliation`) | TCS type lengths in the issued TCS Schedule PDF vs the estimate workbook's 'Lane Configuration' sheet (the sheet measurement formulas actually reference); the workbook's own stale 'TCS Schedule' sheet vs the issued schedule; pavement layer thicknesses in the TCS drawings vs the workbook. | TCS Schedule PDF, TCS drawings, cost-estimate workbook | iii, iv |
| 4 | Estimate arithmetic (`estimate-arithmetic`) | Every abstract sheet: line amount = quantity × rate; sum of line amounts vs stated `Total Rs.`; `Say Rs.` vs total. Formula cells without cached values are counted *unverifiable*, never flagged. | Cost-estimate workbook (abstract sheets) | iv |
| 5 | RECAP consistency (`recap-consistency`) | RECAP sub-estimate lines vs abstract totals; RECAP internal arithmetic — sum of sub-estimates vs Total Civil Cost, Labour Cess = 1%, (A) build-up, GST = 18% of (A), and the final Total Project Cost tested against the formula printed in its own label. | Cost-estimate workbook (RECAP + abstracts) | iv |
| 6 | Workbook hygiene (`workbook-hygiene`) | Spreadsheet error values (#REF!, #VALUE!, …) — individually in cost-critical sheets, grouped elsewhere; duplicate sub-estimate declarations with different totals; duplicate item serial numbers; gaps in RECAP sub-estimate numbering. | All workbooks in the package | iv |
| 7 | Alignment validation (`alignment-validation`) | Horizontal curve report: element station continuity and length arithmetic; curve radius vs the ruling minimum radius R = V²/(127(e+f)); vertical-curve K values vs commonly used IRC design-table minima (grouped Advisory — a lower K can be legitimate); KMZ polyline lengths vs the design length. | Curve Reports workbook, alignment KMZ, design chainage range | ii, iii |
| 8 | Structure inventory (`structure-inventory`) | Schedule A structure summary counts vs the per-category entries extractable from Schedule B's tables, category by category. Extraction-based, hence Advisory: a prompt to verify, not an assertion of error. | Schedule A PDF, Schedule B PDF (table extraction) | iii, iv |
| 9 | Headline cross-check (`headline-cross-check`) | Headline figures stated in prose: Schedule A's stated project length vs the computed design length; the Main Report's stated total project cost vs the RECAP total. Only figures actually found are compared. | Main Report, Schedule A, RECAP | iv |
| 10 | Headline-parameter sweep (`headline-parameter-sweep`) | The headline parameters from *every* document that states them, compared pairwise: design length / end chainage, project & civil costs (Main Report Table 14-1 vs RECAP), pavement parameters (MSA, CBR, crust compositions), existing structure counts, proposed structure counts (Table 6-2 vs 6-8), traffic ADT/PCU. Agreements are recorded in the coverage note too. | Main Report, Schedule A, Pavement Design Report, Traffic Survey Report, TCS drawings, RECAP | ii, iii, iv |
| 11 | Signature / seal detection (`signature-seal-detection`) | Text-layer search for signature/seal markers on every page of every PDF, plus embedded digital-signature inspection. Absence is an Advisory *verification prompt* — a scanned stamp is an image and cannot appear in the text layer. Text-sampled drawings are examined but not flagged. | All PDFs in the package | iv, v |
| 12 | Deep sweep (`deep-sweep`) — the extended pass | A second pass over everything families 1–11 did not recompute (sub-checks C1–C13): the Main Report's Table 10-1 cost build-up vs RECAP (HAM); the RECAP's Financing/IDC percentage bases read from its saved formulas; 'Summary Str.' structure counts vs the workbook's own costing sheets; a costing sheet's listed rows vs its stated total; PCU factors and per-day totals in the Traffic/Pavement tables; slip-road (LHS+RHS) and tree-table arithmetic in Schedules B and C; soil-gradation sums; the 'RA' sheet's duplicate RATE columns; 'Forest-LA' column totals; measurement blocks that are dimensioned but carried as zero and never reach an abstract; measurement-sheet serial/Say-row defects. Both sides of every comparison are extracted — nothing is asserted from a remembered value. | Cost-estimate workbook, Main Report, Traffic Survey Report, Pavement Design Report, Schedules B and C | ii, iv |
| 13 | Text consistency (`text-consistency`) — the extended pass | Cross-document consistency of the narrative layer (sub-checks A2-01…A2-14): which IRC manual Schedule D designates as 'the Manual'; traffic survey stations' chainages and ID assignments across four tables in two reports; axle-load survey dates and the survey window stated two ways; a vehicle-growth regression credited to another State; Schedule A's existing 4-lane length, narrative vs its own table; TCS type descriptions across schedule, drawing title blocks and Main Report figure captions; PUP counts across five sources (including the presentation deck, parsed from its XML); foreign-project content and broken feature-list numbering in the deck; Schedule C's two facility lists. | Schedules A, C, D; Main, Traffic and Pavement reports; TCS schedule and drawings; presentation deck | iv, v |

Shared parsers: `estimate_data.py` (calibrated abstract/RECAP parsing for
families 4–6), `xcheck_data.py` (design chainage range, shared by
families 2, 7, 9, 10), `deep_sweep_data.py` (content-located PDF tables,
structure-count sheets and measurement blocks for family 12) and
`text_consistency_data.py` (presentation-deck XML and TCS drawing title
blocks for family 13).

## How the outputs map to the notice's expected characteristics

The notice asks that solutions *"link every observation to its evidence"*,
*"classify observations by severity"*, *"confine generated content to what
is supported by the source documents and cited references, without
unsupported assertions"*, and *"assist, and not replace, NHAI's Principal
and Domain Experts and Appraisal Committees, with all machine-generated
findings clearly marked for review by the officer."*

| Notice characteristic (expected) | How DPR-Setu implements it | Where it shows in the outputs |
|---|---|---|
| Every observation linked to its evidence — document, chapter, page, table or drawing reference, the value extracted, the code clause or requirement relied upon, and a suggested compliance action | The `Finding` dataclass *requires* a non-empty evidence list (it raises without one). Each `Evidence` carries document, location (page / sheet / row / table), detail and the extracted values compared. Every finding carries a `rule_reference` (the requirement/logic applied), a `suggested_action`, and a `clause_ref` **only where a verified IRC/MoRTH/MCA clause exists** in the clause map — families without one keep `clause_ref: null`; citations are never invented. | `findings.json` → `findings[].evidence[]`, `rule_reference`, `clause_ref`, `suggested_action`; the same fields rendered in `findings-report.md` and `dashboard.html` |
| Observations classified by severity — Critical (affecting approval), Major, Minor, Advisory | `Finding.severity` is validated against exactly `Critical / Major / Minor / Advisory`. Severity is assigned by rule per check (e.g. RECAP↔abstract mismatch = Major; extraction-based structure counts = Advisory because the extraction itself is approximate). | Summary counts `findings_by_severity` in `findings.json`; severity cards in `dashboard.html`; severity sections in `findings-report.md` |
| Generated content confined to what the source documents support — no unsupported assertions | Extraction is deterministic; a finding is created only from values actually extracted. Anything not verifiable is handled explicitly: formula cells without cached values are counted *unverifiable*, never errors; a check that cannot run reports `exercised: false` with the reason; indicative standards (K values, radius formula) are framed as verification prompts with the formula/table stated; a missing signature marker is worded "not detectable in text layer — manual verification advised", never "unsigned". | Per-check coverage table (`checks[]` with `exercised`, `examined`, `note`) in `findings.json` and `run-log.txt`; the honesty wording inside each finding's `description` |
| Assist, not replace, the officer — machine-generated findings clearly marked for review | Every report header states the findings are machine-generated for review by the officer ("DPR-Setu assists, the officer decides"). Findings propose a *suggested* compliance action; the tool takes no approval decision, and Advisory findings exist precisely to route uncertain, extraction-limited observations to the officer's judgement. | Dashboard header line; report preamble in `findings-report.md`; `suggested_action` on every finding |
| Traceability of the review itself (the notice's objective: efficiency, consistency and traceability of DPR appraisal) | The run is fully reproducible from the outputs: document inventory with per-file extraction status (including sampled and failed files), items examined per check, run time, and the exact values behind every finding. | `documents[]`, `summary`, `checks[]` in `findings.json`; `run-log.txt` |

## Checks implemented (mapped to the DPR-Setu proposal)

| Proposal check | Module | Status on the NHAI sample package |
|---|---|---|
| 1. Mandatory document completeness | completeness | Exercised |
| 2. BOQ–drawing quantity reconciliation | boq_drawing | Exercised (v2): TCS type lengths and pavement thicknesses reconciled between the issued schedule/drawings and the estimate workbook; furniture quantities not comparable (furniture drawing is text-sampled and its sampled pages carry strip plans, not quantity tables) |
| 3. Estimate arithmetic | estimate, recap (Layer 2) | Exercised |
| 4. BOQ–estimate consistency | recap (Layer 1) | Exercised |
| 5. Report–drawing parameter agreement | tcs (type cross-reference) | Exercised |
| 6. Chainage / length consistency | tcs, alignment, xcheck | Exercised |
| 7. Structure inventory three-way match | structures (A vs B) | Exercised (Advisory-grade) |
| 8. Standards reference validation | alignment (radius formula, K table) | Exercised (indicative) |
| 9. Signature / approval-block detection | signatures | Exercised (v2) at text-layer level: marker search + digital-signature inspection on all 11 PDFs; scanned-image signatures remain a stated limitation |
| 10. Clearance cross-check | completeness (document presence) | Exercised at document level |
| 11. Internal table consistency | estimate, tcs, hygiene | Exercised |
| 12. Duplicate / double-count detection | hygiene | Exercised |

## Honesty rules built into the code

* A finding is only created from extracted values; the `Finding` dataclass
  refuses an empty evidence list.
* Items whose amount is a formula **without a cached value** in the file are
  counted as *unverifiable*, never flagged as errors.
* A check that cannot run on the data reports `exercised = false` with the
  reason in the run log — it never invents coverage.
* Indicative standards (K values, radius) are framed as verification prompts
  with the formula/table stated, not as asserted violations.
* A document that fails extraction is excluded from every check, the
  exclusion is logged, and the completeness check reports any family it
  belonged to as *present but unreadable* rather than present.

## Limitations (prototype)

* Drawing PDFs above 30 MB are text-sampled (head + tail pages); full
  vector-drawing parsing is future work. Check 2 therefore reconciles the
  quantities the text layer genuinely carries (TCS type lengths, pavement
  thicknesses) and says so; Check 9 covers those sampled drawings in its
  coverage note without flagging them.
* Signature detection (Check 9) reads the text layer and the PDF signature
  dictionary only — a scanned ink signature or stamp is an image and is
  reported as "not detectable in text layer", never as "unsigned".
* Workbook parsing uses cached cell values; a workbook last saved by a
  non-Excel tool may have stale/missing cached values (counted unverifiable).
* Schedule B structure counting is table-extraction based and approximate —
  hence Advisory severity.
* IRC K-value minima are the commonly used design-table values; the current
  code edition and any design exceptions must be confirmed by the officer.

## Sample run

Run on the official NHAI sample DPR package (NH-753B) — see
`../sample-outputs/` for the v1 outputs and `../sample-outputs-v2/` for the
v2 run (Checks 2 and 9 exercised, widened headline sweep, and a verified
`clause_ref` on findings whose check family has a citable IRC/MoRTH/MCA
clause in `../research/clause-map.md`; families without one keep
`clause_ref: null`). See the validation notes for the
v1 → v2 delta and the audit statement. The sample DPR data itself is NHAI
hackathon material and is **not** redistributed with this prototype; only
derived findings are published, as the hackathon notice requires.
