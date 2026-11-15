import threading
import time

import numpy as np
import pytest

from spulse import frames
from spulse.tap import TapBuffer


# --- binary frames -------------------------------------------------------------------------------

def test_frame_round_trip_vector():
    data = np.arange(10, dtype=np.float32)
    msg = frames.encode("tap:x", frames.VECTOR, 7, 123456789012, 1.5e9, data)
    assert msg[:4] == b"SPV1" and (len(msg) - len("tap:x") - 3 - 32) == 40  # header 32 + id padded to 8 + 40 bytes
    out = frames.decode(msg)
    assert (out["id"], out["kind"], out["seq"], out["n"], out["frame"], out["time"]) == ("tap:x", 1, 7, 10, 123456789012, 1.5e9)
    assert np.array_equal(out["data"], data)


def test_frame_round_trip_complex_and_alignment():
    data = np.arange(8, dtype=np.float32)  # 4 samples, I and Q interleaved
    msg = frames.encode("tap:iq_raw", frames.COMPLEX_VECTOR, 1, 0, 0.0, data)
    out = frames.decode(msg)
    assert out["n"] == 4 and out["data"].size == 8
    start = len(msg) - 4 * 8
    assert start % 8 == 0  # the payload is aligned for a Float32Array


def test_frame_converts_integers_and_checks_input():
    out = frames.decode(frames.encode("tap:i", frames.VECTOR, 1, 0, 0.0, np.array([1, -2, 3], dtype=np.int32)))
    assert out["data"].tolist() == [1.0, -2.0, 3.0]
    with pytest.raises(ValueError):
        frames.encode("tap:i", frames.COMPLEX_VECTOR, 1, 0, 0.0, np.zeros(3, dtype=np.float32))
    with pytest.raises(ValueError):
        frames.decode(b"nope" * 20)
    good = frames.encode("tap:i", frames.VECTOR, 1, 0, 0.0, np.zeros(3, dtype=np.float32))
    with pytest.raises(ValueError):
        frames.decode(good[:-1])


# --- ring buffer ---------------------------------------------------------------------------------

def test_buffer_returns_the_latest_frame_once():
    b = TapBuffer(8)
    assert b.take() is None
    b.write(np.arange(4, dtype=np.int32), 0, 1.0)
    b.write(np.arange(4, dtype=np.int32) + 10, 1, 2.0)
    frame, when, data = b.take()
    assert (frame, when) == (1, 2.0) and data.tolist() == [10, 11, 12, 13]
    assert b.take() is None


def test_buffer_truncates_to_max_elmts():
    b = TapBuffer(4)
    b.write(np.arange(10, dtype=np.float32), 0, 0.0)
    assert b.take()[2].tolist() == [0, 1, 2, 3]


def test_buffer_never_returns_a_torn_frame():
    """The writer fills every frame with one value; a reader must never see two values in a frame."""
    b = TapBuffer(4096)
    stop = threading.Event()

    def writer():
        i = 0
        frame = np.empty(4096, dtype=np.float32)
        while not stop.is_set():
            frame.fill(i)
            b.write(frame, i, 0.0)
            i += 1

    t = threading.Thread(target=writer)
    t.start()
    seen = torn = 0
    end = time.time() + 1.0
    try:
        while time.time() < end:
            got = b.take()
            if got is None:
                continue
            seen += 1
            if len(np.unique(got[2])) != 1:
                torn += 1
    finally:
        stop.set()
        t.join()
    assert seen > 100 and torn == 0


def test_buffer_survives_bursts_of_writes():
    """The sequence writes a batch of frames at once, then sleeps: nearly every read must return a frame, and
    none may be torn. (A guard on the burst behavior: it also passes with a smaller buffer, which loses some reads.)"""
    b = TapBuffer(2048)
    stop = threading.Event()

    def writer():
        i = 0
        frame = np.empty(2048, dtype=np.float32)
        while not stop.is_set():
            for _ in range(8):             # a burst: 8 captures in a row
                frame.fill(i)
                b.write(frame, i, 0.0)
                i += 1
            time.sleep(0.005)

    t = threading.Thread(target=writer)
    t.start()
    seen = torn = 0
    end = time.time() + 1.5
    try:
        while time.time() < end:
            got = b.take()
            if got is not None:
                seen += 1
                torn += len(np.unique(got[2])) != 1
            time.sleep(0.01)               # the reader runs about 100 times a second
    finally:
        stop.set()
        t.join()
    assert torn == 0
    assert seen > 100                       # nearly every read returns a frame
