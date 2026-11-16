# Accès à distance : un seul port

Les pages, l'API et le WebSocket passent par **le même port** (8050 par défaut). Pour regarder une séquence qui tourne sur une autre machine, il n'y a qu'un port à ouvrir, ou un seul tunnel :

```
ssh -L 9000:127.0.0.1:8050 machine-distante      # puis http://127.0.0.1:9000/ sur votre poste
```

La page ouvre son WebSocket sur l'adresse d'où elle a été chargée (`ws://<hôte>:<port>/ws`) : elle marche derrière un tunnel ou un proxy, même sur un autre numéro de port. Sans tunnel, lancer le serveur avec `host="0.0.0.0"` (ou `spulse demo --host 0.0.0.0`) pour qu'il écoute sur le réseau ; l'enregistrement du layout reste réservé à une page ouverte sur la machine elle-même.

## Comment ça marche

Le serveur HTTP lit le début de chaque connexion sans le consommer (`MSG_PEEK`). Une demande de WebSocket (`GET` avec `Upgrade: websocket`) est confiée au serveur WebSocket (`WebSocketHub.adopt`), qui ne publie aucun port ; toute autre requête suit le chemin HTTP habituel. Implémentation : `_Server` et `_websocket_request` dans [spulse/monitor.py](../../spulse/monitor.py), `adopt` dans [spulse/ws.py](../../spulse/ws.py). Vérifié avec `websockets` 13.1, 14.2, 15.0.1, 16.0 et 17.4.

## Options

| `ws_port` | Effet |
| --- | --- |
| absent (défaut) | WebSocket sur le port HTTP |
| un numéro de port | WebSocket sur un port à lui, comme avant (deux ports à ouvrir) |
| `False` | pas de WebSocket : les pages interrogent en HTTP une fois par seconde |

`GET /api/info` renvoie `{"protocol": 1, "ws_port": <port ou null>, "ws_same_port": <bool>}` : avec `ws_same_port`, la page utilise sa propre adresse plutôt que `ws_port`.

Si la version de `websockets` installée ne permet pas le partage du port, le serveur le dit au démarrage et les pages passent en HTTP ; `ws_port=<port>` reste alors possible.
