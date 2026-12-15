"""
analysis.py
Builds the traceability matrix and decides the status of every requirement.

Requirement status (worst first):
    FAILED        at least one linked test's latest result is FAIL
    NOT_COVERED   no test is linked to it (and its method is Test)
    BLOCKED       a linked test is BLOCKED
    NOT_RUN       linked tests exist but at least one has no result yet
    VERIFIED      every linked test's latest result is PASS
    OTHER_METHOD  verified by Inspection / Analysis / Demonstration, not by test

Only the LATEST result of each test counts (by date, then file order), so
re-runs after a fix are handled correctly.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from .io import Clause, Requirement, TestCase, TestResult

STATUS_ORDER = ["FAILED", "NOT_COVERED", "BLOCKED", "NOT_RUN", "VERIFIED", "OTHER_METHOD"]
HIGH_RISK = {"high", "h", "critical", "a", "c", "class c", "safety", "1", "p1", "major"}


@dataclass
class ReqStatus:
    req: Requirement
    tests: List[str]
    results: Dict[str, str]
    status: str

    @property
    def high_risk(self) -> bool:
        return self.req.risk.strip().lower() in HIGH_RISK


@dataclass
class ClauseStatus:
    clause: Clause
    reqs: List[str]
    req_status: Dict[str, str]
    status: str
    # VERIFIED / OTHER_METHOD : all its requirements verified
    # FAILED / BLOCKED / NOT_RUN : worst state of its requirements (an untested requirement counts as NOT_RUN)
    # NOT_COVERED : no requirement implements this clause
    # NOT_APPLICABLE : marked not applicable in the clause list


@dataclass
class TraceReport:
    requirements: List[ReqStatus]
    tests: List[TestCase]
    latest: Dict[str, TestResult]
    orphan_tests: List[str] = field(default_factory=list)       # test links to no known req
    unknown_links: Dict[str, List[str]] = field(default_factory=dict)  # test -> unknown req ids
    tests_without_result: List[str] = field(default_factory=list)
    results_unknown_test: List[str] = field(default_factory=list)
    clauses: List[ClauseStatus] = field(default_factory=list)
    standard: str = ""
    unknown_clause_refs: Dict[str, List[str]] = field(default_factory=dict)  # req -> unknown clause ids

    # ---- metrics --------------------------------------------------------
    def count(self, status: str) -> int:
        return sum(1 for r in self.requirements if r.status == status)

    @property
    def testable(self) -> List[ReqStatus]:
        return [r for r in self.requirements if r.status != "OTHER_METHOD"]

    @property
    def coverage_pct(self) -> float:
        t = self.testable
        return 100.0 * sum(1 for r in t if r.tests) / len(t) if t else 100.0

    @property
    def verified_pct(self) -> float:
        t = self.testable
        return 100.0 * sum(1 for r in t if r.status == "VERIFIED") / len(t) if t else 100.0

    @property
    def applicable_clauses(self) -> List[ClauseStatus]:
        return [c for c in self.clauses if c.status != "NOT_APPLICABLE"]

    @property
    def clause_coverage_pct(self) -> float:
        a = self.applicable_clauses
        return 100.0 * sum(1 for c in a if c.reqs) / len(a) if a else 100.0

    @property
    def clause_verified_pct(self) -> float:
        a = self.applicable_clauses
        return 100.0 * sum(1 for c in a if c.status in ("VERIFIED", "OTHER_METHOD")) / len(a) if a else 100.0

    def clause_count(self, status: str) -> int:
        return sum(1 for c in self.clauses if c.status == status)

    @property
    def high_risk_open(self) -> List[ReqStatus]:
        return [r for r in self.requirements if r.high_risk and r.status not in ("VERIFIED", "OTHER_METHOD")]

    def gate(self, min_coverage: float = 100.0, allow_failed: bool = False,
             require_high_risk_verified: bool = True,
             min_clause_coverage: Optional[float] = None) -> List[str]:
        """Release gate. Returns the reasons it fails (empty list = gate passed).
        min_clause_coverage: if a standard is loaded, the share of applicable
        clauses that must be covered by requirements (default: same as min_coverage)."""
        reasons = []
        if self.clauses:
            need = min_coverage if min_clause_coverage is None else min_clause_coverage
            if self.clause_coverage_pct + 1e-9 < need:
                missing = ", ".join(c.clause.clause_id for c in self.applicable_clauses if not c.reqs)
                reasons.append(f"standard clauses covered {self.clause_coverage_pct:.1f}% < {need:.1f}% "
                               f"(missing: {missing})")
        if self.coverage_pct + 1e-9 < min_coverage:
            reasons.append(f"coverage {self.coverage_pct:.1f}% < {min_coverage:.1f}%")
        if not allow_failed and self.count("FAILED"):
            reasons.append(f"{self.count('FAILED')} requirement(s) with failing tests")
        if require_high_risk_verified and self.high_risk_open:
            ids = ", ".join(r.req.req_id for r in self.high_risk_open)
            reasons.append(f"high risk requirement(s) not verified: {ids}")
        return reasons


def latest_results(results: Sequence[TestResult]) -> Dict[str, TestResult]:
    latest: Dict[str, TestResult] = {}
    for i, r in enumerate(results):
        prev = latest.get(r.test_id)
        if prev is None or (r.date or "") >= (prev.date or ""):
            latest[r.test_id] = r
    return latest


def _status(req: Requirement, results: List[str]) -> str:
    method = (req.method or "Test").strip().lower()
    if not results:
        return "NOT_COVERED" if method in ("test", "t", "") else "OTHER_METHOD"
    if "FAIL" in results:
        return "FAILED"
    if "BLOCKED" in results:
        return "BLOCKED"
    if any(r != "PASS" for r in results):
        return "NOT_RUN"
    return "VERIFIED"


def analyze(requirements: Sequence[Requirement], tests: Sequence[TestCase],
            results: Sequence[TestResult] = (), clauses: Sequence[Clause] = (),
            standard: str = "") -> TraceReport:
    req_ids = OrderedDict((r.req_id, r) for r in requirements)
    links: Dict[str, List[str]] = {rid: [] for rid in req_ids}
    unknown: Dict[str, List[str]] = {}
    orphans: List[str] = []
    for t in tests:
        known = [rid for rid in t.req_ids if rid in req_ids]
        bad = [rid for rid in t.req_ids if rid not in req_ids]
        for rid in known:
            links[rid].append(t.test_id)
        if bad:
            unknown[t.test_id] = bad
        if not known:
            orphans.append(t.test_id)

    latest = latest_results(results)
    test_ids = {t.test_id for t in tests}
    statuses = []
    for rid, req in req_ids.items():
        res = {tid: (latest[tid].result if tid in latest else "NOT_RUN") for tid in links[rid]}
        statuses.append(ReqStatus(req, links[rid], res, _status(req, list(res.values()))))
    # ---- standard layer: clause -> requirements -> tests -> results
    rank = {s: i for i, s in enumerate(STATUS_ORDER)}
    clause_ids = OrderedDict((c.clause_id, c) for c in clauses)
    by_clause: Dict[str, List[str]] = {cid: [] for cid in clause_ids}
    unknown_refs: Dict[str, List[str]] = {}
    req_status = {s.req.req_id: s.status for s in statuses}
    for req in requirements:
        bad = [c for c in req.clauses if c not in clause_ids]
        if bad and clause_ids:
            unknown_refs[req.req_id] = bad
        for c in req.clauses:
            if c in by_clause:
                by_clause[c].append(req.req_id)
    clause_statuses = []
    for cid, cl in clause_ids.items():
        rs = {rid: req_status[rid] for rid in by_clause[cid]}
        if not cl.applicable:
            st = "NOT_APPLICABLE"
        elif not rs:
            st = "NOT_COVERED"
        else:
            st = min(rs.values(), key=lambda s: rank.get(s, 99))
            if st == "NOT_COVERED":      # a requirement exists but has no test yet
                st = "NOT_RUN"
        clause_statuses.append(ClauseStatus(cl, by_clause[cid], rs, st))

    return TraceReport(
        clauses=clause_statuses, standard=standard, unknown_clause_refs=unknown_refs,
        requirements=statuses, tests=list(tests), latest=latest,
        orphan_tests=orphans, unknown_links=unknown,
        tests_without_result=[t.test_id for t in tests if t.test_id not in latest],
        results_unknown_test=sorted({r.test_id for r in results if r.test_id not in test_ids}),
    )
