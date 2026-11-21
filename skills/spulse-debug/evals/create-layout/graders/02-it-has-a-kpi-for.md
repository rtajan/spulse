---
type: llm
focus: trace
weight: 1
---

receiver.layout.json has a `kpi` widget whose source is `scalar:snr` and another whose source is `scalar:ber`, a `slider` whose source is `control:gain`, and a `periodogram` bound to `tap:wave`, named or left out (it is the only tap the script declares), never the automatic tap `tap:Tone.generate.out`
