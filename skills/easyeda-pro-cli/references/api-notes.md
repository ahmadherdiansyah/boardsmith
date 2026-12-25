# EasyEDA Pro editor API: notes from real use (v4.1.128)

Signatures below were checked against `EasyEDA-Pro doc api`. When in doubt, query it again: the remarks are in Chinese
but the parameter tables are precise.

## Identity and pages

```js
const PID = (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const sch = (await eda.dmt_Schematic.getAllSchematicsInfo())[0];      // {name:'Schematic1', page:[{uuid,name}]}
const id = { projectId: PID, schematicName: sch.name, pageName: '01_Power' };
const tab = await eda.dmt_EditorControl.openDocument(pageUuid);        // returns a tab id
await eda.dmt_EditorControl.waitForDocumentReady(tab, 60000);
await eda.dmt_Schematic.createSchematicPage(...); modifySchematicPageName(uuid, name); deleteSchematicPage(uuid)
```

## Components (Source API)

```js
eda.sch_SourcePrimitiveComponent.add({ ...id, libraryUuid: '0819f05c4eef4c71ace90d822a990e87',  // system library
  name: '<device name from lcsc.js>', x, y, rotation, mirror, designator })      // -> {ok, value:{primitiveId, designator}}
eda.sch_SourcePrimitiveComponent.update({ ...id, primitiveId, x, y, rotation, mirror, properties })
eda.sch_SourcePrimitiveComponent.remove({ ...id, primitiveId, withWires })   // loses Unique ID (PCB link)
eda.sch_SourcePrimitiveComponent.replace({ ...id, primitiveId, libraryUuid, name })  // swap the device IN PLACE: keeps primitiveId, Unique ID, position
eda.sch_SourcePrimitiveComponent.get({ ...id, primitiveId })                 // value.properties = attribute table
eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Ground'|'Power', net, x, y, rotation })
eda.sch_SourcePrimitiveComponent.removeNetFlag({ ...id, primitiveId })
eda.sch_SourcePin.getGeometry({ ...id, primitiveId })     // [{pinId, pinNumber, x, y, side, bodyBBox}] absolute
eda.sch_SourcePin.setNoConnect({ ...id, primitiveId, pinId, noConnect: true })
```

- `add` with a `designator` that is already used silently renumbers; compare `value.designator`.
- `getGeometry` right after `add` is the cheapest proof the part sits where you planned: compare every pin.
- The device `name` for `add` is the library device name (sometimes `MPN_Cxxxxx`), which `lcsc.js` returns.

## Wires

```js
eda.sch_SourcePrimitiveWire.add({ ...id, line: [x1,y1,x2,y2,...] | [[...],[...]], net })   // one wire group
eda.sch_SourcePrimitiveWire.remove({ ...id, primitiveId })
eda.sch_SourcePrimitiveWire.removePinWires({ ...id, primitiveId, pinId })                   // pinId required
eda.sch_PrimitiveWire.getAll()        // canvas: getState_Line(), getState_Net(), getState_PrimitiveId()
```

- With `net`, the name is drawn at the middle of the first segment. One visible name per net reads best; hide the rest:

```js
const ids = await eda.sch_PrimitiveAttribute.getAllPrimitiveId(wirePrimitiveId);
for (const a of await eda.sch_PrimitiveAttribute.get(ids))
  if (a.getState_Key() === 'Name') await eda.sch_PrimitiveAttribute.modify(a.getState_PrimitiveId(), { valueVisible: false });
await eda.sch_Document.save();   // with that page active
```

- Wire lines read back from the canvas can contain doubled junction points (`[460,510,400,510,400,510,400,500]`);
  collapse repeats before comparing.

## Library

```js
eda.lib_Device.search(keyword, undefined, undefined, undefined, limit, page)
eda.lib_Device.searchByProperties({ supplierId: 'C17513' })      // LCSC id
eda.lib_Symbol.getGeometry(symbolUuid, libraryUuid)              // pins relative to origin, rotation 0
```

`otherProperty` holds `Supplier Part`, `Manufacturer Part`, `JLCPCB Part Class` (Basic Part / Extended Part).

## Checks and exports

```js
eda.sch_Netlist.getNetlist('Protel2')                   // text: "(\nNET\nREF-PIN\n...\n)" blocks
eda.sch_Drc.check(true, false, true)                    // [{type, rule, primitives}]
eda.sch_ManufactureData.getExportDocumentFile('page', 'PNG', { theme: 'Black on White' }, 'Current Schematic Page')
eda.sys_FileSystem.saveFileToFileSystem(path, file)
```

DRC rules seen: `SHOWFLOATING` (a wire end touches nothing - usually a junction not split), `ATTRMATCHCODE`
(attribute vs device mismatch, cosmetic, e.g. after changing Name on inductors).

## Things that did not work

- `sch_PrimitiveComponent.modify(id, {name})` on some parts: `TypeError: Cannot destructure property 'cmdKey'`. Use the
  Source `update` with the full property table.
