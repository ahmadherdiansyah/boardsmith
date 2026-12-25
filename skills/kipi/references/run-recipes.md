# Running KiPI: recipes and troubleshooting

## Where things live

| What | Where |
|---|---|
| KiPI source / launcher | $KIPI_SRC (default ~/Downloads/KiPI); recipes written against v1.0.2 |
| KiPI's own environment | macOS ~/Library/Application Support/KiPI; Linux ~/.local/share/kipi; Windows %LOCALAPPDATA%\KiPI |
| Override environment | KIPI_HOME |
| Logs | logs folder next to the environment; the GUI also has a log pane |
| Setup file | <board-stem>.kipi-setup.yml next to the board (or snapshot) |
| Report | next to the board/snapshot; format from report_format |

## Standalone

~~~bash
cd "${KIPI_SRC:-~/Downloads/KiPI}"
python3 kipi_launcher.py                  # first run offers to install (about 254 MB)
python3 kipi_launcher.py BOARD.kicad_pcb  # open a board
python3 kipi_launcher.py --setup          # add/remove packages (PARDISO)
python3 kipi_launcher.py --repair         # reinstall
python3 kipi_launcher.py --reset          # delete the environment
~~~

Once the environment exists, the module entry point also works:

~~~bash
python3 -m kipi --snapshot BOARD.kipi.json.gz
python3 -m kipi BOARD.kipi.json.gz
python3 -m kipi --help
~~~

## KiCad plugin

1. Plugin and Content Manager -> install from the KiPI folder or the release
   zip (plugin.json is already present).
2. Open the PCB editor, click the KiPI toolbar button.
3. KiPI connects through the IPC API (kicad-python). "Load from KiCad" re-reads
   after an edit; "Refill zones" is a board write (see the guardrail).

macOS: KiCad's bundled Python is 3.9 and cannot run KiPI; the plugin hands off
to KiPI's own environment automatically.

## Snapshots

- GUI: Save snapshot... writes a .kipi.json.gz that opens without KiCad.
- CLI, with KiCad running and KIPI_HOST=plugin:
  KIPI_HOST=plugin python3 -m kipi --dump /tmp/board.kipi.json.gz
- Snapshots are self-contained (copper, stackup, pads, footprints); a setup
  next to the snapshot travels with it.

## ODB++ and HyperLynx

Keep the file next to the board with the same stem (Board.zip, Board.hyp);
KiPI shares the board's setup. ODB++ from EasyEDA is supported (the sample
CardTalkie snapshot came from odb++ easyeda-odb).

Check the layer count after every import (`solve.py snapshot --expect-layers N`): a
`.epro2` of a 4-layer board came in with two copper layers and no error. An ODB++ from
EasyEDA had all layers but default dielectric thicknesses; put in the fab's own.

## Report

Set html_report/report_format in the setup, or press Report in the GUI, to
write the HTML/PDF next to the board. The HTML is self-contained: summary
tables, per-rail 3D, voltage/current-density maps, temperature when thermal is
on, and a notes box.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "This Python does not have KiPI's packages" | use kipi_launcher.py, or --setup/--repair |
| Plugin opens then nothing | macOS Python 3.9 handoff; check the launcher log |
| Net/pin missing in the picker | the net is not ticked as a power net, or the snapshot is from another revision |
| Series link rejected | both nets must be selected power nets |
| Setup ignores an entry | ref/net/pin does not exist; run validate_setup.py --snapshot |
| Results look wrong near a plane | zone fill is stale; fill in KiCad deliberately (user action) or re-extract |
| Solve very slow | increase max_edge_mm, or install PARDISO on x86-64 |
| Error about "switcher" | VRM kind must be smps |
| Report not written | check report_format and write permission next to the board |

## Without the window

KiPI 1.0.2 documents no command line for solving, but its solvers are plain Python.
`scripts/solve.py` calls them with KiPI's own environment (`KIPI_PYTHON`, `KIPI_SRC`
override the paths). These are internals and can change with any KiPI release: run
`tests/selfcheck.py` after an update. The HTML report and the maps still need the window.
