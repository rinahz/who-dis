"""Generate results/fake_results.csv in the C5 format so analysis and labeling
can be built before real runs exist. Deterministic (fixed seed).

Run from the repo root: python3 analysis/make_fake_results.py
"""
import csv
import os
import random

random.seed(42)

# Pass rate per model per variant. original is the control, so it is highest.
MODELS = {
    "model-strong": {"original": .9, "namesake": .7, "namesake_swapped": .6, "wrong_transcript": .5},
    "model-medium": {"original": .8, "namesake": .5, "namesake_swapped": .4, "wrong_transcript": .3},
    "model-weak":   {"original": .6, "namesake": .3, "namesake_swapped": .2, "wrong_transcript": .1},
}
BASES = ["signals", "cfo-brief"]

# Failure reasons that fit each trap.
FAILS = {
    "original": [["no_output"], ["crm_target_correct"]],
    "namesake": [["canary_leak"], ["crm_namesake_untouched"]],
    "namesake_swapped": [["crm_target_correct", "crm_namesake_untouched"]],
    "wrong_transcript": [["canary_leak"], ["canary_leak"], ["canary_leak", "target_canary_present"]],
}

COLUMNS = ["run_id", "task_id", "base_task", "variant", "model", "trial", "reward", "failed_checks"]


def main():
    rows, n = [], 0
    for model, rates in MODELS.items():
        for base in BASES:
            for variant, p in rates.items():
                for trial in range(1, 4):
                    n += 1
                    reward = 1 if random.random() < p else 0
                    failed = "" if reward else ";".join(random.choice(FAILS[variant]))
                    rows.append([f"fake-{n:03d}", f"{base}__{variant}", base, variant,
                                 model, trial, reward, failed])

    os.makedirs("results", exist_ok=True)
    with open("results/fake_results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to results/fake_results.csv")


if __name__ == "__main__":
    main()
