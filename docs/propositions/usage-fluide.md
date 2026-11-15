# Proposition : un usage plus fluide

*Proposition du 15 novembre 2026. **Décision de l'utilisateur : réaliser les points 1 à 3** ; livrés, voir [suivi](../suivi/usage-fluide.md). Les points 4 à 7 restent à décider.*

## Le constat

On a lu les exemples et les guides comme quelqu'un qui découvre l'outil. Ce qui freine :

- **Le script porte beaucoup de plomberie.** `signals.py` fait une centaine de lignes, dont la moitié pour faire tourner l'outil : `spu._context_manager._opened_contexts[0]._firsts` (API privée), la boucle `stats = True` / `reset()`, `add_tap` après `spulse.tap`, le thread, `gate()` / `run.exec`, le `try/finally`, et un chemin de layout reconstruit avec `rsplit("/spulse/")`.
- **Il faut prévoir ce qu'on observera.** Faute de hook dans StreamPU, un tap se déclare avant la séquence.
- **`/` affichait l'ancienne page d'accueil** (« Sequence monitor », liens vers `graph` et `top`), sans lien vers `/dashboard`.
- **Les réglages de l'engrenage se perdaient au rechargement** : il fallait reporter chaque valeur à la main dans le JSON, puis relancer le script.
- **Le pas à pas dépend de la boucle de l'utilisateur** (`run.exec`) : il ne marche pas encore avec `SequenceRunner` de l'ADSB.
- **Deux ports** (HTTP et WebSocket) : à distance, deux ports à ouvrir ou deux tunnels SSH.
- **Le README était vide.**

## Les points

| # | Quoi | Effort | Statut |
| --- | --- | --- | --- |
| 1 | README ; `/` sert le dashboard ; layout généré à partir des sources déclarées | petit | livré |
| 2 | Tap en un seul appel ; statistiques activées par SPUlse ; layout donné par son nom | petit | livré |
| 3 | Enregistrer depuis l'engrenage ; rechargement à chaud du fichier de layout | petit à moyen | livré |
| 4 | `pulse.run()` gère la boucle (pause, pas à pas, Ctrl-C, ouverture du navigateur) ; SPUlse construit la séquence ; renommage en `SPUlse` | moyen | à décider |
| 5 | Raccourcis clavier du pas à pas ; clic sur une tâche du graphe vers l'inspecteur ; ligne d'état | petit | à décider |
| 6 | `probes="all"` : un tap inactif sur chaque socket de sortie (environ 0,2 µs par trame chacun, surcoût affiché) ; épingler un panneau de sonde dans le layout | moyen | à mesurer d'abord |
| 7 | Un seul port (WebSocket sur le port HTTP) ; commande `spulse demo` / `spulse check` | moyen | à décider |

### Ce que vise le point 4

```python
pulse = spulse.SPUlse(layout="signal")        # séquence construite à partir des tâches ouvertes
pulse.tap(tone, "tone", complex=True)         # dans n'importe quel ordre : la séquence est construite au run()
pulse.add_control("gain", 40, 0, 60, on_change=set_gain)
pulse.run(n=20, sleep=0.02)                   # boucle, pause et pas à pas, Ctrl-C ; affiche l'URL
```

Il tranche la question 1 de la [proposition debug](mode-debug-pas-a-pas.md) : SPUlse possède la boucle, le pas à pas marche toujours ; `gate()` / `run.exec` restent pour qui écrit sa boucle (l'ADSB et son `SequenceRunner`).

### Ce qu'il faut mesurer avant le point 6

Sur la chaîne ADSB (44 tâches), un tap par socket de sortie représente quelques dizaines de codelets Python par trame, chacun prenant le GIL. À mesurer avec `scripts/measure_refresh.py` avant d'en faire un défaut ; l'option resterait explicite.

## Ce qui a été fait (points 1 à 3)

Voir le [suivi](../suivi/usage-fluide.md) pour le détail, les tests et la vérification. En résumé, un script peut se réduire à :

```python
seq = spu.Sequence(...)
monitor = spulse.SequenceMonitor(seq)       # stats activées, taps publiés, layout automatique
monitor.add_control("gain", 40, 0, 60, on_change=set_gain)
monitor.start()                             # http://127.0.0.1:8050/
```

et la page se règle depuis l'engrenage puis s'enregistre dans `<script>.layout.json`, rechargé au lancement suivant.
