# Plan — SPUlse : observation et pilotage web des séquences StreamPU

Version du 15 novembre 2026. Document vivant, avec ses schémas : https://claude.ai/artifact/G5MY49KaMNRQSirmYzCUB1

## Vision et positionnement

SPUlse est l'outil d'observation et de pilotage web des séquences StreamPU ; l'éditeur WYSIWYG est un confort posé dessus, pas le cœur du projet.

- **Le besoin** : StreamPU n'a pas d'équivalent aux « QT GUI sinks » de GNU Radio. Chaque projet refait ses courbes ou son serveur, comme le Monitor écrit pour l'ADSB (`adsb/monitor`).
- **L'originalité** : réunir sur une même page l'observabilité des performances (latence par tâche, part du temps, débits, FIFO), la visualisation du signal (IQ, spectre) et le pilotage (paramètres en direct).
- **L'usage visé** : poste de mise au point du développeur, affichage à distance d'un récepteur sans écran, démos et TP.
- **Le point de départ** : l'introspection du Monitor ADSB (export dot, tâches, types et tailles de sockets, contrôles, rates) est déjà générique ; `mountGraph` et `mountTop` sont déjà des composants intégrables.

**Le voisin.** [AFF3CT-Analyzers](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/) (Visio pour le signal, Debug pour le parallélisme) est une application de bureau Qt, liée en C++ au programme, sans accès à distance ni Python. SPUlse est complémentaire : web, Python, pilotage des paramètres et page composable.

Principe directeur : une bibliothèque de widgets solide et un layout déclaratif apportent l'essentiel de la valeur. L'éditeur visuel vient ensuite, sur le même format de layout.

## Principes d'architecture

Un seul moteur de rendu sert à la fois la page d'exploitation et l'éditeur : l'édition se fait sur la page en marche, avec les vraies données.

Architecture (schéma dans le document vivant) :

- **Processus Python**
  - Séquence StreamPU : tâches et sockets, `stats = True`.
  - Taps (hooks C++) : hook `post` sur la tâche, copie vers un ring buffer.
  - SPUlse (Python) : stats, sources, contrôles ; serveur REST + WebSocket. Lit les compteurs de stats de la séquence et les taps.
- **Navigateur** (relié à SPUlse par REST + WebSocket : stats, trames binaires, layout)
  - Moteur de rendu : lit le layout JSON, place les widgets.
  - Widgets : Web Components abonnés à une source.
  - Mode édition : palette, inspecteur, sauvegarde du layout.

SPUlse lit les compteurs des tâches et les taps, puis sert le graphe, le layout et les flux au navigateur ; le mode édition renvoie le layout modifié à SPUlse, qui l'écrit dans le fichier JSON.

- **Layout déclaratif** : un fichier JSON (grille, widgets, sources, propriétés) sauvegardé à côté du script ; éditable à la main comme dans l'éditeur.
- **Sans build** : modules ES et bibliothèques dans `vendor/`, servis par le paquet Python ; `pip install` suffit, aucun Node.js.
- **Un Web Component par widget** : chaque widget est isolé, et un plugin est un simple fichier `.js` déposé.
- **Transport** : REST pour les métadonnées (graphe, layout, contrôles), WebSocket pour les flux, en trames binaires `Float32Array` pour les vecteurs. Le `ThreadingHTTPServer` actuel ne gère pas les WebSocket.
- **Bibliothèques** : gridstack.js (placement), uPlot (courbes temps réel), canvas brut (constellation, waterfall), dagre ou elkjs (graphe).
- **Décimation côté serveur** ; FFT dans le navigateur, ou numpy côté serveur pour les moyennages lourds.

## Modèle de sources et API Python

Un widget ne connaît pas StreamPU : il s'abonne à une source typée, et l'éditeur ne propose que les sources compatibles avec le widget.

