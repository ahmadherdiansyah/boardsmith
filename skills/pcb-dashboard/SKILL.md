---
name: pcb-dashboard
description: Show pcb-from-scratch projects in a local web page - stages and approvals, what waits for the user, the five checks, layout findings on the board, KiPI voltage and temperature, decisions and files. Use when asked to see a PCB project's progress, status or reports in a browser, "lihat progres PCB", "buka dashboard", "tampilkan laporan papan", "web interface", or to follow a board while it is being designed. View only; it changes no project file.
---

# PCB dashboard

~~~bash
python3 ~/.claude/skills/pcb-dashboard/scripts/dashboard.py FOLDER [--lang id|en] [--port 8765] [--no-open]
~~~

FOLDER is one project, or a folder that holds several (searched five levels deep for `design.toml`). It prints
the address and keeps running, so start it in the background and give the user the address. Stop it by its own
process when the user is finished. The page follows file changes within a few seconds.

Needs Python 3.11 and the pcb-from-scratch skill in the folder beside this one.

## Where each part comes from

| Tab | Source |
|---|---|
| Overview | `design.toml`, judged by `pcbflow.py` (the same rules as `status`) |
| Checks | `[check.*]` in `design.toml`; newest pcb-judge JSON |
| Board | pcb-judge SVG with the same name as its JSON; pictures in `docs/`, `release/`, `fab/`, `analysis/` |
| KiPI | `solve.py dc|heat|ac ... --json analysis/kipi/NAME.result.json --report` (kipi skill): findings, maps, full 3D report |
| Decisions | `[[decision]]` in `design.toml` |
| Files | everything in the project except hidden files, links and older copies of the project |

An empty tab means that file was never written, not that the check passed. Write reports as JSON next to the
readable ones: `pcb_judge.py ... --json analysis/judge.json --svg analysis/judge.svg`.

## Limits

- **View only.** An approval is still given in the conversation, and recorded in `design.toml` by Claude.
- **This computer only.** It listens on 127.0.0.1 and has no login. Do not forward the port or put it behind a tunnel.
- **Out of date** marks a report or order file that is older than the board. Make it again; do not explain it away.
  The rule is `freshness()` in pcbflow.py, and `pcbflow.py status` prints the same as STALE. It needs the board file:
  `board` under `[project]`, else the board named in the pcb-judge report, else the only `.kicad_pcb` in the project.
- Results typed into `[check.*]` (mechanical, test access) carry no time. The page warns above them when any report is old.

`python3 tests/selfcheck.py` checks the reader and the server.
