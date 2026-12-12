import socket

import pytest


def free_port():
    """A TCP port nobody listens on, chosen by the system. A random port in a range met one already taken on a CI
    runner (Address already in use): the system gives a port out of its ephemeral range, and not the same twice in a
    row."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(autouse=True)
def session_file(tmp_path, monkeypatch):
    """Monitors started by the tests write their session file in a temporary folder, not in the repository."""
    f = tmp_path / "session" / "session.json"
    monkeypatch.setenv("SPULSE_SESSION_FILE", str(f))
    return f
