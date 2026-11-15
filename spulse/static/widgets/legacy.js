import { Widget } from "../sdk/widget.js";

function loadClassicScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error("cannot load " + src));
    document.head.appendChild(s);
  });
}

/**
 * Base of the graph and top widgets: they draw with the views of spulse.js (`SPUlse.mountGraph`,
 * `SPUlse.mountTop`) and get their data from the sources bound to the widget through a `feed`.
 * Roles: `graph` (type graph) and `stats` (type task_stats).
 */
export class SequenceView extends Widget {
  static mountName = null;  // "mountGraph" or "mountTop"

  extraOptions() { return {}; }

  /** Where the view is drawn: the whole body by default. */
  mountTarget() { return this.body; }

  onMount() {
    this.body.style.overflow = "hidden";
    this._statsCbs = new Set();
    this._graphWaiters = [];
    const feed = {
      graph: () => this.values.graph !== undefined
        ? Promise.resolve(this.values.graph)
        : new Promise(resolve => this._graphWaiters.push(resolve)),
      stats: (period, onData) => {
        this._statsCbs.add(onData);
        if (this.values.stats !== undefined) onData(this.values.stats);
        return () => this._statsCbs.delete(onData);
      },
    };
    const theme = document.documentElement.dataset.theme || "auto";
    const { mode, aggregate } = this.props;
    const load = window.SPUlse ? Promise.resolve() : loadClassicScript(this.conn.server + "/spulse.js");
    load.then(() => {
      if (!this._built) return;  // removed meanwhile
      this._view = window.SPUlse[this.constructor.mountName](this.mountTarget(),
        { server: this.conn.server, feed, theme, mode, aggregate, ...this.extraOptions() });
    }).catch(e => this.showError(e.message));
  }

  onData(value, role) {
    if (role === "graph") {
      const waiters = this._graphWaiters.splice(0);
      for (const w of waiters) w(value);
    } else if (role === "stats") {
      for (const cb of this._statsCbs) cb(value);
    } else if (role === "debug") {   // the position of the step-by-step mode: the graph marks the tasks
      this._debug = value;
      if (this._view && this._view.refreshDebug) this._view.refreshDebug();
    }
  }

  disconnectedCallback() {
    if (this._view) { this._view.destroy(); this._view = null; }
    super.disconnectedCallback();
  }
}

export const SEQUENCE_SOURCES = {
  graph: { accepts: ["graph"], label: "Topologie" },
  stats: { accepts: ["task_stats"], label: "Statistiques" },
};
export const VIEW_PROPS = {
  mode: { type: "string", enum: ["compact", "detail"], description: "Affichage initial (sinon le dernier choix de l'utilisateur)." },
  aggregate: { type: "string", enum: ["sum", "mean"], description: "Durées des groupes : somme ou moyenne." },
};
