# requirements-traceability (tracekit)

**Trace any standard or specification all the way to test evidence.**

**Standard / customer spec clauses → requirements → tests → results**

You choose the parent document: an international standard (IEC 60601-1, ISO 26262, IEC 61508, EN 55032...), a customer specification or your own product spec. Load it **as a PDF** (or a clause list in CSV/Excel), add your requirements, test cases and results, and get:
* which clauses are covered, verified or still open
* a colour-coded requirement to test matrix
* coverage metrics and a list of gaps to fix
* a **release gate** you can also run in CI

The standard layer is optional: without it, tracekit traces requirements to tests and results.

![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

![GUI](docs/images/gui_matrix.png)

## Three ways to use it

| You are... | Use |
|---|---|
| Not a programmer | **Windows app:** download `Traceability.exe` from [Releases](https://github.com/tita-93/requirements-traceability/releases), double-click, done |
| Comfortable with Python | **GUI:** `tracekit-gui`, or **command line:** `tracekit report ...` |
| Automating releases | **CI gate:** `tracekit report ... --gate` (exit code 1 blocks the pipeline) |

## The GUI

1. **Standard (optional):** type its name and choose its **PDF** (or a clause list CSV/Excel). A PDF opens the review window below.
2. **Your files:** requirements, test cases, test results (CSV or Excel) with the Browse buttons. Or press **Load demo files**.
3. **Release gate:** minimum coverage, high-risk rules, allow failed tests or not.
4. Press **Run**.

You get the gate verdict, coverage cards, the clause status of your standard, a colour-coded matrix, the issues list, charts, and buttons to open the HTML report and the Excel file.

![Standard tab](docs/images/gui_standard.png)

## Start from the standard PDF

Most standards and customer specs come as PDF. Choose the PDF and tracekit:

1. finds the **clauses** (numbered headings such as `4.2.1 Battery protection` or `A.2 Test conditions`)
2. finds every **shall** (requirement) and **should** (recommendation) statement in each clause
3. marks clauses without any "shall" (scope, definitions, parent headings) as not applicable
4. lets you **review**: double-click a clause to switch it between applicable and not applicable
5. saves the clause list and, if you want, **draft requirements**: one per "shall", already linked to its clause

![PDF review](docs/images/gui_pdf_review.png)

Same from the command line:

```bash
tracekit pdf standard.pdf --standard "IEC 60601-1" -o clauses.csv --requirements draft_requirements.csv
```

Open `draft_requirements.csv` in Excel, set the risk and verification method, edit the wording, and use it as your requirements file. The tool proposes, the engineer decides: always review the result.

Notes:
* The PDF must contain text. Scanned image-only PDFs need OCR first.
* Your PDF stays on your computer. Nothing is uploaded anywhere.
* Standards are copyrighted: use your own licensed copy.

| Issues tab | Charts tab |
|---|---|
| ![Issues](docs/images/gui_issues.png) | ![Charts](docs/images/gui_charts.png) |

## What it answers

| Question | Where you see it |
|---|---|
| Which clauses of my standard are covered, verified, failed or open? | **Standard** section, clause status |
| What does my standard actually require? | **PDF import**: every "shall" per clause, exported as draft requirements |
| Is every requirement covered by at least one test? | **Test coverage %**, "Not covered" list |
| Which requirements are actually verified (all linked tests passed)? | **Verified %**, status per requirement |
| What is failing, blocked or not run yet? | Status pills, Issues table |
| Are any **high risk** requirements still open? | "High risk open" card, release gate |
| Do tests point to requirements that don't exist? | Issues: orphan tests, unknown links |
| Can we release? | **Release gate**: PASSED or BLOCKED with reasons, exit code for CI |

## Install

**No Python:** download `Traceability.exe` from the [Releases](https://github.com/tita-93/requirements-traceability/releases) page (Windows). Blocked by Windows? See [Windows app: if it is blocked](#windows-app-if-it-is-blocked).

**With Python 3.10+:**

```bash
pip install "tracekit[full] @ git+https://github.com/tita-93/requirements-traceability.git"
tracekit-gui          # open the window
```

`[full]` adds charts (matplotlib), Excel support (openpyxl), GUI images (pillow) and PDF import (pypdf). On Linux, the GUI also needs `sudo apt install python3-tk`.

## Try it in 10 seconds

```bash
tracekit demo
```

This runs on the bundled example (a small battery charger project with 16 requirements and 14 tests) and writes the report to `trace_report_demo/`.

## Use it on your project

```bash
tracekit report -r requirements.csv -t tests.csv -R results.csv -o report/ --project "My product"

# Trace a standard or customer spec too
tracekit report -s clauses.csv --standard "IEC 60601-1" -r requirements.csv -t tests.csv -R results.csv

# As a release gate in CI (exit code 1 if the gate fails)
tracekit report -r req.xlsx -t tests.xlsx -R results.csv --gate --min-coverage 95
```

## Input files

Simple tables, CSV (comma, semicolon or tab) or Excel. Column names are flexible: exports from **Jira, Polarion, DOORS, Excel trackers or test frameworks** usually work as they are.

**clauses.csv** (optional: created from the PDF by tracekit, or typed by you)

| standard | clause_id | title | applicable |
|---|---|---|---|
| DPS-01 Demo product spec | 3.3 | Battery temperature protection | yes |
| DPS-01 Demo product spec | 8.1 | Wireless charging | no |

Mark clauses that don't apply with `no` / `n/a`: they're excluded from coverage but stay visible as evidence of the decision.

**requirements.csv** (the `clauses` column links each requirement to its parent clause(s), e.g. `4.2; 4.3`)

| req_id | title | risk | method | clauses |
|---|---|---|---|---|
| REQ-001 | Charger shall accept 4.5 V to 5.5 V USB input | High | Test | 3.1 |
| REQ-012 | Enclosure shall be made of UL94 V-0 plastic | High | Inspection | 6.1 |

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
| clause_id (clauses file) | clause, section, paragraph, ref, reference, id |
| clauses (requirements file) | clause_ids, standard_ref, source, parent, derived_from, references |
| req_id | requirement_id, requirement, id, key |
| title | name, summary, description |
| risk | priority, criticality, severity, safety_class |
| method | verification_method, verification |
| requirements (in tests) | req_ids, covers, verifies, links, traces |
| result | status, verdict, outcome (pass/passed/ok, fail/failed/nok, blocked, skipped) |

## Example output (HTML report)

![Report summary](docs/images/report_summary.png)

### Standard clause status
Every clause of the parent document, with the requirements that implement it and their status.

![Standard](docs/images/report_standard.png)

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
Standard     : DPS-01 Demo product spec: 12 clauses, covered 91.7%, verified 41.7%
Open clauses : 3.1, 3.2, 3.4, 4.1, 5.2, 7.1, 7.2
FAILED       : REQ-007, REQ-015
NOT_COVERED  : REQ-016
BLOCKED      : REQ-009
NOT_RUN      : REQ-002, REQ-011
Orphan tests : TC-14
GATE BLOCKED: standard clauses covered 91.7% < 100.0% (missing: 7.2);
              coverage 92.9% < 100.0%; 2 requirement(s) with failing tests;
              high risk requirement(s) not verified: REQ-002, REQ-015
```

### Files written

| File | Content |
|---|---|
| `traceability_report.html` | Self-contained page: summary cards, gate, charts, matrix, issues. Opens in any browser, easy to archive as evidence |
| `traceability_matrix.xlsx` | Matrix sheet (colour-coded), Status sheet, Issues sheet |
| `requirement_status.csv` | One row per requirement, for further processing |
| `standard_clause_status.csv` | One row per clause of your standard (if loaded) |

## Status rules

| Status | Meaning |
|---|---|
| **VERIFIED** | Every linked test's latest result is PASS |
| **FAILED** | At least one linked test's latest result is FAIL |
| **BLOCKED** | A linked test is blocked |
| **NOT RUN** | Linked tests exist, but at least one has no result yet |
| **NOT COVERED** | No test is linked (and the method is Test) |
| **OTHER METHOD** | Verified by Inspection, Analysis or Demonstration, so no test is expected |

**Clause status** (standard layer): the worst status of its requirements. NOT COVERED means no requirement implements the clause. NOT APPLICABLE clauses are excluded from coverage.

**Release gate** (with `--gate`) blocks the release if:
* fewer clauses of the standard are covered than the minimum coverage
* coverage is below `--min-coverage` (default 100%)
* any requirement has failing tests (unless `--allow-failed`)
* any **high risk** requirement is not verified (risk = High, Critical, Safety, A, C, 1, P1, Major)

## Use from Python

```python
from tracekit import analyze, load_clauses, load_requirements, load_tests, load_results, write_all

rep = analyze(load_requirements("req.xlsx"), load_tests("tests.csv"), load_results("results.csv"),
              load_clauses("iec60601_clauses.xlsx"), standard="IEC 60601-1")
print(rep.coverage_pct, rep.verified_pct, [r.req.req_id for r in rep.high_risk_open])
write_all(rep, "report/", project="My product", gate_reasons=rep.gate(min_coverage=95))
```

Works well with [hardware-test-automation](https://github.com/tita-93/hardware-test-automation): append each kit's PASS/FAIL to `results.csv` and the matrix updates itself.

## Windows app: if it is blocked

The app is new and not code-signed yet, so Windows and browsers may warn about it. Check the checksum first (see Security below), then:

**1. The browser blocks the download** ("not commonly downloaded" or "could harm your device")
* Edge: click **...** next to the download, then **Keep**, **Show more**, **Keep anyway**.
* Chrome: open Downloads (Ctrl+J) and click **Keep**.

**2. A blue window appears when you open it** ("Windows protected your PC")
* Click **More info**, then **Run anyway**.

**3. Windows Security deletes it** ("Threat found")
* This is a false positive that is common for apps built with Python.
* Open **Windows Security > Virus & threat protection > Protection history**, choose the item, then **Actions > Allow on device**.

Only allow the app if the checksum matches the `.sha256` file. On a work or school computer, IT may block unknown apps completely: use a personal computer or the Python install instead.

The first start can take 10 to 20 seconds while the app unpacks.

## Security

* Runs fully on your computer: no accounts, no telemetry, nothing uploaded.
* Exported CSV and Excel files are protected against formula injection.
* Dependabot and CodeQL check the code and its libraries automatically.
* Each Windows download comes with a `.sha256` file. Check it before running:

```
certutil -hashfile Traceability.exe SHA256
```

The printed value must match the `.sha256` file.

Found a security problem? See [SECURITY.md](SECURITY.md).

## License

MIT. Made by [tita-93](https://github.com/tita-93).
