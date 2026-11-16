#!/bin/sh
# Create .venv with spulse (editable mode) and pytest.
# StreamPU is not on PyPI: give the site-packages of an environment that has it
# (same Python version) to make it visible in .venv:
#   STREAMPU_SITE=/path/to/env/lib/python3.13/site-packages scripts/setup-env.sh
set -e
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3.13}
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install -q -e ".[dev]"
if [ -n "$STREAMPU_SITE" ]; then
  site=$(.venv/bin/python -c "import sysconfig;print(sysconfig.get_paths()['purelib'])")
  echo "$STREAMPU_SITE" > "$site/streampu-env.pth"
fi
.venv/bin/python -c "import streampu" 2>/dev/null && echo "streampu: ok" || echo "streampu: absent (voir STREAMPU_SITE)"
