"""Logic of the SDK (spulse/static/sdk/*.js), run with JavaScriptCore, the JS engine of macOS."""
import shutil
import subprocess
from pathlib import Path

import pytest

JSC = shutil.which("jsc") or "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
HERE = Path(__file__).parent


@pytest.mark.skipif(not Path(JSC).exists(), reason="jsc (JavaScriptCore) not available")
@pytest.mark.parametrize("name", ["logic_test.mjs", "control_test.mjs"])
def test_sdk_logic(name):
    r = subprocess.run([JSC, "-m", str(HERE / "js" / name)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout
