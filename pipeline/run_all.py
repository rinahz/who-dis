#!/usr/bin/env python3
"""Start one Valkyrie run per model x trial, wait for them, and download outputs.

Usage (from the repo root):
  python3 pipeline/run_all.py --dataset who-dis/v1 --trials 3
  python3 pipeline/run_all.py --dataset who-dis/pilot --trials 1 --task-range 0:1 --models-only kimi
  python3 pipeline/run_all.py --resume          # continue after a crash or Ctrl+C

Writes:
  results/runs.json                       one entry per run (saved right after each start)
  results/raw/<model_slug>/trial<k>-<run_id8>/  downloaded outputs

Standard library only.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

RUNS_PATH = "results/runs.json"
RAW_DIR = "results/raw"


def load_models(path):
    """Tiny parser for pipeline/models.yaml: a list of `- name: ...` blocks with key: value lines."""
    models, cur = [], None
    for raw in open(path):
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.strip()
        if stripped.startswith("- "):
            cur = {}
            models.append(cur)
            stripped = stripped[2:]
        if ":" in stripped and cur is not None:
            k, v = stripped.split(":", 1)
            cur[k.strip()] = v.strip().strip('"').strip("'")
    for m in models:
        for key in ("name", "secret"):
            if key not in m:
                sys.exit(f"models.yaml entry {m} is missing '{key}'")
    return models


def slug(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def load_runs():
    if os.path.exists(RUNS_PATH):
        return json.load(open(RUNS_PATH))
    return []


def save_runs(runs):
    os.makedirs(os.path.dirname(RUNS_PATH), exist_ok=True)
    tmp = RUNS_PATH + ".tmp"
    json.dump(runs, open(tmp, "w"), indent=2)
    os.replace(tmp, RUNS_PATH)


def sh(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def start_run(args, model, trial):
    cmd = [
        "valk", "run", "start",
        "--agent", args.agent,
        "--dataset", args.dataset,
        "--model", "openai/" + model["name"],
        "--provider", "modal",
        "-s", "OPENAI_API_KEY", args.key_secret,
        "-s", "OPENAI_API_BASE", model["secret"],
        "-s", "OPENAI_BASE_URL", model["secret"],
        "-k", "cost_tracking", "ignore_errors",
        "-k", "step_limit", str(args.step_limit),
        "--concurrency", str(args.concurrency),
    ]
    if args.task_range:
        cmd += ["--task-range", args.task_range]
    if args.dry_run:
        print("DRY RUN:", " ".join(cmd))
        return None
    code, out = sh(cmd)
    m = re.search(r"Run ID\s+([0-9a-f-]{36})", out)
    if not m:
        print(out)
        sys.exit(f"Could not find a Run ID for {model['name']} trial {trial} (exit {code}).")
    return m.group(1)


def run_state(run_id):
    """Return 'done', 'running', or 'unknown' from `valk run show`."""
    code, out = sh(["valk", "run", "show", run_id])
    low = out.lower()
    if "errored" in low or "✗ error" in low:
        return "done", out
    m = re.search(r"Progress\s+(\d+)/(\d+)", out)
    if m and m.group(1) == m.group(2) and int(m.group(2)) > 0:
        return "done", out
    if "finished" in low and "in progress" not in low and "pending" not in low:
        return "done", out
    return ("running" if code == 0 else "unknown"), out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="mini_swe_agent")
    ap.add_argument("--dataset", default="who-dis/v1")
    ap.add_argument("--models", default="pipeline/models.yaml")
    ap.add_argument("--models-only", default="", help="comma-separated substrings to pick a subset of models")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--task-range", default="", help="e.g. 0:1; empty = all tasks")
    ap.add_argument("--concurrency", type=int, default=4, help="tasks at once within each run")
    ap.add_argument("--step-limit", type=int, default=60)
    ap.add_argument("--key-secret", default="modal-model-key")
    ap.add_argument("--poll-seconds", type=int, default=30)
    ap.add_argument("--resume", action="store_true", help="reuse results/runs.json; skip runs already downloaded")
    ap.add_argument("--dry-run", action="store_true", help="print the valk commands and exit")
    args = ap.parse_args()

    models = load_models(args.models)
    if args.models_only:
        keys = [k.strip().lower() for k in args.models_only.split(",") if k.strip()]
        models = [m for m in models if any(k in m["name"].lower() for k in keys)]
    if not models:
        sys.exit("No models selected.")

    runs = load_runs() if args.resume else []
    if not args.resume and os.path.exists(RUNS_PATH) and not args.dry_run:
        backup = RUNS_PATH.replace(".json", f".{int(time.time())}.json")
        os.replace(RUNS_PATH, backup)
        print(f"Moved old runs.json to {backup}")

    def find(model_name, trial):
        for r in runs:
            if r["model"] == model_name and r["trial"] == trial and r["dataset"] == args.dataset:
                return r
        return None

    # 1. Start every run that doesn't exist yet. Save after each one.
    for model in models:
        for trial in range(1, args.trials + 1):
            if find(model["name"], trial):
                continue
            run_id = start_run(args, model, trial)
            if run_id is None:
                continue
            runs.append({
                "run_id": run_id, "model": model["name"], "trial": trial,
                "dataset": args.dataset, "agent": args.agent,
                "task_range": args.task_range, "status": "started",
                "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            save_runs(runs)
            print(f"started {model['name']} trial {trial}: {run_id}")
    if args.dry_run:
        return

    # 2. Wait for each run, then download it.
    pending = [r for r in runs if r["dataset"] == args.dataset and r["status"] != "downloaded"]
    while pending:
        for r in list(pending):
            state, out = run_state(r["run_id"])
            if state != "done":
                continue
            # Run ID in the folder name: two runs never share a folder, even with the same trial number.
            dest = os.path.join(RAW_DIR, slug(r["model"]), f"trial{r['trial']}-{r['run_id'][:8]}")
            os.makedirs(dest, exist_ok=True)
            code, dl = sh(["valk", "run", "download", r["run_id"], "--output", dest])
            if code != 0:
                print(f"download failed for {r['run_id']}:\n{dl}")
                continue
            score = re.search(r"Final score\s+([\d.]+%)", out)
            r["final_score"] = score.group(1) if score else None
            r["errored"] = "errored" in out.lower()
            r["status"] = "downloaded"
            r["raw_dir"] = dest
            save_runs(runs)
            pending.remove(r)
            print(f"downloaded {r['model']} trial {r['trial']} -> {dest} (score {r['final_score']})")
        if pending:
            print(f"{len(pending)} run(s) still going; checking again in {args.poll_seconds}s")
            time.sleep(args.poll_seconds)
    print("All runs downloaded. Next: python3 pipeline/collect.py")


if __name__ == "__main__":
    main()
