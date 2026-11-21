---
tags: [spulse-debug]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

In sine_filter.py, add a tap called `filtered` on the output of the gain stage so that the page can display that signal, using SPUlse. Then check that the tap is published. Keep the rest of the script as it is.

Input files: sine_filter.py
