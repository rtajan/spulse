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

## Régler un widget depuis l'interface

Chaque widget a une **icône d'engrenage** en haut à droite de son cadre (visible au survol ou au clavier). Elle ouvre un panneau à droite de la page, **généré depuis le manifeste du widget** :

- **General** : le titre.
- **Sources** : une liste par rôle de source, qui ne propose que les sources de type compatible (`default` ou `automatic` quand le layout n'en nomme pas). Changer de source rebranche le widget tout de suite.
- **Properties** : un champ par propriété du schéma JSON : liste pour une énumération (`nfft`, `window`), champ numérique avec ses bornes, case à cocher, champ texte, et zone JSON pour un tableau ou un objet (`ideal`, `options`). Vider un champ remet la valeur par défaut. Une valeur refusée (hors bornes, JSON invalide) affiche son message sous le champ et le widget garde sa valeur précédente.

Les changements **s'appliquent tout de suite** : le widget est reconstruit avec les nouveaux réglages (son historique, par exemple celui du waterfall ou du KPI, repart de zéro). En bas du panneau :

- **Save layout** écrit **toute la page** (tous les widgets réglés) dans le fichier de layout, en gardant l'ancien en `.bak` ; le fichier est créé s'il n'existait pas. Grisé quand il n'y a pas de fichier (layout donné en dict) ou que la page n'est pas ouverte sur la même machine ; son infobulle dit pourquoi. Voir [layout](layout.md#enregistrer-depuis-la-page).
- **Copy JSON** copie l'entrée du widget, à coller dans un fichier de layout.
- **Reset this widget** revient à ce que dit le layout (le dernier enregistré).

Sans enregistrement, recharger la page rétablit le layout. Échap ou × ferme le panneau.

Un widget que vous écrivez en profite sans code : il suffit que son manifeste décrive ses propriétés (`props`). Pour ne pas avoir d'engrenage, `static settings = false`.

## Widgets intégrés

| Type | Sources (rôle : type) | Propriétés | Rôle |
| --- | --- | --- | --- |
| `graph` | `graph` : graph, `stats` : task_stats | `mode` (`compact` / `detail`), `aggregate` (`sum` / `mean`), `direction` (`LR` / `TB`, défaut `LR`) | graphe des tâches, colorées par part du temps ; recherche, zoom, groupes |
| `top` | `graph` : graph, `stats` : task_stats | `mode`, `aggregate` | tableau des tâches façon htop, avec compteurs (trames, débit, charge, mémoire) |
| `slider` | `source` : control | `label` | curseur entre `min` et `max` ; un contrôle `live` est envoyé pendant le glissement, les autres au relâchement |
| `field` | `source` : control | `label` | champ numérique, envoyé sur Entrée ou à la perte du focus |
| `toggle` | `source` : control | `label`, `on`, `off` | interrupteur entre deux valeurs (par défaut `max` et `min` du contrôle) |
| `select` | `source` : control | `label`, `options` | liste ; `options` = `[{value, label}]`, sinon une entrée par pas entre `min` et `max` (50 au plus) |
| `button` | `source` : control | `label`, `value` | action : envoie `value` (défaut `max`) ; à associer à un contrôle `momentary` |
| `kpi` | `source` : scalar | `label`, `unit`, `digits` (1), `history` (60) | grand nombre et courbe des dernières valeurs reçues |
| `gauge` | `source` : scalar | `label`, `unit`, `min`, `max`, `warn`, `alarm`, `digits` (0) | niveau entre deux bornes ; orange au-delà de `warn`, rouge au-delà de `alarm` |
| `sequence-control` | `state` : control (défaut `control:sequence`), `reset` : control (défaut `control:sequence_reset`, facultatif) ; pour le pas à pas, facultatifs : `debug` : state, `step` et `count` : control (défauts `state:debug`, `control:debug_step`, `control:debug_count`) | `confirmStop` (vrai) | barre façon lecteur : lecture/pause, arrêt (avec confirmation), remise à zéro des stats, l'état, et en pause le pas à pas (tâche, reste de la trame, N trames) avec la position ; demande `monitor.add_run_control()` |
| `iq-time` | `source` : vector ou complex_vector | `samples`, `ymin`, `ymax`, `showQ` (vrai) | échantillons de la trame : I et Q (complexe) ou une courbe ; au-delà d'un échantillon sur deux pixels, le min et le max de chaque colonne de pixels (indiqué) |
| `constellation` | `source` : complex_vector | `range` (auto), `trail` (3), `pointSize` (2), `ideal` | I contre Q, avec les trames précédentes de plus en plus pâles et des points idéaux optionnels `[[i, q], …]` |
| `periodogram` | `source` : vector ou complex_vector | `nfft` (1024), `window` (`hann`), `fs` (1), `unit` (`Hz`), `ymin` (−100), `ymax` (10), `avg` (200) | spectre de puissance en dB, FFT dans le navigateur, moyenne exponentielle de constante de temps `avg` ms (0 : aucune), indépendante de `refresh` : ralentir le rafraîchissement ne change pas le lissage ; indique la raie la plus forte |
| `waterfall` | `source` : vector ou complex_vector | `nfft`, `window`, `fs`, `unit`, `ymin` (−100), `ymax` (10), `history` (200) | un spectre par trame, le plus récent en haut, avec une échelle de couleurs (viridis) |
| `histogram` | `source` : vector ou complex_vector | `bins` (64), `min` / `max` (les extrêmes), `of` (`abs`, `re`, `im`, `phase` : pour un complexe), `log` (faux), `refresh` | répartition des valeurs de la dernière trame en classes égales, avec la moyenne (trait pointillé) et un écart type de part et d'autre, et sous le titre n, moyenne, écart type, min, max, valeurs hors bornes et NaN ; zoom horizontal comme les autres graphiques |
| `socket-table` | `source` : vector ou complex_vector | `rows` (32), `offset` (0), `digits` (5) | valeurs de la trame : index et valeur, ou index, I, Q et module |
| `debug-inspector` | `debug` : state (défaut `state:debug`), `task` et `socket` : control (défauts `control:debug_task` et `control:debug_socket`) | `viewer` (`socket-table`), `as` (`values` ou `iq`) | les sockets de la tâche qui vient de s'exécuter en pas à pas, affichées par un widget de signal ; voir [debug.md](debug.md) |
| `socket-explorer` | `debug` : state, `data` : vector (défaut `debug:socket`), `task` et `socket` : control | `describe` (comment lire chaque socket), `digits` (5), `plot`, `refresh`, `copyAs` (`python`), `showInputs` / `showStatus` / `showTaps` (faux : la liste ne montre que les sorties et forwards, sans `status` ni taps) | toutes les sockets de la séquence et, pour celle qu'on choisit, un tableau défilant avec forme et complexe donnés par l'utilisateur ; voir [debug.md](debug.md#explorer-les-données-comme-dans-matlab-ou-spyder--socket-explorer) |
| `breakpoints` | `debug` : state (défaut `state:debug`) | `breakpoints` | les points d'arrêt du mode debug : tâche, condition sur les données, compteurs ; voir [debug.md](debug.md#points-darrêt) |
| `source-view` | `source` : tout type | `maxChars` | valeur brute d'une source en JSON |

Sans `mode` ni `aggregate`, le choix de l'utilisateur est mémorisé par le navigateur, comme sur `/graph` et `/top`. Dans un layout, `{"type": "graph"}` suffit : les deux sources sont uniques, elles sont liées toutes seules.

Le widget `graph` marque aussi, en [pas à pas](debug.md), la tâche qui vient de s'exécuter et la suivante. Il dessine les [taps](taps.md#les-taps-dans-le-graphe--des-sondes) comme des sondes cliquables.

Les widgets `graph` et `top` utilisent le dessin des pages `/graph` et `/top` (`SPUlse.mountGraph`, `SPUlse.mountTop` dans [spulse.js](../../spulse/static/spulse.js)), qui lisent leurs données par un `feed` fourni par le widget. Les curseurs de contrôle du graphe sont désactivés dans le widget : les contrôles auront leurs propres widgets (étape suivante). Les contrôles restent disponibles sur la page `/graph`.

**Contrôles** : le libellé, l'unité, les bornes, le pas et l'aide viennent du contrôle déclaré en Python (`add_control`). Les cinq widgets de contrôle partagent le même comportement ([sdk/control.js](../../spulse/static/sdk/control.js)) : une seule requête à la fois (seule la dernière valeur est gardée si l'utilisateur va plus vite), les valeurs poussées par le serveur sont ignorées pendant que l'utilisateur agit et 2,5 s après, la valeur alignée par le serveur (bornes, pas) est affichée une fois le widget au repos, et un refus s'affiche en rouge (« not applied : ... ») avant que le widget revienne à la valeur réellement appliquée.

**Grandeurs** : `kpi` et `gauge` lisent une source `scalar`. L'historique de `kpi` est gardé par le navigateur : il commence à l'ouverture de la page.

## Widgets de signal

Ils se lient à une source `vector` ou `complex_vector`, c'est-à-dire à un [tap](taps.md). Un complexe est un tableau de flottants entrelacés (I, Q, I, Q…) : un tap sur une socket `float32` de `2 N` éléments déclaré avec `complex=True` donne `N` échantillons.

- **Spectres** : le périodogramme et le waterfall calculent la FFT dans le navigateur ([sdk/dsp.js](../../spulse/static/sdk/dsp.js), sans bibliothèque ; vérifiée contre numpy). La puissance est `|X[k]|² / (Σ fenêtre)²` : une sinusoïde complexe d'amplitude A affiche A² (0 dB pour A = 1). Un complexe donne `nfft` points de −fs/2 à +fs/2 ; un réel, `nfft/2 + 1` points de 0 à fs/2. Seuls les `nfft` premiers échantillons de la trame sont utilisés (complétés par des zéros si la trame est plus courte). Avec `fs: 1` les fréquences sont normalisées (cycles par échantillon) ; sinon l'axe est en `unit` avec préfixe (kHz, MHz).
- **Taille de trame** : un tap garde `max_elmts` éléments (deux par échantillon complexe). Pour une FFT de `nfft` points, déclarer au moins `2 * nfft` éléments.
- **Décimation** : un tap ne copie qu'une trame sur `every` et n'en envoie qu'`fps` par seconde ; les widgets montrent la dernière trame reçue, pas tout le flux. `iq-time` indique quand il affiche le min et le max de chaque colonne de pixels.
- **Thème** : les couleurs viennent des variables CSS de la page (clair et sombre).

### Période de rafraîchissement

Chaque widget de signal a une propriété `refresh` (millisecondes ; 0 : à chaque trame reçue). Dans le panneau d'engrenage elle se règle avec un **curseur à échelle logarithmique** (de 20 ms à 5 s, 0 à l'extrême gauche) relié à un champ numérique. Le widget n'affiche alors qu'une trame par période, la plus récente. La page demande aussi au serveur de ne pas envoyer plus souvent (opération `rate` du [protocole](protocole.md)) : un affichage lent ou distant consomme moins de réseau. Si plusieurs widgets lisent la même source, le serveur envoie au rythme du plus rapide, et chaque widget garde sa propre période.

**La période n'influence pas le débit de la séquence** : le thread de la séquence copie une trame sur `every` quand le tap est observé, quelle que soit la période ; seuls l'envoi et le dessin en dépendent. Mesure : [taps.md](taps.md#coût-pour-la-séquence).

### Zoom et déplacement

Les plots (`iq-time`, `periodogram`, `waterfall`, `constellation`) se zooment et se déplacent à la souris, au clavier et au toucher :

| Geste | Effet |
| --- | --- |
| molette | zoom sur l'axe horizontal, autour du pointeur (la valeur sous le pointeur ne bouge pas) ; la constellation zoome ses deux axes |
| Maj + molette | zoom sur l'axe vertical (pour le waterfall : les lignes de l'historique) |
| Ctrl + molette (ou pincement sur un pavé tactile) | les deux axes |
| glisser | déplace la vue ; un glissé horizontal ne fige pas l'échelle verticale automatique |
| double-clic ou touche `0` | revient à la vue automatique |
| flèches, `+` et `-` (plot sélectionné au clavier) | déplacer, zoomer |
| deux doigts | pincement : zoom horizontal |

Hors du cadre du tracé (graduations), la molette fait défiler la page normalement. Un repère « zoomed · double-click to reset » apparaît tant que la vue n'est pas automatique. Dans `iq-time`, zoomer sur le temps ré-ajuste l'échelle verticale aux échantillons visibles (sauf si vous l'avez déplacée ou fixée). La vue n'est pas mémorisée : elle revient à l'automatique si le widget est reconstruit (changement de réglage).
- Essayer : `.venv/bin/python examples/signals.py --layout examples/layouts/signal.json` ([signals.py](../../examples/signals.py)).

## Résumé de la séquence

Le widget `sequence-summary` affiche les chiffres de toute la séquence en tuiles : durée de fonctionnement (`uptime`), trames traitées (`frames`), trames par seconde (`fps`), un débit par `add_rate` (`rates`), temps de séquence par trame (`perframe`), charge de calcul avec sa jauge (`load`), niveau de la FIFO radio (`fifo`, seulement s'il y en a une) et mémoire des sockets (`mem`). Ce sont les tuiles que le `top` affichait au-dessus de son tableau, calculées de la même façon ; dans un dashboard, le `top` ne les montre plus (`"props": {"summary": true}` les remet).

| Propriété | Défaut | Rôle |
| --- | --- | --- |
| `items` | toutes | tuiles affichées, dans l'ordre de la liste ; `"rates"` donne un débit par tuile, `"rate:<nom>"` un seul débit. Dans l'engrenage : une case à cocher par tuile |
| `labels` | – | libellés à changer, par tuile : `{"fps": "Trames / s", "rate:crc_ok": "CRC OK"}` |
| `columns` | 0 | tuiles par ligne (0 : selon la largeur) |

```json
{"id": "summary", "type": "sequence-summary", "x": 0, "y": 4, "w": 12, "h": 2,
 "props": {"items": ["fps", "rate:crc_ok", "load"], "labels": {"fps": "Trames / s"}}}
```
Sources : `task_stats` (rôle `stats`) et `graph` (rôle `graph`, pour la mémoire des sockets), trouvées seules.

## Contrôle de séquence

Le widget est une barre de boutons ronds comme dans un lecteur : ⏸ / ▶ (pause et reprise), ■ (arrêt : **deux clics** — le premier transforme le bouton en pastille rouge « ✓ Confirm » pendant 3 s, y compris sous la souris ; le second arrête), ↺ (remise à zéro des statistiques), puis l'état (Running, Paused, Stopped). Les pastilles d'état des widgets `graph` et `top` suivent aussi : « paused » ou « stopped » au lieu de « running » (StreamPU ne sait pas que la boucle a cessé d'appeler la séquence : l'état vient du contrôle de séquence). Chaque bouton a une infobulle et un `aria-label` ; tous sont grisés une fois la séquence arrêtée.

StreamPU ne sait ni mettre en pause ni arrêter une séquence de l'extérieur : `exec_n_times` va au bout de son lot. La boucle du script interroge donc SPUlse avant chaque lot :

```python
run = monitor.add_run_control()      # avant monitor.start()
while run.gate():                    # False une fois la séquence arrêtée
    run.exec(seq, 1000)              # exec_n_times(1000) en marche ; le pas à pas demandé par la page en pause
```
`gate()` bloque pendant la pause, rend `False` après l'arrêt, et remet les statistiques à zéro entre deux lots, sur le thread qui exécute la séquence (les compteurs d'une tâche ne doivent pas être remis à zéro pendant qu'elle s'exécute). Une demande est donc prise en compte à la prochaine frontière de lot : plus le lot est petit, plus la réaction est rapide. Le temps passé en pause n'est pas compté dans les durées des tâches ; les débits tombent à 0.

- **Arrêt définitif** : après « Stop », la boucle se termine et la séquence ne redémarre pas depuis la page. `run.stop()` fait la même chose depuis le script.
- **Sans `gate()`** dans la boucle, les demandes de la page n'ont aucun effet : la boucle doit l'appeler.
- **Sources** : `control:sequence` (0 arrêtée, 1 en marche, 2 en pause) et `control:sequence_reset` (action). Sans `add_run_control()`, le widget affiche « source non déclarée ».
- **Droits** : tout client connecté peut piloter. Le serveur écoute sur 127.0.0.1 par défaut ; la restriction par rôle viendra avec le mode Debug (phase 3).
- **Limite** : la remise à zéro ne couvre que les tâches du thread 0 (comme l'introspection actuelle).
