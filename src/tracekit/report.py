"""
report.py
Writes the traceability report in three formats:
  * traceability_report.html : one self-contained page (summary cards,
                               charts, requirement table, issues). Opens
                               in any browser, easy to attach or archive.
  * traceability_matrix.xlsx : colour-coded requirement x test matrix plus
                               a status sheet and an issues sheet.
  * requirement_status.csv   : flat table for further processing.
"""
from __future__ import annotations

import base64
import csv
import html
import io
import os
from datetime import datetime
from typing import Dict, List, Optional

from .analysis import STATUS_ORDER, TraceReport

COLORS = {
    "VERIFIED": "#2e7d32", "FAILED": "#c62828", "NOT_COVERED": "#6d4c41",
    "BLOCKED": "#ef6c00", "NOT_RUN": "#9e9e9e", "OTHER_METHOD": "#1565c0",
    "PASS": "#2e7d32", "FAIL": "#c62828", "NOT_APPLICABLE": "#bdbdbd",
}
FILLS = {
    "VERIFIED": "C8E6C9", "PASS": "C8E6C9", "FAILED": "FFCDD2", "FAIL": "FFCDD2",
    "NOT_COVERED": "D7CCC8", "BLOCKED": "FFE0B2", "NOT_RUN": "EEEEEE", "OTHER_METHOD": "BBDEFB",
    "NOT_APPLICABLE": "F5F5F5",
}


def clause_rows(rep: TraceReport) -> List[Dict]:
    return [{
        "standard": c.clause.standard, "clause": c.clause.clause_id, "title": c.clause.title,
        "requirements": "; ".join(f"{r}={st}" for r, st in c.req_status.items()),
        "status": c.status,
    } for c in rep.clauses]


def _status_rows(rep: TraceReport) -> List[Dict]:
    return [{
        "req_id": r.req.req_id, "title": r.req.title, "risk": r.req.risk, "method": r.req.method,
        "tests": "; ".join(r.tests),
        "results": "; ".join(f"{t}={v}" for t, v in r.results.items()),
        "status": r.status,
    } for r in rep.requirements]


def write_csv(rep: TraceReport, path: str) -> str:
    rows = _status_rows(rep)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["req_id"])
        w.writeheader()
        w.writerows(rows)
    return path


def write_excel(rep: TraceReport, path: str) -> Optional[str]:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        return None
    wb = Workbook()
    bold = Font(bold=True)
    fill = lambda key: PatternFill("solid", fgColor=FILLS.get(key, "FFFFFF"))

    ws = wb.active
    ws.title = "Matrix"
    tests = [t.test_id for t in rep.tests]
    ws.append(["Requirement", "Title", "Risk", "Status"] + tests)
    for c in ws[1]:
        c.font = bold
        c.alignment = Alignment(text_rotation=90 if c.column > 4 else 0, horizontal="center")
    for r in rep.requirements:
        row = [r.req.req_id, r.req.title, r.req.risk, r.status]
        row += [r.results.get(t, "") for t in tests]
        ws.append(row)
        for c in ws[ws.max_row][3:]:
            if c.value:
                c.fill = fill(c.value)
                c.alignment = Alignment(horizontal="center")
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 42
    ws.column_dimensions["D"].width = 14
    for i in range(5, 5 + len(tests)):
        ws.column_dimensions[get_column_letter(i)].width = 7
    ws.freeze_panes = "E2"

    ws2 = wb.create_sheet("Status")
    rows = _status_rows(rep)
    if rows:
        ws2.append(list(rows[0]))
        for c in ws2[1]:
            c.font = bold
        for r in rows:
            ws2.append(list(r.values()))
            ws2.cell(ws2.max_row, 7).fill = fill(r["status"])

    if rep.clauses:
        wsS = wb.create_sheet("Standard", 0)
        wsS.append(["Standard", "Clause", "Title", "Requirements", "Status"])
        for c in wsS[1]:
            c.font = bold
        for r in clause_rows(rep):
            wsS.append(list(r.values()))
            wsS.cell(wsS.max_row, 5).fill = fill(r["status"])
        for col, w in zip("ABCDE", (26, 10, 36, 50, 16)):
            wsS.column_dimensions[col].width = w

    ws3 = wb.create_sheet("Issues")
    ws3.append(["Type", "Item", "Detail"])
    for c in ws3[1]:
        c.font = bold
    for kind, item, detail in _issues(rep):
        ws3.append([kind, item, detail])
    for sheet in (ws2, ws3):
        for col in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(col)].width = 22
    wb.save(path)
    return path


