"""
io.py
Reads requirements, tests and results from CSV or Excel (.xlsx).

Column names are matched case-insensitively and common aliases are
accepted, so exports from Jira, Polarion, DOORS, Excel trackers or test
frameworks usually work without editing. See COLUMN_ALIASES.
"""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

COLUMN_ALIASES: Dict[str, List[str]] = {
    "req_id": ["req_id", "requirement_id", "requirement", "id", "req", "key"],
    "title": ["title", "name", "summary", "description", "text"],
    "risk": ["risk", "priority", "criticality", "severity", "safety_class"],
    "method": ["method", "verification_method", "verification", "vm"],
    "test_id": ["test_id", "test", "testcase", "test_case", "tc_id", "id", "key"],
    "req_ids": ["req_ids", "requirements", "requirement_ids", "covers", "verifies", "links", "traces"],
    "result": ["result", "status", "verdict", "outcome"],
    "date": ["date", "executed", "run_date", "timestamp", "time"],
    "run_id": ["run_id", "run", "build", "execution", "cycle"],
    "notes": ["notes", "comment", "comments", "remark"],
    "clause_id": ["clause_id", "clause", "section", "paragraph", "ref", "reference", "id", "key"],
    "clauses": ["clauses", "clause_ids", "standard_ref", "standard_refs", "source", "sources",
                "parent", "parents", "derived_from", "trace_to_standard", "reference", "references"],
    "standard": ["standard", "norm", "document", "spec", "specification"],
    "applicable": ["applicable", "applicability", "in_scope", "relevant"],
}

RESULT_MAP = {
    "pass": "PASS", "passed": "PASS", "ok": "PASS", "success": "PASS", "p": "PASS",
    "fail": "FAIL", "failed": "FAIL", "nok": "FAIL", "error": "FAIL", "f": "FAIL",
    "blocked": "BLOCKED", "skip": "NOT_RUN", "skipped": "NOT_RUN",
    "not run": "NOT_RUN", "not_run": "NOT_RUN", "notrun": "NOT_RUN", "": "NOT_RUN",
}


@dataclass
class Requirement:
    req_id: str
    title: str = ""
    risk: str = ""
    method: str = "Test"
    clauses: List[str] = field(default_factory=list)   # standard clauses this requirement implements


@dataclass
class Clause:
    clause_id: str
    title: str = ""
    standard: str = ""
    applicable: bool = True


@dataclass
class TestCase:
    test_id: str
    title: str = ""
    req_ids: List[str] = field(default_factory=list)


@dataclass
class TestResult:
    test_id: str
    result: str
    date: str = ""
    run_id: str = ""
    notes: str = ""


def _read_rows(path: str) -> List[Dict[str, str]]:
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise RuntimeError("Reading Excel needs openpyxl: pip install openpyxl") from exc
        ws = load_workbook(path, read_only=True, data_only=True).active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        head = [str(h or "").strip() for h in rows[0]]
        return [{head[i]: ("" if v is None else str(v)) for i, v in enumerate(r) if i < len(head)}
                for r in rows[1:] if any(v not in (None, "") for v in r)]
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [dict(r) for r in csv.DictReader(f, dialect=dialect)]


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _pick(row: Dict[str, str], key: str, exclude: tuple = ()) -> str:
    normed = {_norm(k): v for k, v in row.items() if k is not None}
    for alias in COLUMN_ALIASES[key]:
        if alias in normed and alias not in exclude:
            return (normed[alias] or "").strip()
    return ""


def split_ids(text: str) -> List[str]:
    return [p.strip() for p in re.split(r"[;,|\n ]+", text or "") if p.strip()]


def split_refs(text: str) -> List[str]:
    """Clause references may contain spaces ("Clause 5.2"), so split on ; , | only."""
    return [p.strip() for p in re.split(r"[;,|\n]+", text or "") if p.strip()]


def load_requirements(path: str) -> List[Requirement]:
    out = []
    for r in _read_rows(path):
        rid = _pick(r, "req_id")
        if rid:
            out.append(Requirement(rid, _pick(r, "title"), _pick(r, "risk"),
                                   _pick(r, "method") or "Test", split_refs(_pick(r, "clauses"))))
    return out


NOT_APPLICABLE = {"no", "n", "false", "0", "n/a", "na", "not applicable", "excluded"}


def load_clauses(path: Optional[str], standard: str = "") -> List[Clause]:
    """Clauses of ANY standard or customer spec: one row per clause.
    Columns: clause_id, title, (optional) standard, (optional) applicable."""
    if not path:
        return []
    out = []
    for r in _read_rows(path):
        cid = _pick(r, "clause_id")
        if cid:
            app = _pick(r, "applicable").strip().lower() not in NOT_APPLICABLE
            out.append(Clause(cid, _pick(r, "title"), _pick(r, "standard") or standard, app))
    return out


def load_tests(path: str) -> List[TestCase]:
    out = []
    for r in _read_rows(path):
        tid = _pick(r, "test_id")
        if tid:
            out.append(TestCase(tid, _pick(r, "title"), split_ids(_pick(r, "req_ids"))))
    return out


def normalize_result(text: str) -> str:
    return RESULT_MAP.get((text or "").strip().lower(), (text or "").strip().upper() or "NOT_RUN")


def load_results(path: Optional[str]) -> List[TestResult]:
    if not path:
        return []
    out = []
    for r in _read_rows(path):
        tid = _pick(r, "test_id")
        if tid:
            out.append(TestResult(tid, normalize_result(_pick(r, "result")), _pick(r, "date"),
                                  _pick(r, "run_id"), _pick(r, "notes")))
    return out
