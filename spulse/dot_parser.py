"""Turn the Graphviz export of a StreamPU sequence into a task-level graph.

``Sequence.export_dot`` draws one node per socket, nested in a cluster per task,
per module and per sub-sequence. For display we only keep one node per task and
merge socket-to-socket edges into task-to-task edges.
"""

import re

_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|->|[{}\[\]=;,]|[^\s{}\[\]=;,"]+', re.S)
_TASK_LABEL = re.compile(r"^(?P<name>.+) \(id = (?P<id>\d+)\)$")
_SUBSEQ_LABEL = re.compile(r"^Sub-sequence (?P<id>\d+) \(depth = (?P<depth>\d+)\)$")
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


def parse_sequence_dot(text):
    """Return ``{"tasks": [...], "edges": [...], "subsequences": [...]}``.

    Task ``id`` values are those printed by StreamPU (``"name (id = N)"``), which
    follow the order of ``Sequence.get_tasks_per_threads()[0]``.
    """
    root, raw_edges = _parse(text)
    tasks, subsequences, socket_owner = [], [], {}

    for cl in _walk(root):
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
        for node_id, attrs in cl.nodes:
            sm = _SOCKET_LABEL.match(attrs.get("label", ""))
            if sm:
                task["sockets"].append({"dir": sm["dir"], "name": sm["name"]})
                socket_owner[node_id] = (task["id"], sm["name"])
        tasks.append(task)

    merged = {}
    for src, dst, _ in raw_edges:
        if src not in socket_owner or dst not in socket_owner:
            continue
        (t_src, s_src), (t_dst, s_dst) = socket_owner[src], socket_owner[dst]
        if t_src == t_dst:
            continue
        merged.setdefault((t_src, t_dst), []).append([s_src, s_dst])

    edges = [{"source": s, "target": t, "sockets": socks} for (s, t), socks in merged.items()]
    tasks.sort(key=lambda t: t["id"])
    return {"tasks": tasks, "edges": edges, "subsequences": subsequences}
