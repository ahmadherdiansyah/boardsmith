const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {keys:["0805W8F1001T5E", "100nF 0805"], limit?} -> top matches [name, LCSC, JLC class, footprint] per keyword
const out = {};
for (const key of A.keys) {
  try { const r = await eda.lib_Device.search(key, undefined, undefined, undefined, A.limit || 6, 1);
    out[key] = (r || []).map(d => [d.name, (d.otherProperty || {})['Supplier Part'], (d.otherProperty || {})['JLCPCB Part Class'], d.footprintName]);
  } catch (e) { out[key] = 'ERR ' + e; }
}
return out;
