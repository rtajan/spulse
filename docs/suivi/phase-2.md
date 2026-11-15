# Suivi — Phase 2 : taps et widgets signal (P2)

Critère de passage : validé sur 2 séquences non ADSB, surcoût du tap négligeable.

| Étape | Statut | Résumé |
| --- | --- | --- |
| 1 · API de hook de StreamPU depuis Python | Terminée (15 nov. 2026) | pas de hook ; collector Python déclaré d'avance retenu |
| 2 · Taps et source `vector` / `complex_vector` | Terminée (15 nov. 2026) | `spulse.tap(...)` avant la construction, anneau sans verrou, décimation dans le codelet, protocole des trames binaires |
| 3 · Widgets signal | Terminée (15 nov. 2026) | IQ temporel, tableau de socket, constellation, périodogramme, waterfall |
| 4 · Activer un tap depuis le graphe | Essai livré, à juger (15 nov. 2026) | les taps sont des sondes du graphe ; cliquer ouvre un panneau, à droite du graphe, qui les observe |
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


## Étape 2 · Taps et sources `vector` / `complex_vector`

**Livrables**
- [spulse/tap.py](../../spulse/tap.py) : `spulse.tap(socket, nom, every, max_elmts, complex, fps)` (module Python inséré dans le flux), `TapBuffer` (anneau de 4 trames sans verrou, une trame déchirée est écartée), `TapPump` (publie au plus `fps` trames par seconde).
- [spulse/frames.py](../../spulse/frames.py) et [sdk/frames.js](../../spulse/static/sdk/frames.js) : format binaire des trames (en-tête de 32 octets, identifiant, charge `float32` alignée), encodeur et décodeur.
- Transport : messages binaires WebSocket ; repli HTTP en `application/octet-stream` ; le registre de sources sait combien de clients regardent chaque source (`on_demand`) : un tap ne copie que s'il y a au moins un abonné (ou une page qui interroge en HTTP depuis moins de 5 s).
- Monitor : `monitor.add_tap(tap)`, `GET /api/taps`.
- `source-view` affiche une trame (taille, extrêmes, premières valeurs).
- Exemple : taps `z` (vector) et `z_iq` (complex_vector) dans [monitor_streampu.py](../../examples/monitor_streampu.py) ; layout [taps.json](../../examples/layouts/taps.json).
- Tests : [test_tap.py](../../tests/test_tap.py) (6 : format des trames, anneau, dont un essai où un écrivain remplit chaque trame d'une valeur unique et le lecteur ne doit jamais voir deux valeurs), [test_tap_sequence.py](../../tests/test_tap_sequence.py) (tap dans une vraie séquence : décimation, trames paires, I/Q), 2 de plus dans [test_ws.py](../../tests/test_ws.py) (binaire, demande), 1 test JS Python vers JavaScript, 2 tests navigateur (WebSocket et HTTP).
- Guide : [taps.md](../guide/taps.md), [protocole.md](../guide/protocole.md) (trames binaires), [sources.md](../guide/sources.md), [api-http.md](../guide/api-http.md).

**Vérifié**
- Dans Chrome avec la séquence StreamPU : avant l'ouverture de la page, les taps comptent les trames mais ne copient rien (`captured` = 0) ; page ouverte, ils copient et publient (67 trames en quelques secondes, à 20 par seconde au plus) ; page fermée, ils s'arrêtent et `captured` ne bouge plus. Même comportement en repli HTTP, avec arrêt 5 s après la dernière requête (tests).
- Le widget affiche « 512 elements » pour le vector et « 256 complex samples » pour le complex_vector, sans erreur de console.
- Une trame encodée en Python est décodée à l'identique en JavaScript.
- Le tap apparaît dans le graphe (« Tap z », tâche `observe`) ; sa durée moyenne affichée était d'environ 0,7 µs avec une copie toutes les 10 trames.
- Données : sur `y = x + x`, toutes les valeurs reçues sont paires ; la décimation `every=4` copie 10 trames sur 40.

**Non vérifié**
- Le surcoût sur une séquence réelle face à un cahier des charges : c'est le critère de l'étape 5.
- Sockets à plusieurs trames (refusées avec un message), pipelines multi-threads, tap sur la radio USRP.
- Beaucoup de clients abonnés au même tap, ou de gros `max_elmts` (le débit réseau n'a pas été mesuré).
- Les widgets de signal : ils arrivent à l'étape 3.

**Limites connues** : le tap doit exister avant la construction de la séquence (pas d'ajout à chaud) ; il prend le GIL à chaque trame (voir l'étape 1).

## Étape 3 · Widgets de signal

**Livrables**
- Widgets : [iq-time](../../spulse/static/widgets/iq-time.js), [constellation](../../spulse/static/widgets/constellation.js), [periodogram](../../spulse/static/widgets/periodogram.js), [waterfall](../../spulse/static/widgets/waterfall.js), [socket-table](../../spulse/static/widgets/socket-table.js) ; bases [canvas-base.js](../../spulse/static/widgets/canvas-base.js) et [spectrum-base.js](../../spulse/static/widgets/spectrum-base.js).
- SDK : [sdk/dsp.js](../../spulse/static/sdk/dsp.js) (FFT radix 2, fenêtres, spectre de puissance, moyenne), [sdk/plot.js](../../spulse/static/sdk/plot.js) (graduations, axes, SI, palette viridis, canvas haute densité).
- Exemple : [examples/signals.py](../../examples/signals.py) (deux sources synthétiques, une sinusoïde double dans du bruit et un QPSK bruité, deux taps) et layout [signal.json](../../examples/layouts/signal.json).
- Page : pastille rouge « WebSocket unavailable » quand la page est en repli HTTP.
- Tests : [tests/js/dsp_test.mjs](../../tests/js/dsp_test.mjs) via `test_dsp_against_numpy` (FFT de 2 à 1024 points, quatre fenêtres, quatre spectres contre numpy ; graduations, SI, palette), [tests/test_signal_widgets.py](../../tests/test_signal_widgets.py) (Chrome, du signal aux pixels).
- Guide : [widgets.md](../guide/widgets.md#widgets-de-signal).

**Vérifié**
- La FFT, les fenêtres et le spectre de puissance de `dsp.js` concordent avec numpy (écart sur les dB inférieur à 1e-4).
- Dans Chrome (capture examinée) : tous les widgets s'affichent sur les signaux synthétiques. Le périodogramme montre la raie à 125 kHz à 0 dB et la seconde à −300 kHz à environ −10,5 dB (amplitude 0,3 : 20·log10 0,3 = −10,46 dB) ; le waterfall remplit ses 120 lignes ; la constellation montre les quatre amas QPSK autour des points idéaux (tournés de 0,15 rad comme le signal) ; le tableau liste les 20 premiers échantillons.
- Le test de bout en bout relit les données dans la page : raie principale à 125 kHz ± 1 bin et 0 dB, seconde raie entre −12,5 et −8,5 dB, rayon QPSK moyen entre 0,9 et 1,15 avec les quatre quadrants, au moins 8 trames par seconde reçues (15 mesurées à la main).

**Un incident utile** : mon premier essai montrait 1 trame par seconde. La cause n'était pas le tap mais un conflit de port : le port WebSocket (`port + 1`) était pris par un autre processus, la page était restée en repli HTTP sans que cela se voie. D'où la pastille rouge, et les messages de démarrage du Monitor qui sont maintenant vidés immédiatement. J'avais d'abord attribué le défaut au tampon de 4 trames et l'avais porté à 32 ; ce n'était pas la cause (un test de salves montre que 4 trames perdaient peu), l'augmentation est gardée par précaution.

**Non vérifié**
- Les widgets avec de vraies données de radio (aucun matériel) et avec le thème sombre (pas de capture).
- Des trames de plusieurs dizaines de milliers d'échantillons ; la fluidité du waterfall avec `history` 1000 et `nfft` 8192.
- Le périodogramme sur un `vector` réel (le calcul est testé contre numpy, mais pas affiché dans le navigateur).
- Les fonctions de zoom, de curseurs de mesure et de maintien de pic de Visio : non écrites.
- Le calcul de la FFT se fait sur le thread de l'interface ; non mesuré pour des FFT très longues.

## Ajout demandé : régler les widgets depuis l'interface

Demande de l'utilisateur après l'étape 3. Choix (15 novembre 2026) : réglages **en direct et sans mémoire**, portant sur **les propriétés, le titre et la source**. C'est l'inspecteur que le plan prévoyait en phase 5, livré ici sans enregistrement ; l'éditeur (placement, palette, sauvegarde du layout) reste en phase 5.

**Livrables**
- [sdk/inspector-logic.js](../../spulse/static/sdk/inspector-logic.js) (champs générés depuis le schéma, lecture et contrôle des valeurs, modification de l'entrée de layout ; sans DOM) et [sdk/inspector.js](../../spulse/static/sdk/inspector.js) (le panneau).
- Une icône d'engrenage sur chaque widget ([widget.js](../../spulse/static/sdk/widget.js)) ; le moteur ([engine.js](../../spulse/static/sdk/engine.js)) reconstruit le widget à chaque changement et surligne le widget en cours de réglage.
- Tests : [tests/js/inspector_test.mjs](../../tests/js/inspector_test.mjs) (26 contrôles : champs, valeurs, modification des entrées, choix de sources) ; `test_widget_settings_from_the_interface` dans Chrome.
- Guide : [widgets.md](../guide/widgets.md#régler-un-widget-depuis-linterface), [layout.md](../guide/layout.md).

**Vérifié** (capture examinée et test dans Chrome) : le panneau du périodogramme liste titre, source et les propriétés générées du manifeste ; `nfft` à 256 recalcule bien le spectre sur 256 points ; la plage ymin change et revient à la valeur par défaut quand on vide le champ ; le titre change ; la source se rebranche en direct (seules les sources compatibles sont proposées) ; « Reset » rétablit le layout ; une valeur refusée (`rows` à 0, JSON invalide) affiche son message sans toucher au widget ; une propriété tableau (`ideal`) se règle en JSON ; Échap ferme.

**Non vérifié**
- La saisie au clavier et à la souris réelles (les événements `input` et `change` sont simulés) ; le tactile ; la lecture d'écran.
- Les widgets de contrôle (curseur, interrupteur...) et `graph` / `top` : le panneau est le même, mais seul le périodogramme, le tableau et la constellation ont été manipulés.
- Un panneau ouvert pendant qu'un serveur redémarre.

**Limites connues** : le panneau recouvre la partie droite de la page ; le widget repart de zéro à chaque changement (historique perdu) ; pas de réglage de la position et de la taille (phase 5).

## Essai : les taps comme « sondes » dans le graphe

Idée de l'utilisateur, à titre d'essai, pour remplacer l'étape 4 prévue (« activer un tap depuis le graphe ») : les taps sont représentés dans le graphe par des sondes. L'essai est livré pour être jugé ; le prochain choix est le vôtre (voir les questions ci-dessous).

**Livrables**
- Serveur : le tap retient la tâche et la socket qu'il observe ; `monitor.add_tap` publie dans le graphe (`probes` : tâche et socket observées, tâche du tap) et republie la source `graph`.
- [spulse.js](../../spulse/static/spulse.js) : le graphe cache la tâche du tap et dessine une sonde sur la tâche observée ; option `onProbe` (clic) et `isObserving` (état) ; uniquement si l'appelant les fournit, donc `/graph` et `/top` sont inchangés. Les ajouts sont balisés (`probes: begin` / `end`) pour que la régression ADSB les ignore.
- [widgets/probe-panel.js](../../spulse/static/widgets/probe-panel.js) : le panneau ancré à droite du graphe (choix de la vue, fermeture) et son ancrage ; [sdk/build.js](../../spulse/static/sdk/build.js) : `buildWidget` sorti du moteur pour que le widget graphe puisse ouvrir d'autres widgets.
- Exemple : [probes.json](../../examples/layouts/probes.json) ; les tâches de `signals.py` ont des noms distincts (le graphe regroupe les branches identiques en une boîte « ×2 », ce qui masquait une des deux sondes).
- Test : `test_taps_are_probes_on_the_graph` (Chrome).
- Guide : [taps.md](../guide/taps.md#les-taps-dans-le-graphe--des-sondes).

**Vérifié** (capture examinée et test dans Chrome) : deux sondes sur le graphe, pas de boîte pour les taps (4 boîtes : 2 sources et 2 puits) ; avant tout clic, aucun tap ne copie ; un clic ouvre le panneau sur le signal temporel du bon tap, la sonde s'allume et seul ce tap copie ; le menu propose les cinq vues et la vue spectre se remplit ; un second clic ferme le panneau et éteint la sonde ; Entrée au clavier ouvre le panneau de l'autre sonde ; page fermée, les deux taps s'arrêtent. Régression ADSB : 11 sur 11.

**Non vérifié**
- Le ressenti de l'interface : largeur de la colonne de panneaux (42 % du widget, entre 300 et 560 px), lisibilité des sondes sur un grand graphe ; pas de poignée pour redimensionner la colonne.
- Le tactile (pas de survol pour l'infobulle) et le lecteur d'écran.
- Plusieurs sondes sur la même tâche (testé à deux sur deux tâches différentes, pas sur la même) ; une sonde sur une tâche d'un groupe « ×N » en mode compact (elle est posée sur le groupe) ; le mode vertical.
- Les widgets d'un panneau n'ont pas d'engrenage ; leurs réglages (fs, nfft...) ne sont donc pas modifiables dans le panneau.

**Retour de l'utilisateur et suite** : la sonde est posée au point de sortie de la socket observée (et non plus sur le bord haut), accrochée au lien par un fil ; vérifié en horizontal et en vertical, avec une ou deux sondes sur la même socket (capture examinée, test `test_two_probes_on_one_socket_do_not_overlap`). Décision suivante de l'utilisateur : **des panneaux** plutôt que des fenêtres flottantes. Les panneaux sont ancrés dans une colonne à droite du graphe, empilés, sans rien recouvrir (capture examinée, test sur la position, l'empilement et la disparition de la colonne). Reste ouvert : faut-il pouvoir « épingler » un panneau comme un vrai widget de la page (le sortir du graphe) ?

## Correctif : le bouton Stop semblait ne rien faire

Signalé par l'utilisateur. Deux causes, reproduites avec de **vrais clics souris** (protocole DevTools) alors que mes tests précédents simulaient les clics par script :
1. Le premier clic ne fait que demander une confirmation, mais la pastille rouge était masquée par le style de survol : sous la souris (donc juste après le clic) elle s'affichait en gris pâle, presque invisible. Elle reste maintenant rouge avec le texte « ✓ Confirm ».
2. Après l'arrêt effectif, les pastilles du graphe et du top disaient toujours « running » : StreamPU ne sait pas que la boucle ne l'appelle plus. Le Monitor publie maintenant `state` (`running`, `paused`, `stopped`) quand le contrôle de séquence est déclaré, et les pastilles l'affichent (« paused », « stopped »).

Outil : [browser_check.py](../../scripts/browser_check.py) accepte `--actions` (clics réels, attentes, évaluations, captures). Test : `test_stop_shows_its_confirmation_and_the_stopped_state_with_real_clicks`. La régression ADSB (11 sur 11) ignore le bloc balisé `run-state` de `spulse.js`.

**Leçon** : les tests d'interface doivent aussi passer par de vrais événements souris, pas seulement `dispatchEvent`.

## Ajouts demandés : période de rafraîchissement, zoom et déplacement, mode debug

**Période de rafraîchissement (curseur)** — demandé par l'utilisateur.
- Propriété `refresh` (ms) sur `iq-time`, `constellation`, `periodogram`, `waterfall` et `socket-table`. Le widget n'affiche qu'une trame par période (la plus récente) ; la connexion demande en plus au serveur de ne pas envoyer plus souvent : opération `rate` du protocole (limite **par client et par source**, la dernière valeur attend son tour, jamais une valeur périmée) ; avec plusieurs widgets sur la même source, le serveur suit le plus rapide.
- Panneau d'engrenage : tout nombre borné reçoit un curseur à côté de son champ ; `refresh` a un curseur **logarithmique** de 20 ms à 5 s, 0 à l'extrême gauche (`x-scale` et `x-logMin` dans le schéma du manifeste).
- Tests : `rate` (2 tests du serveur : environ 5 valeurs reçues sur 100 publiées avec une période de 0,2 s, et la dernière est la plus récente), correspondance curseur et valeur (8 contrôles JS), navigateur : un périodogramme à 1000 ms se dessine environ une fois par seconde et le serveur est sollicité à 1 trame par seconde ; un widget lent ne ralentit pas un rapide sur la même source ; le curseur et le champ restent synchronisés et déplacent la période demandée au serveur.

**La période n'influence pas le débit** — demandé par l'utilisateur ; interprété comme le débit de la séquence. Mesuré ([scripts/measure_refresh.py](../../scripts/measure_refresh.py)) : sans observateur 8 263 trames/s ; observé sans limite 8 061 (−2,4 %) ; observé avec une période de 5 s 8 087 (−2,1 %) : **0,3 % d'écart entre rapide et lent, dans le bruit** ; le coût d'environ 2 % est celui d'observer. À noter : des creux de 15 à 18 % sur un tour sur cinq environ, seulement pendant une observation (voir [taps.md](../guide/taps.md#coût-pour-la-séquence)). Cause non établie.

**Zoom et déplacement dans les plots** — demandé par l'utilisateur. Molette (zoom horizontal autour du pointeur), Maj + molette (vertical), Ctrl + molette (les deux), glisser, double-clic ou `0` (vue automatique), flèches et `+` `-`, pincement. Arithmétique dans [sdk/view.js](../../spulse/static/sdk/view.js) (testée : 17 contrôles JS, dont « la valeur sous le pointeur ne bouge pas » et « zoomer puis dézoomer rend la plage d'origine »), gestes dans [canvas-base.js](../../spulse/static/widgets/canvas-base.js). Avec de vrais événements souris (DevTools) : zoom du spectre de −500…500 kHz à environ −180…369 kHz, déplacement, retour à l'automatique ; les quatre plots (le waterfall zoome aussi ses lignes) ; une molette hors du cadre ne fait rien ; deux touches `+` de suite font bien 0,8 × 0,8. **Défaut trouvé et corrigé en route** : des événements rapprochés calculaient leur zoom sur la plage affichée à la dernière image, donc une partie du zoom était perdue ; le plot est maintenant redessiné tout de suite après chaque geste.

**Mode debug avec pas à pas** — demandé par l'utilisateur sous forme de proposition ([docs/propositions/mode-debug-pas-a-pas.md](../propositions/mode-debug-pas-a-pas.md)), puis **taille B choisie et livrée** : voir la section suivante et [debug.md](../guide/debug.md).

**Non vérifié**
- Zoom : le tactile (pincement) n'a pas été essayé sur un vrai écran tactile ; un plot avec des trames de plusieurs dizaines de milliers d'échantillons ; la vue dans un panneau de sonde (mêmes widgets, non manipulés).
- Période : une période lente sur `socket-table`, et le comportement de la période quand la page est en repli HTTP (le rafraîchissement du widget s'applique, mais le serveur n'est pas sollicité).

## Mode debug (taille B) : pas à pas, position dans le graphe, sockets de la tâche courante

Choix de l'utilisateur (15 novembre 2026) : taille B, la boucle reste à l'utilisateur avec `run.exec(seq, n)`.

**Livrables**
- [spulse/debug.py](../../spulse/debug.py) : `Stepper` (position, pas d'une tâche, reste de la trame, N trames, ordre des tâches appris à la première trame, copie de la socket inspectée) ; [runcontrol.py](../../spulse/runcontrol.py) : `RunControl.exec`, `request_step`, `set_selection`, détection d'une boucle qui n'appelle pas `exec`.
- Monitor : `add_run_control(debug=True)` déclare `state:debug`, `debug:socket`, `debug:socket_iq` et les contrôles `debug_step`, `debug_count`, `debug_task`, `debug_socket`. Nouveau **type de source `state`** (valeur structurée courante) : décision à noter, ajoutée à la liste de CLAUDE.md et au plan.
- Widgets : `sequence-control` (boutons de pas, N, position) ; nouveau `debug-inspector` ; le `graph` marque la tâche exécutée et la suivante (blocs `debug` de [spulse.js](../../spulse/static/spulse.js), ignorés par la régression ADSB).
- Exemple : la boucle de [signals.py](../../examples/signals.py) passe par `run.exec` ; layout [debug.json](../../examples/layouts/debug.json).
- Tests : [test_debug.py](../../tests/test_debug.py) (11, séquence factice : ordre, frontière de trame, reste de la trame, N trames, copie sur le thread de la boucle, refus hors pause, boucle sans `exec`) ; [test_debug_sequence.py](../../tests/test_debug_sequence.py) (vraie séquence et API HTTP : les six tâches dans l'ordre, passage de trame en un pas, 25 trames exactement, la sinusoïde retrouvée à 0,125 par FFT dans la socket copiée) ; [test_debug_ui.py](../../tests/test_debug_ui.py) (Chrome, vrais clics).
- Guide : [debug.md](../guide/debug.md).
- **Essai sur la chaîne ADSB** : [adsb_dashboard_demo.py](../../examples/adsb_dashboard_demo.py) passe par `run.gate()` et `run.exec` ; layout [adsb_debug.json](../../examples/layouts/adsb_debug.json) ; test `test_adsb_chain_steps_task_by_task_in_order` (44 pas : la tâche annoncée « next » est chaque fois celle qui s'exécute, ordre 0 à 43, deux trames entières vérifiées à la main : 91 prédictions sur 91). Capture examinée : position, marques « ran » et « next » sur les groupes ×4 du graphe, spectre du filtre d'entrée dans l'inspecteur.

**Défaut trouvé en route** : la commande de pas lisait « trames par exécution » à travers les contrôles, dont le verrou est déjà pris pendant `on_change` : blocage, et par le WebSocket la demande se perdait sans bruit (les boutons ne faisaient rien). La valeur est maintenant gardée à part.

**Vérifié** (captures examinées et clics réels) : en pause les boutons de pas s'activent et se grisent en marche ; trois pas successifs avancent la position ; le graphe marque « ran » (contour plein) et « next » (pointillés) ; les pastilles disent « paused » ; l'inspecteur montre l'entrée d'un puits en tableau, la sortie du générateur de sinusoïde en spectre (raies à 0,125 et −0,3) et en constellation I/Q ; reprendre efface les marques.

**Non vérifié**
- L'ordre des tâches sur des séquences avec sous-séquences ou `Switcher` : vérifié sur la chaîne ADSB (44 tâches, aucune sous-séquence conditionnelle) et sur deux branches simples ; un `Switcher` change le nombre de tâches exécutées par trame et n'a pas été essayé.
- Les sockets non numériques ou à plusieurs trames par socket (`n_frames > 1`), l'effet sur une radio USRP, les très grandes sockets (copie limitée à 65 536 valeurs).
- Le pas à pas sur **la vraie radio** : `app/adsb_radio.py` utilise `SequenceRunner` (dépôt ADSB), qui ne passe pas par `run.exec` ; seule la démonstration sans radio est essayée.
- Les points d'arrêt : non écrits.

## Comment vérifier l'avancée (état à la fin de l'étape 3)

1. **Tests** : `.venv/bin/python -m pytest` : tout passe (environ 2 minutes).
2. **Sondes** : `.venv/bin/python examples/signals.py --layout examples/layouts/probes.json`, page `/dashboard` : deux ronds sur les boîtes « Tone source » et « QPSK source ». Survoler : infobulle. Cliquer : un panneau s'ouvre à droite du graphe avec le signal temporel, le rond s'allume ; changer de vue dans son menu ; cliquer l'autre sonde empile un second panneau ; × pour fermer. `curl localhost:8050/api/taps` montre `enabled` vrai seulement pendant l'observation.
3. **Mode debug** : `.venv/bin/python examples/signals.py --layout examples/layouts/debug.json`, page `/dashboard` : cliquer ⏸, puis ⏭ plusieurs fois (le graphe marque « ran » et « next », la barre donne la position), ⏩ (reste de la trame), `×N` (N trames puis pause) ; dans l'inspecteur choisir une tâche, une socket et un affichage ; ▶ reprend.
4. **Période et zoom** : sur `signals.py`, ouvrir l'engrenage d'un plot, déplacer le curseur « refresh » (le spectre se rafraîchit de moins en moins vite, le débit de la séquence ne change pas) ; molette sur un plot pour zoomer, glisser pour déplacer, double-clic pour revenir à la vue automatique ; Maj + molette pour l'axe vertical.
5. **Régler un widget** : survoler un widget, cliquer sur l'engrenage en haut à droite, changer `nfft` du périodogramme (liste), `ymin` (champ), le titre, la source (liste) ; le widget suit à chaque changement ; « Reset this widget » revient au layout ; recharger la page efface les réglages.
6. **Voir** : `.venv/bin/python examples/signals.py --layout examples/layouts/signal.json`, puis `http://127.0.0.1:8050/dashboard` (si le port est pris : `--port 8070`). Vous devez voir : en haut à gauche la barre de contrôle, au-dessous le signal I/Q ; à droite le spectre avec une raie à 125 kHz (0 dB) et une plus faible à −300 kHz (−10 dB) ; en bas le waterfall avec deux traits verticaux, la constellation à quatre amas et le tableau de valeurs.
7. **Essayer** : le bouton ⏸ fige les données (la séquence est en pause) ; ↺ remet les compteurs à zéro. Dans un layout, changer `nfft` (64 à 8192), `window` (`rect`, `hann`, `hamming`, `blackman`) ou `avg` du périodogramme, relancer, et constater l'effet sur la résolution et le bruit.
8. **Repli** : relancer avec `--no-ws` : une pastille rouge apparaît en bas à droite et les widgets se mettent à jour une fois par seconde.
9. **Régression ADSB** : `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py` : 11 OK.
