# Suivi — Phase 1 : moteur de rendu et widgets P1

**Phase terminée le 15 novembre 2026.** Critère de passage : le dashboard ADSB est décrit en layout JSON (atteint sur la chaîne ADSB sans radio, validé par l'utilisateur ; l'essai avec la vraie radio USRP reste à faire).

| Étape | Statut | Résumé |
| --- | --- | --- |
| 1 · Format de layout et manifeste de widget | Terminée (15 nov. 2026) | schémas JSON, validation Python, exemples, guide |
| 2 · Classe de base `Widget` et moteur de rendu | Terminée (15 nov. 2026) | lit un layout, place les widgets, abonne aux sources |
| 3 · Graphe et top en widgets | Terminée (15 nov. 2026) | ports de `mountGraph` / `mountTop` sur l'API publique |
| 4 · Contrôles, KPI, jauge | Terminée (15 nov. 2026) | slider, champ, toggle, select, bouton ; tuile + sparkline ; jauge |
| 5 · Contrôle de séquence | Terminée (15 nov. 2026) | start/stop/pause, reset des stats |
| 6 · Dashboard ADSB en layout JSON | Terminée, validée par l'utilisateur (15 nov. 2026) | critère de passage atteint |

Le découpage sera confirmé au début de chaque étape.

## Étape 1 · Format de layout et manifeste de widget

**Livrables**
- [spulse/schemas/layout.schema.json](../../spulse/schemas/layout.schema.json) et [manifest.schema.json](../../spulse/schemas/manifest.schema.json) : JSON Schema du layout et du manifeste.
- [spulse/layout.py](../../spulse/layout.py) : `load_layout(chemin)` et `check_layout(dict)`, qui contrôlent ce qu'un schéma n'exprime pas (grille, chevauchements, identifiants uniques). Sans dépendance.
- [examples/layouts/monitor.json](../../examples/layouts/monitor.json) (graphe + top, comme les pages actuelles) et [adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json) (cible du critère de passage : sélection de widgets qui n'existent pas encore).
- [tests/test_layout.py](../../tests/test_layout.py) : 9 tests.
- Guide : [layout.md](../guide/layout.md), [widgets.md](../guide/widgets.md).

**Décisions**
- Un layout garde le format du plan, avec `version`, `title`, `grid.gap`, `id` et `title` de widget en plus.
- Le manifeste gagne `sources` (rôles nommés) à côté de `accepts`, pour les widgets à plusieurs sources comme le graphe. Le plan est à ajuster en ce sens.
- Source omise : utilisée si elle est unique pour le type accepté, erreur sinon (appliqué à l'étape 2).

**Vérifié** : 15 tests passent (6 de la phase 0 et 9 nouveaux) ; les deux layouts d'exemple valident contre le schéma et les contrôles Python ; le schéma refuse les layouts faux (version, taille nulle, source mal formée, champ inconnu) ; les contrôles Python détectent débordement, chevauchement, identifiant en double et `source` avec `sources`.

**Non vérifié** : rien n'affiche encore de layout. Les règles « source incompatible » et « propriété inconnue » seront appliquées par le moteur (étape 2). `adsb_dashboard.json` n'est qu'un schéma de la cible tant que les widgets n'existent pas.

## Comment vérifier l'avancée (état à la fin de l'étape 1)

Pas de visuel à cette étape : ce sont des formats et leur validation.
1. **Tests** : `.venv/bin/python -m pytest` : 15 OK. (`jsonschema` doit être dans le venv : `.venv/bin/pip install -e ".[dev]"`.)
2. **Lire** : [docs/guide/layout.md](../guide/layout.md) puis [docs/guide/widgets.md](../guide/widgets.md), et ouvrir [examples/layouts/adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json). Dans VS Code, l'autocomplétion du `$schema` doit proposer les champs.
3. **Valider à la main** : `.venv/bin/python -c "import spulse; print(len(spulse.load_layout('examples/layouts/adsb_dashboard.json')['widgets']), 'widgets')"` affiche `8 widgets`.
4. **Casser un layout** : dans une copie, mettre deux widgets au même endroit ; `load_layout` doit lever une `ValueError` qui dit lequel chevauche lequel.

## Étape 2 · Classe de base `Widget` et moteur de rendu

**Livrables**
- SDK dans [spulse/static/sdk/](../../spulse/static/sdk/) : `logic.js` (manifestes, liaison des sources, propriétés ; sans DOM), `connection.js` (une connexion WebSocket partagée, repli HTTP, valeurs en cache, `set`), `widget.js` (classe `Widget`, `registerWidget`), `engine.js` (`mount` : lit le layout, place les widgets sur la grille CSS, lie les sources, isole les erreurs).
- Premier widget intégré : [source-view](../../spulse/static/widgets/source-view.js) (valeur brute d'une source), écrit avec l'API publique.
- Page [/dashboard](../../spulse/static/dashboard.html), layout par défaut [spulse/layouts/default.json](../../spulse/layouts/default.json).
- Serveur : paramètre `layout=` de `SequenceMonitor` (chemin ou dict, validé), `GET /api/layout`, `GET /api/source?id=`, préfixe `/spulse/` pour les modules.
- Correctif : le serveur WebSocket loguait une exception quand un client partait sans trame de fermeture (onglet fermé) ; ignoré proprement.
- Outils : [scripts/browser_check.py](../../scripts/browser_check.py) (ouvre une page dans Chrome sans fenêtre, affiche le texte, les erreurs de console, une capture) ; options `--layout`, `--port`, `--no-ws` de [examples/monitor_streampu.py](../../examples/monitor_streampu.py).
- Tests : [tests/js/logic_test.mjs](../../tests/js/logic_test.mjs) via [tests/test_js.py](../../tests/test_js.py) (25 contrôles de la logique JS, exécutés par JavaScriptCore), [tests/test_browser.py](../../tests/test_browser.py) (séquence réelle + Chrome : WebSocket puis repli HTTP).
- Guide : [widgets.md](../guide/widgets.md) (écrire un widget), [layout.md](../guide/layout.md) (afficher un layout), [api-http.md](../guide/api-http.md).

**Vérifié**
- 18 tests passent, dont les deux de bout en bout dans Chrome : page affichée, valeurs reçues, aucune erreur de console, statut `ws` puis `http` quand le WebSocket est désactivé.
- Layout volontairement faux (type inconnu, source inconnue, propriété inconnue ou hors bornes, source omise ambiguë) : chaque erreur s'affiche dans le cadre du widget, le widget valide reste affiché (capture examinée).
- Régression ADSB : 11 contrôles sur 11 toujours OK ; `/graph` et `/top` s'affichent dans Chrome avec les stats en WebSocket (rattrape le point « rendu navigateur » de la phase 0).

**Non vérifié**
- Thème sombre du tableau de bord (variables définies, pas de capture examinée).
- Reconnexion après redémarrage du serveur (code écrit : rechargement de la page si l'identifiant du graphe change ; non testé).
- Un widget qui lève une exception dans `render` (le code l'attrape ; pas de test).
- Safari et Firefox (seul Chrome est utilisé).

## Comment vérifier l'avancée (état à la fin de l'étape 2)

1. **Tests** : `.venv/bin/python -m pytest` : 18 OK (les 2 tests de navigateur demandent Chrome dans `/Applications`, sinon ils sont ignorés).
2. **Voir la page** : `.venv/bin/python examples/monitor_streampu.py`, puis ouvrir `http://127.0.0.1:8050/dashboard`. Deux cadres, `task_stats` et `graph`, avec le JSON qui se met à jour chaque seconde.
3. **Voir les erreurs** : écrire un layout avec un type inconnu (`"type": "nope"`), une source inexistante, une propriété fausse (`"props": {"maxChars": 5}`) ; `.venv/bin/python examples/monitor_streampu.py --layout mon_layout.json`. Chaque cadre fautif affiche son message en rouge, les autres restent affichés.
4. **Voir le repli** : `.venv/bin/python examples/monitor_streampu.py --no-ws` ; la page marche pareil. Dans la console du navigateur : `__spulse.conn.status` vaut `"http"` (ou `"ws"` avec le WebSocket).
5. **Contrôle automatique sans ouvrir de navigateur** : `.venv/bin/python scripts/browser_check.py http://127.0.0.1:8050/dashboard --screenshot /tmp/page.png` (serveur lancé) : affiche le texte de la page et la capture.
6. **Régression ADSB** : `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py` : 11 OK.

## Étape 3 · Graphe et top en widgets

**Livrables**
- [spulse/static/widgets/graph.js](../../spulse/static/widgets/graph.js) et [top.js](../../spulse/static/widgets/top.js) : widgets `graph` et `top`, écrits avec l'API publique (manifeste avec rôles `graph` et `stats`, propriétés `mode`, `aggregate`, `direction`). Base commune : [legacy.js](../../spulse/static/widgets/legacy.js).
- [spulse/static/spulse.js](../../spulse/static/spulse.js) : `mountGraph` et `mountTop` lisent leurs données par un `feed` (option `feed`). Par défaut le feed est le serveur, comme avant : `/graph` et `/top` ne changent pas.
- Layout par défaut de `/dashboard` : graphe et top côte à côte ; [examples/layouts/monitor.json](../../examples/layouts/monitor.json) identique.
- Test de bout en bout ajouté : [tests/test_browser.py](../../tests/test_browser.py) compare le nombre de nœuds du graphe et de lignes du top entre `/graph`, `/top` et les widgets.
- [scripts/regression_adsb.py](../../scripts/regression_adsb.py) : adapté pour tolérer l'option `feed` (seul écart voulu avec le JS d'origine, avec `watchStats`).
- Guide : [widgets.md](../guide/widgets.md) (tableau des widgets intégrés).

**Vérifié**
- 19 tests passent ; régression ADSB : 11 contrôles sur 11.
- Dans Chrome, `/dashboard` affiche le graphe (6 nœuds, flèches, couleurs par part de temps, boutons Compact/Detailed, recherche, Fit) et le top (compteurs et tableau), avec les stats qui se mettent à jour ; mêmes nombres de nœuds et de lignes que `/graph` et `/top` ; aucune erreur de console. Thème sombre : capture examinée, lisible.

**Non vérifié**
- Le graphe de l'ADSB complet dans le widget (la comparaison porte sur la séquence jouet StreamPU ; l'ADSB passe seulement la régression des données et du JS servi).
- Plusieurs widgets graphe sur une même page (le mode et l'agrégation mémorisés sont partagés par le navigateur).
- Zoom, déplacement, groupes parallèles repliables : repris tels quels du code d'origine, non manipulés ici.
- Safari, Firefox.

**Limite connue** : les titres propres aux vues (« Sequence graph », « Sequence tasks ») s'ajoutent au titre éventuel du widget ; le layout par défaut n'en met pas. Le curseur des contrôles est absent du graphe-widget jusqu'au widget `slider`.

## Comment vérifier l'avancée (état à la fin de l'étape 3)

1. **Tests** : `.venv/bin/python -m pytest` : 19 OK.
2. **Voir** : `.venv/bin/python examples/monitor_streampu.py`, puis `http://127.0.0.1:8050/dashboard` : le graphe à gauche, le top à droite, qui bougent chaque seconde. Comparer avec `http://127.0.0.1:8050/graph` et `/top` : même contenu.
3. **Thème** : `http://127.0.0.1:8050/dashboard?theme=dark`.
4. **Interagir** : dans le widget graphe, passer de Compact à Detailed, chercher « Binary », cliquer sur Fit, déplacer et zoomer ; dans le top, trier en cliquant sur une colonne, filtrer.
5. **Layout à soi** : copier [monitor.json](../../examples/layouts/monitor.json), changer `x`, `w`, ajouter `"props": {"direction": "TB"}` au graphe, relancer avec `--layout`.
6. **Régression ADSB** : `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py` : 11 OK.

## Étape 4 · Contrôles, KPI, jauge

**Livrables**
- Contrôles : [slider](../../spulse/static/widgets/slider.js), [field](../../spulse/static/widgets/field.js), [toggle](../../spulse/static/widgets/toggle.js), [select](../../spulse/static/widgets/select.js), [button](../../spulse/static/widgets/button.js), sur une base commune ([control-base.js](../../spulse/static/widgets/control-base.js)) et le comportement de [sdk/control.js](../../spulse/static/sdk/control.js) (une requête à la fois, valeurs du serveur ignorées pendant l'action, valeur alignée, refus affiché), repris du panneau de curseurs de la page `/graph`.
- Grandeurs : [kpi](../../spulse/static/widgets/kpi.js) (grand nombre et courbe) et [gauge](../../spulse/static/widgets/gauge.js) (niveau, seuils orange et rouge).
- SDK : [sdk/format.js](../../spulse/static/sdk/format.js) (formats, courbe), `Widget.meta(role)`.
- Serveur : `add_scalar(nom, lecture, label, unit, min, max)` ; scalaire `scalar:fifo.<module>` pour la FIFO d'un module isolé ; `add_control(..., momentary=True)` pour une action.
- Exemple : [examples/monitor_streampu.py](../../examples/monitor_streampu.py) déclare un curseur, un interrupteur, une liste, un bouton, un débit et une grandeur ; layout [examples/layouts/controls.json](../../examples/layouts/controls.json).
- Tests : [tests/js/control_test.mjs](../../tests/js/control_test.mjs) (24 contrôles : suivi des contrôles et formats), `test_control_widgets_drive_the_sequence` (navigateur : manipule les cinq widgets et vérifie l'effet sur la séquence).
- Outil : `browser_check.py` prend un port libre pour DevTools (un test était instable avec un port fixe).
- Guide : [widgets.md](../guide/widgets.md), [sources.md](../guide/sources.md), [demarrage.md](../guide/demarrage.md).

**Vérifié**
- 22 tests passent ; régression ADSB : 11 sur 11.
- Dans Chrome (capture examinée) : tous les widgets s'affichent, sans erreur. Un test manipule les widgets : curseur, interrupteur, liste, champ et bouton changent bien les valeurs côté serveur (idle 20, enabled 0, batch 3000), le bouton déclenche une rafale de plus de 20 000 trames, le dernier contrôle modifié l'emporte quand deux widgets visent le même.

**Non vérifié**
- Le glissement réel du curseur à la souris (le test envoie les événements `input` et `change`, pas un glissé) ; le comportement tactile.
- L'affichage d'un refus du serveur dans un widget (couvert par le test unitaire du suivi, pas dans le navigateur).
- `scalar:fifo.<module>` : le code n'a été exécuté avec aucun module à FIFO (pas de radio ici).
- Thème sombre des nouveaux widgets (variables communes, pas de capture).
- Les contrôles avec l'ADSB complet (curseurs gain, seuil, F de l'application radio).

**Limites connues**
- L'historique du KPI est celui du navigateur : il redémarre à chaque ouverture de la page.
- Un contrôle `momentary` peut être déclenché par n'importe quel client du WebSocket.

## Comment vérifier l'avancée (état à la fin de l'étape 4)

1. **Tests** : `.venv/bin/python -m pytest` : 22 OK.
2. **Voir** : `.venv/bin/python examples/monitor_streampu.py --layout examples/layouts/controls.json`, puis `http://127.0.0.1:8050/dashboard`.
3. **Essayer** :
   - déplacer le curseur « Pause » : la valeur suit, « Frames » et « Duty cycle » changent en quelques secondes ;
   - mettre l'interrupteur « Running » sur arrêt : « Frames » tombe à 0 ; le remettre ;
   - changer « Batch size » dans la liste ;
   - taper une valeur dans « Pause (champ) » puis Entrée : le curseur la suit, et inversement ;
   - cliquer « Rafale » : « Frames » monte nettement pendant une seconde.
4. **Deux fenêtres** : ouvrir la page dans deux onglets ; un réglage fait dans l'un apparaît dans l'autre.
5. **Refus** : dans la console du navigateur, `__spulse.conn.set("control:idle", 999)` renvoie la valeur bornée à 100 (le serveur aligne), `__spulse.conn.set("control:idle", "x")` est refusé.
6. **Régression ADSB** : `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py` : 11 OK.

## Étape 5 · Contrôle de séquence

**Décision** (prise avec l'utilisateur) : porte coopérative. StreamPU n'a ni pause ni arrêt ; la boucle du script appelle `run.gate()` entre deux lots. Le mode « SPUlse possède la boucle » (`run()`) viendra avec la phase 3, sur la même machine d'états.

**Livrables**
- [spulse/runcontrol.py](../../spulse/runcontrol.py) : `RunControl` (états arrêtée / en marche / en pause, `gate()`, remise à zéro appliquée sur le thread de la séquence).
- `SequenceMonitor.add_run_control()` et `reset_stats()` : déclarent `control:sequence` et `control:sequence_reset` ([monitor.py](../../spulse/monitor.py)).
- Widget [sequence-control](../../spulse/static/widgets/sequence-control.js) : barre de boutons ronds façon lecteur (⏸ / ▶, ■ avec confirmation ✓, ↺) et état ; icônes SVG, infobulles, `aria-label`.
- SDK : un rôle de manifeste peut avoir une source par défaut (`default`) : le widget se lie à `control:sequence` sans que le layout le précise ; schéma de manifeste, [logic.js](../../spulse/static/sdk/logic.js) et guide mis à jour.
- Exemple : la boucle de [monitor_streampu.py](../../examples/monitor_streampu.py) passe par `gate()` ; le layout [controls.json](../../examples/layouts/controls.json) a le widget en tête.
- Tests : [tests/test_runcontrol.py](../../tests/test_runcontrol.py) (7 : blocage en pause, arrêt définitif, reset sur le thread de la boucle, reset pendant la pause), 4 contrôles de plus sur les sources par défaut (JS), `test_sequence_control_pauses_resets_and_stops` (navigateur).
- Guide : [widgets.md](../guide/widgets.md#contrôle-de-séquence), [demarrage.md](../guide/demarrage.md), [sources.md](../guide/sources.md).

**Vérifié**
- Dans Chrome, avec une séquence réelle : pause (les compteurs ne bougent plus pendant 1,5 s), reprise (ils repartent), remise à zéro (les compteurs repartent de zéro), arrêt demandé avec confirmation, état « Stopped », boutons désactivés, compteurs figés ; aucune erreur.
- Tests unitaires de la machine d'états, y compris le fil d'exécution de la remise à zéro.

**Non vérifié**
- La réactivité avec un gros lot (une pause demandée pendant un lot de plusieurs secondes attend sa fin : c'est le comportement prévu, pas mesuré).
- L'ADSB complet avec sa boucle radio (`gate()` n'a été intégré qu'à l'exemple StreamPU).
- Une séquence multi-threads ou en pipeline (la remise à zéro ne couvre que le thread 0).
- Arrêt depuis un second onglet pendant que le premier affiche « Running » (la diffusion WebSocket est la même que pour les autres contrôles, non testée ici).

## Comment vérifier l'avancée (état à la fin de l'étape 5)

1. **Tests** : `.venv/bin/python -m pytest` (environ 2 minutes à cause des tests navigateur) : tous OK.
2. **Voir** : `.venv/bin/python examples/monitor_streampu.py --layout examples/layouts/controls.json`, puis `http://127.0.0.1:8050/dashboard`. En haut à gauche, le widget « Running ».
3. **Essayer** : ⏸ (« Frames » tombe à 0, l'état passe à Paused, le bouton devient ▶), ▶, ↺ (le compteur « Frames processed » du top repart de zéro), ■ puis ✓ rouge (état Stopped, boutons grisés). Ctrl+C dans le terminal pour quitter.
4. **Deux onglets** : le bouton Pause d'un onglet met aussi l'autre à jour.
5. **Dans votre script** : ajouter `run = monitor.add_run_control()` avant `start()` et remplacer la boucle par `while run.gate(): ...`.

## Étape 6 · Dashboard ADSB en layout JSON (critère de passage)

Critère : le dashboard ADSB est décrit en layout JSON.

**Livrables**
- [examples/layouts/adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json) : 8 widgets (2 KPI, 1 jauge, 3 curseurs, graphe, top), sans code propre à l'ADSB.
- [examples/adsb_dashboard_demo.py](../../examples/adsb_dashboard_demo.py) : ce layout sur la vraie chaîne de synchronisation ADSB, avec les mêmes déclarations que `app/adsb_radio.py` ; la radio est simulée.
- [tests/test_adsb_dashboard.py](../../tests/test_adsb_dashboard.py) : test de bout en bout dans Chrome avec le Python de l'environnement ADSB.
- Guide : [adsb.md](../guide/adsb.md) (correspondance widgets et sources, essai sans radio, usage avec la radio, limite).

**Vérifié**
- Dans Chrome (capture examinée) : les 8 widgets s'affichent, sans erreur ; graphe de 17 boîtes (44 tâches) et top de 17 lignes, identiques à `/graph` (17) et `/top` (17) pour la même chaîne ; KPI et jauge reçoivent des valeurs ; le curseur « Detection threshold » change le contrôle côté serveur (0,30 puis 0,55).
- Régression ADSB (11 contrôles) et 31 tests : voir ci-dessous.

**Non vérifié**
- **La vraie radio USRP** : aucun matériel ici. Le layout n'a tourné qu'avec la radio simulée. Restent à confirmer avec `app/adsb_radio.py` : l'identifiant `scalar:fifo.radio_usrp` (déduit du nom de module vu dans `adsb_radio.dot`) et les seuils de la jauge (calés sur 64 trames).
- Que `frame_sync.threshold` change bien le comportement (le curseur appelle le même `setattr` que `adsb_radio.py`, mais l'effet n'a pas été mesuré).
- Le curseur « F » (redémarrage du récepteur) : simulé.

**Écart avec la carte du plan** : le contrôle de séquence n'est pas dans ce dashboard (`adsb_radio.py` exécute la séquence par `SequenceRunner`, sans `gate()`) ; voir [adsb.md](../guide/adsb.md#limite--pas-de-contrôle-de-séquence-dans-ce-dashboard).

## Comment vérifier l'avancée (état à la fin de l'étape 6, fin de la phase 1)

1. **Tests** : `.venv/bin/python -m pytest` : 31 OK (environ 1 minute).
2. **Régression ADSB** : `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py` : 11 OK.
3. **Voir le dashboard** : `PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py`, puis `http://127.0.0.1:8050/dashboard`. En haut : deux KPI avec leur courbe, la jauge de FIFO ; au milieu : trois curseurs ; en dessous : le graphe de la chaîne et le top.
4. **Comparer** avec `http://127.0.0.1:8050/graph` et `/top` : mêmes boîtes, mêmes lignes.
5. **Lire le layout** : [adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json) : tout le dashboard tient dans ce fichier.
6. **Avec la radio** : appliquer les deux changements de [adsb.md](../guide/adsb.md#l-utiliser-avec-la-vraie-radio) et ouvrir `/dashboard`. C'est la seule vérification qui manque pour clore le critère sur le vrai matériel.
