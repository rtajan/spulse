# API HTTP

Serveur du `SequenceMonitor`. CORS ouvert (`*`), pas de cache.

| Méthode | Chemin | Réponse |
| --- | --- | --- |
| GET | `/`, `/graph`, `/top` | pages HTML |
| GET | `/spulse.js` | script d'intégration |
| GET | `/api/graph` | graphe des tâches (`tasks`, `edges`, `subsequences`, `socket_bytes`, `id`, `dot`, `period`) |
| GET | `/api/info` | `{"protocol": 1, "ws_port": <port ou null>}` |
| GET | `/api/sources` | description des [sources typées](sources.md) |
| GET | `/api/stats` | dernier échantillon + `controls` (`null` avant le premier échantillon) |
| GET | `/api/history` | derniers échantillons (débits, durées moyennes, appels/s) |
| GET | `/api/controls` | contrôles déclarés |
| POST | `/api/controls` | `{"name": ..., "value": ...}` ; renvoie la liste des contrôles. 400 valeur ou corps invalide, 404 contrôle inconnu, 500 erreur de `on_change` |

`/api/stats` contient : `time`, `uptime`, `period`, `window`, `graph_id` (change quand le processus redémarre), `running`, `total_duration`, `parts`, `rates`, `tasks` (`n_calls`, `calls_per_sec`, `avg_duration`, `min_duration`, `max_duration`, `share`…).

`/api/graph`, `/api/stats`, `/api/history` et `/api/controls` sont ceux de l'original et restent servis (repli des pages, scripts externes). Les données poussées en [WebSocket](protocole.md) ont le même contenu.
