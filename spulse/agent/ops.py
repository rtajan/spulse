"""The operations an AI agent needs to debug a sequence, as plain dicts of bounded size (formatted by ``format.py``).

One ``Agent`` wraps one ``Session``. It adds what the raw API lacks for an agent: tasks named instead of numbered, the
tasks SPUlse inserted to observe sockets left out, breakpoints edited by name, and calls that wait (``continue_``, ``step``)
instead of being polled.
"""
import ast
import time

from . import session as sess
from .session import AgentError

POLL = 0.05
MAX_TASKS = 200       # tasks listed by ``graph``
MAX_ROWS = 50         # breakpoints, profile rows
MAX_VALUES = 64       # values per socket in ``inspect``
MAX_TEXT = 2000       # characters of an ``eval`` result


_CONTROL_AUTO = ("control:sequence", "control:sequence_reset", "records:log")


def widgets(widget_type=None):
    """The built-in widgets (``{widgets: [{type, label, description}]}``), or one with its sources, properties and size (``{widget}``).
    It needs no session: the catalogue ships with the package."""
    from .. import catalog
    known = catalog.load()
    if widget_type is None:
        return {"widgets": [{"type": w["type"], "label": w["label"], "description": w.get("description", "")} for _, w in sorted(known.items())]}
    if widget_type not in known:
        raise AgentError(f"no widget {widget_type!r} (built-in: {', '.join(sorted(known))})")
    return {"widget": known[widget_type]}


def check_layout(paths, agent=None):
    """Check layout files (structure, grid, then each widget's properties and sources). With ``agent`` the sources are the ones its
    session declares, so an unknown source or an open choice between several is reported too."""
    from .. import catalog
    from ..cli import check_file
    declared = catalog.Declared(agent.session.get("/api/sources")) if agent is not None else None
    files = []
    for path in paths:
        errors, warnings = check_file(path, None, declared)
        files.append({"path": str(path), "errors": errors, "warnings": warnings})
    return {"files": files, "live": declared is not None, "ok": not any(f["errors"] for f in files)}


NO_DEBUG = ("not available for a pipeline: its stages run at the same time, so there is no step, breakpoint, inspect "
            "or eval; graph, status, continue, pause, profile and stop work")


