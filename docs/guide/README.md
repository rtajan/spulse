# Guide SPUlse

Documentation utilisateur, alimentée à chaque étape du projet. Pour l'architecture et la feuille de route, voir le [plan](../plan-spulse.md) ; pour l'avancement, [docs/suivi/](../suivi/phase-0.md).

| Page | Contenu |
| --- | --- |
| [Démarrage](demarrage.md) | installer, lancer le Monitor sur une séquence |
| [Format de layout](layout.md) | décrire une page en JSON |
| [Widgets et manifeste](widgets.md) | ce que déclare un widget |
| [Sources typées](sources.md) | le modèle de données : graph, task_stats, control, scalar |
| [Protocole WebSocket](protocole.md) | messages et trames |
| [API HTTP](api-http.md) | endpoints du serveur |
| [Intégrer les vues](integration.md) | `SPUlse.mountGraph` / `mountTop` dans une autre page |

État : phase 1, étape 1. Le format de layout et le manifeste de widget sont définis et validés ; le moteur de rendu qui les lit arrive à l'étape 2. Le Monitor publie ses données comme des sources typées, servies en WebSocket.
