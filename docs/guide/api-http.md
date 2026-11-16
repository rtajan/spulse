# API HTTP

Serveur du `SequenceMonitor`. CORS ouvert (`*`), pas de cache.

| Méthode | Chemin | Réponse |
| --- | --- | --- |
| GET | `/` (ou `/dashboard`) | la page décrite par le [layout](layout.md), ou générée à partir des sources |
| GET | `/graph`, `/top`, `/embed` | pages HTML d'origine ; `/embed` : intégration et liste de l'API |
| GET | `/spulse.js` | script d'intégration |
| GET | `/api/graph` | graphe des tâches (`tasks`, `edges`, `subsequences`, `socket_bytes`, `id`, `dot`, `period`) |
| GET | `/api/layout` | le layout affiché par `/` |
| GET | `/api/layout/info` | `{version, path, auto, exists, writable, error}` : fichier du layout, version (augmente à chaque rechargement ou enregistrement), erreur du fichier s'il est invalide ; `writable` est faux hors de la machine locale (`why` dit pourquoi) |
| POST | `/api/layout` | un layout complet : vérifié puis écrit dans le fichier (ancien gardé en `.bak`) ; renvoie `/api/layout/info`. 400 layout invalide, 403 hors de la machine locale, 409 pas de fichier (layout donné en dict) |
| GET | `/api/source?id=<source>` | `{id, seq, data}` : dernière valeur d'une source (404 si inconnue ; `seq` 0 et `data` null avant la première) ; pour un tap, la trame binaire (`application/octet-stream`, en-tête `X-Spulse-Seq`) |
| GET | `/spulse/...` | modules du SDK (`/spulse/sdk/engine.js`, `/spulse/sdk/widget.js`) et widgets |
| GET, POST | `/api/breakpoints` | les [points d'arrêt](debug.md#points-darrêt) du mode debug : `[{id, task, when, socket, condition, enabled, hits, evals, avg_us, error}]` (`when` : `after` ou `before`) ; POST remplace toute la liste (`[{task, when?, socket?, condition?, enabled?, id?}]`), 400 avec la raison si une condition ou une tâche est refusée (rien ne change) |
| GET | `/api/taps` | état des [taps](taps.md) : `enabled`, `calls`, `captured`, `published` |
| GET | `/api/info` | `{"protocol": 1, "ws_port": <port ou null>, "ws_same_port": <bool>}` ; avec `ws_same_port`, le WebSocket est sur le port HTTP et la page l'ouvre sur sa propre adresse (`/ws`), voir [accès à distance](acces-distant.md) |
| GET | `/api/sources` | description des [sources typées](sources.md) |
| GET | `/api/stats` | dernier échantillon + `controls` (`null` avant le premier échantillon) |
| GET | `/api/history` | derniers échantillons (débits, durées moyennes, appels/s) |
| GET | `/api/controls` | contrôles déclarés |
| POST | `/api/controls` | `{"name": ..., "value": ...}` ; renvoie la liste des contrôles. 400 valeur ou corps invalide, 404 contrôle inconnu, 500 erreur de `on_change` |

Si `add_run_control` a été appelé, `/api/stats` contient aussi `state` (`running`, `paused` ou `stopped`) et `running` n'est vrai que dans l'état `running`.

`/api/stats` contient : `time`, `uptime`, `period`, `window`, `graph_id` (change quand le processus redémarre), `running`, `total_duration`, `parts`, `rates`, `tasks` (`n_calls`, `calls_per_sec`, `avg_duration`, `min_duration`, `max_duration`, `share`…).

`/api/graph`, `/api/stats`, `/api/history` et `/api/controls` sont ceux de l'original et restent servis (repli des pages, scripts externes). Les données poussées en [WebSocket](protocole.md) ont le même contenu.
