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
    assert block["back"] == {"from": [4, "y"], "to": [3, "x"]}   # the way back: end socket of the body to its start socket


def test_a_loop_without_an_iterator_is_a_while_block():
    sw, cond = object(), object()
    mods = [object(), sw, sw, object(), cond, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "select"), task(2, "Switcher", "commute"),
                       task(3, "Op", "a"), task(4, "Cmp", "less"), task(5, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data1"), edge(1, 2, "out_data", "in_data"), edge(4, 2, "out", "in_ctrl"),
                       edge(2, 3, "out_data0", "x"), edge(3, 1, "y", "in_data0"), edge(2, 5, "out_data1", "x")]}
    (block,) = run(graph, mods)["blocks"]
    assert (block["kind"], block["label"]) == ("while", "while")
    assert block["back"] == {"from": [3, "y"], "to": [2, "in_data"]}   # back to where the loop value enters the test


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
    assert kinds["if"]["kind"] == "if" and kinds["if"]["tasks"] == [1, 4]   # the demultiplexer and the multiplexer, in the block
    assert kinds["then"]["tasks"] == [2] and kinds["then"]["parent"] == kinds["if"]["id"]
    assert kinds["else"]["tasks"] == [3]
    assert r["edges"] == [] and r["hidden"] == []     # the links stay as they are: source > demux > branches > mux > sink
    assert r["glyphs"] == {1: "demux", 4: "mux"}
    assert r["cases"] == {1: {"out_data0": "then", "out_data1": "else"}}   # written beside the outputs of the demultiplexer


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
    assert block["tasks"] == [2, 3]   # the decision (a `while` shows its test) and the iterated task: decode_siho is outside, like the sink
    assert {(e["source"], e["target"]) for e in r["edges"]} == {(0, 2)}   # the loop value reaches the decision; the exit link is the original one
    assert r["glyphs"] == {2: "decision"}


def test_an_elif_is_an_if_block_in_the_else_of_the_first_with_its_own_pair():
    sw1, sw2 = object(), object()
    # 0 source, 1 commute, 2 then, 3 relayer, 4 commute, 5 elif, 6 else, 7 select, 8 select, 9 sink
    mods = [object(), sw1, object(), object(), sw2, object(), object(), sw2, sw1, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "commute"), task(2, "Op", "then_op"),
                       task(3, "Relayer", "relay"), task(4, "Switcher", "commute"), task(5, "Op", "elif_op"),
                       task(6, "Op", "else_op"), task(7, "Switcher", "select"), task(8, "Switcher", "select"),
                       task(9, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data"), edge(1, 2, "out_data0", "x"), edge(1, 3, "out_data1", "in"),
                       edge(3, 4, "out", "in_data"), edge(4, 5, "out_data0", "x"), edge(4, 6, "out_data1", "x"),
                       edge(5, 7, "y", "in_data0"), edge(6, 7, "y", "in_data1"), edge(2, 8, "y", "in_data0"),
                       edge(7, 8, "out_data", "in_data1"), edge(8, 9, "out_data", "x")]}
    r = run(graph, mods)
    by_label = {}
    for b in r["blocks"]:
        by_label.setdefault(b["label"], []).append(b)
    (outer,), (inner,) = by_label["if"], by_label["elif"]            # two blocks, two pairs: 1 > 2 and 1 > 2 again for the elif
    assert outer["parent"] is None and outer["tasks"] == [1, 8] and inner["tasks"] == [4, 7]
    else_of_outer = next(b for b in by_label["else"] if b["parent"] == outer["id"])
    assert else_of_outer["tasks"] == [3] and inner["parent"] == else_of_outer["id"]   # the elif sits in the else of the if
    assert {b["label"] for b in r["blocks"] if b["parent"] == inner["id"]} == {"then", "else"}
    assert r["hidden"] == [] and r["edges"] == []
    assert r["glyphs"] == {1: "demux", 8: "mux", 4: "demux", 7: "mux"}   # 1 to 2, and again 1 to 2 for the elif / else, mirrored


def test_the_last_path_of_a_switch_is_the_default():
    sw = object()
    mods = [object(), sw, object(), object(), object(), sw, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "commute"), task(2, "Op", "a"), task(3, "Op", "b"),
                       task(4, "Op", "c"), task(5, "Switcher", "select"), task(6, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data"), edge(1, 2, "out_data0", "x"), edge(1, 3, "out_data1", "x"),
                       edge(1, 4, "out_data2", "x"), edge(2, 5, "y", "in_data0"), edge(3, 5, "y", "in_data1"),
                       edge(4, 5, "y", "in_data2"), edge(5, 6, "out_data", "x")]}
    labels = [b["label"] for b in run(graph, mods)["blocks"]]
    assert labels == ["switch", "case 0", "case 1", "default"]


