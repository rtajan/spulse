"""Operation results (dicts from ``ops.py``) as compact text, the same for the ``spulse ctl`` and ``spulse mcp`` fronts."""


def _task(ref):
    return f"{ref['label']} (#{ref['id']})" if ref else "none"


def _where(d):
    """The one-line position: what ran last, what runs next. A pipeline has none: its stages."""
    if d.get("pipeline"):
        return "pipeline of " + ", ".join(s["label"] for s in d["pipeline"]) + " (no position: the stages run at the same time)"
    return f"frame {d['frame']}, last {_task(d['last'])}, next {_task(d['next'])}" + (" [mid-frame]" if d.get("mid_frame") else "")


def breakpoints(rows):
    if not rows:
        return "no breakpoints"
    lines = []
    for b in rows:
        sock = f" socket {b['socket']}" if b.get("socket") is not None else ""
        cond = f" if {b['condition']}" if b.get("condition") else ""
        flag = "" if b.get("enabled", True) else " (disabled)"
        err = f"  ERROR: {b['error']}" if b.get("error") else ""
        lines.append(f"[{b['id']}] {b['when']} {_task(b['task'])}{sock}{cond}{flag}, hit {b.get('hits', 0)}x{err}")
    return "\n".join(lines)


def status(d, with_breakpoints=True):
    if d.get("state") == "ended":
        out = ["ended: the process exited"]
        out += ["  | " + l for l in d.get("output", [])]
        return "\n".join(out)
    head = f"{d['state']}: {_where(d)}"
    lines = [head]
    if d.get("how") == "timeout":
        lines[0] = f"still {d['state']} after the timeout: {_where(d)}"
    if d.get("reason") == "breakpoint" and d.get("hit"):
        h = d["hit"]
        cond = f" if {h['condition']}" if h.get("condition") else ""
        lines.append(f"stopped by breakpoint [{h['id']}] {h['when']} {_task(h['task'])}{cond}")
        if h.get("error"):
            lines.append(f"  condition error: {h['error']}")
    elif d.get("reason") in ("step", "pause") and d["state"] == "paused":
        lines.append(f"stopped by: {d['reason']}")
    if d.get("debugger"):
        lines.append("the loop is stopped in a Python debugger (a breakpoint in the code of a task): the sequence does not advance until it continues; "
                     "the durations measured meanwhile include that wait")
    if d.get("error"):
        lines.append(f"loop error: {d['error']}")
    if d.get("resumed_mid_frame") and d.get("reason") == "breakpoint":
        lines.append(f"note: it resumed in the middle of a frame, after {_task(d['resumed_mid_frame'])}: the tasks up to there had already run in that frame, so an earlier task "
                     "may match too. To find the FIRST task that goes wrong, set the breakpoints while the sequence is paused at the start of a frame (right after start), "
                     "or finish the frame first (step frame) and look again")
    if with_breakpoints and d.get("breakpoints"):
        lines.append("breakpoints:")
        lines += ["  " + l for l in breakpoints(d["breakpoints"]).splitlines()]
    return "\n".join(lines)


def graph(d):
    lines = [f"{len(d['tasks'])} tasks" + (" (list truncated)" if d.get("truncated") else "")]
    for t in d["tasks"]:
        lines.append(f"#{t['id']} {t['label']}{' [adaptor]' if t.get('adaptor') else ''}   in: {', '.join(t['inputs']) or '-'}   out: {', '.join(t['outputs']) or '-'}")
    if d["edges"]:
        lines.append("links:")
        for e in d["edges"]:
            lines.append(f"  #{e['source']} -> #{e['target']}  " + ", ".join(f"{a}->{b}" for a, b in e["sockets"]))
    if d["blocks"]:
        lines.append("stages and control flow:" if any(b["kind"] == "stage" for b in d["blocks"]) else "control flow:")
        depth = {}
        for b in d["blocks"]:
            depth[b["id"]] = depth.get(b["parent"], -1) + 1
            lines.append("  " * (depth[b["id"]] + 1) + f"{b['kind']} '{b['label']}': tasks " + ", ".join(f"#{t}" for t in b["tasks"]))
    return "\n".join(lines)


