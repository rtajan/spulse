# Mode debug : exécution pas à pas

## Déboguer en quelques lignes

```python
import spulse
...              # les modules StreamPU du script, reliés comme d'habitude
spulse.debug()
```

C'est tout : SPUlse construit la séquence, pose **une sonde sur chaque socket**, ouvre la page de debug et **démarre en pause** (▶ pour lancer). La page, générée, a la barre de lecture et de pas à pas, le graphe, l'explorateur de sockets (tableaux, graphiques, forme et complexe à décrire), le top et les points d'arrêt ; « Save layout » en fait un `<script>.layout.json` que le prochain lancement reprend. Exemple : [examples/debug_quickstart.py](../../examples/debug_quickstart.py) (une douzaine de lignes, dont la séquence).

- **Pas fait pour le temps réel** : les sondes, le pas à pas et les points d'arrêt ralentissent la séquence (voir les coûts plus bas). Pour mesurer ou pour la radio, utiliser `SPUlse(...).run()` sans sondes.
- **Les sondes** sont incluses par défaut. L'engrenage du graphe a une option **probes** : `all` (toutes), `declared` (seulement les taps que le script a déclarés) ou `none` : elle les *cache* dans le graphe, mais elles tournent toujours (leur coût reste affiché dans la pastille « N probes · +x / frame »). Pour ne pas les poser du tout : `spulse.debug(probes=False)`.
- **Les tâches des sondes ne sont pas des pas** : en pas à pas, la tâche d'une sonde s'exécute avec la tâche qu'elle observe ; la position nomme la tâche observée, jamais « Tap … ».
- **Réglages** : `spulse.debug(paused=False)` (démarrer en marche), `n=` et `sleep=` (trames par lot, 1 et 5 ms par défaut), et les options de `SPUlse` (`port=`, `layout=`, `firsts=`, `n_threads=`). Le port aussi par la variable d'environnement `SPULSE_PORT`. Avec une séquence déjà construite (`spulse.debug(seq)`), il n'y a pas de sondes : SPUlse ne peut pas ajouter de tâche à une séquence construite.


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

## Démarrer en pause

Pour ne perdre aucune trame pendant que la page s'ouvre, `SPUlse` **démarre la séquence en pause** quand la page s'ouvre toute seule (une personne devant un terminal) : le terminal affiche « paused at start, press play on the page », et la séquence ne tourne qu'après ▶. Sous un test, SSH ou un service (pas de page ouverte automatiquement), elle tourne dès le début. On force le choix avec `SPUlse(..., paused=True)` ou `paused=False` ; avec `SequenceMonitor`, `add_run_control(paused=True)`.

## Explorer les données comme dans MATLAB ou Spyder : `socket-explorer`

Une socket n'a pas de description : StreamPU ne connaît que sa taille et son type. Le widget `socket-explorer` liste **toutes les sockets de la séquence** (comme l'espace de travail de MATLAB : tâche, socket, direction, type, taille, comment elles sont lues, min et max des sorties à chaque pas) et montre les valeurs de celle qu'on choisit dans un **tableau défilant** (indices de ligne et de colonne fixes, 65 536 valeurs au plus, seules les cellules visibles sont dessinées). La liste ne montre par défaut que les **sorties et les sockets « forward »**, sans les sockets `status` (le code de retour de chaque tâche) ni celles des tâches de tap et de sonde ajoutées par SPUlse. Les propriétés `showInputs`, `showStatus` et `showTaps` du widget (engrenage, ou dans le layout) les ajoutent ; elles sont fausses par défaut. Le tableau est **en haut** et la liste des sockets **dessous** ; sans description, les valeurs sont **en ligne** (une ligne, N colonnes, comme un vecteur ligne de MATLAB). Layout d'exemple : [explorer.json](../../examples/layouts/explorer.json) ; essai : `.venv/bin/python examples/signals.py --layout examples/layouts/explorer.json`, pause, un pas, clic sur « Tone source / out ».

