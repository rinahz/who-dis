PY ?= python3

.PHONY: tasks test

tasks:
	$(PY) generator/make_variants.py

test:
	python grader/test_grader.py
