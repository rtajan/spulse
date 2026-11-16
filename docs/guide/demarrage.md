# Démarrage

## Installer

Depuis la racine du dépôt, dans un environnement virtuel :
```
python3.13 -m venv .venv
.venv/bin/pip install -e ".[dev]"     # spulse, websockets, pytest
```
StreamPU n'est pas sur PyPI : il doit être installé dans le même environnement, ou rendu visible avec `STREAMPU_SITE=<site-packages d'un environnement qui l'a> scripts/setup-env.sh` (crée aussi `.venv`).
Dépendance : `websockets` (installée avec le paquet). Sans elle, le Monitor fonctionne en HTTP seul. StreamPU doit être installé dans le même environnement.

## Le plus simple : `SPUlse`

`SPUlse` construit la séquence à partir des tâches du script, sert les pages et exécute la boucle :

```python
import streampu as spu
import spulse

# ... créer les modules et les relier, comme d'habitude (sans construire la Sequence) ...
pulse = spulse.SPUlse(layout="mon_layout")            # layout facultatif : page générée sinon
pulse.tap(y, "iq", complex=True)                      # observer une socket (avant run)
pulse.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)
pulse.run(n=100, sleep=0.01)                          # 100 trames par lot ; Ctrl-C pour quitter
```

La page (`http://127.0.0.1:8050/`, ouverte toute seule depuis un terminal de la machine) met en pause, arrête, remet à zéro et exécute **pas à pas** : SPUlse possède la boucle, le pas à pas marche sans rien écrire. La page reste en ligne après la fin de la séquence ou un arrêt, jusqu'à Ctrl-C.

| Paramètre | Rôle |
| --- | --- |
| `SPUlse(sequence)` | une `spu.Sequence` déjà construite (sinon SPUlse la construit) |
| `firsts=[...]`, `n_threads=1` | tâches de départ (défaut : celles du script) et nombre de threads ; le pas à pas demande un seul thread |
| `probes="all"` | une sonde inactive sur chaque socket de sortie : tout le graphe s'observe d'un clic (voir [taps](taps.md#des-sondes-partout--probesall)) |
| `browser` | ouvrir la page au démarrage (défaut : depuis un terminal de cette machine, pas sous SSH) |
| `port` | le port ; sans lui, la variable d'environnement `SPULSE_PORT`, sinon 8050 |
| `paused` | démarrer la séquence en pause, jusqu'à ▶ sur la page (défaut : en pause quand la page s'ouvre toute seule, sinon elle tourne) |
| autres | ceux de `SequenceMonitor` : `layout`, `port`, `period`, `host`, `ws_port`... |

| Méthode | Rôle |
| --- | --- |
| `run(n=1, sleep=0, each=None, keep_serving=True, show_stats=False)` | tout en un : démarrer, attendre Ctrl-C, arrêter. `each()` est appelé après chaque lot, sur le thread de la boucle |
| `start(...)` / `wait()` / `stop()` | les mêmes étapes séparées ; `start(loop=False)` laisse la boucle au script : `while pulse.run_control.gate(): pulse.run_control.exec(pulse.sequence, n)` |
| `add_control`, `add_rate`, `add_scalar`, `tap` | comme ci-dessous, déclarables avant ou après `start` (sauf `tap` : avant) |

Une fois démarré, `pulse.monitor` est le `SequenceMonitor`, et ses méthodes s'appellent aussi sur `pulse` (`pulse.set_control(...)`, `pulse.layout_info()`).

## Lancer le Monitor (séquence et boucle à vous)

Pour une séquence construite ailleurs et une boucle écrite à la main (comme `SequenceRunner` de l'ADSB) :

```python
import spulse

# seq : une spu.Sequence ; le Monitor active les stats des tâches (stats=True)
monitor = spulse.SequenceMonitor(seq, period=1.0, port=8050)
monitor.start()
# ... exécuter la séquence ...
monitor.stop()
```
`SequenceMonitor` s'utilise aussi comme gestionnaire de contexte (`with`). Exemple complet : [examples/monitor_streampu.py](../../examples/monitor_streampu.py) (StreamPU seul) ; `.venv/bin/python examples/monitor_streampu.py`.

Ouvrir ensuite `http://127.0.0.1:8050/` : sans layout, la page est générée à partir de ce que le script déclare (contrôle de séquence, une tuile par débit ou grandeur, un curseur par contrôle, graphe, top, une vue par tap). Réglez-la avec l'engrenage des widgets, puis **Save layout** l'enregistre dans `<script>.layout.json`, repris au lancement suivant (voir [layout](layout.md)). Les pages d'origine restent : `/graph`, `/top`, et `/embed` pour les intégrer ailleurs.

## Paramètres de `SequenceMonitor`

| Paramètre | Défaut | Rôle |
| --- | --- | --- |
| `period` | 1.0 | secondes entre deux échantillons |
| `window` | `period` | fenêtre (s) des moyennes, parts de temps et débits |
| `host`, `port` | 127.0.0.1, 8050 | adresse du serveur HTTP |
| `ws_port` | le port HTTP | WebSocket sur le port HTTP ; un numéro : un port à lui ; `False` le désactive (voir [accès à distance](acces-distant.md)) |
| `history` | 120 | nombre d'échantillons gardés |
| `isolate` | auto | modules comptés à part (par défaut ceux qui ont `fifo_level`) |
| `layout` | `<script>.layout.json` ou automatique | dict, chemin ou nom (`"signal"` trouve `layouts/signal.json` à côté du script) ; voir [layout](layout.md) |
| `stats` | `True` | active `stats` (et remet à zéro) les tâches qui ne mesuraient pas ; `False` n'y touche pas |

## Contrôles et débits

```python
monitor.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)   # curseur dans la page graphe
monitor.add_rate("crc_ok", sink.send, label="CRC OK")                    # événements par seconde
```
Pour une action plutôt qu'un réglage (un bouton), `momentary=True` : `on_change` est appelé à chaque requête, même avec la même valeur, et le contrôle reste au repos à `min`. Une grandeur quelconque se publie avec `add_scalar` (voir [sources](sources.md)). Les widgets qui les affichent sont décrits dans [widgets.md](widgets.md).

Les débits se déclarent avant `start()`. `on_change(valeur)` est appelé depuis le thread HTTP ; la valeur est bornée à `[min, max]` et alignée sur `step`.

## Piloter la séquence (pause, arrêt, remise à zéro)

```python
run = monitor.add_run_control()   # avant start()
while run.gate():                 # dans la boucle qui exécute la séquence
    run.exec(seq, 1000)           # à la place de seq.exec_n_times(1000) : permet aussi le pas à pas
```
Voir [widgets.md](widgets.md#contrôle-de-séquence) et [debug.md](debug.md) : la boucle doit appeler `gate()` entre deux lots, et `run.exec` pour le pas à pas.

## Transport
Les pages graphe et top reçoivent les statistiques par WebSocket. Le WebSocket passe par le port HTTP : un seul port à ouvrir, ou un seul tunnel SSH (voir [accès à distance](acces-distant.md)). S'il est indisponible (`websockets` absent, proxy qui le refuse), elles interrogent `/api/stats` chaque période, comme avant, et se reconnectent toutes les 3 s. Voir le [protocole](protocole.md).

## Remarques
- Les durées moyennes, parts de temps et débits sont mesurés sur la fenêtre ; `min`/`max` sont depuis le démarrage.
- Les compteurs des tâches ne sont jamais remis à zéro par le Monitor.
