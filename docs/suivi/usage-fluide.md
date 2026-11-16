# Suivi — Usage fluide (points 1 à 6)

Proposition : [docs/propositions/usage-fluide.md](../propositions/usage-fluide.md). Livré le 15 novembre 2026, hors phases : rien ne change dans le format de layout, les widgets ou le protocole.

## Livrables

| Point | Livré | Fichiers |
| --- | --- | --- |
| 1 · README | démarrage en 15 lignes, liens vers le guide | [README.md](../../README.md) |
| 1 · `/` sert le dashboard | l'ancienne page d'accueil passe à `/embed` ; `/dashboard` marche toujours | `spulse/monitor.py`, `spulse/static/index.html` |
| 1 · Layout automatique | sans layout, la page montre toutes les sources déclarées | `spulse.layout.auto_layout` |
| 2 · Stats activées | `SequenceMonitor(..., stats=True)` : `stats = True` et `reset()` sur les tâches qui ne mesuraient pas | `spulse/monitor.py` |
| 2 · Tap en un appel | les taps de la séquence sont publiés sans `add_tap` (qui reste, sans effet en double) | `spulse/tap.py`, `spulse/monitor.py` |
| 2 · Layout par son nom | `layout="signal"` trouve `layouts/signal.json` à côté du script ; `<script>.layout.json` est pris par défaut | `spulse.layout.resolve_layout` |
| 3 · Enregistrer | bouton « Save layout » de l'engrenage : écrit toute la page, garde `<fichier>.bak` ; « Copy JSON » copie le widget | `spulse/static/sdk/engine.js`, `inspector.js`, `POST /api/layout` |
| 3 · Rechargement à chaud | le serveur relit le fichier quand il change ; la page reconstruit ses widgets et le signale ; un fichier invalide est refusé et la page garde l'ancien | `check_layout_file`, `GET /api/layout/info` |

Les exemples sont allégés en conséquence : plus de boucle `stats = True`, plus d'`add_tap`, plus de chemin de layout reconstruit (`adsb_dashboard_demo.py` donne `"adsb_dashboard"`).

## Ordre de recherche d'un layout

`layout=` accepte un dict, un chemin ou un nom (`.json` facultatif). Un nom relatif est cherché :
1. à côté du script lancé, puis dans son dossier `layouts/` ;
2. dans le dossier courant, puis dans son `layouts/` ;
3. parmi les layouts du paquet (`spulse/layouts/`, dont `default`).

Introuvable : la page utilise le layout automatique, et « Save layout » crée le fichier (à côté du script). Sans `layout=` : `<script>.layout.json` s'il existe, sinon le layout automatique, enregistrable dans ce fichier.

## Choix faits

- **Enregistrer écrit toute la page**, pas seulement le widget ouvert : tous les réglages essayés sont gardés d'un coup. Le fichier précédent est copié en `.bak`.
- **Format du fichier écrit** : un widget par ligne, comme les layouts d'exemple, pour qu'il reste lisible à la main et en diff.
- **Identifiants générés** (`w0`, `w1`… pour un widget sans `id`) : non écrits dans le fichier.
- **Enregistrer est réservé à une page ouverte sur la même machine** (127.0.0.1 / ::1), comme le prévoit le plan pour les actions sensibles. Ailleurs, le bouton est grisé et dit pourquoi.
- **Rechargement à chaud par interrogation** de `/api/layout/info` toutes les 1,5 s, pas par une source WebSocket : une source `state` de plus aurait pu être prise par défaut par un widget qui n'en nomme pas (règle de la source omise).
- **Un layout donné en dict** ne s'enregistre pas (pas de fichier) : « Copy JSON » reste disponible.

## Vérifié

- Tests Python sans StreamPU (nouvelle séquence factice, `tests/fake_sequence.py`) : `tests/test_layout_usage.py`, 15 tests (résolution par nom, layout automatique valide contre le schéma, enregistrement et `.bak`, refus d'un layout invalide, aller-retour du format, stats activées, `/` et `/embed`, enregistrement depuis l'API, rechargement après une modification sur disque, fichier cassé, création au premier enregistrement). Toute la suite : 65 réussis, les tests qui demandent StreamPU, Chrome ou `jsc` sautés sur la machine de développement.
- Dans Chrome (page servie par la séquence factice) : layout automatique affiché (contrôle de séquence, KPI, jauge, curseur, interrupteur, graphe, top, inspecteur debug) ; titre changé dans l'engrenage puis « Save layout » : le fichier est créé, un widget par ligne ; fichier modifié sur disque : la page se reconstruit (« Layout reloaded ») ; fichier cassé : message en rouge, la page garde l'ancien layout.

