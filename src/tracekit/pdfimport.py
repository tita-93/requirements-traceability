"""Finds the clauses and the shall / should statements in a standard or specification PDF."""
from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import List, Optional

from .io import Clause
from .safe import safe_row

HEADING = re.compile(r"^((?:\d{1,2}(?:\.\d{1,3}){0,5})|(?:[A-H](?:\.\d{1,3}){1,5}))\.?\s+([A-Z(][^\n]{1,110})$")
TOC_LEADER = re.compile(r"\.{4,}|\s\d+\s*$")
PAGE_NO = re.compile(r"^\s*(page\s*)?\d+(\s*(of|/)\s*\d+)?\s*$", re.I)
SENTENCE_SPLIT = re.compile(r"(?<=[.;:])\s+(?=[A-Z(])")


@dataclass
class PdfClause:
    clause_id: str
    title: str
    text: str = ""
    shall: List[str] = field(default_factory=list)
    should: List[str] = field(default_factory=list)
    applicable: bool = True

    @property
    def level(self) -> int:
        return self.clause_id.count(".") + 1


def _key(cid: str):
    parts = cid.split(".")
    head = parts[0]
    first = (1, ord(head)) if head.isalpha() else (0, int(head))
    return first + tuple(int(p) for p in parts[1:])


def read_pdf_lines(path: str) -> List[List[str]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Reading PDF needs pypdf: pip install pypdf") from exc
    reader = PdfReader(path)
    pages = []
    for p in reader.pages:
        text = p.extract_text() or ""
        pages.append([ln.strip() for ln in text.splitlines() if ln.strip()])
    if not any(pages):
        raise RuntimeError("No text found in the PDF. It may be a scanned image: run OCR first.")
    return pages


def _drop_headers_footers(pages: List[List[str]]) -> List[str]:
    """Remove lines repeated on many pages (running headers, footers, copyright)."""
    counts = Counter(ln for pg in pages for ln in set(pg))
    limit = max(3, int(0.5 * len(pages)))
    lines = []
    for pg in pages:
        for ln in pg:
            if counts[ln] >= limit and not HEADING.match(ln):
                continue
            if PAGE_NO.match(ln):
                continue
            lines.append(ln)
    return lines


def parse_clauses(pages: List[List[str]], max_depth: int = 6) -> List[PdfClause]:
    lines = _drop_headers_footers(pages)
    clauses: List[PdfClause] = []
    seen = set()
    body: List[str] = []
    current: Optional[PdfClause] = None

    def close():
        if current is not None:
            current.text = " ".join(body).strip()
            for s in SENTENCE_SPLIT.split(current.text):
                s = s.strip()
                if re.search(r"\bshall\b", s, re.I):
                    current.shall.append(s)
                elif re.search(r"\bshould\b", s, re.I):
                    current.should.append(s)

    for ln in lines:
        m = HEADING.match(ln)
        is_heading = False
        if m and not TOC_LEADER.search(ln):
            cid, title = m.group(1), m.group(2).strip()
            words = title.split()
            looks_like_sentence = title.endswith((".", ",", ";")) or re.search(r"\b(shall|should|must)\b", title, re.I)
            starts_with_unit = bool(words) and words[0].rstrip(".,;:") in {"V", "A", "mA", "W", "Hz", "kHz", "MHz", "mm", "m", "s", "ms", "%", "dB"}
            depth_ok = cid.count(".") + 1 <= max_depth
            order_ok = (not clauses) or _key(cid) > _key(clauses[-1].clause_id)
            # a sub-clause may only go one level deeper than the previous clause
            jump_ok = (not clauses) or (cid.count(".") <= clauses[-1].clause_id.count(".") + 1)
            if (not looks_like_sentence and not starts_with_unit and depth_ok and order_ok and jump_ok
                    and cid not in seen and len(words) <= 16):
                is_heading = True
        # The first clause seen again means the earlier list was the contents page, so start over.
        if (m and clauses and m.group(1) == clauses[0].clause_id
                and m.group(2).strip().lower() == clauses[0].title.lower()):
            clauses, seen, body, current = [], set(), [], None
            is_heading = not TOC_LEADER.search(ln)
            cid, title = m.group(1), m.group(2).strip()
        if is_heading:
            close()
            current = PdfClause(cid, title)
            clauses.append(current)
            seen.add(cid)
            body = []
        elif current is not None:
            body.append(ln)
    close()
    return clauses


def extract_clauses(path: str, max_depth: int = 6, only_with_shall: bool = True) -> List[PdfClause]:
    """Clauses without any 'shall' statement start as not applicable when only_with_shall is True."""
    out = parse_clauses(read_pdf_lines(path), max_depth)
    if only_with_shall:
        for c in out:
            c.applicable = bool(c.shall)
    return out


def to_clauses(pdf_clauses: List[PdfClause], standard: str = "") -> List[Clause]:
    return [Clause(c.clause_id, c.title, standard, c.applicable) for c in pdf_clauses]


def save_clauses_csv(pdf_clauses: List[PdfClause], path: str, standard: str = "") -> str:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["standard", "clause_id", "title", "applicable", "shall_count", "should_count"])
        for c in pdf_clauses:
            w.writerow(safe_row([standard, c.clause_id, c.title, "yes" if c.applicable else "no",
                        len(c.shall), len(c.should)]))
    return path


def save_draft_requirements(pdf_clauses: List[PdfClause], path: str, prefix: str = "R",
                            include_should: bool = False) -> str:
    """Writes one draft requirement per 'shall' statement, linked to its clause."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["req_id", "title", "risk", "method", "clauses", "type"])
        for c in pdf_clauses:
            if not c.applicable:
                continue
            items = [("shall", s) for s in c.shall] + ([("should", s) for s in c.should] if include_should else [])
            for i, (kind, s) in enumerate(items, 1):
                w.writerow(safe_row([f"{prefix}-{c.clause_id}-{i}", s, "", "Test", c.clause_id,
                            "requirement" if kind == "shall" else "recommendation"]))
    return path
