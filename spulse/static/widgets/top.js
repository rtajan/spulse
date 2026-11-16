import { registerWidget } from "../sdk/widget.js";
import { SequenceView, SEQUENCE_SOURCES, VIEW_PROPS } from "./legacy.js";

/** Tasks of the sequence as a table, like htop: calls, durations, share of time. */
export class TopWidget extends SequenceView {
  static mountName = "mountTop";
  static manifest = {
    type: "top", label: "Top des tâches", apiVersion: 1,
    description: "Appels, durées moyenne, minimale et maximale, part du temps de chaque tâche.",
    sources: SEQUENCE_SOURCES,
    props: { type: "object", properties: {
      ...VIEW_PROPS,
      summary: { type: "boolean", default: false,
        description: "Afficher les tuiles de résumé au-dessus du tableau (sinon, widget sequence-summary)." } } },
    size: { w: 5, h: 14, minW: 4, minH: 6 },
  };

  extraOptions() { return { summary: !!this.props.summary }; }
}
registerWidget(TopWidget);