def _issues(rep: TraceReport):
    for c in rep.clauses:
        if c.status == "NOT_COVERED":
            yield ("Standard clause without requirement", c.clause.clause_id, c.clause.title)
    for r, ids in rep.unknown_clause_refs.items():
        yield ("Requirement links to unknown clause", r, ", ".join(ids))
    for r in rep.requirements:
        if r.status in ("FAILED", "NOT_COVERED", "BLOCKED", "NOT_RUN"):
            yield ("Requirement " + r.status.replace("_", " ").lower(), r.req.req_id, r.req.title)
    for t in rep.orphan_tests:
        yield ("Test without valid requirement link", t, "")
    for t, ids in rep.unknown_links.items():
        yield ("Test links to unknown requirement", t, ", ".join(ids))
    for t in rep.tests_without_result:
        yield ("Test never executed", t, "")
    for t in rep.results_unknown_test:
        yield ("Result for unknown test", t, "")


def _charts(rep: TraceReport) -> Dict[str, str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return {}
    out = {}
    counts = [(s, rep.count(s)) for s in STATUS_ORDER if rep.count(s)]
    fig, ax = plt.subplots(figsize=(5, 3.6))
    ax.pie([c for _, c in counts], labels=[f"{s.replace('_', ' ').title()} ({c})" for s, c in counts],
           colors=[COLORS[s] for s, _ in counts], startangle=90,
           wedgeprops=dict(width=0.45, edgecolor="white"), textprops=dict(fontsize=8))
    ax.set_title("Requirement status", fontsize=10)
    out["status"] = _png(fig)

    groups: Dict[str, Dict[str, int]] = {}
    for r in rep.requirements:
        key = r.req.risk or "unspecified"
        groups.setdefault(key, {s: 0 for s in STATUS_ORDER})[r.status] += 1
    fig, ax = plt.subplots(figsize=(5, 3.6))
    names = list(groups)
    bottom = [0] * len(names)
    for s in STATUS_ORDER:
        vals = [groups[n][s] for n in names]
        if any(vals):
            ax.bar(names, vals, bottom=bottom, color=COLORS[s], label=s.replace("_", " ").title())
            bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_title("Status by risk", fontsize=10)
    ax.set_ylabel("requirements")
    ax.legend(fontsize=7)
    ax.grid(axis="y", alpha=0.3)
    out["risk"] = _png(fig)
    return out


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=110)
    fig.clf()
    return base64.b64encode(buf.getvalue()).decode()


