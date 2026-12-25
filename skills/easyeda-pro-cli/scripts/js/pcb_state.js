// args: {pcb?} -> {REF: {x, y, r, layer, pins: [[number, x, y, net], ...]}} in mil, y up. Read-only.
// Compare the nets with the schematic's netlist, and the positions with your plan.
const A = (typeof __CLI__ !== "undefined" && __CLI__.args) || {};
const all = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = A.pcb ? all.find(p => p.name === A.pcb) : all.length === 1 ? all[0] : null;
if (!pcb) throw new Error("name one PCB in args.pcb: " + all.map(p => p.name).join(", "));
const tab = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab, 60000);
const out = {};
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  out[c.getState_Designator()] = { x: c.getState_X(), y: c.getState_Y(), r: c.getState_Rotation(), layer: c.getState_Layer(),
    pins: pins.map(q => [q.getState_PadNumber(), q.getState_X(), q.getState_Y(), q.getState_Net()]) };
}
return out;
