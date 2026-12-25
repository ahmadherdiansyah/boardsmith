#!/usr/bin/env python3
"""Make every pad on a KiCad board carry the net its schematic gives it.

The KiCad connector's schematic-to-board step matches nets with its own parser: unnamed nets, labels in
the middle of a wire and PWR_FLAG are read wrongly, and it still reports success. This takes the nets from
kicad-cli's own netlist instead, then proves the result with DRC's schematic parity.

    sync_nets.py SCHEMATIC BOARD            fix pad nets on an unrouted board, then verify
    sync_nets.py SCHEMATIC BOARD --check    verify only, write nothing

Exit 0 = board matches the schematic, 1 = it does not, 2 = could not run.
"""
import json, os, shutil, subprocess, sys, tempfile
import xml.etree.ElementTree as ET

APP = "/Applications/KiCad/KiCad.app/Contents"
CLI = os.environ.get("KICAD_CLI") or shutil.which("kicad-cli") or f"{APP}/MacOS/kicad-cli"
PY = os.environ.get("KICAD_PYTHON") or f"{APP}/Frameworks/Python.framework/Versions/Current/bin/python3"
# Parity findings that mean the copper would be wrong. Field and description differences are cosmetic.
FATAL = {"net_conflict", "missing_footprint", "extra_footprint", "duplicate_footprints"}


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(2)


def netlist(sch, tmp):
    out = os.path.join(tmp, "netlist.xml")
    r = subprocess.run([CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", out, sch],
                       capture_output=True, text=True)
    if r.returncode or not os.path.exists(out):
        die(f"kicad-cli could not read the schematic: {(r.stderr or r.stdout).strip()}")
    root = ET.parse(out).getroot()
    pads = {}
    for net in root.iter("net"):
        for node in net.iter("node"):
            pads.setdefault(node.get("ref"), {})[node.get("pin")] = net.get("name")
    return [c.get("ref") for c in root.iter("comp")], pads


WORKER = r"""
import json, sys, pcbnew
path, job = sys.argv[1], json.load(open(sys.argv[2]))
board = pcbnew.LoadBoard(path)
out = {"tracks": len(list(board.GetTracks())), "changed": [], "missing": []}
fps = {f.GetReference(): f for f in board.GetFootprints()}
out["missing"] = [r for r in job["refs"] if r not in fps]
if not out["tracks"]:
    nets = {}
    def net(name):
        if name not in nets:
            n = board.FindNet(name)
            if n is None:
                n = pcbnew.NETINFO_ITEM(board, name)
                board.Add(n)
            nets[name] = n
        return nets[name]
    for ref, fp in fps.items():
        want = job["pads"].get(ref, {})
        for pad in fp.Pads():
            name = want.get(pad.GetNumber(), "")
            if pad.GetNetname() != name:
                out["changed"].append([ref, pad.GetNumber(), pad.GetNetname(), name])
                pad.SetNet(net(name)) if name else pad.SetNetCode(0)
    if out["changed"]:
        pcbnew.SaveBoard(path, board)
json.dump(out, open(sys.argv[3], "w"))
"""


def fix(board, refs, pads, tmp):
    job, res, src = (os.path.join(tmp, n) for n in ("job.json", "res.json", "worker.py"))
    json.dump({"refs": refs, "pads": pads}, open(job, "w"))
    open(src, "w").write(WORKER)
    r = subprocess.run([PY, src, board, job, res], capture_output=True, text=True)
    if r.returncode or not os.path.exists(res):
        die(f"KiCad's Python could not edit the board: {(r.stderr or r.stdout).strip()[-400:]}")
    return json.load(open(res))


def parity(board, tmp):
    out = os.path.join(tmp, "drc.json")
    r = subprocess.run([CLI, "pcb", "drc", "--schematic-parity", "--format", "json", "-o", out, board],
                       capture_output=True, text=True)
    if not os.path.exists(out):
        die(f"DRC did not run: {(r.stderr or r.stdout).strip()}")
    return [x for x in json.load(open(out)).get("schematic_parity", []) if x["type"] in FATAL]


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2 or set(argv) - set(args) - {"--check"}:
        die("usage: sync_nets.py SCHEMATIC BOARD [--check]")
    sch, board = map(os.path.abspath, args)
    for p in (sch, board):
        if not os.path.exists(p):
            die(f"no such file: {p}")
    if os.path.splitext(sch)[0] != os.path.splitext(board)[0]:
        die("schematic and board must share a name and folder, or KiCad cannot compare them")
    with tempfile.TemporaryDirectory() as tmp:
        refs, pads = netlist(sch, tmp)
        if "--check" not in argv:
            got = fix(board, refs, pads, tmp)
            if got["missing"]:
                print("not on the board: " + ", ".join(got["missing"]))
            if got["tracks"]:
                print("board already has tracks: nothing changed. After routing starts, update it in KiCad "
                      "(Tools > Update PCB from Schematic) so the copper follows.")
            for ref, pad, old, new in got["changed"]:
                print(f"  {ref}.{pad}: {old or '(none)'} -> {new or '(none)'}")
            print(f"{len(got['changed'])} pad(s) changed")
        bad = parity(board, tmp)
    for x in bad:
        print(f"MISMATCH {x['type']}: {x['description']} {[i['description'] for i in x['items']]}")
    print("board matches the schematic" if not bad else f"FAILED: {len(bad)} mismatch(es)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
