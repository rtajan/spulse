import { Widget } from "../sdk/widget.js";
import { setupCanvas, themeColors } from "../sdk/plot.js";
import { zoomRange, panRange, isFull, valueAt, pixelsToUnits, wheelFactor, fitInside } from "../sdk/view.js";

/**
 * Base of the signal widgets that draw on a canvas: it keeps the canvas at the size of the
 * widget, and calls `draw(ctx, width, height, colors)` on every render with the latest frame
 * in `this.frame`.
 *
 * Zoom and pan: the wheel zooms around the pointer (Shift: vertical axis only, Ctrl or pinch: both), a drag pans,
 * a double-click or the key 0 goes back to the automatic view, the arrows pan and + / - zoom. A widget that draws a
 * plot describes it in `this.plot = {box, xr, yr, xlim, ylim, equal, yDown}` (the pixel box, the ranges shown, the limits
 * of the data, equal axes, value growing downwards) and draws with `this.axisRange("x", full, limits)` for its ranges.
 */
export class CanvasWidget extends Widget {
  /** The source roles of the signal widgets: one vector or complex_vector. */
  onMount() {
    this.body.style.overflow = "hidden";
    this.canvas = document.createElement("canvas");
    this.canvas.style.display = "block";
    this.body.appendChild(this.canvas);
    this.size = { w: 0, h: 0 };
    this.view = { x: null, y: null };   // null: automatic
    this.plot = null;
    this.interact();
    this.start();
  }

  /** The range of an axis: the zoomed one if there is one (kept inside `limits`), else `full`. */
  axisRange(axis, full, limits = null) {
    const v = this.view[axis];
    return v ? fitInside(v, limits) : full;
  }

  inBox(p) {
    const b = this.plot && this.plot.box;
    return !!b && p.x >= b.x && p.x <= b.x + b.w && p.y >= b.y && p.y <= b.y + b.h;
  }

  /** Zoom `axes` ("x", "y" or "xy") by `factor` (< 1 zooms in) around the pixel `p`. */
  zoomAt(axes, p, factor) {
    const pl = this.plot;
    if (!pl) return;
    for (const a of axes) {
      const range = pl[a + "r"], lim = pl[a + "lim"] || null;
      const anchor = a === "x" ? valueAt(range, p.x, pl.box.x, pl.box.w)
        : valueAt(range, p.y, pl.box.y, pl.box.h, !pl.yDown);
      const minSpan = ((lim ? lim[1] - lim[0] : range[1] - range[0]) || 1) * 1e-3;
      const next = zoomRange(range, anchor, factor, lim, minSpan);
      this.view[a] = lim && isFull(next, lim) ? null : next;
    }
    this.redrawNow();
  }

  /** Pan by a move of the pointer of (dx, dy) pixels: the plot follows the pointer. */
  panBy(dx, dy) {
    const pl = this.plot;
    if (!pl) return;
    const { box } = pl;
    // an axis that does not move is left alone: a horizontal drag must not freeze the automatic vertical scale
    if (dx) {
      this.view.x = panRange(pl.xr, pixelsToUnits(pl.xr, dx, box.w), pl.xlim || null);
      if (pl.xlim && isFull(this.view.x, pl.xlim)) this.view.x = null;
    }
    if (dy) {
      this.view.y = panRange(pl.yr, pixelsToUnits(pl.yr, dy, box.h) * (pl.yDown ? 1 : -1), pl.ylim || null);
      if (pl.ylim && isFull(this.view.y, pl.ylim)) this.view.y = null;
    }
    this.redrawNow();
  }

  /** Draw now rather than on the next frame: wheel and key events can come several times per frame, and each must start from the range on screen. */
  redrawNow() {
    this._guard(() => this.render());
  }

  resetView() {
    this.view = { x: null, y: null };
    this.redrawNow();
  }