L'utilisateur dit comment lire la socket, dans la barre au-dessus du tableau :
- **Complex (I, Q interleaved)** : les valeurs sont des paires I, Q à la suite ; 2N valeurs font N complexes (un nombre impair ignore la dernière valeur, avec une note). **Show** choisit l'affichage : `re + im·j`, module, phase (rad), partie réelle ou imaginaire.
- **Shape** : `32x32`, `4x256`, `4,256`... ; `?x8` déduit un des deux nombres ; vide : une ligne ; un seul nombre (`16`) : une ligne de 16. Une forme qui ne tombe pas juste n'est pas appliquée : un message dit « shape 30x30 needs 900 complex values, the socket has 1024 » et les données restent visibles en ligne.
- **Fill by** : remplir ligne par ligne (C, par défaut) ou colonne par colonne comme le `reshape` de MATLAB.
- **Plot** : un graphique (temps, spectre, waterfall, constellation) sous le tableau, sur les valeurs ou, si la socket est complexe, sur les paires I/Q.

**Sélectionner et copier** : glisser sur le tableau sélectionne un rectangle de cellules ; clic sur un numéro de ligne ou de colonne sélectionne la ligne ou la colonne, sur le coin en haut à gauche tout le tableau ; Maj + clic ou Maj + flèches étend la sélection ; Échap l'efface. **Ctrl ou Cmd + C**, ou le bouton « Copy selection » (« Copy all » quand rien n'est sélectionné), copie les valeurs avec leur précision de `float32` (0.1 reste `0.1`) dans le format choisi par « Copy as » : liste Python (`[1, 2, 3]`, liste de listes pour un rectangle ; `1+2j` pour un complexe ; `float('nan')`), tableau NumPy (`np.array([...])`), MATLAB (`[1 2 3; 4 5 6]`, `1+2i`) ou texte à tabulations qui se colle dans un tableur. Une ligne ou une colonne seule donne une liste plate. La ligne d'information dit ce qui est sélectionné et copié. Avec « Show » sur module, phase, partie réelle ou imaginaire, ce sont ces valeurs réelles qui sont copiées.

**Histogramme** : le widget `histogram` ([widgets.md](widgets.md)) est dans le menu « Plot » de l'explorateur, dans le menu des panneaux de sonde et dans l'inspecteur de sockets ; il montre la répartition des valeurs de la socket (le module pour une socket complexe, ou la partie de votre choix avec `of`).

La ligne d'information donne la forme, le type, la trame, min, max, moyenne et écart type (du module pour un complexe), et le nombre de NaN ou Inf. Survoler une cellule en donne la valeur exacte. La description est gardée **par socket** dans la propriété `describe` du widget (clé « numéro de tâche:nom de socket ») ; la ligne d'état de la page signale le changement et **Save layout** l'écrit dans le layout.

**Limites** : les valeurs passent en `float32` (un entier au-delà de 2²⁴ perd des chiffres) ; seule la socket choisie est copiée, pas toutes à la fois ; la socket doit avoir un buffer (les entrées lisent celui de la sortie liée) ; au plus 65 536 valeurs (les suivantes sont signalées « first N of M »).

## Points d'arrêt

Arrêter la séquence en marche **juste après** ou **juste avant** une tâche, toujours ou **quand une condition sur ses données est vraie**. Il faut `add_run_control()` et une boucle qui passe par `run.gate()` et `run.exec`, comme pour le pas à pas. Layout d'exemple : [breakpoints.json](../../examples/layouts/breakpoints.json).

