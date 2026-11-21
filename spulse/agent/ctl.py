"""``spulse ctl``: drive a debug session from a shell, one command at a time (what an AI agent with a shell, a script or a CI job uses).

    spulse ctl start SCRIPT [ARGS...]       start paused, print the tasks
    spulse ctl status | graph | sources | output | profile | inspect TASK [SOCKET]
    spulse ctl step [task|frame|N] | continue [--timeout S] | pause
    spulse ctl break add TASK [--before] [--socket S] [--if EXPR] | list | rm ID | clear
    spulse ctl eval EXPR | sessions | stop [--all]

Text by default, ``--json`` for scripts. A command finds the newest alive session (``--session FILE`` to choose).
"""
import argparse
import json
import sys

from . import format as fmt
from . import session as sess
from .ops import Agent
from .session import AgentError


def parser():
    p = argparse.ArgumentParser(prog="spulse ctl", description="Drive a SPUlse debug session from the shell.")
    p.add_argument("--session", metavar="FILE", help="session file to use (default: the newest alive session)")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    sub = p.add_subparsers(dest="op", metavar="command", required=True)

    s = sub.add_parser("start", help="start a script paused, in debug mode, and print its tasks")
    s.add_argument("script")
    s.add_argument("--no-probes", action="store_true", help="no probe on every socket (inspect then reads fewer sockets)")
    s.add_argument("--timeout", type=float, default=90.0, help="seconds to wait for the session (default 90)")
    s.add_argument("args", nargs=argparse.REMAINDER, help="arguments of the script")

    sub.add_parser("status", help="running / paused / stopped, the position, the breakpoint that stopped it")
    sub.add_parser("graph", help="the tasks, their links and the control flow blocks")
    sub.add_parser("sources", help="the sources the script declares (controls, quantities, taps): what a widget of a layout can be bound to")

    st = sub.add_parser("step", help="run one task (default), the rest of the frame, or N frames")
    st.add_argument("what", nargs="?", default="task", help="task, frame or a number of frames")
    st.add_argument("--timeout", type=float, default=10.0)

    c = sub.add_parser("continue", help="run until a breakpoint (waits), the end, or the timeout")
    c.add_argument("--timeout", type=float, default=30.0, help="seconds to wait (default 30); the sequence keeps running after it")
    sub.add_parser("pause", help="pause a running sequence")

    b = sub.add_parser("break", help="breakpoints on tasks")
    bs = b.add_subparsers(dest="action", metavar="action", required=True)
    a = bs.add_parser("add", help="add a breakpoint")
    a.add_argument("task", help="a task id (4, #4) or a name (mul, Binaryop<mul>.perform)")
    a.add_argument("--before", action="store_true", help="stop before the task runs (default: after)")
    a.add_argument("--socket", help="socket name or index the condition reads as x")
    a.add_argument("--if", dest="condition", metavar="EXPR", help="Python condition on the data, e.g. 'max(abs(x)) > 0.8'")
    bs.add_parser("list", help="list the breakpoints")
    r = bs.add_parser("rm", help="remove a breakpoint by id")
    r.add_argument("id", type=int)
    bs.add_parser("clear", help="remove all breakpoints")

    i = sub.add_parser("inspect", help="dtype, min, max, mean, NaN count and first values of the sockets of a task")
    i.add_argument("task")
    i.add_argument("socket", nargs="?")
    i.add_argument("-n", type=int, default=8, help="values shown per socket (max 64)")

    e = sub.add_parser("eval", help="run one line of Python on the sequence's loop (x, z, s, sock(task, socket), frame, np)")
    e.add_argument("expr")

    pr = sub.add_parser("profile", help="the tasks that take the most time")
    pr.add_argument("--top", type=int, default=5)

    o = sub.add_parser("output", help="the last lines printed by the script")
    o.add_argument("--lines", type=int, default=40)

    sub.add_parser("sessions", help="list the alive sessions")
    sp = sub.add_parser("stop", help="stop the newest session (SIGINT, then SIGKILL)")
    sp.add_argument("--all", action="store_true", help="stop every alive session")
    return p


def _start_data(agent, script):
    g = agent.graph()
    info = agent.session.info
    return {"url": agent.session.url, "pid": agent.session.pid, "script": str(script), "session_file": info.get("file"),
            "graph": g, "text": f"started {script}: paused, {agent.session.url} (pid {agent.session.pid})\n{fmt.graph(g)}"}


def execute(args):
    """Run the command in ``args`` (parsed). Returns ``(op, data)`` where ``fmt.text(op, data)`` is the text."""
    op = args.op
    if op == "start":
        agent = Agent.start(args.script, args.args, probes=not args.no_probes, timeout=args.timeout)
        return "start", _start_data(agent, args.script)
    if op == "sessions":
        found = sess.discover(args.session)
        return "sessions", [{"pid": i["pid"], "url": i["url"], "script": i.get("script"), "started": i.get("started"), "file": i.get("file")}
                            for i in found]
    if op == "stop":
        found = sess.discover(args.session)
        if not found:
            raise AgentError("no session to stop")
        done = [{"pid": i["pid"], "result": sess.stop(sess.Session(i))} for i in (found if args.all else found[:1])]
        return "stop", {"result": ", ".join(f"pid {d['pid']} {d['result']}" for d in done), "stopped": done,
                        "left": len(found) - len(done)}
    agent = Agent.connect(args.session)
    if op == "status":
        return "status", agent.status()
    if op == "graph":
        return "graph", agent.graph()
    if op == "sources":
        return "sources", agent.sources()
    if op == "step":
        what = args.what
        if what.isdigit():
            return "step", agent.step("frames", int(what), args.timeout)
        return "step", agent.step(what, 1, args.timeout)
    if op == "continue":
        return "continue", agent.continue_(args.timeout)
    if op == "pause":
        return "pause", agent.pause()
    if op == "break":
        if args.action == "add":
            rows = agent.add_breakpoint(args.task, "before" if args.before else "after", args.socket, args.condition)
        elif args.action == "rm":
            rows = agent.remove_breakpoint(args.id)
        elif args.action == "clear":
            rows = agent.clear_breakpoints()
        else:
            rows = agent.breakpoints()
        return "breakpoints", rows
    if op == "inspect":
        return "inspect", agent.inspect(args.task, args.socket, args.n)
    if op == "eval":
        return "eval", agent.eval_(args.expr)
    if op == "profile":
        return "profile", agent.profile(args.top)
    if op == "output":
        return "output", agent.output(args.lines)
    raise AgentError(f"unknown command {op!r}")


def _sessions_text(rows):
    if not rows:
        return "no alive session"
    return "\n".join(f"pid {r['pid']}  {r['url']}  {r.get('script') or '-'}" for r in rows)


def run(argv):
    """Entry point of ``spulse ctl``: returns the exit code (0 ok, 1 a problem told in one line, 2 usage)."""
    args = parser().parse_args(argv)
    try:
        op, data = execute(args)
    except AgentError as e:
        print(f"spulse ctl: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(data, default=str))
    else:
        print(_sessions_text(data) if op == "sessions" else fmt.text(op, data))
    return 0
