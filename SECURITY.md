# Security policy

## Reporting a vulnerability

Please do not open a public issue for security problems.
Use **Security > Report a vulnerability** on this repository to send a private report.
You will get an answer as soon as possible, and a fix will be released before details are made public.

## How this tool handles your data

* Everything runs locally on your computer. The tool has no internet access, no accounts and no telemetry.
* Input files (CSV, Excel, PDF) are read as data only, never executed.
* Text in HTML reports is escaped, and CSV and Excel exports are protected against formula injection.
* Dependencies are checked weekly by Dependabot and the code is scanned by CodeQL.

## Supported versions

Only the latest release receives security fixes.
