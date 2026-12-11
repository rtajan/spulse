#!/bin/sh
# Create .venv with spulse in editable mode and every extra (dev, docs, mcp).
# StreamPU is built from source (github.com/rtajan/pystreampu, the commit pinned in pyproject.toml):
# a C++ compiler and CMake are needed the first time. PYTHON picks the interpreter (3.10 or later).
set -e
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3.14}
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -e ".[dev,docs,mcp]"
.venv/bin/python -c "import streampu, spulse; print('streampu', streampu.__version__ if hasattr(streampu, '__version__') else '?')"
