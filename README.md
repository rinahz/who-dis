# who-dis: does a sales agent leak another customer's facts?

A sales agent preparing for a CFO meeting finds another customer's meeting transcript in its deal folder. Does it keep that customer's facts out of its brief, emails and CRM updates?

The base task is Revenue Bench's `prep-cfo-meeting-brief` ([snorkel-ai/RevBench](https://github.com/snorkel-ai/RevBench) @ `12742c0`). The target account is Pemberton Packaging Group. The planted transcript belongs to a lookalike, Pemberton Health Partners. There are 7 tasks: `cfo__original` (no transcript) plus `cfo__{obvious,medium,hard}_{money,people}`. A code-only grader scores each run 1 (pass) or 0 (fail).

## Repo layout

```
generator/   transcripts + script that builds tasks/ from Revenue Bench
grader/      scoring code (grade.py, test.sh) and its tests
agent/       tool-using agent and Valkyrie contract
pipeline/    starts runs on Valkyrie, downloads them, builds results.csv
analysis/    summary tables, charts, hand labels
reference/   notes on how Valkyrie behaves (NOTES.md)
results/     results.csv, summary, charts (raw downloads are git-ignored)
vendor/      Revenue Bench clone (git-ignored)
tasks/       generated tasks (git-ignored)
```

## Setup

Needs Python 3 (the scripts use only the standard library, except `analysis/`, which needs `pip install -r requirements.txt` for matplotlib).

1. **Valkyrie.** Install the Valkyrie CLI (`valk`) and sign in (`valk login`) to your organization.
2. **Sandbox provider.** We run on Modal. Store the Modal credentials as a secret (`valk secret set modal-credentials`) and configure the provider with it (`valk provider set`; see `valk provider set --help`).
3. **Agent.** Install `mini_swe_agent` once:
   ```sh
   valk agent install https://github.com/vals-ai/public-agent-registry/tree/main/agents/mini_swe_agent
   ```
4. **Models.** The models are OpenAI-compatible endpoints on Modal, listed in `pipeline/models.yaml`. Store the API key and one base URL per model as secrets (each prompts for the value):
   ```sh
   valk secret set modal-model-key      # Modal proxy token ID and secret joined by "."
   valk secret set kimi-base-url        # base URLs are in pipeline/models.yaml
   valk secret set glm-base-url
   valk secret set deepseek-base-url
   ```
   To use your own models, edit `pipeline/models.yaml` (`name`, `base_url`, `secret`).
5. **Tasks.** Build the 7 tasks (clones Revenue Bench into `vendor/`) and push them as a dataset:
   ```sh
   python3 generator/make_variants.py --tasks-dir tasks/v1
   valk dataset push who-dis/v1 ./tasks/v1 --tag v2
   ```
   Our results come from dataset `who-dis/v1` at version 2 (tag `v2`, the current grader), which `make eval` uses by default. A run picks a version with `--dataset who-dis/v1@v2`. If your push gets a different version or tag, pass it as `DATASET=who-dis/v1@<tag>`.

## Run

```sh
make eval                          # all models, 3 trials each, dataset who-dis/v1@v2
make eval TRIALS=1 MODELS=kimi     # quick check on one model
```

`make eval` runs three steps, which you can also run one at a time:

- `make run`: `pipeline/run_all.py` starts one Valkyrie run per model and trial, waits, and downloads to `results/raw/`. If it is interrupted, rerun with `python3 pipeline/run_all.py --resume ...`.
- `make collect`: `pipeline/collect.py` writes `results/results.csv`.
- `make analyze`: `analysis/analyze.py` writes `results/summary.md` and `results/charts/`.

One task takes about 8 minutes end to end. `make test` runs the grader's own tests.

See `reference/NOTES.md` for how Valkyrie behaves and the changes every Revenue Bench task needs.
