#!/bin/sh
# Install step for the agent (contract install_cmd). The agent is standard-library
# Python, so it only needs python3. The CFO task image already has it; some other
# images (e.g. tb2 tasks) don't, so install it there.
set -e
if command -v python3 >/dev/null 2>&1; then
  python3 --version
  exit 0
fi
echo "python3 not found; installing it"
if command -v apt-get >/dev/null 2>&1; then
  apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 >/dev/null
elif command -v apk >/dev/null 2>&1; then
  apk add --no-cache python3 >/dev/null
elif command -v dnf >/dev/null 2>&1; then
  dnf install -y -q python3
elif command -v yum >/dev/null 2>&1; then
  yum install -y -q python3
else
  echo "no supported package manager to install python3" >&2
  exit 1
fi
python3 --version
