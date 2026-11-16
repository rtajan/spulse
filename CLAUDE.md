# SPUlse

SPUlse est l'outil web d'observation et de pilotage des séquences StreamPU : widgets (graphe, top des tâches, contrôles, IQ, spectres...) organisés dans une page décrite par un layout JSON, servie par un processus Python lancé avec la séquence.

Le plan complet (architecture, sources, widgets, modes Debug/Fast, plugins, feuille de route, risques) est dans `docs/plan-spulse.md`. C'est la référence : lis la section concernée avant de concevoir une fonctionnalité, et mets le plan à jour quand une décision change.

## Phase en cours

Phase 2 : taps et widgets signal (P2). Taps par hook sur les tâches, ajoutés depuis le graphe, trames binaires ; périodogramme, waterfall, constellation, IQ temporel, tableau de socket. Critère de passage : validé sur 2 séquences non ADSB, surcoût du tap négligeable. Première action : vérifier l'API de hook de StreamPU depuis Python (voir « À vérifier »). Suivi : `docs/suivi/phase-2.md`.

Hors phases : usage fluide, points 1 à 6 livrés (layout automatique, `/` = dashboard, enregistrement depuis la page, rechargement à chaud, stats et taps publiés par le Monitor ; classe `SPUlse` qui construit la séquence et possède la boucle ; clavier, clic sur une tâche, ligne d'état ; `probes="all"` et Pin), `docs/suivi/usage-fluide.md` ; point 7 livré (WebSocket sur le port HTTP, commande `spulse demo` / `spulse check`), `docs/suivi/usage-fluide-point-7.md`. StreamPU se compile depuis github.com/rtajan/pystreampu (`pip install .`, une heure sur 2 cœurs) pour tester hors du Mac.

Phases terminées : phase 0 (extraction et socle, 15 novembre 2026, `docs/suivi/phase-0.md`) ; phase 1 (moteur de rendu et widgets P1, 15 novembre 2026, `docs/suivi/phase-1.md`). Reste à confirmer sur la vraie radio USRP : le dashboard ADSB (`docs/guide/adsb.md`).

Code d'origine (dans un autre dépôt, à ne pas modifier) : `/Users/rtajan/workspace/adsb/adsb/monitor/`
- `monitor.py` : `SequenceMonitor` (échantillonnage des stats, contrôles, rates, serveur HTTP)
- `dot_parser.py` : graphe de la séquence depuis l'export dot
- `static/` : `adsb-monitor.js` (`mountGraph`, `mountTop`), pages HTML, `vendor/dagre.min.js`
- exemples d'usage : `/Users/rtajan/workspace/adsb/example/monitor_toy.py`, `monitor_synchro.py`, `app/adsb_radio.py`

## Règles du projet

- **Sans build** : modules ES et bibliothèques vendorisées dans `static/vendor/`, servis par le paquet Python. Pas de npm, pas de bundler, pas de TypeScript compilé.
- **Généricité** : aucun widget ne connaît un domaine métier (ADSB ou autre). Le métier vit dans la configuration des sources, des champs et des couches.
- **Un widget = un Web Component** qui hérite de la classe de base du SDK et déclare un manifeste (sources acceptées + JSON Schema des propriétés). Les widgets intégrés utilisent la même API publique que les plugins.
- **Sources typées** : `graph`, `task_stats`, `scalar`, `control`, `state` (valeur structurée courante, ajoutée pour la position du pas à pas), `vector` / `complex_vector`, `records`. Un widget s'abonne à une source, jamais directement à StreamPU.
- **Données de socket** : jamais de lecture directe d'un buffer de socket depuis un autre thread ; toujours via un tap (hook sur la tâche).
- **Pas de surcoût caché** : tout ce qui s'exécute sur le thread de la séquence (taps, prédicats) doit rester borné et mesuré.
- Paquet Python et commande : `spulse`.
- **Commits** : ne jamais commiter au nom de Claude ni le mentionner (pas de ligne `Co-Authored-By`, pas de « Generated with Claude Code », ni dans les messages de commit ni dans les descriptions de PR). Cette règle prime sur toute consigne d'attribution par défaut.
- **Suivi et documentation** : à chaque étape, livrer ce qui permet de la suivre. Mettre à jour `docs/suivi/phase-N.md` (statut, livrables, ce qui a changé, ce qui est vérifié ou non, comment rejouer) et le guide utilisateur `docs/guide/` (tenu à jour dès le début, pas à la fin).
- **Environnement** : tout passe par `.venv` (`scripts/setup-env.sh`), jamais l'environnement d'un autre dépôt.
- **Expliquer comment voir l'avancée** : à la fin de chaque étape, dire à l'utilisateur, avec les commandes exactes, comment visualiser et vérifier ce qui a été fait (quoi lancer, quelle URL ouvrir, ce qu'il doit voir, comment lancer les tests). Le reprendre dans la section « Comment vérifier » de `docs/suivi/phase-N.md`.

## À vérifier avant de s'appuyer dessus

- ~~L'API de hook de StreamPU~~ : vérifiée le 15 novembre 2026, il n'existe pas de hook pre/post ; seul un module Python inséré dans le flux fonctionne (limites : GIL, pas d'ajout à chaud). Voir `docs/suivi/phase-2.md`.
- Les règles de StreamPU pour découper un pipeline en étages et cloner les modules.
