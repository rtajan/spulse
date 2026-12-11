"""The ``spulse`` command (also ``python -m spulse``).

    spulse run [--port 8050] [--no-auto] SCRIPT [ARGS...]
    spulse demo [--port 8050] [--probes] [--layout FILE] [--no-browser]
    spulse check LAYOUT.json [...] [--live]
    spulse widgets [TYPE] [--json]  the widgets a layout can use: sources, properties, size
    spulse ctl COMMAND [...]        drive a debug session from the shell (see spulse ctl --help)
    spulse mcp                      MCP server for AI agents (needs spulse[mcp])
    spulse --version
"""
import argparse
import errno
import json
import os
import re
import sys
from pathlib import Path

from . import catalog
from .layout import check_layout

WIDGETS_DIR = Path(__file__).parent / "static" / "widgets"


def builtin_widgets():
    """Types of the widgets shipped with SPUlse (the catalogue generated from their manifests)."""
    return set(catalog.load())


def declared_sources(session_file=None):
    """The sources the newest alive session declares (``spulse ctl start`` first), for ``check --live``: see ``catalog.Declared``."""
    from .agent import session as sess
    return catalog.Declared(sess.connect(session_file).get("/api/sources"))


def check_file(path, known=None, declared=None):
    """Problems of a layout file, as text lines (empty: valid): its structure, then each widget's properties and sources against the
    catalogue (what the page would show in the faulty widget's frame). Unknown widget types are warnings, not errors: a plugin
    widget is unknown here. ``declared``: ``{id: type}`` of a running session, to also check that the sources exist."""
    try:
        layout = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        return [f"cannot read: {e.strerror or e}"], []
    except json.JSONDecodeError as e:
        return [f"not valid JSON: {e.msg} (line {e.lineno}, column {e.colno})"], []
    errors = check_layout(layout)
    more, warnings = catalog.check_widgets(layout, known, declared)
    return errors + more, warnings


def _version():
    try:
        from importlib.metadata import version
        return version("spulse")
    except Exception:
        return "dev"


