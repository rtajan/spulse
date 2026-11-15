# Protocole WebSocket (version 1)

Le serveur WebSocket écoute sur `ws_port` (par défaut `port + 1`, soit 8051). Le port HTTP sert toujours les pages, le REST et les fichiers statiques. `GET /api/info` donne `{"protocol": 1, "ws_port": ...}` (`ws_port` vaut `null` si le WebSocket est indisponible : les pages interrogent alors l'API HTTP).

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
| `set` | `source: "control:<nom>"`, `value`, `id`? | change un contrôle ; `ack.value` est la valeur réellement appliquée (bornée et alignée sur `step`) |

`id` est facultatif et renvoyé tel quel dans la réponse, pour associer requête et réponse. Une valeur booléenne est refusée pour un contrôle.

## Trames binaires (réservées)

Elles transporteront les `vector` / `complex_vector` de la phase 2 (`Float32Array`). Le format sera défini avec les taps ; le client ne doit pas en envoyer (elles sont ignorées).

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