**Pas vérifié** : les tests qui demandent StreamPU (`test_browser.py`, `test_signal_widgets.py`, `test_debug_ui.py`, `test_tap_sequence.py`...) n'ont pas tourné. Le sélecteur du bouton « Reset » a changé dans `test_signal_widgets.py` (`button.reset`), car l'engrenage a maintenant d'autres boutons. À relancer sur le Mac.

## Comment vérifier

```
.venv/bin/python -m pytest -q                         # toute la suite, avec StreamPU et Chrome
.venv/bin/python examples/monitor_streampu.py         # sans --layout
```
1. Ouvrir `http://127.0.0.1:8050/` : la page montre le contrôle de séquence, les curseurs « Pause », « Batch size », l'interrupteur « Compute », le bouton « Burst », la tuile « Frames », la jauge « Duty cycle », le graphe, le top, une vue par tap et l'inspecteur debug, sans aucun layout écrit.
2. Engrenage d'un widget → changer le titre → **Save layout** : `examples/monitor_streampu.layout.json` est créé (« Saved to … »).
3. Relancer le script : la page reprend ce fichier. Le modifier dans un éditeur (déplacer un widget, changer un titre) et enregistrer : la page se met à jour d'elle-même en moins de 2 s.
4. Y glisser une faute de JSON : message rouge en bas de la page, l'affichage ne change pas.
5. `.venv/bin/python examples/signals.py --layout signal` : le layout est trouvé par son nom dans `examples/layouts/`.

Pour repartir de zéro : supprimer `examples/monitor_streampu.layout.json` (et son `.bak`).


# Points 4 à 6

Livrés le 15 novembre 2026, à la suite des points 1 à 3.

## Livrables

| Point | Livré | Fichiers |
| --- | --- | --- |
| 4 · `SPUlse` | construit la séquence à partir des tâches du script (ou `firsts=`), rejoue les déclarations sur un `SequenceMonitor`, exécute la boucle dans un thread (`run`, `start`/`wait`/`stop`, `each` après chaque lot), Ctrl-C propre, page ouverte depuis un terminal local ; une erreur de la boucle arrête la séquence, laisse la page en ligne et est relevée par `run` | `spulse/pulse.py` |
| 4 · Exemples | `signals.py`, `monitor_toy.py`, `adsb_dashboard_demo.py` passent par `SPUlse` (plus de thread ni de `gate()` dans les scripts) ; `monitor_streampu.py` garde sa boucle, comme exemple de `SequenceMonitor` | `examples/` |
| 5 · Clavier | Espace (pause, reprise), → (tâche suivante), Maj+→ (fin de trame), N (N trames), ? (aide) ; ignorés pendant la saisie ; un bouton cliqué à la souris ne reprend pas Espace | `sdk/usage-logic.js`, `widgets/sequence-control.js` |
| 5 · Clic sur une tâche | en pause, un clic sur une tâche du graphe la montre dans l'inspecteur debug (`control:debug_task`) | `widgets/graph.js`, `static/spulse.js` |
| 5 · Ligne d'état | en bas de la page : liaison (live / polling), état de la séquence, fichier de layout et changements non enregistrés (•), « ? keyboard » ; remplace la pastille « WebSocket unavailable » | `sdk/engine.js` |
| 6 · `probes="all"` | une sonde inactive sur chaque socket de sortie atteignable (sauf `status`, `Switcher`, `n_frames != 1`) ; plus discrètes dans le graphe ; pas de vue dans le layout automatique ; une sonde observée copie au rythme des pages (`fps`), pas à chaque trame | `spulse/tap.py` (`probe_all`, `tasks_from`), `spulse/layout.py` |
| 6 · Coût affiché | pastille du graphe « N probes · k observed · +x / frame » (somme des durées moyennes des tâches de sonde) | `static/spulse.js` |
| 6 · Épingler | bouton « Pin » d'un panneau de sonde : ajoute un widget à la page avec la vue choisie, à garder par Save layout | `widgets/probe-panel.js`, `sdk/engine.js` |
| 6 · Mesure | `scripts/measure_probes.py` : chaîne sans puis avec sondes, en alternance, chaque mesure dans son processus | `scripts/` |

