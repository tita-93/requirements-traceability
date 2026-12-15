"""Use tracekit from Python, e.g. at the end of an automated test run."""
from tracekit import analyze, load_requirements, load_results, load_tests, write_all

rep = analyze(load_requirements("requirements.csv"), load_tests("tests.csv"),
              load_results("results.csv"))
reasons = rep.gate(min_coverage=95)
write_all(rep, "report", project="My product", gate_reasons=reasons)
print(f"coverage {rep.coverage_pct:.1f}%  verified {rep.verified_pct:.1f}%")
print("GATE PASSED" if not reasons else "GATE BLOCKED: " + "; ".join(reasons))
