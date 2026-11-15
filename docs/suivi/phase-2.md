# Suivi — Phase 2 : taps et widgets signal (P2)

Critère de passage : validé sur 2 séquences non ADSB, surcoût du tap négligeable.

| Étape | Statut | Résumé |
| --- | --- | --- |
| 1 · API de hook de StreamPU depuis Python | Terminée (15 nov. 2026) | pas de hook ; collector Python déclaré d'avance retenu |
| 2 · Taps et source `vector` / `complex_vector` | À faire | `spulse.tap(...)` avant la construction, anneau sans verrou, décimation dans le codelet, protocole des trames binaires |
| 3 · Widgets signal | À faire | IQ temporel, tableau de socket, constellation, périodogramme, waterfall |
| 4 · Activer un tap depuis le graphe | À faire | clic sur une socket qui a un tap déclaré, puis « observer » (activation à chaud) |
| 5 · Validation sur 2 séquences non ADSB, mesure du surcoût | À faire | critère de passage |

**Décision (avec l'utilisateur, 15 novembre 2026)** : collector Python déclaré d'avance. `spulse.tap(socket, ...)` s'appelle avant la construction de la séquence ; le tap s'active et se désactive à chaud depuis la page ; la décimation se fait dans le codelet. Écartés : décimation par Switcher C++ (montage plus fragile, à reprendre si le GIL gêne en pratique) et hook C++ dans StreamPU (bloquerait la phase, à proposer aux mainteneurs en phase 6). Le « clic sur une socket du graphe, puis observer » du plan devient : activer un tap déclaré d'avance.

Le découpage sera confirmé au début de chaque étape.

## Étape 1 · API de hook de StreamPU depuis Python

Version de StreamPU examinée : `1.0.3.post14+g408afb689` (celle de l'environnement ADSB), Python 3.13, macOS.

**Résultat : StreamPU n'a pas de hook pre/post sur une tâche.**
- La classe `Task` (C++ et Python) expose `stats`, `fast`, `debug` (affichage sur la console), `exec`, `reset`, `interrupt_processing` / `abort_processing`... mais aucun point d'accroche appelé avant ou après l'exécution. Le `codelet` (la fonction qu'exécute la tâche) existe en C++ (`std::function`) mais n'est pas modifiable depuis Python pour une tâche existante.
- Les modules `Probe_*` ne conviennent pas : ils alimentent un `Reporter_probe` (colonnes de console), sans donner accès aux trames.
- Les en-têtes ne contiennent ni `hook`, ni `callback`, ni `observer`.

**Ce qui fonctionne : un module Python inséré dans le flux** (le « collector » du plan). Un `spu.Stateless()` peut créer une tâche, une socket d'entrée et un codelet Python (`create_task`, `create_socket_in`, `create_codelet`) ; la tâche se branche sur n'importe quelle socket de sortie (une sortie peut alimenter plusieurs tâches), apparaît dans le graphe et ses durées sont mesurées par les stats. Le codelet s'exécute sur le thread de la séquence, juste après la tâche amont : la lecture de la socket est cohérente et ne viole pas la règle « jamais de lecture d'un autre thread ». Script d'essai : [scripts/tap_prototype.py](../../scripts/tap_prototype.py) (`.venv/bin/python scripts/tap_prototype.py base|tap_noop|tap_copy`).

**Mesures** (séquence de 3 tâches, trame de 2048 entiers 32 bits = 8 Kio, une exécution = une trame) :

| Cas | µs par trame | Écart |
| --- | --- | --- |
| Sans tap | 9,44 | – |
| Tap Python qui ne fait rien | 9,68 | +0,24 |
| Tap Python qui copie la trame (8 Kio) | 11,41 | +1,97 |
| Avec le Monitor et un tableau de bord ouvert dans Chrome, sans tap | médiane 105,4 kframes/s | – |
| Idem, avec un tap qui ne fait rien | médiane 102,2 kframes/s (-3 %), pire lot 58 contre 82 kframes/s | |

**Limite majeure : le GIL.** Le codelet Python a besoin du verrou de l'interpréteur à chaque trame, alors que le reste de la séquence (C++) ne le prend pas. Si un autre thread Python travaille en continu, la séquence attend jusqu'à l'intervalle de bascule (5 ms par défaut) à chaque trame : avec un thread qui calcule en boucle, la séquence avec tap n'a pas fini ses 100 000 trames en trois minutes, contre quelques secondes sans tap. Dans l'usage réel (Monitor, WebSocket, un tableau de bord ouvert), les autres threads dorment la plupart du temps : -3 % en médiane, mais des à-coups plus longs. Conséquences :
1. le coût du tap dépend des autres threads Python du processus ; le critère « surcoût négligeable » doit être mesuré dans les conditions réelles, y compris les pires lots ;
2. le tap ne peut pas être décimé sans payer le GIL : le codelet est appelé à chaque trame même s'il ne copie qu'une trame sur dix ;
3. en mode Fast (plusieurs threads, tâches répliquées), les codelets Python se sérialiseraient sur le GIL : le tap Python y serait un goulot.

**Limite de conception : pas d'ajout à chaud.** Une `Sequence` est construite à partir des tâches de départ ; on ne peut pas y insérer une tâche ensuite. Le tap doit donc être déclaré avant la construction de la séquence (ou la séquence reconstruite, ce que prévoit la phase 3). Le « clic sur une socket du graphe, puis observer » du plan ne peut pas ajouter un tap à une séquence déjà construite : il pourrait seulement activer ou désactiver un tap déclaré d'avance.

**Non vérifié**
- Trames à plusieurs frames par socket (`n_frames > 1`) : le codelet reçoit un `frame_id`, non essayé.
- Sockets complexes (ADSB : flottants entrelacés) : le tap voit des `float32` ; l'interprétation I/Q reste à configurer.
- Un tap dans un pipeline multi-étages (Fast).
- L'effet d'un tap sur une radio USRP en temps réel.
- La substitution d'un hook C++ : pas de code StreamPU modifié ici.

## Comment vérifier l'avancée (état à la fin de l'étape 1)

Pas de visuel à cette étape : c'est une vérification et une décision.
1. **Lire** la section « Étape 1 » ci-dessus et la mise à jour du [plan](../plan-spulse.md#modes-dexécution-et-points-dobservation) (section « Les taps »).
2. **Rejouer les mesures** : `.venv/bin/python scripts/tap_prototype.py base` puis `tap_noop` puis `tap_copy` (quelques secondes chacun) ; relever les « µs par trame ». Les valeurs dépendent de votre machine ; l'ordre de grandeur attendu est +0,2 µs (tap vide) et +2 µs (tap qui copie 8 Kio) par rapport à `base`.
3. **Constater l'absence de hook** : `grep -rni "hook\|callback" /Users/rtajan/workspace/adsb/env/lib/python3.13/site-packages/streampu/include/streampu/Runtime` ne renvoie rien de pertinent (seulement `register_timer`).
