"""The ``spulse`` command (also ``python -m spulse``).

    spulse run [--port 8050] [--auto] SCRIPT [ARGS...]
    spulse demo [--port 8050] [--probes] [--layout FILE] [--no-browser]
    spulse check LAYOUT.json [...]
    spulse ctl COMMAND [...]        drive a debug session from the shell (see spulse ctl --help)
    spulse mcp                      MCP server for AI agents (needs spulse[mcp])
    spulse --version
"""
import argparse
import json
import re
import sys
from pathlib import Path

from .layout import check_layout

WIDGETS_DIR = Path(__file__).parent / "static" / "widgets"


def builtin_widgets():
    """Types of the widgets shipped with SPUlse, read from their manifests (``type: "...", label``)."""
    types = set()
    for f in WIDGETS_DIR.glob("*.js"):
        types.update(re.findall(r'type: "([a-z][a-z0-9-]*)", label', f.read_text(encoding="utf-8")))
    return types


def check_file(path, known=None):
    """Problems of a layout file, as text lines (empty: valid). Unknown widget types are reported too: a plugin
    widget is unknown here, so they are warnings, not errors."""
    try:
        layout = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        return [f"cannot read: {e.strerror or e}"], []
    except json.JSONDecodeError as e:
        return [f"not valid JSON: {e.msg} (line {e.lineno}, column {e.colno})"], []
    errors = check_layout(layout)
    warnings = []
    known = builtin_widgets() if known is None else known
    pages = []
    if isinstance(layout, dict):
        if isinstance(layout.get("widgets"), list):
            pages.append(layout["widgets"])
        for t in layout.get("tabs") if isinstance(layout.get("tabs"), list) else []:
            if isinstance(t, dict) and isinstance(t.get("widgets"), list):
                pages.append(t["widgets"])
    for widgets in pages:
        for i, w in enumerate(widgets):
            if isinstance(w, dict) and isinstance(w.get("type"), str) and w["type"] not in known:
                name = w.get("id", f"widgets[{i}]")
                warnings.append(f"{name}: widget type {w['type']!r} is not a built-in one (a plugin?)")
    return errors, warnings


def _version():
    try:
        from importlib.metadata import version
        return version("spulse")
    except Exception:
        return "dev"


def run_script(script, argv=(), port=None, auto=False):
    """Run ``script`` as ``__main__`` in this process, as ``python script.py ARGV`` would, for an editor: no browser, the port
    given by ``--port`` (through ``SPULSE_PORT``, which ``SPUlse`` reads), and the session file written (spulse/session.py).
    ``auto``: a script that ends without creating a ``SPUlse`` (or a ``SequenceMonitor``) has only described its sequence: it is
    then debugged with ``spulse.debug()``, paused, so the script needs no line about SPUlse."""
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
            # a ``with spu.sequence() as seq:`` block has its own context: the main one has no first task, so debug the built sequence
            built = [v for v in script_globals.values() if type(v).__name__ in ("Sequence", "SequenceBuilder")]
            debug(built[-1] if built else None)
    except KeyboardInterrupt:
        return 130
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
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
    r.add_argument("--auto", action="store_true",
                   help="if the script ends without creating a SPUlse, debug its sequence as spulse.debug() would (the script needs no spulse line)")
    r.add_argument("args", nargs=argparse.REMAINDER, help="arguments of the script")

    c = sub.add_parser("check", help="check layout files (structure, grid, ids, widget types)")
    c.add_argument("layouts", nargs="+", metavar="LAYOUT")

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
        known, bad = builtin_widgets(), 0
        for path in args.layouts:
            errors, warnings = check_file(path, known)
            print(f"{path}: {'ok' if not errors else f'{len(errors)} problem(s)'}")
            for e in errors:
                print(f"  error: {e}")
            for w in warnings:
                print(f"  warning: {w}")
            bad += bool(errors)
        return 1 if bad else 0
    p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
