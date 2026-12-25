# design.json

```jsonc
{
  "title": "free text",
  "power": { "GND": "Ground", "3V3": "Power", "VBAT": "Power" },   // nets drawn as symbols, never as wires between groups
  "page_box": [40, 40, 1130, 790],          // usable area (A4 default); optional
  "title_block": [455, 30, 1150, 205],      // area the router must avoid; optional
  "geo": {                                  // symbols that have no LCSC id (custom / embedded); optional
    "RADIO": { "name": "RADIO", "bbox": {"minX": -50, "minY": -70, "maxX": 50, "maxY": 70},
               "pins": [["1", "MIC_IN", -60, 60, "left", 10], ...] }   // [number, name, x, y, side, length] at rotation 0
  },
  "parts": {
    "R12": { "lcsc": "C17513", "pins": { "1": "MCU_TX", "2": "RF_TXD" } },
    "U1":  { "geo": "RADIO", "existing": true, "pins": { "1": "MIC_IN", "4": null, ... } }
  },
  "pages": {
    "01_Radio_Control": {
      "place": {
        "U1":  [960, 500, 0, false],        // x, y, rotation (CCW), mirror
        "R12": [480, 430, "h-"],            // shorthand: h, h-, v, v- (pin 1 left, right, bottom, top)
        "C7":  [900, 740, "v-"]
      },
      "clusters": [ ["VBAT", ["U1.11", "C7.1", "C8.1", "C9.1"]] ],   // power pins wired together under one symbol
      "stubs": { "RF_ANT": "U1.7" }        // which pin carries the named page-link wire of a net leaving this page
    }
  }
}
```

## Rules the router enforces

- Every pin of every symbol needs an entry in `pins` (`null` for no-connect, which becomes an NC mark).
- Every part is placed on exactly one page.
- Pins must land on the 5-unit grid; place parts on a 10-unit grid.
- A net is drawn as wires inside each page it appears on. If it also appears on another page, or has only one pin in
  the whole design, it gets a short wire carrying its name (the "stub") from one of its pins; `stubs` picks which.
- A power net never gets wires between separate groups: each group of adjacent same-side pins of one part gets its
  own symbol, and a `cluster` wires the listed pins together under one symbol.

## Outputs

- `wired_plan.json`: per page `parts` (lcsc, device name, x, y, rot, mirror, planned pin positions), `wires`
  (`net`, `pts`, `name` = the net if this wire shows the name), `flags` (type, net, x, y, rot), `nc`, `fail`,
  `existing`.
- `intended_nets.json`: `{"NET": ["REF-PIN", ...]}` for `cmpnet.py`.
- `wired_<page>.png`: preview (parts as boxes, wires, junction dots, symbols, names).

## Coordinates

EasyEDA schematic units are 10 mil with y up. Rotation is counter-clockwise and is applied before the x-mirror (so
`[x, y, 90, true]` first turns the symbol, then flips it left-right). Ground symbols at rotation 0 point down with the
pin on top; Power symbols at rotation 0 point up with the pin at the bottom; the router picks their rotation.