class Agent:
    def __init__(self, session):
        self.session = session
        self._tasks = None
        self._graph = None

    @classmethod
    def connect(cls, session_file=None, cwd=None):
        return cls(sess.connect(session_file, cwd))

    @classmethod
    def start(cls, script, args=(), probes=True, python=None, timeout=90.0):
        return cls(sess.launch(script, args, probes, python, timeout))

    # ------------------------------------------------------------------ reading the session

    def _graph_data(self):
        if self._graph is None:
            self._graph = self.session.get("/api/graph")
        return self._graph

    def is_pipeline(self):
        """True when the session observes a pipeline (stages that run at the same time: no debug mode)."""
        return bool(self._graph_data().get("pipeline"))

    def _no_debug(self):
        if self.is_pipeline():
            raise AgentError(NO_DEBUG)

    def _debug_state(self):
        self._no_debug()
        d = self.session.get("/api/source?id=state:debug").get("data")
        if d is None:
            raise AgentError("the sequence is not in debug mode (one thread): start it with spulse ctl start, or SPUlse debug mode")
        return d

    def tasks(self):
        """``[{id, name, module, label, tap}]`` of every task; ``tap`` marks the ones SPUlse inserted to observe sockets."""
        if self._tasks is None:
            src = next((s for s in self.session.get("/api/sources") if s.get("id") == "state:debug"), None)
            if src is None and self.is_pipeline():   # no debug state: the tasks of the graph (stage after stage)
                src = {"tasks": self._graph_data().get("tasks", [])}
            if src is None:
                raise AgentError("the sequence is not in debug mode (one thread): there is no debug state to read")
            self._tasks = [{"id": t["id"], "name": t["name"], "module": t["module"], "label": f"{t['module']}.{t['name']}",
                            "tap": str(t["module"]).startswith("Tap ")} for t in src.get("tasks", [])]
        return self._tasks

    def _ref(self, i):
        if i is None:
            return None
        ts = self.tasks()
        return {"id": i, "label": ts[i]["label"]} if 0 <= i < len(ts) else {"id": i, "label": f"task {i}"}

    def resolve_task(self, ref):
        """A task id from an id (``4``, ``"4"``, ``"#4"``) or from a name (``"mul"``, ``"Binaryop<mul>.perform"``): exact label,
        then a unique substring of the label. Tap tasks are never matched by name."""
        ts = self.tasks()
        if isinstance(ref, int) or (isinstance(ref, str) and ref.lstrip("#").isdigit()):
            i = int(str(ref).lstrip("#"))
            if not 0 <= i < len(ts):
                raise AgentError(f"no task {i}: ids go from 0 to {len(ts) - 1} (see graph)")
            return i
        text = str(ref).lower()
        real = [t for t in ts if not t["tap"]]
        for match in (lambda t: t["label"].lower() == text, lambda t: text in t["label"].lower()):
            found = [t for t in real if match(t)]
            if len(found) == 1:
                return found[0]["id"]
            if len(found) > 1:
                raise AgentError(f"{ref!r} matches several tasks: " + ", ".join(f"#{t['id']} {t['label']}" for t in found[:8]) + "; use the id")
        raise AgentError(f"no task named {ref!r}: " + ", ".join(f"#{t['id']} {t['label']}" for t in real[:12]))

    def _sockets(self, task, state=None):
        """Rows of the debug workspace for ``task``: ``{index, name, dir, dtype, elmts, ...}``, the ``status`` sockets left out."""
        state = state or self._debug_state()
        return [r for r in state.get("workspace", []) if r["task"] == task and not r.get("status")]

    def resolve_socket(self, task, ref, state=None):
        rows = self._sockets(task, state)
        for r in rows:
            if r["index"] == ref or r["name"] == ref or (isinstance(ref, str) and ref.isdigit() and r["index"] == int(ref)):
                return r
        raise AgentError(f"task {self.tasks()[task]['label']} has no socket {ref!r}: " + ", ".join(f"{r['index']}={r['name']}" for r in rows))

    def status(self):
        """Where the sequence is: ``state`` (running / paused / stopped), ``frame``, the task that ran last and the next one,
        the breakpoint that stopped it (``hit``), the breakpoints, and an error of the loop if any."""
        run = self.session.get("/api/source?id=control:sequence").get("data")
        if self.is_pipeline():   # no position: every stage runs at the same time
            return {"state": {0: "stopped", 1: "running", 2: "paused"}.get(run, "unknown"), "frame": None, "last": None,
                    "next": None, "mid_frame": False, "hit": None, "error": None, "debugger": False, "breakpoints": [],
                    "pipeline": [{"stage": s["id"], "label": s["label"], "threads": s["threads"], "buffer": s.get("buffer")}
                                 for s in self._graph_data()["pipeline"]["stages"]]}
        d = self._debug_state()
        hit = d.get("hit")
        if hit and hit.get("task") is not None:
            hit = {"id": hit.get("id"), "task": self._ref(hit["task"]), "when": hit.get("when"), "condition": hit.get("condition"),
                   "error": hit.get("error")}
        else:
            hit = None
        return {"state": {0: "stopped", 1: "running", 2: "paused"}.get(run, "unknown"), "frame": d.get("frame"),
                "last": self._ref(d.get("last")), "next": self._ref(d.get("next")), "mid_frame": bool(d.get("mid_frame")),
                "hit": hit, "error": d.get("error"), "debugger": bool(d.get("debugger")), "breakpoints": self._breakpoint_rows(d.get("breakpoints", []))}

    def _key(self):
        d = self._debug_state()
        return (d.get("frame"), d.get("steps"), d.get("last"), d.get("next"), (d.get("hit") or {}).get("id"))

    def graph(self):
        """The tasks (without the tap tasks), their links, and the control flow blocks (for / while / if / switch). For a
        pipeline, a ``stage`` block per stage (the other blocks inside it) and the ``push`` / ``pull`` tasks of the adaptors
        marked ``adaptor``; their links are those of StreamPU (producer -> push -> pull -> consumer)."""
        g = self.session.get("/api/graph")
        taps = {t["id"] for t in self.tasks() if t["tap"]}
        pipe = g.get("pipeline") or {}
        adaptors = set(pipe.get("adaptors", []))
        tasks = [{"id": t["id"], "label": t["label"], "inputs": self._sock_names(g, t["id"], "in"),
                  "outputs": self._sock_names(g, t["id"], "out"), **({"adaptor": True} if t["id"] in adaptors else {})}
                 for t in self.tasks() if not t["tap"]]
        edges = [{"source": e["source"], "target": e["target"], "sockets": [list(p) for p in e["sockets"]]}
                 for e in g.get("edges", []) if e["source"] not in taps and e["target"] not in taps]
        stage_of = {i: f"stage{s['id']}" for s in pipe.get("stages", []) for i in s["tasks"]}
        blocks = [{"id": f"stage{s['id']}", "kind": "stage", "label": s["label"], "parent": None,
                   "tasks": [t for t in s["tasks"] if t not in taps]} for s in pipe.get("stages", [])]
        blocks += [{"id": b["id"], "kind": b["kind"], "label": b["label"],
                    "parent": b.get("parent") if b.get("parent") is not None else stage_of.get((b.get("tasks") or [None])[0]),
                    "tasks": [t for t in b.get("tasks", []) if t not in taps]} for b in (g.get("structures") or {}).get("blocks", [])]
        return {"tasks": tasks[:MAX_TASKS], "edges": edges[:MAX_TASKS * 2], "blocks": blocks[:MAX_TASKS],
                "truncated": len(tasks) > MAX_TASKS}

    @staticmethod
    def _sock_names(g, tid, direction):
        t = next((t for t in g.get("tasks", []) if t["id"] == tid), None)
        return [f"{s['name']}:{s['dtype']}[{s['elmts']}]" for s in (t or {}).get("sockets", []) if s["dir"] == direction and s["name"] != "status"]

    # ------------------------------------------------------------------ driving it

    def _control(self, name, value):
        self.session.post("/api/controls", {"name": name, "value": value})

    def _wait(self, timeout, before):
        """Poll until the sequence is paused at a new place, stopped, or gone. Returns ``(status, how)`` with ``how`` in
        ``paused``, ``stopped``, ``ended`` (the process exited) or ``timeout``."""
        end = time.time() + timeout
        while True:
            if not self.session.alive():
                return None, "ended"
            try:
                st = self.status()
            except AgentError:
                if not self.session.alive():
                    return None, "ended"
                raise
            if st["state"] == "stopped":
                return st, "stopped"
            key = (st["frame"], st["last"] and st["last"]["id"], st["next"] and st["next"]["id"], st["hit"] and st["hit"]["id"])
            if st["state"] == "paused" and (before is None or key != before):
                return st, "paused"
            if time.time() >= end:
                return st, "timeout"
            time.sleep(POLL)

    def _before(self):
        st = self.status()
        return (st["frame"], st["last"] and st["last"]["id"], st["next"] and st["next"]["id"], st["hit"] and st["hit"]["id"])

    def _result(self, st, how, reason=None):
        out = dict(st) if st else {"state": "ended"}
        out["how"] = how
        out["reason"] = "breakpoint" if st and st.get("hit") else reason
        if how == "ended":
            out["output"] = self.output(10)["lines"]
        return out

    def continue_(self, timeout=30.0):
        """Run until a breakpoint, the end of the sequence or ``timeout`` seconds (then it keeps running: call ``pause``)."""
        first = self.status()
        if first["state"] == "stopped":
            raise AgentError("the sequence is stopped, not paused: restart it (spulse ctl stop, then start)")
        before = self._before()
        self._control("sequence", 1)
        st, how = self._wait(timeout, before)
        out = self._result(st, how, "pause")
        if first["state"] == "paused" and first["mid_frame"] and first["last"]:
            out["resumed_mid_frame"] = first["last"]   # the tasks up to this one had already run in that frame
        return out

    def pause(self):
        self._control("sequence", 2)
        st, how = self._wait(5.0, None)
        return self._result(st, how, "pause")

    def step(self, kind="task", count=1, timeout=10.0):
        """One task (``"task"``), the rest of the frame (``"frame"``) or ``count`` frames (``"frames"``), then the position."""
        self._no_debug()
        code = {"task": 1, "frame": 2, "frames": 3}.get(kind)
        if code is None:
            raise AgentError(f"step kind {kind!r}: use task, frame or frames")
        if self.status()["state"] != "paused":
            raise AgentError("the sequence must be paused to step: call pause or continue to a breakpoint first")
        before = self._before()
        if code == 3:
            self._control("debug_count", max(1, int(count)))
        self._control("debug_step", code)
        st, how = self._wait(timeout, before)
        return self._result(st, how, "step")

    # ------------------------------------------------------------------ breakpoints

    def _breakpoint_rows(self, rows):
        return [{"id": b["id"], "task": self._ref(b["task"]), "when": b.get("when"), "socket": b.get("socket"),
                 "condition": b.get("condition"), "enabled": b.get("enabled", True), "hits": b.get("hits", 0), "error": b.get("error")}
                for b in rows[:MAX_ROWS]]

    def breakpoints(self):
        return self._breakpoint_rows(self.session.get("/api/breakpoints"))

    def _post_breakpoints(self, rows):
        spec = [{k: v for k, v in (("task", b["task"]), ("when", b.get("when")), ("socket", b.get("socket")),
                                   ("condition", b.get("condition")), ("enabled", b.get("enabled", True))) if v is not None} for b in rows]
        return self._breakpoint_rows(self.session.post("/api/breakpoints", spec))

    def _current(self):
        return list(self.session.get("/api/breakpoints"))

    def add_breakpoint(self, task, when="after", socket=None, condition=None):
        """Add a breakpoint before or after ``task`` (name or id), optionally on a socket (name or index) and with a Python
        condition on its data (``max(abs(x)) > 0.8``). The whole list is posted again: ids change, use the returned ones."""
        self._no_debug()
        if when not in ("before", "after"):
            raise AgentError("when: use before or after")
        tid = self.resolve_task(task)
        row = {"task": tid, "when": when, "condition": condition or None}
        if socket is not None:
            row["socket"] = self.resolve_socket(tid, socket)["index"]
        return self._post_breakpoints(self._current() + [row])

    def remove_breakpoint(self, bp_id):
        rows = self._current()
        kept = [b for b in rows if b["id"] != bp_id]
        if len(kept) == len(rows):
            raise AgentError(f"no breakpoint {bp_id}: " + (", ".join(str(b["id"]) for b in rows) or "the list is empty"))
        return self._post_breakpoints(kept)

    def clear_breakpoints(self):
        return self._post_breakpoints([])

    # ------------------------------------------------------------------ reading data

    def eval_(self, expr):
        """One line of Python run on the loop thread (names: ``x`` ``z`` ``s`` ``sock(task, socket)`` ``frame`` ``np``)."""
        self._no_debug()
        r = self.session.post("/api/eval", {"expr": expr}, timeout=15)
        text = r.get("result") if r.get("result") is not None else ""
        return {"result": text[:MAX_TEXT] + ("..." if len(text) > MAX_TEXT else ""), "type": r.get("type"), "error": r.get("error")}

    _STATS = ("(lambda a: {{'size': int(a.size), 'dtype': str(a.dtype), 'nan': int(np.isnan(a).sum()), "
              "'min': str(a.min()) if a.dtype.kind != 'c' else None, 'max': str(a.max()) if a.dtype.kind != 'c' else None, "
              "'mean': str(a.mean()), 'head': [str(v) for v in a[:{n}].tolist()]}})(sock({t}, {s!r}))")

    def sources(self):
        """The sources the script declares, for composing a page: the ones a widget can be bound to, with what tells them apart
        (label, unit, bounds, dtype), and the names of the automatic ones (graph, statistics, debugger) apart."""
        rows, auto = [], []
        for s in self.session.get("/api/sources"):
            ident = s["id"]
            if ident in ("graph", "task_stats") or ident.startswith(("state:", "debug:")) or ident in _CONTROL_AUTO or ident.startswith("control:debug_"):
                auto.append(ident)
                continue
            row = {k: s[k] for k in ("id", "type", "label", "unit", "min", "max", "step", "dtype", "elmts", "fps", "momentary") if s.get(k) not in (None, "")}
            if s.get("auto"):
                row["auto"] = True
            rows.append(row)
        return {"sources": rows[:MAX_ROWS * 4], "automatic": auto, "truncated": len(rows) > MAX_ROWS * 4}

    def inspect(self, task, socket=None, n=8):
        """Per socket of ``task`` (or one of them): dtype, size, min, max, mean, NaN count and the first ``n`` values."""
        tid = self.resolve_task(task)
        n = max(1, min(int(n), MAX_VALUES))
        state = self._debug_state()
        rows = [self.resolve_socket(tid, socket, state)] if socket is not None else self._sockets(tid, state)
        out = []
        for r in rows:
            entry = {"index": r["index"], "name": r["name"], "dir": r["dir"], "dtype": r["dtype"], "size": r["elmts"]}
            try:
                got = self.session.post("/api/eval", {"expr": self._STATS.format(n=n, t=tid, s=r["name"])}, timeout=15)
                if got.get("error"):
                    raise ValueError(got["error"])
                entry.update(ast.literal_eval(got["result"]))
            except (AgentError, ValueError, SyntaxError) as e:
                entry.update({"min": r.get("min"), "max": r.get("max"), "head": r.get("head"), "note": f"not read: {e}"})
            out.append(entry)
        return {"task": self._ref(tid), "sockets": out}

    def profile(self, top=5):
        """The tasks that take the most time: share, mean duration, calls per second. The shares are those of the last second
        while the sequence runs; once it is paused that window is empty, so they are computed over the whole run (``basis``)."""
        st = self.session.get("/api/stats")
        if not st or not st.get("tasks"):
            raise AgentError("no statistics yet: run some frames first (continue, or step a few frames)")
        taps = {t["id"] for t in self.tasks() if t["tap"]}
        by = {t["id"]: t for t in self.tasks()}
        known = [t for t in st["tasks"] if t["id"] in by]
        if not any(t.get("n_calls") for t in known):
            raise AgentError("no statistics yet: run some frames first (continue for a second or two, then pause)")
        windowed = sum(t.get("share") or 0 for t in known) > 0
        if windowed:
            share = {t["id"]: t.get("share") or 0 for t in known}
        else:
            total = sum(t.get("total_duration") or 0 for t in known)
            if total <= 0:
                raise AgentError("no statistics yet: run some frames first (continue for a second or two, then pause)")
            share = {t["id"]: (t.get("total_duration") or 0) / total for t in known}
        stages = self.is_pipeline()   # the shares of a pipeline are computed within each stage (its own threads)
        rows = [{"task": self._ref(t["id"]), "share": share[t["id"]], "avg_us": (t.get("avg_duration") or 0) * 1e6,
                 "calls_per_sec": t.get("calls_per_sec") if windowed else None, "n_calls": t.get("n_calls"),
                 **({"stage": t.get("part")} if stages else {})}
                for t in known if t["id"] not in taps]
        rows.sort(key=lambda r: r["share"], reverse=True)
        return {"rows": rows[:max(1, min(int(top), MAX_ROWS))], "n_tasks": len(rows),
                "observation_share": sum(share[i] for i in taps if i in share), "window": st.get("window"),
                "running": st.get("running"), "basis": "window" if windowed else "run", "per_stage": stages}

    def output(self, lines=40):
        """The last lines printed by the script, for a session this agent started (else there is no log to read)."""
        log = sess.log_of(self.session.info)
        if log is None:
            return {"lines": [], "note": "no log: this session was not started by spulse ctl / spulse mcp"}
        return {"lines": sess.tail(log, max(1, min(int(lines), 200)))}

    def stop(self):
        return {"result": sess.stop(self.session)}
