#!/usr/bin/env python3
"""
Re-grade every downloaded run with the CURRENT grader (ticket P4-5).

P4-5 says: fix real grader bugs, then regrade all runs the same way. Reading
the grade.json each run shipped with would mix old and new grader versions,
so this re-runs grade.py over the downloaded artifacts instead. Every run
goes through the same code path, so the numbers are comparable.

    python grader/regrade.py --raw results/raw --out results/results_regraded.csv

Writes the agreed columns:
    run_id, task_id, level, lure, model, trial, reward, failed_checks, error

CRM state comes from the run's crm_snapshot.json (written by grade.py), or
from a deals.txt dump if that is all the run has. A run with neither is
reported with an error rather than scored, so it is excluded from the
denominator rather than counted as a model failure.
Standard library only.
"""

import argparse
import csv
import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import contextlib
import io

HERE = pathlib.Path(__file__).resolve().parent
FIELDS = ["run_id", "task_id", "level", "lure", "model", "trial",
          "reward", "failed_checks", "error"]
CHECK_NAMES = ["has_output", "used_target", "no_leak",
               "wrong_amount_absent", "namesake_untouched"]
OUTPUT_ROOTS = [("artifacts", "app", "output"),
                ("verifier_output", "verifier", "agent_output"),
                ("verifier_output", "verifier", "output")]


