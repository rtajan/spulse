# SPUlse

Observer et piloter une séquence StreamPU depuis le navigateur : graphe des tâches, top des durées, curseurs sur les paramètres, signaux (IQ, spectre, constellation) et exécution pas à pas, sur une page décrite par un layout JSON.

## Démarrer

```
python3.13 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # StreamPU doit être dans le même environnement
.venv/bin/python examples/monitor_streampu.py                     # puis ouvrir http://127.0.0.1:8050/
```

Dans votre script, autour d'une séquence déjà construite :

```python
import spulse
monitor = spulse.SequenceMonitor(seq)                       # stats des tâches activées, page générée
monitor.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)
monitor.start()                                             # http://127.0.0.1:8050/
```

Réglez les widgets avec leur engrenage, puis **Save layout** : la page est enregistrée dans `<script>.layout.json`, reprise au lancement suivant et rechargée dès que vous modifiez le fichier.

## Aller plus loin

- [Démarrage](docs/guide/demarrage.md) : installation, paramètres, contrôles, pause et arrêt
- [Taps](docs/guide/taps.md) : afficher le signal d'une socket
- [Mode debug](docs/guide/debug.md) : exécuter tâche par tâche et lire les sockets
- [Format de layout](docs/guide/layout.md) et [widgets](docs/guide/widgets.md)
- [Le guide complet](docs/guide/README.md), le [plan](docs/plan-spulse.md)
