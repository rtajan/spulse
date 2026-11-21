import { Widget, registerWidget } from "../sdk/widget.js";
import { parseMarkdown } from "../sdk/analysis-logic.js";

const CSS = `
.sp-text{padding:8px 12px;box-sizing:border-box;line-height:1.45;overflow-wrap:anywhere}
.sp-text.small{font-size:12px}.sp-text.large{font-size:17px}
.sp-text h1,.sp-text h2,.sp-text h3{margin:.1em 0 .35em;line-height:1.2}
.sp-text h1{font-size:1.5em}.sp-text h2{font-size:1.25em}.sp-text h3{font-size:1.05em}
.sp-text p{margin:0 0 .6em}.sp-text ul{margin:0 0 .6em;padding-left:1.3em}
.sp-text code{font:.9em ui-monospace,Menlo,monospace;background:var(--sp-panel-2);padding:0 .3em;border-radius:4px}
.sp-text pre{margin:0 0 .6em;padding:6px 8px;background:var(--sp-panel-2);border-radius:6px;overflow:auto}
.sp-text pre code{background:none;padding:0}
.sp-text a{color:var(--sp-accent)}
`;

/** A title or a note on the page: a small Markdown (headings, lists, bold, italic, code, links), built as DOM, never as HTML. */
export class TextWidget extends Widget {
  static manifest = {
    type: "text", label: "Text", apiVersion: 1,
    description: "A title or a note on the page, in a small Markdown (# headings, - lists, **bold**, *italic*, `code`, [links](https://…)). Takes no source.",
    sources: {},
    props: { type: "object", properties: {
      text: { type: "string", default: "", description: "The text, in Markdown." },
      align: { type: "string", enum: ["left", "center", "right"], default: "left", description: "Alignment." },
      size: { type: "string", enum: ["small", "normal", "large"], default: "normal", description: "Text size." } } },
    size: { w: 4, h: 2, minW: 1, minH: 1 },
  };

  onMount() {
    if (!document.getElementById("spulse-text-css")) {
      const s = document.createElement("style");
      s.id = "spulse-text-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.root = document.createElement("div");
    this.root.className = "sp-text " + (this.props.size === "normal" ? "" : this.props.size || "");
    this.root.style.textAlign = this.props.align || "left";
    this.body.appendChild(this.root);
  }

  render() {
    const el = (tag, children, attrs = {}) => {
      const e = document.createElement(tag);
      Object.assign(e, attrs);
      e.append(...children);
      return e;
    };
    const inline = parts => parts.map(p => p.t === "text" ? document.createTextNode(p.text)
      : p.t === "a" ? el("a", [p.text], { href: p.href, target: "_blank", rel: "noopener noreferrer" })
      : el({ b: "strong", i: "em", code: "code" }[p.t], [p.text]));
    const nodes = parseMarkdown(this.props.text).map(b => b.type === "h" ? el("h" + b.level, inline(b.inline))
      : b.type === "ul" ? el("ul", b.items.map(i => el("li", inline(i))))
      : b.type === "code" ? el("pre", [el("code", [b.text])])
      : el("p", inline(b.inline)));
    this.root.replaceChildren(...nodes);
  }
}
registerWidget(TextWidget);
