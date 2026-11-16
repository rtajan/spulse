# Embedding the views in another page

```html
<script src="http://<host>:8050/spulse.js"></script>
<div id="graph" style="height:600px"></div>
<div id="top"></div>
<script>
  SPUlse.mountGraph(document.getElementById("graph"));
  SPUlse.mountTop(document.getElementById("top"));
</script>
```
Or in an iframe: `<iframe src="http://<host>:8050/graph" style="width:100%;height:600px;border:0"></iframe>`.

Options (second argument): `server` (origin of the Monitor), `theme` (`auto`, light, dark), `mode` (`compact` or `detail`), `aggregate` (`sum` or `mean` for groups); `mountGraph` also accepts `rankdir`. In the provided pages, they come from the URL (`?theme=`, `?mode=`, `?agg=`, `?dir=`).
