const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const PID = A.projectId || (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const SCH = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => !A.schematic || s.name === A.schematic);
const PAGEUUID = Object.fromEntries(SCH.page.map(p => [p.name, p.uuid]));
const sid = page => ({ projectId: PID, schematicName: SCH.name, pageName: page });
async function openPage(page) { const t = await eda.dmt_EditorControl.openDocument(PAGEUUID[page] || page); if (!t || !(await eda.dmt_EditorControl.waitForDocumentReady(t, 60000))) throw new Error("open failed " + page); return t; }

// args: {page, out:"/abs/path.png"} -> writes a PNG of one page (Black on White)
await openPage(A.page);
const c = await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });
if (!c.ok) throw new Error('not consistent');
const FS = eda.sys_FileSystem, dir = A.out.replace(/[^/]+$/, '');
if (!(await FS.existsPathInFileSystem(dir))) await FS.createDirectoryInFileSystem(dir);
if (await FS.existsPathInFileSystem(A.out)) await FS.deleteFileInFileSystem(A.out);
const f = await eda.sch_ManufactureData.getExportDocumentFile('page', 'PNG', { theme: 'Black on White', exportWithinFrameOnly: false }, 'Current Schematic Page');
if (!f || !(await FS.saveFileToFileSystem(A.out, f))) throw new Error('export failed');
return { out: A.out, size: f.size };
