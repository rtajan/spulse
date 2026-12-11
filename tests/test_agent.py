"""The agent core (spulse/agent): operations on a fake session server, the session lifecycle, and one real session."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from spulse.agent import Agent, AgentError, connect, discover, format as fmt, session as sess

from agent_support import _hit_after_mul, _info_file, _spawn, agent, agent_dir, fake  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------------------------------- names and tasks

def test_tap_tasks_are_marked_and_never_matched_by_name(agent):
    assert [t["tap"] for t in agent.tasks()] == [False, False, True, False, False]
    assert agent.resolve_task("mul") == 3
    assert agent.resolve_task("Binaryop<add>.perform") == 1
    with pytest.raises(AgentError, match="no task named 'observe'"):
        agent.resolve_task("observe")


@pytest.mark.parametrize("ref", [3, "3", "#3"])
def test_a_task_can_be_given_by_id(agent, ref):
    assert agent.resolve_task(ref) == 3


def test_a_name_that_matches_several_tasks_is_refused_with_the_ids(agent):
    with pytest.raises(AgentError, match=r"#1 .*#3"):
        agent.resolve_task("Binaryop")
    with pytest.raises(AgentError, match="no task 9"):
        agent.resolve_task(9)


def test_a_socket_is_found_by_name_or_index_and_status_sockets_are_not_listed(agent):
    assert agent.resolve_socket(3, "out")["index"] == 2
    assert agent.resolve_socket(3, 2)["name"] == "out"
    with pytest.raises(AgentError, match="has no socket 'status'"):
        agent.resolve_socket(3, "status")


def test_the_graph_leaves_out_the_taps_and_keeps_the_blocks(agent):
    g = agent.graph()
    assert [t["id"] for t in g["tasks"]] == [0, 1, 3, 4]
    assert all(2 not in (e["source"], e["target"]) for e in g["edges"])
    assert g["blocks"] == [{"id": 0, "kind": "for", "label": "for x3", "parent": None, "tasks": [1, 3]}]
    text = fmt.graph(g)
    assert "#3 Binaryop<mul>.perform" in text and "for 'for x3': tasks #1, #3" in text and "Tap" not in text


# ---------------------------------------------------------------------------------------------------- status and driving

def test_status_names_the_tasks(agent, fake):
    fake.last = 1
    st = agent.status()
    assert st["state"] == "paused" and st["last"] == {"id": 1, "label": "Binaryop<add>.perform"}
    assert fmt.status(st) == "paused: frame 0, last Binaryop<add>.perform (#1), next Source_random.generate (#0)"


def test_continue_waits_for_the_breakpoint(agent, fake):
    fake.on_play = _hit_after_mul
    r = agent.continue_(2)
    assert (r["how"], r["reason"], r["state"]) == ("paused", "breakpoint", "paused")
    assert r["hit"]["task"]["label"] == "Binaryop<mul>.perform"
    assert fake.controls == [("sequence", 1)]
    assert "stopped by breakpoint [1] after Binaryop<mul>.perform (#3) if max(abs(x)) == 0" in fmt.status(r)


def test_continue_from_the_middle_of_a_frame_warns_that_earlier_tasks_already_ran(agent, fake):
    """An agent set 30 breakpoints on a paused-mid-frame sequence and took the first hit for the first bad task."""
    fake.last, fake.next = 1, 3
    fake.debug_state = lambda orig=fake.debug_state: dict(orig(), mid_frame=True)
    fake.on_play = _hit_after_mul
    r = agent.continue_(2)
    assert r["resumed_mid_frame"] == {"id": 1, "label": "Binaryop<add>.perform"}
    text = fmt.status(r)
    assert "resumed in the middle of a frame, after Binaryop<add>.perform (#1)" in text and "FIRST task that goes wrong" in text


def test_continue_from_a_frame_start_has_no_warning(agent, fake):
    fake.on_play = _hit_after_mul
    r = agent.continue_(2)
    assert "resumed_mid_frame" not in r and "middle of a frame" not in fmt.status(r)


def test_continue_that_finds_nothing_says_it_is_still_running(agent, fake):
    fake.on_play = None
    r = agent.continue_(0.2)
    assert (r["how"], r["state"]) == ("timeout", "running")
    assert "still running after the timeout" in fmt.status(r)


def test_continue_when_the_process_is_gone_reports_the_end(agent, fake):
    def die(f):
        agent.session.info["pid"] = 2 ** 22 + 12345   # no such process
    fake.on_play = die
    r = agent.continue_(2)
    assert r["state"] == "ended" and r["how"] == "ended"
    assert fmt.status(r).startswith("ended: the process exited")


def test_step_moves_one_task_and_needs_a_pause(agent, fake):
    def one(f):
        f.last, f.next, f.steps = 0, 1, f.steps + 1
    fake.on_step = one
    r = agent.step("task")
    assert (r["how"], r["reason"], r["last"]["id"], r["next"]["id"]) == ("paused", "step", 0, 1)
    assert fake.controls == [("debug_step", 1)]
    fake.run = 1
    with pytest.raises(AgentError, match="must be paused"):
        agent.step("task")
    with pytest.raises(AgentError, match="use task, frame or frames"):
        agent.step("nope")


def test_stepping_frames_sets_the_count_first(agent, fake):
    fake.on_step = lambda f: setattr(f, "frame", f.frame + 5)
    agent.step("frames", count=5)
    assert fake.controls == [("debug_count", 5), ("debug_step", 3)]


def test_a_stopped_sequence_cannot_continue(agent, fake):
    fake.run = 0
    with pytest.raises(AgentError, match="is stopped"):
        agent.continue_(1)


# ---------------------------------------------------------------------------------------------------- breakpoints

def test_a_breakpoint_by_names_posts_the_task_id_and_the_socket_index(agent, fake):
    rows = agent.add_breakpoint("mul", "after", "out", "max(abs(x)) > 0.8")
    assert fake.posted[-1] == [{"task": 3, "when": "after", "socket": 2, "condition": "max(abs(x)) > 0.8", "enabled": True}]
    assert rows[0]["task"]["label"] == "Binaryop<mul>.perform"
    assert fmt.breakpoints(rows) == "[1] after Binaryop<mul>.perform (#3) socket 2 if max(abs(x)) > 0.8, hit 0x"


def test_breakpoints_are_added_and_removed_by_reposting_the_list(agent, fake):
    agent.add_breakpoint("add", "before")
    agent.add_breakpoint("mul")
    assert [b["task"]["id"] for b in agent.breakpoints()] == [1, 3]
    agent.remove_breakpoint(1)
    assert [b["task"]["id"] for b in agent.breakpoints()] == [3]
    with pytest.raises(AgentError, match="no breakpoint 7: 1"):
        agent.remove_breakpoint(7)
    assert agent.clear_breakpoints() == [] and fmt.breakpoints([]) == "no breakpoints"


def test_a_refused_condition_gives_the_reason_of_the_server(agent):
    with pytest.raises(AgentError, match="syntax error"):
        agent.add_breakpoint("mul", condition="bad(")
    with pytest.raises(AgentError, match="before or after"):
        agent.add_breakpoint("mul", "during")


# ---------------------------------------------------------------------------------------------------- data

def test_inspect_reads_stats_and_values_of_each_socket_but_status(agent, fake):
    r = agent.inspect("mul", n=2)
    assert [s["name"] for s in r["sockets"]] == ["in0", "in1", "out"]
    assert r["sockets"][2]["head"] == ["2", "0"] and r["sockets"][2]["mean"] == "1.0"
    assert any("sock(3, 'out')" in e and "[:2]" in e for e in fake.exprs)
    text = fmt.inspect(r)
    assert "[2] out (out) int32[8]  min 0 max 2 mean 1.0" in text and "first values: [2, 0, ...]" in text


def test_inspect_falls_back_on_the_workspace_when_a_socket_cannot_be_read(agent, fake):
    fake.post = lambda path, body, orig=fake.post: {"result": None, "type": None, "error": "loop busy"} if path == "/api/eval" else orig(path, body)
    s = agent.inspect("mul", "out")["sockets"][0]
    assert s["head"] == [0, 2] and "loop busy" in s["note"]


def test_eval_result_is_bounded(agent, fake):
    fake.eval_result = {"result": "x" * 5000, "type": "str", "error": None}
    r = agent.eval_("anything")
    assert len(r["result"]) == 2003 and r["result"].endswith("...")


def test_profile_ranks_by_share_and_reports_the_cost_of_observation(agent, fake):
    r = agent.profile(top=2)
    assert [row["task"]["label"] for row in r["rows"]] == ["Binaryop<mul>.perform", "Source_random.generate"]
    assert r["n_tasks"] == 2 and r["observation_share"] == 0.5
    text = fmt.profile(r)
    assert "40.0%" in text and "4.00 us/call" in text and "observation (taps and probes): 50.0%" in text


def test_profile_of_a_paused_sequence_uses_the_whole_run_not_the_empty_window(agent, fake):
    """After a pause the last-second window is empty: shares read 0.0 and calls/s 0.0, which hid the slow task."""
    for t in fake.stats["tasks"]:
        t["share"], t["calls_per_sec"] = 0.0, 0.0
    r = agent.profile(top=2)
    assert r["basis"] == "run"
    assert [row["task"]["label"] for row in r["rows"]] == ["Binaryop<mul>.perform", "Source_random.generate"]
    assert round(r["rows"][0]["share"], 3) == round(4e-5 / 6e-5, 3) and round(r["observation_share"], 3) == round(1e-5 / 6e-5, 3)
    text = fmt.profile(r)
    assert "whole run" in text and "66.7%" in text and "10 calls" in text and "calls/s" not in text
    assert "observation (taps and probes): 16.7%" in text


def test_profile_of_a_running_sequence_keeps_the_window(agent, fake):
    r = agent.profile()
    assert r["basis"] == "window" and "last second, sequence running" in fmt.profile(r) and "calls/s" in fmt.profile(r)


def test_profile_with_no_duration_at_all_asks_to_run_frames(agent, fake):
    for t in fake.stats["tasks"]:
        t["share"], t["total_duration"] = 0.0, 0.0
    with pytest.raises(AgentError, match="no statistics yet"):
        agent.profile()


def test_profile_before_any_call_asks_to_run_frames(agent, fake):
    for t in fake.stats["tasks"]:
        t["n_calls"] = 0
    with pytest.raises(AgentError, match="no statistics yet"):
        agent.profile()


def test_a_sequence_not_in_debug_mode_is_explained(agent, fake):
    fake.debug = False
    with pytest.raises(AgentError, match="not in debug mode"):
        agent.status()


# ---------------------------------------------------------------------------------------------------- sessions

def test_discover_keeps_alive_sessions_of_a_known_protocol_newest_first(agent_dir):
    _info_file(agent_dir, "a.json", os.getpid(), started=1.0)
    _info_file(agent_dir, "b.json", os.getpid(), started=5.0)
    _info_file(agent_dir, "dead.json", 2 ** 22 + 12345, started=9.0)
    _info_file(agent_dir, "future.json", os.getpid(), protocol=2, started=9.5)
    (agent_dir / "broken.json").write_text("{not json")
    assert [Path(i["file"]).name for i in discover(cwd=agent_dir)] == ["b.json", "a.json"]


def test_a_session_started_from_a_terminal_is_found_in_the_working_folder(agent_dir, tmp_path):
    _info_file(tmp_path / "proj" / ".spulse", "session.json", os.getpid())
    assert len(discover(cwd=tmp_path / "proj")) == 1
    assert discover(cwd=tmp_path) == []


def test_connect_without_a_session_says_what_to_do(agent_dir, tmp_path):
    with pytest.raises(AgentError, match="spulse ctl start"):
        connect(cwd=tmp_path)


def test_connect_refuses_another_protocol_from_the_server(fake, agent_dir):
    f = _info_file(agent_dir, "s.json", os.getpid(), url=fake.url)
    fake.protocol = 2
    with pytest.raises(AgentError, match="protocol 2"):
        connect(str(f))
    fake.protocol = 1
    assert connect(str(f)).url == fake.url


def test_a_dead_server_is_explained_not_a_traceback():
    s = sess.Session({"url": "http://127.0.0.1:1", "pid": os.getpid()}, timeout=1)
    with pytest.raises(AgentError, match="does not answer"):
        s.get("/api/info")


def test_tail_reads_the_end_of_a_big_file_and_cuts_long_lines(tmp_path):
    p = tmp_path / "log"
    p.write_text("\n".join(f"line {i}" for i in range(10000)) + "\n" + "y" * 900)
    assert sess.tail(p, 3) == ["line 9998", "line 9999", "y" * 500 + "..."]
    assert sess.tail(tmp_path / "missing") == []


def test_stop_ends_the_whole_process_group_on_sigint(tmp_path):
    p = _spawn("import time; time.sleep(60)")
    time.sleep(0.3)
    s = sess.Session({"url": "", "pid": p.pid, "file": str(_info_file(tmp_path, "x.json", p.pid))})
    assert sess.stop(s) == "stopped"
    assert not sess._pid_alive(p.pid) and not (tmp_path / "x.json").exists()
    assert sess.stop(s) == "gone"


def test_stop_kills_a_process_that_ignores_sigint():
    p = _spawn("import signal, time; signal.signal(signal.SIGINT, signal.SIG_IGN); print('ready', flush=True); time.sleep(60)")
    time.sleep(0.5)
    t0 = time.time()
    assert sess.stop(sess.Session({"url": "", "pid": p.pid, "file": None}), grace=0.3) == "killed"
    assert not sess._pid_alive(p.pid) and time.time() - t0 < 3


def test_stop_does_not_signal_the_group_of_a_process_it_did_not_start():
    """A session started from a terminal shares the user's group: only its own process is signalled."""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])   # same group as this test
    sess._children[p.pid] = p   # reaped when it ends, as a child of the agent would be
    try:
        assert os.getpgid(p.pid) != p.pid
        assert sess.stop(sess.Session({"url": "", "pid": p.pid, "file": None}), grace=2) == "stopped"
        p.wait(timeout=2)
    finally:
        p.kill()


