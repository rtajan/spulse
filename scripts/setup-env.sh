#!/bin/sh
# Crée .venv avec spulse (mode éditable) et pytest.
# StreamPU n'est pas sur PyPI : donner le site-packages d'un environnement qui l'a
# (même version de Python) pour le rendre visible dans .venv :
#   STREAMPU_SITE=/chemin/vers/env/lib/python3.13/site-packages scripts/setup-env.sh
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
