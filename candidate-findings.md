# Candidate findings — NOT part of the submitted set

The submitted application (Reference No. 20251726) reports 99 findings /
68 root causes. The observations below were produced by the improvement
round that followed the submission. They are recorded here for a decision;
nothing in this file has been added to findings.json, the report, or the
dashboard, and **C-1 is not one of the 99 findings**.

## C-1 — Minor-bridge chainage statement differs by 10 m between Schedule B and the drawings

- **What:** Schedule B (p.42, Sr. 5) lists a proposed minor bridge at design
  chainage **135+100** (span 3×10, stream crossing, width 2×11.0). The P&P
  drawing sheet (p.22) shows the same structure — MNB, NEW CONS., 3×10.0 — at
  chainage **135+110**, in two independent places on the sheet (the structure
  table and a plan-view callout). Difference: exactly 10 m.
- **How verified:** the entry was the single Schedule B structure not located
  by the original drawing pass (180/181). A focused re-read at 300 dpi (all
  rotations) plus 600/400 dpi visual crops located it; the earlier pass missed
  it because the MNB token sits ~4 pt outside the strip the original extraction
  read. The detailed OCR evidence is retained in the project working papers.
- **Effect on counts:** none. With this entry located, drawing coverage is
  181/181 and the minor-bridge counts agree (25/25). No category count changes.
- **Classification:** a chainage-statement difference between two documents of
  the same package (Schedule B 135+100 vs drawing 135+110), at the boundary of
  the ±10 m matching tolerance used in the original reconciliation. It is an
  observation for the officer's verification, not an asserted defect.
- **Status:** candidate only — not in the submitted set.

## Items checked that produced NO candidate

- The estimate parser improvement (total / "Say" labels printed in the Rate
  column are now read) was re-run over the full sample package: the two newly
  readable comparisons both agree, and no finding changes.
- The Profile Check K-value fallback (numeric K column used when the text
  form is a broken formula result) examines one additional row on the full
  package; its K is not below the table minimum, and no finding changes.
- A default run over the full package yields 71 findings — the submitted
  pipeline output of 74 minus exactly the 3 long-withdrawn
  structure-inventory Advisories, withheld by the curation step in code
  (`--raw` restores them).
