# KiCad connector: what works and what misleads

Tried end to end on 2026-12-25 with KiCad 10.0.6 and KiCAD-MCP-Server 2.7.0, on a
USB-C, LDO and LED board with 9 parts and 2 layers. Items marked *untried* were not.
Tools come from the MCP server `kicad`; Claude Code names them `mcp__kicad__*`, other
agents may name them differently. If they are not in the session, say so and ask the
user to connect them; do not hand-edit board files as text.

~~~bash
K=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
S=~/.claude/skills/pcb-from-scratch/scripts
~~~

When the connector and `kicad-cli` disagree, believe `kicad-cli`. Close the project
in the KiCad app while the connector edits its files.

## Schematic

1. `create_project`, then `batch_list_symbol_pins` for real pin positions.
2. `batch_add_components` with power symbols and PWR_FLAG, on a 2.54 mm grid.
3. `add_schematic_wire` between pins. `batch_add_and_connect` also gives a correct
   netlist, but in the trial its labels sat on top of the symbols.
4. End a wire at every pin it should join. A wire that only passed over a pin did
   not connect to it; give that pin as a waypoint.
5. Name the nets you will route, `batch_add_no_connects` for unused pins, then
   `autoplace_schematic_fields`.
6. `run_erc`, `generate_netlist`, `get_schematic_view`. All three must be good. ERC
   reported 0 while the drawing was unreadable. ERC positions are in units of
   100 mm: (0.81, 0.69) is (81, 69) mm.

## Board from schematic

`create_board_from_schematic` reports success with wrong nets: unnamed nets and
some labels are lost, and VBUS became "PWR_FLAG". Always follow it with:

~~~bash
python3 $S/sync_nets.py BOARD.kicad_sch BOARD.kicad_pcb           # before any routing
python3 $S/sync_nets.py BOARD.kicad_sch BOARD.kicad_pcb --check   # any time, read-only
~~~

Open the project in the connector again afterwards, because the file changed on
disk. Once tracks exist the script changes nothing; use Tools > Update PCB from
Schematic in KiCad.

## Rules, outline, placement

- `set_design_rules` with the fab's limits, then `create_netclass` with its nets. Its
  "in-memory" warning is expected; the class is saved in the project file.
- `add_board_outline`, then `batch_move_components`, then `check_courtyard_overlaps`.
- An edge connector sits by the "PCB Edge" line in its footprint, so its courtyard
  goes past the outline and is reported. That is correct for it and only for it.

## Routing

See [manual-routing.md](manual-routing.md). Tool behaviour to expect:

- `route_trace` reported success for a trace across other nets' pads and for a net
  that does not exist (saved with no net).
- `add_via` always made 0.6/0.3 mm vias, ignoring the net class. For another size,
  ask the user to change it in KiCad.
- A GND via placed on a 3V3 pad was saved as 3V3, and DRC then gave only a "via
  dangling" warning. Read warnings, not just errors.
- `add_copper_pour` creates the zone but does not fill it.

## DRC

~~~bash
$K pcb drc --refill-zones --schematic-parity --format json -o drc.json BOARD.kicad_pcb
~~~

This leaves the board file alone. Read `violations`, `unconnected_items` and
`schematic_parity`. Parity type `footprint_symbol_field_mismatch` is only text;
`net_conflict` and missing or extra footprints are real errors.

## Release

The same trial board exported **no ground copper at all** when its zones had not
been filled and saved, and nothing warned about it. So fill, check and export in one
chain that stops on an error. `--save-board` writes the board: if layout belongs to
the user, ask them to press B and save in KiCad, and leave out both zone options.

~~~bash
mkdir -p fab && $K pcb drc --refill-zones --save-board --schematic-parity \
    --severity-error --exit-code-violations --format json -o fab/drc.json BOARD.kicad_pcb \
 && $K pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts \
      -o fab/ BOARD.kicad_pcb \
 && $K pcb export drill -o fab/ BOARD.kicad_pcb \
 && $K pcb export pos --format csv --units mm --side both -o fab/pos.csv BOARD.kicad_pcb \
 && $K sch export bom -o fab/bom.csv BOARD.kicad_sch \
 && $K pcb render --side top -o fab/top.png BOARD.kicad_pcb \
 && $K pcb render --side bottom -o fab/bottom.png BOARD.kicad_pcb
grep -c G36 fab/*Cu.g*    # 0 on a layer that should have a pour = the pour is missing
~~~

For more than two layers, add the inner ones to `--layers`. Look at the renders, and
at the Gerbers in a viewer, before calling the package ready. The position and BOM
files have KiCad's column names; kicad-happy:jlcpcb covers the fab's format and part
rotations.
