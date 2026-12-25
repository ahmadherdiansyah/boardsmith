const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {} -> project uuid/name, schematics and their pages (name -> uuid)
return { projectId: PID, project: (await eda.dmt_Project.getCurrentProjectInfo()).friendlyName,
  schematics: (await eda.dmt_Schematic.getAllSchematicsInfo()).map(s => ({ name: s.name, uuid: s.uuid, pages: s.page.map(p => [p.name, p.uuid]) })) };
