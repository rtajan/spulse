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
      this.ctx.fillText(this.bindings.source ? "waiting for a frame…" : "no source", 12, 20);
      return;
    }
    this.draw(this.ctx, w, h, colors);
  }

  draw(ctx, w, h, colors) {}
}

export const SIGNAL_SOURCES = ["vector", "complex_vector"];

/** Refresh period of a signal widget, in ms; the settings panel shows it as a slider on a log scale (0: every frame). */
export const REFRESH_PROP = {
  type: "integer", minimum: 0, maximum: 5000, default: 0, "x-scale": "log", "x-logMin": 20,
  description: "Période de rafraîchissement, en ms : au plus un affichage par période (0 : à chaque trame reçue). Le serveur n'envoie pas plus souvent.",
};
