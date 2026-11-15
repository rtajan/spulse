# Suivi — Phase 0 : extraction et socle

**Phase terminée le 15 novembre 2026.** Critère de passage : le Monitor ADSB tourne sur le nouveau socle sans régression (atteint, validé par l'utilisateur).

Chaque étape a ses livrables et une façon de la vérifier. Ce fichier est mis à jour à la fin de chaque étape.

| Étape | Statut | Résumé |
| --- | --- | --- |
| 1 · Port du Monitor | Terminée (15 nov. 2026) | Code copié dans `spulse`, comportement identique |
| 2 · Socle : sources typées + WebSocket | Terminée sauf rendu navigateur (15 nov. 2026) | Registre de sources, serveur WebSocket, pages abonnées avec repli HTTP |
| 3 · Validation sur l'ADSB | Terminée, validée par l'utilisateur (15 nov. 2026) | Critère de passage atteint |

## Étape 1 · Port du Monitor

**Livrables**
- Paquet [spulse/](../../spulse/) : `monitor.py` (`SequenceMonitor`), `dot_parser.py`, `static/` (pages, `spulse.js`, `vendor/dagre.min.js`).
- [pyproject.toml](../../pyproject.toml) : paquet installable, sans dépendance.
- [examples/monitor_toy.py](../../examples/monitor_toy.py) : séquence jouet ADSB pour essayer le Monitor.
- [examples/monitor_streampu.py](../../examples/monitor_streampu.py) : séquence jouet StreamPU seul (sans ADSB).
- [scripts/setup-env.sh](../../scripts/setup-env.sh) : crée `.venv`.
- Guide : [docs/guide/](../guide/README.md).

**Changements par rapport à l'original** (`adsb/monitor`) : renommages seulement.

| Avant | Après |
| --- | --- |
| `adsb-monitor.js` | `spulse.js` |
| `AdsbMonitor` (global JS) | `SPUlse` |
| classe CSS `.adsbm`, préfixe `adsbm` | `.spulse`, `spulse` |
| clé `localStorage` `adsbm-agg` (et clés de mode) | `spulse-agg` (et clés de mode) : les préférences d'affichage sont réinitialisées une fois |

**Vérification faite** : le toy tourne, les 9 URL répondent 200 (`/`, `/graph`, `/top`, `/spulse.js`, `/vendor/dagre.min.js`, `/api/graph`, `/api/stats`, `/api/controls`, `/api/history`), JSON de `/api/stats` de même structure que l'original.

**Non vérifié** : rendu visuel des pages dans un navigateur.

**Pour rejouer** :
```
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/monitor_toy.py
# puis http://127.0.0.1:8050/graph et /top
```

**Décision prise** : WebSocket avec `websockets` (voir le plan).

## Étape 2 · Sources typées et WebSocket

**Livrables**
- [spulse/sources.py](../../spulse/sources.py) : `SourceRegistry`, types `graph`, `task_stats`, `scalar`, `control`.
- [spulse/ws.py](../../spulse/ws.py) : `WebSocketHub` (asyncio dans un thread, valeurs coalescées par client).
- [spulse/monitor.py](../../spulse/monitor.py) : déclare et publie les sources ; nouveaux paramètre `ws_port`, endpoints `/api/info` et `/api/sources`.
- [spulse/static/spulse.js](../../spulse/static/spulse.js) : `watchStats` (WebSocket, repli HTTP, reconnexion).
- Tests : [tests/](../../tests/) (6 tests : registre, protocole du hub).
- Guide : [protocole.md](../guide/protocole.md) (la prochaine action « définir le protocole » du plan), [sources.md](../guide/sources.md), pages mises à jour.

**Changements de comportement** : aucun côté Python pour un script existant, sauf l'ouverture d'un second port (`port + 1`). Les pages reçoivent les stats en push au lieu de les interroger. Les contrôles restent envoyés en POST HTTP ; le message `set` du WebSocket existe aussi.

**Vérifié**
- 6 tests unitaires passent (`python3 -m pytest`, avec `websockets` installé).
- Sur le toy lancé avec un contrôle et un débit : `hello`, abonnements, 4 sources reçues, `set` appliqué (visible ensuite par `/api/controls`), erreurs de source inconnue et de requête invalide.
- `spulse.js` s'analyse sans erreur de syntaxe.

**Non vérifié**
- Le rendu des pages dans un navigateur avec le WebSocket (aucun navigateur utilisé), y compris le repli HTTP et la reconnexion.
- Le comportement du port WebSocket occupé (code prévu, non testé).
- Un second client WebSocket en parallèle, et la charge avec beaucoup de clients.

**Pour rejouer**
```
STREAMPU_SITE=/Users/rtajan/workspace/adsb/env/lib/python3.13/site-packages scripts/setup-env.sh
.venv/bin/python -m pytest
.venv/bin/python examples/monitor_streampu.py
# pages : http://127.0.0.1:8050/graph et /top ; WebSocket : ws://127.0.0.1:8051
```

## Étape 3 · Validation sur l'ADSB

Critère de passage de la phase : le Monitor ADSB tourne sur le nouveau socle sans régression.

**Livrables**
- [scripts/regression_adsb.py](../../scripts/regression_adsb.py) : lance deux fois `example/monitor_synchro.py` du dépôt ADSB (la chaîne de synchronisation de trames, sans matériel, ~40 tâches), une fois avec `adsb.SequenceMonitor` d'origine, une fois avec `spulse.SequenceMonitor` (substitué avant l'exécution, sans toucher au dépôt ADSB), et compare les deux.

