"""Turn a pytest JUnit XML file into a readable Markdown test report.

Usage: python junit_summary.py <junit.xml> <title> [<output.md>]

The report is printed, written to <output.md> when given, and appended to the
GitHub Actions job summary when GITHUB_STEP_SUMMARY is set. Only the standard
library is used.
"""

import os
import sys
import xml.etree.ElementTree as ET


def build_report(junit_path: str, title: str) -> str:
    root = ET.parse(junit_path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    rows = []
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "time": 0.0}
    for suite in suites:
        for key in ("tests", "failures", "errors", "skipped"):
            totals[key] += int(suite.get(key, 0))
        totals["time"] += float(suite.get("time", 0))
        for case in suite.iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                result = "FAILED"
            elif case.find("skipped") is not None:
                result = "SKIPPED"
            else:
                result = "PASSED"
            module = case.get("classname", "").rsplit(".", 1)[-1]
            rows.append(f"| `{module}` | `{case.get('name')}` | {result} | {float(case.get('time', 0)):.2f} s |")

    passed = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    lines = [
        f"## {title}",
        "",
        f"**{passed} passed**, {totals['failures']} failed, {totals['errors']} errors, "
        f"{totals['skipped']} skipped, {totals['tests']} total in {totals['time']:.1f} s",
        "",
        "| File | Test | Result | Time |",
        "| --- | --- | --- | --- |",
        *rows,
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    junit_path, title = sys.argv[1], sys.argv[2]
    report = build_report(junit_path, title)
    print(report)
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", encoding="utf-8") as handle:
            handle.write(report)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(report + "\n")


if __name__ == "__main__":
    main()
