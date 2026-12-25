#!/usr/bin/env python3
"""Self-check for pcb_export.py's file checks. Needs no EasyEDA. Exit 0 = pass."""
import io, os, sys, tempfile, zipfile, base64
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.dont_write_bytecode = True
import pcb_export as x

fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", detail)


def gerbers(**layers):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for ext, text in layers.items():
            z.writestr("Gerber_X." + ext, text)
    return b.getvalue()


POUR, LINE = "G36*\nX0Y0D02*\nG37*\n", "X0Y0D02*\nX1Y1D01*\n"
good = gerbers(GTL=POUR, G1=POUR, G2=POUR, GBL=POUR, GKO=LINE)
check("4 layers", x.gerber_problems(good, 4) == [], x.gerber_problems(good, 4))
check("missing inner layer", any("G2" in p for p in x.gerber_problems(gerbers(GTL=POUR, G1=POUR, GBL=POUR, GKO=LINE), 4)))
check("layer without a pour", any("G1" in p for p in x.gerber_problems(gerbers(GTL=POUR, G1=LINE, G2=POUR, GBL=POUR, GKO=LINE), 4)))
check("no outline", any("GKO" in p for p in x.gerber_problems(gerbers(GTL=POUR, GBL=POUR), 2)))
with tempfile.TemporaryDirectory() as d:
    names = x.write({"gerber": base64.b64encode(good).decode(), "bom": None}, d)
    check("files written, missing ones named", os.listdir(d) == ["gerber.zip"] and names == (["gerber.zip"], ["bom"]), names)
print("ok (file checks only; the export itself needs an open EasyEDA project)" if not fails else f"{len(fails)} failed")
sys.exit(bool(fails))
