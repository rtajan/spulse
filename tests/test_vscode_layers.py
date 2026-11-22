"""vscode/lib/ must stay free of the editor API, so another editor can reuse it (see the plan for other editors)."""
import re
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "vscode" / "lib"

# Any way of reaching the editor API from plain JavaScript: require, import, dynamic import, the global namespace.
FORBIDDEN = re.compile(r"""require\s*\(\s*['"`]vscode['"`]\s*\)|from\s+['"`]vscode['"`]|import\s*\(\s*['"`]vscode['"`]|\bvscode\s*\.""")


def _code(text):
    """The source without its comments, so that a comment may mention `vscode`."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(^|[^:])//[^\n]*", r"\1", text)


def test_lib_has_files():
    assert sorted(p.name for p in LIB.glob("*.js")) == ["adapter.js", "decide.js", "host.js", "tree.js"]


def test_lib_does_not_use_the_vscode_api():
    offenders = {}
    for path in LIB.glob("*.js"):
        hits = FORBIDDEN.findall(_code(path.read_text(encoding="utf-8")))
        if hits:
            offenders[path.name] = hits
    assert not offenders, f"vscode/lib/ reaches the editor API: {offenders}"


def test_the_check_catches_a_violation():
    for bad in ["const v = require('vscode');", 'import x from "vscode";', "vscode.window.showInformationMessage('x')"]:
        assert FORBIDDEN.search(_code(bad)), bad
    assert not FORBIDDEN.search(_code("// vscode.window is not used here\nconst a = 1;"))


def test_the_schemas_shipped_with_the_extension_are_the_package_ones():
    """vscode/schemas/ holds copies (the extension is packaged on its own): they must not drift."""
    root = LIB.parent.parent
    copies = sorted((root / "vscode" / "schemas").glob("*.json"))
    assert copies, "no schema in vscode/schemas/"
    for copy in copies:
        original = root / "spulse" / "schemas" / copy.name
        assert original.exists(), f"{copy.name} has no original in spulse/schemas/"
        assert copy.read_bytes() == original.read_bytes(), (
            f"vscode/schemas/{copy.name} differs from spulse/schemas/{copy.name}: "
            f"cp spulse/schemas/{copy.name} vscode/schemas/")
