import { Widget } from "../sdk/widget.js";
import { setupCanvas, themeColors } from "../sdk/plot.js";

/**
 * Base of the signal widgets that draw on a canvas: it keeps the canvas at the size of the
 * widget, and calls `draw(ctx, width, height, colors)` on every render with the latest frame
 * in `this.frame`.
 */
export class CanvasWidget extends Widget {
  /** The source roles of the signal widgets: one vector or complex_vector. */
  onMount() {
    this.body.style.overflow = "hidden";
    this.canvas = document.createElement("canvas");
    this.canvas.style.display = "block";
    this.body.appendChild(this.canvas);
    this.size = { w: 0, h: 0 };
    this.start();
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
    this.frame = frame;
    this.newFrame(frame);
    this.requestRender();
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
      this.ctx.fillText(this.bindings.source ? "waiting for a frame…" : "no source", 12, 20);
      return;
    }
    this.draw(this.ctx, w, h, colors);
  }

  draw(ctx, w, h, colors) {}
}

export const SIGNAL_SOURCES = ["vector", "complex_vector"];
