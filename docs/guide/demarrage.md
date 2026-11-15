# Démarrage

## Installer

Depuis la racine du dépôt, dans un environnement virtuel :
```
python3.13 -m venv .venv
.venv/bin/pip install -e ".[dev]"     # spulse, websockets, pytest
```
StreamPU n'est pas sur PyPI : il doit être installé dans le même environnement, ou rendu visible avec `STREAMPU_SITE=<site-packages d'un environnement qui l'a> scripts/setup-env.sh` (crée aussi `.venv`).
Dépendance : `websockets` (installée avec le paquet). Sans elle, le Monitor fonctionne en HTTP seul. StreamPU doit être installé dans le même environnement.

## Lancer le Monitor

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
| `ws_port` | `port + 1` | port du WebSocket ; `False` le désactive |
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
Les pages graphe et top reçoivent les statistiques par WebSocket. Si le port WebSocket est indisponible (occupé, `websockets` absent, pare-feu), elles interrogent `/api/stats` chaque période, comme avant, et se reconnectent toutes les 3 s. À distance, ouvrir aussi le port WebSocket. Voir le [protocole](protocole.md).

## Remarques
- Les durées moyennes, parts de temps et débits sont mesurés sur la fenêtre ; `min`/`max` sont depuis le démarrage.
- Les compteurs des tâches ne sont jamais remis à zéro par le Monitor.
