"""Typed sources: the only thing a widget subscribes to.

A source has an id (``"task_stats"``, ``"control:gain"``, ``"scalar:crc_ok"``, ``"tap:iq"``), a type
(see ``TYPES``), metadata describing it, and a latest value. Sources are state: a slow
subscriber only needs the latest value, so values may be coalesced on the way out.
"""

import threading

TYPES = ("graph", "task_stats", "scalar", "control", "state", "vector", "complex_vector", "records")


class Source:
    def __init__(self, id, type, meta=None):
        if type not in TYPES:
            raise ValueError(f"unknown source type: {type!r}")
        self.id = id
        self.type = type
        self.meta = dict(meta or {})
        self.value = None
        self.has_value = False
        self.seq = 0  # number of values published

    def describe(self):
        return {"id": self.id, "type": self.type, **self.meta}


class SourceRegistry:
    """Thread-safe set of sources. ``publish`` may be called from any thread."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sources = {}
        self._listeners = []
        self._demand_handlers = []

    def add(self, id, type, **meta):
        with self._lock:
            if id in self._sources:
                raise ValueError(f"source already declared: {id}")
            self._sources[id] = Source(id, type, meta)
        return id

    def get(self, id):
        with self._lock:
            return self._sources[id]

    def has(self, id):
        with self._lock:
            return id in self._sources

    def describe(self):
        with self._lock:
            return [s.describe() for s in self._sources.values()]

    def latest(self, id):
        """Return ``(seq, value)`` of the latest value, or ``None`` if nothing was published."""
        with self._lock:
            s = self._sources[id]
            return (s.seq, s.value) if s.has_value else None

    def publish(self, id, value):
        with self._lock:
            s = self._sources[id]
            s.value, s.has_value = value, True
            s.seq += 1
            seq = s.seq
            listeners = list(self._listeners)
        for fn in listeners:
            fn(id, seq, value)

    def on_demand(self, fn):
        """Call ``fn(id, n)`` when the number of subscribers of a source changes (from the transport's thread).

        Lets a producer work only while someone watches (taps).
        """
        with self._lock:
            self._demand_handlers.append(fn)

    def set_demand(self, id, n):
        with self._lock:
            handlers = list(self._demand_handlers)
        for fn in handlers:
            fn(id, n)

    def listen(self, fn):
        """Call ``fn(id, seq, value)`` on every publication, from the publishing thread.

        ``fn`` must return quickly: it runs on the sampler thread.
        """
        with self._lock:
            self._listeners.append(fn)

    def unlisten(self, fn):
        with self._lock:
            if fn in self._listeners:
                self._listeners.remove(fn)
