# Mode debug : exécution pas à pas

Le mode debug fait avancer la séquence **une tâche, une trame ou N trames à la fois**, montre où l'on en est dans le graphe et affiche les données de la tâche qui vient de s'exécuter. Conception et mesures : [proposition](../propositions/mode-debug-pas-a-pas.md).

## Dans votre script

**Avec `SPUlse`** (`pulse.run(...)`, voir [démarrage](demarrage.md)) : rien à faire, SPUlse possède la boucle.

**Avec votre propre boucle**, elle appelle `run.exec(seq, n)` à la place de `seq.exec_n_times(n)` :

```python
run = monitor.add_run_control()      # avant monitor.start()
while run.gate():                    # pause, arrêt, remise à zéro, et les demandes de pas
    run.exec(seq, 1000)              # en marche : exec_n_times(1000) ; en pause : le pas demandé par la page
```
`add_run_control(debug=False)` désactive le pas à pas. Sans `run.exec` dans la boucle, la pause et l'arrêt marchent comme avant, mais le pas à pas est refusé avec un message (« the loop does not call run.exec »).

## Dans la page

Layout d'exemple : [examples/layouts/debug.json](../../examples/layouts/debug.json) ; essai : `.venv/bin/python examples/signals.py --layout examples/layouts/debug.json`.

1. **Mettre en pause** (⏸). Les boutons de pas ne s'activent qu'en pause.
2. **Avancer** avec les boutons à droite de la barre de lecture (widget `sequence-control`) :

   | Bouton | Effet |
   | --- | --- |
   | ⏭ **tâche suivante** | exécute une seule tâche, dans l'ordre de la séquence ; à la fin d'une trame, le pas suivant passe à la trame d'après |
   | ⏩ **reste de la trame** | exécute les tâches jusqu'à la fin de la trame (depuis une frontière : une trame entière) |
   | **×N** | termine la trame en cours par des pas, puis exécute N trames à pleine vitesse (N dans le champ à côté), et se remet en pause |
   | ▶ | reprend la marche normale (la trame en cours est terminée d'abord) |

   Au clavier : **Espace** met en pause ou reprend, **→** exécute la tâche suivante, **Maj+→** le reste de la trame, **N** lance N trames ; **?** affiche l'aide (aussi le bouton « ? » de la barre). Les raccourcis sont ignorés pendant la saisie dans un champ.
3. **Lire la position** : le texte de la barre donne « frame n · next *tâche* · ran *tâche* », et le graphe marque la tâche qui s'est exécutée en dernier (contour plein, « ran ») et celle qui s'exécutera au prochain pas (pointillés, « next »). Un tap n'est pas une boîte du graphe : sa marque va sur la tâche qu'il observe.
4. **Voir les données** avec le widget `debug-inspector` : **cliquer sur une tâche du graphe** (en pause) l'affiche dans l'inspecteur ; ou choisir la tâche dans sa liste (par défaut celle qui vient de s'exécuter) et l'une de ses sockets (entrées et sorties), les lire comme des valeurs ou comme des paires I/Q entrelacées, et choisir l'affichage (tableau, signal temporel, spectre, waterfall, constellation). Pendant la marche normale les marques disparaissent et les boutons de pas se grisent.

## Essai sur la chaîne ADSB

La chaîne de synchronisation de trames de l'ADSB (44 tâches, 17 boîtes dans le graphe) se parcourt pas à pas, sans radio :

```
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py --layout examples/layouts/adsb_debug.json
```
puis `http://127.0.0.1:8050/dashboard`. La démonstration ([adsb_dashboard_demo.py](../../examples/adsb_dashboard_demo.py)) passe par `SPUlse.run`, qui possède la boucle. Les groupes de branches parallèles (« ×4 ») portent la marque de la tâche qu'ils contiennent ; l'inspecteur lit les sockets du filtre d'entrée, des retards, de l'énergie ou du synchroniseur (complexes entrelacés : choisir « I/Q pairs »). Sur 44 pas, la tâche annoncée « next » est chaque fois celle qui s'exécute.

**Avec la vraie radio** (`app/adsb_radio.py`) : pas encore possible. L'application exécute la séquence par `adsb.SequenceRunner`, dont la boucle appelle `sequence.exec()` jusqu'à la fin ; il faudrait que ce `SequenceRunner` (dépôt ADSB, non modifié par SPUlse) exécute par lots avec `run.gate()` et `run.exec`.

## Comment ça marche (et ce que ça garantit)

- StreamPU exécute une tâche par appel de `Sequence.exec_step()` et rend la tâche, puis `None` en fin de trame. Tout se passe sur **le thread de la boucle** : la copie des sockets est faite par le thread qui vient d'exécuter la tâche, jamais par un autre, et rien ne s'exécute pendant que la séquence attend dans `gate()`.
- La page reçoit la position dans la source `state:debug` (type `state`) et les données dans `debug:socket` (valeurs) et `debug:socket_iq` (mêmes données lues en paires I/Q). Les commandes sont les contrôles `control:debug_step` (1 tâche, 2 trame, 3 N trames), `control:debug_count`, `control:debug_task` (−1 : la dernière exécutée) et `control:debug_socket`.
- Changer la tâche ou la socket inspectée en pause fait relire la socket par la boucle, à son prochain réveil, et non par le thread qui a reçu la demande.
- Le temps passé en pause n'est pas compté dans les durées des tâches ; les débits tombent à zéro.

## Limites

- **Séquence mono-thread** : un pipeline à plusieurs étages passera par le mode Fast (phase 4).
- **Surcoût** : en pas à pas, chaque tâche coûte un appel Python (environ 0,4 µs) ; la marche normale n'est pas ralentie.
- **Source temps réel (USRP)** : s'arrêter perd des échantillons.
- **L'ADSB** : `app/adsb_radio.py` exécute la séquence par `SequenceRunner`, dont la boucle appelle `sequence.exec()` jusqu'à la fin : il faudrait la modifier (dépôt ADSB) pour qu'elle passe par `run.gate()` et `run.exec`.
- **Pas encore** : les points d'arrêt (avant ou après une tâche, puis conditionnels), qui sont la suite prévue ; tout client connecté peut piloter (le serveur écoute sur 127.0.0.1 par défaut).
