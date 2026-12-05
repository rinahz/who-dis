PY ?= python3

# Override on the command line, e.g. make eval TRIALS=1 MODELS=kimi
DATASET ?= who-dis/v1@v2
TRIALS ?= 3
MODELS ?=

.PHONY: tasks eval run collect analyze test

# Build tasks/ from Revenue Bench plus our transcripts.
tasks:
	$(PY) generator/make_variants.py
	$(PY) generator/validate_tasks.py

# Full eval: start runs on Valkyrie, wait, download, then build results.csv and the summary.
eval: run collect analyze

run:
	$(PY) pipeline/run_all.py --dataset $(DATASET) --trials $(TRIALS) $(if $(MODELS),--models-only $(MODELS))

collect:
	$(PY) pipeline/collect.py

analyze:
	$(PY) analysis/analyze.py

test:
	$(PY) grader/test_grader.py
