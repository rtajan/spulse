"""``spulse mcp``: the agent operations as an MCP server (stdio), for Claude Code, Cursor, Copilot, Claude Desktop...

Needs the optional extra ``spulse[mcp]`` (the official ``mcp`` SDK, Python 3.10 or later). A thin front on ``ops.py``: each tool
calls one operation and returns the text of ``format.py``, the same as ``spulse ctl``. The server owns the sessions it starts:
it stops them when it exits (or after ``max_time``), so an agent that forgets to stop one leaves no process behind. The script's
output never goes to this process's stdout (it carries the protocol): it goes to a log, read with the ``output`` tool.
"""
import atexit
import signal
import sys
import threading

from . import format as fmt
from . import ops
from . import session as sess
from .ops import Agent
from .session import AgentError

WAIT_DEFAULT = 20.0
WAIT_MAX = 30.0       # below the tool timeout of the clients
MAX_TIME_DEFAULT = 1800.0
CONDITION_EXAMPLES = ("max(abs(x)) > 0.8", "any(isnan(x))", "all(x == 0)")   # quoted in INSTRUCTIONS: a test compiles them

INSTRUCTIONS = """Debug a StreamPU sequence (a Python script that builds it) step by step, as a debugger would.

Loop: start(script) -> graph -> breakpoints(add, ...) -> continue -> status / inspect / eval -> step -> ... -> stop.
- start runs the script paused; tasks are named (`mul`, `Binaryop<mul>.perform`) or numbered (`#4`).
- A breakpoint condition is a short expression on the data of a socket (x = the socket, z = the same as complex, s[i] = socket i of the task, frame = the frame number), written with plain functions only: `max(abs(x)) > 0.8`, `any(isnan(x))`, `all(x == 0)`. Attributes and `np.` are refused (`x.max()`, `np.isnan(x)`); the refusal says what is allowed.
- continue waits up to `timeout` seconds; if it says it is still running, call continue again to wait more, or pause.
- inspect shows dtype, min, max, mean, NaN count and the first values of a task's sockets; eval runs one line of Python on the loop (it can read or change anything: use it only when inspect is not enough).
- To compose a page (a layout): sources -> widgets(type) -> write `<script>.layout.json` next to the script -> check_layout -> fix and check again. The page reloads the file by itself.
- profile needs some frames to have run first (continue for a second or two, then pause).
- ALWAYS call stop when you are done: the script keeps running until then (the server also stops it on exit)."""


class State:
    """The session this server works on, and the ones it started (stopped at exit)."""

    def __init__(self):
        self.agent = None
        self.owned = {}   # pid -> Session
        self.lock = threading.Lock()
        self.timers = []

    def current(self):
        with self.lock:
            if self.agent is not None and self.agent.session.alive():
                return self.agent
            self.agent = Agent.connect()   # a session started elsewhere (a terminal, spulse ctl), else AgentError
            return self.agent

    def started(self, agent, max_time):
        with self.lock:
            self.agent = agent
            self.owned[agent.session.pid] = agent.session
        if max_time:
            t = threading.Timer(max_time, self.stop_owned, args=(agent.session.pid,))
            t.daemon = True
            t.start()
            self.timers.append(t)

    def stop_owned(self, pid=None):
        """Stop the sessions this server started (one, or all)."""
        with self.lock:
            pids = [pid] if pid is not None else list(self.owned)
            sessions = [self.owned.pop(p) for p in pids if p in self.owned]
        for s in sessions:
            sess.stop(s)
        return len(sessions)


