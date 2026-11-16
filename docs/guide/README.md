# Guide SPUlse

Documentation utilisateur, alimentée à chaque étape du projet. Pour l'architecture et la feuille de route, voir le [plan](../plan-spulse.md) ; pour l'avancement, [docs/suivi/](../suivi/phase-0.md).

| Page | Contenu |
| --- | --- |
| [Démarrage](demarrage.md) | installer, lancer le Monitor sur une séquence |
| [Le dashboard ADSB](adsb.md) | l'exemple complet : layout, sources, essai sans radio, usage avec la radio |
| [Format de layout](layout.md) | décrire une page en JSON |
| [Widgets et manifeste](widgets.md) | ce que déclare un widget |
| [Mode debug](debug.md) | exécution pas à pas, position dans le graphe, sockets de la tâche courante |
| [Taps](taps.md) | copier une socket pour l'afficher |
| [Sources typées](sources.md) | le modèle de données : graph, task_stats, control, scalar |
| [Protocole WebSocket](protocole.md) | messages et trames |
| [API HTTP](api-http.md) | endpoints du serveur |
| [Intégrer les vues](integration.md) | `SPUlse.mountGraph` / `mountTop` dans une autre page |
| [Accès à distance](acces-distant.md) | un seul port pour les pages et le WebSocket, tunnel SSH |
| [La commande `spulse`](commande.md) | `spulse demo`, `spulse check` |

État : phase 2, étape 4, et [usage fluide](../suivi/usage-fluide.md) : `SPUlse` (séquence, page et boucle en quelques lignes), page générée sans layout, enregistrement depuis la page, rechargement à chaud, pas à pas au clavier, sondes partout (`probes="all"`) et épinglage. Le moteur de rendu lit un layout et affiche des widgets sur `/` ; les widgets intégrés sont `graph`, `top`, les contrôles (`slider`, `field`, `toggle`, `select`, `button`), les grandeurs (`kpi`, `gauge`), le contrôle de séquence (`sequence-control`), les widgets de signal (`iq-time`, `constellation`, `periodogram`, `waterfall`, `socket-table`) et `source-view`. Le Monitor publie ses données comme des sources typées, servies en WebSocket.
