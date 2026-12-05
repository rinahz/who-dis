PY ?= python3

.PHONY: tasks
tasks:
	$(PY) generator/make_variants.py