| Type de source | Exemples | Transport | Widgets compatibles |
| --- | --- | --- | --- |
| `graph` | topologie séquence / pipeline | REST, à la connexion | graphe |
| `task_stats` | n_calls, durées avg/min/max, part du temps | WebSocket JSON, chaque période | top, histogramme de latence, timeline |
| `scalar` (+ historique) | rates, niveau de FIFO, valeur sondée | WebSocket JSON | tuile KPI, jauge, courbe, alarme |
| `control` | gain, seuil, F | REST GET/POST + diffusion WebSocket | slider, champ, toggle, select, bouton |
| `vector` / `complex_vector` | une trame de socket via un tap | WebSocket binaire (Float32Array) | IQ temporel, constellation, périodogramme, waterfall, œil, tableau |
| `records` | enregistrements à champs nommés : trames décodées, positions, logs | WebSocket JSON | console, tableau d'événements, carte |

Chaque widget déclare un manifeste : types de source acceptés et JSON Schema de ses propriétés. L'inspecteur de l'éditeur est généré depuis ce schéma.

API Python visée, compatible avec l'existant :

```python
pulse = spulse.SPUlse(seq, layout="adsb_dashboard.json", port=8050)
pulse.add_control("gain", radio.rx_gain, gmin, gmax, unit="dB", on_change=set_gain)
pulse.add_rate("crc_ok", sink.send, label="CRC OK frames")
pulse.tap(radio["receive::Y_N"], name="iq_raw", every=10, max_elmts=4096)
pulse.start()
```

Layout produit par l'éditeur (ou écrit à la main) :

```json
{"grid": {"cols": 12, "rowHeight": 40},
 "widgets": [
  {"type": "graph", "x": 0, "y": 0, "w": 8, "h": 10},
  {"type": "slider", "x": 0, "y": 10, "w": 3, "h": 2, "source": "control:gain"},
  {"type": "periodogram", "x": 3, "y": 10, "w": 9, "h": 6, "source": "tap:iq_raw", "props": {"nfft": 1024, "avg": 400}}]}
```

**Les taps.** Un tap observe une socket par un hook `post` de la tâche, comme dans AFF3CT-Visio : la copie se fait sur le thread qui vient d'exécuter la tâche, sans modifier le graphe. Il s'installe après la construction de l'exécution, donc à la volée depuis l'interface (clic sur une socket du graphe, puis « observer »). Ordre de grandeur mesuré par AFF3CT-Analyzers : environ 0,2 µs par exécution pour une copie de 4 Kio. Un « collector » (module inséré dans le flux) reste possible quand l'observation doit apparaître dans le graphe.

**Vérification faite le 15 novembre 2026 (StreamPU 1.0.3.post14, [suivi phase 2](suivi/phase-2.md)) : StreamPU n'expose aucun hook pre/post sur une tâche, ni en Python ni dans les en-têtes C++.** Seul le collector fonctionne aujourd'hui, en Python pur : un `Stateless` avec un codelet Python, branché sur une socket. Il coûte environ 0,2 µs par trame s'il ne fait rien et 2 µs s'il copie 8 Kio, mais il prend le GIL à chaque trame, ce qui le rend sensible aux autres threads Python. Il ne peut pas être ajouté à une séquence déjà construite. Un vrai hook C++ (proposé aux mainteneurs) lèverait ces limites.

## Modes d'exécution et points d'observation

SPUlse exécute la même chaîne en deux modes : Debug, mono-thread, pour inspecter et arrêter ; Fast, multi-thread, pour la performance. Les breakpoints n'existent qu'en Debug.

| | Debug | Fast |
| --- | --- | --- |
| Exécution | séquence mono-thread | pipeline multi-étages, tâches répliquées |
| Actions des points d'observation | arrêter, capturer, compter, journaliser | capturer, compter, journaliser |
| Pas à pas | tâche suivante, trame suivante, N exécutions | non |
| Stats utiles | durée de chaque tâche, base du découpage | débit par étage, remplissage des adaptateurs |
| Configuration | aucune | éditeur de pipeline |

