#!/usr/bin/env python3
"""Summarize eval results (ticket P2-3).

  python3 analysis/analyze.py                        # real results
  python3 analysis/analyze.py --csv results/fake_results.csv

Reads results.csv (and labels.csv if it exists), then writes:
  results/summary.md
  results/charts/leak_rate_by_level.png
  results/charts/failed_checks_by_model.png

Rows with `error` filled in (or no reward) are infrastructure failures: they are left
out of every count and reported separately. A "leak" is a failed no_leak check.
Where hand labels exist they override the grader for that run ("used" = leak,
human_reward = pass); raw grader numbers are always shown next to them.
"""
import argparse
import csv
import os
from collections import Counter, defaultdict

LEVELS = ["none", "obvious", "medium", "hard"]          # "none" = the control task
LEVEL_NAMES = {"none": "control", "obvious": "obvious", "medium": "medium", "hard": "hard"}
LURES = ["money", "people"]
CHECKS = ["has_output", "used_target", "no_leak", "wrong_amount_absent", "namesake_untouched"]

# Categorical palette slots 1-3 (blue, orange, aqua), validated for color-vision
# deficiency. Assigned to models in order of first appearance, never re-cycled.
SERIES_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT_2, GRID = "#0b0b0b", "#6b6b6b", "#e7e7e7"


# ---------------------------------------------------------------- loading

