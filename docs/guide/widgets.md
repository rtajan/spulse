# Widgets et manifeste

Un widget est un Web Component qui hérite de la classe de base du SDK ([spulse/static/sdk/widget.js](../../spulse/static/sdk/widget.js)) et déclare un **manifeste** : les sources qu'il accepte et le schéma de ses propriétés. Les widgets intégrés utilisent la même API que les plugins. Schéma du manifeste : [spulse/schemas/manifest.schema.json](../../spulse/schemas/manifest.schema.json).

```js
static manifest = {
  type: "kpi", label: "Tuile KPI", apiVersion: 1,
  accepts: ["scalar"],                 // une seule source, rôle « source »
  props: { type: "object", properties: {
    unit:   { type: "string", default: "" },
    digits: { type: "integer", minimum: 0, maximum: 6, default: 1 } } },
  size: { w: 3, h: 2, minW: 2, minH: 2 }
};
```

## Champs

| Champ | Obligatoire | Rôle |
| --- | --- | --- |
| `type` | oui | nom unique en minuscules et tirets ; le Web Component s'appelle `spulse-<type>` |
| `label` | oui | nom affiché dans la palette de l'éditeur |
| `description` | non | texte d'aide |
| `apiVersion` | non (1) | version de l'API de widget visée ; un widget d'une version non gérée est refusé avec un message, il ne plante pas |
| `accepts` | non | types de source acceptés, pour un widget à une seule source (rôle `source` dans le layout) |
| `sources` | non | rôles de source, pour plusieurs sources ; exclusif avec `accepts` |
| `props` | non | JSON Schema (`type: object`) des propriétés ; l'inspecteur de l'éditeur en est généré |
| `size` | non | taille par défaut et minimale, en cases de grille |

Types de source : `graph`, `task_stats`, `scalar`, `control`, `vector`, `complex_vector`, `records`.

## Plusieurs sources

```js
static manifest = {
  type: "graph", label: "Graphe de la séquence",
  sources: {
    graph: { accepts: ["graph"] },
    stats: { accepts: ["task_stats"], required: false, label: "Statistiques" }
  }
};
```
Dans le layout : `"sources": {"graph": "graph", "stats": "task_stats"}`, ou rien si la page n'a qu'une source de chaque type (voir [layout](layout.md)).

## Écart avec le plan

Le plan donnait `accepts` seul. `sources` (rôles nommés) le complète pour les widgets à plusieurs entrées, comme le graphe qui lit la topologie et les statistiques. `accepts` reste valable comme raccourci.

## Écrire un widget

```js
import { Widget, registerWidget } from "/spulse/sdk/widget.js";

class MaJauge extends Widget {
  static manifest = { type: "ma-jauge", label: "Ma jauge", accepts: ["scalar"],
    props: { type: "object", properties: { max: { type: "number", default: 100 } } } };

  onMount() { /* créer le DOM dans this.body */ }
  onData(value, role, sourceId) { this.value = value; this.requestRender(); }
  render() { this.body.textContent = `${this.value} / ${this.props.max}`; }
}
registerWidget(MaJauge);
```
Exemple complet et réel : [spulse/static/widgets/source-view.js](../../spulse/static/widgets/source-view.js).

**Ce que la classe de base fait** : cadre (titre, corps, zone d'erreur), abonnement aux sources liées, thème clair/sombre par variables CSS (`--sp-bg`, `--sp-panel`, `--sp-line`, `--sp-text`, `--sp-muted`, `--sp-accent`, `--sp-bad`), rendu au prochain `requestAnimationFrame` (plusieurs `requestRender` n'en font qu'un), redimensionnement, erreurs isolées.

| À implémenter (tous facultatifs) | Appelé |
| --- | --- |
| `onMount()` | une fois, le cadre construit ; le DOM va dans `this.body` |
| `onData(value, role, sourceId)` | à chaque nouvelle valeur d'une source liée ; `this.values[role]` garde la dernière |
| `render()` | après `requestRender()` |
| `onResize(largeur, hauteur)` | quand le corps change de taille |

Disponibles dans le widget : `this.props` (propriétés validées, défauts remplis), `this.bindings` (`{rôle: identifiant de source}`), `this.title`, `this.showError(message)`, `this.setControl(rôle, valeur)` (change un contrôle ; promesse de la valeur appliquée).

**Erreurs** : une exception dans `onData`, `render`, `onMount` ou `onResize` s'affiche dans le cadre du widget, et la page continue. Un widget d'une `apiVersion` non gérée est refusé à l'enregistrement.

## Widgets intégrés

| Type | Sources (rôle : type) | Propriétés | Rôle |
| --- | --- | --- | --- |
| `graph` | `graph` : graph, `stats` : task_stats | `mode` (`compact` / `detail`), `aggregate` (`sum` / `mean`), `direction` (`LR` / `TB`, défaut `LR`) | graphe des tâches, colorées par part du temps ; recherche, zoom, groupes |
| `top` | `graph` : graph, `stats` : task_stats | `mode`, `aggregate` | tableau des tâches façon htop, avec compteurs (trames, débit, charge, mémoire) |
| `source-view` | `source` : tout type | `maxChars` | valeur brute d'une source en JSON |

Sans `mode` ni `aggregate`, le choix de l'utilisateur est mémorisé par le navigateur, comme sur `/graph` et `/top`. Dans un layout, `{"type": "graph"}` suffit : les deux sources sont uniques, elles sont liées toutes seules.

Les widgets `graph` et `top` utilisent le dessin des pages `/graph` et `/top` (`SPUlse.mountGraph`, `SPUlse.mountTop` dans [spulse.js](../../spulse/static/spulse.js)), qui lisent leurs données par un `feed` fourni par le widget. Les curseurs de contrôle du graphe sont désactivés dans le widget : les contrôles auront leurs propres widgets (étape suivante). Les contrôles restent disponibles sur la page `/graph`.

Les contrôles, la tuile KPI, la jauge et le contrôle de séquence arrivent aux étapes suivantes de la phase 1.
