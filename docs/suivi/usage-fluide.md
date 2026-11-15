# Suivi — Usage fluide (points 1 à 3)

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
