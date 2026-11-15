# Proposition : un mode Debug avec exécution pas à pas

*Proposition du 15 novembre 2026. **Décision de l'utilisateur : taille B, boucle à l'utilisateur avec `run.exec`** ; livré, voir [debug.md](../guide/debug.md). Restent à faire : les points d'arrêt (taille C). Elle précise la phase 3 du [plan](../plan-spulse.md) (« Mode Debug et points d'observation »).*

## Ce que StreamPU permet (vérifié)

Sur StreamPU 1.0.3.post14, avec une séquence de 5 tâches :

| Appel | Effet observé |
| --- | --- |
| `seq.exec_step()` | exécute **une seule tâche**, dans l'ordre de la séquence, et renvoie cette `Task` ; l'appel qui suit la dernière tâche d'une trame ne fait rien et renvoie `None` (frontière de trame), puis la trame suivante commence |
| `seq.exec_seq()` | exécute **une trame entière** |
| `seq.exec_n_times(n)` | exécute `n` trames d'un coup (ce que fait la boucle actuelle) |

On peut donc s'arrêter entre deux tâches, ce qui est impossible avec `exec_n_times`. Tant que la séquence est arrêtée entre deux pas, aucune tâche ne s'exécute : les sockets sont stables.

**Coût d'une boucle pilotée pas à pas depuis Python** (mesuré) : 12,3 µs par trame en `exec_step` contre 9,8 en `exec_n_times`, soit environ 0,4 µs par appel Python et +26 % sur cette chaîne très légère. Acceptable pour un mode de mise au point ; c'est pourquoi le pas à pas est un **mode** et non le fonctionnement normal.

## Principe

Deux modes, sur le même graphe :

- **Run** (aujourd'hui) : la boucle appelle `run.gate()` puis `seq.exec_n_times(n)`. La pause tombe sur une frontière de lot.
- **Debug** : SPUlse exécute la séquence **tâche par tâche** (`exec_step`) : il peut s'arrêter n'importe où, avancer d'un pas et regarder les données.

Pour cela la boucle de l'utilisateur appelle `run.exec(seq, n)` à la place de `seq.exec_n_times(n)` :

```python
run = monitor.add_run_control()
while run.gate():
    run.exec(seq, 1000)     # Run : exec_n_times(1000) ; Debug : un pas à la fois, sur demande
```
`gate()` reste ce qu'il est (pause, arrêt, remise à zéro). `run.exec` choisit l'appel de StreamPU selon le mode, ce qui garde toute l'exécution sur le thread de la boucle.

## Commandes proposées (la barre façon lecteur)

| Bouton | Action | Appel |
| --- | --- | --- |
| ⏯ | passer en Debug / revenir en Run | change de mode à la prochaine frontière |
| ⏭ **Tâche** | exécuter la tâche suivante | `exec_step()` |
| ⏩ **Trame** | exécuter jusqu'à la fin de la trame | `exec_seq()` (ou `exec_step` jusqu'à `None`) |
| ×N | exécuter N trames puis s'arrêter | `exec_n_times(N)` |
| ▶ | continuer | reprend en Run |

Le graphe montre **où l'on en est** : la tâche qui va s'exécuter est entourée, la dernière exécutée est marquée, avec le compteur « trame n°, tâche k sur m ».

## Voir les données à l'arrêt

À chaque pas, le thread de la boucle copie les sockets d'entrée et de sortie de la tâche qui vient de s'exécuter (c'est le même principe que les taps : la copie se fait sur le thread qui exécute, jamais depuis un autre thread). Elles sont publiées comme des sources `vector` / `complex_vector` que les widgets de signal et le tableau de socket affichent déjà. Le coût n'est payé qu'en Debug.

## Points d'arrêt

Ensuite, dans le même cadre : arrêt **avant** ou **après** une tâche choisie dans le graphe, puis conditions (`max(abs(x)) > 0.8`, `n_calls == 1000`, durée supérieure à 50 µs), évaluées par la boucle sur son propre thread. Les conditions Python sont signalées comme coûteuses.

## Limites à connaître

- **Séquence mono-thread seulement** : un pipeline à plusieurs étages passe par le mode Fast (phase 4).
- **Sources temps réel (USRP)** : s'arrêter perd des échantillons ; le mode le signale, et capturer plutôt qu'arrêter reste le choix par défaut.
- **Le temps d'arrêt n'est pas compté** dans les durées des tâches ; les débits tombent à zéro pendant la pause.
- **La boucle doit passer par `run.exec`** : une boucle qui appelle directement `seq.exec_n_times` ne peut s'arrêter qu'entre deux lots, et ne peut pas être pas à pas.
- **Droits** : le pas à pas et l'arrêt sont réservés aux connexions locales ou à un rôle « pilote » (voir le plan).
- Les taps sont des tâches comme les autres : on les traverse aussi pas à pas.

## Trois tailles possibles

| | Contenu | Effort |
| --- | --- | --- |
| **A** | `run.exec`, mode Debug, ⏭ tâche, ⏩ trame, ×N, position affichée dans le graphe | petit |
| **B** | A + copie des sockets de la tâche courante affichée par les widgets existants | moyen |
| **C** | B + points d'arrêt avant/après une tâche, puis conditionnels | le plus gros |

Recommandation : **B**, puis C par étapes. A seul fait déjà voir l'exécution avancer, mais sans les données le pas à pas reste peu utile.

## Questions ouvertes

1. Garde-t-on `gate()` + `run.exec(seq, n)` dans la boucle de l'utilisateur, ou SPUlse possède-t-il la boucle (`pulse.run(mode="debug")`, prévu au plan) ? La première option marche tout de suite avec vos scripts ; la seconde demande que SPUlse construise la séquence.
2. Faut-il que le pas à pas fonctionne pour l'ADSB (dont `SequenceRunner` appelle `sequence.exec()` jusqu'à la fin et ne peut donc pas s'arrêter) ? Cela demande de modifier `SequenceRunner` dans le dépôt ADSB.