def write_html(rep: TraceReport, path: str, project: str = "Project",
               gate_reasons: Optional[List[str]] = None, save_charts_to: Optional[str] = None) -> str:
    e = html.escape
    charts = _charts(rep)
    if save_charts_to:
        os.makedirs(save_charts_to, exist_ok=True)
        for name, b64 in charts.items():
            with open(os.path.join(save_charts_to, f"chart_{name}.png"), "wb") as f:
                f.write(base64.b64decode(b64))
    gate_ok = gate_reasons is not None and not gate_reasons
    gate_html = ""
    if gate_reasons is not None:
        gate_html = (f'<div class="gate {"ok" if gate_ok else "bad"}">Release gate: '
                     f'{"PASSED" if gate_ok else "BLOCKED"}'
                     + ("" if gate_ok else "<ul>" + "".join(f"<li>{e(x)}</li>" for x in gate_reasons) + "</ul>")
                     + "</div>")
    cards = [("Requirements", len(rep.requirements), "#37474f"),
             ("Test coverage", f"{rep.coverage_pct:.0f}%", "#1565c0"),
             ("Verified", f"{rep.verified_pct:.0f}%", COLORS["VERIFIED"]),
             ("Failed", rep.count("FAILED"), COLORS["FAILED"]),
             ("Not covered", rep.count("NOT_COVERED"), COLORS["NOT_COVERED"]),
             ("High risk open", len(rep.high_risk_open), COLORS["BLOCKED"])]
    cards_html = "".join(f'<div class="card" style="border-top:4px solid {c}"><div class="v">{e(str(v))}</div>'
                         f'<div class="k">{e(k)}</div></div>' for k, v, c in cards)
    std_html = ""
    if rep.clauses:
        scards = [("Standard clauses", len(rep.applicable_clauses), "#37474f"),
                  ("Clauses covered", f"{rep.clause_coverage_pct:.0f}%", "#1565c0"),
                  ("Clauses verified", f"{rep.clause_verified_pct:.0f}%", COLORS["VERIFIED"]),
                  ("Clauses open", sum(1 for c in rep.applicable_clauses
                                       if c.status not in ("VERIFIED", "OTHER_METHOD")), COLORS["FAILED"])]
        srows = ""
        for c in rep.clauses:
            reqs = " ".join(f'<span class="pill" style="background:{COLORS[st]}">{e(r)}</span>'
                            for r, st in c.req_status.items()) or '<i style="color:#999">none</i>'
            srows += (f'<tr><td><b>{e(c.clause.clause_id)}</b></td><td>{e(c.clause.title)}</td>'
                      f'<td><span class="pill" style="background:{COLORS[c.status]}">{e(c.status.replace("_", " "))}</span></td>'
                      f'<td>{reqs}</td></tr>')
        std_name = rep.standard or (rep.clauses[0].clause.standard if rep.clauses else "")
        std_html = (f'<h2>Standard: {e(std_name)}</h2><div class="cards">'
                    + "".join(f'<div class="card" style="border-top:4px solid {c}"><div class="v">{e(str(v))}</div>'
                              f'<div class="k">{e(k)}</div></div>' for k, v, c in scards)
                    + '</div><table><tr><th>Clause</th><th>Title</th><th>Status</th><th>Requirements</th></tr>'
                    + srows + "</table>")
    imgs = "".join(f'<img src="data:image/png;base64,{b}" alt="{n}">' for n, b in charts.items())
    tests = [t.test_id for t in rep.tests]
    head = "".join(f'<th class="rot"><div>{e(t)}</div></th>' for t in tests)
    body = ""
    for r in rep.requirements:
        cells = "".join(
            f'<td class="c" style="background:#{FILLS.get(r.results[t], "FFFFFF")}" title="{e(t)}: {e(r.results[t])}">'
            f'{"✔" if r.results[t] == "PASS" else "✖" if r.results[t] == "FAIL" else "•"}</td>'
            if t in r.results else "<td></td>" for t in tests)
        body += (f'<tr><td><b>{e(r.req.req_id)}</b></td><td>{e(r.req.title)}</td><td>{e(r.req.risk)}</td>'
                 f'<td><span class="pill" style="background:{COLORS[r.status]}">{e(r.status.replace("_", " "))}</span></td>'
                 f'{cells}</tr>')
    issues = "".join(f"<tr><td>{e(a)}</td><td><b>{e(b)}</b></td><td>{e(c)}</td></tr>" for a, b, c in _issues(rep))
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Traceability report: {e(project)}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:32px;color:#222;background:#fafafa}}
h1{{margin:0}} .sub{{color:#666;margin:4px 0 20px}}
.cards{{display:flex;gap:12px;flex-wrap:wrap}} .card{{background:#fff;padding:14px 18px;border-radius:8px;
box-shadow:0 1px 3px #0002;min-width:120px}} .v{{font-size:26px;font-weight:700}} .k{{color:#666;font-size:13px}}
.gate{{margin:18px 0;padding:12px 16px;border-radius:8px;font-weight:700;color:#fff}} .ok{{background:#2e7d32}}
.bad{{background:#c62828}} .gate ul{{font-weight:400;margin:6px 0 0}}
.charts img{{max-width:48%;background:#fff;border-radius:8px;margin:12px 1% 0 0;box-shadow:0 1px 3px #0002}}
table{{border-collapse:collapse;background:#fff;margin-top:12px;font-size:13px}} td,th{{border:1px solid #ddd;padding:5px 8px}}
th{{background:#eceff1}} .rot{{height:110px;vertical-align:bottom;padding:4px}} .rot div{{writing-mode:vertical-rl;transform:rotate(180deg)}}
.c{{text-align:center;width:22px}} .pill{{color:#fff;border-radius:10px;padding:2px 8px;font-size:11px;white-space:nowrap}}
h2{{margin-top:32px}}
</style></head><body>
<h1>Traceability report</h1><div class="sub">{e(project)}{(" &middot; " + e(rep.standard)) if rep.standard else ""} &middot; generated {datetime.now():%Y-%m-%d %H:%M} &middot; tracekit</div>
<div class="cards">{cards_html}</div>{gate_html}<div class="charts">{imgs}</div>
{std_html}
<h2>Requirement to test matrix</h2>
<table><tr><th>Req</th><th>Title</th><th>Risk</th><th>Status</th>{head}</tr>{body}</table>
<h2>Issues to resolve ({sum(1 for _ in _issues(rep))})</h2>
<table><tr><th>Type</th><th>Item</th><th>Detail</th></tr>{issues}</table>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def write_all(rep: TraceReport, out_dir: str, project: str = "Project",
              gate_reasons: Optional[List[str]] = None) -> List[str]:
    os.makedirs(out_dir, exist_ok=True)
    files = [write_html(rep, os.path.join(out_dir, "traceability_report.html"), project, gate_reasons),
             write_csv(rep, os.path.join(out_dir, "requirement_status.csv"))]
    if rep.clauses:
        rows = clause_rows(rep)
        path = os.path.join(out_dir, "standard_clause_status.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        files.append(path)
    x = write_excel(rep, os.path.join(out_dir, "traceability_matrix.xlsx"))
    if x:
        files.append(x)
    return files
