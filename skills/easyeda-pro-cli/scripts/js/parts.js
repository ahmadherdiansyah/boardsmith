const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {page} -> parts on the page: designator, primitiveId, LCSC, name, x, y, rotation, mirror, BOM flag
await openPage(A.page);
const out = [];
for (const c of await eda.sch_PrimitiveComponent.getAll()) {
  if (c.getState_ComponentType?.() !== 'part') continue;
  const pid = c.getState_PrimitiveId();
  const g = await eda.sch_SourcePrimitiveComponent.get({ ...sid(A.page), primitiveId: pid });
  const p = g.ok ? g.value.properties : {};
  out.push({ ref: c.getState_Designator(), primitiveId: pid, lcsc: p['Supplier Part'], name: p.Name, x: g.value?.x, y: g.value?.y,
    rotation: g.value?.rotation, mirror: g.value?.mirror, bom: p['Add into BOM'] });
}
return out;
