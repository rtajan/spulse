"""Ouvre une page dans Chrome (sans fenêtre), attend, et en relève le texte et une capture.

    .venv/bin/python scripts/browser_check.py http://127.0.0.1:8050/dashboard --wait 4 \\
        --screenshot /tmp/page.png [--eval "document.title"] [--size 1300x800] [--dark] \\
        [--actions '[{"click": "button[data-action=stop]"}, {"wait": 0.5}, {"screenshot": "/tmp/a.png"}]']

``--actions`` : liste JSON jouée après l'attente, avec de VRAIS événements souris (protocole DevTools, pas des
événements simulés par script) : ``{"click": sélecteur}``, ``{"wait": secondes}``, ``{"screenshot": chemin}``, ``{"eval": expression}`` (affiche ``action-eval: <JSON>``).

Affiche le texte visible (`document.body.innerText`), le résultat de ``--eval`` s'il y en a un,
et les erreurs de la console. Code de sortie 1 s'il y a une erreur JavaScript.
Chrome est cherché dans /Applications ; variable CHROME pour en choisir un autre.
"""
import argparse
import asyncio
import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


async def run(args):
    from websockets.asyncio.client import connect
    with socket.socket() as sk:  # a free port for the DevTools protocol
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    w, h = args.size.split("x")
    prof = tempfile.mkdtemp(prefix="spulse-chrome-")
    cmd = [CHROME, "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}", f"--user-data-dir={prof}",
           f"--window-size={w},{h}", "--hide-scrollbars", "about:blank"]
    if args.dark:
        cmd.append("--force-dark-mode")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except (OSError, StopIteration):
                time.sleep(0.2)
        else:
            raise SystemExit("Chrome did not start")
        errors, nid = [], [0]
        async with connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
            async def call(method, **params):
                nid[0] += 1
                mid = nid[0]
                await ws.send(json.dumps({"id": mid, "method": method, "params": params}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("method") == "Runtime.exceptionThrown":
                        errors.append(m["params"]["exceptionDetails"].get("exception", {}).get("description", "exception"))
                    elif m.get("method") == "Runtime.consoleAPICalled" and m["params"]["type"] == "error":
                        errors.append(" ".join(str(a.get("value", a.get("description", ""))) for a in m["params"]["args"]))
                    if m.get("id") == mid:
                        return m.get("result", {})
            await call("Runtime.enable")
            await call("Page.enable")
            await call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if args.dark else "light"}])
            await call("Page.navigate", url=args.url)
            deadline = time.time() + args.wait
            while time.time() < deadline:  # keep reading so console events are collected
                try:
                    m = json.loads(await asyncio.wait_for(ws.recv(), 0.2))
                    if m.get("method") == "Runtime.exceptionThrown":
                        errors.append(m["params"]["exceptionDetails"].get("exception", {}).get("description", "exception"))
                    elif m.get("method") == "Runtime.consoleAPICalled" and m["params"]["type"] == "error":
                        errors.append(" ".join(str(a.get("value", a.get("description", ""))) for a in m["params"]["args"]))
                except asyncio.TimeoutError:
                    pass
            for act in json.loads(args.actions or "[]"):
                if "click" in act:
                    r = await call("Runtime.evaluate", returnByValue=True, expression=(
                        "(()=>{const e=document.querySelector(%s); if(!e) return null; e.scrollIntoView({block:'center'});"
                        "const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];})()" % json.dumps(act["click"])))
                    pos = r["result"].get("value")
                    if not pos:
                        print("action: no element for", act["click"], file=sys.stderr)
                        continue
                    for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
                        await call("Input.dispatchMouseEvent", type=kind, x=pos[0], y=pos[1], button="left", clickCount=1)
                    print("action: clicked", act["click"])
                elif "wait" in act:
                    deadline = time.time() + act["wait"]
                    while time.time() < deadline:
                        try:
                            await asyncio.wait_for(ws.recv(), 0.1)
                        except asyncio.TimeoutError:
                            pass
                elif "eval" in act:
                    r = await call("Runtime.evaluate", expression=act["eval"], returnByValue=True, awaitPromise=True)
                    print("action-eval:", json.dumps(r["result"].get("value"), ensure_ascii=False))
                elif "screenshot" in act:
                    shot = await call("Page.captureScreenshot", format="png")
                    with open(act["screenshot"], "wb") as f:
                        f.write(base64.b64decode(shot["data"]))
                    print("action: screenshot", act["screenshot"])
            text = (await call("Runtime.evaluate", expression="document.body.innerText", returnByValue=True))["result"]["value"]
            print(text)
            if args.eval:
                r = await call("Runtime.evaluate", expression=args.eval, returnByValue=True, awaitPromise=True)
                if "exceptionDetails" in r:   # the expression threw: say what and where, instead of printing an empty object
                    d = r["exceptionDetails"]
                    print("eval error:", (d.get("exception") or {}).get("description") or d.get("text"), file=sys.stderr)
                    errors.append("eval threw")
                print("eval:", json.dumps(r["result"].get("value", r["result"]), ensure_ascii=False))
            if args.screenshot:
                shot = await call("Page.captureScreenshot", format="png")
                with open(args.screenshot, "wb") as f:
                    f.write(base64.b64decode(shot["data"]))
                print("screenshot:", args.screenshot)
        for e in errors:
            print("console error:", e, file=sys.stderr)
        return 1 if errors else 0
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--wait", type=float, default=3)
    ap.add_argument("--screenshot")
    ap.add_argument("--eval")
    ap.add_argument("--actions", help="liste JSON d'actions : click, wait, screenshot")
    ap.add_argument("--size", default="1300x800")
    ap.add_argument("--dark", action="store_true")
    sys.exit(asyncio.run(run(ap.parse_args())))


main()