def test_launch_of_a_missing_script_is_explained(tmp_path):
    with pytest.raises(AgentError, match="no such script"):
        sess.launch(tmp_path / "nope.py")


def test_launch_without_streampu_says_how_to_get_it(tmp_path, monkeypatch):
    """No StreamPU in the environment (as on a CI runner): one line, before anything is started."""
    script = tmp_path / "s.py"
    script.write_text("pass\n")
    monkeypatch.setitem(sys.modules, "streampu", None)    # import streampu -> ImportError
    with pytest.raises(AgentError, match="StreamPU is not installed.*installation.md"):
        sess.launch(script)


def test_launch_of_a_script_that_dies_says_what_it_printed(tmp_path):
    """``python=`` skips the StreamPU preflight: this is about the child ending before its session, not about StreamPU."""
    bad = tmp_path / "bad.py"
    bad.write_text("raise SystemExit('boom')\n")
    with pytest.raises(AgentError, match="ended before its session was ready"):
        sess.launch(bad, python=sys.executable, timeout=30)


# ---------------------------------------------------------------------------------------------------- spulse ctl

@pytest.fixture
def ctl(fake, tmp_path, capsys):
    """``ctl(*args)`` runs ``spulse ctl --session FILE args`` and returns ``(exit code, stdout, stderr)``."""
    from spulse import cli
    f = _info_file(tmp_path / "given", "ctl.json", os.getpid(), url=fake.url)   # outside the discovery folder

    def call(*args, session=True):
        argv = ["ctl", *(["--session", str(f)] if session else []), *args]
        code = cli.main(argv)
        out = capsys.readouterr()
        return code, out.out, out.err
    return call


