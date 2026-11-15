"""Binary frames of the sources of type ``vector`` and ``complex_vector``.

One WebSocket binary message (or one HTTP body) carries one frame. Little-endian::

    offset  size  field
    0       4     magic "SPV1"
    4       1     kind: 1 vector, 2 complex_vector
    5       1     flags (0)
    6       2     length of the source id, in bytes
    8       4     seq: number of frames published by the tap
    12      4     n: elements (vector) or complex samples (complex_vector)
    16      8     frame: index of the captured frame in the stream of the socket
    24      8     time: unix time of the capture, float64
    32      L     source id, UTF-8, zero-padded to a multiple of 8
    32+pad  4*m   payload: float32, m = n (vector) or 2 n (complex_vector, I then Q interleaved)

The payload is always float32: integer sockets are converted (exact up to 2^24).
The header size is a multiple of 8, so the payload is aligned for a ``Float32Array``.
"""

import struct

import numpy as np

MAGIC = b"SPV1"
VECTOR, COMPLEX_VECTOR = 1, 2
_HEAD = struct.Struct("<4sBBHIIQd")  # 32 bytes


def encode(source_id, kind, seq, frame, time, data):
    """Encode a float32 array (``n`` elements, or ``2 n`` interleaved for a complex vector)."""
    data = np.ascontiguousarray(data, dtype="<f4")
    if kind not in (VECTOR, COMPLEX_VECTOR):
        raise ValueError(f"unknown kind {kind}")
    if kind == COMPLEX_VECTOR and data.size % 2:
        raise ValueError("a complex vector has an even number of floats")
    n = data.size // 2 if kind == COMPLEX_VECTOR else data.size
    sid = source_id.encode("utf-8")
    pad = -len(sid) % 8
    head = _HEAD.pack(MAGIC, kind, 0, len(sid), seq & 0xFFFFFFFF, n, frame, time)
    return head + sid + b"\0" * pad + data.tobytes()


def decode(buf):
    """Return ``{id, kind, seq, n, frame, time, data}`` (data: float32 array, view on ``buf``)."""
    if len(buf) < _HEAD.size:
        raise ValueError("frame too short")
    magic, kind, _flags, idlen, seq, n, frame, time = _HEAD.unpack_from(buf, 0)
    if magic != MAGIC:
        raise ValueError("bad magic")
    if kind not in (VECTOR, COMPLEX_VECTOR):
        raise ValueError(f"unknown kind {kind}")
    start = _HEAD.size + idlen + (-idlen % 8)
    count = 2 * n if kind == COMPLEX_VECTOR else n
    if len(buf) != start + 4 * count:
        raise ValueError("frame length does not match its header")
    sid = bytes(buf[_HEAD.size:_HEAD.size + idlen]).decode("utf-8")
    data = np.frombuffer(buf, dtype="<f4", count=count, offset=start)
    return {"id": sid, "kind": kind, "seq": seq, "n": n, "frame": frame, "time": time, "data": data}
