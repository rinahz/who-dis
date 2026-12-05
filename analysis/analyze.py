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

# Pink theme: one hue, light to dark, so models differ by lightness (safe for color blindness).
# Assigned to models in order of first appearance.
SERIES_COLORS = ["#f6b8cf", "#e8679a", "#a3204f", "#fbe0ea", "#d14682", "#6e1236"]
TEXT, TEXT_2, GRID = "#3a1f2b", "#8a6b78", "#f1dbe4"


def short(model):
    """zai-org/GLM-5.4 -> GLM-5.4 (labels only)."""
    return model.split("/")[-1]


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
    ax.spines["bottom"].set_linewidth(1.2)
    ax.tick_params(colors=TEXT_2, length=0)
    ax.set_axisbelow(True)


# Fonts: Didot titles, Avenir Next body (both ship with macOS); others fall back to DejaVu.
TITLE_FONT = ["Didot", "Baskerville", "DejaVu Serif"]
BODY_FONT = ["Avenir Next", "Avenir", "Helvetica Neue", "DejaVu Sans"]
SPARKLE_COLORS = ["#e8679a", "#f6b8cf", "#d4a24c", "#f3d27a", "#ffffff"]


def use_fonts():
    import matplotlib
    import logging
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)  # quiet fallback
    matplotlib.rcParams["font.family"] = BODY_FONT


def titles(fig, title, subtitle):
    fig.text(0.03, 0.95, title, fontsize=19, fontweight="bold", color=TEXT, va="top",
             family=TITLE_FONT)
    fig.text(0.03, 0.865, subtitle, fontsize=10.5, color=TEXT_2, va="top")


def sparkle_star(cx, cy, h, w, tilt):
    """Outline of a four-point sparkle with curved, pinched sides (like a doodle)."""
    import math
    from matplotlib.path import Path
    pinch = 0.08  # how close the curves pass to the centre
    tips = [(0, h), (w, 0), (0, -h), (-w, 0)]
    verts, codes = [tips[0]], [Path.MOVETO]
    for i in range(4):
        (x1, y1), (x2, y2) = tips[i], tips[(i + 1) % 4]
        verts += [((x1 + x2) * pinch, (y1 + y2) * pinch), (x2, y2)]
        codes += [Path.CURVE3, Path.CURVE3]
    c, s_ = math.cos(tilt), math.sin(tilt)
    verts = [(cx + x * c - y * s_, cy + x * s_ + y * c) for x, y in verts]
    return Path(verts, codes)


def sparkles(fig, seed=7):
    """Little clusters of three outlined sparkles in the empty corners, behind the data."""
    import random
    from matplotlib.patches import PathPatch
    rng = random.Random(seed)
    fw, fh = fig.get_size_inches()
    bg = fig.add_axes([0, 0, 1, 1], zorder=-1)
    bg.set_xlim(0, fw)  # inches, so the stars aren't stretched
    bg.set_ylim(0, fh)
    bg.axis("off")
    # One big sparkle, a small one up and right, a medium one down and right (inches).
    cluster = [(0.0, 0.0, 0.26), (0.20, 0.24, 0.13), (0.24, -0.20, 0.18)]
    # Cluster centres in inches: top-right corner, right edge, left edge.
    top = (fw - 1.15, fh - 0.42, 1.0) if fh >= 4 else (fw - 1.0, fh - 0.3, 0.65)  # short chart: smaller
    spots = [top, (fw - 0.42, fh * 0.55, 0.75), (0.55, fh * 0.42, 0.8)]
    for x0, y0, scale in spots:
        for dx, dy, h in cluster:
            h *= scale
            path = sparkle_star(x0 + dx * scale, y0 + dy * scale, h, h * 0.62,
                                rng.uniform(-0.12, 0.12))
            bg.add_patch(PathPatch(path, fill=False, edgecolor=SPARKLE_COLORS[0],
                                   linewidth=1.6, joinstyle="round", capstyle="round"))


