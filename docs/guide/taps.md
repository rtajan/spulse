# Taps : observer une socket

Un tap copie une socket de la séquence pour que des widgets l'affichent. Il apparaît comme une source `tap:<nom>` de type `vector` ou `complex_vector`. Implémentation : [spulse/tap.py](../../spulse/tap.py).

## Déclarer un tap

```python
import spulse

y = radio.receive()[4]                      # une socket de sortie
tap = spulse.tap(y, "iq_raw", every=10, max_elmts=4096, complex=True, fps=20)   # AVANT la construction de la séquence
seq = spu.Sequence(...)                     # puis la séquence
monitor = spulse.SequenceMonitor(seq)       # publie les taps de la séquence : rien d'autre à faire
```

| Paramètre | Défaut | Rôle |
| --- | --- | --- |
| `socket` | – | socket de sortie d'une tâche (un module à `n_frames == 1`) |
| `name` | – | lettres, chiffres, `_`, `.` et `-` ; la source s'appelle `tap:<name>` |
| `every` | 1 | une trame copiée sur `every` |
| `max_elmts` | 4096 | éléments gardés par trame (pour un complexe : deux par échantillon, I puis Q) |
| `complex` | `False` | la socket est lue comme des complexes entrelacés (I, Q, I, Q…) : source `complex_vector` |
| `fps` | 20 | trames envoyées aux pages par seconde, au plus |

`spulse.tap` est `spulse.Tap`. Le Monitor publie lui-même les taps posés sur les tâches de sa séquence ; `monitor.add_tap(tap)` reste possible (sans effet pour un tap déjà publié).

## Ce qu'il faut savoir

