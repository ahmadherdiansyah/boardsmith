---
name: easyeda-pro-cli
description: Drive EasyEDA Pro (JLCEDA Pro) from the terminal through its `EasyEDA-Pro invoke` CLI - run editor scripts in a live session, read and edit schematics through the Source API, look up LCSC parts with their symbol pin geometry, swap parts (e.g. to 0805), mark DNP, fix passive names, export netlist/DRC/PNG and check the netlist against intended nets. Use this whenever the user works on an EasyEDA Pro / JLCEDA project (.eprj3, .esch2, .epcb2) or asks to change, check, export or verify an EasyEDA schematic or its parts, even if they don't mention the CLI. For generating a whole schematic with real wires from a netlist, also use easyeda-wired-schematic.
---

# EasyEDA Pro from the CLI

EasyEDA Pro 4.1.x ships a CLI (`/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro`) that runs JavaScript inside an
open editor window ("session") with the full `eda.*` API. Everything here goes through that; editing the `.esch2` files on
disk is a last resort (see "Files on disk").

## Setup

```bash
SK=~/.claude/skills/easyeda-pro-cli/scripts
E=/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro
$E session list                     # sessions, their project path, alive/closed
$E open --path "<project>.eprj3"    # opens a project, prints a session id (only if none is open)
export EASYEDA_SESSION=<id>         # inv.sh also finds it alone when exactly one session is alive
$SK/inv.sh $SK/js/info.js           # project id, schematics, page name -> uuid
```

`inv.sh file.js '<json args>' [timeout_ms]` runs a script; inside it the args are `__CLI__.args` and the returned value
comes back as `{"ok":true,"value":...}`. `ok:true` only means the code ran - check the value. Every bundled script starts
with a prelude that finds the project id, the schematic and the page uuids, so they all take page *names*.

API reference without leaving the terminal: `$E doc api --class-name SCH_SourcePrimitiveWire --method-name add`,
or `$E doc api --search "net flag"`. Read it before guessing a signature; the remarks carry the real behaviour.

## Bundled scripts (`scripts/js/`)

| script | args | does |
|---|---|---|
| `info.js` | - | project id, schematics and pages |
| `parts.js` | `{page}` | parts on a page with primitiveId, LCSC, position, rotation, BOM flag |
| `search.js` | `{keys:[...]}` | library keyword search -> name, LCSC, JLC Basic/Extended, footprint |
| `lcsc.js` | `{ids:[...]}` | LCSC id -> device + **symbol pin geometry** (number, name, x, y, side) |
| `set_props.js` | `{page, items:[{primitiveId, set:{...}}]}` | change part properties (DNP, Name, ...) |
| `passive_names.js` | `{pages?}` | Name `={Value}` on R/C, `={Manufacturer Part}` on L |
| `netlist.js` | `{page?}` | Protel2 netlist text |
| `drc.js` | - | schematic DRC |
| `export_png.js` | `{page, out}` | PNG of one page (look at it with Read) |
| `pcb_state.js` | `{pcb?}` | every part on the board: position, angle, net of each pin (read-only) |
| `pcb_drc.js` | `{pcb?, short?}` | board DRC; `short` proves the check sees a deliberate fault, and writes for a moment |
| `pcb_export.js` | `{pcb?}` | Gerber, BOM, CPL and ODB++; call it through `pcb_export.py` |

`scripts/pcb_export.py OUTDIR --layers N` writes the four files and fails on a missing layer, pour or outline. Use its
`odb.tgz` for kipi, not a `.epro2`.

`scripts/cmpnet.py NETLIST INTENDED.json` compares the netlist with `{"NET": ["R1-1", ...]}` by pin sets and exits 1 on
any missing, merged or stray net. This is the real proof a schematic edit is right; DRC alone is not.

## Rules that protect the user's work

- **Back up first.** Copy the project's `sch/` (and `pcb/`) folder somewhere safe before any write. Deleting parts or
  pages cannot be undone from the CLI.
- **The PCB belongs to the user** unless they explicitly ask otherwise: no placement, routing, pours or "import changes"
  on their board. When a schematic change needs the board updated, tell them to run *Design > Import Changes*.
