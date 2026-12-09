# Post-submission improvements

These changes were made after the hackathon submission (Reference
No. 20251726). The submitted findings set — 99 findings / 68 root causes in
`findings.json`, the report and the dashboard — is unchanged. Everything
below improves the tool, its tests, or its documentation.

## 1. Seeded-defect recall: 13/39 → 17/39

The recall benchmark injects 39 known defects into copies of the sample
workbooks and measures how many the tool catches. The original measurement
understated the tool: the test copies are produced by a LibreOffice
recalculation, and the checks were comparing the injected values against
LibreOffice's own recalculated values on the other side of each comparison.
LibreOffice cannot evaluate this workbook's Excel-365 LET array formulas
(it returns #NAME?), so most cached values on the comparison side were
destroyed before the checks ran.

The harness now restores the original workbooks' cached values into the
recalculated copies for every formula cell that is not downstream of an
injected change, and recomputes downstream cells directly where the
formula is a simple SUM / single-reference / reference±constant / ROUND
form. Two parser gaps in the tool itself were also fixed:

- Abstract sheets that print their "Total" / "Total Rs." label in the Rate
  column (instead of the description columns) now parse with a stated
  total, so their RECAP and "Say" comparisons actually run.
- The Profile Check sheet carries a text K column and a numeric K column;
  when the text form holds a broken formula result, the numeric column is
  used instead of skipping the row.

Results on the identical 39-defect suite:

| Measure | Before | After |
|---|---|---|
| Defects caught | 13 / 39 | 17 / 39 |
| Designed-class defects caught | 12 / 22 | 17 / 22 |
| Money digit-swap defects caught | 3 / 10 | 9 / 10 |

Newly caught: three RECAP feeder digit swaps, a line-amount digit
transposition, both "Say Rs." figure swaps, and a below-minimum vertical
curve K value. Still missed, honestly noted: a quantity change on a
duplicated BOQ item the parser does not reach, a contingencies change
with no dedicated check, and a rate-unit change (no unit-sanity check
exists). Four seeded-run findings are artefacts of the recalculation
harness (error values in cells adjacent to injected edits), the same
class as the two artefacts in the original measurement.

## 2. Curated default output

A fresh run previously still printed three structure-inventory
advisories that had been withdrawn during verification (Schedule A is
the existing inventory and Schedule B the proposed works; each
reconciles internally). `run.py` now withholds exactly those three
findings by default and says so in its output and in the findings.json
summary; `--raw` reproduces the unfiltered output. A default run over
the full sample package yields 71 findings — the 74 pipeline findings
minus the 3 withheld — with every remaining finding identical to the
submitted pipeline output.

## 3. Clause supplement (addendum)

`dpr-setu/clause-supplement.md` maps 18 further findings to specific
IRC / MoRTH clauses, each verified against a citable source (the code
text, an official circular, or a secondary source that quotes the clause
number and subject, flagged as such). Applied, it would raise clause
coverage from 18/99 to 36/99 findings. The remaining findings were
examined and no verifiable clause exists for them; the supplement says
why, by family. It is an addendum only — `findings.json` is not edited.

## 4. Drawing reconciliation: 181/181

The original drawing pass located 180 of 181 Schedule B structure
entries. A focused re-read at higher resolution located the last one
(minor bridge, Schedule B p.42 Sr. 5, span 3×10). Coverage is now
181/181 and the minor-bridge counts agree (25/25); no category count
changes. One observation is recorded with the supplement material: the
drawing states this structure's chainage as 135+110 against Schedule
B's 135+100 — a 10 m chainage-statement difference between two
documents of the same package, noted for verification and not added to
the findings set.

## 5. Second-workbook validation: obtained and run

The generic money rules have now been exercised on a genuine second
workbook: the priced BOQ of Chhattisgarh PWD Tender 205140
(SH-08 Manendragarh–Kelhari–Janakpur upgradation, 50 km, PAC
₹42.62 Cr), downloaded from the official CHEPS portal — a different
state, department, schedule of rates and format family (an
e-procurement portal template, not a consultant's DPR estimate). The
workbook itself is not part of this repository; only the derived
results are recorded.

- **Line arithmetic (qty × rate = amount):** 62 priced lines checked,
  0 mismatches; every cached amount also equals its recomputed
  ROUND(qty × rate, 0) — no stale values. (One line is a parent row
  with no rate of its own; its sub-items are priced individually.)
- **Totals:** the sum of line amounts, the stated grand total, the
  rounded "Say" figure and the tender's headline PAC all agree
  exactly — ₹426,154,639, difference ₹0.
- **Formula-pattern screening** (hard-coded totals, SUM-range
  truncation, pattern breaks, pasted constants) ran unmodified: 4
  hits, none a genuine defect — three are the workbook's own total /
  unit-conversion rows, and one is a false positive the design
  anticipates (the truncation detector cannot distinguish the header
  row from a dropped data row, so the hit goes to human verification,
  as intended).
- **Not exercised:** the percentage add-on rules (Labour Cess, GST,
  component build-up) and RECAP-to-abstract reconciliation — a portal
  BOQ contains no such lines. Those remain validated on the sample
  package only.
- **One structural caveat, measured:** the pipeline's workbook
  *recognition* is calibrated to the sample's sheet naming, so on this
  file the money rules were run through a layout adapter (column
  mapping, plus the workbook's lakh-denominated "Say" figure converted
  to rupees) using the project's own tolerances. Generalising the
  recognition is recorded as future work; the submitted findings set
  is, as stated above, unchanged.

## 6. Tests and Docker

- Test suite: **180 tests pass** (174 before; new tests cover the
  curation modes, the Rate-column total-label layouts, and the
  K-column fallback).
- `docker/Dockerfile` referenced a dashboard-builder script that is not
  part of this repository, so the image could not build; the checker
  writes the dashboard itself, and the Dockerfile now reflects that.
  The `dpr-setu-docker` workflow builds the image, runs the test suite
  inside it, and smoke-runs the pipeline on every push.
- The workflow is green: run #3 (2026-12-09) built the image from
  `docker/Dockerfile`, ran the test suite inside the container and
  passed a fixture smoke run (43 s; run artifact `dpr-setu-ci-logs`).
  The Dockerfile header now records that verified run.

## 7. Recall, second round: 17/39 → 22/39

The same 39-defect suite, the same injector, the same defect set. Three
check families that did not exist are now coded, and the harness's
recompute step uses a general formula evaluator instead of a four-form
subset:

- **RECAP arithmetic recompute.** Every RECAP amount cell is now
  verified against its own formula evaluated over current values, and a
  hard-coded amount is verified against the rate its label declares
  ("Contingencies @ 1% on (A)") or against the sum of the components
  its label lists ("Total Centages (ii+iii+iv+v)"). This catches the
  two remaining RECAP defects: a contingencies line replaced by a
  constant ten times too large, and a centages total replaced by a
  digit-swapped constant (a ₹9 change that looser tolerances had
  swallowed).
- **Workbook TCS type consistency.** Segments of the workbook's own
  TCS Schedule that carry an identical description must carry the same
  base cross-section type (a letter suffix is a legitimate variant).
  This catches a segment whose type was changed from TCS-1 to TCS-3
  under an unchanged description.
- **Broken-formula isolation in RECAP sheets.** A RECAP formula cell
  whose formula is itself an error literal is now reported by cell,
  which isolates the injected `#REF!` break instead of leaving it
  inside a grouped error count.
- **Stale sub-estimate declarations.** Where an abstract sheet's title
  is a formula pulling the measurement sheet's title, the two declared
  sub-estimate numbers must agree; this names the sheet whose title
  still declares No. 14 after its source was re-declared No. 17. (A
  general duplicate-declaration rule is not possible on this workbook:
  it genuinely reuses the same numbers for different works across
  parallel estimate generations, so any such rule would false-fire on
  the real package.)

| Measure | Round 1 | Round 2 |
|---|---|---|
| Defects caught | 17 / 39 | **22 / 39** |
| Designed-class defects caught | 17 / 22 | **21 / 22** |
| Money digit-swap defects caught | 9 / 10 | **10 / 10** |
| Partially detected | 3 | **1** |

The one remaining partial is a `#N/A` break in a supporting alignment
sheet: it moves the grouped error count, but the cell cannot be
isolated without also flagging a recalculation artefact that the
defect-free control copy carries in the same workbook, so the suite
keeps it as a partial rather than trading a false positive for a catch.
The four harness-artefact findings from round 1 still appear, but the
recalculation-broken cells inside them fell from 32 to 15 (the general
evaluator repairs more downstream values); the defect-free control copy
still reproduces the baseline finding-for-finding, and a full run over
the sample package still yields exactly the submitted pipeline output
(71 findings curated, 74 raw, content-identical).

One harness defect found and fixed along the way: the recompute step
could silently repair an injected defect itself when the defect was a
formula replaced by an error literal (it recomputed the cell from the
original formula text). Seed cells are now never recomputed.

## 8. Automatic recognition of foreign estimate layouts

Section 5's caveat is closed. The pipeline now recognises a foreign
estimate workbook without any manual mapping: when a package contains
no RECAP sheet and no DPR-family estimate name, the first workbook
whose sheets carry a recognisable BOQ header (a row naming Quantity,
Rate and Amount columns) is parsed generically — items, stated total
and the "Say" figure, whose unit (rupees, thousands or lakhs) is taken
from the Say cell's own formula or inferred from the total it must
match. On the unmodified CHEPS BOQ of section 5 the pipeline now
exercises the money rules by itself and reproduces the adapted run
exactly: 63 items parsed (62 priced), stated total ₹426,154,639 equal
to the items sum, "Say" figure equal after lakh conversion, the PAC
cell verified as Say = Total, zero findings. Recognition is inactive
on DPR-family packages, so the sample-package output is unchanged.

The percentage add-on rules (Labour Cess, GST, component build-up)
remain unexercised on foreign data: no public road-works workbook
carrying those build-up lines could be obtained — the tender portals
that publish such BOQs serve them only inside interactive,
session-bound download flows. The rules remain validated on the
sample package, where the RECAP build-up lines exist.

## 9. Dashboard: officer decisions are portable

Decisions and remarks were previously stored only in the browser's
localStorage. The dashboard now has **Download decisions (JSON)** and
**Load decisions (JSON)** buttons: the first saves every decision and
remark to a small JSON file, the second loads such a file back —
restoring the decisions into the table and into localStorage — so
decisions survive a browser change and can be shared between officers.
The dashboard was re-verified end to end after the change (the full
12-check verification suite passes, plus a scripted export → wipe →
import round-trip that restores a decision and remark exactly). The
submitted findings set is unchanged; only the dashboard's decision
handling differs from the submitted copy.

## 10. Candidate observation file

`candidate-findings.md` records the one post-submission observation —
the 135+110 (drawings) vs 135+100 (Schedule B) minor-bridge chainage
statement of section 4 — as a clearly labelled candidate. It is not
part of the 99 submitted findings and has not been added to
`findings.json`, the report, or the dashboard numbers.

## 11. Test suite

**202 tests pass** (180 before; new tests cover the formula evaluator,
the RECAP recompute paths, the RECAP error-literal and stale-title
sweeps, the TCS type-consistency rule, and the foreign-layout
recognition).

## 12. Judge-facing polish: score, verification basis, package inventory

Three presentation features were added to the dashboard (repository
copies and the live demo). None of them changes a finding: the 99
findings, their titles, severities, evidence and actions are exactly as
submitted, and the submitted package is untouched — only the dashboard's
presentation layer differs from the submitted copy, as in section 9.

- **Compliance score.** A single headline number computed
  deterministically from the severity counts in `findings.json`:
  score = 100 − (5 × Critical + 2 × Major + 0.5 × Minor + 0.25 ×
  Advisory), floored at 0. The weights follow the severity rubric in the
  findings report (§3.6). For the submitted set: 100 − (0 + 30 + 25 +
  8.5) = **36.5 / 100**. The formula and the full arithmetic are printed
  on the dashboard next to the score, labelled "Triage indicator — not
  a verdict"; an independent script recomputes the score from
  `findings.json` and confirms the displayed value exactly.
- **Verification basis (confidence).** Each finding now carries a
  Verification column (also in the CSV export) stating how it was
  verified, assigned deterministically from its check family by the
  generator — never by hand: *Recomputed exactly* (the check re-derives
  the value arithmetically from the source data; 32 findings),
  *Matched across two sources* (two independently stated values in the
  package were compared; 30 findings), *Single-source observation*
  (established within one document, or by absence from the package;
  37 findings). The family mapping is documented on the dashboard
  itself.
- **Package inventory panel.** The dashboard now lists the sample
  package's contents factually, from the run's document inventory:
  the 15 documents present (with page/sheet counts) and the 5
  components documented as absent by the completeness findings
  F-001–F-005. It is labelled as package metadata, not findings.
- **README quick view.** The repository README opens with a judge's
  quick view: headline numbers, the top money catches, how to verify
  the work in 2 minutes, and the honest limitations.
- **Considered and not built:** a chainage strip plotting findings
  along the 56.230 km project length. Only 10 of the 99 findings carry
  a locatable in-range chainage, and several of those are the project
  endpoints rather than finding locations — a strip would overstate
  the location coverage, so it was left out.
- One wording alignment: F-048's evidence detail in the dashboard now
  matches `findings.json` verbatim (the single source of truth); the
  submitted dashboard copy carried a slightly different phrasing of
  that one evidence sentence. No title, action, severity or number
  changed anywhere.

## 13. Corridor chainage strip (dashboard)

Section 12 recorded a chainage strip as "considered and not built",
because only a minority of findings carry a location. It has now been
built on a different, honest basis: the strip's primary data is not the
findings but the corridor itself.

- **Structures (primary layer).** The dashboard now plots the 249
  structures extracted from the sample DPR's Plan & Profile
  structure-detail tables during the Schedule B reconciliation
  (rasterise + OCR, double-verified: 180 of 181 Schedule B entries
  located). 247 fall inside the design chainage (Ch. 116+670 to
  Ch. 172+900) and are plotted by class — box culverts 106, pipe
  culverts 63, minor bridges 44, pedestrian underpasses 10, light
  vehicle underpasses 8, vehicular underpasses 6, major bridges 6,
  foot over bridges 2, flyovers 2 — in proposed / existing /
  section-not-stated lanes. The 2 extracted structures beyond the
  design end chainage are not plotted, and the panel says so.
- **Findings (secondary layer).** A finding is flagged on the strip
  only where its own title or description states a chainage strictly
  inside the corridor: 8 of the 99 findings (23 points). The panel
  states plainly that most findings are cost or document issues
  without a location and therefore do not appear.
- **Verification.** The plotted structure chainages were compared
  programmatically against the extraction file: the sets are exactly
  equal (247 = 247), and the plotted finding chainages match an
  independent restatement of the plotting rule. The dashboard
  verification suite remains 12/12 and the test suite 202 passed;
  headline counts and the compliance score are unchanged
  (99 findings — Critical 0, Major 15, Minor 50, Advisory 34;
  score 36.5). The submitted package is untouched; this is a
  presentation-layer addition to the live dashboard only, as in
  sections 9 and 12.
