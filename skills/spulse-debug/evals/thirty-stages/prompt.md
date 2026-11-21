---
tags: [spulse-debug]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

pipeline.py builds a chain of 30 arithmetic stages from stages.json, and the sink receives negative nonsense instead of large positive values. Which entry of stages.json is the first to produce a wrong value, and what does it receive and send? Don't change the files, just tell me.

Input files: pipeline.py, stages.json, signals.pyc