Passer d'un mode à l'autre reconstruit l'exécution à partir de la même description du graphe. SPUlse construit donc lui-même la séquence ou le pipeline à partir des tâches de départ, au lieu de recevoir une séquence déjà construite :

```python
pulse = spulse.SPUlse(firsts=[radio.receive], layout="adsb_dashboard.json")
pulse.run(mode="debug")   # ou mode="fast" : découpage lu dans le layout
```

**Points d'observation.** Breakpoint et trigger sont un seul objet : une condition évaluée par un hook à l'exécution d'une tâche, puis une action.

- **Livré en avance (16 nov. 2026, [suivi](suivi/phase-2.md))** : point d'arrêt sur une tâche, avec ou sans condition sur les données (expression restreinte évaluée après la tâche, Alt + clic dans le graphe, widget `breakpoints`), explorateur de sockets (`socket-explorer`). Reste : conditions sur compteurs et durée, actions autres que l'arrêt, options de trigger.
- **Conditions** : sur les données d'une socket (`max(abs(x)) > 0.8`, `x[0] == 0`, `any(isnan(x))`), sur les compteurs (`n_calls == 1000`, toutes les N exécutions), sur la durée (« la tâche dépasse 50 µs »).
- **Actions** : arrêter (Debug uniquement), capturer les sockets et continuer, compter, journaliser dans une source `records`.
- **Coût** : prédicats rapides en C++ (réductions, comparaisons, compteurs, durée), saisis comme une petite expression ; prédicats Python possibles, échantillonnés et signalés comme coûteux.
- **Options de trigger**, reprises d'AFF3CT-Visio : armement Normal, One-shot ou Auto, holdoff, hystérésis, historique avant déclenchement.
- **En pause** : la tâche est mise en évidence dans le graphe, l'inspecteur de sockets montre ses entrées et sorties, et les widgets branchés affichent les données de l'instant. Le temps de pause est exclu des stats.
- **Sources temps réel** (USRP) : un arrêt perd des échantillons ; « capturer » est proposé par défaut et l'arrêt est signalé.
- **Droits** : arrêter, pas à pas et reconstruction sont réservés aux connexions locales ou à un rôle « pilote ».

**Éditeur de pipeline.** Ce widget affiche la séquence et permet de placer les frontières d'étages, le nombre de threads par étage et la taille des adaptateurs.

- **Prédiction avant d'appliquer**, à partir des durées mesurées en Debug : le débit est borné par l'étage le plus lent, soit le minimum sur les étages de threads ÷ durée de l'étage.
- **Découpage suggéré** : proposition de frontières équilibrées pour un nombre de cœurs donné.
- **Appliquer** reconstruit le pipeline en Fast ; le débit mesuré s'affiche à côté du débit prédit.
- **Validation** : refus des découpages impossibles (module à état répliqué, étage non contigu). Les règles exactes de StreamPU sur les étages et le clonage des modules sont à vérifier.
- **Export** de la configuration en JSON (dans le layout) et en code Python pour la production.

## Catalogue de widgets

Six widgets solides suffisent pour la première version utile ; les autres arrivent par lots, puis par plugins.

