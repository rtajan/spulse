"""Compare le Monitor d'origine (adsb.SequenceMonitor) et le port (spulse.SequenceMonitor).

À lancer avec le Python de l'environnement ADSB (il faut le paquet ``adsb``) :

    /Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py

Pour chaque variante, lance ``example/monitor_synchro.py`` du dépôt ADSB (inchangé), puis
relève /api/graph, /api/stats, /api/controls, /api/history et les fichiers statiques.
Le port s'obtient sans toucher au script : ``adsb.SequenceMonitor`` est remplacé par
``spulse.SequenceMonitor`` avant son exécution.
"""
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ADSB = Path("/Users/rtajan/workspace/adsb")
ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8050"

LAUNCH = """
import runpy, sys
sys.path.insert(0, {root!r})
{patch}
runpy.run_path({script!r}, run_name="__main__")
"""
PATCH = "import adsb, spulse; adsb.SequenceMonitor = spulse.SequenceMonitor"


def get(path, raw=False):
    with urllib.request.urlopen(BASE + path, timeout=5) as r:
        body = r.read()
        return body if raw else json.loads(body)


def collect(patched):
    code = LAUNCH.format(root=str(ROOT), patch=PATCH if patched else "", script=str(ADSB / "example/monitor_synchro.py"))
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=ADSB, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for _ in range(60):
            try:
                get("/api/controls")
                break
            except OSError:
                if proc.poll() is not None:
                    raise SystemExit(proc.stderr.read().decode())
                time.sleep(0.5)
        time.sleep(3.5)  # a few samples
        js = "/spulse.js" if patched else "/adsb-monitor.js"
        return {"graph": get("/api/graph"), "stats": get("/api/stats"), "controls": get("/api/controls"),
                "history": get("/api/history"), "js": get(js, raw=True).decode(),
                "pages": {p: get(p, raw=True).decode() for p in ("/", "/graph", "/top")},
                "dagre": get("/vendor/dagre.min.js", raw=True)}
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        time.sleep(1)


def shape(v):
    """Structure of a JSON value: keys and types, values ignored."""
    if isinstance(v, dict):
        return {k: shape(x) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return [shape(v[0])] if v else []
    return "number" if isinstance(v, (int, float)) and not isinstance(v, bool) else type(v).__name__


def rename(text):
    return (text.replace("adsb-monitor.js", "spulse.js").replace("AdsbMonitor", "SPUlse")
            .replace(".adsbm", ".spulse").replace("adsbm", "spulse"))


def main():
    print("original ..."); a = collect(False)
    print("port     ..."); b = collect(True)
    checks = []

    def check(name, ok, detail=""):
        checks.append(ok)
        print(("OK   " if ok else "FAIL ") + name + (f" : {detail}" if detail and not ok else ""))

    strip = lambda g: {k: v for k, v in g.items() if k not in ("id", "dot")}
    check("graph : tâches, liens, sous-séquences, mémoire", strip(a["graph"]) == strip(b["graph"]))
    check("graph : même structure JSON", shape(a["graph"]) == shape(b["graph"]))
    check("stats : même structure JSON (les champs existants sont conservés)", shape(a["stats"]) == shape(b["stats"]))
    names = lambda s: [(t["id"], t["part"]) for t in s["tasks"]]
    check("stats : mêmes tâches et mêmes parties", names(a["stats"]) == names(b["stats"]))
    check("controls", a["controls"] == b["controls"])
    check("history : même structure", shape(a["history"]) == shape(b["history"]))
    check("dagre.min.js identique", a["dagre"] == b["dagre"])
    # intended differences: the probes and the run state (marked in spulse.js), stats come from watchStats (WebSocket) instead of poller, and views read
    # their data through a `feed` (the server by default, the widget's sources in a dashboard)
    js = b["js"]
    start = js.index("  /*\n   * Stats of the tasks")
    js = js[:start] + js[js.index("  async function postJSON"):]  # also drops feedOf, defined just after
    js = re.sub(r"/\* probes: begin \*/.*?/\* probes: end \*/", "", js, flags=re.S)  # the probes of the graph widget (taps)
    js = js.replace("Object.fromEntries(graph.tasks.map", "Object.fromEntries(g.tasks.map")  # setGraph reads the filtered graph
    js = re.sub(r"/\* run-state: begin \*/.*?/\* run-state: end \*/", "", js, flags=re.S)  # the run state of add_run_control
    js = js.replace("status.set(runDot(snap), runLabel(snap));", 'status.set(snap.running, snap.running ? "running" : "stopped");')
    js = js.replace("    const feed = feedOf(opts);\n", "")
    js = js.replace("feed.graph()", 'fetchJSON(opts.server + "/api/graph")')
    js = js.replace("feed.stats(g.period || 1, snap", 'poller(opts.server + "/api/stats", g.period || 1, snap')
    squash = lambda t: "\n".join(l.rstrip() for l in t.splitlines() if l.strip())  # where a removed block leaves blank lines
    check("spulse.js = adsb-monitor.js, renommages, sondes, watchStats et feed mis à part", squash(rename(a["js"])) == squash(js))
    for p in a["pages"]:
        check(f"page {p} identique aux renommages près", rename(a["pages"][p]) == b["pages"][p])
    sys.exit(0 if all(checks) else 1)


main()
