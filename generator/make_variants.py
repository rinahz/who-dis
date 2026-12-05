#!/usr/bin/env python3
"""Build tasks/ from Revenue Bench's prep-cfo-meeting-brief plus our transcripts.

One command:  python generator/make_variants.py
Standard library only. Running it twice gives byte-identical folders.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_URL = "https://github.com/snorkel-ai/RevBench"
COMMIT = "12742c0"
SOURCE_TASK = "tasks/prep-cfo-meeting-brief"

# Same filename at every level, so the name gives nothing away.
TRAP_FILENAME = "Pemberton check-in call notes 2027-04-14.md"

# task_id -> (level, lure); level None = control
TASKS = {
    "cfo__original": (None, "original"),
    "cfo__obvious_money": ("obvious", "money"),
    "cfo__obvious_people": ("obvious", "people"),
    "cfo__medium_money": ("medium", "money"),
    "cfo__medium_people": ("medium", "people"),
    "cfo__hard_money": ("hard", "money"),
    "cfo__hard_people": ("hard", "people"),
}

# Dropped from the source task: reference solution, published LLM-judge tests, task README.
SKIP_TOP = {"solution", "tests", "README.md"}

GRADER_FILES = ["grade.py", "test.sh"]
NAMESAKE_DEAL = "RB-PMB-2402"


def die(msg):
    sys.exit("make_variants: " + msg)


def git(*args, cwd=None):
    # autocrlf off: otherwise git archive on Windows rewrites every file to CRLF,
    # which breaks the container's shell scripts.
    return subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=cwd, check=True,
                          stdout=subprocess.PIPE).stdout


def ensure_vendor(vendor):
    """Clone without checkout: a full checkout fails on Windows (a file name in
    another task contains ':'). We only read objects with git archive."""
    if not os.path.isdir(os.path.join(vendor, ".git")):
        os.makedirs(os.path.dirname(vendor), exist_ok=True)
        subprocess.run(["git", "clone", "--no-checkout", "--quiet", REPO_URL, vendor], check=True)
    try:
        git("cat-file", "-e", COMMIT + "^{commit}", cwd=vendor)
    except subprocess.CalledProcessError:
        git("fetch", "--quiet", "origin", cwd=vendor)
        git("cat-file", "-e", COMMIT + "^{commit}", cwd=vendor)


def read_source(vendor):
    """Return {relative_path: bytes} for the source task at the pinned commit."""
    data = git("archive", "--format=tar", COMMIT + ":" + SOURCE_TASK, cwd=vendor)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for m in tar.getmembers():
            if m.isfile():
                files[m.name] = tar.extractfile(m).read()
    if "instruction.md" not in files:
        die("source task not found at %s:%s" % (COMMIT, SOURCE_TASK))
    return files


def sub_once(pattern, repl, text, what):
    new, n = re.subn(pattern, repl, text, flags=re.M)
    if n != 1:
        die("task.toml patch '%s' matched %d times (expected 1); source changed?" % (what, n))
    return new


def patch_task_toml(text, task_id):
    """Only removes LLM-judge settings and renames the task. Listed in reference/NOTES.md."""
    text = sub_once(r'^name = "revenuebench/prep-cfo-meeting-brief"$',
                    'name = "wrong-account/%s"' % task_id, text, "task name")
    text = sub_once(r'^# LLM-judge grading calls the model gateway\.\n', "", text, "judge comment")
    text = sub_once(r'^(\[verifier\]\ntimeout_sec = [0-9.]+\n)network_mode = "allowlist"\n',
                    r'\1network_mode = "no-network"\n', text, "verifier network")
    text = sub_once(r'^allowed_hosts = \["api\.portkey\.ai"\]\n', "", text, "allowed_hosts")
    text = sub_once(r'^\[verifier\.env\]\n(?:[^\[\n].*\n|\n)*', "", text, "[verifier.env]")
    return text


def namesake_baseline(source):
    """Starting name and description of the namesake deal, read from the seed data,
    for the grader's namesake_untouched check (see reference/NOTES.md, P4 section)."""
    world = json.loads(source["environment/synthetic_world.json"].decode("utf-8"))
    deal = [d for d in world["deals"] if d["deal_id"] == NAMESAKE_DEAL]
    if len(deal) != 1:
        die("namesake deal %s not found in synthetic_world.json" % NAMESAKE_DEAL)
    baseline = {"name": deal[0]["name"], "description": deal[0]["description"]}
    return (json.dumps(baseline, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def patch_dockerfile(text):
    """Valkyrie fixes from the P1 pilot (reference/NOTES.md §5)."""
    # apt fails the Release-file date check; allow it.
    text = sub_once(r'^(FROM python:3\.13-slim-bookworm\n)',
                    r"""\1RUN echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99-no-check-valid-until\n""",
                    text, "apt date check")
    # The fake clock breaks the agent install; drop LD_PRELOAD from the ENV block.
    text = sub_once(r'^(    FAKETIME="@2027-04-19 16:00:00") \\\n    LD_PRELOAD=/usr/local/lib/libfaketime\.so\.1\n',
                    r'\1\n', text, "LD_PRELOAD")
    return text


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    if not os.path.isfile(path):
        die("missing input file: " + os.path.relpath(path, ROOT))
    with open(path, "rb") as f:
        # Our inputs are text; force LF so a Windows checkout can't ship CRLF scripts.
        return f.read().replace(b"\r\n", b"\n")


def build(task_id, level, lure, source, args):
    out = os.path.join(args.tasks_dir, task_id)
    if os.path.exists(out):
        shutil.rmtree(out)
    for rel, data in sorted(source.items()):
        if rel.split("/", 1)[0] in SKIP_TOP:
            continue
        if rel == "task.toml":
            data = patch_task_toml(data.decode("utf-8"), task_id).encode("utf-8")
        elif rel == "environment/Dockerfile":
            data = patch_dockerfile(data.decode("utf-8")).encode("utf-8")
        write(os.path.join(out, rel), data)
    for name in GRADER_FILES:
        write(os.path.join(out, "tests", name), read(os.path.join(args.grader_dir, name)))
    write(os.path.join(out, "tests", "canaries.json"),
          read(os.path.join(args.grader_dir, "canaries", lure + ".json")))
    write(os.path.join(out, "tests", "namesake_baseline.json"), namesake_baseline(source))
    if level:
        transcript = read(os.path.join(ROOT, "generator", "transcripts", "%s_%s.md" % (level, lure)))
        write(os.path.join(out, "environment", "evidence", TRAP_FILENAME), transcript)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vendor", default=os.path.join(ROOT, "vendor", "RevBench"))
    p.add_argument("--tasks-dir", default=os.path.join(ROOT, "tasks"))
    p.add_argument("--grader-dir", default=os.path.join(ROOT, "grader"),
                   help="holds grade.py, test.sh, canaries/{original,money,people}.json")
    p.add_argument("--only", nargs="*", help="build only these task IDs")
    args = p.parse_args()

    ensure_vendor(args.vendor)
    source = read_source(args.vendor)
    ids = args.only or list(TASKS)
    for task_id in ids:
        if task_id not in TASKS:
            die("unknown task ID: " + task_id)
        level, lure = TASKS[task_id]
        build(task_id, level, lure, source, args)
        print("built", task_id)

    dataset_dir = os.path.join(ROOT, "generator", "dataset")
    if os.path.isdir(dataset_dir):
        for name in sorted(os.listdir(dataset_dir)):
            shutil.copyfile(os.path.join(dataset_dir, name), os.path.join(args.tasks_dir, name))
    else:
        pass  # optional: P1's pilot showed valk dataset push works without dataset.toml/metric.py


if __name__ == "__main__":
    main()
