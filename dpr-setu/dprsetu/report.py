"""Report generation: findings.json, findings-report.md, dashboard.html,
run-log.txt.

The HTML dashboard is a single self-contained file (inline CSS, no external
assets) so it can be opened anywhere, including inside the submission zip.
All content comes from the findings themselves — the report layer adds no
assertions of its own.
"""

from __future__ import annotations

import html
import json
import os
from collections import Counter
from typing import List

from .model import CheckOutcome, Finding, SEVERITIES

SEV_ORDER = {s: i for i, s in enumerate(SEVERITIES)}
SEV_COLORS = {"Critical": "#b3261e", "Major": "#e65100", "Minor": "#f9a825", "Advisory": "#546e7a"}


def _all_findings(outcomes: List[CheckOutcome]) -> List[Finding]:
    findings = [f for o in outcomes for f in o.findings]
    findings.sort(key=lambda f: (SEV_ORDER[f.severity], f.check, f.title))
    return findings


def validate_findings(findings: List[Finding]) -> None:
    """Build-time validation (the review pass, fix A2): an empty officer-facing field
    is a build error, not a silent omission. Every finding must carry a
    title, a description, a suggested action and a rule/logic reference
    before any report is written."""
    problems = []
    for f in findings:
        for field in ("title", "description", "suggested_action", "rule_reference"):
            if not (getattr(f, field, "") or "").strip():
                problems.append(f"{f.check}: finding '{f.title[:40]}' has an empty {field}")
    if problems:
        raise ValueError("findings validation failed (empty field = error):\n"
                         + "\n".join(problems))


