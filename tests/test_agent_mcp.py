"""spulse mcp: the MCP server on the same operations. Needs the optional extra (the `mcp` SDK, Python 3.10 or later)."""
import asyncio
import json
import os
import subprocess
import sys
import time

import pytest

from agent_support import _hit_after_mul, agent, agent_dir, fake  # noqa: F401  (fixtures)
from spulse.agent import session as sess

mcp = pytest.importorskip("mcp", reason="the extra spulse[mcp] is not installed")

from mcp import Client, StdioServerParameters  # noqa: E402

from spulse.agent import mcp_server  # noqa: E402

TOOLS = ["start", "status", "graph", "sources", "widgets", "check_layout", "continue", "pause", "step", "breakpoints", "inspect", "eval", "profile", "output", "stop"]


def call(server, name, **arguments):
    """Call one tool through an in-memory MCP client; returns ``(is_error, text)``."""
    async def go():
        async with Client(server) as client:
            r = await client.call_tool(name, arguments)
            return r.is_error, "".join(c.text for c in r.content if hasattr(c, "text"))
    return asyncio.run(go())


@pytest.fixture
def server(agent):
    srv, state = mcp_server.build()
    state.agent = agent
    return srv


def test_the_server_offers_one_tool_per_operation_with_the_hints_that_let_a_client_allow_reads():
    srv, _ = mcp_server.build()

    async def go():
        async with Client(srv) as client:
            return (await client.list_tools()).tools, client.instructions
    tools, instructions = asyncio.run(go())
    by = {t.name: t for t in tools}
    assert sorted(by) == sorted(TOOLS)
    assert all(by[n].annotations.read_only_hint for n in ("status", "graph", "sources", "widgets", "check_layout", "inspect", "profile", "output"))
    assert not any(by[n].annotations.read_only_hint for n in ("start", "continue", "step", "breakpoints", "stop", "eval"))
    assert by["eval"].annotations.destructive_hint
    assert all(t.description for t in tools), "an agent chooses a tool from its description"
    assert "ALWAYS call stop" in instructions


def test_the_conditions_quoted_to_the_agent_are_accepted_by_the_breakpoints():
    """An agent copies the examples of the instructions: they must compile, and the forms that are refused must not be suggested."""
    from spulse.breakpoints import compile_condition
    for example in mcp_server.CONDITION_EXAMPLES:
        assert f"`{example}`" in mcp_server.INSTRUCTIONS
        compile_condition(example)
    for refused in ("np.isnan(x).any()", "x.max() > 1"):
        with pytest.raises(Exception):
            compile_condition(refused)
        assert f"`{refused}`" not in mcp_server.INSTRUCTIONS


def test_status_and_graph_are_the_text_of_ctl(server, fake):
    fake.last = 1
    assert call(server, "status") == (False, "paused: frame 0, last Binaryop<add>.perform (#1), next Source_random.generate (#0)")
    err, text = call(server, "graph")
    assert not err and "#3 Binaryop<mul>.perform" in text and "Tap" not in text


def test_continue_waits_for_the_breakpoint(server, fake):
    fake.on_play = _hit_after_mul
    err, text = call(server, "continue", timeout=2)
    assert not err and "stopped by breakpoint [1] after Binaryop<mul>.perform (#3)" in text


def test_continue_waits_at_most_the_cap(server, fake):
    fake.on_play = None
    t0 = time.time()
    err, text = call(server, "continue", timeout=0.2)
    assert not err and "still running after the timeout" in text and time.time() - t0 < 5


def test_breakpoints_tool_adds_lists_removes_and_clears(server, fake):
    err, text = call(server, "breakpoints", action="add", task="mul", socket="out", condition="max(abs(x)) > 0.8")
    assert not err and text == "[1] after Binaryop<mul>.perform (#3) socket 2 if max(abs(x)) > 0.8, hit 0x"
    assert call(server, "breakpoints")[1].startswith("[1] after")
    assert call(server, "breakpoints", action="remove", id=1)[1] == "no breakpoints"
    call(server, "breakpoints", action="add", task="add")
    assert call(server, "breakpoints", action="clear")[1] == "no breakpoints"


def test_a_problem_is_a_tool_error_with_one_line_not_a_crash(server):
    err, text = call(server, "breakpoints", action="add", task="nope")
    assert err and "no task named 'nope'" in text
    err, text = call(server, "breakpoints", action="add")
    assert err and "needs a task" in text
    err, text = call(server, "breakpoints", action="remove")
    assert err and "needs an id" in text
    err, text = call(server, "breakpoints", action="juggle")
    assert err and "list, add, remove or clear" in text


def test_inspect_eval_profile_output(server):
    assert "[2] out (out) int32[8]" in call(server, "inspect", task="mul", n=2)[1]
    assert call(server, "eval", expr="sock(3, 'out')")[1] == "array([0, 0], dtype=int32)  (ndarray)"
    assert "40.0%" in call(server, "profile", top=1)[1]
    assert "no log" in call(server, "output")[1]


