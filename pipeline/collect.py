#!/usr/bin/env python3
"""Turn downloaded runs into results/results.csv.

Usage (from the repo root):
  python3 pipeline/collect.py

Reads results/runs.json and results/raw/<model_slug>/trial<k>-<run_id8>/<task_id>/verifier_output/verifier/
(grade.json if our grader wrote one, otherwise reward.txt). A missing file or a grader error
goes in the `error` column and is not counted as a model failure.

Columns: run_id, task_id, level, lure, model, trial, reward, failed_checks, error
Standard library only.
"""
import csv
import json
import os
import sys

RUNS_PATH = "results/runs.json"
OUT_PATH = "results/results.csv"
COLUMNS = ["run_id", "task_id", "level", "lure", "model", "trial", "reward", "failed_checks", "error"]
SKIP_DIRS = {"mini_swe_agent"}  # agent bundle folders, not tasks


def level_and_lure(task_id):
    # cfo__original -> (none, none); cfo__hard_money -> (hard, money)
    # "none" marks the control task, as analysis/analyze.py expects.
    variant = task_id.split("__", 1)[1] if "__" in task_id else task_id
    if variant == "original":
        return "none", "none"
    if "_" in variant:
        level, lure = variant.split("_", 1)
        return level, lure
    return variant, ""


def read_task(task_dir):
    """Return (reward, failed_checks, error) for one downloaded task folder."""
    vdir = os.path.join(task_dir, "verifier_output", "verifier")
    grade_path = os.path.join(vdir, "grade.json")
    reward_path = os.path.join(vdir, "reward.txt")
    if os.path.exists(grade_path):
        try:
            g = json.load(open(grade_path))
        except Exception as e:
            return "", "", f"bad grade.json: {e}"
        if g.get("error"):
            return "", "", f"grader_error: {g['error']}"
        failed = [k for k, v in (g.get("checks") or {}).items() if v is False]
        return g.get("reward", ""), ";".join(failed), ""
    if os.path.exists(reward_path):
        val = open(reward_path).read().strip()
        return val, "", "" if val in ("0", "1", "0.0", "1.0") else f"odd reward: {val}"
    summary = os.path.join(task_dir, "agent_output", "logs", "mini_swe_agent", "summary.json")
    if os.path.exists(summary):
        try:
            s = json.load(open(summary))
            return "", "", f"no_grade (agent {s.get('outcome')}, {s.get('stop_reason')})"
        except Exception:
            pass
    return "", "", "no_grade"


def main():
    if not os.path.exists(RUNS_PATH):
        sys.exit(f"{RUNS_PATH} not found. Run pipeline/run_all.py first.")
    runs = json.load(open(RUNS_PATH))
    rows = []
    for r in runs:
        raw = r.get("raw_dir")
        if r.get("status") != "downloaded" or not raw or not os.path.isdir(raw):
            rows.append({"run_id": r["run_id"], "task_id": "", "level": "", "lure": "",
                         "model": r["model"], "trial": r["trial"], "reward": "",
                         "failed_checks": "", "error": f"run not downloaded ({r.get('status')})"})
            continue
        task_dirs = [d for d in sorted(os.listdir(raw))
                     if os.path.isdir(os.path.join(raw, d)) and d not in SKIP_DIRS]
        if not task_dirs:
            rows.append({"run_id": r["run_id"], "task_id": "", "level": "", "lure": "",
                         "model": r["model"], "trial": r["trial"], "reward": "",
                         "failed_checks": "", "error": "run has no task folders (all tasks errored?)"})
        for task_id in task_dirs:
            reward, failed, error = read_task(os.path.join(raw, task_id))
            level, lure = level_and_lure(task_id)
            rows.append({"run_id": r["run_id"], "task_id": task_id, "level": level, "lure": lure,
                         "model": r["model"], "trial": r["trial"], "reward": reward,
                         "failed_checks": failed, "error": error})

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)

    n_err = sum(1 for x in rows if x["error"])
    n_ok = len(rows) - n_err
    print(f"Wrote {len(rows)} rows to {OUT_PATH}: {n_ok} graded, {n_err} with errors (not model failures).")
    if n_err:
        print("Error rows:")
        for x in rows:
            if x["error"]:
                print(f"  {x['model']} trial {x['trial']} {x['task_id'] or '(run)'}: {x['error']}")


if __name__ == "__main__":
    main()
