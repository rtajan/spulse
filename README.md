# SPUlse

Observer et piloter une séquence StreamPU depuis le navigateur : graphe des tâches, top des durées, curseurs sur les paramètres, signaux (IQ, spectre, constellation) et exécution pas à pas, sur une page décrite par un layout JSON.

## Démarrer

```
python3.13 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # StreamPU doit être dans le même environnement
.venv/bin/spulse demo                                             # deux signaux de démonstration, page ouverte toute seule
```

Tout passe par un seul port (8050) : à distance, un tunnel suffit (`ssh -L 8050:127.0.0.1:8050 machine`). `spulse check mon_layout.json` vérifie un layout.

Dans votre script, une fois les modules créés et reliés :

```python
import spulse
pulse = spulse.SPUlse()                                # construit la séquence à partir des tâches du script
pulse.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)
pulse.run(n=100)                                       # http://127.0.0.1:8050/ ; Ctrl-C pour quitter
```

La page est générée à partir de ce que vous déclarez. Elle met en pause et exécute pas à pas (Espace, →), et, avec `SPUlse(probes="all")`, chaque socket du graphe s'observe d'un clic (coût affiché dans le graphe). Réglez les widgets avec leur engrenage, épinglez une sonde (« Pin »), puis **Save layout** : la page est enregistrée dans `<script>.layout.json`, reprise au lancement suivant et rechargée dès que vous modifiez le fichier.

Pour une séquence déjà construite et une boucle à vous : `spulse.SequenceMonitor(seq)`, voir [démarrage](docs/guide/demarrage.md).

## Aller plus loin

- [Démarrage](docs/guide/demarrage.md) : installation, paramètres, contrôles, pause et arrêt
- [Taps](docs/guide/taps.md) : afficher le signal d'une socket
- [Mode debug](docs/guide/debug.md) : exécuter tâche par tâche et lire les sockets
- [Format de layout](docs/guide/layout.md) et [widgets](docs/guide/widgets.md)
- [Le guide complet](docs/guide/README.md), le [plan](docs/plan-spulse.md)
