const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }
async function settle() { await eda.sch_SourceDocument.waitForPersistReady({ projectId: PID }); await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }); }

// args: {create:[names], rename:{old:new}} -> creates/renames pages, returns the page list.
// The project tree updates asynchronously: a rename right after a create returns false, and the page list stays
// stale for a moment, so retry with a pause and poll the list until the name shows up.
const pause = ms => new Promise(res => eda.sys_Timer.setTimeoutTimer('p' + Math.random(), ms, res));
async function rename(u, n) {
  for (let i = 0; i < 20; i++) { await eda.dmt_Project.waitForReady(); if (await eda.dmt_Schematic.modifySchematicPageName(u, n)) break; await pause(500); }
  for (let i = 0; i < 20; i++) { const s = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(x => x.uuid === SCH.uuid); if (s.page.some(q => q.uuid === u && q.name === n)) return true; await pause(500); }
  return false;
}
const out = {};
for (const [o, n] of Object.entries(A.rename || {})) {
  out['rename ' + o] = await rename(PAGEUUID[o], n);
}
for (const n of A.create || []) {
  if (PAGEUUID[n]) continue;
  const u = await eda.dmt_Schematic.createSchematicPage(SCH.uuid);
  out['create ' + n] = !!u && await rename(u, n);
}
out.pages = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => s.uuid === SCH.uuid).page.map(p => p.name);
return out;
