PY ?= python3

.PHONY: tasks test

tasks:
	$(PY) generator/make_variants.py
	$(PY) generator/validate_tasks.py

test:
	python grader/test_grader.py
