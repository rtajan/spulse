# Intégrer les vues dans une autre page

```html
<script src="http://<hôte>:8050/spulse.js"></script>
<div id="graph" style="height:600px"></div>
<div id="top"></div>
<script>
  SPUlse.mountGraph(document.getElementById("graph"));
  SPUlse.mountTop(document.getElementById("top"));
</script>
```
Ou en iframe : `<iframe src="http://<hôte>:8050/graph" style="width:100%;height:600px;border:0"></iframe>`.

Options (second argument) : `server` (origine du Monitor), `theme` (`auto`, clair, sombre), `mode` (`compact` ou `detail`), `aggregate` (`sum` ou `mean` pour les groupes) ; `mountGraph` accepte aussi `rankdir`. Dans les pages fournies, elles viennent de l'URL (`?theme=`, `?mode=`, `?agg=`, `?dir=`).