  interact() {
    const c = this.canvas;
    c.tabIndex = 0;
    c.style.touchAction = "none";
    c.style.cursor = "grab";
    c.style.outline = "none";
    c.setAttribute("role", "img");
    c.setAttribute("aria-label", "Plot. Mouse wheel zooms, dragging pans, double-click resets. Keys: arrows pan, plus and minus zoom, 0 resets.");
    const pos = e => { const r = c.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    const axesFor = e => (this.plot.equal || e.ctrlKey ? "xy" : e.shiftKey ? "y" : "x");
    c.addEventListener("wheel", e => {
      const p = pos(e);
      if (!this.inBox(p)) return;
      e.preventDefault();  // zooming the plot, not scrolling the page
      this.zoomAt(axesFor(e), p, wheelFactor(e.deltaY || e.deltaX, e.deltaMode));
    }, { passive: false });
    const pointers = new Map();
    let pinch = null;
    const moved = { x: 0, y: 0 };   // distance dragged along each axis since the press: small jitters do not count
    const distance = () => { const [a, b] = [...pointers.values()]; return Math.hypot(a.x - b.x, a.y - b.y) || 1; };
    c.addEventListener("pointerdown", e => {
      const p = pos(e);
      if (!this.inBox(p)) return;
      c.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, p);
      moved.x = moved.y = 0;
      c.style.cursor = "grabbing";
      pinch = pointers.size === 2 ? distance() : null;
    });
    c.addEventListener("pointermove", e => {
      if (!pointers.has(e.pointerId)) return;
      const p = pos(e), prev = pointers.get(e.pointerId);
      pointers.set(e.pointerId, p);
      if (pointers.size === 1) {
        moved.x += Math.abs(p.x - prev.x); moved.y += Math.abs(p.y - prev.y);
        this.panBy(moved.x > 4 ? p.x - prev.x : 0, moved.y > 4 ? p.y - prev.y : 0);
      }
      else if (pointers.size === 2 && pinch) {
        const d = distance(), [a, b] = [...pointers.values()];
        this.zoomAt(this.plot.equal ? "xy" : "x", { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }, pinch / d);
        pinch = d;
      }
    });
    const end = e => { pointers.delete(e.pointerId); pinch = null; if (!pointers.size) c.style.cursor = "grab"; };
    c.addEventListener("pointerup", end);
    c.addEventListener("pointercancel", end);
    c.addEventListener("dblclick", e => { if (this.inBox(pos(e))) this.resetView(); });
    c.addEventListener("keydown", e => {
      const pl = this.plot;
      if (!pl) return;
      const centre = { x: pl.box.x + pl.box.w / 2, y: pl.box.y + pl.box.h / 2 };
      const stepX = pl.box.w * 0.1, stepY = pl.box.h * 0.1;
      const keys = {
        ArrowLeft: () => this.panBy(stepX, 0), ArrowRight: () => this.panBy(-stepX, 0),
        ArrowUp: () => this.panBy(0, stepY), ArrowDown: () => this.panBy(0, -stepY),
        "+": () => this.zoomAt("x" + (pl.equal ? "y" : ""), centre, 0.8), "=": () => this.zoomAt("x" + (pl.equal ? "y" : ""), centre, 0.8),
        "-": () => this.zoomAt("x" + (pl.equal ? "y" : ""), centre, 1.25), "0": () => this.resetView(), Home: () => this.resetView(),
      };
      if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
    });
  }

  start() {}

  onResize(w, h) {
    this.size = { w, h };
    this.ctx = w > 0 && h > 0 ? setupCanvas(this.canvas, w, h) : null;
    this.resized();
    this.requestRender();
  }

  resized() {}

  onData(frame) {
    this.throttled(frame, f => {
      this.frame = f;
      this.newFrame(f);
      this.requestRender();
    });
  }

  newFrame(frame) {}

  render() {
    if (!this.ctx) return;
    const { w, h } = this.size;
    this.ctx.clearRect(0, 0, w, h);
    const colors = themeColors(this);
    if (!this.frame) {
      this.ctx.fillStyle = colors.muted;
      this.ctx.font = "12px system-ui, sans-serif";
      this.ctx.fillText(Object.keys(this.bindings).length ? "waiting for a frame…" : "no source", 12, 20);
      return;
    }
    this.plot = null;
    this.draw(this.ctx, w, h, colors);
    if ((this.view.x || this.view.y) && this.plot) {  // say that the view is not the automatic one
      const { box } = this.plot;
      this.ctx.save();
      this.ctx.font = "10px system-ui, sans-serif";
      this.ctx.textAlign = "left"; this.ctx.textBaseline = "bottom";
      this.ctx.fillStyle = colors.accent;
      this.ctx.fillText("zoomed · double-click to reset", box.x + 6, box.y + box.h - 5);
      this.ctx.restore();
    }
  }

  draw(ctx, w, h, colors) {}
}

export const SIGNAL_SOURCES = ["vector", "complex_vector"];

/**
 * Refresh period of a signal widget, in ms; the settings panel shows it as a slider on a log scale (0: every frame). No default on
 * purpose: a widget that does not say follows `page.refresh`, and an explicit 0 means every frame whatever the page says.
 */
export const REFRESH_PROP = {
  type: "integer", minimum: 0, maximum: 5000, "x-scale": "log", "x-logMin": 20, "x-auto": "page",
  description: "Refresh period in ms: at most one redraw per period (0: on every received frame). Left out, the widget follows page.refresh. The server does not send more often.",
};
