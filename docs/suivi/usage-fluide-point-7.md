# Suivi — Usage fluide, point 7 : un seul port, commande `spulse`

Suite de [usage-fluide.md](usage-fluide.md) (points 1 à 6), d'après la [proposition](../propositions/usage-fluide.md). Livré le 16 novembre 2026.

## Livrables

| Livré | Fichiers |
| --- | --- |
| **WebSocket sur le port HTTP** par défaut : le serveur HTTP repère les demandes de WebSocket sans les consommer et les confie au hub, qui ne publie plus de port | `spulse/monitor.py` (`_Server`, `_websocket_request`), `spulse/ws.py` (`adopt`) |
| **La page se connecte à sa propre adresse** (`/api/info` : `ws_same_port`) : un tunnel SSH ou un proxy sur un autre port fonctionne | `sdk/connection.js`, `static/spulse.js` |
| `ws_port=<port>` garde un port à part ; `ws_port=False` coupe le WebSocket | `spulse/monitor.py` |
| **`spulse demo`** : deux signaux synthétiques, page générée, layout enregistrable dans le dossier courant | `spulse/demo.py`, `spulse/cli.py` |
| **`spulse check`** : vérification de fichiers de layout, types de widgets inconnus en avertissement | `spulse/cli.py` |
| `spulse --version`, `python -m spulse` | `spulse/__main__.py`, `pyproject.toml` (`[project.scripts]`) |
| Guides | [acces-distant.md](../guide/acces-distant.md), [commande.md](../guide/commande.md) |

## Choix faits

- **Repérage par lecture anticipée** (`MSG_PEEK`) dans le thread de la requête : les requêtes HTTP ne changent pas de chemin, rien n'est copié pour le WebSocket (le hub reçoit la socket elle-même).
- **Le hub obtient la fabrique de connexions de `websockets`** en interceptant `loop.create_server` le temps de créer son serveur (sur un port de bouclage inutilisé) : seul moyen sans API privée de servir une socket déjà acceptée. Si une version future de `websockets` change cela, le serveur le signale et les pages passent en HTTP.
- **Chemin `/ws`** côté page, par lisibilité ; le serveur accepte une demande de WebSocket sur n'importe quel chemin.
- **`spulse demo`** reprend les signaux de `examples/signals.py`, qui reste l'exemple de script.

## Vérifié

Dans l'espace de travail de développement (StreamPU 1.3.0 compilé, Chrome) :
- `tests/test_one_port.py` (4) : WebSocket et pages sur le même port, 5 clients WebSocket et des requêtes HTTP en même temps, **à travers un tunnel TCP sur un autre port** (comme `ssh -L`), port à part toujours possible. Avec `websockets` 13.1, 14.2, 15.0.1, 16.0 et 17.4, plus `tests/test_ws.py`.
- `tests/test_cli.py` (5) : `check` sur les exemples et sur des fichiers fautifs (chevauchement, JSON cassé, fichier absent, type inconnu), codes de sortie, `--version`, `spulse demo` servi en vrai.
- Dans Chrome : `spulse demo`, page ouverte directement puis à travers un tunnel sur un autre port : ligne d'état « ● live » dans les deux cas, WebSocket sur `ws://127.0.0.1:<port de la page>/ws`.
- Toute la suite : 111 réussis, 8 sautés.

**Pas vérifié** : sur le Mac (la machine s'est déconnectée pendant cette étape) ; les guides existants qui parlent encore de `port + 1` pour le WebSocket (`demarrage.md`, `protocole.md`, `api-http.md`) et le README sont à mettre à jour.

## Comment vérifier

```
.venv/bin/pip install -e .                     # installe la commande spulse
.venv/bin/spulse check examples/layouts/*.json mon_layout.json
.venv/bin/spulse demo
ssh -L 9000:127.0.0.1:8050 <cette machine>     # depuis une autre machine, puis http://127.0.0.1:9000/
.venv/bin/python -m pytest -q tests/test_one_port.py tests/test_cli.py
```
1. `spulse check` : « ok » pour les exemples ; `mon_layout.json` (le fichier d'essai aux erreurs voulues) est « ok » avec un avertissement sur le type `nope` : ses autres fautes (source inconnue, propriété refusée) ne se voient que dans la page.
2. `spulse demo` : la page s'ouvre, la ligne d'état dit « ● live » ; un seul port en écoute (`lsof -iTCP -sTCP:LISTEN | grep python` : 8050 seulement, plus un port de bouclage interne).
3. Par le tunnel : même page, « ● live » aussi.