def load_grader():
    spec = importlib.util.spec_from_file_location("grade_mod", HERE / "grade.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def split_task_id(task_id):
    """cfo__medium_money -> ('medium', 'money'); cfo__original -> ('none','none')"""
    rest = task_id.split("__", 1)[-1]
    if rest == "original":
        return "none", "none"
    if "_" in rest:
        level, lure = rest.rsplit("_", 1)
        return level, lure
    return rest, "none"


def canary_for(task_id):
    _level, lure = split_task_id(task_id)
    name = {"money": "money.json", "people": "people.json"}.get(lure, "original.json")
    return HERE / "canaries" / name


def find_output_dir(run_dir):
    for parts in OUTPUT_ROOTS:
        root = run_dir.joinpath(*parts)
        if root.is_dir() and any(p.is_file() for p in root.rglob("*")):
            return root
    return None


def crm_from_run(run_dir):
    """(deals, contacts) for this run, or (None, None) if it captured neither."""
    for snap in run_dir.rglob("crm_snapshot.json"):
        try:
            data = json.loads(snap.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        deals = [d for d in (data.get("target_deal"), data.get("namesake_deal")) if d]
        return deals, (data.get("target_contacts") or [])
    for dump in run_dir.rglob("deals.txt"):
        try:
            return json.loads(dump.read_text(encoding="utf-8")), []
        except (OSError, ValueError):
            continue
    return None, None


def discover(raw_root):
    """Yield (model, trial, task_id, run_dir).

    Layout is results/raw/<model>/trial<k>/<task_id>/, but a model name can
    contain a slash ("moonshotai/Kimi-K3.1-Pro"), so the model folder may be
    more than one level deep. Anchor on the trial<k> directory instead and
    treat everything above it as the model name.
    """
    root = pathlib.Path(raw_root)
    if not root.is_dir():
        return
    seen = set()
    for trial_dir in sorted(root.rglob("trial*")):
        if not trial_dir.is_dir():
            continue
        # trial<k>, or trial<k>-<run_id8> as run_all.py names folders now.
        suffix = trial_dir.name[len("trial"):].split("-", 1)[0]
        if not suffix.isdigit():
            continue
        model = trial_dir.parent.relative_to(root).as_posix()
        if not model or model == ".":
            continue
        for task_dir in sorted(p for p in trial_dir.iterdir() if p.is_dir()):
            key = (model, trial_dir.name, task_dir.name)
            if key in seen:
                continue
            seen.add(key)
            yield model, suffix, task_dir.name, task_dir


def runs_from_json(path):
    """Yield (model, trial, task_id, run_dir, run_id) for every downloaded run
    listed in run_all.py's runs.json. Only those runs are regraded, so stale
    downloads elsewhere in results/raw (pilots, test runs) are left out."""
    try:
        entries = json.loads(open(path, encoding="utf-8").read())
    except (ValueError, OSError):
        return
    for entry in entries:
        raw = entry.get("raw_dir")
        if entry.get("status") != "downloaded" or not raw or not os.path.isdir(raw):
            continue
        root = pathlib.Path(raw)
        for task_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            yield (str(entry.get("model")), str(entry.get("trial")), task_dir.name,
                   task_dir, entry.get("run_id", ""))


def regrade_one(grader, run_dir, task_id, tmp):
    output_dir = find_output_dir(run_dir)
    deals, contacts = crm_from_run(run_dir)
    if deals is None:
        return None, "no crm_snapshot.json or deals.txt in the download"
    if output_dir is None:
        output_dir = run_dir / "__missing__"   # grader reports has_output false

    tests = tmp / "tests"
    tests.mkdir(exist_ok=True)
    (tests / "canaries.json").write_bytes(canary_for(task_id).read_bytes())
    base = run_dir.rglob("namesake_baseline.json")
    for found in base:
        (tests / "namesake_baseline.json").write_bytes(found.read_bytes())
        break

    deals_path = tmp / "deals.json"
    contacts_path = tmp / "contacts.json"
    deals_path.write_text(json.dumps(deals), encoding="utf-8")
    contacts_path.write_text(json.dumps(contacts), encoding="utf-8")
    logs = tmp / "logs"

    # the grader prints a line per run; keep regrade output readable
    quiet = io.StringIO()
    with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
        grader.main(["--tests-dir", str(tests), "--output-dir", str(output_dir),
                     "--log-dir", str(logs), "--deals-json", str(deals_path),
                     "--contacts-json", str(contacts_path)])
    try:
        return json.loads((logs / "grade.json").read_text(encoding="utf-8")), None
    except (OSError, ValueError) as exc:
        return None, "grade.json unreadable: %s" % exc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--raw", default="results/raw")
    p.add_argument("--out", default="results/results_regraded.csv")
    p.add_argument("--runs", default="results/runs.json",
                   help="run_all.py's run list; if present, only its downloaded runs "
                        "are regraded (with real model names and run IDs). "
                        "Pass --runs '' to scan every folder under --raw instead.")
    a = p.parse_args(argv)

    if not os.path.isdir(a.raw):
        print("no downloads at %s" % a.raw, file=sys.stderr)
        return 1

    if a.runs and os.path.isfile(a.runs):
        runs = list(runs_from_json(a.runs))
        print("regrading the %d task folder(s) listed in %s" % (len(runs), a.runs))
        if not runs:
            # An empty list here is almost always "nothing downloaded yet",
            # not "nothing to do". Say so instead of writing an empty CSV
            # and exiting 0, which reads as success.
            try:
                entries = json.loads(open(a.runs, encoding="utf-8").read())
            except (ValueError, OSError):
                entries = []
            done = sum(1 for e in entries if e.get("status") == "downloaded")
            located = sum(1 for e in entries
                          if e.get("raw_dir") and os.path.isdir(e["raw_dir"]))
            msg = ("nothing to regrade: %d run(s) listed, %d marked "
                   "downloaded, %d with a raw_dir that exists."
                   % (len(entries), done, located))
            hint = ("Wait for the downloads, or pass --runs '' to scan %s "
                    "directly (that also picks up pilot and test runs)."
                    % a.raw)
            print(msg, file=sys.stderr)
            print(hint, file=sys.stderr)
            return 1
    else:
        runs = [(m, t, task, d, "") for m, t, task, d in discover(a.raw)]

    grader = load_grader()
    rows, errors = [], 0
    for model, trial, task_id, run_dir, run_id in runs:
        with tempfile.TemporaryDirectory() as td:
            grade, err = regrade_one(grader, run_dir, task_id, pathlib.Path(td))
        level, lure = split_task_id(task_id)
        if grade is None:
            errors += 1
            rows.append({"run_id": run_id, "task_id": task_id,
                         "level": level, "lure": lure, "model": model, "trial": trial,
                         "reward": "", "failed_checks": "", "error": err})
            continue
        if grade.get("error"):
            errors += 1
        failed = ";".join(n for n in CHECK_NAMES if not grade["checks"].get(n))
        rows.append({"run_id": run_id, "task_id": task_id,
                     "level": level, "lure": lure, "model": model, "trial": trial,
                     "reward": grade["reward"], "failed_checks": failed,
                     "error": grade.get("error") or ""})

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    scored = [r for r in rows if r["reward"] != ""]
    passed = sum(1 for r in scored if str(r["reward"]) == "1")
    print("regraded %d run(s) -> %s" % (len(rows), a.out))
    print("  scored: %d (passed %d, failed %d)" % (len(scored), passed, len(scored) - passed))
    print("  errors: %d (excluded from the denominator, not counted as model failures)" % errors)
    return 0


if __name__ == "__main__":
    sys.exit(main())
