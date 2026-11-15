# Le dashboard ADSB

Le dashboard du récepteur ADSB est décrit par [examples/layouts/adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json) : aucune ligne de JavaScript, rien d'ADSB dans le code des widgets. Le métier ne vit que dans les identifiants de sources et les libellés déclarés côté Python.

| Widget | Source | Déclarée par (`app/adsb_radio.py`) |
| --- | --- | --- |
| `kpi` « Detected frames » | `scalar:detected` | `monitor.add_rate("detected", crc.check, ...)` |
| `kpi` « CRC OK frames » | `scalar:crc_ok` | `monitor.add_rate("crc_ok", sink.send, ...)` |
| `gauge` FIFO de la radio | `scalar:fifo.radio_usrp` | automatique : module isolé qui a un `fifo_level` |
| `slider` « RX gain » | `control:gain` | `monitor.add_control("gain", ...)` |
| `slider` « Detection threshold » | `control:threshold` | `monitor.add_control("threshold", ...)` |
| `slider` « F » | `control:F` | `monitor.add_control("F", ..., live=False)` |
| `graph`, `top` | `graph`, `task_stats` | automatique |

Les seuils de la jauge (`warn` 40, `alarm` 56) supposent une FIFO de 64 trames : à adapter à `fifo_capacity` de votre radio. Le nom `radio_usrp` est celui du module `Radio_USRP` (vu dans `adsb_radio.dot`) ; si le nom du module change, l'identifiant change avec lui (`scalar:fifo.<nom du module>`).

## Essayer sans radio

```
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py
```
puis `http://127.0.0.1:8050/dashboard`. Le script ([adsb_dashboard_demo.py](../../examples/adsb_dashboard_demo.py)) utilise la vraie chaîne de synchronisation de trames (celle de `example/monitor_synchro.py`) et les mêmes déclarations que `adsb_radio.py`.

- **Réel** : le graphe (17 boîtes, 44 tâches), le top, les durées, le curseur « Detection threshold » (qui règle `frame_sync.threshold`).
- **Simulé**, faute de radio USRP : le gain, la FIFO, les trames détectées et à CRC correct, l'effet de « F ». Les libellés ajoutent « (simulated) ».

## L'utiliser avec la vraie radio

Dans `app/adsb_radio.py`, deux changements (le dépôt ADSB n'est pas modifié par SPUlse) :

```python
import spulse
...
monitor = spulse.SequenceMonitor(seq, period=1.0, port=8050, layout="chemin/vers/adsb_dashboard.json")
```
au lieu de `adsb.SequenceMonitor(...)`, et SPUlse installé dans le même environnement (`pip install -e /Users/rtajan/workspace/spulse`). Le reste (`add_rate`, `add_control`, `start`) ne change pas. La page est alors sur `http://127.0.0.1:8050/dashboard` ; `/graph` et `/top` restent disponibles.

## Limite : pas de contrôle de séquence dans ce dashboard

`app/adsb_radio.py` exécute la séquence par `adsb.SequenceRunner`, qui appelle `sequence.exec()` jusqu'à la fin : la boucle ne passe pas par `run.gate()`, donc le widget `sequence-control` n'aurait aucun effet et n'est pas dans le layout. Pour l'avoir, il faudrait que `SequenceRunner` (dans le dépôt ADSB) exécute la séquence par lots avec `gate()` ; ou attendre le mode où SPUlse possède la boucle (phase 3).