def test_an_if_in_a_for_in_a_while_are_nested_blocks():
    o, i, f, it = object(), object(), object(), NS(limit=3)
    # while: select 1, commute 2; for: select 3, iterator 4, commute 5; if: commute 6, then 7, else 8, select 9
    mods = [object(), o, o, i, it, i, f, object(), object(), f, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "select"), task(2, "Switcher", "commute"),
                       task(3, "Switcher", "select"), task(4, "Iterator", "iterate"), task(5, "Switcher", "commute"),
                       task(6, "Switcher", "commute"), task(7, "Op", "then_op"), task(8, "Op", "else_op"),
                       task(9, "Switcher", "select"), task(10, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "in_data1"), edge(1, 2, "out_data", "in_data"),
                       edge(2, 3, "out_data0", "in_data1"), edge(2, 10, "out_data1", "x"),
                       edge(3, 5, "out_data", "in_data"), edge(4, 5, "out", "in_ctrl"),
                       edge(5, 6, "out_data0", "in_data"), edge(5, 1, "out_data1", "in_data0"),
                       edge(6, 7, "out_data0", "x"), edge(6, 8, "out_data1", "x"), edge(7, 9, "y", "in_data0"),
                       edge(8, 9, "y", "in_data1"), edge(9, 3, "out_data", "in_data0")]}
    # the exit of the inner loop (5 -> 1) leads back to the select 3 through the outer loop, like the body does
    blocks = {b["kind"]: b for b in run(graph, mods)["blocks"] if b["kind"] != "path"}
    assert blocks["while"]["parent"] is None
    assert (blocks["for"]["label"], blocks["for"]["parent"]) == ("for ×3", blocks["while"]["id"])
    assert blocks["if"]["parent"] == blocks["for"]["id"]


def test_a_constant_used_only_inside_a_block_is_in_the_block_and_in_its_branch():
    sw = object()
    # 0 source, 1 commute, 2 constant (used by the then branch only), 3 then, 4 else, 5 select, 6 sink, 7 constant (outside use too)
    mods = [object(), sw, object(), object(), object(), sw, object(), object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Switcher", "commute"), task(2, "Array", "read"),
                       task(3, "Op", "then_op"), task(4, "Op", "else_op"), task(5, "Switcher", "select"),
                       task(6, "Sink", "sink"), task(7, "Array", "read")],
             "edges": [edge(0, 1, "out", "in_data"), edge(1, 3, "out_data0", "x"), edge(1, 4, "out_data1", "x"),
                       edge(2, 3, "data", "k"), edge(7, 4, "data", "k"), edge(7, 6, "data", "k"),
                       edge(3, 5, "y", "in_data0"), edge(4, 5, "y", "in_data1"), edge(5, 6, "out_data", "x")]}
    blocks = {b["label"]: b for b in run(graph, mods)["blocks"]}
    assert blocks["then"]["tasks"] == [2, 3]          # the constant sits in its branch
    assert 7 not in blocks["else"]["tasks"] and 7 not in blocks["if"]["tasks"]   # another user outside: stays outside


def test_the_condition_of_an_if_goes_to_its_demultiplexer():
    sw = object()
    # 0 source, 1 condition, 2 commute, 3 then, 4 else, 5 select, 6 sink
    mods = [object(), object(), sw, object(), object(), sw, object()]
    graph = {"tasks": [task(0, "Src", "generate"), task(1, "Cmp", "greater"), task(2, "Switcher", "commute"),
                       task(3, "Op", "then_op"), task(4, "Op", "else_op"), task(5, "Switcher", "select"),
                       task(6, "Sink", "sink")],
             "edges": [edge(0, 1, "out", "x"), edge(0, 2, "out", "in_data"), edge(1, 2, "out", "in_ctrl"),
                       edge(2, 3, "out_data0", "x"), edge(2, 4, "out_data1", "x"), edge(3, 5, "y", "in_data0"),
                       edge(4, 5, "y", "in_data1"), edge(5, 6, "out_data", "x")]}
    r = run(graph, mods)
    assert r["glyphs"] == {2: "demux", 5: "mux"} and r["edges"] == [] and r["hidden"] == []   # the condition link is the original one
