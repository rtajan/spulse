"""Control flow structures of a sequence: ``for`` / ``while`` loops and ``if`` / ``switch``.

StreamPU builds them from a ``Switcher`` (its task ``commute`` sends a value down one of several paths, its task
``select`` takes the value of the path that ran) and, for a counted loop, an ``Iterator``. The ``with`` blocks of
``streampu`` (``If``, ``Switch``, ``For``, ``While``...) and a hand-wired loop give the same graph, so the
structures are recognised from it:

- ``select`` then ``commute``, and a path from ``commute`` back to ``select``: a loop (``for`` if an ``Iterator``
  drives ``commute``, ``while`` otherwise);
- ``commute`` then ``select`` with the paths in between: ``if`` (two paths) or ``switch`` (more).

The result is what a drawing needs to show them like the code does: blocks around their tasks, with the ``Switcher``
(and the ``Iterator`` of a ``for``) hidden and the links rerouted around them. ``find_structures`` only reads the
graph (ids = indices of the task list, see ``align_to_tasks``) and the modules of the tasks.
"""

import re

from .tap import created_taps


def _out_index(name):
    m = re.fullmatch(r"out_data(\d+)", name)
    return int(m[1]) if m else None


def _in_index(name):
    m = re.fullmatch(r"in_data(\d+)", name)
    return int(m[1]) if m else None


class _Edges:
    """Task-to-task edges with their socket pairs, with the lookups of the ports of a task."""

    def __init__(self, edges):
        self.pairs = {}
        for e in edges:
            self.pairs.setdefault((e["source"], e["target"]), []).extend(map(tuple, e["sockets"]))

    def consumers(self, task, out_name):
        """[(consumer task, its input socket)] of an output socket."""
        return [(b, i) for (a, b), ps in self.pairs.items() if a == task for o, i in ps if o == out_name]

    def producers(self, task, in_name):
        """[(producer task, its output socket)] of an input socket."""
        return [(a, o) for (a, b), ps in self.pairs.items() if b == task for o, i in ps if i == in_name]

    def succ(self, task):
        return [b for (a, b) in self.pairs if a == task]

    def pred(self, task):
        return [a for (a, b) in self.pairs if b == task]

    def drop(self, tasks):
        self.pairs = {k: v for k, v in self.pairs.items() if k[0] not in tasks and k[1] not in tasks}

    def connect(self, sources, targets, added):
        for a, out in sources:
            for b, inp in targets:
                if a != b:
                    self.pairs.setdefault((a, b), [])
                    if (out, inp) not in self.pairs[(a, b)]:
                        self.pairs[(a, b)].append((out, inp))
                    added.add((a, b))


def _reach(start, step, stop):
    seen, todo = set(), [t for t in start if t not in stop]
    while todo:
        t = todo.pop()
        if t in seen:
            continue
        seen.add(t)
        todo += [n for n in step(t) if n not in stop and n not in seen]
    return seen


def find_structures(graph, tasks):
    """Return ``{"blocks": [...], "hidden": [...], "edges": [...]}`` or ``None`` when there is no structure.

    ``blocks``: ``{id, kind, label, parent, tasks}`` with ``kind`` in ``for``, ``while``, ``if``, ``switch``, ``path``
    (a branch of an ``if`` / ``switch``), ``tasks`` the tasks drawn directly in the block (not in a block inside it).
    ``hidden``: the ``Switcher`` and ``Iterator`` tasks the blocks stand for, ``owners`` the block of each (the probes
    on their sockets are drawn on it). ``edges``: the links to draw in place of
    those of the hidden tasks (``source``, ``target``, ``sockets``).
    """
    try:
        modules = {t["id"]: tasks[t["id"]].module for t in graph["tasks"]}
    except Exception:  # a fake sequence
        return None
    by_id = {t["id"]: t for t in graph["tasks"]}
    pairs = {}
    for t in graph["tasks"]:
        if t["module_class"] == "Switcher" and t["name"] in ("select", "commute"):
            pairs.setdefault(id(modules[t["id"]]), {})[t["name"]] = t["id"]
    edges = _Edges(graph["edges"])

    found = []  # one dict per structure, from the original graph
    for pair in pairs.values():
        if len(pair) != 2:
            continue
        s, c = pair["select"], pair["commute"]
        n_paths = len({_out_index(o) for (a, b), ps in edges.pairs.items() if a == c for o, _ in ps} - {None})
        fwd = {}
        for k in range(n_paths):
            seeds = [b for b, _ in edges.consumers(c, f"out_data{k}")]
            fwd[k] = _reach(seeds, edges.succ, {c})  # may contain s: the path comes back to the select
        loop = c in _reach(edges.succ(s), edges.succ, {s}) and s in _reach(edges.succ(c), edges.succ, {c})
        ends = {j: [a for a, _ in edges.producers(s, f"in_data{j}")] for j in range(n_paths)}

        def inside(k, srcs):  # tasks of the path k that lead to the given producers of the select
            back = _reach(srcs, edges.pred, {c, s})
            return {t for t in fwd[k] & back if t not in (s, c)}

        if loop:
            body = [k for k in range(n_paths) if s in fwd[k]]
            if len(body) != 1 or n_paths != 2:
                continue
            k = body[0]
            back_in = next((j for j, srcs in ends.items() if srcs and all(a in fwd[k] or a == c for a in srcs)), None)
            if back_in is None:
                continue
            members = inside(k, [a for a in ends[back_in] if a != c])
            # A task fed by the exit whose module also has a task in the body belongs to the loop: it works on the state
            # the iterations leave in that module (the final decision of the decoder that the body iterates).
            body_modules = [modules[t] for t in members]
            members |= {t for t, _ in edges.consumers(c, f"out_data{1 - k}")
                        if t not in (s, c) and by_id[t]["module_class"] != "Switcher"
                        and any(modules[t] is m for m in body_modules)}
            ctrl = [a for a, _ in edges.producers(c, "in_ctrl")]
            iterator = next((a for a in ctrl if by_id[a]["module_class"] == "Iterator"), None)
            extra = set()
            label = "while"
            kind = "while"
            if iterator is not None:
                kind, label = "for", f"for ×{getattr(modules[iterator], 'limit', '?')}"
                extra = {t for t, m in modules.items() if m is modules[iterator]}
            found.append({"kind": kind, "label": label, "s": s, "c": c, "members": members, "hidden": {s, c} | extra,
                          "body": k, "back_in": back_in, "paths": []})
        else:
            if n_paths < 2 or s not in _reach(edges.succ(c), edges.succ, {c}):
                continue
            paths = [(k, inside(k, [a for a in ends[k] if a != c])) for k in range(n_paths)]
            members = set().union(*(p for _, p in paths))
            found.append({"kind": "if" if n_paths == 2 else "switch", "label": "if" if n_paths == 2 else "switch",
                          "s": s, "c": c, "members": members, "hidden": {s, c}, "paths": paths})
    if not found:
        return None

    # The tap of a socket of the body belongs to the block (taps only: another sink fed from the body stays outside).
    tap_modules = [t.module for t in created_taps()]
    for st in found:
        for t in by_id:
            preds = edges.pred(t)
            if t not in st["members"] and t not in st["hidden"] and preds and not edges.succ(t) \
                    and any(modules[t] is m for m in tap_modules) \
                    and all(p in st["members"] for p in preds):
                st["members"].add(t)

    # Blocks: the structures, and the branches of the ifs, nested by containment of their tasks.
    blocks = []
    for st in found:
        st["block"] = len(blocks)
        blocks.append({"id": len(blocks), "kind": st["kind"], "label": st["label"],
                       "all": set(st["members"]) | st["hidden"], "hidden": st["hidden"]})
        for k, tasks_k in st["paths"]:
            if tasks_k:
                label = ("then", "else")[k] if len(st["paths"]) == 2 else f"case {k}"
                blocks.append({"id": len(blocks), "kind": "path", "label": label, "all": set(tasks_k),
                               "hidden": set(), "owner": st["block"]})
    def encloses(o, b):  # o is a bigger block that holds b (a path holds the structure that fills it exactly)
        return o["all"] > b["all"] or (o["all"] == b["all"] and o["kind"] == "path" and b["kind"] != "path")

    for b in blocks:
        if "owner" in b:
            b["parent"] = b["owner"]
        else:
            enclosing = sorted((o for o in blocks if o is not b and encloses(o, b)), key=lambda o: len(o["all"]))
            b["parent"] = enclosing[0]["id"] if enclosing else None
    hidden = set().union(*(st["hidden"] for st in found))
    out_blocks = []
    for b in blocks:
        inner = set().union(*(o["all"] for o in blocks if o["parent"] == b["id"]), set())
        out_blocks.append({"id": b["id"], "kind": b["kind"], "label": b["label"], "parent": b["parent"],
                           "tasks": sorted(b["all"] - inner - hidden)})

    # Links: innermost structure first, on a working copy of the edges.
    added = set()
    for st in sorted(found, key=lambda st: len(st["members"])):
        s, c = st["s"], st["c"]
        if st["kind"] in ("for", "while"):
            init = [j for j in range(2) if j != st["back_in"]][0]
            entry = edges.consumers(c, f"out_data{st['body']}")
            exit_ = edges.consumers(c, f"out_data{1 - st['body']}")
            back = edges.producers(s, f"in_data{st['back_in']}")
            start = edges.producers(s, f"in_data{init}")
            entry = [(b, i) for b, i in entry if b != s]
            if entry:
                edges.connect(start, entry, added)
                edges.connect([(a, o) for a, o in back if a != c], exit_, added)
            else:
                edges.connect(start, exit_, added)
        else:
            source = edges.producers(c, "in_data")
            after = edges.consumers(s, "out_data")
            for k, _ in st["paths"]:
                entry = edges.consumers(c, f"out_data{k}")
                if any(b == s for b, _ in entry):
                    edges.connect(source, after, added)
                    continue
                edges.connect(source, entry, added)
                edges.connect([(a, o) for a, o in edges.producers(s, f"in_data{k}") if a != c], after, added)
        edges.drop(st["hidden"])
    virtual = [{"source": a, "target": b, "sockets": [list(p) for p in edges.pairs[(a, b)]], "virtual": True}
               for (a, b) in sorted(added) if (a, b) in edges.pairs and a not in hidden and b not in hidden]
    owners = {t: st["block"] for st in found for t in st["hidden"]}  # hidden task -> the block that stands for it
    return {"blocks": out_blocks, "hidden": sorted(hidden), "edges": virtual, "owners": owners}
