# Sources typées

Un widget s'abonne à une source, jamais directement à StreamPU. Une source a un identifiant, un type, des métadonnées et une dernière valeur. Implémentation : [spulse/sources.py](../../spulse/sources.py).

| Identifiant | Type | Valeur | Déclarée par |
| --- | --- | --- | --- |
| `graph` | `graph` | graphe des tâches (même contenu que `/api/graph`), publié une fois | automatique |
| `task_stats` | `task_stats` | dernier échantillon (même contenu que `/api/stats`, contrôles compris) | automatique, à chaque période |
| `control:<nom>` | `control` | valeur courante du contrôle ; métadonnées : `label`, `unit`, `min`, `max`, `step`, `live`, `hint` | `add_control` |
| `control:sequence`, `control:sequence_reset` | `control` | état de la séquence (0 arrêtée, 1 en marche, 2 en pause) et action de remise à zéro | `add_run_control` |
| `tap:<nom>` | `vector` ou `complex_vector` | une trame copiée d'une socket (binaire, voir [protocole](protocole.md)) ; métadonnées : `name`, `every`, `fps`, `dtype`, `elmts`, `frame_elmts` | `monitor.add_tap(spulse.tap(...))`, voir [taps](taps.md) |
| `state:debug` | `state` | position du pas à pas : `paused`, `can_step`, `frame`, `last`, `next`, `mid_frame`, `selected`, `sockets`, `error` ; métadonnée `tasks` (id, nom, module) | `add_run_control` (mode debug) |
| `debug:socket`, `debug:socket_iq` | `vector`, `complex_vector` | la socket inspectée de la tâche qui vient de s'exécuter, en valeurs et en paires I/Q | `add_run_control` (mode debug) |
| `control:debug_step`, `debug_count`, `debug_task`, `debug_socket` | `control` | commandes du pas à pas, voir [debug.md](debug.md) | `add_run_control` (mode debug) |
| `scalar:<nom>` | `scalar` | débit en événements par seconde ; métadonnées : `label`, `unit` | `add_rate` |
| `scalar:<nom>` | `scalar` | une grandeur lue à chaque période ; métadonnées : `label`, `unit`, `min`, `max` | `add_scalar` |
| `scalar:fifo.<module>` | `scalar` | niveau de la FIFO d'un module isolé (radio avec `fifo_level`) ; `min` 0, `max` capacité | automatique |

Le type `state` est une valeur structurée courante (la dernière écrase la précédente), par opposition à `scalar`, un nombre. Le type `records` arrive avec les points d'observation (phase 3).

## Déclarer une grandeur

```python
monitor.add_scalar("snr", lambda: receiver.snr, label="SNR", unit="dB", min=-10, max=40)
```
`read()` s'exécute sur le thread d'échantillonnage, une fois par période : il doit être court et ne pas bloquer. Une exception est signalée sur la sortie standard et n'arrête pas le Monitor. À déclarer avant `start()`.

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
