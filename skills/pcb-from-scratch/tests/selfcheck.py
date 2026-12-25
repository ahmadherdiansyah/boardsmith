#!/usr/bin/env python3
"""Self-check for pcbflow.py. Needs no KiCad. Exit 0 = pass."""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FLOW = os.path.join(HERE, "..", "scripts", "pcbflow.py")
fails = []


def run(cmd, body=None, files=()):
    with tempfile.TemporaryDirectory() as d:
        if body is not None:
            open(os.path.join(d, "design.toml"), "w").write(body)
        for name, text in files:
            open(os.path.join(d, name), "w").write(text)
        r = subprocess.run([sys.executable, FLOW, cmd, d], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


def check(name, got, code, *words, absent=()):
    rc, out = got
    if rc != code or any(w not in out for w in words) or any(w in out for w in absent):
        fails.append(name)
        print(f"FAIL {name}: exit {rc} (want {code}), want {words}, not {absent}\n{out}")


TREE = """
[[rail]]
name = "VBUS"
kind = "source"
volts = 5.0
limit_ma = 500
source = "USB 2.0"
[[rail]]
name = "3V3"
kind = "buck"
from = "VBUS"
volts = 3.3
efficiency = 0.9
limit_ma = 600
source = "ds p.1"
[[rail]]
name = "1V8"
kind = "ldo"
from = "3V3"
volts = 1.8
limit_ma = 200
source = "ds p.2"
[[load]]
name = "core"
rail = "1V8"
max_ma = 100
source = "ds p.3"
[[load]]
name = "radio"
rail = "3V3"
max_ma = 200
source = "ds p.4"
"""
# 1V8: 100 mA; LDO input 100 mA, loss 150 mW. 3V3: 300 mA. Buck input 3.3*300/(5*0.9) = 220 mA, loss 110 mW.
check("cascade sums to the source", run("power", TREE), 0, "300.0", "220.0", "150 mW", "110 mW",
      absent=("UNVERIFIED",))
check("over limit", run("power", TREE.replace("max_ma = 200", "max_ma = 550")), 1, "OVER LIMIT", "3V3")
check("load without source", run("power", TREE.replace('source = "ds p.4"', 'source = ""')), 0, "UNVERIFIED", "radio")
check("rail without source", run("power", TREE.replace('source = "ds p.1"', "")), 0, "UNVERIFIED", "3V3")
check("rail without limit", run("power", TREE.replace("limit_ma = 600\n", "")), 0, "no limit", "3V3")
check("unknown parent", run("power", TREE.replace('from = "VBUS"', 'from = "VBAT"')), 2, "VBAT")
check("loop", run("power", TREE.replace('from = "VBUS"', 'from = "1V8"')), 2, "loop")
check("unknown load rail", run("power", TREE.replace('rail = "1V8"', 'rail = "2V5"')), 2, "2V5")
check("buck without efficiency", run("power", TREE.replace("efficiency = 0.9\n", "")), 2, "efficiency")
check("percent efficiency", run("power", TREE.replace("efficiency = 0.9", "efficiency = 90")), 2, "efficiency")
check("LDO cannot step up", run("power", TREE.replace("volts = 1.8", "volts = 3.6")), 2, "1V8")
check("dropout", run("power", TREE.replace("volts = 1.8", "volts = 3.0\ndropout_v = 0.4")), 1, "DROPOUT", "1V8")
check("no rails", run("power", "[project]\nname='x'\n"), 2, "no [[rail]]")
check("broken file", run("power", "[[rail\n"), 2, "design.toml")


def stages(done, approved, router="claude"):
    return f'[project]\nname = "t"\nrouter = "{router}"\n' + "".join(
        f'[stage.{n}]\ndone = "{"2026-12-25" if n in done else ""}"\n'
        f'approved = "{"2026-12-25 oke" if n in approved else ""}"\n' for n in range(1, 9))


check("fresh project", run("status", stages((), ())), 0, "now: stage 1")
check("waiting for approval", run("status", stages((1, 2), ())), 0, "waiting for approval of stage 2")
check("work past a missing approval", run("status", stages((1, 2, 3), ())), 1, "stage 3", "stage 2 is not approved")
check("approval withdrawn later", run("status", stages((1, 2, 3, 4, 5), (2, 5))), 1, "stage 4 is not approved")
check("skipped stage", run("status", stages((1, 2, 4), (2, 4))), 1, "stage 3 is not done")
check("approved but not done", run("status", stages((1,), (2,))), 1, "stage 2 is approved but not done")
check("router not chosen", run("status", stages(range(1, 6), (2, 4, 5), "")), 1, "router")
check("autorouter refused", run("status", stages(range(1, 6), (2, 4, 5), "freerouting")), 1, "router")
CHECKS = ("pcb_judge", "kipi", "thermal", "mechanical", "test_access")


def checks(**change):
    out = ""
    for n in CHECKS:
        v = change.get(n, ("0 findings, report.md", ""))
        out += "" if v is None else f'[check.{n}]\nresult = "{v[0]}"\nskipped = "{v[1]}"\n'
    return out


ALL = stages(range(1, 9), (2, 4, 5, 7))
check("finished", run("status", ALL + checks()), 0, "all stages done")
check("checks never recorded", run("status", ALL), 1, "HOLD", "kipi", "mechanical", absent=("all stages done",))
check("one check forgotten", run("status", ALL + checks(kipi=None)), 1, "HOLD", "kipi", absent=("HOLD: stage 7 is done but check thermal",))
check("one check left blank", run("status", ALL + checks(kipi=(" ", ""))), 1, "HOLD", "kipi")
check("skip with a reason", run("status", ALL + checks(kipi=("", "one LED, 10 mA; user told 2026-12-25"))), 0, "skipped: one LED")
check("both result and skip", run("status", ALL + checks(kipi=("ok", "no time"))), 1, "HOLD", "kipi")
check("misspelt check", run("status", ALL + checks() + '[check.kippi]\nresult = "x"\n'), 1, "kippi")
check("checks not asked for before stage 7", run("status", stages(range(1, 7), (2, 4, 5))), 0, "now: stage 7", absent=("HOLD",))

sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import tomllib, pcbflow
r = pcbflow.review(tomllib.loads(stages((1, 2, 3), ())))
if [h["code"] for h in r["holds"]] != ["not_approved"] or r["now"] != {"code": "approve", "stage": 2} or not r["stages"][0]["done"]:
    fails.append("review"); print("FAIL review", r)
r = pcbflow.review(tomllib.loads(ALL + checks(kipi=None, thermal=("", "LED only"))))
if [(h["code"], h.get("check")) for h in r["holds"]] != [("check_missing", "kipi")] or r["checks"][2] != {"name": "thermal", "result": "", "skipped": "LED only"}:
    fails.append("review checks"); print("FAIL review checks", r)

check("clean folder", run("audit", "", [("a.kicad_pcb", "")]), 0, "no autorouter")
check("session file", run("audit", "", [("a.ses", "")]), 1, "a.ses")
check("dsn, upper case", run("audit", "", [("A.DSN", "")]), 1, "A.DSN")
check("KiCad's own custom rules are fine", run("audit", "", [("a.kicad_dru", ""), ("x.rules", "udev")]), 0)
check("freerouting rules", run("audit", "", [("a.rules", "(rules PCB a\n")]), 1, "a.rules")

with tempfile.TemporaryDirectory() as d:
    new = os.path.join(d, "proj")
    for want in (0, 2):  # the second run must refuse to overwrite
        r = subprocess.run([sys.executable, FLOW, "init", new], capture_output=True, text=True)
        if r.returncode != want:
            fails.append("init"); print("FAIL init", want, r.stdout, r.stderr)
    r = subprocess.run([sys.executable, FLOW, "status", new], capture_output=True, text=True)
    if r.returncode or "now: stage 1" not in r.stdout:
        fails.append("template status"); print("FAIL template status", r.stdout, r.stderr)

print("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}")
sys.exit(bool(fails))