- **Poser** : **clic droit sur une tâche du graphe** : un menu propose « Break before » et « Break after », avec un champ pour une condition (vide : à chaque fois ; Entrée : après), et liste les points d'arrêt de la tâche, chacun avec sa croix ; Échap le ferme. Raccourcis : **Alt + clic** pour s'arrêter après elle, **Alt + Maj + clic** pour s'arrêter avant elle (un point rouge apparaît sur le coin droit de la boîte pour « après », gauche pour « avant » ; le même geste l'enlève), ou « + Add » dans le widget `breakpoints`, qui liste les points d'arrêt : case d'activation, tâche, socket lue comme `x` (par défaut la première sortie), condition, compteur de passages et durée moyenne de la condition, croix pour supprimer. Point plein : actif ; creux : désactivé ; plus gros : avec condition.
- **Quand ça s'arrête** : « après » : la séquence passe en pause juste après la tâche (le graphe l'indique « ran » et la cerne en rouge, l'explorateur et l'inspecteur montrent ses données). « Avant » : la tâche n'a pas tourné, elle est marquée « next », et l'explorateur et l'inspecteur montrent ses données d'entrée. Le widget donne la tâche et la condition. ▶ reprend ; elle s'arrête de nouveau à la prochaine fois. Une tâche qui s'arrête au milieu d'une trame laisse la trame à moitié faite : le pas à pas continue de là. Reprendre après un « avant » exécute la tâche, puis s'arrête de nouveau à la trame suivante.
- **Condition « avant »** : `x` est par défaut la première *entrée* de la tâche (ce que les tâches amont ont calculé, ce qu'elle va lire) ; les sorties contiennent encore la trame précédente. **Limite** : l'ordre des tâches d'une trame est appris à la fin de la première trame passée tâche par tâche ; pendant cette première trame, les points d'arrêt « avant » ne se déclenchent pas.
- **Condition** : une expression Python courte, vérifiée avant d'être acceptée. Noms : `x` (la socket choisie, à plat), `z` (les mêmes valeurs en paires I/Q : complexes), `s[i]` (la socket i de la tâche, pour une condition sur une entrée), `frame` (trames terminées), `n` (nombre de valeurs de `x`). Fonctions : `abs max min sum mean std median any all isnan isinf isfinite sqrt argmax argmin len real imag angle`. Exemples : `max(abs(x)) > 0.8`, `x[0] == 0`, `any(isnan(x))`, `mean(abs(z)) < 0.1 and frame > 100`, `s[0][0] != s[1][0]`. Refusés avec un message : attributs (`x.max()`), appels autres que ces fonctions, `**`, listes, chaînes, `lambda`, noms inconnus. Une condition qui échoue à l'exécution (`x[10]` sur 4 valeurs) arrête la séquence, se **désactive** et affiche son erreur.
- **Coût** (mesuré avec [scripts/measure_breakpoints.py](../../scripts/measure_breakpoints.py), 3 tâches, trames de 2048 entiers) : sans point d'arrêt actif, aucun coût (9,5 µs par trame) ; avec un point d'arrêt actif, la séquence passe tâche par tâche (12,5 µs) ; une condition ajoute 7 µs (`max(abs(x)) > 1e9`, 19 µs par trame) ou 4 µs (`x[0] > 1e9`, 16,6 µs). Seules les sockets nommées par la condition sont lues. Le widget affiche la durée moyenne de chaque condition ; le coût croît avec la taille de la socket.
- **Dans le layout** : le widget `breakpoints` garde la liste dans sa propriété `breakpoints` (tâche, socket, condition, activation) : « Save layout » l'écrit, et un serveur qui redémarre sans point d'arrêt reçoit ceux du layout. Les numéros de tâche suivent le graphe : si la séquence change, la liste est à revoir.
- **En Python** : `run.add_breakpoint("Tone source", "max(abs(z)) > 0.8")` (la tâche par son index, sa `Task` ou son nom ; `when="before"` pour s'arrêter avant elle ; renvoie l'identifiant) ; `monitor.set_breakpoints([...])` remplace toute la liste. HTTP : `GET` et `POST /api/breakpoints` ([api-http.md](api-http.md)).

## Essai sur la chaîne ADSB

Avec l'explorateur et les points d'arrêt : `PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py --debug` (`--debug` : une sonde sur chaque socket, la page de debug générée, démarrage en pause ; le layout par défaut de la démonstration, `adsb_dashboard`, n'a aucun widget qui montre une socket) (page générée : graphe, explorateur, top, points d'arrêt). Vérifié le 16 novembre 2026 sur les 44 tâches : la liste montre 53 sockets de sortie sur 162 (les entrées, les `status` et les taps sont masqués) ; les sockets du synchroniseur de trames (12 entrées, `out` 448 valeurs, `sync_val`, `pos`, `path`) se lisent avec leurs min et max ; un point d'arrêt *avant* `Frame_Synchronizer_ADSB · synchronize` (tâche n° 43) avec la condition `max(x) > 0` arrête la séquence sans l'exécuter (la tâche annoncée « next » est la n° 43), les conditions `max(abs(z)) > 0.5`, `x[0] == 0` et `any(isnan(x))` sont acceptées et `x.max()` refusée. Les valeurs sont en ligne ; la sortie `out` est probablement des paires I/Q : cocher « Complex » pour la lire en complexes.

Le test de départ (sans les nouveaux widgets) reste valable :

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
- **Pas encore** : des actions autres que l'arrêt (capturer, compter, journaliser : triggers du plan) et les conditions sur la durée ou les compteurs ; tout client connecté peut piloter (le serveur écoute sur 127.0.0.1 par défaut).