def build(state=None):
    """The MCP server and its state. Imported here so that the rest of the package works without the SDK."""
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations

    state = state or State()
    server = MCPServer("spulse", instructions=INSTRUCTIONS)
    read = ToolAnnotations(read_only_hint=True)
    write = ToolAnnotations(read_only_hint=False, destructive_hint=False)

    def run(op, call):
        """One tool call: the text of the operation, or a ToolError with the one line that tells what to do."""
        try:
            return fmt.text(op, call(state.current()))
        except AgentError as e:
            raise ToolError(str(e)) from None

    @server.tool(annotations=write)
    def start(script: str, args: list[str] | None = None, probes: bool = True, max_time: float = MAX_TIME_DEFAULT) -> str:
        """Start a StreamPU script paused in debug mode and list its tasks. `probes` puts a probe on every socket (needed to inspect them).
        `max_time`: seconds after which the session is stopped by the server (0: never)."""
        try:
            agent = Agent.start(script, args or [], probes)
            state.started(agent, max_time)
            g = agent.graph()
        except AgentError as e:
            raise ToolError(str(e)) from None
        return f"started {script}: paused, {agent.session.url} (pid {agent.session.pid})\n{fmt.graph(g)}"

    @server.tool(annotations=read)
    def status() -> str:
        """Running, paused or stopped; the frame, the task that ran last and the next one, the breakpoint that stopped it, the breakpoints."""
        return run("status", lambda a: a.status())

    @server.tool(annotations=read)
    def graph() -> str:
        """The tasks (id, name, sockets), their links and the control flow blocks (for, while, if, switch)."""
        return run("graph", lambda a: a.graph())

    @server.tool(name="continue", annotations=write)
    def continue_(timeout: float = WAIT_DEFAULT) -> str:
        """Run until a breakpoint or the end, waiting up to `timeout` seconds (at most 30). If it is still running after that, call continue again to
        wait more, or pause."""
        return run("continue", lambda a: a.continue_(max(0.1, min(timeout, WAIT_MAX))))

    @server.tool(annotations=write)
    def pause() -> str:
        """Pause a running sequence where it is."""
        return run("pause", lambda a: a.pause())

    @server.tool(annotations=write)
    def step(kind: str = "task", count: int = 1) -> str:
        """From a pause: run one task (`task`), the rest of the frame (`frame`) or `count` frames (`frames`), then give the position."""
        return run("step", lambda a: a.step(kind, count, 10.0))

    @server.tool(annotations=write)
    def breakpoints(action: str = "list", task: str | None = None, when: str = "after", socket: str | None = None,
                    condition: str | None = None, id: int | None = None) -> str:
        """Breakpoints. `action`: list; add (needs `task`: a name like `mul` or an id like `#4`; `when` before or after it runs; `socket`: the
        socket x reads; `condition`: an expression with plain functions on x, e.g. `max(abs(x)) > 0.8` or `any(isnan(x))`, no attributes or
        `np.`; empty = every time); remove (needs `id`); clear."""
        def call(a):
            if action == "list":
                return a.breakpoints()
            if action == "clear":
                return a.clear_breakpoints()
            if action == "remove":
                if id is None:
                    raise AgentError("breakpoints remove needs an id (see the list)")
                return a.remove_breakpoint(id)
            if action == "add":
                if not task:
                    raise AgentError("breakpoints add needs a task (a name like mul, or an id like #4)")
                return a.add_breakpoint(task, when, socket, condition)
            raise AgentError("breakpoints: action is list, add, remove or clear")
        return run("breakpoints", call)

    @server.tool(annotations=read)
    def sources() -> str:
        """The sources the script declares: controls (sliders, buttons), quantities (`scalar:`), taps (`tap:`) with their type, bounds, unit and
        dtype. A widget of a layout is bound to one by its id; this is what to read before writing a layout."""
        return run("sources", lambda a: a.sources())

    @server.tool(annotations=read)
    def widgets(type: str | None = None) -> str:
        """The built-in widgets a layout can use. Without `type`: one line each. With `type` (e.g. `kpi`): the sources it takes, its properties
        (type, range, default) and its size. Needs no session."""
        try:
            return fmt.text("widgets", ops.widgets(type))
        except AgentError as e:
            raise ToolError(str(e)) from None

    @server.tool(annotations=read)
    def check_layout(path: str, live: bool = True) -> str:
        """Check a layout file (`<script>.layout.json`): structure, grid (overflow, overlap, ids), then each widget's properties and sources.
        With `live` and a session started, the sources are checked against the ones the script declares. Fix what it names, check again."""
        agent = None
        if live:
            try:
                agent = state.current()
            except AgentError:
                pass                     # no session: the sources are checked by their names, and the answer says so
        try:
            return fmt.text("check", ops.check_layout([path], agent))
        except AgentError as e:
            raise ToolError(str(e)) from None

    @server.tool(annotations=read)
    def inspect(task: str, socket: str | None = None, n: int = 8) -> str:
        """The sockets of a task (name or id): dtype, size, min, max, mean, NaN count and the first `n` values (at most 64)."""
        return run("inspect", lambda a: a.inspect(task, socket, n))

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True))
    def eval(expr: str) -> str:
        """Run one line of Python on the sequence's loop thread; it can read and change anything in the script's process. Names: x, z, s (the
        inspected task), sock(task, socket) (a copy of any socket), frame, np. Same machine only."""
        return run("eval", lambda a: a.eval_(expr))

    @server.tool(annotations=read)
    def profile(top: int = 5) -> str:
        """The tasks that take the most time: share, mean duration, calls per second, and what the observation costs. Run some frames first."""
        return run("profile", lambda a: a.profile(top))

    @server.tool(annotations=read)
    def output(lines: int = 40) -> str:
        """The last lines the script printed (its stdout and stderr), for a session started by `start`."""
        return run("output", lambda a: a.output(lines))

    @server.tool(annotations=write)
    def stop() -> str:
        """Stop the session (the script included). Always call it when you are done."""
        try:
            agent = state.current()
        except AgentError as e:
            raise ToolError(str(e)) from None
        pid = agent.session.pid
        result = agent.stop()
        state.stop_owned(pid)
        with state.lock:
            state.agent = None
        return fmt.text("stop", result)

    return server, state


def main(argv=None):
    """Entry point of ``spulse mcp``."""
    if sys.version_info < (3, 10):
        print(f"spulse mcp needs Python 3.10 or later (this is {sys.version_info.major}.{sys.version_info.minor})", file=sys.stderr)
        return 2
    try:
        import mcp  # noqa: F401
    except ImportError:
        print('spulse mcp needs the MCP SDK: pip install "spulse[mcp]"', file=sys.stderr)
        return 2
    server, state = build()
    atexit.register(state.stop_owned)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # the client kills the server with SIGTERM: unwind, then atexit stops the sessions
    try:
        server.run("stdio")
    finally:
        state.stop_owned()
    return 0