def write_reports(out_dir: str, corpus, outcomes: List[CheckOutcome],
                  run_seconds: float, values_extracted: int,
                  extra_summary: dict = None) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    findings = _all_findings(outcomes)
    validate_findings(findings)
    counts = Counter(f.severity for f in findings)

    # "Parsed" counts only documents whose extraction succeeded; files that
    # failed extraction were skipped and are reported separately, never
    # silently counted as parsed (QA defect R2).
    failed_docs = [d for d in corpus.documents
                   if d.notes.startswith("EXTRACTION FAILED")]
    documents_parsed = len(corpus.documents) - len(failed_docs)

    payload = {
        "tool": "DPR-Setu prototype",
        "package": corpus.root,
        "documents": [vars(d) for d in corpus.documents],
        "summary": {
            "documents_parsed": documents_parsed,
            "documents_failed": len(failed_docs),
            "values_examined": values_extracted,
            "checks_run": [o.check for o in outcomes if o.exercised],
            "checks_not_exercised": [o.check for o in outcomes if not o.exercised],
            "findings_total": len(findings),
            "findings_by_severity": {s: counts.get(s, 0) for s in SEVERITIES},
            "run_seconds": round(run_seconds, 1),
            **(extra_summary or {}),
        },
        "checks": [o.to_dict() for o in outcomes],
        "findings": [f.to_dict() for f in findings],
    }
    with open(os.path.join(out_dir, "findings.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)

    # ---- Markdown report ----------------------------------------------------
    lines = []
    lines.append("# DPR-Setu — Findings Report")
    lines.append("")
    lines.append(f"Package reviewed: `{corpus.root}`  ")
    lines.append(f"Documents parsed: **{documents_parsed}**"
                 + (f" · Documents skipped (extraction failed): **{len(failed_docs)}**"
                    if failed_docs else "")
                 + f" · Items examined across checks: **{values_extracted}** · "
                 f"Run time: **{run_seconds:.1f} s**")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| Severity | Findings |")
    lines.append("|---|---|")
    for s in SEVERITIES:
        lines.append(f"| {s} | {counts.get(s, 0)} |")
    lines.append(f"| **Total** | **{len(findings)}** |")
    lines.append("")
    lines.append("## Check coverage")
    lines.append("")
    lines.append("| Check | Exercised | Items examined | Findings | Note |")
    lines.append("|---|---|---|---|---|")
    for o in outcomes:
        lines.append(f"| {o.check} | {'yes' if o.exercised else 'NO'} | {o.examined} | "
                     f"{len(o.findings)} | {o.note.strip()} |")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append("_Every finding below is generated from values actually extracted from the "
                 "documents; the evidence column gives the exact location so the reviewing "
                 "officer can verify each one in the source document._")
    lines.append("")
    for f in findings:
        lines.append(f"### [{f.severity}] {f.title}")
        lines.append("")
        lines.append(f"- **Check:** {f.check}")
        lines.append(f"- **Finding:** {f.description}")
        for ev in f.evidence:
            vals = ", ".join(f"{k} = {v}" for k, v in ev.values.items())
            lines.append(f"- **Evidence:** {ev.document} — {ev.location}: {ev.detail}"
                         + (f" ({vals})" if vals else ""))
        if f.rule_reference:
            lines.append(f"- **Rule / logic:** {f.rule_reference}")
        if getattr(f, "clause_ref", None):
            lines.append(f"- **Clause reference:** {f.clause_ref}")
        lines.append(f"- **Suggested action:** {f.suggested_action}")
        lines.append("")
    with open(os.path.join(out_dir, "findings-report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    # ---- HTML dashboard -------------------------------------------------------
    cards = "".join(
        f'<div class="card" style="border-top:6px solid {SEV_COLORS[s]}">'
        f"<div class='num'>{counts.get(s, 0)}</div><div>{s}</div></div>"
        for s in SEVERITIES)
    rows_html = []
    for f in findings:
        ev_html = "<br>".join(
            f"{html.escape(ev.document)} — {html.escape(str(ev.location))}: {html.escape(ev.detail)}"
            for ev in f.evidence)
        rows_html.append(
            f"<tr><td><span class='sev' style='background:{SEV_COLORS[f.severity]}'>"
            f"{f.severity}</span></td><td>{html.escape(f.check)}</td>"
            f"<td><b>{html.escape(f.title)}</b><br>{html.escape(f.description)}<br>"
            f"<i>Action: {html.escape(f.suggested_action)}</i></td><td>{ev_html}</td></tr>")
    coverage = "".join(
        f"<tr><td>{html.escape(o.check)}</td><td>{'yes' if o.exercised else 'NO'}</td>"
        f"<td>{o.examined}</td><td>{len(o.findings)}</td><td>{html.escape(o.note.strip())}</td></tr>"
        for o in outcomes)
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>DPR-Setu — Findings Dashboard</title>
<style>
body{{font-family:system-ui,Arial,sans-serif;margin:24px;color:#212121;background:#fafafa}}
h1{{font-size:22px}} .cards{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
.card{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px 20px;text-align:center}}
.card .num{{font-size:30px;font-weight:700}}
table{{border-collapse:collapse;width:100%;background:#fff;margin:12px 0}}
th,td{{border:1px solid #ddd;padding:8px;vertical-align:top;font-size:13px;text-align:left}}
th{{background:#eceff1}} .sev{{color:#fff;padding:2px 8px;border-radius:10px;font-size:12px}}
.small{{color:#555;font-size:13px}}
</style></head><body>
<h1>DPR-Setu — Automated DPR Review: Findings Dashboard</h1>
<p class="small">Documents parsed: {documents_parsed} · Items examined: {values_extracted} ·
Total findings: {len(findings)} · Run time: {run_seconds:.1f} s ·
<i>Machine-generated findings for review by the officer — DPR-Setu assists, the officer decides.</i></p>
<div class="cards">{cards}</div>
<h2>Findings</h2>
<table><tr><th>Severity</th><th>Check</th><th>Finding</th><th>Evidence</th></tr>
{''.join(rows_html) if rows_html else '<tr><td colspan="4">No findings.</td></tr>'}
</table>
<h2>Check coverage</h2>
<table><tr><th>Check</th><th>Exercised</th><th>Items examined</th><th>Findings</th><th>Note</th></tr>
{coverage}
</table>
</body></html>"""
    with open(os.path.join(out_dir, "dashboard.html"), "w", encoding="utf-8") as fh:
        fh.write(doc)

    # ---- Run log ---------------------------------------------------------------
    log = []
    log.append("DPR-Setu run log")
    log.append(f"Package: {corpus.root}")
    log.append(f"Run time: {run_seconds:.1f} s")
    log.append(f"Documents parsed: {documents_parsed}"
               + (f"; skipped (extraction failed): "
                  f"{', '.join(d.rel_path for d in failed_docs)}"
                  if failed_docs else ""))
    log.append("")
    log.append("Documents:")
    for d in corpus.documents:
        extra = f" pages/slides={d.pages}" if d.pages else ""
        extra += f" sheets={len(d.sheets)}" if d.sheets else ""
        extra += " [text sampled]" if d.text_sampled else ""
        log.append(f"  - {d.rel_path} ({d.kind}, {d.size_bytes/1e6:.2f} MB{extra})"
                   + (f" — {d.notes}" if d.notes else ""))
    log.append("")
    log.append(f"Items examined across all checks: {values_extracted}")
    log.append(f"Findings: {len(findings)} "
               f"({', '.join(f'{s}={counts.get(s, 0)}' for s in SEVERITIES)})")
    if extra_summary and extra_summary.get("findings_withheld"):
        log.append(f"Curation: {extra_summary['findings_withheld']} verified "
                   "non-error finding(s) withheld (re-run with --raw to "
                   "include them).")
    log.append("")
    for o in outcomes:
        log.append(f"[{o.check}] exercised={o.exercised} examined={o.examined} "
                   f"findings={len(o.findings)} note={o.note.strip()}")
    with open(os.path.join(out_dir, "run-log.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(log))

    return payload["summary"]
