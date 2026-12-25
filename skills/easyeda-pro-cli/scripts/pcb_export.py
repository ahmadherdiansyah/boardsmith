#!/usr/bin/env python3
"""Export gerber.zip, bom.csv, cpl.csv and odb.tgz from the PCB in the open EasyEDA project, and check the Gerbers.

    pcb_export.py OUTDIR --layers 4 [--pcb PCB1]

Exit 1 = a layer, its pour or the outline is missing. BOM and CPL are UTF-16, tab separated, as EasyEDA writes them.
odb.tgz is the file for KiPI: a .epro2 export came out with two copper layers for a four-layer board.
"""
import argparse, base64, io, json, os, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = {"gerber": "gerber.zip", "bom": "bom.csv", "cpl": "cpl.csv", "odb": "odb.tgz"}


def gerber_problems(data, layers, no_pour=()):
    z = zipfile.ZipFile(io.BytesIO(data))
    text = {n.rsplit(".", 1)[-1].upper(): z.read(n) for n in z.namelist()}
    out = []
    for e in ["GTL", *[f"G{i}" for i in range(1, layers - 1)], "GBL"]:
        if e not in text:
            out.append(f"{e}: copper layer missing")
        elif b"G36" not in text[e] and e not in no_pour:
            out.append(f"{e}: no filled copper; rebuild the pours, or pass --no-pour {e} if it has none")
    if "GKO" not in text:
        out.append("GKO: no board outline")
    return out


def write(value, folder):
    done, missing = [], []
    for key, b in value.items():
        if not b:
            missing.append(key); continue
        with open(os.path.join(folder, FILES[key]), "wb") as f:
            f.write(base64.b64decode(b))
        done.append(FILES[key])
    return done, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out"); ap.add_argument("--layers", type=int, required=True); ap.add_argument("--pcb")
    ap.add_argument("--no-pour", action="append", default=[], metavar="GTL")
    a = ap.parse_args()
    r = subprocess.run([os.path.join(HERE, "inv.sh"), os.path.join(HERE, "js", "pcb_export.js"),
                        json.dumps({"pcb": a.pcb} if a.pcb else {}), "110000"], capture_output=True, text=True)
    try:
        v = json.loads(r.stdout)
        assert v["ok"]
    except (ValueError, KeyError, AssertionError):
        sys.exit("export failed: " + (r.stdout[:400] or r.stderr[:400]))
    os.makedirs(a.out, exist_ok=True)
    done, missing = write(v["value"], a.out)
    print("wrote", ", ".join(done))
    bad = [m + ": EasyEDA returned nothing" for m in missing]
    if "gerber.zip" in done:
        bad += gerber_problems(base64.b64decode(v["value"]["gerber"]), a.layers, a.no_pour)
    print("\n".join("FAIL " + b for b in bad) or "Gerber layers, pours and outline present")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
