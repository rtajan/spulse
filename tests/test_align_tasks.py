"""Task ids of the graph = indices of the task list, also for a sequence with sub-sequences (a loop)."""
from types import SimpleNamespace as NS

from spulse.dot_parser import align_to_tasks


class Sock:
    def __init__(self, name, direction, task):
        self.name, self.direction, self.task, self.src = name, "directions." + direction, task, None

    def get_bound_socket(self):
        return self.src


def make_task(module, name, ins=()):
    t = NS(module=NS(name=module), name=name)
    t.sockets = [Sock(i, "IN", t) for i in ins] + [Sock("out", "OUT", t)]
    return t


def feed(task, inp, source):
    next(s for s in task.sockets if s.name == inp).src = next(s for s in source.sockets if s.name == "out")


def dot_task(i, module, name, ins=()):
    return {"id": i, "name": name, "module": module, "module_class": module, "subsequence": 0,
            "sockets": [{"dir": "in", "name": n} for n in ins] + [{"dir": "out", "name": "out"}]}


def test_ids_follow_the_task_list_not_the_dot_numbering():
    # list order (get_tasks_per_threads): gen, tap, select, deint-a (after select), deint-b (after gen)
    gen = make_task("Gen", "generate")
    tap = make_task("Tap", "observe", ["in"])
    sel = make_task("Switcher", "select", ["in"])
    da = make_task("Itl", "deinterleave", ["nat"])
    db = make_task("Itl", "deinterleave", ["nat"])
    feed(tap, "in", gen); feed(sel, "in", gen); feed(da, "nat", sel); feed(db, "nat", gen)
    tasks = [gen, tap, sel, da, db]
    # dot numbering: sub-sequences in order, so select comes before the tap, and the two deinterleave are swapped
    graph = {"tasks": [dot_task(0, "Gen", "generate"), dot_task(1, "Switcher", "select", ["in"]),
                       dot_task(2, "Itl", "deinterleave", ["nat"]), dot_task(3, "Itl", "deinterleave", ["nat"]),
                       dot_task(4, "Tap", "observe", ["in"])],
             "edges": [{"source": 0, "target": 1, "sockets": [["out", "in"]]},
                       {"source": 1, "target": 2, "sockets": [["out", "nat"]]},   # dot 2 is fed by select
                       {"source": 0, "target": 3, "sockets": [["out", "nat"]]},   # dot 3 is fed by gen
                       {"source": 0, "target": 4, "sockets": [["out", "in"]]}],
             "subsequences": []}
    g = align_to_tasks(graph, tasks)
    assert [(t["id"], t["name"]) for t in g["tasks"]] == [(0, "generate"), (1, "observe"), (2, "select"),
                                                         (3, "deinterleave"), (4, "deinterleave")]
    assert sorted((e["source"], e["target"]) for e in g["edges"]) == [(0, 1), (0, 2), (0, 4), (2, 3)]


def test_a_graph_that_does_not_match_is_left_alone():
    graph = {"tasks": [dot_task(0, "A", "a")], "edges": [], "subsequences": []}
    assert align_to_tasks(graph, [make_task("B", "b")]) is graph
    assert align_to_tasks(graph, [object()]) is graph  # a fake sequence
