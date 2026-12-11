"""Turn the Graphviz export of a StreamPU sequence into a task-level graph.

``Sequence.export_dot`` draws one node per socket, nested in a cluster per task,
per module and per sub-sequence. For display we only keep one node per task and
merge socket-to-socket edges into task-to-task edges.

``Pipeline.export_dot`` adds a cluster per stage around those of its sequence; the ``id = N`` of the tasks starts
again at 0 in each stage, so a task of a pipeline gets the id ``N`` plus the number of tasks of the stages before it
(the order of ``spulse.pipeline.PipelineView.tasks``). The links between the ``push`` and ``pull`` tasks of an
adaptor (dashed in the dot) are marked ``"adaptor": True``.
"""

import re

_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|->|[{}\[\]=;,]|[^\s{}\[\]=;,"]+', re.S)
_TASK_LABEL = re.compile(r"^(?P<name>.+) \(id = (?P<id>\d+)\)$")
_SUBSEQ_LABEL = re.compile(r"^Sub-sequence (?P<id>\d+) \(depth = (?P<depth>\d+)\)$")
_STAGE_LABEL = re.compile(r"^Pipeline stage (?P<id>\d+) \((?P<threads>\d+) thread\(s\)\)$")
_SOCKET_LABEL = re.compile(r"^(?P<dir>in|out|fwd)\[(?P<idx>\d+)\]:(?P<name>.+)$")


def _unquote(tok):
    if tok.startswith('"'):
        tok = tok[1:-1].replace('\\"', '"')
    return tok.replace("\\n", "\n")


class _Cluster:
    def __init__(self, parent=None):
        self.parent = parent
        self.attrs = {}
        self.nodes = []
        self.children = []


def _parse_attrs(tokens, i):
    """Parse ``[k=v, ...]`` starting at tokens[i] == '['; return (attrs, next index)."""
    attrs = {}
    i += 1
    while tokens[i] != "]":
        if tokens[i] in ",;":
            i += 1
            continue
        key = _unquote(tokens[i])
        attrs[key] = _unquote(tokens[i + 2])
        i += 3
    return attrs, i + 1


def _parse(text):
    tokens = _TOKEN.findall(text)
    root = _Cluster()
    edges = []
    cur = root
    i = tokens.index("{") + 1
    while i < len(tokens):
        tok = tokens[i]
        if tok == "subgraph":
            child = _Cluster(cur)
            cur.children.append(child)
            cur = child
            i += 3  # subgraph <name> {
        elif tok == "}":
            cur = cur.parent
            if cur is None:
                break
            i += 1
        elif tok in ("node", "edge", "graph") and tokens[i + 1] == "[":
            _, i = _parse_attrs(tokens, i + 1)
        elif tok == ";":
            i += 1
        elif tokens[i + 1] == "=":
            cur.attrs[_unquote(tok)] = _unquote(tokens[i + 2])
            i += 3
        elif tokens[i + 1] == "->":
            src, dst = _unquote(tok), _unquote(tokens[i + 2])
            i += 3
            attrs = {}
            if i < len(tokens) and tokens[i] == "[":
                attrs, i = _parse_attrs(tokens, i)
            edges.append((src, dst, attrs))
        else:
            attrs = {}
            i += 1
            if tokens[i] == "[":
                attrs, i = _parse_attrs(tokens, i)
            cur.nodes.append((_unquote(tok), attrs))
    return root, edges


def _walk(cluster):
    yield cluster
    for child in cluster.children:
        yield from _walk(child)


def _module_info(label):
    """Module cluster label is 'Class[\\nCustom name]\\nexec order: [..]\\naddr: ..'."""
    lines = [l for l in label.split("\n") if l and not l.startswith(("exec order:", "addr:"))]
    cls = lines[0] if lines else "?"
    return cls, (lines[1] if len(lines) > 1 else cls)


def _stage_of(cluster):
    """The stage of a pipeline that holds ``cluster`` (its index), or ``None`` out of a pipeline."""
    while cluster is not None:
        m = _STAGE_LABEL.match(cluster.attrs.get("label", ""))
        if m:
            return int(m["id"])
        cluster = cluster.parent
    return None


def parse_sequence_dot(text):
    """Return ``{"tasks": [...], "edges": [...], "subsequences": [...]}``, plus ``"stages"`` for a pipeline.

    Task ``id`` values are those printed by StreamPU (``"name (id = N)"``), which
    follow the order of ``Sequence.get_tasks_per_threads()[0]``; in a pipeline, they follow the stages one after the
    other and each task has its ``"stage"``.
    """
    root, raw_edges = _parse(text)
    tasks, subsequences, socket_owner = [], [], {}
    stages = {}   # index -> number of threads, for a pipeline

    for cl in _walk(root):
        m = _STAGE_LABEL.match(cl.attrs.get("label", ""))
        if m:
            stages[int(m["id"])] = int(m["threads"])
            continue
        m = _SUBSEQ_LABEL.match(cl.attrs.get("label", ""))
        if m:
            subsequences.append({"id": int(m["id"]), "depth": int(m["depth"])})
            continue
        m = _TASK_LABEL.match(cl.attrs.get("label", ""))
        if not m:
            continue
        module_cl = cl.parent
        subseq_cl = module_cl.parent if module_cl else None
        cls, name = _module_info(module_cl.attrs.get("label", "") if module_cl else "")
        ss = _SUBSEQ_LABEL.match(subseq_cl.attrs.get("label", "")) if subseq_cl else None
        task = {
            "id": int(m["id"]),
            "name": m["name"],
            "module": name,
            "module_class": cls,
            "subsequence": int(ss["id"]) if ss else 0,
            "sockets": [],
        }
        stage = _stage_of(cl)
        if stage is not None:
            task["stage"] = stage
        for node_id, attrs in cl.nodes:
            sm = _SOCKET_LABEL.match(attrs.get("label", ""))
            if sm:
                task["sockets"].append({"dir": sm["dir"], "name": sm["name"]})
                socket_owner[node_id] = (task["id"], sm["name"], stage or 0)
        tasks.append(task)

    if stages:   # ids restart at 0 in each stage: shift them by the tasks of the stages before
        count = dict.fromkeys(stages, 0)
        for t in tasks:
            count[t.get("stage", 0)] = max(count.get(t.get("stage", 0), 0), t["id"] + 1)
        offset, acc = {}, 0
        for st in sorted(count):
            offset[st], acc = acc, acc + count[st]
        for t in tasks:
            t["id"] += offset[t.get("stage", 0)]
    else:
        offset = {0: 0}
    socket_owner = {node: (tid + offset[stg], name) for node, (tid, name, stg) in socket_owner.items()}

    merged, dashed = {}, set()
    for src, dst, attrs in raw_edges:
        if src not in socket_owner or dst not in socket_owner:
            continue
        (t_src, s_src), (t_dst, s_dst) = socket_owner[src], socket_owner[dst]
        if t_src == t_dst:
            continue
        merged.setdefault((t_src, t_dst), []).append([s_src, s_dst])
        if attrs.get("style") == "dashed":
            dashed.add((t_src, t_dst))

    edges = [{"source": s, "target": t, "sockets": socks, **({"adaptor": True} if (s, t) in dashed else {})}
             for (s, t), socks in merged.items()]
    tasks.sort(key=lambda t: t["id"])
    out = {"tasks": tasks, "edges": edges, "subsequences": subsequences}
    if stages:
        out["stages"] = [{"id": s, "threads": stages[s]} for s in sorted(stages)]
    return out


def align_to_tasks(graph, tasks):
    """Renumber ``graph`` so that a task id is its index in ``tasks`` (``get_tasks_per_threads()[0]``).

    The ``id = N`` of the dot is the order of the sub-sequences, then the order inside each one. It matches the list of
    tasks only for a sequence without sub-sequences; with a ``Switcher`` or an ``Iterator`` (a loop) the two differ, so
    ids taken from the dot would designate other tasks (stats, sockets, taps, stepping). Tasks are paired by module and
    task name; identical candidates are told apart by what feeds their input sockets, then by order. If the sequence
    cannot be read this way the graph is returned unchanged.
    """
    try:
        names = [(t.module.name, t.name) for t in tasks]
        feed = []  # per task: {input socket name: index of the task whose output feeds it}
        index = {id(t): i for i, t in enumerate(tasks)}
        for t in tasks:
            f = {}
            for sck in t.sockets:
                if str(sck.direction).endswith("IN"):
                    src = sck.get_bound_socket()
                    if src is not None and id(src.task) in index:
                        f[sck.name] = index[id(src.task)]
            feed.append(f)
    except Exception:  # a fake sequence, another version of StreamPU
        return graph
    dots = graph["tasks"]
    if len(dots) != len(tasks):
        return graph
    feeders = {}  # dot id -> {input socket name: dot id of the feeding task}
    for e in graph["edges"]:
        for out, inp in e["sockets"]:
            feeders.setdefault(e["target"], {})[inp] = e["source"]
    cand = {d["id"]: [i for i, n in enumerate(names) if n == (d["module"], d["name"])] for d in dots}
    if any(not c for c in cand.values()):
        return graph
    changed = True
    while changed:
        changed = False
        taken = {c[0] for c in cand.values() if len(c) == 1}
        for did, c in cand.items():
            keep = [i for i in c if (len(c) == 1 or i not in taken)]
            for inp, src in feeders.get(did, {}).items():
                if len(cand[src]) == 1:
                    keep = [i for i in keep if feed[i].get(inp, cand[src][0]) == cand[src][0]]
            if keep != c and keep:
                cand[did], changed = keep, True
    mapping, used = {}, set()
    for did in sorted(cand):  # what is left: by order
        free = [i for i in cand[did] if i not in used]
        if not free:
            return graph
        mapping[did] = free[0]
        used.add(free[0])
    if len(used) != len(tasks):
        return graph
    out = dict(graph)
    out["tasks"] = sorted(({**d, "id": mapping[d["id"]]} for d in dots), key=lambda d: d["id"])
    out["edges"] = [{**e, "source": mapping[e["source"]], "target": mapping[e["target"]]} for e in graph["edges"]]
    return out