def test_ctl_status_prints_the_position(ctl, fake):
    fake.last = 1
    code, out, err = ctl("status")
    assert code == 0 and err == ""
    assert out.strip() == "paused: frame 0, last Binaryop<add>.perform (#1), next Source_random.generate (#0)"


def test_ctl_json_output_is_one_json_document(fake, agent_dir, capsys):
    from spulse import cli
    f = _info_file(agent_dir, "j.json", os.getpid(), url=fake.url)
    assert cli.main(["ctl", "--json", "--session", str(f), "status"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["state"] == "paused" and data["next"]["label"] == "Source_random.generate"


def test_ctl_a_problem_is_one_line_on_stderr_and_exit_code_1(ctl, fake, capsys):
    code, out, err = ctl("break", "add", "nope")
    assert (code, out) == (1, "") and err.startswith("spulse ctl: no task named 'nope'") and err.count("\n") == 1
    code, _, err = ctl("status", session=False)
    assert code == 1 and "no SPUlse session found" in err


def test_ctl_breakpoints_add_list_remove_clear(ctl, fake):
    code, out, _ = ctl("break", "add", "mul", "--before", "--socket", "out", "--if", "max(abs(x)) > 0.8")
    assert code == 0 and out.strip() == "[1] before Binaryop<mul>.perform (#3) socket 2 if max(abs(x)) > 0.8, hit 0x"
    assert fake.posted[-1] == [{"task": 3, "when": "before", "socket": 2, "condition": "max(abs(x)) > 0.8", "enabled": True}]
    assert ctl("break", "list")[1].startswith("[1] before")
    assert ctl("break", "rm", "1")[1].strip() == "no breakpoints"
    ctl("break", "add", "add")
    assert ctl("break", "clear")[1].strip() == "no breakpoints" and fake.bps == []


def test_ctl_step_takes_a_kind_or_a_number_of_frames(ctl, fake):
    fake.on_step = lambda f: setattr(f, "frame", f.frame + 1)
    assert ctl("step", "frame")[0] == 0
    assert ctl("step", "3")[0] == 0
    assert fake.controls == [("debug_step", 2), ("debug_count", 3), ("debug_step", 3)]
    code, _, err = ctl("step", "sideways")
    assert code == 1 and "use task, frame or frames" in err


def test_ctl_continue_waits_and_names_the_breakpoint(ctl, fake):
    fake.on_play = _hit_after_mul
    code, out, _ = ctl("continue", "--timeout", "2")
    assert code == 0 and "stopped by breakpoint [1] after Binaryop<mul>.perform (#3)" in out


def test_ctl_inspect_profile_eval_output(ctl, fake):
    assert "[2] out (out) int32[8]" in ctl("inspect", "mul", "-n", "2")[1]
    assert "40.0%" in ctl("profile", "--top", "1")[1]
    assert ctl("eval", "sock(3, 'out')")[1].strip() == "array([0, 0], dtype=int32)  (ndarray)"
    assert "no log" in ctl("output")[1]


def test_ctl_sessions_lists_the_alive_ones_and_stop_ends_the_newest(ctl, agent_dir):
    p = _spawn("import time; time.sleep(60)")
    f = _info_file(agent_dir, "victim.json", p.pid, started=time.time() + 100)
    code, out, _ = ctl("sessions", session=False)
    assert code == 0 and f"pid {p.pid}" in out
    code, out, _ = ctl("stop", session=False)
    assert code == 0 and out.strip().startswith(f"session pid {p.pid} stopped")
    assert not sess._pid_alive(p.pid) and not f.exists()
    assert ctl("sessions", session=False)[1].strip() == "no alive session"


def test_spulse_help_lists_ctl(capsys):
    from spulse import cli
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "ctl" in capsys.readouterr().out


# ---------------------------------------------------------------------------------------------------- a real session

try:
    import streampu  # noqa: F401
    HAS_STREAMPU = True
except ImportError:
    HAS_STREAMPU = False
needs_streampu = pytest.mark.skipif(not HAS_STREAMPU, reason="StreamPU is not installed")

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


@needs_streampu
def test_a_real_session_finds_the_planted_bug_and_leaves_no_process(tmp_path):
    script = tmp_path / "chain_bug.py"
    script.write_text(BUGGY)
    a = Agent.start(script, timeout=90)
    pid = a.session.pid
    try:
        assert a.status()["state"] == "paused"
        names = [t["label"] for t in a.graph()["tasks"]]
        assert names == ["Source_random.generate", "Binaryop<add>.perform", "Binaryop<sub>.perform", "Binaryop<mul>.perform", "Sink_NO.send"]
        a.add_breakpoint("mul", "after", "out", "max(abs(x)) == 0")
        r = a.continue_(20)
        assert (r["how"], r["reason"]) == ("paused", "breakpoint") and r["hit"]["task"]["label"] == "Binaryop<mul>.perform"
        sub = a.inspect("sub")["sockets"]
        assert [s["name"] for s in sub] == ["in0", "in1", "out"]
        assert sub[0]["head"] == sub[1]["head"] and set(sub[2]["head"]) == {"0"}
        step = a.step("task")
        assert step["last"]["label"] == "Sink_NO.send"
        a.clear_breakpoints()
        assert a.continue_(1)["how"] == "timeout"   # runs on: the timeout leaves it running
        time.sleep(1.5)                              # the statistics are sampled every second
        a.pause()
        assert a.profile(3)["rows"]
        assert any("script says hello" in l for l in a.output()["lines"])
    finally:
        assert a.stop()["result"] in ("stopped", "killed")
    assert not sess._pid_alive(pid)
    assert not list(Path(os.environ["SPULSE_AGENT_DIR"]).glob("*.json"))


@needs_streampu
def test_ctl_commands_in_separate_processes_share_one_session(tmp_path):
    """What a shell agent does: each command is a new process, the session lives on between them."""
    script = tmp_path / "chain_bug.py"
    script.write_text(BUGGY)

    def ctl(*args, timeout=120):
        r = subprocess.run([sys.executable, "-m", "spulse", "ctl", *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    code, out, err = ctl("start", str(script))
    try:
        assert code == 0, err
        assert "paused" in out and "#4 Binaryop<mul>.perform" in out
        assert ctl("break", "add", "mul", "--if", "max(abs(x)) == 0")[0] == 0
        code, out, _ = ctl("continue", "--timeout", "20")
        assert "stopped by breakpoint [1]" in out
        assert "first values: [0, 0, 0, 0, 0, 0, 0, 0]" in ctl("inspect", "sub", "out")[1]
        assert "script says hello" in ctl("output")[1]
    finally:
        stopped = ctl("stop", "--all")
    assert "stopped" in stopped[1] or "killed" in stopped[1]
    assert "no alive session" in ctl("sessions")[1]


def test_sources_lists_what_a_widget_can_be_bound_to_and_sets_the_automatic_ones_apart(agent, fake):
    fake.sources = [{"id": "control:gain", "type": "control", "label": "Gain", "unit": "dB", "min": 0, "max": 60},
                    {"id": "tap:Source.out", "type": "vector", "dtype": "int32", "elmts": 8, "auto": True},
                    {"id": "control:debug_step", "type": "control"}, {"id": "debug:socket_iq", "type": "complex_vector"}]
    d = agent.sources()
    assert [r["id"] for r in d["sources"]] == ["control:gain", "tap:Source.out"]
    assert set(d["automatic"]) == {"graph", "state:debug", "control:debug_step", "debug:socket_iq"}
    text = fmt.sources(d)
    assert "control:gain  control, 0..60 dB" in text and "tap:Source.out  vector, int32 x8, auto tap" in text
    fake.sources = []
    assert "no source declared" in fmt.sources(agent.sources())


@needs_streampu
def test_a_real_pipeline_is_shown_by_stages_and_refuses_the_step_with_the_reason():
    a = Agent.start(Path(__file__).resolve().parent.parent / "examples" / "basics" / "10_pipeline.py", timeout=90)
    pid = a.session.pid
    try:
        if not a.is_pipeline():
            pytest.skip("this streampu has no Pipeline.exec(stop_condition)")
        st = a.status()
        assert st["state"] == "paused" and [s["threads"] for s in st["pipeline"]] == [1, 2, 1]
        g = a.graph()
        stages = [b for b in g["blocks"] if b["kind"] == "stage"]
        assert [b["label"] for b in stages] == ["Stage 0 · 1 thread", "Stage 1 · 2 threads", "Stage 2 · 1 thread"]
        assert sum(1 for t in g["tasks"] if t.get("adaptor")) == 4      # push and pull of the two adaptors
        for refused in (lambda: a.step("task"), lambda: a.add_breakpoint("increment"), lambda: a.inspect("perform")):
            with pytest.raises(AgentError, match="not available for a pipeline"):
                refused()
        assert a.continue_(1)["how"] == "timeout"   # it runs
        time.sleep(1.5)
        prof = a.profile(20)
        assert prof["per_stage"] and {r["stage"] for r in prof["rows"]} == {0, 1, 2}
        assert a.pause()["state"] == "paused"
    finally:
        assert a.stop()["result"] in ("stopped", "killed")
    assert not sess._pid_alive(pid)
