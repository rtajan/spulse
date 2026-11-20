import pytest


@pytest.fixture(autouse=True)
def session_file(tmp_path, monkeypatch):
    """Monitors started by the tests write their session file in a temporary folder, not in the repository."""
    f = tmp_path / "session" / "session.json"
    monkeypatch.setenv("SPULSE_SESSION_FILE", str(f))
    return f
