#!/usr/bin/env python3
"""
Write tests/namesake_baseline.json for each generated task (supports P4-2).

`namesake_untouched` must notice ANY edit to the Pemberton Health deal,
including its name and description. Those two values live in Revenue Bench's
data, and the description carries their canary GUID, so they must never be
committed to our public repo. This script reads them at build time and writes
them into tasks/, which .gitignore excludes.

P3: call this from the generator after the task folders exist.

    python grader/make_namesake_baseline.py \
        --source vendor/RevBench/tasks/prep-cfo-meeting-brief/environment/synthetic_world.json \
        --tasks-dir tasks

--source accepts either the seed file or a `crm-cli list-deals` JSON dump;
the deal is located by searching for RB-PMB-2402 anywhere in the structure.
Standard library only.
"""

import argparse
import json
import os
import sys

NAMESAKE_DEAL = "RB-PMB-2402"
# Written if present on the record. The grader compares every key it finds.
WANTED = ["name", "description", "amount", "probability",
          "closing_date", "close_date", "next_step", "next_step_date", "stage"]


def walk(node):
    """Yield every dict anywhere in the structure."""
    if isinstance(node, dict):
        yield node
        for value in node.values():
            for found in walk(value):
                yield found
    elif isinstance(node, list):
        for item in node:
            for found in walk(item):
                yield found


def find_namesake(blob):
    for record in walk(blob):
        for value in record.values():
            if isinstance(value, str) and value.strip() == NAMESAKE_DEAL:
                return record
    return None


def build(record):
    out = {}
    for field in WANTED:
        if field in record and record[field] is not None:
            out[field] = record[field]
    # the grader's canonical key is close_date; carry closing_date across
    if "close_date" not in out and "closing_date" in out:
        out["close_date"] = out["closing_date"]
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", required=True,
                   help="synthetic_world.json, or a crm-cli list-deals dump")
    p.add_argument("--tasks-dir", default="tasks",
                   help="write into <tasks-dir>/*/tests/namesake_baseline.json")
    p.add_argument("--out", help="write one file here instead of --tasks-dir")
    a = p.parse_args(argv)

    with open(a.source, encoding="utf-8") as fh:
        blob = json.load(fh)

    record = find_namesake(blob)
    if record is None:
        print("could not find %s in %s" % (NAMESAKE_DEAL, a.source), file=sys.stderr)
        return 1

    baseline = build(record)
    if "name" not in baseline:
        print("warning: no name field on the record; the grader will skip it",
              file=sys.stderr)

    targets = []
    if a.out:
        targets.append(a.out)
    else:
        if not os.path.isdir(a.tasks_dir):
            print("no tasks dir at %s" % a.tasks_dir, file=sys.stderr)
            return 1
        for name in sorted(os.listdir(a.tasks_dir)):
            task = os.path.join(a.tasks_dir, name)
            if os.path.isdir(task):
                targets.append(os.path.join(task, "tests", "namesake_baseline.json"))

    if not targets:
        print("nothing to write", file=sys.stderr)
        return 1

    text = json.dumps(baseline, indent=2, ensure_ascii=False) + chr(10)
    for path in targets:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    print("wrote %d baseline file(s) with fields: %s"
          % (len(targets), ", ".join(sorted(baseline))))
    print("NOTE: these live under tasks/, which .gitignore excludes. "
          "Do not commit them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
