import os

from tracekit import analyze, load_requirements, load_results, load_tests
from tracekit.cli import DEMO_DIR, main
from tracekit.io import Requirement, normalize_result, split_ids
from tracekit.io import TestCase as TCase, TestResult as TResult


def demo():
    j = lambda n: os.path.join(DEMO_DIR, n)
    return analyze(load_requirements(j("requirements.csv")), load_tests(j("tests.csv")),
                   load_results(j("results.csv")))


def status(rep, rid):
    return next(r.status for r in rep.requirements if r.req.req_id == rid)


def test_demo_statuses():
    rep = demo()
    assert status(rep, "REQ-001") == "VERIFIED"
    assert status(rep, "REQ-003") == "VERIFIED"      # failed first, latest re-run passed
    assert status(rep, "REQ-007") == "FAILED"
    assert status(rep, "REQ-009") == "BLOCKED"
    assert status(rep, "REQ-016") == "NOT_COVERED"
    assert status(rep, "REQ-012") == "OTHER_METHOD"  # inspection, not test
    assert status(rep, "REQ-002") == "NOT_RUN"       # TC-13 never executed
    assert rep.orphan_tests == ["TC-14"]
    assert rep.unknown_links == {"TC-14": ["REQ-099"]}


def test_gate():
    rep = demo()
    reasons = rep.gate(min_coverage=90, allow_failed=True, require_high_risk_verified=False)
    assert reasons == []
    assert len(rep.gate()) == 3


def test_parsing_helpers():
    assert split_ids("REQ-1; REQ-2,REQ-3 | REQ-4") == ["REQ-1", "REQ-2", "REQ-3", "REQ-4"]
    assert normalize_result("Passed") == "PASS"
    assert normalize_result("") == "NOT_RUN"


def test_semicolon_csv_and_aliases(tmp_path):
    p = tmp_path / "req.csv"
    p.write_text("Requirement ID;Summary;Priority\nR1;First;High\n", encoding="utf-8")
    reqs = load_requirements(str(p))
    assert reqs[0].req_id == "R1" and reqs[0].risk == "High"


def test_minimal_api():
    rep = analyze([Requirement("A"), Requirement("B")], [TCase("T1", req_ids=["A"])],
                  [TResult("T1", "PASS")])
    assert rep.coverage_pct == 50.0 and rep.verified_pct == 50.0


def test_cli_demo_writes_files(tmp_path):
    code = main(["demo", "-o", str(tmp_path)])
    assert code == 1  # demo data is built to fail the gate
    for f in ("traceability_report.html", "traceability_matrix.xlsx", "requirement_status.csv"):
        assert (tmp_path / f).exists()
