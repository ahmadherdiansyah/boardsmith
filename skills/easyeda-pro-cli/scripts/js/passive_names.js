const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {pages?:[...]} -> sets Name to ={Value} on R/C and ={Manufacturer Part} on L, so the sheet shows "10kΩ"
// instead of the MPN. Needed after every add of a system-library passive.
const RES = ['Symbol', 'SymbolName', 'Device', 'DeviceName', 'Devices', 'Footprint', 'FootprintName', 'Footprints', 'Unique ID'];
const out = [];
for (const page of A.pages || SCH.page.map(p => p.name)) {
  await openPage(page);
  for (const c of await eda.sch_PrimitiveComponent.getAll()) {
    const d = c.getState_Designator?.();
    if (c.getState_ComponentType?.() !== 'part' || !/^[RCL]\d+$/.test(d || '')) continue;
    const want = d[0] === 'L' ? '={Manufacturer Part}' : '={Value}';
    const id = { ...sid(page), primitiveId: c.getState_PrimitiveId() };
    const g = await eda.sch_SourcePrimitiveComponent.get(id);
    if (!g.ok || g.value.properties.Name === want) continue;
    const pr = { ...g.value.properties }; for (const k of RES) delete pr[k]; pr.Name = want;
    const r = await eda.sch_SourcePrimitiveComponent.update({ ...id, properties: pr });
    out.push(d + (r.ok ? ':ok' : ':' + JSON.stringify(r.error)));
  }
}
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PID });
return out;
