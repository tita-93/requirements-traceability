"""tracekit command line: report, pdf, gui and demo."""
from __future__ import annotations

import argparse
import os
import sys

from .analysis import analyze
from .io import load_clauses, load_requirements, load_results, load_tests
from .report import write_all

DEMO_DIR = os.path.join(os.path.dirname(__file__), "demo_data")


def run(req, tests, results, out, project, gate, min_cov, allow_failed,
        clauses=None, standard="") -> int:
    rep = analyze(load_requirements(req), load_tests(tests), load_results(results),
                  load_clauses(clauses, standard), standard)
    reasons = rep.gate(min_cov, allow_failed) if gate else None
    files = write_all(rep, out, project, reasons)
    print(f"Requirements : {len(rep.requirements)}")
    print(f"Coverage     : {rep.coverage_pct:.1f}%   Verified: {rep.verified_pct:.1f}%")
    if rep.clauses:
        print(f"Standard     : {rep.standard or rep.clauses[0].clause.standard}: {len(rep.applicable_clauses)} clauses, "
              f"covered {rep.clause_coverage_pct:.1f}%, verified {rep.clause_verified_pct:.1f}%")
        open_c = [c.clause.clause_id for c in rep.applicable_clauses if c.status not in ("VERIFIED", "OTHER_METHOD")]
        if open_c:
            print(f"Open clauses : {', '.join(open_c)}")
    for s in ("FAILED", "NOT_COVERED", "BLOCKED", "NOT_RUN"):
        if rep.count(s):
            ids = ", ".join(r.req.req_id for r in rep.requirements if r.status == s)
            print(f"{s:<13}: {ids}")
    if rep.orphan_tests:
        print(f"Orphan tests : {', '.join(rep.orphan_tests)}")
    for f in files:
        print("saved", f)
    if reasons is not None:
        print("GATE PASSED" if not reasons else "GATE BLOCKED: " + "; ".join(reasons))
        return 0 if not reasons else 1
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tracekit", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="build the traceability report")
    r.add_argument("-r", "--requirements", required=True)
    r.add_argument("-t", "--tests", required=True)
    r.add_argument("-R", "--results")
    r.add_argument("-s", "--standard-clauses", help="clause list of ANY standard or spec (CSV/XLSX)")
    r.add_argument("--standard", default="", help="name of the standard, e.g. 'IEC 60601-1:2005+A2'")
    r.add_argument("-o", "--out", default="trace_report")
    r.add_argument("--project", default="Project")
    r.add_argument("--gate", action="store_true", help="apply the release gate (exit 1 if it fails)")
    r.add_argument("--min-coverage", type=float, default=100.0)
    r.add_argument("--allow-failed", action="store_true")
    sub.add_parser("gui", help="open the point-and-click window")
    pp = sub.add_parser("pdf", help="read clauses and 'shall' statements from a standard or spec PDF")
    pp.add_argument("pdf")
    pp.add_argument("-o", "--out", default="clauses.csv", help="clause list CSV to write")
    pp.add_argument("--requirements", help="also write draft requirements (one per 'shall') to this CSV")
    pp.add_argument("--standard", default="", help="name of the standard")
    pp.add_argument("--depth", type=int, default=6, help="max clause depth, e.g. 2 = 4.1 but not 4.1.1")
    pp.add_argument("--include-should", action="store_true", help="draft requirements also from 'should'")
    pp.add_argument("--all-applicable", action="store_true", help="do not exclude clauses without 'shall'")
    d = sub.add_parser("demo", help="run on the bundled example data")
    d.add_argument("-o", "--out", default="trace_report_demo")
    a = p.parse_args(argv)
    if a.cmd == "pdf":
        from .pdfimport import extract_clauses, save_clauses_csv, save_draft_requirements
        cl = extract_clauses(a.pdf, a.depth, only_with_shall=not a.all_applicable)
        n_shall = sum(len(c.shall) for c in cl)
        print(f"{len(cl)} clauses found, {sum(c.applicable for c in cl)} applicable, {n_shall} 'shall' statements")
        for c in cl:
            print(f"  {'[x]' if c.applicable else '[ ]'} {c.clause_id:<10} {c.title[:60]:<60} shall {len(c.shall)}")
        print("saved", save_clauses_csv(cl, a.out, a.standard))
        if a.requirements:
            print("saved", save_draft_requirements(cl, a.requirements, include_should=a.include_should))
        print("Review the CSV (applicable column), then use it with: tracekit report -s", a.out, "...")
        return 0
    if a.cmd == "gui":
        from .gui import main as gui_main
        gui_main()
        return 0
    if a.cmd == "demo":
        j = lambda n: os.path.join(DEMO_DIR, n)
        return run(j("requirements.csv"), j("tests.csv"), j("results.csv"), a.out,
                   "Demo: smart charger", True, 100.0, False,
                   j("standard_clauses.csv"), "DPS-01 Demo product spec")
    return run(a.requirements, a.tests, a.results, a.out, a.project, a.gate,
               a.min_coverage, a.allow_failed, a.standard_clauses, a.standard)


if __name__ == "__main__":
    sys.exit(main())
