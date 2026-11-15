# Taps : observer une socket

Un tap copie une socket de la séquence pour que des widgets l'affichent. Il apparaît comme une source `tap:<nom>` de type `vector` ou `complex_vector`. Implémentation : [spulse/tap.py](../../spulse/tap.py).

## Déclarer un tap

```python
import spulse

y = radio.receive()[4]                      # une socket de sortie
tap = spulse.tap(y, "iq_raw", every=10, max_elmts=4096, complex=True, fps=20)   # AVANT la construction de la séquence
seq = spu.Sequence(...)                     # puis la séquence
monitor = spulse.SequenceMonitor(seq)
monitor.add_tap(tap)                        # avant monitor.start()
```

| Paramètre | Défaut | Rôle |
| --- | --- | --- |
| `socket` | – | socket de sortie d'une tâche (un module à `n_frames == 1`) |
| `name` | – | lettres, chiffres, `_`, `.` et `-` ; la source s'appelle `tap:<name>` |
| `every` | 1 | une trame copiée sur `every` |
| `max_elmts` | 4096 | éléments gardés par trame (pour un complexe : deux par échantillon, I puis Q) |
| `complex` | `False` | la socket est lue comme des complexes entrelacés (I, Q, I, Q…) : source `complex_vector` |
| `fps` | 20 | trames envoyées aux pages par seconde, au plus |

`spulse.tap` est `spulse.Tap`.

## Ce qu'il faut savoir

- **Déclaré avant la séquence.** StreamPU n'a pas de hook sur les tâches ; le tap est une petite tâche (`Tap <nom>`, tâche `observe`) insérée dans la séquence, qui n'accepte plus de tâche une fois construite. Il apparaît dans le graphe et dans le top, et ses durées sont mesurées comme les autres. Détails et mesures : [suivi de la phase 2](../suivi/phase-2.md).
- **Il ne copie que si quelqu'un regarde.** Tant qu'aucun client n'est abonné à `tap:<nom>`, le tap ne fait que compter les trames (environ 0,2 µs par trame). Il copie dès qu'une page s'abonne, et s'arrête quand la dernière se déconnecte. Pour une page qui interroge en HTTP (sans WebSocket), un tap reste actif 5 s après la dernière requête.
- **Il s'exécute sur le thread de la séquence**, juste après la tâche qui produit la socket : les données lues sont cohérentes, et aucun autre thread ne lit jamais le buffer d'une socket. Le tampon vers le thread d'envoi est un anneau de 4 trames sans verrou ; une trame déchirée est écartée, jamais envoyée.
- **Coût** : environ 2 µs par trame copiée pour 8 Kio, plus 0,2 µs par trame vue. Le codelet Python prend le GIL à chaque trame : un autre thread Python qui calcule en continu ralentit la séquence. Mesurez dans vos conditions : le top montre la durée moyenne de la tâche `observe`.
- **Données** : toujours envoyées en `float32` ; les entiers sont convertis (exact jusqu'à 2²⁴).
- **Limites** : `n_frames == 1` ; pas de tap sur une séquence en pipeline multi-threads (phase 4).

## Voir ce qui se passe

- `GET /api/taps` : pour chaque tap, `enabled`, `calls` (trames vues), `captured` (copiées), `published` (envoyées aux pages).
- Le widget `source-view` lié à `tap:<nom>` affiche la taille, les extrêmes et les premières valeurs de la dernière trame. Les widgets de signal (IQ, constellation, périodogramme, waterfall, tableau) arrivent à l'étape suivante.
- Exemple : `.venv/bin/python examples/monitor_streampu.py --layout examples/layouts/taps.json`, puis `http://127.0.0.1:8050/dashboard`.
