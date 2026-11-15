import { Widget, registerWidget } from "../sdk/widget.js";
import { describeFrame } from "../sdk/frames.js";

/** Shows the latest value of any source as JSON: to look at what a source publishes. */
export class SourceView extends Widget {
  static manifest = {
    type: "source-view", label: "Valeur brute d'une source", apiVersion: 1,
    description: "Affiche la dernière valeur d'une source, en JSON.",
    accepts: ["graph", "task_stats", "scalar", "control", "vector", "complex_vector", "records"],
    props: { type: "object", properties: {
      maxChars: { type: "integer", minimum: 100, maximum: 100000, default: 4000, description: "Longueur affichée au plus." } } },
    size: { w: 4, h: 6, minW: 2, minH: 2 },
  };

  onMount() {
    this.pre = document.createElement("pre");
    this.pre.style.cssText = "margin:0;padding:8px 10px;font:11px/1.4 ui-monospace,Menlo,monospace;white-space:pre-wrap;word-break:break-all";
    this.body.appendChild(this.pre);
  }

  onData(value) {
    this.value = value;
    this.requestRender();
  }

  render() {
    const role = this.bindings.source;
    if (!role) { this.pre.textContent = "(no source)"; return; }
    let text = this.value === undefined ? "(waiting for a value)"
      : this.value.data instanceof Float32Array ? describeFrame(this.value)  // a frame of a vector source
      : JSON.stringify(this.value, null, 1);
    if (text.length > this.props.maxChars) text = text.slice(0, this.props.maxChars) + "\n…";
    this.pre.textContent = this.bindings.source + "\n" + text;
  }
}
registerWidget(SourceView);
