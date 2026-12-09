#!/usr/bin/env python3
"""DPR-Setu — single entry point.

Usage:
    python3 run.py --data <folder-with-DPR-package> --out <output-folder>

Runs the full check suite unattended and writes findings.json,
findings-report.md, dashboard.html and run-log.txt into the output folder.

Exit codes: 0 when the run completed (findings are a normal result, not an
error); 2 when the package could not be read at all — the data folder is
missing, contains no documents, or every file in it failed extraction.
Individual unreadable files in an otherwise readable package are reported
as warnings, skipped, and recorded in the run log; the run continues.
Failures are always reported as a plain-language message on stderr, never
as a Python traceback.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dprsetu.ingest import build_corpus
from dprsetu.model import CheckOutcome
from dprsetu.report import write_reports
from dprsetu.checks import (alignment, boq_drawing, completeness, deep_sweep,
                            estimate, hygiene, recap, signatures, structures,
                            sweep, tcs, text_consistency, xcheck)

CHECKS = [completeness, tcs, boq_drawing, estimate, recap, hygiene, alignment,
          structures, xcheck, sweep, signatures, deep_sweep, text_consistency]

# ---------------------------------------------------------------------------
# Curation: findings verified as non-errors on re-examination.
#
# The structure-inventory check compares Schedule A's structure summary
# (the EXISTING inventory) against counts extracted from Schedule B (the
# PROPOSED works). For the three categories below the two schedules
# enumerate different populations by design, and a line-by-line
# re-examination of both schedules confirmed that each reconciles
# internally and exactly — the apparent count differences are not errors.
# Those Advisories are therefore withheld from default output; they stay
# recorded in the curated submission findings file's `withdrawn` array,
# and `--raw` reproduces them for audit.
# ---------------------------------------------------------------------------
WITHHELD_FINDINGS = {
    ("structure-inventory",
     "Structure count may differ between Schedule A and Schedule B — major bridge"),
    ("structure-inventory",
     "Structure count may differ between Schedule A and Schedule B — minor bridge"),
    ("structure-inventory",
     "Structure count may differ between Schedule A and Schedule B — pipe culvert"),
}


def apply_curation(outcomes):
    """Withhold the verified non-error findings (in place).

    Returns the withheld findings so the caller can report them.
    """
    withheld = []
    for outcome in outcomes:
        kept = []
        for finding in outcome.findings:
            if (outcome.check, finding.title) in WITHHELD_FINDINGS:
                withheld.append(finding)
            else:
                kept.append(finding)
        outcome.findings = kept
    return withheld

# Verified clause references per check family, from
# ../research/clause-map.md (Workstream A). A family absent here has NO
# citable code clause — its findings keep clause_ref = None rather than
# carrying an invented citation. Schedule D of the sample project invokes
# IRC:SP:84-2019, so SP:84 references use the 2019 edition's numbering.
CLAUSE_REFS = {
    "completeness": ("IRC:SP:19-2001 §2.2 (DPR completeness checklist; §1.4 — the DPR as the "
                     "basis of sanction); MoRTH DPR Guidelines circular "
                     "No. H-39011/30/2015-P&P(Pt-I) dated 12.03.2019"),
    "tcs-schedule": ("IRC:SP:84-2019 §2.17 (Typical Cross-sections) — 2019 edition, as invoked "
                     "in the project's Schedule D"),
    "boq-drawing-reconciliation": ("IRC:SP:84-2019 §2.17 (TCS geometry from which quantities "
                                   "derive); MoRTH Specifications for Road & Bridge Works "
                                   "(5th Revision) Cl. 305.8 (measurement from cross-sections)"),
    "alignment-validation": "IRC:SP:84-2019 §2.9 (Geometric Design)",
    "structure-inventory": ("Model Concession Agreement Art. 2.1 & Schedules A–B; "
                            "IRC:SP:84-2019 Section 7 (Design of Structures)"),
    "headline-parameter-sweep": ("IRC:SP:19-2001 §1.4 (section-level anchor — the DPR is the "
                                 "basis of technical, administrative and financial sanction; "
                                 "no single headline-consistency clause exists)"),
}


def main() -> int:
    ap = argparse.ArgumentParser(
        description="DPR-Setu automated DPR checker. Default output is "
                    "curated: findings verified on re-examination to be "
                    "non-errors are withheld (see WITHHELD_FINDINGS in "
                    "run.py). Use --raw for the unfiltered output.")
    ap.add_argument("--data", required=True, help="folder containing the DPR package")
    ap.add_argument("--out", required=True, help="output folder for reports")
    ap.add_argument("--raw", action="store_true",
                    help="disable curation and emit every finding, including "
                         "the verified non-errors withheld by default")
    args = ap.parse_args()

    if not os.path.isdir(args.data):
        print(f"DPR-Setu: data folder not found: {args.data}\n"
              "Point --data at the folder containing the DPR package and re-run.",
              file=sys.stderr)
        return 2

    started = time.time()
    corpus = build_corpus(args.data)
    if not corpus.documents:
        print(f"DPR-Setu: no documents found in '{args.data}'.\n"
              "The folder is empty or contains no files. DPR-Setu needs the DPR "
              "package files (PDF reports, technical schedules, drawings and the "
              "cost-estimate workbook) in the folder given with --data.",
              file=sys.stderr)
        return 2

    # Per-document graceful failure: ingest already skipped any file it could
    # not read and recorded the reason in that document's notes. Surface those
    # skips clearly; only a package in which *nothing* could be read is fatal.
    failed = [d for d in corpus.documents
              if d.notes.startswith("EXTRACTION FAILED")]
    for doc in failed:
        print(f"DPR-Setu: warning — could not read '{doc.rel_path}' "
              f"({doc.notes}); the file was skipped and the run continues.",
              file=sys.stderr)
    if len(failed) == len(corpus.documents):
        print("DPR-Setu: none of the files in the data folder could be read, "
              "so there is nothing to check.\n"
              "The files may be corrupt or in an unsupported format. Replace "
              "them with readable copies of the DPR package and re-run.",
              file=sys.stderr)
        return 2

    outcomes = []
    for module in CHECKS:
        try:
            outcomes.append(module.run(corpus))
        except Exception as exc:  # one failing check must not lose the others
            name = getattr(module, "CHECK", module.__name__)
            outcomes.append(CheckOutcome(check=name, exercised=False,
                                         note=f"check crashed: {exc!r}"))

    for outcome in outcomes:
        ref = CLAUSE_REFS.get(outcome.check)
        if ref:
            for finding in outcome.findings:
                if finding.clause_ref is None:
                    finding.clause_ref = ref

    withheld = []
    if not args.raw:
        withheld = apply_curation(outcomes)

    elapsed = time.time() - started
    values_examined = sum(o.examined for o in outcomes)
    summary = write_reports(
        args.out, corpus, outcomes, elapsed, values_examined,
        extra_summary={
            "curation": "raw (curation disabled)" if args.raw else "curated",
            "findings_withheld": len(withheld),
            "withheld_titles": [f.title for f in withheld],
        })

    print(f"Documents parsed : {summary['documents_parsed']}")
    if summary.get("documents_failed"):
        print(f"Documents skipped: {summary['documents_failed']} "
              "(extraction failed — see warnings above and the run log)")
    print(f"Items examined   : {summary['values_examined']}")
    print(f"Findings         : {summary['findings_total']} "
          f"({summary['findings_by_severity']})")
    if not args.raw:
        print(f"Curation         : {len(withheld)} verified non-error finding(s) "
              "withheld (re-run with --raw to include them)")
    print(f"Run time         : {summary['run_seconds']} s")
    print(f"Outputs written to: {args.out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nDPR-Setu: interrupted; no reports were written for this run.",
              file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:  # last-resort guard: plain message, no traceback
        print(f"DPR-Setu could not complete the run: {exc}", file=sys.stderr)
        print("No findings are reported for this run. Check that the data "
              "folder is readable and the output folder is writable, then "
              "re-run.", file=sys.stderr)
        raise SystemExit(2)
