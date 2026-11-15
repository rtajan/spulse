/*
 * Base class of every widget. A widget extends it, declares `static manifest`, and
 * implements `onData` and `render`; the base class handles the frame, the source
 * subscriptions, rendering on the next animation frame, resizing and errors.
 *
 *   import { Widget, registerWidget } from "/spulse/sdk/widget.js";
 *   class MyWidget extends Widget {
 *     static manifest = { type: "my-widget", label: "Mine", accepts: ["scalar"] };
 *     onData(value) { this.value = value; this.requestRender(); }
 *     render() { this.body.textContent = this.value; }
 *   }
 *   registerWidget(MyWidget);
 */
import { checkManifest } from "./logic.js";

const CSS = `
spulse-dashboard{display:grid;box-sizing:border-box;padding:8px}
.spulse-widget{position:relative;display:flex;flex-direction:column;min-width:0;min-height:0;overflow:hidden;
  background:var(--sp-panel);color:var(--sp-text);border:1px solid var(--sp-line);border-radius:10px;
  font:13px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.spulse-widget .sp-head{display:flex;align-items:center;gap:8px;padding:6px 10px;border-bottom:1px solid var(--sp-line);
  font-weight:600;font-size:12px;color:var(--sp-muted)}
.spulse-widget .sp-head:empty{display:none}
.spulse-widget .sp-body{flex:1;min-height:0;position:relative;overflow:auto}
.spulse-widget .sp-err{padding:8px 10px;font-size:12px;color:var(--sp-bad);background:var(--sp-bad-bg);
  border-top:1px solid var(--sp-line);white-space:pre-wrap}
.spulse-widget .sp-err[hidden]{display:none}
.spulse-widget .sp-gear{position:absolute;top:4px;right:4px;z-index:2;width:24px;height:24px;padding:0;border:0;border-radius:6px;
  display:grid;place-items:center;background:var(--sp-panel);color:var(--sp-muted);cursor:pointer;opacity:0}
.spulse-widget:hover .sp-gear,.spulse-widget:focus-within .sp-gear,.spulse-widget .sp-gear:focus-visible{opacity:.9}
@media (hover:none){.spulse-widget .sp-gear{opacity:.6}}
.spulse-widget .sp-gear:hover{color:var(--sp-text);background:var(--sp-panel-2)}
.spulse-widget .sp-gear svg{width:15px;height:15px;fill:currentColor}
`;

function injectCSS() {
  if (document.getElementById("spulse-sdk-css")) return;
  const s = document.createElement("style");
  s.id = "spulse-sdk-css";
  s.textContent = CSS;
  document.head.appendChild(s);
}

const registry = new Map();

/** Register a widget class under `spulse-<type>`. Throws if its manifest is unusable. */
export function registerWidget(cls) {
  const errors = checkManifest(cls.manifest);
  if (errors.length) throw new Error(`widget ${cls.manifest && cls.manifest.type}: ${errors.join("; ")}`);
  const type = cls.manifest.type;
  if (registry.has(type)) throw new Error(`widget type already registered: ${type}`);
  registry.set(type, cls);
  customElements.define("spulse-" + type, cls);
  return cls;
}

export function widgetClass(type) { return registry.get(type); }
export function widgetTypes() { return [...registry.values()].map(c => c.manifest); }

export class Widget extends HTMLElement {
  static manifest = null;

  /** Called once by the engine, before the element is attached. */
  init({ conn, id, title, props, bindings }) {
    this.conn = conn;
    this.widgetId = id;
    this.title = title || "";
    this.props = props || {};
    this.bindings = bindings || {};
    this.values = {};       // latest value of each role
    this._unsubs = [];
    this._pending = false;
    this._errors = new Set();
    return this;
  }

  connectedCallback() {
    if (this._built) return;
    this._built = true;
    injectCSS();
    this.classList.add("spulse-widget");
    this._head = document.createElement("div");
    this._head.className = "sp-head";
    this._head.textContent = this.title;
    this.body = document.createElement("div");
    this.body.className = "sp-body";
    this._err = document.createElement("div");
    this._err.className = "sp-err";
    this._err.hidden = true;
    this.append(this._head, this.body, this._err);
    if (this.constructor.settings !== false) this._addGear();
    this._renderErrors();  // errors found by the engine before the element was attached
    this._ro = new ResizeObserver(() => this._guard(() => this.onResize(this.body.clientWidth, this.body.clientHeight)));
    this._ro.observe(this.body);
    this._guard(() => this.onMount());
    for (const [role, id] of Object.entries(this.bindings)) {
      this._unsubs.push(this.conn.subscribe(id, value => {
        this.values[role] = value;
        this._guard(() => this.onData(value, role, id));
      }, { period: (this.props.refresh || 0) / 1000 }));  // `refresh` (ms): a widget that has it asks for fewer values
    }
    this.requestRender();
  }

