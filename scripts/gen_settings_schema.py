"""Write spulse/schemas/settings.schema.json, spulse/schemas/widgets.json and docs/guide/settings.md: every option of SPUlse and the catalogue of its widgets.

    .venv/bin/python scripts/gen_settings_schema.py          # rewrite both files
    .venv/bin/python scripts/gen_settings_schema.py --check  # exit 1 if they are out of date (the test suite does it)

The options of the server and the launch are in spulse/settings.py (OPTIONS); the properties of the widgets are read from their
manifests, in Chrome (the manifests are JavaScript: the source of truth is the widget, the schema never repeats it by hand).
"""
import argparse
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from spulse.settings import OPTIONS, SCHEMA_PATH  # noqa: E402

DOC = ROOT / "docs" / "guide" / "settings.md"
CATALOGUE = ROOT / "spulse" / "schemas" / "widgets.json"
READ = ("(async()=>{await import('/spulse/widgets/builtin.js');const w=await import('/spulse/sdk/widget.js');"
        "return JSON.stringify(w.widgetTypes().map(t=>({type:t.type,label:t.label,description:t.description||'',props:(t.props||{}).properties||{},accepts:t.accepts||null,sources:t.sources||null,size:t.size||null})))})()")


def manifests():
    """The built-in widgets, as the browser sees them: ``[{type, label, description, props}]``."""
    import spulse
    from fake_sequence import FakeSequence
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    mon = spulse.SequenceMonitor(FakeSequence(), port=port, ws_port=False, layout={"version": 1, "widgets": []})
    mon.start()
    try:
        time.sleep(0.5)
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "browser_check.py"), f"http://127.0.0.1:{port}/dashboard",
                            "--wait", "2", "--eval", READ], capture_output=True, text=True, timeout=90)
    finally:
        mon.stop()
    lines = [l for l in r.stdout.splitlines() if l.startswith("eval:")]
    if not lines:
        raise SystemExit("could not read the manifests in Chrome:\n" + r.stderr[-500:])
    return json.loads(json.loads(lines[0][len("eval:"):]))


def build(widgets):
    props = {"$schema": {"type": "string", "description": "Where this schema is: lets an editor complete and check the file."}}
    for key, d in OPTIONS:
        props[key] = {**d, "scope": key.split(".")[0]}
    for w in sorted(widgets, key=lambda w: w["type"]):
        for name, d in w["props"].items():
            props[f"{w['type']}.{name}"] = {**d, "scope": f"widget {w['type']}"}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "SPUlse settings",
            "description": "Settings of SPUlse: ~/.config/spulse/settings.json (user) and .spulse/settings.json next to the script (project). "
                           "Layers: defaults < user < project < the arguments of the code or of the command.",
            "type": "object", "additionalProperties": False, "properties": props}


def catalogue_of(widgets):
    """What ``spulse widgets`` prints and ``spulse check`` validates against: each widget's sources, properties and size."""
    out = []
    for w in sorted(widgets, key=lambda w: w["type"]):
        entry = {"type": w["type"], "label": w["label"], "description": w["description"]}
        for key in ("accepts", "sources", "size"):
            if w.get(key):
                entry[key] = w[key]
        entry["props"] = w["props"]
        out.append(entry)
    return {"version": 1, "widgets": out}


def text_of(schema):
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def doc_of(schema, widgets):
    labels = {w["type"]: w for w in widgets}
    out = ["# Settings", "",
           "Every option of SPUlse, in the manner of VS Code: a flat JSON file of dotted keys. *Generated* from "
           "[settings.schema.json](https://github.com/rtajan/spulse/blob/main/spulse/schemas/settings.schema.json) by `scripts/gen_settings_schema.py`: do not edit this page.", "",
           "## Where the settings live", "",
           "From the weakest to the strongest layer:", "",
           "1. the **defaults**, the ones listed below;",
           "2. the **user** file, `~/.config/spulse/settings.json` (`$XDG_CONFIG_HOME/spulse/settings.json`, or the file named by `$SPULSE_USER_SETTINGS`);",
           "3. the **project** file, `.spulse/settings.json` **next to the script** that is run (the current directory in an interactive session, or the file named by `$SPULSE_PROJECT_SETTINGS`): it belongs to the project being analysed, not to SPUlse;",
           "4. the **arguments** of the code (`SPUlse(port=8051)`) or of the command, which win over everything.", "",
           "```json", "{", '  "$schema": "../path/to/spulse/schemas/settings.schema.json",', '  "server.port": 8051,',
           '  "launch.probes": "all",', '  "graph.structures": false,', '  "periodogram.nfft": 2048', "}", "```", "",
           "With `$schema` an editor completes the keys and checks the values. The server and launch options apply at start; the "
           "properties of the widgets apply under what a layout says (`props`) and what the gear of a widget changes. The gear "
           "of a widget has a **Save as default** button that writes the properties you changed to the project file. "
           "`GET /api/settings` shows what is in force and which layer each value comes from.", ""]
    groups = {}
    for key, d in schema["properties"].items():
        if key != "$schema":
            groups.setdefault(d["scope"], []).append((key, d))
    for scope, items in groups.items():
        if scope.startswith("widget "):
            w = labels[scope.split(" ", 1)[1]]
            out += [f"## Widget `{w['type']}`", "", f"*{w['label']}.* {w['description']}", ""]
        else:
            out += [f"## {scope.capitalize()}", ""]
        out += ["| Key | Type | Default | Description |", "| --- | --- | --- | --- |"]
        for key, d in items:
            t = d.get("type", "")
            t = " or ".join(t) if isinstance(t, list) else t
            if "enum" in d:
                t = " / ".join(f"`{v}`" for v in d["enum"])
            default = json.dumps(d["default"]) if "default" in d else "the widget's own"
            desc = d.get("description", "").replace("|", "\\|")
            out.append(f"| `{key}` | {t} | `{default}` | {desc} |" if "default" in d else f"| `{key}` | {t} | {default} | {desc} |")
        out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    widgets = manifests()
    schema = build(widgets)
    files = {SCHEMA_PATH: text_of(schema), CATALOGUE: text_of(catalogue_of(widgets)), DOC: doc_of(schema, widgets)}
    stale = [p for p, t in files.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
    if args.check:
        for p in stale:
            print("out of date:", p.relative_to(ROOT))
        return 1 if stale else 0
    for p, t in files.items():
        p.write_text(t, encoding="utf-8")
        print("wrote", p.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
