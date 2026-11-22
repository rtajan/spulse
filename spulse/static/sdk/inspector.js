/*
 * Settings panel of a widget: a form generated from the manifest of the widget (properties from
 * the JSON Schema, one choice of source per role). A change is applied at once; "Save layout" writes
 * every change of the page to the layout file, otherwise reloading the page brings the layout back.
 */
import { manifestRoles } from "./logic.js";
import { fieldsFor, readField, showValue, withProp, withSource, sourceChoices, declaredSource, toggleChoice,
  hasSlider, sliderPosition, sliderValue, SLIDER_STEPS } from "./inspector-logic.js";

const CSS = `
.sp-inspector{position:fixed;top:0;right:0;bottom:0;width:min(340px,100vw);box-sizing:border-box;overflow:auto;z-index:20;
  background:var(--sp-panel);color:var(--sp-text);border-left:1px solid var(--sp-line);box-shadow:-6px 0 24px rgba(0,0,0,.18);
  padding:12px 14px 20px;font:13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
.sp-inspector[hidden]{display:none}
.sp-inspector header{display:flex;align-items:flex-start;gap:8px;margin-bottom:10px}
.sp-inspector header div{flex:1;min-width:0}
.sp-inspector h2{margin:0;font-size:15px}
.sp-inspector .sub{color:var(--sp-muted);font-size:11px;word-break:break-all}
.sp-inspector h3{margin:16px 0 6px;font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--sp-muted)}
.sp-inspector .field{margin-bottom:10px}
.sp-inspector label{display:block;font-weight:600;font-size:12px;margin-bottom:2px}
.sp-inspector .desc{color:var(--sp-muted);font-size:11px;margin-top:2px}
.sp-inspector .err{color:var(--sp-bad);font-size:11px;margin-top:2px}
.sp-inspector input[type=text],.sp-inspector input[type=number],.sp-inspector select,.sp-inspector textarea{width:100%;box-sizing:border-box;
  font:inherit;padding:5px 8px;border-radius:8px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text)}
.sp-inspector textarea{font:11px ui-monospace,Menlo,monospace;min-height:56px;resize:vertical}
.sp-inspector .slider{display:flex;align-items:center;gap:8px}
.sp-inspector .slider input[type=range]{flex:1;min-width:0;accent-color:var(--sp-accent);margin:0}
.sp-inspector .slider input[type=number]{width:84px;flex:none}
.sp-inspector input.bad,.sp-inspector select.bad,.sp-inspector textarea.bad{border-color:var(--sp-bad)}
.sp-inspector button{font:inherit;padding:5px 12px;border-radius:8px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text);cursor:pointer}
.sp-inspector button:hover{border-color:var(--sp-accent)}
.sp-inspector .close{border:0;background:transparent;font-size:18px;line-height:1;padding:2px 6px}
.sp-inspector .problems{margin-top:12px;padding:8px 10px;border-radius:8px;background:var(--sp-bad-bg);color:var(--sp-bad);font-size:12px;white-space:pre-wrap}
.sp-inspector .problems:empty{display:none}
.sp-inspector .note{margin-top:14px;color:var(--sp-muted);font-size:11px;word-break:break-word}
.sp-inspector .note.bad{color:var(--sp-bad)}
.sp-inspector .checks{display:flex;flex-wrap:wrap;gap:4px 12px}
.sp-inspector label.check{display:inline-flex;align-items:center;gap:4px;font-weight:400;margin:0}
.sp-inspector .actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.sp-inspector button.primary{background:var(--sp-accent);border-color:var(--sp-accent);color:#fff}
.sp-inspector button:disabled{opacity:.5;cursor:default}
.sp-inspector .toggles{display:flex;flex-direction:column;gap:10px}
.sp-inspector .actions:has(.bulk){margin:0 0 8px}
.sp-inspector .switch-row{display:flex;align-items:flex-start;gap:10px}
.sp-inspector button.switch{flex:none;position:relative;width:34px;height:20px;padding:0;margin-top:1px;border-radius:999px;border:1px solid var(--sp-line, #c9ced6);background:var(--sp-line, #c9ced6);transition:background .15s}
.sp-inspector button.switch::after{content:"";position:absolute;top:1px;left:1px;width:16px;height:16px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.3);transition:transform .15s}
.sp-inspector button.switch[aria-checked=true]{background:var(--sp-accent);border-color:var(--sp-accent)}
.sp-inspector button.switch[aria-checked=true]::after{transform:translateX(14px)}
.sp-inspector .switch-text{display:flex;flex-direction:column;gap:2px;min-width:0}
.sp-inspector .switch-text .name{font-weight:600}
.sp-inspector .switch-text .desc{margin:0}
.sp-inspector button.bulk{padding:3px 10px;font-size:12px}
.spulse-widget.sp-selected{outline:2px solid var(--sp-accent);outline-offset:-1px}
`;

