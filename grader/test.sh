#!/bin/bash
mkdir -p /logs/verifier
env -u LD_PRELOAD -u FAKETIME python3 /tests/grade.py \
  --tests-dir /tests --output-dir /app/output
