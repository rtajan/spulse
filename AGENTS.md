# SPUlse

SPUlse observes and drives StreamPU sequences from a web page, a VS Code extension, or an AI agent.

## Debugging a StreamPU script

Use `spulse ctl` from the environment that has StreamPU (`.venv/bin/spulse` in this repository):

```
spulse ctl start examples/basics/02_chain.py     # runs it paused
spulse ctl graph                                 # tasks and links
spulse ctl break add mul --if "max(abs(x)) == 0" # conditions use plain functions only: no x.max(), no np.
spulse ctl continue --timeout 20                 # waits for the breakpoint
spulse ctl inspect sub                           # sockets of a task
spulse ctl step                                  # one task
spulse ctl profile --top 5                       # tasks ranked by time
spulse ctl stop                                  # always finish with this
```

Set breakpoints while the sequence is still paused at its start. `spulse ctl sessions` lists the sessions still alive.

The same operations are available as MCP tools (`spulse mcp`, extra `spulse[mcp]`). The skill
[skills/spulse-debug/SKILL.md](skills/spulse-debug/SKILL.md) describes the loop and the pitfalls.
See [docs/guide/ai-agents.md](docs/guide/ai-agents.md).

## Working on this repository

- Everything goes through `.venv` (`scripts/setup-env.sh`); tests: `.venv/bin/python -m pytest`.
- No build step: ES modules and vendored libraries in `static/vendor/`.
- Everything in the repository (code, comments, docs, commit messages) is in English.
- The user guide is `docs/guide/`; `mkdocs build --strict` must pass.
