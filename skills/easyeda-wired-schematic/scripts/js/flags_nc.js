const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }
async function settle() { await eda.sch_SourceDocument.waitForPersistReady({ projectId: PID }); await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }); }

// args: {page, flags:[{type,net,x,y,rot}], nc:["REF.PIN"], ids:{REF:{prim,pins:{num:pinId}}}}
const errs = []; let nf = 0, nn = 0;
for (const f of A.flags) {
  const r = await eda.sch_SourcePrimitiveComponent.addNetFlag({ ...sid(A.page), type: f.type, net: f.net, x: f.x, y: f.y, rotation: f.rot });
  r.ok ? nf++ : errs.push('flag ' + f.net + ' ' + JSON.stringify(r.error));
}
for (const k of A.nc) {
  const [ref, pin] = k.split('.'), p = A.ids[ref];
  const r = await eda.sch_SourcePin.setNoConnect({ ...sid(A.page), primitiveId: p.prim, pinId: p.pins[pin], noConnect: true });
  r.ok ? nn++ : errs.push('nc ' + k + ' ' + JSON.stringify(r.error));
}
await settle();
return { page: A.page, flags: nf, nc: nn, errs };
