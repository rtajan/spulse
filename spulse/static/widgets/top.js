import { registerWidget } from "../sdk/widget.js";
import { SequenceView, SEQUENCE_SOURCES, VIEW_PROPS } from "./legacy.js";

/** Tasks of the sequence as a table, like htop: calls, durations, share of time. */
export class TopWidget extends SequenceView {
  static mountName = "mountTop";
  static manifest = {
    type: "top", label: "Task top", apiVersion: 1,
    description: "Calls, mean, minimum and maximum durations, share of time of each task.",
    sources: SEQUENCE_SOURCES,
    props: { type: "object", properties: {
      ...VIEW_PROPS,
      summary: { type: "boolean", default: false,
        description: "Show the summary tiles above the table (otherwise, use the sequence-summary widget)." } } },
    size: { w: 5, h: 14, minW: 4, minH: 6 },
  };

  extraOptions() { return { summary: !!this.props.summary }; }
}
registerWidget(TopWidget);
