# DPR-Setu — AI-enabled automation of DPR review checks

**Submission for NHAI Innovation Hackathon 8.0** (challenge: AI-enabled
solutions for automating the checks involved in reviewing and validating
Detailed Project Reports for National Highway projects).
Team DHT · Lead: Ritik Raj (GL Bajaj Institute of Technology & Management).

DPR-Setu ingests a DPR package exactly as submitted — report PDFs, technical
schedules, drawing PDFs, the cost-estimate workbook, alignment reports —
runs a deterministic suite of validation checks, and produces an
**evidence-linked findings worklist**: every observation traces to the
document, chapter, page / sheet / cell it came from, with the conflicting
values side by side and a suggested compliance action. DPR-Setu assists the
reviewing officer; **the officer decides**.

**Live demo:** the findings dashboard for the sample-DPR run is hosted at
**https://dpr-setu.vercel.app** — open it in any browser (no sign-in needed)
to filter, search and review all 99 findings with their evidence.

## Judge's quick view

- **What it is:** a deterministic pre-audit engine for highway DPRs — it
  re-reads the package's own numbers (every PDF page, every workbook formula,
  every alignment element) and returns an evidence-linked findings worklist
  for the reviewing officer. AI proposes → code verifies → the officer decides.
- **Headline numbers:** **99 findings / 68 distinct root causes** —
  Critical 0 · Major 15 · Minor 50 · Advisory 34. Coverage: 650/650 PDF
  pages, 154,858 workbook cells scanned, 84,287 formulas recalculated,
  343/343 horizontal alignment elements, 130/130 vertical curves and
  100/100 superelevation groups recomputed. The dashboard also shows a
  **compliance score of 36.5/100** — a triage indicator computed from the
  severity counts by a formula printed next to the score, not a verdict.
- **Top money catches:** a **Rs. 32.37 crore** utility-shifting gap
  (a hard-coded `=500000000/1.18` in RECAP against the UTILITY sheet's
  Rs. 10 crore); a corrected Total Project Cost of **Rs. 1,256.67 crore**
  against the printed Rs. 1,252.58 crore (financing/IDC on the wrong base);
  **Rs. 1,51,10,565** of measured U-turn work never abstracted; and a
  **Rs. 60,78,408** GSB quantity billed twice.
- **Verify in 2 minutes:** open the [live demo](https://dpr-setu.vercel.app)
  (score and package inventory at the top, every finding's evidence one
  click deep); see the [green CI run](https://github.com/ritikbond7-ui/dpr-setu/actions/runs/48220848803)
  (Docker image builds, the test suite runs inside it, the pipeline
  smoke-runs on a fixture DPR); the dashboard walkthrough GIF is in the
  submitted package (`DemoWalkthrough.gif`); run the tests yourself —
  `cd dpr-setu && python3 -m pytest tests -q` → **202 passed**. The
  checker was also validated against 39 seeded defects: 22 caught overall,
  **21 of 22 in the class it is designed to catch** (see
  `IMPROVEMENTS.md`).
- **Honest limitations:** the stated EIRR of 11.55% can be neither
  reproduced nor refuted — the package carries no year-wise cash-flow
  stream; the cess/GST build-up rules are verified on the sample package
  but not yet on a foreign workbook; and one designed-class defect is
  deliberately left partial, because isolating it would false-fire on a
  spreadsheet-recalculation artefact. Full limitations:
  `technical-documentation.md`.

## Headline result — NH-753B sample DPR (as provided by NHAI)

**99 findings / 68 distinct root causes — Critical 0 · Major 15 · Minor 50 ·
Advisory 34**, over 650/650 PDF pages examined, 154,858 workbook cells
scanned and 84,287 formulas recalculated. Among them:

- A Rs. 32.37 crore utility-shifting gap: RECAP books the item from a
  hard-coded `=500000000/1.18` formula while the workbook's own UTILITY
  sheet totals Rs. 10 crore and is referenced by nothing.
- Financing Cost and IDC computed on the wrong base — a corrected Total
  Project Cost of **Rs. 1,256.67 crore** against the printed Rs. 1,252.58
  crore, isolated to three stale lines.
- A hidden, misspelled duplicate estimate sheet totalling Rs. 415.70 crore
  against the live feeder's Rs. 66.77 crore.

## What's in this repository

| File | What it is |
|---|---|
| `proposal.md` | The concept proposal for Hackathon 8.0 |
| `technical-documentation.md` | Architecture, validation logic, performance/accuracy assessment, limitations |
| `executive-brief.md` | One-brief summary of the findings and the ask |
| `findings-report.md` | The full findings report (99 evidence-linked findings) |
| `findings.json` | The frozen, curated findings set (machine-readable) |
| `dashboard.html` | The officer dashboard — open it in any browser; filter, search, record a decision per finding, export CSV / Observation Sheet. Works fully offline |
| `dpr-setu/` | The complete source code + test suite (202 tests) — see `dpr-setu/README.md` |
| `docker/Dockerfile` | Dockerfile for the checker (proposal; CI workflow under `.github/workflows/` builds it, runs the tests inside the image, and smoke-runs the pipeline on a fixture DPR) |

> **PDF editions:** the findings report and executive brief also exist as
> PDFs (`findings-report.pdf`, `executive-brief.pdf`); they are filed with
> the official submission package on the NHAI portal. Their full text is the
> `.md` files in this repository.

> **Note:** raw pipeline output is *not* the submission findings set — the
> curated, frozen `findings.json` in this repo is. See the warning in
> `dpr-setu/README.md`.

## Running it

```bash
cd dpr-setu
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py --data <folder-with-DPR-package> --out <output-folder>
.venv/bin/python -m pytest tests/ -q
```

The sample DPR data itself is NHAI's and is **not** redistributed here; this
repository contains only the tool and the derived, evidence-linked findings,
as the hackathon notice permits.