  /** A gear button asks the page to open the settings panel of this widget. */
  _addGear() {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "sp-gear";
    b.title = "Settings";
    b.setAttribute("aria-label", "Settings of " + (this.title || this.constructor.manifest.label));
    b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19.4 13a7.5 7.5 0 0 0 0-2l2.1-1.6a.5.5 0 0 0 .1-.6l-2-3.5a.5.5 0 0 0-.6-.2l-2.5 1a7.3 7.3 0 0 0-1.7-1l-.4-2.6a.5.5 0 0 0-.5-.4h-4a.5.5 0 0 0-.5.4l-.4 2.6a7.3 7.3 0 0 0-1.7 1l-2.5-1a.5.5 0 0 0-.6.2l-2 3.5a.5.5 0 0 0 .1.6L4.6 11a7.5 7.5 0 0 0 0 2l-2.1 1.6a.5.5 0 0 0-.1.6l2 3.5c.1.2.4.3.6.2l2.5-1c.5.4 1.1.7 1.7 1l.4 2.6c0 .2.3.4.5.4h4c.2 0 .5-.2.5-.4l.4-2.6c.6-.3 1.2-.6 1.7-1l2.5 1c.2.1.5 0 .6-.2l2-3.5a.5.5 0 0 0-.1-.6zM12 15.5a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7z"/></svg>';
    b.addEventListener("click", () => this.dispatchEvent(new CustomEvent("spulse-settings", { bubbles: true, detail: { id: this.widgetId } })));
    this.appendChild(b);
  }

  /**
   * Run `fn(frame)` now, or when `props.refresh` milliseconds have passed since the last run: of the frames received in
   * between, only the latest is used. With no `refresh` every frame runs at once.
   */
  throttled(frame, fn) {
    const ms = this.props.refresh || 0, now = performance.now();
    if (!ms || now - (this._lastRun ?? -Infinity) >= ms) {
      clearTimeout(this._timer); this._timer = null; this._pending = null;
      this._lastRun = now;
      fn(frame);
      return;
    }
    this._pending = frame;
    if (!this._timer) {
      this._timer = setTimeout(() => {
        this._timer = null;
        this._lastRun = performance.now();
        const f = this._pending;
        this._pending = null;
        if (f && this._built) this._guard(() => fn(f));
      }, ms - (now - this._lastRun));
    }
  }

  disconnectedCallback() {
    clearTimeout(this._timer);
    for (const u of this._unsubs) u();
    this._unsubs = [];
    if (this._ro) this._ro.disconnect();
    this._built = false;
  }

  /** Hooks for subclasses. */
  onMount() {}
  onData(value, role, sourceId) {}
  onResize(width, height) {}
  render() {}

  /** Ask for a render on the next animation frame (several requests make one render). */
  requestRender() {
    if (this._pending) return;
    this._pending = true;
    requestAnimationFrame(() => {
      this._pending = false;
      if (this._built) this._guard(() => this.render());
    });
  }

  /** Show a problem in the frame of the widget; the rest of the page keeps working. */
  showError(message) {
    this._errors.add(String(message));
    this._renderErrors();
  }

  clearErrors() {
    this._errors.clear();
    this._renderErrors();
  }

  _renderErrors() {
    if (!this._err) return;
    this._err.hidden = !this._errors.size;
    this._err.textContent = [...this._errors].join("\n");
  }

  /** Run `fn`; an exception becomes an error in the frame instead of breaking the page. */
  _guard(fn) {
    try { fn(); } catch (e) { console.error(e); this.showError(e && e.message || e); }
  }

  /** Description (`{id, type, label, unit, min, max...}`) of the source bound to `role`, or `{}`. */
  meta(role = "source") {
    const id = this.bindings[role];
    return (id && this.conn.sources.find(s => s.id === id)) || {};
  }

  /** Change a control bound to `role`; resolves with the applied value. */
  setControl(role, value) {
    const id = this.bindings[role];
    if (!id) return Promise.reject(new Error(`no source bound to "${role}"`));
    return this.conn.set(id, value);
  }
}

/** Placeholder for a layout entry that cannot become a widget (unknown type...). */
export class Placeholder extends Widget {
  static manifest = { type: "placeholder", label: "Placeholder" };
  static settings = false;
}
customElements.define("spulse-placeholder", Placeholder);