**Résultat** : 11 contrôles sur 11 OK.
- graphe identique (tâches, liens, sous-séquences, mémoire des sockets), même structure JSON ;
- `/api/stats`, `/api/history` : même structure et mêmes champs ; mêmes tâches et mêmes parties ; `/api/controls` identique ;
- `dagre.min.js` identique octet pour octet ;
- pages HTML identiques aux renommages près ;
- `spulse.js` identique à `adsb-monitor.js` aux renommages près, à une exception voulue : les stats arrivent par `watchStats` (WebSocket, repli sur le même polling).
- `dot_parser.py` identique à l'original ; `monitor.py` ne diffère que par les sources, le WebSocket et les endpoints `/api/info` et `/api/sources`.

**Non vérifié**
- **Le rendu dans un navigateur** (rattrapé le 15 nov. 2026, phase 1 étape 2 : `/graph` et `/top` rendus par Chrome avec stats poussées en WebSocket, sans erreur de console) : c'était ce qui restait pour clore la phase (voir plus bas). Les contrôles ci-dessus prouvent que le code servi est le même, pas que l'affichage l'est.
- `add_control` et `add_rate` avec l'ADSB complet (`app/adsb_radio.py`, qui demande une radio USRP) : couverts seulement par les toys.

## Comment vérifier l'avancée (état à la fin de l'étape 3)

Tout passe par `.venv`. Création, une fois : `STREAMPU_SITE=/Users/rtajan/workspace/adsb/env/lib/python3.13/site-packages scripts/setup-env.sh` (doit afficher `streampu: ok`). Pour l'ADSB, le Python de l'environnement ADSB est nécessaire.

1. **Régression automatique** : `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py` (30 s environ). Attendu : 11 lignes `OK`, code de sortie 0.
2. **Tests** : `.venv/bin/python -m pytest` : 6 OK.
3. **Voir l'ADSB sur le nouveau socle** : lancer la chaîne ADSB avec le port, sans modifier le dépôt ADSB :
   `cd /Users/rtajan/workspace/adsb && PYTHONPATH=/Users/rtajan/workspace/spulse env/bin/python -c "import adsb, spulse, runpy; adsb.SequenceMonitor = spulse.SequenceMonitor; runpy.run_path('example/monitor_synchro.py', run_name='__main__')"`
4. **Comparer à l'œil** : ouvrir `http://127.0.0.1:8050/graph` et `/top`. Puis arrêter, relancer l'original (`env/bin/python example/monitor_synchro.py`) et comparer : mêmes nœuds, mêmes couleurs, mêmes colonnes, mêmes modes compact / détail. Vérifier dans l'onglet Réseau (filtre WS) que les stats arrivent en push.
5. **Décision** : si les deux pages sont équivalentes à l'œil, la phase 0 est terminée et on passe à la phase 1. Sinon, me décrire l'écart.
