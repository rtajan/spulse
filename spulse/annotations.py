"""What the graph writes inside the blocks of constants and slicers: the value of an ``Array`` and the ``x[a:b:c]`` of a ``Slicer``.

StreamPU keeps neither the slice nor the value in a form the dot export shows, so:

- ``install_slice_recorder()`` wraps ``Socket.__getitem__`` / ``__setitem__`` of StreamPU: the key written by the user
  (``x[:5]``, ``x[2]``, ``x[1:8:2]``) is attached to the Slicer module that the call builds. It must run before the sequence is built
  (``import spulse`` does it). A Slicer built any other way is read back from its index array.
- ``annotate_tasks(tasks, dots)`` returns ``{task id: {"kind": "const" | "slice", "text": ...}}`` for ``SequenceMonitor``.
"""
import numpy as np

_state = {"installed": False, "key": None}
MAX_TEXT = 200


def _bound(v):
    return "" if v is None else str(int(v))


def slice_text(key):
    """``x[a:b:c]`` for a slice (an omitted bound stays empty, a step of 1 is left out), ``x[i]`` for an index."""
    if isinstance(key, slice):
        step = "" if key.step in (None, 1) else ":" + _bound(key.step)
        return f"x[{_bound(key.start)}:{_bound(key.stop)}{step}]"
    if isinstance(key, (int, np.integer)):
        return f"x[{int(key)}]"
    return None


def _from_indices(idx):
    """The slice that an index array stands for (an arithmetic progression), else ``x[…]``."""
    idx = np.asarray(idx).reshape(-1)
    if idx.size == 1:
        return f"x[{int(idx[0])}]"
    if idx.size >= 2:
        step = int(idx[1] - idx[0])
        if step != 0 and np.all(np.diff(idx) == step):
            stop = int(idx[-1]) + (1 if step > 0 else -1)
            return slice_text(slice(int(idx[0]), stop, step))
    return "x[…]"


def install_slice_recorder():
    """Wrap StreamPU's ``Socket[...]`` so that every Slicer module remembers the key it was built from (once, never fails)."""
    if _state["installed"]:
        return
    try:
        import streampu as spu
        from streampu import _socket
    except Exception:
        return
    original = _socket.Slicer

    def slicer(socket, index, *args, **kw):
        module = original(socket, index, *args, **kw)
        try:
            module._spulse_slice = slice_text(_state["key"]) or (_from_indices(index) if not isinstance(index, (int, np.integer)) else f"x[{int(index)}]")
        except Exception:
            pass
        return module

    def wrap(method):
        def wrapped(self, key, *args):
            _state["key"] = key
            try:
                return method(self, key, *args)
            finally:
                _state["key"] = None
        return wrapped

    _socket.Slicer = slicer
    spu.Socket.__getitem__ = wrap(spu.Socket.__getitem__)
    spu.Socket.__setitem__ = wrap(spu.Socket.__setitem__)
    _state["installed"] = True


def _number(v):
    if isinstance(v, (complex, np.complexfloating)):
        return f"{v.real:g}{v.imag:+g}j"
    if isinstance(v, (float, np.floating)):
        return f"{v:g}"
    return str(v.item() if hasattr(v, "item") else v)


def const_text(values):
    """``5`` for one value, ``[1, 2, 3]`` for several (cut after ``MAX_TEXT`` characters)."""
    flat = np.asarray(values).reshape(-1)
    text = _number(flat[0]) if flat.size == 1 else "[" + ", ".join(_number(v) for v in flat[:64]) + (", …" if flat.size > 64 else "") + "]"
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1] + "…"


def annotate_tasks(tasks):
    """``{index in tasks: {"kind", "text"}}`` for the tasks of ``Array`` (constants), ``Slicer`` and ``Incrementer`` (``+= 1``) modules."""
    notes = {}
    for i, task in enumerate(tasks):
        try:
            cls = type(task.module).__name__
            if cls.startswith("Array"):
                data = np.array(task.sockets[0], copy=False)
                notes[i] = {"kind": "const", "text": const_text(data[0] if data.ndim > 1 else data)}   # first frame
            elif cls.startswith("Incrementer"):
                notes[i] = {"kind": "incr", "text": "+= 1"}
            elif cls == "Slicer":
                text = getattr(task.module, "_spulse_slice", None) or "x[…]"
                if task.name.startswith("write"):
                    text += " ←"
                notes[i] = {"kind": "slice", "text": text}
        except Exception:
            continue
    return notes
