#!/usr/bin/env python3
"""Self-check for bringup_plan.py. Needs no KiCad. Exit 0 = pass."""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLAN = os.path.join(HERE, "..", "scripts", "bringup_plan.py")
fails = []


def run(body):
    with tempfile.TemporaryDirectory() as d:
        rails, out = os.path.join(d, "r.yaml"), os.path.join(d, "p.md")
        open(rails, "w").write(body)
        r = subprocess.run([sys.executable, PLAN, "--rails", rails, "--out", out], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr + (open(out).read() if os.path.exists(out) else "")


def step(text, name):
    """The power-up step of one rail."""
    part = text.split("## 3.")[-1].split("## 4.")[0]
    return next((s for s in part.split("\n\n")[1].replace("\n   ", " ").splitlines() if f"**{name}**" in s), "")


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", detail)


def rail(name, volts, seq, extra):
    return (f"  - name: {name}\n    net: {name}\n    voltage: {volts}\n    tolerance_v: 0.1\n"
            f"    max_current_a: 0.5\n    sequence: {seq}\n    test_point: TP{seq}\n{extra}")


HEAD = "board: t\nrails:\n"
VIN = rail("5V", 5.0, 1, "    supply: external\n    source: bench supply\n")

rc, t = run(HEAD + VIN + rail("3V3", 3.3, 2, "    supply: onboard\n    source: U2\n    enable: drive EN high\n"))
s = step(t, "3V3")
check("external rail is set on the supply", "set 5.00 V" in step(t, "5V"), step(t, "5V"))
check("onboard rail is never fed", rc == 0 and "do not connect a supply" in s.lower() and "set 3.30 V" not in s, s)
check("onboard rail is still measured", "3.20-3.40 V" in s and "TP2" in s, s)
check("onboard rail says how to enable it", "drive EN high" in s, s)
row = next((l for l in t.splitlines() if l.startswith("| 2 | 3V3")), "")
check("no bench current limit for an onboard rail", "0.60 A" not in row, row)

rc, t = run(HEAD + VIN + rail("3V3", 3.3, 2, "    source: LDO from 5V\n"))
check("a regulator named in source counts as onboard", "do not connect a supply" in step(t, "3V3").lower(), step(t, "3V3"))
rc, t = run(HEAD + VIN + rail("3V3", 3.3, 2, ""))
check("unknown origin is a blocker, not a guess", rc == 1 and "supply" in t.split("## 1.")[0].split("BLOCKERS")[-1], (rc, t[:400]))
rc, t = run(HEAD + VIN + rail("3V3", 3.3, 2, "    supply: maybe\n"))
check("bad supply value", rc == 1 and "maybe" in t, (rc, t[:300]))
rc, t = run(open(os.path.join(HERE, "..", "examples", "rails.example.yaml")).read())
check("example file", rc == 0 and "do not connect a supply" in step(t, "3V3").lower() and "set 7.40 V" in step(t, "VBAT"), (rc, t[:300]))

print("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}")
sys.exit(bool(fails))