def run_script(script, argv=(), port=None, auto=True):
    """Run ``script`` as ``__main__`` in this process, as ``python script.py ARGV`` would, for an editor: no browser, the port
    given by ``--port`` (through ``SPULSE_PORT``, which ``SPUlse`` reads), and the session file written (spulse/session.py).
    ``auto``: a script that ends without creating a ``SPUlse`` (or a ``SequenceMonitor``) has only described its sequence: it is
    then debugged with ``spulse.debug()``, paused, so the script needs no line about SPUlse (the default; ``--no-auto``: the
    script only runs)."""
    import os
    import runpy
    path = Path(script)
    if not path.is_file():
        print(f"spulse run: no such script: {script}", file=sys.stderr)
        return 2
    os.environ.setdefault("SPULSE_NO_BROWSER", "1")
    if port is not None:
        os.environ["SPULSE_PORT"] = str(port)
    sys.argv = [str(path), *argv]
    sys.path.insert(0, str(path.resolve().parent))   # like python script.py: the script's folder first
    try:
        script_globals = runpy.run_path(str(path), run_name="__main__")
        from . import session
        if auto and not session.claimed:
            import types
            main = types.ModuleType("__main__")      # the layout, the settings and the session go next to the script, not next to spulse
            main.__file__ = str(path.resolve())
            sys.modules["__main__"] = main
            from .pulse import debug
            # a ``with spu.sequence() as seq:`` block has its own context: the main one has no first task, so debug the built
            # sequence; a pipeline (``with spu.pipeline()`` or ``spu.Pipeline``) is debugged by stages
            built = [v for v in script_globals.values()
                     if type(v).__name__ in ("Sequence", "SequenceBuilder", "Pipeline", "PipelineBuilder")]
            debug(built[-1] if built else None)
    except KeyboardInterrupt:
        return 130
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except OSError as e:
        if e.errno != errno.EADDRINUSE:
            raise
        busy = os.environ.get("SPULSE_PORT") or "of the settings (server.port, 8050 by default)"
        print(f"spulse run: the port {busy} is already in use, by another SPUlse or another program: "
              "give another one with --port N, or --port 0 for any free port", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="spulse", description="Observe and drive StreamPU sequences from the browser.")
    p.add_argument("--version", action="version", version=f"spulse {_version()}")
    sub = p.add_subparsers(dest="command", metavar="command")

    d = sub.add_parser("demo", help="two synthetic signals observed by SPUlse (needs StreamPU)")
    d.add_argument("--port", type=int, default=8050)
    d.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to reach the page from another machine")
    d.add_argument("--probes", action="store_true", help="a probe on every socket, observable with a click in the graph")
    d.add_argument("--layout", help="layout file (default: spulse-demo.layout.json in this folder, generated page)")
    d.add_argument("--no-browser", action="store_true", help="do not open the page")

    r = sub.add_parser("run", help="run a script that uses SPUlse, without opening a browser (what an editor launches)")
    r.add_argument("script")
    r.add_argument("--port", type=int, help="HTTP port (default: the one of the settings; 0: any free port)")
    r.add_argument("--auto", dest="auto", action="store_true", default=True,
                   help="the default: if the script ends without creating a SPUlse, debug its sequence as spulse.debug() would "
                        "(the script needs no spulse line)")
    r.add_argument("--no-auto", dest="auto", action="store_false", help="only run the script, as python would")
    r.add_argument("args", nargs=argparse.REMAINDER, help="arguments of the script")

    c = sub.add_parser("check", help="check layout files (structure, grid, ids, widget types, properties, sources)")
    c.add_argument("layouts", nargs="+", metavar="LAYOUT")
    c.add_argument("--live", action="store_true",
                   help="also check the sources against the ones the running session declares (spulse ctl start SCRIPT first)")
    c.add_argument("--session", metavar="FILE", help="session file to use with --live (default: the newest alive session)")

    w = sub.add_parser("widgets", help="the built-in widgets a layout can use: sources they take, properties, size")
    w.add_argument("type", nargs="?", help="describe this widget only")
    w.add_argument("--json", action="store_true", help="print the catalogue as JSON")

    sub.add_parser("ctl", add_help=False, help="drive a debug session from the shell (start, step, break, inspect...); for AI agents and scripts")

    sub.add_parser("mcp", add_help=False, help="MCP server (stdio) with the same operations as ctl; needs the extra spulse[mcp]")

    raw = sys.argv[1:] if argv is None else list(argv)
    if raw[:1] == ["ctl"]:                       # its own parser: options such as --json come first
        from .agent import ctl
        return ctl.run(raw[1:])
    if raw[:1] == ["mcp"]:
        from .agent import mcp_server
        return mcp_server.main(raw[1:])
    args = p.parse_args(argv)
    if args.command == "demo":
        try:
            import streampu  # noqa: F401
        except ImportError:
            print("spulse demo needs StreamPU in this Python environment (not on PyPI: see docs/guide/getting-started.md)",
                  file=sys.stderr)
            return 2
        from .demo import run
        run(port=args.port, host=args.host, layout=args.layout, probes=args.probes,
            browser=False if args.no_browser else None)
        return 0
    if args.command == "run":
        return run_script(args.script, args.args, args.port, args.auto)
    if args.command == "check":
        known, bad, declared = catalog.load(), 0, None
        if args.live:
            from .agent.session import AgentError
            try:
                declared = declared_sources(args.session)
            except AgentError as e:
                print(f"spulse check --live: {e}", file=sys.stderr)
                return 2
        for path in args.layouts:
            errors, warnings = check_file(path, known, declared)
            print(f"{path}: {'ok' if not errors else f'{len(errors)} problem(s)'}")
            for e in errors:
                print(f"  error: {e}")
            for w in warnings:
                print(f"  warning: {w}")
            bad += bool(errors)
        return 1 if bad else 0
    if args.command == "widgets":
        known = catalog.load()
        if args.type and args.type not in known:
            print(f"spulse widgets: no widget {args.type!r} (built-in: {', '.join(sorted(known))})", file=sys.stderr)
            return 2
        shown = [known[args.type]] if args.type else [known[t] for t in sorted(known)]
        if args.json:
            print(json.dumps(shown[0] if args.type else shown, indent=2))
        elif args.type:
            print(catalog.describe(shown[0]))
        else:
            for w in shown:
                print(f"{w['type']:<18} {w['label']}: {w.get('description', '')}")
            print("\nspulse widgets TYPE   sources, properties and size of one widget")
        return 0
    p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
