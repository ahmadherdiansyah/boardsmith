const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {ids:["C17513",...]} -> per LCSC id: device name, MPN, footprint, JLC class and SYMBOL GEOMETRY
// (pins [number, name, x, y, side, length] relative to the symbol origin, rotation 0, y up). Use it to check
// pin numbering before swapping a part (LEDs and diodes differ between vendors) and as geo.json for the router.
const SYS = A.libraryUuid || '0819f05c4eef4c71ace90d822a990e87';
const out = {};
for (const id of A.ids) {
  try {
    const d = ((await eda.lib_Device.searchByProperties({ supplierId: id })) || [])[0];
    if (!d) { out[id] = null; continue; }
    const op = d.otherProperty || {};
    const sym = d.symbolUuid || (d.symbol && d.symbol.uuid) || op['Symbol'];
    const g = await eda.lib_Symbol.getGeometry(sym, SYS);
    out[id] = { name: d.name, mpn: op['Manufacturer Part'], fp: d.footprintName || (d.footprint && d.footprint.name), cls: op['JLCPCB Part Class'],
      bbox: g.bodyBBox, full: g.fullBBox, pins: g.pins.map(q => [q.pinNumber, q.pinName, q.x, q.y, q.side, q.length]) };
  } catch (e) { out[id] = 'ERR ' + String(e); }
}
return out;
