const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }
async function settle() { await eda.sch_SourceDocument.waitForPersistReady({ projectId: PID }); await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }); }

// args: {page, keep:[designators]} -> removes every part (with its wires) except keep, every net flag and every wire
await openPage(A.page);
const keep = new Set(A.keep || []), errs = []; let parts = 0, flags = 0, wires = 0;
for (const c of await eda.sch_PrimitiveComponent.getAll()) {
  const t = c.getState_ComponentType?.(), d = c.getState_Designator?.(), id = { ...sid(A.page), primitiveId: c.getState_PrimitiveId() };
  if (t === 'sheet' || keep.has(d)) continue;
  if (t === 'part') { const r = await eda.sch_SourcePrimitiveComponent.remove({ ...id, withWires: true }); r.ok ? parts++ : errs.push(d + ' ' + JSON.stringify(r.error)); }
  else { let r = await eda.sch_SourcePrimitiveComponent.removeNetFlag(id); if (!r.ok) r = await eda.sch_SourcePrimitiveComponent.remove(id); r.ok ? flags++ : errs.push(t + ' ' + JSON.stringify(r.error)); }
}
await settle(); await openPage(A.page);
for (const w of await eda.sch_PrimitiveWire.getAll()) { const r = await eda.sch_SourcePrimitiveWire.remove({ ...sid(A.page), primitiveId: w.getState_PrimitiveId() }); if (r.ok) wires++; }
await settle(); await openPage(A.page);
const left = (await eda.sch_PrimitiveComponent.getAll()).filter(c => c.getState_ComponentType?.() !== 'sheet').map(c => c.getState_Designator?.() || c.getState_ComponentType?.());
return { page: A.page, parts, flags, wires, left, wiresLeft: (await eda.sch_PrimitiveWire.getAll()).length, errs };
