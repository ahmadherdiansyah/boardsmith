#!/usr/bin/env python3
"""Self-check for thermal_calc.py against hand-computed values. Exit 0 = pass."""
import contextlib, io
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import thermal_calc as tc  # noqa: E402

fails = []
def check(name, got, want, rel=0.01):
    if got is None or abs(got - want) > rel * abs(want):
        fails.append("%s: got %s, want %.4g" % (name, got, want))

# TI AN-2020: A = 500 / (dT/P - theta_JC) cm^2.  2 W, 40 C, 5 C/W -> 500/15 = 33.3 cm^2
check("area", tc.board_area_cm2(2, 40, 5), 500 / 15)
if tc.board_area_cm2(2, 10, 5) is not None:
    fails.append("area: theta_JC alone exceeds the budget, expected None")

# Via: drilled 0.3 mm, 25 um plating, 1.6 mm long, k = 0.4 W/mm.K
# annulus = pi*(0.15^2 - 0.125^2) = 0.0215984 mm^2 -> R = 1.6/(0.4*0.0215984) = 185.2 C/W
check("via", tc.thermal_via_c(1.6, 0.3, 0.025), 1.6 / (0.4 * math.pi * (0.15**2 - 0.125**2)))
check("via value", tc.thermal_via_c(1.6, 0.3, 0.025), 185.2, rel=0.002)
if tc.thermal_via_c(1.6, 0.04, 0.025) is not None:
    fails.append("via: plating thicker than the hole radius, expected None")

# IPC-2152 fit (ECSS-Q-ST-70-12C D.2): 1 mm x 35 um at 10 C -> about 1.76 A.
i = tc.ipc2152_current(1.0, 0.035, 10)
check("ipc2152", i, 1.76, rel=0.02)
# More width, more copper or more rise must carry more current.
if not (tc.ipc2152_current(2.0, 0.035, 10) > i and tc.ipc2152_current(1.0, 0.070, 10) > i
        and tc.ipc2152_current(1.0, 0.035, 20) > i):
    fails.append("ipc2152 is not monotonic in width/copper/rise")

# Linear regulator at its worst corner: 5.25 V in, 3.3 V out, 0.2 A, 100 C/W, 40 C air.
# P = 1.95*0.2 = 0.39 W -> 79 C. Nominal 5 V, 0.13 A, 25 C: 0.221 W -> 47.1 C. The verdict uses the worst corner.
if not hasattr(tc, "ldo_corners"):
    fails.append("ldo_corners is missing")
else:
    out = tc.ldo_corners(vin=(5.0, 5.25), vout=3.3, amps=(0.13, 0.2), ambient=(25, 40), theta=100, limit=78)
    check("ldo nominal", out["nominal"]["junction_c"], 47.1)
    check("ldo worst", out["worst"]["junction_c"], 79.0)
    if out["ok"]:
        fails.append("ldo: nominal passes but the worst corner is over 78 C, must not be ok")
    with contextlib.redirect_stdout(io.StringIO()):
        base = ["ldo", "--vin", "5:5.25", "--vout", "3.3", "--amps", "0.13:0.2", "--ambient", "25:40", "--theta_ja", "100", "--limit"]
        if (tc.main(base + ["78"]), tc.main(base + ["125"])) != (1, 0):
            fails.append("ldo: exit code must follow the worst corner")

if fails:
    print("FAIL:\n  " + "\n  ".join(fails)); sys.exit(1)
print("PASS: thermal_calc self-check (AN-2020 area, via resistance, IPC-2152 current)")
