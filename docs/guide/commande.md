# La commande `spulse`

Installée avec le paquet (`pip install -e .`) ; `python -m spulse` fait la même chose.

## `spulse demo`

Deux signaux synthétiques (une sinusoïde dans du bruit et des symboles QPSK bruités) observés par SPUlse, pour voir l'outil sans écrire de script. Demande StreamPU dans le même environnement.

```
spulse demo                      # http://127.0.0.1:8050/, ouvert tout seul depuis un terminal
spulse demo --probes             # une sonde sur chaque socket du graphe
spulse demo --port 9000 --host 0.0.0.0 --no-browser
```

Sans `--layout`, la page est générée ; **Save layout** l'enregistre dans `spulse-demo.layout.json` du dossier courant, repris au lancement suivant. Code : [spulse/demo.py](../../spulse/demo.py), mêmes signaux que `examples/signals.py`.

## `spulse check`

Vérifie des fichiers de layout : JSON valide, structure, grille (débordements, chevauchements), identifiants uniques. Un type de widget qui n'est pas intégré à SPUlse est signalé en avertissement (ce peut être un plugin).

```
$ spulse check examples/layouts/signal.json mon_layout.json essai.json
examples/layouts/signal.json: ok
mon_layout.json: ok
  warning: faute_type: widget type 'nope' is not a built-in one (a plugin?)
essai.json: 1 problem(s)
  error: widgets[1] (b): overlaps widgets[0]
```
Code de sortie 1 si un fichier a une erreur, 0 sinon. Ce que seule la page peut vérifier n'est pas couvert : une source inconnue du serveur (elle dépend de la séquence) ou une propriété refusée par le manifeste d'un widget restent signalées dans le cadre du widget.

## `spulse --version`