- Never close or abort a session the user opened in the GUI. Never call ordering APIs (`place*Order`, `getPcbOrderUrl`).
- Check the datasheet before changing pin assignments or part values.

## How the API behaves (learned the hard way)

Read `references/api-notes.md` before writing new scripts; the short version:

- **Source API vs canvas API.** `eda.sch_Source*` edits project data by `{projectId, schematicName, pageName}` and works
  without the page open; `eda.sch_Primitive*` acts on the page open in the editor (open it with `openDocument` +
  `waitForDocumentReady`). Use Source for writes, canvas for listing (`sch_PrimitiveComponent.getAll()`, `sch_PrimitiveWire.getAll()`).
- **Writes are asynchronous.** After writes: `sch_SourceDocument.waitForPersistReady({projectId})` then
  `sch_Document.waitForAllDocsConsistent()`, and re-open the page before reading the canvas or netlist again.
- **`sch_Document.save()` saves only the active document.** Open/activate the page, then save; check the file on disk
  changed if it matters.
- **Units and orientation:** schematic units are 10 mil, y up. Rotation is CCW and is applied before the x-mirror.
  Ground flag rot 0 points down (pin on top), Power flag rot 0 points up.
- **Component remove loses the Unique ID**, so the PCB loses the link (needs Import Changes). Use `update` to move or
  rotate; to change the device you must remove and add.
- **Property updates replace the whole table**: read, drop `Symbol, SymbolName, Device, DeviceName, Devices, Footprint,
  FootprintName, Footprints, Unique ID`, change, write back (`set_props.js` does it). The canvas `modify(...)` fails on some
  parts with `Cannot destructure property 'cmdKey'`.
- **Wires:** each `sch_SourcePrimitiveWire.add({line, net})` is one wire group; only orthogonal segments; endpoints must
  meet exactly on pin ends or other wire ends - a wire passing *through* a point does not connect there, so split segments
  at every T-junction. Give **every** wire its `net`: wires added without it and touching named wires came out as separate
  `$1Nxx` nets. Too many visible names? Hide them: the wire's name attribute has key `Name` (not `NET`), set
  `valueVisible:false` with `sch_PrimitiveAttribute.modify`, then save the page.
- **System-library passives show their MPN** until Name is `={Value}` (run `passive_names.js` after adding parts).
- **DNP:** set `"Add into BOM": "no"` (footprint stays on the PCB; the symbol draws greyed).
- **Swapping vendors changes pin numbers.** LEDs/diodes in particular: KT-0603R is 1=A, NCD0805R1 is 1=K. Compare the
  pin *names* from `lcsc.js` and remap the nets, don't assume pin 1 is the same.
- **Deleting the last page deletes the schematic**; open another page before `deleteSchematicPage`. Renames sometimes
  return false while the project is busy - `dmt_Project.waitForReady()` and retry.

## Typical jobs

**Swap parts (e.g. "everything at least 0805")**
1. `parts.js` per page for the current LCSC ids; `search.js` for candidates (prefer JLC *Basic Part*); check voltage
   rating and dielectric (C0G for RF/filter caps).
2. `lcsc.js` on old and new ids; compare pin names and positions.
3. Remove the old part (`withWires:false` keeps the wires) and add the new one at the same x, y, rotation, mirror with the
   same designator; then `getGeometry` on it and confirm every pin landed where the old one was. If a pin moved, wires
   must be redrawn (the easyeda-wired-schematic flow does that).
4. `passive_names.js`, then netlist + `cmpnet.py`, DRC, PNG.

**Verify any schematic edit:** `netlist.js` -> `cmpnet.py` (must exit 0), `drc.js` (compare counts with before, don't
chase a zero), `export_png.js` for each changed page and look at it.

## Files on disk

A `.eprj3` folder project syncs both ways with an open editor, and the editor can overwrite a file you changed under it.
The `.esch2` files are an append log: `{"type":...,"id":...}||{json}|` per line, later records with the same id win, and a
body of just `|` is a deletion. If you must edit one, close nothing the user opened, back it up, and run
`$E format validate --file <file>` afterwards. Prefer the API.
