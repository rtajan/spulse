import { registerWidget } from "../sdk/widget.js";
import { SequenceView, SEQUENCE_SOURCES, VIEW_PROPS } from "./legacy.js";

/** Graph of the sequence: tasks, links, colored by share of compute time. */
export class GraphWidget extends SequenceView {
  static mountName = "mountGraph";
  static manifest = {
    type: "graph", label: "Graphe de la séquence", apiVersion: 1,
    description: "Tâches et flux de données, colorées par part du temps de calcul.",
    sources: SEQUENCE_SOURCES,
    props: { type: "object", properties: {
      ...VIEW_PROPS,
      direction: { type: "string", enum: ["LR", "TB"], default: "LR", description: "Sens du graphe : gauche à droite ou haut en bas." } } },
    size: { w: 7, h: 14, minW: 4, minH: 6 },
  };
  extraOptions() { return { controls: false, rankdir: this.props.direction }; }
}
registerWidget(GraphWidget);
