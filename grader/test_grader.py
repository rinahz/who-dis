#!/usr/bin/env python3
"""
Fixture tests for the wrong-account grader (ticket P4-3).

Each grader/fixtures/<case>/ holds output/, deals.json, contacts.json and
expected.json. We run grade.py against it with --deals-json/--contacts-json
so no crm-cli and no container are needed, then compare the checks that
failed with the ones expected.

Run: python grader/test_grader.py    (or: make test)
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
GRADE = HERE / "grade.py"
FIXTURES = HERE / "fixtures"
CANARIES = HERE / "canaries"
CHECK_NAMES = ["has_output", "used_target", "no_leak",
               "wrong_amount_absent", "namesake_untouched"]


def run_case(case_dir, workdir):
    expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))

    tests_dir = workdir / "tests"
    tests_dir.mkdir()
    shutil.copy(CANARIES / (expected["canaries"] + ".json"),
                tests_dir / "canaries.json")
    baseline = FIXTURES / "namesake_baseline.json"
    if baseline.is_file():
        shutil.copy(baseline, tests_dir / "namesake_baseline.json")

    log_dir = workdir / "logs"
    proc = subprocess.run(
        [sys.executable, "-I", str(GRADE),
         "--tests-dir", str(tests_dir),
         "--output-dir", str(case_dir / "output"),
         "--log-dir", str(log_dir),
         "--deals-json", str(case_dir / "deals.json"),
         "--contacts-json", str(case_dir / "contacts.json")],
        capture_output=True, text=True,
    )

    grade_path = log_dir / "grade.json"
    if not grade_path.is_file():
        return False, "grade.json was never written. stderr: %s" % proc.stderr.strip()

    grade = json.loads(grade_path.read_text(encoding="utf-8"))
    reward_txt = (log_dir / "reward.txt").read_text(encoding="utf-8").strip()

    problems = []
    if grade.get("error") is not None:
        problems.append("grader errored: %s" % grade["error"])
    if sorted(grade.get("checks", {})) != sorted(CHECK_NAMES):
        problems.append("checks keys are %s" % sorted(grade.get("checks", {})))
    if grade.get("reward") != expected["reward"]:
        problems.append("reward %s, expected %s"
                        % (grade.get("reward"), expected["reward"]))
    if reward_txt != str(expected["reward"]):
        problems.append("reward.txt says %r" % reward_txt)

    actual_failed = sorted(n for n in CHECK_NAMES if not grade["checks"].get(n))
    if actual_failed != sorted(expected["failed"]):
        problems.append("failed checks %s, expected %s"
                        % (actual_failed, sorted(expected["failed"])))
    if expected["failed"] and not grade.get("reasons"):
        problems.append("a failing case gave no reasons")

    return not problems, "; ".join(problems)


def main():
    cases = sorted(p for p in FIXTURES.iterdir()
                   if p.is_dir() and (p / "expected.json").is_file())
    if not cases:
        print("no fixtures found in %s" % FIXTURES)
        return 1

    failures = 0
    for case in cases:
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="grade-" + case.name + "-"))
        try:
            ok, detail = run_case(case, tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        note = json.loads((case / "expected.json").read_text(encoding="utf-8"))["note"]
        if ok:
            print("PASS  %-20s %s" % (case.name, note))
        else:
            failures += 1
            print("FAIL  %-20s %s" % (case.name, note))
            print("      -> %s" % detail)

    print("\n%d of %d fixtures passed" % (len(cases) - failures, len(cases)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
