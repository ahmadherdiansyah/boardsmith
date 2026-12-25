# EasyEDA file formats, as read by easyeda_loader.py

What the loader relies on and where each fact comes from. Read this before
changing the loader. Everything is read-only: archives are read in memory and
SQLite is opened immutable.

| File | Container | Records |
|---|---|---|
| .eprj3 (or its folder), .epcb2, .epro2 | folder, text, zip | v4: an append log, the last record of an id wins |
| .epro, .epcb, .eprj | zip, text, SQLite | v2: JSON arrays, translated to v4 first |
| .json, docType 3 | text | EasyEDA Standard, `~`-separated strings |

Sources: the v4 types come from the client itself (`EasyEDA-Pro doc format`,
offline); v2 and Standard from EasyEDA's published format pages and KiCad's
importers. Where those disagree, or say nothing, saved boards decided. Those
points are marked "measured".

## Units

- Pro: 1 mil. Poured copper: 10 mil. Standard: 10 mil.
- y grows upwards in Pro and downwards in Standard and KiCad.

## Pads and footprints

- Footprints on the bottom: negate the footprint's y, then rotate (measured).
- Pad angle: component + pad on top, component - pad on the bottom (measured).
- Polygon pads are drawn in footprint axes and ignore the pad's own angle.
- A pad on layer 12 (Multi) with a hole is a through-hole pad on every layer.

## Copper pours

- Poured copper reaches half a line width (`fineness`/2) past the stored
  outline; a missing width means 0 (measured against pads and edges).
- Items with `fill: false` are the spokes of thermal reliefs, not areas.
- Pours are saved with the file and can be out of date. The loader compares
  them with the tracks, vias and pads of other nets; overlap gives S11.
- v2 stores inner PLANE layers as FILL records with style 2 (measured).
- Arc angles in v2 FILL paths are ten times too large; elsewhere they are
  plain degrees (measured).

## Layers and stackup

- v4 LAYER_PHYS gives order (`zIndex`), thickness and Er. v2 has no zIndex: the
  row order counts.
- Er 0 or empty means unknown. No impedance is computed then.
- Standard files list a layer as in use when the sixth field is "true", and
  hold no stackup. A missing thickness is assumed to be 1.6 mm and named under
  "Not judged".

## Nets, classes and rules

- `["NET_CLASS", name]` holds `nets`; `["DIFFERENTIAL_PAIR", name]` holds
  `positiveNet` and `negativeNet`.
- RULE_SELECTOR ties a rule to a NET, NET_CLASS or POUR. The smaller `ruleOrder`
  wins.
- `.eprj` keeps a lower-cased `title` and the real name in `display_title`.

## Live DRC

`EasyEDA-Pro session list` returns `{"ok":true,"value":[{sessionId,status,path}]}`.
The judge asks for the DRC only when a session that is alive has this project
open, and never opens one. Without it the DRC row stands under "Not judged",
and S15 looks for unrouted nets in the file itself.

## What an EasyEDA board cannot be judged on

| Missing | Effect |
|---|---|
| Courtyards | M02 compares boxes around body outlines, as info |
| Schematic parity | --parity is for KiCad; use the editor's Design > Import Changes |
| Filled or capped vias (M09) | the file has no field for it; ask for the fab note |
| Refill in memory | S11 compares the saved copper with the objects instead |
