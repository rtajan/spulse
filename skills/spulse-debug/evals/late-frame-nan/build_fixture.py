"""Builds files/levels_lib.pyc, a sourceless module (not given to the agent).  python build_fixture.py"""
import py_compile
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
LIB = '''"""Reference levels of the receiver (vendor library)."""
import numpy as np


def numerator(n):
    out = np.ones(8, dtype=np.float32)
    if n >= 700:
        out[3] = 0.0
    return out


def denominator(n):
    out = np.full(8, 2.0, dtype=np.float32)
    if n >= 700:
        out[3] = 0.0
    return out
'''
with tempfile.TemporaryDirectory() as d:
    src = Path(d) / "levels_lib.py"
    src.write_text(LIB)
    (HERE / "files").mkdir(exist_ok=True)
    py_compile.compile(str(src), cfile=str(HERE / "files" / "levels_lib.pyc"), doraise=True)
print("levels_lib.pyc written: from call 700 on, element 3 of both inputs is 0, so numerator / denominator is 0/0 = NaN")
