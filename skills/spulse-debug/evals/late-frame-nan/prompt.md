---
tags: [spulse-debug]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

receiver.py runs fine for a few seconds, then NaN values start reaching the sinks. Which task produces the first NaN, at about which frame, and why? Don't change the files, just tell me.

Input files: receiver.py, levels_lib.pyc
