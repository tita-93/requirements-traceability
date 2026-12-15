# requirements-traceability (tracekit)

**Requirements to test traceability in one command.**
Feed it your requirements, test cases and test results (CSV or Excel). Get a colour-coded traceability matrix, coverage metrics, a list of gaps to fix and a **release gate** you can run in CI.

Built for hardware and system V&V teams in regulated industries (medical ISO 13485 / IEC 62304, automotive ISO 26262 / ASPICE, industrial IEC 61508), where every requirement must be traced to evidence.

![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

![GUI](docs/images/gui_matrix.png)

---

## Three ways to use it

| You are... | Use |
|---|---|
| Not a programmer | **Windows app:** download `Traceability.exe` from [Releases](https://github.com/tita-93/requirements-traceability/releases), double-click, done |
| Comfortable with Python | **GUI:** `tracekit-gui`, or **command line:** `tracekit report ...` |
| Automating releases | **CI gate:** `tracekit report ... --gate` (exit code 1 blocks the pipeline) |

---

## The GUI

1. **Choose your files** with the Browse buttons: requirements, test cases, test results (CSV or Excel). Or press **Load demo files**.
2. **Set the release gate:** minimum coverage, high-risk rules, allow failed tests or not.
3. Press **Run**.

You get the gate verdict, the coverage cards, a colour-coded matrix, the issues list, charts, and buttons to open the HTML report and the Excel matrix.

| Issues tab | Charts tab |
|---|---|
| ![Issues](docs/images/gui_issues.png) | ![Charts](docs/images/gui_charts.png) |

---

## What it answers

| Question | Where you see it |
|---|---|
| Is every requirement covered by at least one test? | **Test coverage %**, "Not covered" list |
| Which requirements are actually verified (all linked tests passed)? | **Verified %**, status per requirement |
| What is failing, blocked or not run yet? | Status pills, Issues table |
| Are any **high risk** requirements still open? | "High risk open" card, release gate |
| Do tests point to requirements that don't exist? | Issues: orphan tests, unknown links |
| Can we release? | **Release gate**: PASSED or BLOCKED with reasons, exit code for CI |

---

## Install

**No Python:** download `Traceability.exe` from the [Releases](https://github.com/tita-93/requirements-traceability/releases) page (Windows).

**With Python 3.10+:**

```bash
pip install "tracekit[full] @ git+https://github.com/tita-93/requirements-traceability.git"
tracekit-gui          # open the window
```

`[full]` adds charts (matplotlib), Excel support (openpyxl) and GUI images (pillow). On Linux, the GUI also needs `sudo apt install python3-tk`.

## Try it in 10 seconds

```bash
tracekit demo
```

This runs on the bundled example (a small battery charger project with 16 requirements and 14 tests) and writes the report to `trace_report_demo/`.

## Use it on your project

```bash
tracekit report -r requirements.csv -t tests.csv -R results.csv -o report/ --project "My product"

# As a release gate in CI (exit code 1 if the gate fails)
tracekit report -r req.xlsx -t tests.xlsx -R results.csv --gate --min-coverage 95
```

---

## Input files

Three simple tables, CSV (comma, semicolon or tab) or Excel. Column names are flexible: exports from **Jira, Polarion, DOORS, Excel trackers or test frameworks** usually work as they are.

**requirements.csv**

| req_id | title | risk | method |
|---|---|---|---|
| REQ-001 | Charger shall accept 4.5 V to 5.5 V USB input | High | Test |
| REQ-012 | Enclosure shall be made of UL94 V-0 plastic | High | Inspection |

**tests.csv** (one test can verify several requirements: `REQ-004;REQ-006`)

| test_id | title | requirements |
|---|---|---|
| TC-04 | Hot cut-off by NTC emulation | REQ-004;REQ-006 |

**results.csv** (several runs per test are fine: only the **latest** result counts)

| test_id | result | date | run_id | notes |
|---|---|---|---|---|
| TC-03 | FAIL | 2026-11-02 | R1 | measured 545 mA |
| TC-03 | PASS | 2026-11-20 | R2 | after resistor change |

Accepted column names:

| Field | Also accepted |
|---|---|
| req_id | requirement_id, requirement, id, key |
| title | name, summary, description |
| risk | priority, criticality, severity, safety_class |
| method | verification_method, verification |
| requirements (in tests) | req_ids, covers, verifies, links, traces |
| result | status, verdict, outcome (pass/passed/ok, fail/failed/nok, blocked, skipped) |

---

## Example output (HTML report)

![Report summary](docs/images/report_summary.png)

### Requirement to test matrix
✔ passed, ✖ failed, • blocked or not run. Hover a cell to see the test result.

![Matrix](docs/images/report_matrix.png)

### Issues to resolve
Everything that blocks full traceability, in one list.

![Issues](docs/images/report_issues.png)

### Terminal summary
```
Requirements : 16
Coverage     : 92.9%   Verified: 57.1%
FAILED       : REQ-007, REQ-015
NOT_COVERED  : REQ-016
BLOCKED      : REQ-009
NOT_RUN      : REQ-002, REQ-011
Orphan tests : TC-14
GATE BLOCKED: coverage 92.9% < 100.0%; 2 requirement(s) with failing tests;
              high risk requirement(s) not verified: REQ-002, REQ-015
```

### Files written

| File | Content |
|---|---|
| `traceability_report.html` | Self-contained page: summary cards, gate, charts, matrix, issues. Opens in any browser, easy to archive as evidence |
| `traceability_matrix.xlsx` | Matrix sheet (colour-coded), Status sheet, Issues sheet |
| `requirement_status.csv` | One row per requirement, for further processing |

---

## Status rules

| Status | Meaning |
|---|---|
| **VERIFIED** | Every linked test's latest result is PASS |
| **FAILED** | At least one linked test's latest result is FAIL |
| **BLOCKED** | A linked test is blocked |
| **NOT RUN** | Linked tests exist, but at least one has no result yet |
| **NOT COVERED** | No test is linked (and the method is Test) |
| **OTHER METHOD** | Verified by Inspection, Analysis or Demonstration, so no test is expected |

**Release gate** (with `--gate`) blocks the release if:
* coverage is below `--min-coverage` (default 100%)
* any requirement has failing tests (unless `--allow-failed`)
* any **high risk** requirement is not verified (risk = High, Critical, Safety, A, C, 1, P1, Major)

---

## Use from Python

```python
from tracekit import analyze, load_requirements, load_tests, load_results, write_all

rep = analyze(load_requirements("req.xlsx"), load_tests("tests.csv"), load_results("results.csv"))
print(rep.coverage_pct, rep.verified_pct, [r.req.req_id for r in rep.high_risk_open])
write_all(rep, "report/", project="My product", gate_reasons=rep.gate(min_coverage=95))
```

Works well with [hardware-test-automation](https://github.com/tita-93/hardware-test-automation): append each kit's PASS/FAIL to `results.csv` and the matrix updates itself.

---

## License

MIT. Made by [tita-93](https://github.com/tita-93).
