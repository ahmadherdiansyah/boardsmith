# Routing by hand

By hand means someone chose every corner and every via. A tool may draw the
segment; it may not decide where it goes.

| Allowed | Condition |
|---|---|
| `route_trace`, `route_arc_trace` | you give both ends |
| `add_via` | you give the position |
| `route_pad_to_pad` | both pads on the same layer and the straight line is clear; otherwise it picks the via position itself |
| `copy_routing_pattern` | the source was routed by hand; check the copy with DRC |
| `add_copper_pour` | power and ground areas |
| `route_differential_pair` | not tried yet; draw both traces with `route_trace` |

Anything that finds a path is forbidden. The list is in SKILL.md.

## When the agent routes

1. **Print the pads.** Use `get_pads` for real positions, sizes and nets. Do not
   work from the drawing or from memory.
2. **Fix crossings by moving parts first.** In the trial, swapping two resistors
   removed a crossing that would otherwise have cost two vias.
3. **Plan before drawing.** For each net write the layer, width, corner points and
   vias, with the reason. Work out the clearance to each neighbour on the way.
4. **Order:** switching loops and decoupling, then RF and high-speed pairs, then
   power, then sensitive analog, then the rest. Ground pour and its vias last.
5. **Widths have a source:** current for power, stackup-impedance for controlled
   impedance, the fab's limits for the rest.
6. **One net group at a time.** Save, run DRC, fix, then start the next group. The
   connector accepts shorts and unknown nets as "success"; only DRC shows them.
7. **Look at the picture** after each group. DRC does not see a cut ground plane,
   a long return path or a capacitor far from its pin.

If a net does not fit, stop and name what blocks it, then move a part, change a
layer or ask. Do not loosen a design rule to make DRC pass.

## When the user routes

Hand over, in this order:

- the critical nets: order, layer, width, and what to keep away from them;
- current loops to keep small, and parts that must not move;
- ground vias and places where the plane must stay whole;
- the design rules already set in the project.

When the board comes back, run DRC with parity, then stage 7. Report problems with
their location. Do not fix the user's copper unless asked.
