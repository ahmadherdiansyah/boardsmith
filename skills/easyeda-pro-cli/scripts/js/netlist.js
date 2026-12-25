const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {page?} -> Protel2 netlist text of the whole schematic (opens a page first so the netlist is fresh)
await openPage(A.page || SCH.page[0].name);
const c = await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });
if (!c.ok) throw new Error('not consistent ' + JSON.stringify(c));
return await eda.sch_Netlist.getNetlist('Protel2');
