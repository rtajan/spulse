"""skills/spulse-debug: the files an agent loads are well formed, and the breakpoint conditions they teach are accepted."""
import json
import re
from pathlib import Path

import pytest

from spulse.breakpoints import compile_condition

SKILL = Path(__file__).resolve().parent.parent / "skills" / "spulse-debug"


def _text(rel):
    return (SKILL / rel).read_text(encoding="utf-8")


def _frontmatter():
    m = re.match(r"---\n(.*?)\n---\n", _text("SKILL.md"), re.S)
    assert m, "SKILL.md starts with a YAML frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)


def test_the_frontmatter_names_the_skill_and_says_when_to_use_it():
    meta = _frontmatter()
    assert meta["name"] == SKILL.name == "spulse-debug"
    assert 200 < len(meta["description"]) <= 1024
    for trigger in ("streampu", "breakpoint", "NaN", "slow"):
        assert trigger.lower() in meta["description"].lower()


def test_every_reference_the_skill_points_to_exists():
    pointed = set(re.findall(r"`(references/[\w.-]+)`", _text("SKILL.md")))
    assert pointed == {"references/breakpoints.md", "references/authoring.md"}
    assert all((SKILL / p).is_file() for p in pointed)


def test_the_skill_stays_short_enough_to_load_whole():
    assert len(_text("SKILL.md").splitlines()) < 150


def _accepted_conditions():
    text = _text("references/breakpoints.md")
    line = next(l for l in text.splitlines() if l.startswith("Accepted:"))
    table = text.split("## Conditions by symptom")[1].strip().split("\n\n")[0]
    cells = [row.split("|")[2] for row in table.splitlines()[2:]]       # the Condition column of each row, after the header
    found = re.findall(r"`([^`]+)`", line) + [c for cell in cells for c in re.findall(r"`([^`]+)`", cell)]
    return sorted({c for c in found if not c.startswith("and ")})       # "add `and frame > 100`" is a suffix, not an expression


def test_the_conditions_the_reference_teaches_are_accepted_by_the_breakpoints():
    conditions = _accepted_conditions()
    assert len(conditions) >= 13
    for c in conditions:
        compile_condition(c)


@pytest.mark.parametrize("refused", ["x.max()", "np.isnan(x).any()", "np.all(x == 0)"])
def test_the_forms_the_skill_warns_about_are_really_refused(refused):
    assert f"`{refused}" in _text("SKILL.md") + _text("references/breakpoints.md")
    with pytest.raises(Exception):
        compile_condition(refused)


ROOT = SKILL.parent.parent


def test_the_plugin_and_marketplace_manifests_agree_with_each_other_and_with_the_skill():
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert plugin["name"] == "spulse" and plugin["version"]
    [entry] = market["plugins"]
    assert (entry["name"], entry["source"], entry["version"]) == (plugin["name"], "./", plugin["version"])
    assert (ROOT / "skills" / "spulse-debug" / "SKILL.md").is_file(), "a plugin finds its skills in skills/ at its root"


def test_the_plugin_does_not_declare_an_mcp_server():
    """It would run `spulse` from the PATH, which is rarely the environment that has StreamPU: the guide explains how to add the server instead."""
    assert not (ROOT / ".mcp.json").exists()
    assert "mcpServers" not in (ROOT / ".claude-plugin" / "plugin.json").read_text()
