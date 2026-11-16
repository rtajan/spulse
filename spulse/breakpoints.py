"""Breakpoints of the debug mode: stop the sequence when a task has run, always or when its data satisfy a condition.

A breakpoint is on a task, and stops the sequence ``after`` the task has run (the default) or ``before`` it runs. Without
condition it stops every time. With a condition, written as a small Python expression, it stops when the expression is
true for the data of the task: those it has just produced (``after``), or those it is about to read (``before``: the
inputs hold what the tasks upstream computed, the outputs still hold the previous frame):

    max(abs(x)) > 0.8          x[0] == 0          any(isnan(x))          mean(abs(z)) < 0.1 and frame > 100

Names the expression can use:
  ``x``      the chosen socket of the task (the first output by default, the first input for ``before``) as a flat array of numbers
  ``z``      the same values read as interleaved I, Q pairs: complex numbers (``x[0::2] + 1j * x[1::2]``)
  ``s``      every socket of the task, ``s[0]``, ``s[1]``... (flat arrays), for a condition on an input
  ``frame``  the number of frames the sequence has completed
  ``n``      the number of values of ``x``
  functions  abs max min sum mean std median any all isnan isinf isfinite sqrt argmax argmin len real imag angle

The expression is parsed once and checked against a short list of what is allowed (no attribute, no import, no
call but the functions above, no power, no list or string): it cannot run arbitrary code or build a huge number.
It runs on the thread that runs the sequence, after the task, so its cost is the cost of reading ``x`` with numpy:
each breakpoint counts its evaluations and its time, and the pages show the average.
"""

import ast
import time

import numpy as np

MAX_CONDITION = 300

FUNCTIONS = {
    "abs": np.abs, "max": np.max, "min": np.min, "sum": np.sum, "mean": np.mean, "std": np.std, "median": np.median,
    "any": np.any, "all": np.all, "isnan": np.isnan, "isinf": np.isinf, "isfinite": np.isfinite, "sqrt": np.sqrt,
    "argmax": np.argmax, "argmin": np.argmin, "len": len, "real": np.real, "imag": np.imag, "angle": np.angle,
}
NAMES = {"x", "z", "s", "frame", "n"} | set(FUNCTIONS)

_ALLOWED = (
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.UAdd, ast.BinOp, ast.Add, ast.Sub,
    ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.Call, ast.Name, ast.Load, ast.Constant, ast.Subscript, ast.Slice, ast.Tuple,
)


def compile_condition(text):
    """Check an expression and return its compiled code; raises ``ValueError`` with what is wrong."""
    text = (text or "").strip()
    if len(text) > MAX_CONDITION:
        raise ValueError(f"condition too long (more than {MAX_CONDITION} characters)")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"syntax error: {e.msg}") from None
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError(f"{type(node).__name__} is not allowed in a condition")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float, complex, bool)):
            raise ValueError("only numbers are allowed as constants")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords:
                raise ValueError("only these functions can be called: " + " ".join(sorted(FUNCTIONS)))
        if isinstance(node, ast.Name) and node.id not in NAMES:
            raise ValueError(f'unknown name "{node.id}" (use x, z, s, frame, n or a function)')
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    return compile(tree, "<condition>", "eval"), used


class Breakpoint:
    """One breakpoint: ``task`` (index), ``socket`` (index of the socket read as ``x``, or ``None``: the first output),
    ``condition`` (empty: always), ``enabled``. ``hits``, ``evals`` and ``seconds`` are counted while the sequence runs."""

    def __init__(self, id, task, condition="", socket=None, enabled=True, when="after"):
        if when not in ("before", "after"):
            raise ValueError(f'when must be "before" or "after", not {when!r}')
        self.id, self.task, self.socket, self.enabled, self.when = int(id), int(task), (None if socket is None else int(socket)), bool(enabled), when
        self.condition = (condition or "").strip()
        self.code, self.used = compile_condition(self.condition) if self.condition else (None, set())
        self.hits = self.evals = 0
        self.seconds = 0.0
        self.error = None
        self._index = self.socket    # the socket read as x: chosen, or the first output (looked up at the first check)

    def to_dict(self):
        return {"id": self.id, "task": self.task, "when": self.when, "socket": self.socket, "condition": self.condition, "enabled": self.enabled,
                "hits": self.hits, "evals": self.evals, "avg_us": round(1e6 * self.seconds / self.evals, 2) if self.evals else None,
                "error": self.error}

    def check(self, task, frame):
        """Has the condition become true for the data of ``task``? Counts the hit. A condition that fails is disabled
        and reports its error (the sequence stops, so that the user sees it)."""
        if not self.enabled:
            return False
        if self.code is None:
            self.hits += 1
            return True
        t0 = time.perf_counter()
        try:
            # only what the condition names is read: each socket read costs a few microseconds
            env = {"frame": frame, **FUNCTIONS}
            if "s" in self.used:
                env["s"] = [np.array(s, copy=False).reshape(-1) for s in task.sockets]
            if self.used & {"x", "z", "n"}:
                k = self._index
                if k is None:
                    k = self._index = next((i for i, s in enumerate(task.sockets) if str(s.direction).split(".")[-1].lower() == ("in" if self.when == "before" else "out")), 0)
                x = env["s"][min(k, len(task.sockets) - 1)] if "s" in env else np.array(task.sockets[min(k, len(task.sockets) - 1)], copy=False).reshape(-1)
                env["x"], env["n"] = x, x.size
                if "z" in self.used:
                    m = x.size - x.size % 2
                    env["z"] = x[0:m:2] + 1j * x[1:m:2] if m else x.astype(complex)
            result = bool(eval(self.code, {"__builtins__": {}}, env))  # noqa: S307  (the tree was checked by compile_condition)
        except Exception as e:
            self.enabled = False
            self.error = f"{type(e).__name__}: {e}"
            self.evals += 1
            self.seconds += time.perf_counter() - t0
            return True
        self.evals += 1
        self.seconds += time.perf_counter() - t0
        if result:
            self.hits += 1
        return result