- Hiding wire names via attribute key `NET`: on the canvas the key is `Name` (on disk it is written as `NET`).
- Editing `valueVisible` in the `.esch2` file while the editor had the project open: the editor rewrote the file.
- `save()` while another page was active: the page you edited was not written.

## Swapping parts without breaking the PCB link (checked 2026-12-11)

- Prefer `replace`: Unique ID, designator, position and `Add into BOM` stay, so Import Changes only swaps the footprint
  and keeps the user's placement. It can still reset the attribute display: `Name` may become the MPN and be hidden,
  and designator font sizes change. Afterwards set `Name` back to `={Value}` (R/C) or `={Manufacturer Part}` (L), make it
  visible, and look at the PNG.
- `replace` refuses (`REPLACE_REJECTED`) when the symbol outline differs by more than 5 %. The system-library
  capacitors come in two symbols: pins at +-15 and pins at +-20. One cap symbol is even vertical (pins at (0,+-20)), so
  the same rotation turns its pins 90 degrees: check `getGeometry` after placing.
- When `replace` refuses: read the old Unique ID, `remove` (withWires:false), `add` the new device at the same anchor,
  then restore the ID ON THE CANVAS: `c = (await eda.sch_PrimitiveComponent.getAll()).find(..); c.setState_UniqueId(old);
  await c.done(); await eda.sch_Document.save()`. Source `update` rejects a `Unique ID` property (PARAM_INVALID).
- `add` can fail with "Network Error!" (library fetch). Retry it, and never `remove` the old part before you know the add
  will work: a failed add after a remove leaves the part missing.
- Canvas `getState_Line()` is a flat list of SEGMENTS, 4 numbers each (`x1,y1,x2,y2,x1,y1,x2,y2,...`), not a polyline.
- A canvas wire is one line of a wire GROUP. `sch_SourcePrimitiveWire.remove` on its id removes every line in the group,
  including lines you did not read. To move a wire end, remove and re-add, then compare all wires with the plan and
  re-add any segment that went missing. `add` rejects any segment that is not horizontal or vertical
  (`WIRE_GEOMETRY_INVALID`), AFTER the remove has already happened.
- After any of this: netlist compare, DRC, and Unique IDs compared with the PCB (`pcb_PrimitiveComponent.getState_UniqueId`
  by designator), then the PNG. Wire `Name` visibility can come back on: re-hide all but one label per net.

## PCB coordinates and colour-silkscreen images (verified 4.1.128)

- The PCB canvas y-axis points **up**. Component positions and their bboxes read as ordinary numbers (a 0..1378 board is 0..1378), but anything you draw for the board must put higher y at the top of the picture.
- Colour silkscreen is an embedded object: `eda.pcb_PrimitiveObject.create(layer, topLeftX, topLeftY, 'data:image/png;base64,...', w, h, rot, mirror, fileName, lock)`. Layer 3 is top silkscreen, layer 4 bottom. `topLeftY` is the **top** edge, i.e. the max y. A full-board image is anchored at `(0, H)` on the top layer.
- Objects on the bottom layer are mirrored by EasyEDA itself: column c lands at x = topLeftX − c. Draw the bottom artwork **as seen from below** and anchor it at `(W, H)`; do not mirror it yourself. Check the result with `pcb_Primitive.getPrimitivesBBox` (it should equal the board) and with `dmt_EditorControl.getCurrentRenderedAreaImage(tab)` after `zoomToAllPrimitives(tab)`.
- JLC prints colour silkscreen only on white solder mask, with "Using JLC color silkscreen technology" enabled in PCB settings. When JLC also does SMT assembly, the panel needs edge rails or the colour print is skipped.

## Wrong footprint after adding a library device (checked 2026-12-23)

- A custom footprint copied from a library one keeps that `source` id. Adding a device that uses the original then silently binds the
  project's custom copy. After any `add`/`replace`, compare `getState_Footprint().name` with the library footprint, and pad positions too.
- `Footprint` cannot be set through the API. What worked: close the session, back up, set `"source":""` on the META lines of the custom
  footprint and the device (`.esch2` and `.epcb2`), reopen, remove and add the part, restore its Unique ID, import changes.

## PCB routing and pours (learned 2026-12-24)
- `pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width)` and `pcb_PrimitiveVia.create(net, x, y, hole, dia)` in mil; refill with `rebuildCopperRegion()` on each item of `pcb_PrimitivePour.getAll()`, then save.
- `pcb_Drc.check` did not report GND pads that touch only an isolated bit of pour (2 regulator GND pins). Test GND pads separately from `pcb_PrimitivePoured.getAll()` fills (units 10 mil; entries with `fill:false` are 10 mil wide thermal spokes).
- Right after `open --headless`, `openDocument` can return nothing; retry after a few seconds.
- `getCurrentRenderedAreaImage` ignored `zoomToRegion` headless: render from the poured data instead.
- Bottom silk (layer 4): EasyEDA mirrors pictures and strings itself. Create with `mirror:false`; a picture extends LEFT from its startX, so pass the right edge. `mirror:true` reads backwards on the board.
