"""object-table and map: objects updated by key, in a table and on a map with their tracks.

    .venv/bin/python examples/widgets/tracks.py

Six objects fly circles around a base. The script updates a row of a ``spulse.Table`` per object (its name is the key);
the table shows them, the rows just updated highlighted; the map places those that have a position, with their recent
track, their heading as an arrow and rings every 10 km around the base. One object has no position: it is in the table,
not on the map. An object no longer updated leaves after ``expire`` seconds. Click a column of the table to sort on it.
"""
import math
import threading
import time

import spulse
from _common import port, source

source("Idle", lambda out: out.fill(0))
BASE = (45.0, 1.0)   # lat, lon of the base, the center of the map

LAYOUT = {"version": 1, "widgets": [
    {"id": "map", "type": "map", "source": "records:objects", "x": 0, "y": 0, "w": 7, "h": 12,
     "props": {"receiver": list(BASE), "rings": 10, "label": "name", "heading": "heading", "track": 80}},
    {"id": "table", "type": "object-table", "source": "records:objects", "x": 7, "y": 0, "w": 5, "h": 12,
     "props": {"sort": "key", "stale": 5}},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT)
objects = pulse.table("objects", key="Id", expire=30, columns=[
    ("name", "Name"), ("alt", "Altitude", "m"), ("speed", "Speed", "km/h"), ("heading", "Heading", "°"), "lat", "lon"])


def fly():
    t0 = time.time()
    while True:
        t = time.time() - t0
        for i in range(6):
            r, w = 6 + 5 * i, (0.05 - 0.006 * i) * (1 if i % 2 else -1)   # radius in km, turn rate in rad/s
            a = w * t + i
            fields = {"name": f"obj-{i}", "alt": 300 + 150 * i, "speed": round(abs(w) * r * 3600)}
            if i < 5:   # the last one sends no position
                fields.update(lat=BASE[0] + r * math.sin(a) / 111.19,
                              lon=BASE[1] + r * math.cos(a) / (111.19 * math.cos(math.radians(BASE[0]))),
                              heading=round(math.degrees(math.atan2(-math.sin(a) * w, math.cos(a) * w)) % 360))
            objects.update(f"{0xA0 + i:02X}", **fields)
        time.sleep(0.5)


threading.Thread(target=fly, daemon=True).start()
pulse.run(n=10, sleep=0.05)
