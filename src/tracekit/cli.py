"""
tracekit command line

    tracekit report -r requirements.csv -t tests.csv -R results.csv -o report/
    tracekit report ... -s clauses.csv --standard "IEC 60601-1"   (trace a standard or customer spec)
    tracekit report ... --gate --min-coverage 95      (exit code 1 if the gate fails, for CI)
    tracekit gui                                       (point-and-click window)
    tracekit demo                                      (runs on the bundled example data)

Inputs can be .csv (comma, semicolon or tab) or .xlsx.
"""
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
    d = sub.add_parser("demo", help="run on the bundled example data")
    d.add_argument("-o", "--out", default="trace_report_demo")
    a = p.parse_args(argv)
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
