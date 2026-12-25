// args: {pcb?} -> {gerber, bom, cpl, odb} as base64. Called by pcb_export.py. Changes nothing on the board.
const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const all = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = A.pcb ? all.find(p => p.name === A.pcb) : all.length === 1 ? all[0] : null;
if (!pcb) throw new Error("name one PCB in args.pcb: " + all.map(p => p.name).join(", "));
const tab = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab, 60000);
const b64 = async f => { if (!f) return null; const b = new Uint8Array(await f.arrayBuffer()); let s = "";
  for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode(...b.subarray(i, i + 8192)); return btoa(s); };
const M = eda.pcb_ManufactureData;
return { gerber: await b64(await M.getGerberFile("gerber", false)), bom: await b64(await M.getBomFile("bom", "csv")),
  cpl: await b64(await M.getPickAndPlaceFile("cpl", "csv", "mm")), odb: await b64(await M.getOpenDatabaseDoublePlusFile("odb")) };
