# Suivi — Phase 2 : taps et widgets signal (P2)

Critère de passage : validé sur 2 séquences non ADSB, surcoût du tap négligeable.

| Étape | Statut | Résumé |
| --- | --- | --- |
| 1 · API de hook de StreamPU depuis Python | À faire | vérifier ce qui existe (pre/post sur une tâche), mesurer le coût d'une copie |
| 2 · Taps et source `vector` / `complex_vector` | À faire | tap sans verrou, décimation côté serveur, protocole des trames binaires |
| 3 · Widgets signal | À faire | IQ temporel, tableau de socket, constellation, périodogramme, waterfall |
| 4 · Ajouter un tap depuis le graphe | À faire | clic sur une socket, puis « observer » |
| 5 · Validation sur 2 séquences non ADSB, mesure du surcoût | À faire | critère de passage |

Le découpage sera confirmé au début de chaque étape ; l'étape 1 conditionne les suivantes (le plan note que l'API de hook et son accès depuis Python sont à vérifier).