| Widget | Source | Priorité | Origine |
| --- | --- | --- | --- |
| Graphe de séquence / pipeline | `graph` + `task_stats` | P1 | port de `mountGraph` |
| Top des tâches (style htop) | `task_stats` | P1 | port de `mountTop` |
| Contrôles : slider, champ, toggle, select, bouton | `control` | P1 | sliders existants, étendus |
| Tuile KPI + sparkline | `scalar` | P1 | rates existants |
| Jauge (FIFO, charge) | `scalar` | P1 | niveau de FIFO existant |
| Contrôle de séquence : start/stop/pause, reset des stats | — | P1 | nouveau |
| Périodogramme | `complex_vector` | P2 | demandé |
| Waterfall / spectrogramme | `complex_vector` | P2 | proposé |
| Constellation | `complex_vector` | P2 | demandé |
| IQ temporel | `complex_vector` | P2 | demandé |
| Tableau de socket | `vector` | P2 | demandé |
| Histogramme de latence par tâche | `task_stats` (échantillons) | P3 | proposé : montre la gigue |
| Timeline par thread / étage + remplissage des adaptateurs | `task_stats`, `scalar` | P3 | proposé : pipelines |
| Diagramme de l'œil, histogramme d'amplitude | `vector` | P3 | proposé : synchro et seuil |
| Voyant d'alarme sur seuil | `scalar` | P3 | proposé |
| Console / tableau d'événements | `records` | P3 | proposé : trames décodées |
| Texte / Markdown | — | P3 | proposé : annoter une page opérateur |
| Carte : fond nu + couches | `records` | P3 | proposé : générique, l'utilisateur ajoute ses couches |
| Inspecteur de sockets | `vector` | Debug | proposé : entrées et sorties d'une tâche en pause ou capturée |
| Points d'observation : liste, armement, pas à pas | `records` | Debug | proposé : breakpoints et triggers unifiés |
| Éditeur de pipeline | `graph` + `task_stats` | P3 | proposé : frontières d'étages, threads, débit prédit |
| Heatmap temps × fréquence | `vector` | P3 | AFF3CT-Visio : grille de ressources OFDM |

P1 et P2 arrivent aux phases 1 et 2, Debug avec la phase 3, P3 en phase 4. Options communes reprises d'AFF3CT-Visio : points idéaux sur la constellation, indicateur de décimation quand une trame dépasse la largeur en pixels, axe « synoptique » (log) pour la timeline.

**Règle de généricité.** Aucun widget ne connaît un domaine métier : le métier vit dans la configuration des sources, des champs et des couches, jamais dans le code d'un widget.

**La carte, exemple de cette règle.** Le widget n'affiche qu'un fond de carte : tuiles en ligne ou fond hors ligne, centre et zoom configurables. L'utilisateur y ajoute des couches, chacune liée à une source `records` :

- **Points** : une position par enregistrement, avec libellé et couleur.
- **Traces** : l'historique des positions regroupé par identifiant.
- **Zones et cercles** : périmètres fixes ou issus d'une source (portée d'un récepteur, par exemple).

Dans l'inspecteur, l'utilisateur associe les champs de la source aux rôles de la couche (lat, lon, id, libellé, couleur, durée de rémanence). Pour l'ADSB, les avions sont une couche « traces » liée aux trames décodées, sans aucun code propre à l'ADSB. Leaflet, distribué en un seul fichier, convient au principe du sans build.

## Créer un plugin

Un plugin est un dossier déposé, sans build ni modification de SPUlse ; pour un widget, un seul fichier JS suffit.

Les widgets intégrés sont eux-mêmes écrits comme des plugins, avec la même API publique. L'API est donc testée dès la phase 1, et chaque widget intégré sert d'exemple.

```
mon_plugin/
  plugin.json     # nom, version, apiVersion, widgets fournis
  ma_jauge.js     # un widget = un Web Component
  sources.py      # optionnel : sources calculées côté Python
```

**Côté navigateur**, un widget hérite d'une classe de base fournie par SPUlse. Celle-ci gère l'abonnement aux sources, le redimensionnement, le thème clair ou sombre, le mode édition et l'affichage des erreurs. L'auteur n'écrit que le manifeste et le rendu :

```js
import { Widget } from "/spulse/sdk.js";

export default class MaJauge extends Widget {
  static manifest = {
    type: "ma-jauge", label: "Ma jauge",
    accepts: ["scalar"],                       // sources compatibles (ou `sources: {rôle: {accepts}}` pour plusieurs entrées)
    props: { type: "object", properties: {     // JSON Schema → inspecteur
      max: { type: "number", default: 100 } } }
  };
  onData(value) { this.value = value; this.requestRender(); }
  render(ctx) { /* canvas, SVG ou DOM */ }
}
```

**Côté Python**, un plugin peut déclarer des sources calculées (décodage, agrégation, conversion d'unités) sans écrire de C++ :

```python
@pulse.source("avions", type="records", period=0.5)
def avions():
    return [{"id": a.icao, "lat": a.lat, "lon": a.lon} for a in table.values()]
```

**Faciliter l'écriture :**

- **Gabarit** : `spulse new-plugin ma_jauge` génère le dossier, le manifeste et un widget minimal.
- **Bac à sable** : une page qui alimente le widget avec des sources simulées (scalaire, bruit IQ, enregistrements). On développe sans séquence en cours d'exécution.
- **Rechargement à chaud** en mode développement : le widget se met à jour dès que le fichier est enregistré.
- **Utilitaires du SDK** : formatage des unités, échelles, palette, canvas haute résolution, accès à uPlot et Leaflet.
- **Erreurs isolées** : un plugin qui plante affiche son erreur dans son cadre, sans casser la page.

**Chargement et partage** : `pulse.add_plugin("chemin/mon_plugin")` pour un projet ; un dossier utilisateur pour ses plugins personnels ; un paquet pip avec un point d'entrée `spulse.plugins` pour les distribuer. Le champ `apiVersion` du manifeste permet de signaler un plugin incompatible au lieu de le laisser planter.

## Feuille de route

Sept phases, dans l'ordre : l'outil devient utile dès la phase 2, le débogage arrive en phase 3, et l'éditeur seulement en phase 5.

| Phase | Livrables | Critère de passage |
| --- | --- | --- |
| 0 · Extraction et socle | paquet séparé, modèle de sources, WebSocket ; pages graph et top actuelles portées sur le socle | Monitor ADSB porté sans régression |
| 1 · Moteur de rendu et widgets P1 | layout JSON écrit à la main, API publique de widget ; graphe, top, contrôles, KPI, jauge, contrôle de séquence | Dashboard ADSB décrit en layout JSON |
| 2 · Taps et widgets signal (P2) | taps par hook, ajoutés depuis le graphe, trames binaires ; périodogramme, waterfall, constellation, IQ, tableau | Validé sur 2 séquences non ADSB, tap négligeable |
| 3 · Mode Debug et points d'observation | séquence mono-thread, breakpoints conditionnels, pas à pas ; inspecteur de sockets ; capturer, compter, journaliser | Breakpoint conditionnel posé sur l'ADSB en Debug |
| 4 · Mode Fast, éditeur de pipeline, widgets P3 | découpage en étages, débit prédit puis mesuré ; latence, timeline, œil, alarmes, événements, carte, heatmap | Débit mesuré proche du débit prédit |
| 5 · Éditeur WYSIWYG | palette, glisser-déposer (gridstack.js) ; inspecteur généré du JSON Schema, sauvegarde du layout | Dashboard complet créé sans écrire de JSON |
| 6 · Ouverture | kit plugin (gabarit, bac à sable), export de page autonome ; proposition du tap et de SPUlse aux mainteneurs StreamPU | Widget tiers chargé depuis un simple fichier .js |

Le pas à pas du mode Debug (tâche, trame, N trames), la position dans le graphe et l'inspecteur de sockets de la tâche courante ont aussi été livrés en avance, pendant la phase 2 ([guide](guide/debug.md)) : la boucle de l'utilisateur appelle `run.exec`, et SPUlse ne construit pas encore la séquence lui-même. Les points d'arrêt, la reconstruction Debug/Fast et la création de la séquence par SPUlse restent à la phase 3.

L'inspecteur d'un widget (généré du JSON Schema de son manifeste) a été livré en avance, pendant la phase 2, à la demande de l'utilisateur : réglages en direct, sans enregistrement. L'éditeur de la phase 5 s'appuiera dessus pour le placement, la palette et la sauvegarde du layout.

On ne passe à la phase suivante qu'une fois le critère de passage atteint ; aucune durée n'est fixée à ce stade.

## Risques et parades

Le risque principal est que le projet devienne un projet d'éditeur d'interface ; l'éditeur est donc placé après les widgets et les taps.

| Risque | Conséquence | Parade |
| --- | --- | --- |
| L'éditeur WYSIWYG absorbe l'effort | peu de widgets, outil peu utile | layout déclaratif d'abord ; éditeur en phase 5, sur le même format |
| Hypothèses ADSB dans le cœur (ex. isolation par `fifo_level`) | outil non générique | isolation configurable ; validation sur 2 séquences non ADSB dès la phase 2 |
| Le tap ralentit la séquence | mesures faussées | best effort, sans verrou, décimation côté serveur ; surcoût mesuré dans les stats |
| Lecture concurrente des buffers de socket | données corrompues, plantage | jamais de lecture directe : passage obligatoire par un tap |
| Introspection limitée au thread 0 (`get_tasks_per_threads()[0]`) | pipelines mal représentés | couvrir tous les threads et étages avec le mode Fast (phase 4) |
| Communauté StreamPU restreinte | maintenance portée seul | sans build, peu de dépendances, contact tôt avec les mainteneurs |
| Concurrence de Panel/Bokeh, Dash, Grafana | doublon perçu | miser sur l'intégration native (graphe, stats, taps) et le temps réel IQ |
| Recouvrement avec AFF3CT-Analyzers | doublon perçu, effort dispersé | contact des auteurs avant la phase 0 ; positionnement web, Python, pilotage ; réutiliser leur couche probe si la licence le permet |
| Reconstruction Debug ↔ Fast | modules à état, clonage refusé | SPUlse construit l'exécution depuis les tâches de départ ; découpage validé avant application |
| Arrêt d'une séquence temps réel | perte d'échantillons | arrêt en Debug seulement ; capture proposée par défaut |

## Décisions ouvertes et prochaines actions

Ces décisions sont à trancher avant la phase 0 ; le reste du plan n'en dépend pas.

**Décisions ouvertes**

- Nom et emplacement du paquet : dépôt indépendant, ou module proposé à StreamPU ?
- ~~Serveur WebSocket~~ : tranché le 15 novembre 2026, `websockets` (pur Python, léger), dans un thread asyncio à côté du serveur HTTP conservé pour REST et statique.
- Aide pour les composants : Web Components natifs seuls, ou Lit / Preact sans build ?
- Taps et points d'observation : hooks de StreamPU utilisés directement, ou couche probe partagée avec AFF3CT-Analyzers ?
- Mode Fast : quelles règles StreamPU imposent au découpage en étages et au clonage des modules ?

**Prochaines actions**

- [ ] Choisir deux séquences de validation non ADSB (ex. une chaîne AFF3CT, un pipeline multi-étages, `example/monitor_toy.py`)
- [x] Extraire `adsb/monitor` dans le nouveau paquet, sans changer le comportement (phase 0, terminée le 15 novembre 2026)
- [ ] Définir le protocole : messages WebSocket JSON (fait, [protocole](guide/protocole.md)) et format des trames binaires (à faire avec les taps, phase 2)
- [x] Écrire le format de layout JSON et le manifeste de widget (JSON Schema) (phase 1 étape 1, [layout](guide/layout.md), [widgets](guide/widgets.md))
- [ ] Prendre contact avec les mainteneurs de StreamPU
- [ ] Prendre contact avec les auteurs d'AFF3CT-Analyzers
- [x] Vérifier l'API de hook de StreamPU et son accès depuis Python (pas de hook ; collector Python seul, voir ci-dessus)

## Sources

- [AFF3CT-Analyzers, accueil](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/)
- [AFF3CT-Analyzers, 4.2 Taps and collectors](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/explanation/4-2-taps-and-collectors/)
- [AFF3CT-Analyzers, 4.9 In-process by design](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/explanation/4-9-in-process-by-design/)
- Code du Monitor existant : `adsb/monitor/monitor.py`, `adsb/monitor/static/adsb-monitor.js`
