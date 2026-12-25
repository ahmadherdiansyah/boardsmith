const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {page, items:[{primitiveId, set:{"Add into BOM":"no", Name:"={Value}"}}]}
// Source update replaces the whole property table, so read it, drop the reserved keys, change, write back.
const RES = ['Symbol', 'SymbolName', 'Device', 'DeviceName', 'Devices', 'Footprint', 'FootprintName', 'Footprints', 'Unique ID'];
const out = [];
for (const it of A.items) {
  const id = { ...sid(A.page), primitiveId: it.primitiveId };
  const g = await eda.sch_SourcePrimitiveComponent.get(id);
  if (!g.ok) { out.push([it.primitiveId, 'get failed']); continue; }
  const pr = { ...g.value.properties }; for (const k of RES) delete pr[k];
  Object.assign(pr, it.set);
  const r = await eda.sch_SourcePrimitiveComponent.update({ ...id, properties: pr });
  out.push([it.primitiveId, r.ok ? 'ok' : JSON.stringify(r.error)]);
}
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PID });
return out;
