# Format de layout

Un layout est un fichier JSON qui décrit une page : une grille et les widgets posés dessus. Il s'écrit à la main ; l'éditeur (phase 5) produira le même format. Schéma : [spulse/schemas/layout.schema.json](../../spulse/schemas/layout.schema.json). Exemples : [examples/layouts/](../../examples/layouts/).

```json
{
  "version": 1,
  "title": "ADSB",
  "grid": {"cols": 12, "rowHeight": 40, "gap": 8},
  "widgets": [
    {"id": "k_crc", "type": "kpi", "x": 3, "y": 0, "w": 3, "h": 2,
     "title": "CRC OK", "source": "scalar:crc_ok", "props": {"unit": "/s"}},
    {"id": "graph", "type": "graph", "x": 0, "y": 2, "w": 8, "h": 12}
  ]
}
```

## Page

| Champ | Obligatoire | Rôle |
| --- | --- | --- |
| `version` | oui | `1` |
| `title` | non | titre de la page |
| `grid.cols` | non (12) | nombre de colonnes, de 1 à 48 |
| `grid.rowHeight` | non (40) | hauteur d'une ligne en pixels |
| `grid.gap` | non (8) | espace entre widgets en pixels |
| `widgets` | oui | liste de widgets |

## Widget

| Champ | Obligatoire | Rôle |
| --- | --- | --- |
| `type` | oui | type de widget (nom de son [manifeste](widgets.md)) |
| `x`, `y`, `w`, `h` | oui | position et taille en cases de grille ; `x + w` ne dépasse pas `grid.cols` |
| `id` | non | identifiant unique dans la page ; généré s'il manque. À donner pour qu'un widget reste adressable (édition, liens) |
| `title` | non | titre affiché dans le cadre du widget |
| `source` | non | identifiant de source, pour un widget à une seule source |
| `sources` | non | `{rôle: identifiant}`, pour un widget à plusieurs sources ; exclusif avec `source` |
| `props` | non | propriétés du widget, validées par le schéma de son manifeste |

Les identifiants de source sont ceux de [sources.md](sources.md) : `task_stats`, `control:gain`, `scalar:crc_ok`...

## Règles

- Les widgets ne se chevauchent pas (se toucher est permis) et restent dans la grille.
- **Source omise** : si le manifeste du widget accepte un type pour lequel la page n'a qu'une source (`graph`, `task_stats`), elle est utilisée. S'il y en a plusieurs (plusieurs `scalar`), l'omission est une erreur.
- **Source incompatible** : une source dont le type n'est pas dans `accepts` du manifeste est refusée à l'affichage, dans le cadre du widget, sans casser la page.
- Un `props` inconnu du schéma du widget est signalé, pas ignoré.

Ces règles sont appliquées par le moteur de rendu : le message d'erreur s'affiche dans le cadre du widget fautif, les autres widgets restent affichés. La structure, la grille, les chevauchements et les identifiants sont aussi contrôlés côté Python au démarrage (`SequenceMonitor` refuse un layout invalide).

Si le WebSocket est indisponible (port pris, pare-feu), la page tourne en interrogeant le serveur une fois par seconde et affiche une pastille rouge « WebSocket unavailable: polling once a second » en bas à droite : les signaux en direct ne sont alors pas fluides.

## Afficher un layout

```python
monitor = spulse.SequenceMonitor(seq, layout="signal")   # nom, chemin ou dict
monitor.start()
```
puis ouvrir `http://127.0.0.1:8050/` (ou `/dashboard`). Le layout est servi par `GET /api/layout`.

**Trouver le fichier.** Un nom (`.json` facultatif) ou un chemin relatif est cherché, dans l'ordre : à côté du script lancé, dans son dossier `layouts/`, dans le dossier courant, dans son `layouts/`, puis parmi les layouts du paquet ([`default`](../../spulse/layouts/default.json) : graphe et top). Un fichier introuvable n'est pas une erreur : la page utilise le layout automatique et **Save layout** crée le fichier (à côté du script).

**Sans `layout`**, le Monitor prend `<script>.layout.json` à côté du script s'il existe (`signals.py` → `signals.layout.json`). Sinon il **génère** la page à partir des sources déclarées : une rangée de cartes (contrôle de séquence, une tuile `kpi` par débit ou grandeur, une `gauge` quand elle a des bornes, un `slider` par contrôle, un `toggle` pour un contrôle 0/1, un `button` pour une action), puis le résumé de la séquence (`sequence-summary`), le graphe et le top côte à côte, un `periodogram` par tap complexe ou un `iq-time` par tap réel, et l'inspecteur debug. C'est un point de départ : on le règle depuis la page, puis on l'enregistre.

## Enregistrer depuis la page

Le bouton **Save layout** du panneau d'engrenage écrit la page telle qu'elle est (tous les widgets réglés) dans le fichier de layout. Le fichier précédent est gardé en `<fichier>.bak`. Le fichier écrit a un widget par ligne, comme les exemples, pour rester lisible et comparable. Un layout invalide est refusé avec la liste des problèmes, rien n'est écrit.

Enregistrer n'est possible que depuis une page ouverte sur la même machine (`127.0.0.1`) et quand le layout vient d'un fichier (pas d'un dict). API : `POST /api/layout`, voir [API HTTP](api-http.md).

## La ligne d'état

En bas de la page, une ligne rappelle : la liaison avec le serveur (« live » en WebSocket, ou en rouge « polling » quand le WebSocket est inaccessible : la page interroge alors une fois par seconde et les signaux ne sont pas fluides), l'état de la séquence, le fichier de layout, suivi d'un point quand la page a des changements non enregistrés, et « ? keyboard » quand la page a un contrôle de séquence.

## Modifier le fichier pendant que la page tourne

Le serveur regarde le fichier à chaque période d'échantillonnage. Quand il change, il le relit, et la page reconstruit ses widgets d'elle-même (« Layout reloaded », en bas de la page) : pas besoin de relancer le script. Un fichier invalide (JSON cassé, chevauchement…) n'est pas pris : la page garde le layout précédent et affiche l'erreur en rouge jusqu'à ce que le fichier soit corrigé. `?theme=light` ou `?theme=dark` force le thème. Pour un widget fautif, l'erreur s'affiche dans son cadre en rouge ; si le serveur redémarre, la page se recharge seule.

## Régler un widget sans éditer le fichier

Le panneau d'engrenage de chaque widget ([widgets.md](widgets.md#régler-un-widget-depuis-linterface)) permet d'essayer des valeurs en direct, puis de les enregistrer (voir plus haut).

## Vérifier un layout

```python
import spulse
spulse.load_layout("mon_layout.json")   # lève ValueError avec la liste des problèmes
spulse.check_layout(dict_layout)        # renvoie la liste des problèmes
```
Le schéma JSON permet aussi la validation et l'autocomplétion dans un éditeur (`"$schema"` en tête de fichier).
