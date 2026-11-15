# Sources typées

Un widget s'abonne à une source, jamais directement à StreamPU. Une source a un identifiant, un type, des métadonnées et une dernière valeur. Implémentation : [spulse/sources.py](../../spulse/sources.py).

| Identifiant | Type | Valeur | Déclarée par |
| --- | --- | --- | --- |
| `graph` | `graph` | graphe des tâches (même contenu que `/api/graph`), publié une fois | automatique |
| `task_stats` | `task_stats` | dernier échantillon (même contenu que `/api/stats`, contrôles compris) | automatique, à chaque période |
| `control:<nom>` | `control` | valeur courante du contrôle ; métadonnées : `label`, `unit`, `min`, `max`, `step`, `live`, `hint` | `add_control` |
| `scalar:<nom>` | `scalar` | débit en événements par seconde | `add_rate` |

Les types `vector`, `complex_vector` et `records` arrivent avec les taps (phase 2) et les points d'observation (phase 3).

## Lister les sources

- HTTP : `GET /api/sources`.
- WebSocket : champ `sources` du message `hello` (voir le [protocole](protocole.md)).

## Publier depuis Python

`monitor.sources` est un `SourceRegistry` :

```python
monitor.sources.add("scalar:snr", "scalar", label="SNR", unit="dB")
monitor.sources.publish("scalar:snr", 12.3)     # depuis n'importe quel thread
```
`publish` doit rester bref : les abonnés sont notifiés depuis le thread appelant. Il ne faut pas l'appeler depuis le thread de la séquence sans l'avoir mesuré (règle « pas de surcoût caché »).
