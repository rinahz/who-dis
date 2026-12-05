#!/bin/bash
mkdir -p /logs/verifier
env -u LD_PRELOAD -u FAKETIME python3 /tests/grade.py \
  --tests-dir /tests --output-dir /app/output

# Keep a copy of the agent's deliverables next to the verifier logs so they
# come back in `valk run download` and can be hand-labelled (P4-4, P4-5).
# Files under /app/output were NOT in the tb2 download; see reference/NOTES.md.
mkdir -p /logs/verifier/agent_output
cp -r /app/output/. /logs/verifier/agent_output/ 2>/dev/null || true