## Mesure du coût des sondes

`scripts/measure_probes.py --chain toy --frames 20000 --rounds 5`, StreamPU 1.3.0 compilé depuis `rtajan/pystreampu` (Linux x86, 2 cœurs, machine de développement ; pas la machine de l'utilisateur) :

| Chaîne | Sondes | Sans | Avec | Coût |
| --- | --- | --- | --- | --- |
| jouet (source, add, cast, mul, cast, sink : 6 tâches de ~1 µs) | 6 inactives | 4,97 µs/trame | 5,84 µs/trame | +0,87 µs (+17 %), **0,14 µs par sonde et par trame** |
| même chaîne, `--observe` (toutes copient à chaque trame : borne haute, avant le cadencement par `fps`) | 6 | 4,82 | 39,3 | 2,9 µs par sonde |

La chaîne jouet est le pire cas relatif (tâches très courtes). Sur l'ADSB (44 tâches, environ autant de sorties), il faut s'attendre à quelques µs par trame : **à mesurer sur le Mac** avec `PYTHONPATH=. <python ADSB> scripts/measure_probes.py --chain adsb`. D'ici là, `probes="all"` reste une option, pas un défaut.

## Choix faits

- **`SPUlse` est une nouvelle classe, `SequenceMonitor` reste** : celui-ci est la pièce de base (séquence et boucle à l'utilisateur, nécessaire pour `SequenceRunner` de l'ADSB) ; `SPUlse` l'enveloppe. Pas de renommage cassant.
- **La séquence est construite au `start`**, d'où la possibilité de déclarer taps et sondes dans n'importe quel ordre. Les tâches de départ viennent de `spu._context_manager._opened_contexts[0]._firsts` (le seul endroit du code qui touche cette API privée : `spulse.pulse.script_firsts`).
- **Le pas à pas est actif par défaut** quand la séquence a un seul thread.
- **Sondes automatiques en `vector`** : on ne sait pas si une socket est en I/Q entrelacé. Lecture I/Q : tap déclaré avec `complex=True`, ou inspecteur debug.
- **Cadencement des sondes automatiques par le temps** (au plus `fps` copies par seconde) : sans lui, une sonde observée copiait à chaque trame. Les taps déclarés gardent leur `every`.
- **Tests JS sans `jsc`** : `tests/test_js.py` les lance avec Node.js là où JavaScriptCore manque (Linux).

## Vérifié

Sur la machine de développement, avec **StreamPU 1.3.0 compilé** et Chrome :
- **Toute la suite : 100 réussis, 7 sautés** (ADSB, `jsc`), dont les tests navigateur existants (`test_browser.py`, `test_signal_widgets.py`, `test_debug_ui.py`). Deux tests adaptés : le libellé « Resume » garde son nom (le raccourci est dans l'infobulle) et le bouton fermer d'un panneau de sonde a la classe `close` (le panneau a maintenant « Pin »).
- Nouveaux : `tests/test_pulse.py` (7, sans StreamPU), `tests/test_probes.py` (4, vraie chaîne : parcours du graphe, sondes inactives qui comptent sans copier, `SPUlse(probes="all")` servi et observé en HTTP, pas à pas d'une séquence lancée par `SPUlse`), `tests/js/usage_test.mjs` (17).
- Dans Chrome, `examples/signals.py --probes` : ligne d'état, pastille des sondes, Espace / → / Maj+→ / ? / Échap, clic sur une tâche vers l'inspecteur, Pin (un widget de plus, point « • » dans la ligne d'état), Espace après un clic sur Pin ou sur une sonde met en pause (sans réépingler ni refermer le panneau) ; au clavier (Tab), Espace ouvre toujours une sonde. Navigateur relancé après ces corrections : `test_signal_widgets.py`, `test_debug_ui.py`, `test_browser.py`, 18 réussis.

**Instable** : `test_debug_sequence.py::test_stepping_a_real_sequence` a échoué 2 fois sur 3 dans la suite complète (l'ordre des tâches vues pas à pas), et passe toujours seul ou avec les tests debug et navigateur. Probablement une course dans le test sous charge ; non établi, à surveiller sur le Mac.

**Corrigé le 16 novembre** : sur le Mac (StreamPU 1.0.3), `probes="all"` faisait avorter Python au démarrage (`malloc: pointer being freed was not allocated`, dans `_ext` pendant `list_dealloc`, d'après les rapports de plantage de macOS). Cause : `Socket.get_bound_sockets()`, qui rend des sockets que Python libère une seconde fois. `tasks_from` parcourt désormais le graphe avec les seuls appels qu'utilise StreamPU lui-même (`task.inputs`, `task.forwards`, `Socket.get_bound_socket()`) parmi les tâches que StreamPU enregistre dans son contexte (`_mdl_stack`). Revérifié en 1.3.0 ; à revérifier sur le Mac.

**Pas vérifié** : StreamPU 1.0.3 de l'environnement ADSB après ce correctif ; la démonstration ADSB passée à `SPUlse` ; `scripts/measure_probes.py --chain adsb`.

## Comment vérifier (points 4 à 6)

```
.venv/bin/python -m pytest -q
.venv/bin/python examples/signals.py --probes
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python scripts/measure_probes.py --chain adsb
```
1. `signals.py --probes` ouvre la page tout seul. En bas : « ● live · sequence running · layout signals.layout.json (not saved yet) · ? keyboard ». Le graphe porte une pastille « 4 probes · +x / frame » et de petites sondes pâles sur chaque sortie.
2. **Espace** met en pause ; **→** avance d'une tâche (contour « next » et « ran » dans le graphe), **Maj+→** finit la trame, **?** affiche l'aide.
3. En pause, **cliquer sur une tâche** du graphe : l'inspecteur debug (en bas) passe sur cette tâche.
4. Reprendre (Espace), cliquer sur une sonde pâle : un panneau s'ouvre à droite du graphe ; **Pin** ajoute la vue en bas de la page, la ligne d'état montre « • » ; Save layout (engrenage) l'enregistre.
5. Ctrl-C quitte proprement. La mesure ADSB donne le coût des sondes sur une vraie chaîne : à reporter ici.


# Widget « Résumé de la séquence » (16 novembre)

Demande : les tuiles du haut du top (durée, trames, trames par seconde, temps par trame, charge, mémoire des sockets) deviennent un widget à part, dont on choisit les tuiles et les libellés.

- **Widget `sequence-summary`** ([widgets/sequence-summary.js](../../spulse/static/widgets/sequence-summary.js), calculs dans [sdk/summary.js](../../spulse/static/sdk/summary.js), sans DOM et testés) : mêmes chiffres que le top, plus un débit par `add_rate` et la FIFO radio quand elle existe. Propriétés `items` (tuiles et ordre, `rate:<nom>` pour un débit), `labels` (libellés), `columns`.
- **Le top** n'affiche plus ses tuiles dans un dashboard (propriété `summary`, faux par défaut) ; la page `/top` d'origine les garde.
- **L'engrenage** sait éditer une liste de choix : une case à cocher par tuile (type « checks » de l'inspecteur, pour un tableau dont les éléments ont `enum` ou `x-choices`). Les valeurs hors liste (`rate:crc_ok`) et l'ordre sont gardés.
- **Layout automatique** : le résumé occupe une ligne entre les cartes et le graphe. Le dashboard ADSB d'exemple l'a aussi (graphe et top descendus de deux lignes).

**Vérifié** : `tests/js/summary_test.mjs` (14 vérifications : chiffres, ordre, libellés, FIFO, premier échantillon, cases à cocher) ; dans Chrome sur `signals.py` (StreamPU 1.3.0) : tuiles affichées, top sans tuiles, deux tuiles décochées et `fps` renommé depuis l'engrenage ; toute la suite : 102 réussis.

**Comment vérifier** : `.venv/bin/python examples/signals.py` puis `http://127.0.0.1:8050/` ; la ligne de tuiles est au-dessus du graphe ; engrenage du widget → décocher `uptime`, écrire `{"fps": "Trames / s"}` dans `labels` → la tuile change ; Save layout pour garder.
