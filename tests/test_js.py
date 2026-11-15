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


@pytest.mark.skipif(not Path(JSC).exists(), reason="jsc (JavaScriptCore) not available")
def test_binary_frames_python_to_javascript():
    """A frame encoded by spulse/frames.py is decoded by sdk/frames.js."""
    import numpy as np
    from spulse import frames
    vec = frames.encode("tap:x", frames.VECTOR, 7, 123456789012, 1.5e9, np.arange(5, dtype=np.float32)).hex()
    cpx = frames.encode("tap:iq_raw", frames.COMPLEX_VECTOR, 1, 0, 0.0, np.arange(6, dtype=np.float32)).hex()
    r = subprocess.run([JSC, "-m", str(HERE / "js" / "frames_test.mjs"), "--", vec, cpx], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout
