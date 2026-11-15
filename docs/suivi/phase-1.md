# Suivi — Phase 1 : moteur de rendu et widgets P1

Critère de passage : le dashboard ADSB est décrit en layout JSON.

| Étape | Statut | Résumé |
| --- | --- | --- |
| 1 · Format de layout et manifeste de widget | Terminée (15 nov. 2026) | schémas JSON, validation Python, exemples, guide |
| 2 · Classe de base `Widget` et moteur de rendu | Terminée (15 nov. 2026) | lit un layout, place les widgets, abonne aux sources |
| 3 · Graphe et top en widgets | Terminée (15 nov. 2026) | ports de `mountGraph` / `mountTop` sur l'API publique |
| 4 · Contrôles, KPI, jauge | À faire | slider, champ, toggle, select, bouton ; tuile + sparkline ; jauge |
| 5 · Contrôle de séquence | À faire | start/stop/pause, reset des stats |
| 6 · Dashboard ADSB en layout JSON | À faire | critère de passage |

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
