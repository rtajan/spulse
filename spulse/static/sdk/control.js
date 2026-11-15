/*
 * Behavior shared by the control widgets (slider, field, toggle, select, button).
 *
 * A control has a value on the server and a value shown to the user; they differ while
 * the user acts. The tracker keeps them consistent:
 *   - one request at a time; while one is pending only the latest value is kept;
 *   - values pushed by the server are ignored while the user holds the widget, while a
 *     request is pending, and for `holdMs` after the last action, so the widget does not
 *     jump back under the user's hand;
 *   - the server may align the value (bounds, step): the applied value is shown once the
 *     widget is at rest;
 *   - a refusal is kept in `error` and the widget goes back to the value really applied.
 */
export class ControlTracker {
  /**
   * @param send     function(value) -> Promise of the value applied by the server
   * @param onChange called whenever `shown`, `busy` or `error` change
   * @param holdMs   quiet time after a user action during which server values are ignored
   * @param now      clock, replaceable in tests
   */
  constructor({ send, onChange = () => {}, holdMs = 2500, now = () => Date.now() }) {
    this._send = send;
    this.onChange = onChange;
    this.holdMs = holdMs;
    this._now = now;
    this.shown = undefined;   // value displayed
    this.sent = undefined;    // last value handed to the server (or received from it)
    this.error = "";
    this.held = false;        // the user holds the widget (slider being dragged)
    this.sending = false;
    this._queued = null;
    this._touched = 0;
  }

  get busy() { return this.held || this.sending; }

  _free() {
    return !this.held && !this.sending && this._queued === null && this._now() - this._touched > this.holdMs;
  }

  /** A value pushed by the server. */
  incoming(value) {
    if (this.shown === undefined || (this._free() && value !== this.sent)) {
      this.shown = this.sent = value;
      this.onChange();
    }
  }

  hold() { this.held = true; this._touched = this._now(); this.onChange(); }

  release() {
    if (!this.held) return;
    this.held = false;
    this._touched = this._now();
    this.commit();
    this.onChange();
  }

  /** The user chose `value`; `send` false only moves the display (a slider being dragged on a non-live control). */
  user(value, send = true) {
    this.shown = value;
    this._touched = this._now();
    if (send) this.commit();
    this.onChange();
  }

  /** Hand the displayed value to the server if it is not already there. */
  commit() {
    if (this.shown !== this.sent) this._request(this.shown);
  }

  async _request(value) {
    if (this.sending) { this._queued = value; return; }
    this.sending = true;
    this.sent = value;
    this.onChange();
    try {
      const applied = await this._send(value);
      this.error = "";
      if (applied !== undefined && !this.held && this._queued === null && this.shown === value) {
        this.shown = this.sent = applied;
      }
    } catch (e) {
      this.error = e && e.message || String(e);
      this._touched = 0;  // the next server value puts the widget back on what is really applied
    }
    this.sending = false;
    const next = this._queued;
    this._queued = null;
    if (next !== null && next !== this.sent) this._request(next);
    else this.onChange();
  }
}