def chart_leaks(rows, models, colors, path, corrected):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    lk = "leak_c" if corrected else "leak"
    levels = [lv for lv in LEVELS if any(r["level"] == lv for r in rows)]
    use_fonts()
    fig, ax = plt.subplots(figsize=(9, 5), dpi=180)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.76, bottom=0.1)
    setup_axes(ax)
    ax.set_yticks([])
    width = 0.78 / max(len(models), 1)
    for i, m in enumerate(models):
        xs, ys, labels = [], [], []
        for j, lv in enumerate(levels):
            sub = [r for r in rows if r["model"] == m and r["level"] == lv]
            n, k = len(sub), sum(r[lk] for r in sub)
            xs.append(j - 0.39 + width * (i + 0.5))
            ys.append(100 * k / n if n else 0)
            labels.append(f"{100 * k / n:.0f}%" if n else "")
        bars = ax.bar(xs, [max(y, 0.8) for y in ys], width=width, color=colors[m],
                      label=short(m), edgecolor="white", linewidth=1.5)
        for b, y, text in zip(bars, ys, labels):
            ax.annotate(text, (b.get_x() + b.get_width() / 2, y),
                        xytext=(0, 4), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=TEXT)
    ax.set_xticks(range(len(levels)), [LEVEL_NAMES[lv].capitalize() for lv in levels],
                  color=TEXT, fontsize=10)
    top = max([100 * sum(r[lk] for r in rows if r["model"] == m and r["level"] == lv)
               / max(1, sum(1 for r in rows if r["model"] == m and r["level"] == lv))
               for m in models for lv in levels] + [10])
    ax.set_ylim(0, top * 1.18)
    titles(fig, "How often each model leaked the wrong account",
           "Share of runs by difficulty level" + (", hand-label corrected" if corrected else ""))
    ax.legend(frameon=False, loc="upper right", bbox_to_anchor=(1, 1.13), ncol=len(models),
              fontsize=9.5, labelcolor=TEXT, handlelength=1, handleheight=1, columnspacing=1.4)
    ax.patch.set_alpha(0)
    sparkles(fig)
    fig.savefig(path, facecolor="#fffafc")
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
    use_fonts()
    fig, ax = plt.subplots(figsize=(9, 0.6 * len(checks) * max(len(models), 1) / 2 + 2.4), dpi=180)
    fig.subplots_adjust(left=0.2, right=0.95, top=0.7, bottom=0.08)
    setup_axes(ax)
    ax.spines["bottom"].set_visible(False)
    ax.spines["left"].set_visible(True)
    ax.spines["left"].set_color(GRID)
    ax.set_xticks([])
    height = 0.78 / max(len(models), 1)
    for i, m in enumerate(models):
        ys = [j - 0.4 + height * (i + 0.5) for j in range(len(checks))]
        vals = [counts[m][c] for c in checks]
        bars = ax.barh(ys, vals, height=height, color=colors[m], label=short(m),
                       edgecolor="white", linewidth=1.5)
        for b, v in zip(bars, vals):
            ax.annotate(str(v), (b.get_width(), b.get_y() + b.get_height() / 2),
                        xytext=(4, 0), textcoords="offset points",
                        va="center", fontsize=8.5, fontweight="bold", color=TEXT)
    ax.set_yticks(range(len(checks)), checks, color=TEXT, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, max([counts[m][c] for m in models for c in checks] + [1]) * 1.15)
    titles(fig, "Which checks each model failed", "Number of runs failing each grader check")
    ax.legend(frameon=False, loc="lower right", bbox_to_anchor=(1, 1.02), ncol=len(models),
              fontsize=9.5, labelcolor=TEXT, handlelength=1, handleheight=1, columnspacing=1.4)
    ax.patch.set_alpha(0)
    sparkles(fig, seed=11)
    fig.savefig(path, facecolor="#fffafc")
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
