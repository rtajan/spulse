/*
 * Binary frames of the vector and complex_vector sources (format: spulse/frames.py).
 * Little-endian: 32-byte header, source id padded to 8 bytes, float32 payload.
 */
export const VECTOR = 1, COMPLEX_VECTOR = 2;
const MAGIC = [0x53, 0x50, 0x56, 0x31];  // "SPV1"

/**
 * Decode one frame. Returns `{id, kind, seq, n, frame, time, data}` where `data` is a
 * Float32Array on the buffer (n values, or 2 n interleaved I, Q for a complex vector).
 * Throws on a malformed frame.
 */
export function decodeFrame(buffer) {
  if (buffer.byteLength < 32) throw new Error("frame too short");
  const bytes = new Uint8Array(buffer);
  for (let i = 0; i < 4; i++) if (bytes[i] !== MAGIC[i]) throw new Error("bad magic");
  const view = new DataView(buffer);
  const kind = view.getUint8(4);
  if (kind !== VECTOR && kind !== COMPLEX_VECTOR) throw new Error("unknown kind " + kind);
  const idLen = view.getUint16(6, true);
  const seq = view.getUint32(8, true);
  const n = view.getUint32(12, true);
  const frame = Number(view.getBigUint64(16, true));
  const time = view.getFloat64(24, true);
  const start = 32 + idLen + ((8 - idLen % 8) % 8);
  const count = kind === COMPLEX_VECTOR ? 2 * n : n;
  if (buffer.byteLength !== start + 4 * count) throw new Error("frame length does not match its header");
  const id = String.fromCharCode(...bytes.subarray(32, 32 + idLen));  // source ids are ASCII (letters, digits, `:_.-`)
  return { id, kind, seq, n, frame, time, data: new Float32Array(buffer, start, count) };
}

/** One line describing a decoded frame (min, max, first values), for the raw view of a source. */
export function describeFrame(f) {
  let lo = Infinity, hi = -Infinity;
  for (const v of f.data) { if (v < lo) lo = v; if (v > hi) hi = v; }
  const head = Array.from(f.data.subarray(0, 8), v => +v.toPrecision(5)).join(", ");
  const unit = f.kind === COMPLEX_VECTOR ? "complex samples" : "elements";
  return `${f.n} ${unit}, frame #${f.frame}, min ${+lo.toPrecision(5)}, max ${+hi.toPrecision(5)}\n[${head}${f.data.length > 8 ? ", …" : ""}]`;
}
