# Widgets et manifeste

Un widget est un Web Component qui hérite de la classe de base du SDK (étape 2 de la phase 1) et déclare un **manifeste** : les sources qu'il accepte et le schéma de ses propriétés. Les widgets intégrés utilisent la même API que les plugins. Schéma du manifeste : [spulse/schemas/manifest.schema.json](../../spulse/schemas/manifest.schema.json).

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
