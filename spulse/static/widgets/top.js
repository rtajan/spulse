import { registerWidget } from "../sdk/widget.js";
import { SequenceView, SEQUENCE_SOURCES, VIEW_PROPS } from "./legacy.js";

/** The columns of the table, in order (the keys the view uses). */
export const TOP_COLUMNS = ["id", "module", "name", "n_calls", "calls_per_sec", "avg_duration", "min_duration", "max_duration", "share"];

/** Tasks of the sequence as a table, like htop: calls, durations, share of time. */
export class TopWidget extends SequenceView {
  static mountName = "mountTop";
  static manifest = {
    type: "top", label: "Task top", apiVersion: 1,
    description: "Calls, mean, minimum and maximum durations, share of time of each task.",
    sources: SEQUENCE_SOURCES,
    props: { type: "object", properties: {
      ...VIEW_PROPS,
      columns: { type: "array", items: { type: "string", enum: TOP_COLUMNS }, default: TOP_COLUMNS,
        description: "Columns of the table (a right click on a header also chooses them). Names that do not fit end with \"…\"." },
      widths: { type: "object", default: {}, description: "Width in pixels of each column, { \"name\": 220 }; drag the edge of a header to set it." },
      hiddenTasks: { type: "boolean", default: false, "x-section": "display", description: "Also list the tasks the graph does not draw (the tasks of the taps, the Switcher and Iterator of loops and conditions). Off, the table only has the visible tasks, so the shares may not add up to 100 %." },
      summary: { type: "boolean", default: false,
        description: "Show the summary tiles above the table (otherwise, use the sequence-summary widget)." } } },
    size: { w: 5, h: 14, minW: 4, minH: 6 },
  };

  extraOptions() {
    return { hiddenTasks: !!this.props.hiddenTasks, hideHidden: true, summary: !!this.props.summary, columns: this.props.columns, widths: this.props.widths, onProps: patch => this._keep(patch) };
  }

  /** The columns or widths changed on the page: the page keeps them for "Save" (only what differs from the defaults). */
  _keep(patch) {
    const props = { ...this.props, ...patch };
    const defaults = this.constructor.manifest.props.properties;
    for (const k of Object.keys(props)) if (props[k] === undefined || JSON.stringify(props[k]) === JSON.stringify(defaults[k] && defaults[k].default)) delete props[k];
    this.dispatchEvent(new CustomEvent("spulse-props", { bubbles: true, detail: { id: this.widgetId, props } }));
  }

  /** The table is taller than a small widget: the body scrolls (the graph, which fits itself to its frame, does not). */
  onMount() {
    super.onMount();
    this.body.style.overflow = "auto";
  }
}
registerWidget(TopWidget);
