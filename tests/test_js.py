"""Logic of the SDK (spulse/static/sdk/*.js), run with JavaScriptCore, the JS engine of macOS."""
import shutil
import subprocess
from pathlib import Path

import pytest

JSC = shutil.which("jsc") or "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
HERE = Path(__file__).parent


@pytest.mark.skipif(not Path(JSC).exists(), reason="jsc (JavaScriptCore) not available")
@pytest.mark.parametrize("name", ["logic_test.mjs", "control_test.mjs", "inspector_test.mjs", "view_test.mjs", "usage_test.mjs", "summary_test.mjs", "explorer_test.mjs", "stats_test.mjs", "arrange_test.mjs", "analysis_test.mjs", "bits_test.mjs", "table_test.mjs", "flow_test.mjs"])
def test_sdk_logic(name):
    r = subprocess.run([JSC, "-m", str(HERE / "js" / name)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout


NODE = shutil.which("node")


@pytest.mark.skipif(Path(JSC).exists() or not NODE, reason="run with jsc above, or node is not available")
@pytest.mark.parametrize("name", ["logic_test.mjs", "inspector_test.mjs", "usage_test.mjs", "summary_test.mjs", "explorer_test.mjs", "stats_test.mjs", "arrange_test.mjs", "analysis_test.mjs", "bits_test.mjs", "table_test.mjs", "flow_test.mjs"])
def test_sdk_logic_with_node(name):
    """Same tests where JavaScriptCore is missing (Linux), with Node.js and print() mapped to console.log."""
    url = (HERE / "js" / name).as_uri()
    r = subprocess.run([NODE, "-e", f"globalThis.print = console.log; import({url!r})"], capture_output=True, text=True, timeout=60)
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


@pytest.mark.skipif(not Path(JSC).exists(), reason="jsc (JavaScriptCore) not available")
def test_dsp_against_numpy():
    """The FFT, windows and power spectrum of sdk/dsp.js agree with numpy."""
    import json

    import numpy as np
    rng = np.random.default_rng(7)
    cases = {"fft": [], "windows": {}, "spectra": []}
    for n in (2, 8, 64, 1024):
        x = rng.standard_normal(n) + 1j * rng.standard_normal(n)
        y = np.fft.fft(x)
        cases["fft"].append({"re": x.real.tolist(), "im": x.imag.tolist(), "out_re": y.real.tolist(), "out_im": y.imag.tolist()})
    def periodic(name, n):  # numpy builds symmetric windows: n + 1 points without the last one are the periodic window
        return {"rect": lambda m: np.ones(m), "hann": np.hanning, "hamming": np.hamming, "blackman": np.blackman}[name](n + 1)[:n] \
            if name != "rect" else np.ones(n)

    for name in ("rect", "hann", "hamming", "blackman"):
        cases["windows"][name] = periodic(name, 64).tolist()

    def spectrum(name, data, complex_, nfft, window):
        w = periodic(window, nfft)
        if complex_:
            z = data[0::2] + 1j * data[1::2]
            z = np.pad(z[:nfft], (0, max(0, nfft - len(z[:nfft]))))
            p = np.abs(np.fft.fftshift(np.fft.fft(z * w))) ** 2 / np.sum(w) ** 2
        else:
            r = np.pad(data[:nfft], (0, max(0, nfft - len(data[:nfft]))))
            p = (np.abs(np.fft.fft(r * w)) ** 2 / np.sum(w) ** 2)[: nfft // 2 + 1]
        return {"name": name, "data": data.tolist(), "complex": complex_, "nfft": nfft, "window": window,
                "power": p.tolist(), "db": (10 * np.log10(p + 1e-20)).tolist(), "peak": int(np.argmax(p))}

    n = np.arange(256)
    tone = np.exp(2j * np.pi * 0.125 * n) + 0.05 * (rng.standard_normal(256) + 1j * rng.standard_normal(256))
    iq = np.empty(512, dtype=np.float32)
    iq[0::2], iq[1::2] = tone.real, tone.imag
    cases["spectra"].append(spectrum("complex hann", iq, True, 256, "hann"))
    cases["spectra"].append(spectrum("complex rect, zero-padded", iq[:200], True, 256, "rect"))
    cases["spectra"].append(spectrum("complex blackman", iq, True, 128, "blackman"))
    real = np.cos(2 * np.pi * 0.2 * n).astype(np.float32)
    cases["spectra"].append(spectrum("real hamming", real, False, 256, "hamming"))
    r = subprocess.run([JSC, "-m", str(HERE / "js" / "dsp_test.mjs"), "--", json.dumps(cases)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout


@pytest.mark.skipif(not Path(JSC).exists(), reason="jsc (JavaScriptCore) not available")
def test_vscode_debug_adapter():
    """The DAP adapter of the VS Code extension (vscode/lib/adapter.js) against a fake monitor."""
    r = subprocess.run([JSC, str(HERE.parent / "vscode" / "lib" / "adapter.js"), str(HERE / "js" / "adapter_test.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout


@pytest.mark.skipif(not NODE, reason="node is not available")
def test_vscode_decisions_with_node():
    """vscode/lib/decide.js (interpreter, page URL, panel HTML, status bar): pure decisions, no editor."""
    r = subprocess.run([NODE, str(HERE / "js" / "decide_test.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout


@pytest.mark.skipif(not NODE, reason="node is not available")
def test_vscode_tree_with_node():
    """vscode/lib/tree.js (tasks by share of time, breakpoints, probes): pure logic, no editor."""
    r = subprocess.run([NODE, str(HERE / "js" / "tree_test.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout


@pytest.mark.skipif(not NODE, reason="node is not available")
def test_vscode_host_with_node():
    """vscode/lib/host.js (HTTP client, session file, launch and stop of a process) against a fake `spulse run`."""
    r = subprocess.run([NODE, str(HERE / "js" / "host_test.js")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert "all passed" in r.stdout
