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
        # A loop selects before it commutes (the ids follow the execution order); an `if` commutes first. The order tells
        # them apart where a cycle cannot: an `if` inside a loop is on a cycle too.
        loop = s < c and c in _reach(edges.succ(s), edges.succ, {s}) and s in _reach(edges.succ(c), edges.succ, {c})
        ends = {j: [a for a, _ in edges.producers(s, f"in_data{j}")] for j in range(n_paths)}

        def inside(k, srcs):  # tasks of the path k that lead to the given producers of the select
            back = _reach(srcs, edges.pred, {c, s})
            return {t for t in fwd[k] & back if t not in (s, c)}

        if loop:
            if n_paths != 2:
                continue
            # The body is the path that leads back to the select. In a loop nested in another one the exit path leads
            # back to it as well (through the outer loop): StreamPU's convention, body on path 0, settles it.
            k = back_in = None
            for kk in range(n_paths):
                bi = next((j for j, srcs in ends.items() if srcs and all(a in fwd[kk] or a == c for a in srcs)), None)
                if s in fwd[kk] and bi is not None:
                    k, back_in = kk, bi
                    break
            if k is None:
                continue
            members = inside(k, [a for a in ends[back_in] if a != c])
            ctrl = [a for a, _ in edges.producers(c, "in_ctrl")]
            iterator = next((a for a in ctrl if by_id[a]["module_class"] == "Iterator"), None)
            extra = set()
            label = "while"
            kind = "while"
            if iterator is not None:
                kind, label = "for", f"for ×{getattr(modules[iterator], 'limit', '?')}"
                extra = {t for t, m in modules.items() if m is modules[iterator]}
            hidden = {s, c} | extra
            if kind == "while":
                # The test of a `while` is shown: its `commute` stays, as a decision, with the tasks that compute the condition
                # (from the loop value, before the decision), inside the block; only the `select` that closes the loop is hidden.
                back = _reach([a for a in ctrl], edges.pred, {s, c})
                cond = back & _reach(edges.succ(s), edges.succ, {c})
                for t in [t for t in back if by_id[t]["module_class"] == "Iterator"]:   # `max_iter`: its counter belongs to the test
                    cond |= {u for u, m in modules.items() if m is modules[t]}
                members = members | cond | {c}
                hidden = {s}
            # The way back, drawn from the socket that ends the body to the socket that starts it
            ends_ = [(a, o) for a, o in edges.producers(s, f"in_data{back_in}") if a != c]
            # a `for` goes back to the start of its body; a `while` goes back to where the loop value enters the test
            # (the condition is computed from it before the decision), i.e. to the first consumer of the `select`
            starts_ = [(b, i) for b, i in edges.consumers(c, f"out_data{k}") if b != s]
            if kind == "while":
                starts_ = sorted(edges.consumers(s, "out_data")) or starts_
            back = {"from": list(ends_[0]), "to": list(starts_[0])} if ends_ and starts_ else None
            found.append({"kind": kind, "label": label, "s": s, "c": c, "members": members, "hidden": hidden,
                          "body": k, "back_in": back_in, "paths": [], "back": back})
        else:
            if n_paths < 2 or s not in _reach(edges.succ(c), edges.succ, {c}):
                continue
            paths = [(k, inside(k, [a for a in ends[k] if a != c])) for k in range(n_paths)]
            members = set().union(*(p for _, p in paths))
            # The `Switcher` tasks stay visible: `commute` is drawn as a demultiplexer (one way in, one way out per branch)
            # and `select` as a multiplexer, inside the block, around the branches.
            found.append({"kind": "if" if n_paths == 2 else "switch", "label": "if" if n_paths == 2 else "switch",
                          "s": s, "c": c, "members": members | {s, c}, "hidden": set(), "pair": {s, c}, "paths": paths})
    if not found:
        return None

    hidden_all = set().union(*(st["hidden"] for st in found))
    # A structure inside another one belongs to its body, with the tasks that only it needs (the `Iterator` of a `for`
    # is fed by nothing, so following the data does not reach it).
    for st in found:
        for other in found:
            if other is not st and other["hidden"] & st["members"]:
                st["members"] |= other["hidden"]

    # The tap of a socket of the body belongs to the block (taps only: another sink fed from the body stays outside).
    tap_modules = [t.module for t in created_taps()]
    for st in found:
        for t in by_id:
            preds = edges.pred(t)
            if t not in st["members"] and t not in st["hidden"] and preds and not edges.succ(t) \
                    and any(modules[t] is m for m in tap_modules) \
                    and all(p in st["members"] for p in preds):
                st["members"].add(t)

    # A constant (a task that reads an array: no input) used only inside a block is part of it, and of the branch that uses
    # it: otherwise the drawing puts it next to its consumer, across the border of the block.
    constants = [t for t in by_id if by_id[t]["module_class"] == "Array" and edges.succ(t) and t not in hidden_all]
    for st in found:
        for t in constants:
            users = set(edges.succ(t))
            if users <= st["members"] | st["hidden"] and t not in st["members"]:
                st["members"].add(t)
        st["paths"] = [(k, tasks_k | {t for t in constants if set(edges.succ(t)) <= tasks_k}) for k, tasks_k in st["paths"]]

    # An `elif` is an `if` whose else path holds only another `if` (and the relayers that carry the value to it): it stays
    # a block of its own inside the `else` of the first, with its own demultiplexer and multiplexer, and is labelled `elif`.
    chained, relays = set(), set()
    for st in found:
        if st["kind"] == "if" and len(st["paths"]) == 2:
            rest = st["paths"][1][1]
            for other in found:
                if other is not st and other["kind"] == "if" and other["pair"] <= rest:
                    left = rest - other["members"] - other["hidden"]
                    if all(by_id[t]["module_class"] == "Relayer" for t in left):
                        other["label"] = "elif"
    for st in found:
        if st["kind"] == "if":
            st["branches"] = [("then", st["paths"][0][1]), ("else", st["paths"][1][1])]
        elif st["kind"] == "switch":   # StreamPU's Switch always ends with the Default path
            last = len(st["paths"]) - 1
            st["branches"] = [("default" if k == last else f"case {k}", t) for k, t in st["paths"]]
    every = found

    # Blocks: the structures, and the branches of the ifs, nested by containment of their tasks.
    blocks = []
    for st in found:
        st["block"] = len(blocks)
        blocks.append({"id": len(blocks), "kind": st["kind"], "label": st["label"],
                       "all": set(st["members"]) | st["hidden"], "hidden": st["hidden"] | (relays & st["members"]),
                       "back": st.get("back")})
        for label, tasks_k in st.get("branches", []):
            if tasks_k:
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
    hidden = set().union(*(st["hidden"] for st in every)) | relays
    out_blocks = []
    for b in blocks:
        inner = set().union(*(o["all"] for o in blocks if o["parent"] == b["id"]), set())
        out_blocks.append({"id": b["id"], "kind": b["kind"], "label": b["label"], "parent": b["parent"],
                           "tasks": sorted(b["all"] - inner - hidden), **({"back": b["back"]} if b.get("back") else {})})

    # Links: innermost structure first, on a working copy of the edges.
    added = set()
    for st in sorted(every, key=lambda st: len(st["members"])):
        s, c = st["s"], st["c"]
        if st["kind"] == "while":
            # the loop value reaches the decision (and the condition) from where the loop starts
            init = [j for j in range(2) if j != st["back_in"]][0]
            edges.connect(edges.producers(s, f"in_data{init}"), edges.consumers(s, "out_data"), added)
        elif st["kind"] == "for":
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
        # an `if` / `switch` keeps its own demultiplexer and multiplexer: its links stay as they are
        edges.drop(st["hidden"])
    virtual = [{"source": a, "target": b, "sockets": [list(p) for p in edges.pairs[(a, b)]], "virtual": True}
               for (a, b) in sorted(added) if (a, b) in edges.pairs and a not in hidden and b not in hidden]
    # hidden task -> the block that stands for it (a chained `if` belongs to the block of the chain)
    owners = {}
    for st in every:
        mine = [f for f in found if st["hidden"] <= f["members"] | f["hidden"]]
        owner = st if st in found else min(mine, key=lambda f: len(f["members"]))
        owners.update({t: owner["block"] for t in st["hidden"]})
    for t in relays:
        owners[t] = min((f for f in found if t in f["members"]), key=lambda f: len(f["members"]))["block"]
    glyphs = {}   # the Switcher tasks that stay visible, as the multiplexer pair of their block
    cases = {}    # demultiplexer task -> {output socket: name of the case it feeds}
    for st in found:
        if st["kind"] in ("if", "switch"):
            glyphs[st["c"]], glyphs[st["s"]] = "demux", "mux"
            cases[st["c"]] = {f"out_data{k}": name for (k, _), (name, _) in zip(st["paths"], st["branches"])}
        elif st["kind"] == "while":
            glyphs[st["c"]] = "decision"
    return {"blocks": out_blocks, "hidden": sorted(hidden), "edges": virtual, "owners": owners, "glyphs": glyphs, "cases": cases}
