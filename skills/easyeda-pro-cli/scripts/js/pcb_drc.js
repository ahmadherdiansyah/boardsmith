// args: {pcb?, short?: {net, layer, line: [x1,y1,x2,y2]}} -> {findings: {path: count}, withShort?, seesShort?}
// short: draws one 10 mil track across another net, runs DRC, deletes it, runs DRC again. If seesShort is false the
// DRC is not looking at the board you think, and a clean result means nothing. This WRITES to the board for a moment,
// so use it only where you may edit the layout. Coordinates in mil.
const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const all = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = A.pcb ? all.find(p => p.name === A.pcb) : all.length === 1 ? all[0] : null;
if (!pcb) throw new Error("name one PCB in args.pcb: " + all.map(p => p.name).join(", "));
const tab = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab, 60000);
const run = async () => { const n = {}; const walk = (x, p) => { if (x && x.list) x.list.forEach(m => walk(m, p + "/" + (x.name || x.title || ""))); else n[p] = (n[p] || 0) + 1; };
  (await eda.pcb_Drc.check(true, false, true)).forEach(x => walk(x, "")); return n; };
const total = n => Object.values(n).reduce((a, b) => a + b, 0);
const o = {};
if (A.short) {
  const t = await eda.pcb_PrimitiveLine.create(A.short.net, A.short.layer, ...A.short.line, 10, false);
  if (!t) throw new Error("could not draw the test track");
  try { o.withShort = await run(); } finally { await eda.pcb_PrimitiveLine.delete([t.getState_PrimitiveId()]); }
}
o.findings = await run();
if (A.short) o.seesShort = total(o.withShort) > total(o.findings);
return o;
