# Suivi — Phase 1 : moteur de rendu et widgets P1

Critère de passage : le dashboard ADSB est décrit en layout JSON.

| Étape | Statut | Résumé |
| --- | --- | --- |
| 1 · Format de layout et manifeste de widget | Terminée (15 nov. 2026) | schémas JSON, validation Python, exemples, guide |
| 2 · Classe de base `Widget` et moteur de rendu | À faire | lit un layout, place les widgets, abonne aux sources |
| 3 · Graphe et top en widgets | À faire | ports de `mountGraph` / `mountTop` sur l'API publique |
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
