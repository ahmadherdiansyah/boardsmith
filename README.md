# boardsmith

Claude Code skills for designing, checking and releasing printed circuit boards.

Start with "design a PCB for X" and `pcb-from-scratch` guides the work from
requirements to an order-ready package, calling the other skills along the way.
Each skill also works on its own, for example to review a finished layout or
plan a first power-up.

## Principles

- **No autorouter.** Every trace is routed by hand, by you or by Claude.
- **No number without a source.** Values come from a datasheet, a calculation or
  a measurement, or are marked unverified.
- **You approve the big decisions.** `pcb-from-scratch` stops at four gates, and
  only you place the order.
- **Success messages are not proof.** Results are checked with ERC, DRC and a
  rendered image.

## Skills

| Stage | Skill | What it does |
|---|---|---|
| Design | [pcb-from-scratch](skills/pcb-from-scratch/SKILL.md) | Runs the whole flow, from idea to release |
| | [pcb-dashboard](skills/pcb-dashboard/SKILL.md) | Local web page with progress, reports, files and datasheet search; view only |
| | [easyeda-pro-cli](skills/easyeda-pro-cli/SKILL.md) | Drives EasyEDA Pro from the terminal |
| | [easyeda-wired-schematic](skills/easyeda-wired-schematic/SKILL.md) | Draws readable EasyEDA schematics with real wires |
| Parts | [part-judge](skills/part-judge/SKILL.md) | Checks part choice, ratings and availability |
| | [datasheet-db](skills/datasheet-db/SKILL.md) | Searchable library of your datasheets; answers a question with the file and page, checks that a value is really on that page, and serves other agents over MCP |
| Calculate | [stackup-impedance](skills/stackup-impedance/SKILL.md) | Stackup and controlled impedance |
| | [thermal-design](skills/thermal-design/SKILL.md) | Junction temperature, copper area, thermal vias |
| | [kipi](skills/kipi/SKILL.md) | Power integrity with KiPI: IR drop, PDN, noise |
| Check | [pcb-judge](skills/pcb-judge/SKILL.md) | Reviews a layout before fabrication |
| | [mechanical-fit](skills/mechanical-fit/SKILL.md) | Enclosure fit and stack height |
| | [dft-testability](skills/dft-testability/SKILL.md) | Test points and test access |
| | [dfm-report-review](skills/dfm-report-review/SKILL.md) | Goes through the fab's DFM report |
| Release | [hardware-docs](skills/hardware-docs/SKILL.md) | Hardware documentation set |
| | [board-bringup](skills/board-bringup/SKILL.md) | First power-up plan |
| | [eco-change](skills/eco-change/SKILL.md) | Engineering changes after release |

## Install

```bash
git clone https://github.com/ahmadherdiansyah/boardsmith.git
python3 boardsmith/install.py
```

Then start a new Claude Code session. The skills go to `~/.claude/skills/`, where
they expect their own scripts.

To update:

```bash
git -C boardsmith pull
python3 boardsmith/install.py
```

A skill you edited, or already had under the same name, is left alone and listed.
`--replace NAME` takes the new version and keeps yours in `~/.claude/skills-backup/`.
If you installed v0.1.0 by copying, the changed skills are listed this way once.
`--check` shows what would happen without changing anything.

To see whether this computer has what each skill needs:

```bash
python3 ~/.claude/skills/pcb-from-scratch/scripts/doctor.py          # add --test to run the self-checks too
```

It only looks. For anything missing it says which skills are affected and how to fix it.

## Requirements

- Python 3.11 or newer
- For KiCad work: KiCad, plus
  [KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server) for
  `pcb-from-scratch`
- For EasyEDA work: EasyEDA Pro with its command line
- For `kipi`: KiPI, installed separately

Developed on macOS. Paths to KiCad and EasyEDA in the skills are the macOS ones.
`pcb-from-scratch` can also call the `lcsc` and `jlcpcb` skills from the
kicad-happy plugin, which is not included here.

## Status

The KiCad flow of `pcb-from-scratch` was run from schematic to Gerbers on one
small 2-layer board with KiCad 10.0.6. Its EasyEDA path was run from idea to
order files on one 4-layer, 107-part board; that board has not been built yet.
Differential pairs have not been tried.

These skills help you find mistakes. They do not replace an engineering review,
especially for mains voltage, batteries or RF compliance.

## Tests

The tests that need no CAD program also run on GitHub, on Linux and macOS.

```bash
python3 tests/test_install.py
python3 skills/pcb-from-scratch/tests/test_doctor.py
for s in pcb-from-scratch eco-change mechanical-fit stackup-impedance thermal-design \
         board-bringup easyeda-pro-cli kipi pcb-dashboard datasheet-db; do
  python3 skills/$s/tests/selfcheck.py || echo "FAILED: $s"
done
python3 skills/pcb-dashboard/tests/sheets_check.py
python3 skills/datasheet-db/tests/check_test.py
# pcb-judge needs KiCad's own Python:
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
  skills/pcb-judge/tests/run_selfcheck.py
```

## License

[MIT](LICENSE)
