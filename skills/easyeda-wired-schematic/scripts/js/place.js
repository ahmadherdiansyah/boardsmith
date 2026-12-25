const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }
async function settle() { await eda.sch_SourceDocument.waitForPersistReady({ projectId: PID }); await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }); }

// args: {page, parts:{REF:{name,x,y,rot,mirror,pins:{num:[x,y]}}}, existing:{REF:true}, libraryUuid?}
// Adds each part from the system library (or moves an existing one, keeping its identity), then reads back every pin
// and reports any that is not where the plan put it.
const SYS = A.libraryUuid || '0819f05c4eef4c71ace90d822a990e87';
const C = eda.sch_SourcePrimitiveComponent, errs = [], out = {};
await openPage(A.page);
const onPage = {};
for (const c of await eda.sch_PrimitiveComponent.getAll()) if (c.getState_ComponentType?.() === 'part') onPage[c.getState_Designator()] = c.getState_PrimitiveId();
for (const [ref, p] of Object.entries(A.parts)) {
  let prim;
  if ((A.existing || {})[ref]) {
    prim = onPage[ref];
    if (!prim) { errs.push(ref + ': marked existing but not on ' + A.page); continue; }
    const r = await C.update({ ...sid(A.page), primitiveId: prim, x: p.x, y: p.y, rotation: p.rot, mirror: p.mirror });
    if (!r.ok) { errs.push(ref + ' update ' + JSON.stringify(r.error)); continue; }
  } else {
    if (onPage[ref]) { errs.push(ref + ': already on the page (clear it first)'); continue; }
    const r = await C.add({ ...sid(A.page), libraryUuid: SYS, name: p.name, x: p.x, y: p.y, rotation: p.rot, mirror: p.mirror, designator: ref });
    if (!r.ok) { errs.push(ref + ' add ' + JSON.stringify(r.error)); continue; }
    prim = r.value.primitiveId;
    if (r.value.designator !== ref) errs.push(ref + ' became ' + r.value.designator + ' (designator used elsewhere?)');
  }
  const g = await eda.sch_SourcePin.getGeometry({ ...sid(A.page), primitiveId: prim });
  if (!g.ok) { errs.push(ref + ' geometry'); continue; }
  const bad = g.value.filter(q => { const w = p.pins[q.pinNumber]; return !w || Math.abs(w[0] - q.x) > 0.01 || Math.abs(w[1] - q.y) > 0.01; })
    .map(q => `${q.pinNumber}@${q.x},${q.y} want ${p.pins[q.pinNumber]}`);
  if (bad.length) errs.push(ref + ' pins ' + bad.join(' '));
  out[ref] = { prim, pins: Object.fromEntries(g.value.map(q => [q.pinNumber, q.pinId])) };
}
await settle();
return { page: A.page, n: Object.keys(out).length, errs, out };
