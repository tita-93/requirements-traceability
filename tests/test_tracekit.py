import os
import pytest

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
    assert status(rep, "REQ-003") == "VERIFIED"  # failed first, latest re-run passed
    assert status(rep, "REQ-007") == "FAILED"
    assert status(rep, "REQ-009") == "BLOCKED"
    assert status(rep, "REQ-016") == "NOT_COVERED"
    assert status(rep, "REQ-012") == "OTHER_METHOD"  # inspection, not test
    assert status(rep, "REQ-002") == "NOT_RUN"  # TC-13 never executed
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


def test_standard_layer():
    from tracekit import load_clauses
    j = lambda n: os.path.join(DEMO_DIR, n)
    rep = analyze(load_requirements(j("requirements.csv")), load_tests(j("tests.csv")),
                  load_results(j("results.csv")), load_clauses(j("standard_clauses.csv")), "DPS-01")
    st = {c.clause.clause_id: c.status for c in rep.clauses}
    assert st["3.3"] == "VERIFIED"
    assert st["3.4"] == "FAILED"
    assert st["3.1"] == "NOT_RUN"  # REQ-016 has no test yet
    assert st["7.2"] == "NOT_COVERED"  # no requirement for this clause
    assert st["8.1"] == "NOT_APPLICABLE"
    assert st["6.1"] == "OTHER_METHOD"
    assert len(rep.applicable_clauses) == 12
    assert rep.clause_coverage_pct == pytest.approx(100 * 11 / 12)
    assert any("standard clauses" in r for r in rep.gate())


def test_clause_refs_with_spaces(tmp_path):
    from tracekit import load_clauses
    (tmp_path / "c.csv").write_text("clause,title\nClause 5,Thing\n")
    (tmp_path / "r.csv").write_text("id,title,source\nR1,a,Clause 5; Clause 9\n")
    reqs = load_requirements(str(tmp_path / "r.csv"))
    assert reqs[0].clauses == ["Clause 5", "Clause 9"]
    rep = analyze(reqs, [], [], load_clauses(str(tmp_path / "c.csv")))
    assert rep.unknown_clause_refs == {"R1": ["Clause 9"]}


def test_pdf_demo_spec(tmp_path):
    from tracekit.pdfimport import extract_clauses, save_draft_requirements
    cl = extract_clauses(os.path.join(DEMO_DIR, "DPS-01_demo_spec.pdf"))
    ids = [c.clause_id for c in cl]
    assert ids[:5] == ["1", "2", "3", "3.1", "3.2"] and "8.1" in ids
    c33 = next(c for c in cl if c.clause_id == "3.3")
    assert len(c33.shall) == 3 and c33.applicable
    assert not next(c for c in cl if c.clause_id == "1").applicable  # scope has no 'shall'
    assert sum(len(c.shall) for c in cl) == 18
    draft = save_draft_requirements(cl, str(tmp_path / "d.csv"))
    reqs = load_requirements(draft)
    assert len(reqs) == 18 and reqs[0].clauses == ["3.1"]


def test_pdf_heading_rules():
    from tracekit.pdfimport import parse_clauses
    pages = [
        ["Contents", "1 Scope", "2 Requirements", "2.1 Input", "Footer text", "1"],
        ["1 Scope", "This document covers chargers.", "Footer text", "2"],
        ["2 Requirements", "2.1 Input", "The input shall be 4.5 V to", "5.5 V. It", "4.5 V to 5.5 V is typical.",
         "2.1.1.1 Skipped level", "Footer text", "3"],
    ]
    cl = parse_clauses(pages)
    assert [c.clause_id for c in cl] == ["1", "2", "2.1"]  # contents page dropped, unit line and level jump ignored
    assert cl[2].shall == ["The input shall be 4.5 V to 5.5 V."]


def test_exports_block_formula_injection(tmp_path):
    from openpyxl import load_workbook
    from tracekit.io import Requirement as Req
    from tracekit.report import write_all
    rep = analyze([Req("R1", '=HYPERLINK("http://evil","x")')], [], [])
    write_all(rep, str(tmp_path))
    cell = load_workbook(tmp_path / "traceability_matrix.xlsx")["Matrix"]["B2"].value
    assert cell.startswith("'=")
    assert "'=HYPERLINK" in (tmp_path / "requirement_status.csv").read_text()
