"""Builds the files of the case from scratch: signals.pyc (a sourceless module) and stages.json. Not given to the agent.

    python build_fixture.py        # writes files/signals.pyc and files/stages.json, prints the expected answer
"""
import json
import py_compile
import random
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
DATA = [3, 7, 2, 9]
NAMES = ["dc-offset", "agc", "scale", "mixer", "bias", "gain", "norm", "shift", "trim", "boost"]
INT32 = 2 ** 31

LIB = '''"""Front-end samples (vendor library)."""
import numpy as np


def levels():
    return np.array(%r, dtype=np.int32)
''' % DATA


def simulate(stages):
    """First stage (1-based) whose exact result leaves the int32 range, with the values going in and the wrapped values going out."""
    x = list(DATA)
    for i, s in enumerate(stages, 1):
        y = [a + s["value"] if s["op"] == "add" else a * s["value"] for a in x]
        if any(not -INT32 <= v < INT32 for v in y):
            wrapped = [((v + INT32) % (2 * INT32)) - INT32 for v in y]
            return i, x, wrapped
        x = y
    return None, x, None


def make(seed):
    rng = random.Random(seed)
    stages = []
    for i in range(30):
        op = "mul" if i % 2 else "add"
        value = rng.choice([1, 1, 2, 2, 3]) if op == "mul" else rng.randint(1, 40)
        stages.append({"name": f"{rng.choice(NAMES)}-{i + 1:02d}", "op": op, "value": value})
    for i in rng.sample(range(1, 30, 2), 2):          # decoys: big constants that do not overflow by themselves
        stages[i]["value"] = rng.choice([1000, 4096, 20000])
    return stages


if __name__ == "__main__":
    for seed in range(1, 200000):
        stages = make(seed)
        k, before, after = simulate(stages)
        big = [i + 1 for i, s in enumerate(stages) if s["op"] == "mul" and s["value"] >= 1000]
        if k and 12 <= k <= 26 and len(big) == 2 and max(big) < k - 2:
            break
    else:
        raise SystemExit("no seed found")
    (HERE / "files").mkdir(exist_ok=True)
    (HERE / "files" / "stages.json").write_text(json.dumps(stages, indent=1) + "\n")
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "signals.py"
        src.write_text(LIB)
        py_compile.compile(str(src), cfile=str(HERE / "files" / "signals.pyc"), doraise=True)
    print(f"seed {seed}: first overflow at stage {k} = {stages[k - 1]}; decoys (big constants) at stages {big}")
    print("exact values going in :", before)
    print("int32 values going out:", after)
