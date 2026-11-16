# Protocole WebSocket (version 1)

Le WebSocket partage le port HTTP (8050 par défaut) : la page l'ouvre sur `ws://<son adresse>/ws` ; `ws_port=<port>` le met sur un port à lui (voir [accès à distance](acces-distant.md)). `GET /api/info` donne `{"protocol": 1, "ws_port": ..., "ws_same_port": ...}` (`ws_port` vaut `null` si le WebSocket est indisponible : les pages interrogent alors l'API HTTP).

Les messages texte sont du JSON, un objet par trame, avec un champ `op`.

## Serveur vers client

| `op` | Champs | Quand |
| --- | --- | --- |
| `hello` | `protocol`, `sources` (liste des descriptions), `graph_id` | à la connexion |
| `data` | `source`, `seq`, `data` | valeur d'une source abonnée |
| `ack` | `id`, `ok`, `value`?, `error`? | réponse à `subscribe`, `unsubscribe`, `set` |
| `error` | `id`?, `error` | requête invalide ou source inconnue |

- `seq` compte les valeurs publiées par la source depuis le démarrage.
- À l'abonnement, la dernière valeur connue est envoyée tout de suite (si elle existe).
- **Valeurs coalescées** : un client lent ne reçoit que la dernière valeur de chaque source, jamais un retard qui s'accumule. Les sources actuelles sont des états. Les sources de type `records` (phase 3+) demanderont un mode non coalescé, à définir alors.

## Client vers serveur

| `op` | Champs | Effet |
| --- | --- | --- |
| `subscribe` | `sources: [id...]`, `id`? | abonnement ; erreur si une source est inconnue |
| `unsubscribe` | `sources: [id...]`, `id`? | fin d'abonnement |
| `rate` | `source`, `period` (secondes, de 0 à 3600), `id`? | ne pas envoyer à ce client plus d'une valeur de la source par période ; la dernière valeur attend son tour, une plus récente la remplace (jamais une valeur périmée) ; `0` retire la limite ; effacée par `unsubscribe` |
| `set` | `source: "control:<nom>"`, `value`, `id`? | change un contrôle ; `ack.value` est la valeur réellement appliquée (bornée et alignée sur `step`) |

`id` est facultatif et renvoyé tel quel dans la réponse, pour associer requête et réponse. Une valeur booléenne est refusée pour un contrôle.

## Trames binaires

Les sources de type `vector` et `complex_vector` (les [taps](taps.md)) envoient chaque trame dans **un message binaire** WebSocket. Il n'y a pas d'enveloppe JSON : l'en-tête de la trame porte l'identifiant de la source. Little-endian :

| Offset | Taille | Champ |
| --- | --- | --- |
| 0 | 4 | `SPV1` (magic) |
| 4 | 1 | type : 1 `vector`, 2 `complex_vector` |
| 5 | 1 | drapeaux (0) |
| 6 | 2 | longueur de l'identifiant de source, en octets |
| 8 | 4 | `seq` : trames publiées par le tap |
| 12 | 4 | `n` : éléments (vector) ou échantillons complexes (complex_vector) |
| 16 | 8 | `frame` : indice de la trame dans le flux de la socket |
| 24 | 8 | `time` : heure de capture, secondes Unix, flottant 64 bits |
| 32 | L | identifiant de source, UTF-8, complété par des zéros jusqu'à un multiple de 8 |
| 32+L (aligné) | 4 m | charge utile `float32` : m = n (vector) ou 2 n (complex_vector, I puis Q entrelacés) |

L'en-tête fait un multiple de 8 octets : la charge utile est alignée pour un `Float32Array`. Les valeurs sont toujours en `float32` (les entiers sont convertis). Le format est défini dans [spulse/frames.py](../../spulse/frames.py) (Python) et [spulse/static/sdk/frames.js](../../spulse/static/sdk/frames.js) (`decodeFrame`) ; un test envoie une trame de l'un à l'autre.

Comme pour les autres sources, un client lent ne reçoit que la dernière trame. À l'abonnement, la dernière trame connue est envoyée. Le client n'envoie jamais de trame binaire (elles sont ignorées).

**Demande** : le serveur sait combien de clients sont abonnés à chaque source ; un tap ne copie que lorsqu'il y en a au moins un.

**Repli HTTP** : `GET /api/source?id=tap:<nom>` renvoie la dernière trame en `application/octet-stream`, avec le même format, et l'en-tête `X-Spulse-Seq`.

## Exemple

```
← {"op":"hello","protocol":1,"graph_id":"…","sources":[{"id":"task_stats","type":"task_stats","period":1.0}, …]}
→ {"op":"subscribe","sources":["task_stats","control:gain"],"id":1}
← {"op":"ack","id":1,"ok":true}
← {"op":"data","source":"control:gain","seq":1,"data":5}
← {"op":"data","source":"task_stats","seq":7,"data":{…}}
→ {"op":"set","source":"control:gain","value":7,"id":2}
← {"op":"ack","id":2,"ok":true,"value":7}
```