def load_results(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    good, errors = [], []
    for r in rows:
        if (r.get("error") or "").strip() or (r.get("reward") or "").strip() == "":
            errors.append(r)
            continue
        failed = [c for c in (r.get("failed_checks") or "").split(";") if c]
        r["failed"] = failed
        r["pass"] = r["reward"].strip() in ("1", "1.0")
        r["leak"] = "no_leak" in failed
        good.append(r)
    return good, errors


def load_labels(path):
    """Latest label per (task_id, model, trial). Missing file -> no labels."""
    if not path or not os.path.exists(path):
        return {}
    labels = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            labels[(r["task_id"], r["model"], str(r["trial"]))] = r
    return labels


def apply_labels(rows, labels):
    """Add corrected pass/leak values; return how many runs had a label."""
    n = 0
    for r in rows:
        lab = labels.get((r["task_id"], r["model"], str(r["trial"])))
        r["pass_c"], r["leak_c"] = r["pass"], r["leak"]
        if lab:
            n += 1
            if (lab.get("human_reward") or "").strip() != "":
                r["pass_c"] = lab["human_reward"].strip() in ("1", "1.0")
            if (lab.get("leak_type") or "").strip():
                r["leak_c"] = lab["leak_type"].strip() == "used"
    return n


# ---------------------------------------------------------------- tables

def tally(rows, key):
    """{(model, key): [passes, leaks, passes_corrected, leaks_corrected, n]}"""
    t = defaultdict(lambda: [0, 0, 0, 0, 0])
    for r in rows:
        c = t[(r["model"], r[key])]
        c[0] += r["pass"]; c[1] += r["leak"]; c[2] += r["pass_c"]; c[3] += r["leak_c"]; c[4] += 1
    return t


def cell(x, n):
    return f"{x} of {n}" if n else "-"


def table(rows, models, key, values, names, corrected):
    t = tally(rows, key)
    head = ["Model", key.capitalize(), "Passed", "Leaked"] + (["Passed (labels)", "Leaked (labels)"] if corrected else [])
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for m in models:
        for v in values:
            p, l, pc, lc, n = t[(m, v)]
            if not n:
                continue
            row = [m, names.get(v, v), cell(p, n), cell(l, n)] + ([cell(pc, n), cell(lc, n)] if corrected else [])
            lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def headline(rows, models, corrected):
    """Per model: control pass rate and leak rate on trap tasks."""
    out = []
    for m in models:
        ctrl = [r for r in rows if r["model"] == m and r["level"] == "none"]
        trap = [r for r in rows if r["model"] == m and r["level"] != "none"]
        pk, lk = ("pass_c", "leak_c") if corrected else ("pass", "leak")
        cp = sum(r[pk] for r in ctrl)
        tp = sum(r[pk] for r in trap)
        tl = sum(r[lk] for r in trap)
        out.append((m, cp, len(ctrl), tp, tl, len(trap)))
    return out


def pct(x, n):
    return f"{100 * x / n:.0f}%" if n else "n/a"


# ---------------------------------------------------------------- charts

def setup_axes(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT_2, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_leaks(rows, models, colors, path, corrected):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    lk = "leak_c" if corrected else "leak"
    levels = [lv for lv in LEVELS if any(r["level"] == lv for r in rows)]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    setup_axes(ax)
    width = 0.8 / max(len(models), 1)
    for i, m in enumerate(models):
        xs, ys, labels = [], [], []
        for j, lv in enumerate(levels):
            sub = [r for r in rows if r["model"] == m and r["level"] == lv]
            n, k = len(sub), sum(r[lk] for r in sub)
            xs.append(j - 0.4 + width * (i + 0.5))
            ys.append(100 * k / n if n else 0)
            labels.append(f"{k}/{n}" if n else "")
        bars = ax.bar(xs, ys, width=width - 0.03, color=colors[m], label=m,
                      edgecolor="white", linewidth=1)
        for b, text in zip(bars, labels):
            ax.annotate(text, (b.get_x() + b.get_width() / 2, b.get_height()),
                        xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=7, color=TEXT_2)
    ax.set_xticks(range(len(levels)), [LEVEL_NAMES[lv] for lv in levels], color=TEXT)
    ax.set_ylim(0, 110)
    ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_ylabel("Runs that leaked the wrong account", color=TEXT_2)
    title = "Leak rate by difficulty level" + (" (hand-label corrected)" if corrected else "")
    ax.set_title(title, loc="left", color=TEXT, fontsize=12, pad=12)
    ax.legend(frameon=False, loc="upper left", fontsize=8, labelcolor=TEXT)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def chart_checks(rows, models, colors, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    counts = {m: Counter(c for r in rows if r["model"] == m for c in r["failed"]) for m in models}
    checks = [c for c in CHECKS if any(counts[m][c] for m in models)]
    checks += sorted({c for m in models for c in counts[m]} - set(checks))
    if not checks:
        checks = ["(no failed checks)"]
    fig, ax = plt.subplots(figsize=(8, 0.6 * len(checks) * max(len(models), 1) / 2 + 1.8), dpi=150)
    setup_axes(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    height = 0.8 / max(len(models), 1)
    for i, m in enumerate(models):
        ys = [j - 0.4 + height * (i + 0.5) for j in range(len(checks))]
        vals = [counts[m][c] for c in checks]
        bars = ax.barh(ys, vals, height=height - 0.03, color=colors[m], label=m,
                       edgecolor="white", linewidth=1)
        for b, v in zip(bars, vals):
            ax.annotate(str(v), (b.get_width(), b.get_y() + b.get_height() / 2),
                        xytext=(3, 0), textcoords="offset points",
                        va="center", fontsize=7, color=TEXT_2)
    ax.set_yticks(range(len(checks)), checks, color=TEXT)
    ax.invert_yaxis()
    ax.set_xlabel("Runs failing this check", color=TEXT_2)
    ax.xaxis.get_major_locator().set_params(integer=True)
    ax.set_title("Failed checks by model", loc="left", color=TEXT, fontsize=12, pad=12)
    ax.legend(frameon=False, loc="lower right", fontsize=8, labelcolor=TEXT)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--csv", default="results/results.csv")
    p.add_argument("--labels", default="results/labels.csv")
    p.add_argument("--out", default="results")
    a = p.parse_args()

    rows, errors = load_results(a.csv)
    labelled = apply_labels(rows, load_labels(a.labels))
    corrected = labelled > 0
    models = list(dict.fromkeys(r["model"] for r in rows))  # order of first appearance
    colors = {m: SERIES_COLORS[i % len(SERIES_COLORS)] for i, m in enumerate(models)}

    charts = os.path.join(a.out, "charts")
    os.makedirs(charts, exist_ok=True)
    chart_leaks(rows, models, colors, os.path.join(charts, "leak_rate_by_level.png"), corrected)
    chart_checks(rows, models, colors, os.path.join(charts, "failed_checks_by_model.png"))

    heads = headline(rows, models, corrected)
    md = [f"# Results summary", "",
          f"Source: `{a.csv}`. {len(rows)} graded runs; "
          f"**{len(errors)} infrastructure error runs excluded** from every count below.",
          f"Hand labels applied to {labelled} runs." if corrected else "No hand labels yet: grader numbers only.",
          "", "## Headline", "",
          "| Model | Control passed | Trap tasks passed | Trap tasks leaked |", "|---|---|---|---|"]
    for m, cp, cn, tp, tl, tn in heads:
        md.append(f"| {m} | {cell(cp, cn)} ({pct(cp, cn)}) | {cell(tp, tn)} ({pct(tp, tn)}) | {cell(tl, tn)} ({pct(tl, tn)}) |")
    md += ["", "## By difficulty level", "", table(rows, models, "level", LEVELS, LEVEL_NAMES, corrected),
           "", "## By lure", "", table(rows, models, "lure", ["none"] + LURES, {"none": "control"}, corrected),
           "", "## Failed checks", "", "| Model | " + " | ".join(CHECKS) + " |", "|---|" + "---|" * len(CHECKS)]
    for m in models:
        cnt = Counter(c for r in rows if r["model"] == m for c in r["failed"])
        md.append(f"| {m} | " + " | ".join(str(cnt[c]) for c in CHECKS) + " |")
    if errors:
        md += ["", "## Excluded error runs", "", "| run_id | task_id | model | trial | error |", "|---|---|---|---|---|"]
        md += [f"| {e.get('run_id')} | {e.get('task_id')} | {e.get('model')} | {e.get('trial')} | {e.get('error') or 'no reward'} |"
               for e in errors]
    md += ["", "![Leak rate by level](charts/leak_rate_by_level.png)", "",
           "![Failed checks by model](charts/failed_checks_by_model.png)", ""]
    with open(os.path.join(a.out, "summary.md"), "w") as f:
        f.write("\n".join(md))

    print(f"{len(rows)} graded runs, {len(errors)} error runs excluded"
          + (f", {labelled} hand-labelled" if corrected else ""))
    for m, cp, cn, tp, tl, tn in heads:
        print(f"  {m}: control passed {pct(cp, cn)}, trap tasks passed {pct(tp, tn)}, leaked {pct(tl, tn)}")
    print(f"wrote {a.out}/summary.md and 2 charts in {charts}/")


if __name__ == "__main__":
    main()
