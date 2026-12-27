#!/usr/bin/env python3
"""boardsmith: the skills' own programs under one name.

    boardsmith doctor [--test] [--json]        is this computer ready for each skill?
    boardsmith dashboard [FOLDER] [--lang id]  projects and datasheets in a local web page
    boardsmith init [FOLDER]                   start a project: makes design.toml
    boardsmith status [FOLDER]                 where a project stands and what it waits for
    boardsmith power [FOLDER]                  check the power budget
    boardsmith audit [FOLDER]                  look for files left by an autorouter
    boardsmith datasheet ask "QUESTION"        search the datasheet library; also page, check, facts, show, ...

FOLDER is this folder when left out. For all options of one command: boardsmith COMMAND --help
Designing and reviewing a board is done by asking your AI agent, not with this command.
"""
import os, sys

SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
FLOW = ("init", "status", "power", "audit")
OTHER = {"doctor": "pcb-from-scratch/scripts/doctor.py", "dashboard": "pcb-dashboard/scripts/dashboard.py", "datasheet": "datasheet-db/scripts/dsdb.py"}


def main():
    name, rest = (sys.argv[1:2] or ["help"])[0], sys.argv[2:]
    if name in ("help", "-h", "--help"):
        print(__doc__.strip())
        return 0
    if name in FLOW:
        path, rest = "pcb-from-scratch/scripts/pcbflow.py", [name, *(rest or ["."])]
    elif name in OTHER:
        path = OTHER[name]
    else:
        print(f"error: no command {name}; there are: {', '.join((*OTHER, *FLOW))}", file=sys.stderr)
        return 2
    path = os.path.join(SKILLS, *path.split("/"))
    if not os.path.isfile(path):
        print(f"error: {path} is not installed; run install.py", file=sys.stderr)
        return 2
    if os.name == "nt":  # exec does not wait there
        import subprocess
        return subprocess.call([sys.executable, path, *rest])
    os.execv(sys.executable, [sys.executable, path, *rest])


if __name__ == "__main__":
    sys.exit(main())