- **Déclaré avant la séquence.** StreamPU n'a pas de hook sur les tâches ; le tap est une petite tâche (`Tap <nom>`, tâche `observe`) insérée dans la séquence, qui n'accepte plus de tâche une fois construite. Il apparaît dans le graphe et dans le top, et ses durées sont mesurées comme les autres. Détails et mesures : [suivi de la phase 2](../suivi/phase-2.md).
- **Il ne copie que si quelqu'un regarde.** Tant qu'aucun client n'est abonné à `tap:<nom>`, le tap ne fait que compter les trames (environ 0,2 µs par trame). Il copie dès qu'une page s'abonne, et s'arrête quand la dernière se déconnecte. Pour une page qui interroge en HTTP (sans WebSocket), un tap reste actif 5 s après la dernière requête.
- **Il s'exécute sur le thread de la séquence**, juste après la tâche qui produit la socket : les données lues sont cohérentes, et aucun autre thread ne lit jamais le buffer d'une socket. Le tampon vers le thread d'envoi est un anneau de 4 trames sans verrou ; une trame déchirée est écartée, jamais envoyée.
- **Coût** : environ 2 µs par trame copiée pour 8 Kio, plus 0,2 µs par trame vue. Le codelet Python prend le GIL à chaque trame : un autre thread Python qui calcule en continu ralentit la séquence. Mesurez dans vos conditions : le top montre la durée moyenne de la tâche `observe`.
- **Données** : toujours envoyées en `float32` ; les entiers sont convertis (exact jusqu'à 2²⁴).
- **Limites** : `n_frames == 1` ; pas de tap sur une séquence en pipeline multi-threads (phase 4).

## Les taps dans le graphe : des sondes

*Essai en cours, à évaluer.* Dans le widget `graph`, un tap n'est pas dessiné comme une boîte : c'est une **sonde**, un petit rond accroché par un fil court au **point de sortie de la socket qu'il observe**, sur le lien qui part de la tâche (à droite en disposition horizontale, en dessous en disposition verticale). Si aucun lien visible ne part de cette socket, la sonde est au milieu du côté de sortie ; plusieurs sondes sur la même socket sont étalées le long du côté.

- **Observer** : cliquer sur la sonde (ou Entrée quand elle a le focus) ouvre un **panneau fixe à droite du graphe** (la colonne apparaît avec le premier panneau et disparaît avec le dernier ; le graphe se recale sur la place restante). Le panneau montre le signal avec un widget de signal ; son menu change de vue : temps (par défaut), constellation, spectre, waterfall, tableau (un `vector` réel n'a pas la constellation). Plusieurs sondes ouvertes ouvrent **un onglet chacune** dans la colonne : la dernière ouverte est affichée, on passe de l'une à l'autre en cliquant l'onglet ou avec ← → (Début, Fin) quand un onglet a le focus ; la croix d'un onglet le ferme. **Un seul panneau est affiché à la fois et seul son tap copie** : une sonde dont l'onglet n'est pas affiché reste ouverte (son point reste allumé dans le graphe) mais ne copie plus tant qu'on n'y revient pas. La propriété `panels` du graphe (engrenage) vaut `tabs` par défaut ; `stack` empile tous les panneaux dans la colonne, qui défile si besoin. × ou Échap (dans le panneau) ou un second clic sur la sonde le ferme.
- **Réglages du panneau** : l'engrenage du widget d'un panneau (en haut à droite de la vue) ouvre le même panneau de réglages que sur la page : `nfft`, `fs`, `window`, `avg` (constante de temps, en ms, de la moyenne glissante du périodogramme ; 0 = pas de lissage ; indépendante de `refresh`), bornes en dB, `refresh`, titre, source. Les changements s'appliquent tout de suite ; « Reset this widget » revient aux valeurs par défaut. Changer de vue garde les réglages que la nouvelle vue connaît.
- **Largeur de la colonne** : glisser la poignée entre le graphe et la colonne, ou la prendre au clavier (Tab) et utiliser ← → (Maj : pas plus grand) ; un double-clic revient à la largeur par défaut. La largeur est gardée par le navigateur.
- **La sonde s'allume** (rond plein, anneau qui pulse) tant qu'un panneau l'observe. Observer, c'est s'abonner : le tap ne copie que pendant ce temps (voir plus haut), et s'arrête à la fermeture.
- **Infobulle** au survol : nom, type, socket observée, « une trame sur N », au plus `fps` par seconde, et le coût mesuré du tap par trame (ou « idle : nobody observes it »).
- La tâche du tap (« Tap <nom> », `observe`) n'est plus une boîte du graphe, mais elle reste dans le **top** : c'est là que se lit son coût.
- Seul le widget `graph` dessine des sondes : les pages `/graph` et `/top` d'origine gardent leurs boîtes.
- Exemple : `.venv/bin/python examples/signals.py --layout examples/layouts/probes.json`.

Côté Python, rien à faire : le Monitor renseigne le graphe (`probes` dans `/api/graph` : tâche et socket observées, tâche du tap).

## Des sondes partout : `probes="all"`

```python
pulse = spulse.SPUlse(probes="all")   # avant la construction de la séquence : SPUlse la construit
pulse.run(n=100)
```
SPUlse pose une **sonde inactive sur chaque socket de sortie** atteignable depuis les tâches de départ : on n'a plus à prévoir ce qu'on observera, chaque socket du graphe s'ouvre d'un clic. Les sondes automatiques sont plus discrètes dans le graphe (plus petites, pâles) jusqu'à ce qu'on les survole ou les observe.

- **Coût** : une sonde inactive ne fait que compter les trames (un codelet Python par trame, avec le GIL). Le graphe affiche en permanence le total, « N probes · +x / frame » : la somme des durées moyennes des tâches de sonde, ce que les sondes coûtent à la séquence. Mesure à refaire sur votre chaîne : `scripts/measure_probes.py` (voir plus bas).
- **Pas de sonde** sur : les sockets déjà observées par un tap déclaré (le tap suffit, avec sa lecture I/Q éventuelle), les modules à `n_frames != 1`, les `Switcher` (flot de contrôle), les taps eux-mêmes, et les tâches reliées seulement par un lien de contrôle (`Task.bind`), que le parcours des données ne voit pas.
- **Noms** : `<module>.<tâche>.<socket>` (caractères hors `[A-Za-z0-9_.-]` remplacés par `_`), donc sources `tap:<module>.<tâche>.<socket>`.
- **Lecture** : une sonde automatique est un `vector` (valeurs réelles). Pour lire une socket en I/Q (constellation), déclarer un tap avec `complex=True`, ou passer par l'inspecteur du mode debug, qui sait lire des paires I/Q.
- `probes="all"` demande que SPUlse construise la séquence (pas de `SPUlse(sequence)`). Fonction sous-jacente : `spulse.probe_all(firsts)`.

## Épingler une sonde dans la page

Le bouton **Pin** d'un panneau de sonde ajoute à la page un widget qui montre cette sonde avec la vue choisie (temps, spectre, waterfall…) et les réglages du panneau (`nfft`, `fs`, `avg`…), en bas de la page. **Save layout** (engrenage d'un widget) le garde ; la ligne d'état signale les changements non enregistrés par un point (« layout page.json • »).

## Coût pour la séquence

Mesuré avec [scripts/measure_refresh.py](../../scripts/measure_refresh.py) : `examples/signals.py --fast` (deux sources Python, deux taps, la boucle tourne à pleine vitesse), débit lu sur le compteur d'appels d'une tâche, cinq tours en alternance.

| Situation | Trames par seconde de la séquence |
| --- | --- |
| personne n'observe | 8 263 (à environ 2 % près) |
| un client observe les deux taps, sans limite de période | 8 061 (−2,4 %) ; un tour à 6 715 |
| un client observe les deux, avec une période de 5 s | 8 087 (−2,1 %) |

- **La période de rafraîchissement n'a pas d'effet mesurable sur le débit** : 8 061 contre 8 087, soit 0,3 % d'écart, dans le bruit. Le coût d'environ 2 % est celui d'*observer* (les taps copient) ; il est le même quelle que soit la période.
- **Creux occasionnels** : un tour sur cinq environ, le débit baisse de 15 à 18 % pendant une observation, en rapide comme en lent ; aucun creux en l'absence d'observateur (8 tours). Cause non établie (le GIL pris par les threads d'envoi est la piste). C'est à regarder à l'étape de mesure du surcoût.
- Mesure faite sur une machine, un jour ; à refaire sur la vôtre.

## Voir ce qui se passe

- `GET /api/taps` : pour chaque tap, `enabled`, `calls` (trames vues), `captured` (copiées), `published` (envoyées aux pages).
- Le widget `source-view` lié à `tap:<nom>` affiche la taille, les extrêmes et les premières valeurs de la dernière trame. Les widgets de signal (IQ, constellation, périodogramme, waterfall, tableau) arrivent à l'étape suivante.
- Exemple : `.venv/bin/python examples/monitor_streampu.py --layout examples/layouts/taps.json`, puis `http://127.0.0.1:8050/dashboard`.
