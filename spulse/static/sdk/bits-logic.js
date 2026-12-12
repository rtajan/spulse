// Bits of a frame and the fields read from them: the logic of the bit viewer, without the page.

/** The bits of ``data[start:end]``: 1 where a value is above ``threshold`` (swapped if ``invert``). */
export function toBits(data, start, end, threshold = 0.5, invert = false) {
  const bits = [];
  for (let i = start; i < end; i++) bits.push((data[i] > threshold) !== invert ? 1 : 0);
  return bits;
}

/** Decodes the value of a field from its bits (most significant first). */
export function fieldValue(bits, start, len) {
  let v = 0n;
  for (let i = start; i < start + len && i < bits.length; i++) v = (v << 1n) | BigInt(bits[i]);
  return v;
}

/** The text of a field: hex, dec, bin, or text of 6-bit (ADS-B) or 8-bit (ASCII) characters. */
export function fieldText(bits, f) {
  const v = fieldValue(bits, f.start, f.len);
  switch (f.format || "hex") {
    case "dec": return v.toString(10);
    case "bin": return v.toString(2).padStart(f.len, "0");
    case "char6": case "ascii": {
      const w = f.format === "char6" ? 6 : 8, set = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ##### ###############0123456789######";
      let s = "";
      for (let k = 0; k + w <= f.len; k += w) {
        const c = Number(fieldValue(bits, f.start + k, w));
        s += w === 6 ? set[c] : (c >= 32 && c < 127 ? String.fromCharCode(c) : "·");
      }
      return s;
    }
    default: return "0x" + v.toString(16).toUpperCase().padStart(Math.ceil(f.len / 4), "0");
  }
}
