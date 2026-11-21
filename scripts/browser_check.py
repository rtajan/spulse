"""Open a page in Chrome (headless), wait, and collect its text and a screenshot.

    .venv/bin/python scripts/browser_check.py http://127.0.0.1:8050/dashboard --wait 4 \\
        --screenshot /tmp/page.png [--eval "document.title"] [--size 1300x800] [--dark] \\
        [--actions '[{"click": "button[data-action=stop]"}, {"wait": 0.5}, {"screenshot": "/tmp/a.png"}]']

``--actions`` : JSON list played after the wait, with REAL mouse events (DevTools protocol, not events
simulated by script): ``{"click": selector}``, ``{"wait": seconds}``, ``{"screenshot": path}``, ``{"eval": expression}`` (prints ``action-eval: <JSON>``),
``{"wheel": selector, "dy": 120, "at": [0.5, 0.5], "shift": false}``, ``{"drag": selector, "from": [0.5, 0.5], "to": [0.7, 0.5]}``,
``{"dblclick": selector, "at": [0.5, 0.5]}`` (``at``: position in the element, as fractions of its size).

Prints the visible text (`document.body.innerText`), the result of ``--eval`` if any,
and the console errors. Exit code 1 if there is a JavaScript error.
Chrome is looked up in /Applications; set the CHROME variable to pick another one.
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
    if os.environ.get("CI"):   # a container runs as root: Chrome refuses its sandbox there
        cmd.append("--no-sandbox")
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
                elif any(k in act for k in ("wheel", "drag", "dblclick")):
                    kind = next(k for k in ("wheel", "drag", "dblclick") if k in act)
                    r = await call("Runtime.evaluate", returnByValue=True, expression=(
                        "(()=>{const e=document.querySelector(%s); if(!e) return null; e.scrollIntoView({block:'center'});"
                        "const r=e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height];})()" % json.dumps(act[kind])))
                    rect = r["result"].get("value")
                    if not rect:
                        print("action: no element for", act[kind], file=sys.stderr)
                        continue
                    at = lambda f: (rect[0] + f[0] * rect[2], rect[1] + f[1] * rect[3])
                    if kind == "wheel":
                        x, y = at(act.get("at", [0.5, 0.5]))
                        await call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
                        await call("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=act.get("dy", 120),
                                   modifiers=(8 if act.get("shift") else 0) | (2 if act.get("ctrl") else 0))
                    elif kind == "drag":
                        (x0, y0), (x1, y1) = at(act.get("from", [0.5, 0.5])), at(act.get("to", [0.6, 0.5]))
                        await call("Input.dispatchMouseEvent", type="mouseMoved", x=x0, y=y0)
                        await call("Input.dispatchMouseEvent", type="mousePressed", x=x0, y=y0, button="left", clickCount=1)
                        for i in range(1, 9):
                            await call("Input.dispatchMouseEvent", type="mouseMoved", x=x0 + (x1 - x0) * i / 8, y=y0 + (y1 - y0) * i / 8, button="left")
                        await call("Input.dispatchMouseEvent", type="mouseReleased", x=x1, y=y1, button="left", clickCount=1)
                    else:
                        x, y = at(act.get("at", [0.5, 0.5]))
                        for n in (1, 2):
                            await call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=n)
                            await call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=n)
                    print("action:", kind, act[kind])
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