def inspect(d):
    lines = [f"sockets of {_task(d['task'])}"]
    for s in d["sockets"]:
        stats = f"min {s.get('min')} max {s.get('max')} mean {s.get('mean')}" if "mean" in s else f"min {s.get('min')} max {s.get('max')}"
        nan = f", {s['nan']} NaN" if s.get("nan") else ""
        lines.append(f"  [{s['index']}] {s['name']} ({s['dir']}) {s['dtype']}[{s['size']}]  {stats}{nan}")
        head = s.get("head")
        shown = "[" + ", ".join(map(str, head)) + ("" if len(head) >= s["size"] else ", ...") + "]" if head is not None else "unavailable"
        lines.append(f"      first values: {shown}" + (f"   ({s['note']})" if s.get("note") else ""))
    return "\n".join(lines)


def profile(d):
    if not d["rows"]:
        return "no task statistics yet"
    basis = "last second, sequence running" if d.get("basis") == "window" else "whole run: the sequence is paused, its last-second window is empty"
    lines = [f"top {len(d['rows'])} of {d['n_tasks']} tasks by share of time ({basis})"]
    if d.get("per_stage"):
        lines[0] += ("; pipeline: each share is within the stage of the task (its own threads); the time of a push is spent "
                     "waiting for room in the next buffer, that of a pull waiting for frames")
    for r in d["rows"]:
        rate = f"{r['calls_per_sec']:9.1f} calls/s" if r.get("calls_per_sec") is not None else f"{r['n_calls']:>9} calls  "
        stage = f"  [stage {r['stage']}]" if r.get("stage") is not None else ""
        lines.append(f"  {100 * (r['share'] or 0):5.1f}%  {r['avg_us']:9.2f} us/call  {rate}  {_task(r['task'])}{stage}")
    if d.get("observation_share"):
        lines.append(f"  observation (taps and probes): {100 * d['observation_share']:.1f}% of the time")
    return "\n".join(lines)


def evaluate(d):
    return f"error: {d['error']}" if d.get("error") else f"{d['result']}  ({d.get('type')})"


def output(d):
    return "\n".join(d["lines"]) if d["lines"] else d.get("note") or "(no output yet)"


def _source(r):
    bits = [r["type"]]
    if r.get("dtype"):
        bits.append(f"{r['dtype']} x{r['elmts']}" if r.get("elmts") else r["dtype"])
    if "min" in r or "max" in r:
        bits.append(f"{r.get('min', '')}..{r.get('max', '')}" + (f" step {r['step']}" if r.get("step") else "") + (f" {r['unit']}" if r.get("unit") else ""))
    elif r.get("unit"):
        bits.append(r["unit"])
    if r.get("label") and r["label"] != r["id"].split(":", 1)[-1]:
        bits.append(f'"{r["label"]}"')
    if r.get("momentary"):
        bits.append("action")
    if r.get("auto"):
        bits.append("auto tap")
    return f"{r['id']}  " + ", ".join(bits)


def sources(d):
    if not d["sources"]:
        out = ["no source declared by the script (add_control, add_scalar, add_rate, tap...)"]
    else:
        out = [f"{len(d['sources'])} source(s): a widget takes one by its id (\"source\": id)"] + ["  " + _source(r) for r in d["sources"]]
    if d.get("truncated"):
        out.append("  ... (more not shown)")
    if d.get("automatic"):
        out.append("automatic, used by default by the matching widgets: " + ", ".join(d["automatic"]))
    return "\n".join(out)


def widgets(d):
    from .. import catalog
    if "widget" in d:
        return catalog.describe(d["widget"])
    return "\n".join(f"{w['type']:<18} {w['label']}: {w['description']}" for w in d["widgets"]) + "\n\nwidgets(type) gives the sources, properties and size of one"


def check(d):
    out = []
    for f in d["files"]:
        out.append(f"{f['path']}: {'ok' if not f['errors'] else str(len(f['errors'])) + ' problem(s)'}")
        out += [f"  error: {e}" for e in f["errors"]] + [f"  warning: {w}" for w in f["warnings"]]
    if not d["live"]:
        out.append("(sources checked by their names only: with a session started, the ones the script declares are checked too)")
    return "\n".join(out)


def text(op, data):
    """Text of the result of operation ``op``."""
    if op in ("status", "continue", "pause", "step"):
        return status(data)
    return {"sources": sources, "widgets": widgets, "check": check, "graph": graph, "inspect": inspect, "profile": profile, "eval": evaluate, "output": output, "breakpoints": breakpoints,
            "stop": lambda d: f"session {d['result']}" + (f"; {d['left']} other alive session(s): spulse ctl stop --all" if d.get("left") else ""),
            "start": lambda d: d["text"]}[op](data)
