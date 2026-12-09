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
