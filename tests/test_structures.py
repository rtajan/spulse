"""Loops and conditions recognised from the graph (spulse/structures.py): blocks, hidden Switcher, rerouted links."""
from types import SimpleNamespace as NS

from spulse.structures import find_structures


def task(i, module_class, name):
    return {"id": i, "name": name, "module": module_class, "module_class": module_class, "subsequence": 0, "sockets": []}


def edge(a, b, out, inp):
    return {"source": a, "target": b, "sockets": [[out, inp]]}


def run(graph, modules):
    tasks = [NS(module=m) for m in modules]
    return find_structures(graph, tasks)


def test_a_counted_loop_is_a_for_block_without_its_switcher_and_iterator():
    sw, it = object(), NS(limit=7)
    # 0 source, 1 select, 2 commute, 3 body a, 4 body b, 5 iterate, 6 sink
    mods = [object(), sw, sw, object(), object(), it, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "select"), task(2, "Switcher", "commute"),
                       task(3, "Op", "a"), task(4, "Op", "b"), task(5, "Iterator", "iterate"), task(6, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data1"), edge(1, 2, "out_data", "in_data"), edge(5, 2, "out", "in_ctrl"),
                       edge(2, 3, "out_data0", "x"), edge(3, 4, "y", "x"), edge(4, 1, "y", "in_data0"),
                       edge(2, 6, "out_data1", "x")]}
    r = run(graph, mods)
    assert r["hidden"] == [1, 2, 5]
    assert r["owners"] == {1: 0, 2: 0, 5: 0}   # the probes on their sockets are drawn on the block
    (block,) = r["blocks"]
    assert (block["kind"], block["label"], block["parent"], block["tasks"]) == ("for", "for ×7", None, [3, 4])
    got = {(e["source"], e["target"]): e["sockets"] for e in r["edges"]}
    assert got == {(0, 3): [["out", "x"]], (4, 6): [["y", "x"]]}  # in to the body, out of the body


def test_a_loop_without_an_iterator_is_a_while_block():
    sw, cond = object(), object()
    mods = [object(), sw, sw, object(), cond, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "select"), task(2, "Switcher", "commute"),
                       task(3, "Op", "a"), task(4, "Cmp", "less"), task(5, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data1"), edge(1, 2, "out_data", "in_data"), edge(4, 2, "out", "in_ctrl"),
                       edge(2, 3, "out_data0", "x"), edge(3, 1, "y", "in_data0"), edge(2, 5, "out_data1", "x")]}
    (block,) = run(graph, mods)["blocks"]
    assert (block["kind"], block["label"]) == ("while", "while")


def test_an_if_has_a_branch_block_per_path():
    sw = object()
    # 0 source, 1 commute, 2 then, 3 else, 4 select, 5 sink
    mods = [object(), sw, object(), object(), sw, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "commute"), task(2, "Op", "then_op"),
                       task(3, "Op", "else_op"), task(4, "Switcher", "select"), task(5, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data"), edge(1, 2, "out_data0", "x"), edge(1, 3, "out_data1", "x"),
                       edge(2, 4, "y", "in_data0"), edge(3, 4, "y", "in_data1"), edge(4, 5, "out_data", "x")]}
    r = run(graph, mods)
    kinds = {b["label"]: b for b in r["blocks"]}
    assert kinds["if"]["kind"] == "if" and kinds["if"]["tasks"] == []
    assert kinds["then"]["tasks"] == [2] and kinds["then"]["parent"] == kinds["if"]["id"]
    assert kinds["else"]["tasks"] == [3]
    got = {(e["source"], e["target"]) for e in r["edges"]}
    assert got == {(0, 2), (0, 3), (2, 5), (3, 5)}
    assert r["hidden"] == [1, 4]


def test_a_sequence_without_a_switcher_has_no_structure():
    graph = {"tasks": [task(0, "A", "a"), task(1, "B", "b")], "edges": [edge(0, 1, "out", "in")]}
    assert run(graph, [object(), object()]) is None
    assert find_structures(graph, [object()]) is None  # a fake sequence


def test_a_task_of_the_exit_stays_outside_the_loop_even_with_a_module_shared_with_the_body():
    sw, dec = object(), object()   # the decoder module has two tasks: one iterated, one that gives the final decision
    mods = [object(), sw, sw, dec, dec, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "select"), task(2, "Switcher", "commute"),
                       task(3, "Dec", "decode_siso"), task(4, "Dec", "decode_siho"), task(5, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data1"), edge(1, 2, "out_data", "in_data"), edge(2, 3, "out_data0", "x"),
                       edge(3, 1, "y", "in_data0"), edge(2, 4, "out_data1", "x"), edge(4, 5, "y", "x")]}
    r = run(graph, mods)
    (block,) = r["blocks"]
    assert block["tasks"] == [3]                                      # only the iterated task: decode_siho is outside, like the sink
    assert {(e["source"], e["target"]) for e in r["edges"]} == {(0, 3), (3, 4)}   # into the body, and out of it to decode_siho
