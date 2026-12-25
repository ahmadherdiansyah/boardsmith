# EasyEDA Pro: from checked schematic to release

Read when `cad = "easyeda"`. Needs the easyeda-pro-cli skill; the schematic itself comes from
easyeda-wired-schematic. Run once on a 4-layer, 107-part board with EasyEDA Pro 4.1.128.

~~~bash
CLI=~/.claude/skills/easyeda-pro-cli/scripts      # $CLI/inv.sh SCRIPT.js 'JSON' 110000
~~~

Copy the project folder before the first write of a session. If layout belongs to the user, stop after
step 1 and hand over the rest as instructions.

## Order of work

1. **Schematic proven**: `netlist.js`, then `cmpnet.py` says every net matches.
2. **Import into the board**: `eda.pcb_Document.importChanges(undefined, true)`, then save. New parts land
   outside the outline. Compare `pcb_state.js` with the netlist, part by part and pin by pin.
3. **Placement and tracks from files you keep**: one file with position and angle per part, one with every
   track corner and via chosen by hand. A script may draw them and check gaps. It must not choose a path.
4. **Draw**: write placement, then tracks and vias, then power areas; rebuild every pour
   (`rebuildCopperRegion()` on each item of `pcb_PrimitivePour.getAll()`); save.
5. **Close and reopen the board** before DRC. After a bulk redraw the check can still see the old copper.
6. **DRC you can trust**: `pcb_drc.js` with `short`, one test track laid across another net. `seesShort`
   must be true, and `findings` empty afterwards.
7. **Read back** with `pcb_state.js`: nets, positions and angles against the files of step 3.
8. **Look** at a picture of the board, then the stage 7 checks.
9. **Export**: `python3 $CLI/pcb_export.py OUTDIR --layers N`. It fails on a missing layer, pour or outline.

## Behaviour to expect

- Units are mil with y up; layers 1 top, 2 bottom, 15 and 16 the first two inner ones, 3 and 4 silkscreen, 11 outline.
- A re-added part has a new id. Find parts by designator, never by a stored id.
- `.epro2` lost the inner layers when another tool read it. Use the ODB++ file for kipi.
- ODB++ carries EasyEDA's default dielectric thicknesses, not the fab's. Set the fab's stackup in kipi.
- Two exports of the same board differ in their date and in a few pad sizes by micrometres. Compare the
  copper, not the file hash.
- BOM and CPL come as UTF-16 with tabs. Convert them for the fab, and take hand-soldered parts out of both.
- Part angles are EasyEDA's. Check pin 1 and polarity in the fab's preview.