def test_without_a_session_the_error_says_how_to_start_one(agent_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    srv, _ = mcp_server.build()
    err, text = call(srv, "status")
    assert err and "start" in text


def test_stop_ends_a_session_and_forgets_it(agent_dir):
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    sess._children[p.pid] = p
    info = {"url": "http://127.0.0.1:1", "pid": p.pid, "protocol": 1, "file": None}
    srv, state = mcp_server.build()
    from spulse.agent import Agent
    state.agent = Agent(sess.Session(info))
    state.owned[p.pid] = state.agent.session
    err, text = call(srv, "stop")
    assert not err and text == "session stopped"
    assert not sess._pid_alive(p.pid) and state.agent is None and state.owned == {}


def test_the_server_stops_the_sessions_it_started_when_the_time_is_up(agent_dir):
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    sess._children[p.pid] = p
    state = mcp_server.State()
    from spulse.agent import Agent
    agent = Agent(sess.Session({"url": "http://127.0.0.1:1", "pid": p.pid, "protocol": 1, "file": None}))
    state.started(agent, 0.3)
    deadline = time.time() + 5
    while sess._pid_alive(p.pid) and time.time() < deadline:
        time.sleep(0.05)
    assert not sess._pid_alive(p.pid) and state.owned == {}


def test_main_explains_a_missing_sdk(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "mcp", None)   # import mcp -> ImportError
    assert mcp_server.main([]) == 2
    assert 'pip install "spulse[mcp]"' in capsys.readouterr().err


# ---------------------------------------------------------------------------------------------------- stdio, with a real session

try:
    import streampu  # noqa: F401
    HAS_STREAMPU = True
except ImportError:
    HAS_STREAMPU = False

BUGGY = """import streampu as spu
N = 8
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
a = spu.add(x, x)
b = spu.sub(a, a)   # the bug: always 0
c = spu.mul(a, b)
spu.sink_no(N, spu.int32).send(c, auto_exec=False)
print("script says hello", flush=True)
"""


def _spulse_pids():
    out = subprocess.run(["pgrep", "-f", "spulse run --auto"], capture_output=True, text=True).stdout.split()
    return {int(p) for p in out}


@pytest.mark.skipif(not HAS_STREAMPU, reason="StreamPU is not installed")
def test_over_stdio_an_agent_finds_the_bug_and_closing_the_client_leaves_no_process(tmp_path):
    script = tmp_path / "chain_bug.py"
    script.write_text(BUGGY)
    before = _spulse_pids()
    params = StdioServerParameters(command=sys.executable, args=["-m", "spulse", "mcp"], env=dict(os.environ))

    async def go():
        async with Client(params) as client:
            async def tool(name, **a):
                r = await client.call_tool(name, a)
                assert not r.is_error, r.content
                return "".join(c.text for c in r.content)
            started = await tool("start", script=str(script))
            assert "paused" in started and "#4 Binaryop<mul>.perform" in started
            await tool("breakpoints", action="add", task="mul", condition="max(abs(x)) == 0")
            assert "stopped by breakpoint [1]" in await tool("continue", timeout=20)
            assert "first values: [0, 0, 0, 0, 0, 0, 0, 0]" in await tool("inspect", task="sub", socket="out")
            assert "script says hello" in await tool("output")
            # no `stop`: the server must clean up when the client goes away
    asyncio.run(go())
    deadline = time.time() + 10
    while _spulse_pids() - before and time.time() < deadline:
        time.sleep(0.2)
    assert not _spulse_pids() - before, "the server left the session it started running"


SOURCES = [{"id": "control:gain", "type": "control", "label": "Gain", "unit": "dB", "min": 0, "max": 60, "step": 1},
           {"id": "scalar:snr", "type": "scalar", "label": "SNR", "unit": "dB", "min": -10, "max": 40},
           {"id": "tap:tone", "type": "complex_vector", "dtype": "complex64", "elmts": 1024, "fps": 20},
           {"id": "control:sequence", "type": "control"}, {"id": "debug:socket", "type": "vector"}]


def test_sources_widgets_and_check_layout_let_an_agent_compose_a_page(server, fake, tmp_path):
    fake.sources = SOURCES
    err, text = call(server, "sources")
    assert not err and "control:gain  control, 0..60 step 1 dB" in text and "tap:tone  complex_vector, complex64 x1024" in text
    assert "automatic" in text and "control:sequence" in text.split("automatic")[1]
    err, text = call(server, "widgets")
    assert not err and "periodogram" in text
    err, text = call(server, "widgets", type="kpi")
    assert not err and "source: scalar" in text and "digits: integer [0..6] = 1" in text
    err, text = call(server, "widgets", type="nope")
    assert err and "no widget 'nope'" in text
    page = tmp_path / "p.layout.json"
    page.write_text(json.dumps({"version": 1, "widgets": [
        {"id": "k", "type": "kpi", "x": 0, "y": 0, "w": 3, "h": 2, "props": {"digits": 9}},
        {"id": "s", "type": "slider", "source": "control:volume", "x": 3, "y": 0, "w": 3, "h": 2}]}))
    err, text = call(server, "check_layout", path=str(page))
    assert not err and 'k: property "digits" must be <= 6' in text and 'k: source "scalar:fps"' not in text
    assert "k: several sources fit" not in text and 'k: no source of type scalar' not in text    # one scalar: the only candidate
    assert 's: unknown source "control:volume"' in text and "sources checked by their names only" not in text


def test_check_layout_without_a_session_says_the_sources_were_only_checked_by_name(agent_dir, tmp_path):
    srv, _ = mcp_server.build()
    page = tmp_path / "p.layout.json"
    page.write_text(json.dumps({"version": 1, "widgets": [{"id": "s", "type": "slider", "source": "scalar:x", "x": 0, "y": 0, "w": 3, "h": 2}]}))
    err, text = call(srv, "check_layout", path=str(page))
    assert not err and 's: source "scalar:x" is scalar, "source" accepts control' in text and "checked by their names only" in text