function h(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

/**
 * `onChange(entry)` applies the edited layout entry and returns the list of problems found (strings);
 * `onClose()` is told when the panel is closed. `saveInfo()` returns the state of the layout file
 * (`/api/layout/info`: `path`, `writable`, `why`), `onSave()` saves the page (a promise), `onCopy(entry)` copies
 * the entry of the widget. Returns `{open(entry, manifest), close, isOpenFor(id)}`.
 */
export function createInspector({ sources, onChange, onClose = () => {}, saveInfo = () => null, onSave = null, onCopy = null, onSaveDefaults = null }) {
  if (!document.getElementById("spulse-inspector-css")) {
    const s = h("style", { id: "spulse-inspector-css" }, CSS);
    document.head.appendChild(s);
  }
  const root = h("aside", { class: "sp-inspector", role: "dialog", "aria-label": "Widget settings" });
  root.hidden = true;
  document.body.appendChild(root);
  let original = null, current = null, manifest = null, problems = null, openId = null;

  function apply(next) {
    current = next;
    const list = onChange(current) || [];
    problems.textContent = list.join("\n");
  }

  function debounced(fn, ms = 250) {
    let t;
    const run = (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
    run.now = (...a) => { clearTimeout(t); fn(...a); };
    return run;
  }

  function fieldRow(field) {
    if (field.kind === "checks") return checksRow(field);
    const row = h("div", { class: "field" });
    const id = "sp-f-" + field.key;
    row.appendChild(h("label", { for: id }, field.label));
    let input;
    const value = (current.props || {})[field.key];
    if (field.kind === "select") {
      input = h("select", { id });
      input.appendChild(h("option", { value: "" }, field.default !== undefined ? `default (${field.default})` : "auto"));
      for (const o of field.options) input.appendChild(h("option", { value: String(o) }, String(o)));
      input.value = value === undefined ? "" : String(value);
    } else if (field.kind === "boolean") {
      input = h("input", { id, type: "checkbox" });
      input.checked = value === undefined ? field.default === true : !!value;
    } else if (field.kind === "json") {
      input = h("textarea", { id, spellcheck: "false", placeholder: "JSON" });
      input.value = value === undefined ? "" : showValue(field, value);
    } else {
      input = h("input", { id, type: field.kind === "text" ? "text" : "number" });
      if (field.kind !== "text") {
        if (field.min !== undefined) input.min = field.min;
        if (field.max !== undefined) input.max = field.max;
        input.step = field.step;
      }
      input.placeholder = field.default !== undefined ? `default ${field.default}` : field.auto;
      input.value = value === undefined ? "" : value;
    }
    const err = h("div", { class: "err" });
    // a number with both bounds also has a slider, in step with its field
    let slider = null;
    if (hasSlider(field)) {
      slider = h("input", { type: "range", min: 0, max: SLIDER_STEPS, step: 1, "aria-label": `${field.label} (slider)` });
      slider.value = sliderPosition(field, value ?? field.default);
    }
    const commit = () => {
      const raw = field.kind === "boolean" ? input.checked : input.value;
      const r = readField(field, raw);
      input.classList.toggle("bad", !!r.error);
      err.textContent = r.error || "";
      if (r.error) return;  // keep what works; the field says what is wrong
      if (slider) slider.value = sliderPosition(field, r.unset ? field.default : r.value);
      apply(withProp(current, field.key, r.unset ? undefined : r.value));
    };
    const soon = debounced(commit);
    input.addEventListener("input", () => (field.kind === "select" || field.kind === "boolean" ? commit() : soon()));
    input.addEventListener("change", () => soon.now());
    if (slider) {
      slider.addEventListener("input", () => { input.value = sliderValue(field, +slider.value); commit(); });
      const wrap = h("div", { class: "slider" });
      wrap.append(slider, input);
      row.append(wrap, err);
    } else row.append(input, err);
    if (field.description) row.appendChild(h("div", { class: "desc" }, field.description));
    return row;
  }

  /** A list of check boxes: which tiles, columns... to show. Off-list values in the layout are kept. */
  function checksRow(field) {
    const row = h("div", { class: "field" });
    row.appendChild(h("label", {}, field.label));
    const box = h("div", { class: "checks" });
    for (const opt of field.options) {
      const id = `sp-c-${field.key}-${opt}`;
      const item = h("label", { for: id, class: "check" });
      const cb = h("input", { type: "checkbox", id });
      cb.checked = ((current.props || {})[field.key] ?? field.default ?? []).includes(opt);
      cb.addEventListener("change", () => {
        const r = toggleChoice(field, (current.props || {})[field.key], opt, cb.checked);
        apply(withProp(current, field.key, r.unset ? undefined : r.value));
      });
      item.append(cb, document.createTextNode(" " + opt));
      box.appendChild(item);
    }
    row.appendChild(box);
    if (field.description) row.appendChild(h("div", { class: "desc" }, field.description));
    return row;
  }

  /** What the widget draws: a toggle switch per boolean of the section, its description beside it, and "All on" / "All off" for the whole section. */
  function displaySection(list) {
    const sec = h("section");
    sec.appendChild(h("h3", {}, "Display"));
    const bar = h("div", { class: "toggles" });
    const switches = new Map();
    const bulkList = list.filter(f => f.bulk);   // "All on" / "All off" leave out the options that opt out (x-bulk: false)
    const isOn = f => { const v = (current.props || {})[f.key]; return v === undefined ? f.default === true : !!v; };
    const refresh = () => {
      for (const [f, sw] of switches) sw.setAttribute("aria-checked", String(isOn(f)));
      all.disabled = bulkList.every(isOn);
      none.disabled = !bulkList.some(isOn);
    };
    const value = (f, on) => (on === f.default ? undefined : on);
    for (const f of list) {
      const id = `sp-sw-${f.key}`;
      const sw = h("button", { type: "button", class: "switch", role: "switch", id, "aria-labelledby": id + "-name" });
      sw.addEventListener("click", () => { apply(withProp(current, f.key, value(f, !isOn(f)))); refresh(); });
      switches.set(f, sw);
      const text = h("div", { class: "switch-text" });
      const name = h("label", { class: "name", id: id + "-name", for: id }, f.label);
      text.appendChild(name);
      if (f.description) text.appendChild(h("div", { class: "desc" }, f.description));
      const row = h("div", { class: "switch-row" });
      row.append(sw, text);
      bar.appendChild(row);
    }
    const all = h("button", { type: "button", class: "bulk" }, "All on");
    const none = h("button", { type: "button", class: "bulk" }, "All off");
    const bulk = on => () => {
      let next = current;
      for (const f of bulkList) next = withProp(next, f.key, value(f, on));
      apply(next); refresh();
    };
    all.addEventListener("click", bulk(true));
    none.addEventListener("click", bulk(false));
    const tools = h("div", { class: "actions" });
    tools.append(all, none);
    sec.append(tools, bar);
    refresh();
    return sec;
  }

  function build() {
    root.replaceChildren();
    const head = h("header");
    const titles = h("div");
    titles.append(h("h2", {}, manifest.label || manifest.type), h("div", { class: "sub" }, `${manifest.type} · ${current.id}`));
    const close = h("button", { class: "close", type: "button", "aria-label": "Close settings", title: "Close" }, "×");
    close.addEventListener("click", () => api.close());
    head.append(titles, close);
    root.appendChild(head);

    const fields = fieldsFor(manifest.props);
    const display = fields.filter(f => f.section === "display" && f.kind === "boolean");
    if (display.length) root.appendChild(displaySection(display));

    const roles = Object.entries(manifestRoles(manifest));
    if (roles.length) {
      root.appendChild(h("h3", {}, "Sources"));
      for (const [role, spec] of roles) {
        const row = h("div", { class: "field" });
        row.appendChild(h("label", { for: "sp-s-" + role }, roles.length > 1 || role !== "source" ? role : "source"));
        const sel = h("select", { id: "sp-s-" + role });
        sel.appendChild(h("option", { value: "" }, spec.default ? `default (${spec.default})` : "automatic"));
        for (const c of sourceChoices(manifest, role, sources)) sel.appendChild(h("option", { value: c.id }, c.label));
        sel.value = declaredSource(current, role);
        sel.addEventListener("change", () => apply(withSource(current, role, sel.value)));
        row.append(sel, h("div", { class: "desc" }, `accepts ${spec.accepts.join(", ")}${spec.required ? "" : " (optional)"}`));
        root.appendChild(row);
      }
    }

    const others = fields.filter(f => !display.includes(f));
    if (others.length) {
      root.appendChild(h("h3", {}, "Properties"));
      for (const f of others) root.appendChild(fieldRow(f));
    }

    problems = h("div", { class: "problems", role: "status" });
    root.appendChild(problems);
    const reset = h("button", { type: "button", class: "reset" }, "Reset this widget");
    reset.addEventListener("click", () => { current = original; build(); apply(original); });
    const info = saveInfo();
    const canSave = !!(onSave && info && info.writable);
    const actions = h("div", { class: "actions" });
    actions.appendChild(reset);
    if (onSave) {
      const save = h("button", { type: "button", class: "primary" }, "Save layout");
      save.disabled = !canSave;
      save.title = canSave ? `Write every change of this page to ${info.path}`
        : (info && info.why) || "No layout file: start the monitor with layout=\"name\" to save from the page";
      save.addEventListener("click", async () => {
        save.disabled = true;
        status.textContent = "Saving…";
        status.classList.remove("bad");
        try {
          const r = await onSave();
          original = current;
          status.textContent = `Saved to ${r.path}`;
        } catch (e) {
          status.textContent = `Not saved: ${e.message}`;
          status.classList.add("bad");
        }
        save.disabled = false;
      });
      actions.appendChild(save);
    }
    if (onSaveDefaults) {
      const def = h("button", { type: "button", title: "Write the properties set on this widget as the default of every widget of this type, in the project settings file (.spulse/settings.json)" }, "Save as default");
      def.addEventListener("click", async () => {
        def.disabled = true;
        status.classList.remove("bad");
        try { status.textContent = await onSaveDefaults(current); }
        catch (e) { status.textContent = `Not saved: ${e.message}`; status.classList.add("bad"); }
        def.disabled = false;
      });
      actions.appendChild(def);
    }
    if (onCopy) {
      const copy = h("button", { type: "button", title: "Copy the JSON of this widget, to paste into a layout file" }, "Copy JSON");
      copy.addEventListener("click", () => onCopy(current));
      actions.appendChild(copy);
    }
    const status = h("div", { class: "note", role: "status" });
    const note = canSave
      ? `Changes apply at once. "Save layout" writes the whole page to ${info.path}.`
      : "Changes apply at once and are not saved: reloading the page restores the layout.";
    root.append(h("div", { class: "note" }, note), actions, status);
  }

  const api = {
    /** `layoutEntry` is the entry as the layout gave it: what "Reset" goes back to. */
    open(entry, mf, layoutEntry = entry) {
      if (openId === entry.id && !root.hidden) return;
      original = layoutEntry; current = entry; manifest = mf; openId = entry.id;
      build();
      root.hidden = false;
      root.querySelector("input,select,textarea,button")?.focus({ preventScroll: true });
    },
    close() {
      if (root.hidden) return;
      root.hidden = true; openId = null;
      onClose();
    },
    isOpenFor(id) { return !root.hidden && openId === id; },
    destroy() { root.remove(); },
  };
  root.addEventListener("keydown", e => { if (e.key === "Escape") api.close(); });
  return api;
}
