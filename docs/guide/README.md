# Guide SPUlse

Documentation utilisateur, alimentée à chaque étape du projet. Pour l'architecture et la feuille de route, voir le [plan](../plan-spulse.md) ; pour l'avancement, [docs/suivi/](../suivi/phase-0.md).

| Page | Contenu |
| --- | --- |
| [Démarrage](demarrage.md) | installer, lancer le Monitor sur une séquence |
| [Sources typées](sources.md) | le modèle de données : graph, task_stats, control, scalar |
| [Protocole WebSocket](protocole.md) | messages et trames |
| [API HTTP](api-http.md) | endpoints du serveur |
| [Intégrer les vues](integration.md) | `SPUlse.mountGraph` / `mountTop` dans une autre page |

État : phase 0, étape 2. Le Monitor publie ses données comme des sources typées, servies en WebSocket ; l'API HTTP d'origine reste disponible.
