import pytest

from spulse.sources import SourceRegistry


def test_publish_and_latest():
    r = SourceRegistry()
    r.add("scalar:x", "scalar", unit="Hz")
    assert r.latest("scalar:x") is None
    r.publish("scalar:x", 1.5)
    r.publish("scalar:x", 2.5)
    assert r.latest("scalar:x") == (2, 2.5)
    assert r.describe() == [{"id": "scalar:x", "type": "scalar", "unit": "Hz"}]


def test_unknown_type_and_duplicate():
    r = SourceRegistry()
    with pytest.raises(ValueError):
        r.add("a", "nope")
    r.add("a", "scalar")
    with pytest.raises(ValueError):
        r.add("a", "scalar")


def test_listeners():
    r = SourceRegistry()
    r.add("a", "scalar")
    got = []
    r.listen(lambda *a: got.append(a))
    r.publish("a", 3)
    assert got == [("a", 1, 3)]
