"""Tables of objects updated by key: the aircraft of an ADS-B receiver, the stations of a scanner, the users of a cell.

The script updates a row from any thread (``table.update(key, **fields)``: a lock and a dict update); the monitor publishes
the whole table, as the source ``records:<name>``, at most once a sampling period and only when it changed. Rows not
updated for ``expire`` seconds are dropped.
"""

import re
import threading
import time

_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


class Table:
    def __init__(self, name, columns=None, key="key", label=None, expire=None, max_rows=500):
        """``columns``: the fields shown, in order, each a name or ``(name, label)`` or ``(name, label, unit)``; the
        fields not listed are kept and shown after them. ``key``: the title of the key column. ``expire``: seconds
        after which a row not updated is dropped (``None``: never). ``max_rows``: past it, the oldest rows go."""
        if not _NAME.match(name):
            raise ValueError(f"table name must match {_NAME.pattern}: {name!r}")
        if expire is not None and not expire > 0:
            raise ValueError("expire must be > 0 or None")
        if max_rows < 1:
            raise ValueError("max_rows must be >= 1")
        self.name = name
        self.id = f"records:{name}"
        self.label = label or name
        self.key = key
        self.columns = [self._column(c) for c in (columns or [])]
        self.expire = expire
        self.max_rows = max_rows
        self._rows = {}          # key -> {"key", "first", "t", "n", "fields"}
        self._lock = threading.Lock()
        self._dirty = True
        self.total = 0           # distinct keys seen since the start

    @staticmethod
    def _column(c):
        if isinstance(c, str):
            return {"name": c, "label": c}
        name, label, *unit = c
        return {"name": name, "label": label, **({"unit": unit[0]} if unit else {})}

    def describe(self):
        return {"label": self.label, "kind": "table", "key": self.key, "columns": self.columns}

    def update(self, key, **fields):
        """Set ``fields`` of the row ``key`` (created if new); the other fields of the row are kept. From any thread."""
        now = time.time()
        key = str(key)
        with self._lock:
            row = self._rows.get(key)
            if row is None:
                if len(self._rows) >= self.max_rows:   # room for the new one: the oldest goes
                    del self._rows[min(self._rows, key=lambda k: self._rows[k]["t"])]
                row = self._rows[key] = {"key": key, "first": now, "n": 0, "fields": {}}
                self.total += 1
            row["t"] = now
            row["n"] += 1
            row["fields"].update(fields)
            self._dirty = True

    def remove(self, key):
        with self._lock:
            if self._rows.pop(str(key), None) is not None:
                self._dirty = True

    def clear(self):
        with self._lock:
            self._rows.clear()
            self._dirty = True

    def rows(self):
        """A copy of the rows, the most recently updated first."""
        with self._lock:
            return sorted(({**r, "fields": dict(r["fields"])} for r in self._rows.values()), key=lambda r: -r["t"])

    def value(self, now=None, force=False):
        """The value to publish (``{key, columns, rows, total}``), or ``None`` if nothing changed. Drops expired rows."""
        now = time.time() if now is None else now
        with self._lock:
            if self.expire is not None:
                old = [k for k, r in self._rows.items() if now - r["t"] > self.expire]
                for k in old:
                    del self._rows[k]
                self._dirty |= bool(old)
            if not (self._dirty or force):
                return None
            self._dirty = False
            rows = [{**r, "fields": dict(r["fields"])} for r in self._rows.values()]
        rows.sort(key=lambda r: -r["t"])
        return {"key": self.key, "columns": self.columns, "rows": rows, "total": self.total, "time": now}
