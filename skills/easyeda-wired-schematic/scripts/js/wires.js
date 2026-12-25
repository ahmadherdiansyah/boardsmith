const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }
async function settle() { await eda.sch_SourceDocument.waitForPersistReady({ projectId: PID }); await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }); }

// args: {page, wires:[{net, pts:[[x,y],...], name}]} -> removes the page's wires, adds every wire WITH its net (wires
// without a net that touch named ones ended up as separate $nets), then hides the name on every wire not marked `name`.
await openPage(A.page);
const errs = []; let removed = 0, added = 0, shown = 0, hidden = 0;
for (const w of await eda.sch_PrimitiveWire.getAll()) { const r = await eda.sch_SourcePrimitiveWire.remove({ ...sid(A.page), primitiveId: w.getState_PrimitiveId() }); if (r.ok) removed++; }
for (const w of A.wires) {
  const r = await eda.sch_SourcePrimitiveWire.add({ ...sid(A.page), line: w.pts, net: w.net });
  r.ok ? added++ : errs.push('wire ' + w.net + ' ' + JSON.stringify(r.error));
}
await settle(); await openPage(A.page);
const key = l => JSON.stringify(l);
const show = new Set(A.wires.filter(w => w.name).flatMap(w => [key(w.pts.flat()), key([...w.pts].reverse().flat())]));
for (const w of await eda.sch_PrimitiveWire.getAll()) {
  let line = w.getState_Line(); line = Array.isArray(line[0]) ? line.flat(2) : line;
  const pts = []; for (let i = 0; i < line.length; i += 2) { const p = [line[i], line[i + 1]]; const l = pts[pts.length - 1]; if (!l || l[0] !== p[0] || l[1] !== p[1]) pts.push(p); }
  const vis = show.has(key(pts.flat()));
  const ids = await eda.sch_PrimitiveAttribute.getAllPrimitiveId(w.getState_PrimitiveId());
  for (const a of await eda.sch_PrimitiveAttribute.get(ids)) {
    if (a.getState_Key() !== 'Name') continue;
    if (a.getState_ValueVisible() !== vis && !(await eda.sch_PrimitiveAttribute.modify(a.getState_PrimitiveId(), { valueVisible: vis }))) errs.push('visibility');
    vis ? shown++ : hidden++;
  }
}
await openPage(A.page);
const saved = await eda.sch_Document.save();    // save() writes only the active page
return { page: A.page, removed, added, shown, hidden, wantShown: show.size / 2, saved, errs };
