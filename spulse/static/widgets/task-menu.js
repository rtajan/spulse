/*
 * The menu of a task of the graph (right click): add a breakpoint before or after it, with an optional condition on its
 * data, and remove the ones it already has. Opened by the graph widget; one menu at a time.
 */
const CSS = `
.sp-taskmenu{position:fixed;z-index:50;min-width:250px;max-width:340px;padding:8px;border-radius:10px;border:1px solid var(--sp-line);
  background:var(--sp-panel);color:var(--sp-text);box-shadow:0 8px 28px rgba(0,0,0,.28);font:12px system-ui,-apple-system,"Segoe UI",sans-serif}
.sp-taskmenu h4{margin:0 0 6px;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sp-taskmenu input[type=text]{width:100%;box-sizing:border-box;font:11px ui-monospace,Menlo,monospace;padding:4px 6px;border-radius:6px;border:1px solid var(--sp-line);
  background:var(--sp-panel-2);color:var(--sp-text)}
.sp-taskmenu .row{display:flex;gap:6px;margin-top:6px}
.sp-taskmenu button{flex:1;font:inherit;cursor:pointer;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text);border-radius:6px;padding:4px 8px}
.sp-taskmenu button:hover,.sp-taskmenu button:focus-visible{border-color:var(--sp-accent)}
.sp-taskmenu .dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#d33;margin-right:5px}
.sp-taskmenu .have{margin-top:8px;padding-top:6px;border-top:1px solid var(--sp-line)}
.sp-taskmenu .have div{display:flex;align-items:center;gap:6px;padding:2px 0}
.sp-taskmenu .have span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sp-taskmenu .have button{flex:0 0 auto;border:0;background:transparent;font-size:15px;line-height:1;padding:0 4px;color:var(--sp-muted)}
.sp-taskmenu .have button:hover{color:#d33}
.sp-taskmenu .hint{margin-top:6px;color:var(--sp-muted);font-size:11px}
`;

let current = null;

export function closeTaskMenu() {
  if (!current) return;
  current.remove();
  document.removeEventListener("pointerdown", current._outside, true);
  document.removeEventListener("keydown", current._key, true);
  current = null;
}

/**
 * `title`: the task; `have`: its breakpoints (`{id, when, condition, enabled}`); `onAdd(when, condition)`, `onRemove(id)`.
 * `onOpenCode()`: when given, a button opens the code of the task (the host decides what that means).
 * `(x, y)`: where the pointer is.
 */
export function openTaskMenu({ x, y, title, have = [], onAdd, onRemove, onOpenCode }) {
  closeTaskMenu();
  if (!document.getElementById("spulse-taskmenu-css")) {
    const s = document.createElement("style");
    s.id = "spulse-taskmenu-css";
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  const menu = document.createElement("div");
  menu.className = "sp-taskmenu";
  menu.setAttribute("role", "dialog");
  menu.setAttribute("aria-label", "Breakpoints of " + title);
  const h = document.createElement("h4"); h.textContent = title; h.title = title;
  const cond = document.createElement("input");
  cond.type = "text"; cond.spellcheck = false; cond.placeholder = "condition, e.g. max(abs(x)) > 0.8 (empty: every time)";
  cond.setAttribute("aria-label", "Condition");
  const row = document.createElement("div"); row.className = "row";
  const add = (when, label) => {
    const b = document.createElement("button"); b.type = "button"; b.textContent = label; b.dataset.when = when;
    b.addEventListener("click", async () => {
      const err = await onAdd(when, cond.value.trim());
      if (err) { cond.style.borderColor = "#d33"; hint.textContent = err; hint.style.color = "#d33"; } else closeTaskMenu();
    });
    row.appendChild(b);
  };
  add("before", "Break before"); add("after", "Break after");
  const hint = document.createElement("div"); hint.className = "hint";
  hint.textContent = "Enter: break after. Esc: close.";
  cond.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); row.querySelector('[data-when="after"]').click(); } });
  menu.append(h, cond, row, hint);
  if (onOpenCode) {
    const code = document.createElement("button"); code.type = "button"; code.dataset.action = "open-code";
    code.textContent = "Open the code of the task (F12)"; code.style.cssText = "width:100%;margin-top:6px";
    code.addEventListener("click", () => { closeTaskMenu(); onOpenCode(); });
    menu.insertBefore(code, hint);
  }
  if (have.length) {
    const box = document.createElement("div"); box.className = "have";
    for (const b of have) {
      const line = document.createElement("div");
      const dot = document.createElement("i"); dot.className = "dot"; if (!b.enabled) dot.style.opacity = ".35";
      const text = document.createElement("span");
      text.textContent = `${b.when === "before" ? "before" : "after"}${b.condition ? " if " + b.condition : ""}`;
      text.title = text.textContent;
      const del = document.createElement("button"); del.type = "button"; del.textContent = "×";
      del.title = "Remove this breakpoint"; del.setAttribute("aria-label", "Remove breakpoint " + text.textContent);
      del.addEventListener("click", async () => { await onRemove(b.id); closeTaskMenu(); });
      line.append(dot, text, del);
      box.appendChild(line);
    }
    menu.appendChild(box);
  }
  document.body.appendChild(menu);
  const r = menu.getBoundingClientRect();
  menu.style.left = Math.max(4, Math.min(x, innerWidth - r.width - 4)) + "px";
  menu.style.top = Math.max(4, Math.min(y, innerHeight - r.height - 4)) + "px";
  menu._outside = e => { if (!menu.contains(e.target)) closeTaskMenu(); };
  menu._key = e => { if (e.key === "Escape") { e.stopPropagation(); closeTaskMenu(); } };
  document.addEventListener("pointerdown", menu._outside, true);
  document.addEventListener("keydown", menu._key, true);
  current = menu;
  cond.focus();
}
