"""spulse.Table: objects updated by key, published whole when they change."""
import threading

import pytest

from spulse import Table


def test_update_keeps_the_other_fields_and_counts():
    t = Table("aircraft", columns=["call", ("alt", "Altitude", "ft")], key="ICAO")
    t.update("4CA812", call="NSZ3406")
    t.update("4CA812", alt=36000)
    t.update(0x39DE47, alt=1200)
    v = t.value()
    assert v["key"] == "ICAO" and v["total"] == 2
    assert v["columns"][1] == {"name": "alt", "label": "Altitude", "unit": "ft"}
    rows = {r["key"]: r for r in v["rows"]}
    assert rows["4CA812"]["fields"] == {"call": "NSZ3406", "alt": 36000} and rows["4CA812"]["n"] == 2
    assert "3792455" in rows                       # keys are text
    assert v["rows"][0]["key"] == "3792455"        # the most recently updated first


def test_published_only_when_changed_and_rows_expire():
    t = Table("x", expire=10)
    assert t.value() is not None and t.value() is None
    t.update("a", v=1)
    now = t.rows()[0]["t"]
    assert t.value(now) is not None and t.value(now + 5) is None
    v = t.value(now + 11)
    assert v is not None and v["rows"] == [] and v["total"] == 1


def test_oldest_rows_go_past_max_rows_and_bad_arguments():
    t = Table("x", max_rows=2)
    for k in "abc":
        t.update(k)
    assert sorted(r["key"] for r in t.rows()) == ["b", "c"]
    t.remove("b"); t.remove("nope")
    assert [r["key"] for r in t.rows()] == ["c"]
    for bad in (dict(name="bad name"), dict(name="x", expire=0), dict(name="x", max_rows=0)):
        with pytest.raises(ValueError):
            Table(**bad)


def test_updates_from_several_threads():
    t = Table("x")
    def work(i):
        for j in range(1000):
            t.update(j % 50, **{f"f{i}": j})
    th = [threading.Thread(target=work, args=(i,)) for i in range(4)]
    for x in th: x.start()
    for x in th: x.join()
    rows = t.rows()
    assert len(rows) == 50 and sum(r["n"] for r in rows) == 4000
