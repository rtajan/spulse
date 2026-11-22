"""Where the code of a task is, so that an editor can open it.

StreamPU does not tell which Python function runs a task: ``module.create_codelet(task, function)`` hands the function to C++ and
forgets where it came from. ``install_codelet_recorder()`` wraps ``create_codelet`` so that SPUlse remembers the function of each task
(it must run before the sequence is built, ``import spulse`` does it). ``locate(task)`` then answers the file and the line.

A task of a native module (``Binaryop``, ``Source``…) has no Python function: ``locate`` says so, and there is nothing to open.
"""
import functools
import inspect

_state = {"installed": False, "patched": set()}
_by_task = {}   # id(task) -> (task, function); the task is kept so that its id is not reused
_by_name = {}   # (module name, task name) -> [function]: when the sequence holds a copy of the task (a clone), the name finds it again


def _function(codelet):
    """The plain function behind a codelet: through ``functools.partial``, bound methods, decorators and callable objects."""
    for _ in range(10):
        if isinstance(codelet, functools.partial):
            codelet = codelet.func
        elif inspect.ismethod(codelet):
            codelet = codelet.__func__
        elif hasattr(codelet, "__wrapped__"):
            codelet = codelet.__wrapped__
        elif not inspect.isroutine(codelet) and callable(codelet) and hasattr(type(codelet), "__call__") and not inspect.isclass(codelet):
            codelet = type(codelet).__call__
        else:
            break
    return codelet


def _record(module, task, codelet):
    try:
        _by_task[id(task)] = (task, codelet)
        _by_name.setdefault((module.name, task.name), []).append(codelet)
    except Exception:
        pass   # the recorder must never break the user's script


def install_codelet_recorder():
    """Wrap ``create_codelet`` of every StreamPU module class that defines it (once, never fails)."""
    if _state["installed"]:
        return
    try:
        import streampu as spu
    except Exception:
        return
    _state["installed"] = True
    for cls in [c for c in vars(spu).values() if inspect.isclass(c)]:
        for base in cls.__mro__:
            if "create_codelet" not in base.__dict__ or base in _state["patched"]:
                continue
            try:
                original = base.create_codelet

                @functools.wraps(original)
                def create_codelet(self, task, codelet, *args, __original=original, **kw):
                    _record(self, task, codelet)
                    return __original(self, task, codelet, *args, **kw)

                base.create_codelet = create_codelet
                _state["patched"].add(base)
            except Exception:
                pass


def locate(task):
    """``{"kind": "python", "file", "line", "name"}`` where the Python function of the task is defined, else ``{"kind": "native", "error"}``."""
    codelet = _by_task.get(id(task), (None, None))[1]
    if codelet is None:
        try:
            found = _by_name.get((task.module.name, task.name), [])
        except Exception:
            found = []
        codelet = found[0] if len(found) == 1 else None
    function = _function(codelet) if codelet is not None else None
    code = getattr(function, "__code__", None)
    if code is None:
        try:
            label = f"{task.module.name}.{task.name}"
        except Exception:
            label = "this task"
        why = ("no Python function is known for it: it is native code (C++), or its codelet was created before SPUlse was imported"
               if codelet is None else "its codelet is not a Python function")
        return {"kind": "native", "error": f"{label}: {why}"}
    return {"kind": "python", "file": code.co_filename, "line": code.co_firstlineno, "name": getattr(function, "__qualname__", function.__name__)}
