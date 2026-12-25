#!/usr/bin/env python3
"""Self-check for impedance.py against hand-computed IPC-2141A values. Exit 0 = pass."""
import io, os, sys, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import impedance as im  # noqa: E402

fails = []
def check(name, got, want, tol):
    if abs(got - want) > tol:
        fails.append("%s: got %.4f, want %.4f" % (name, got, want))

# Microstrip: 87/sqrt(5.81) * ln(5.98*0.2104/(0.8*0.38+0.035)) = 36.093 * 1.3114 = 47.33 ohm
check("microstrip", im.microstrip_z0(0.38, 0.2104, 0.035, 4.4), 47.33, 0.02)
# Stripline: 60/sqrt(4.4) * ln(4*0.5/(0.67*pi*0.2*(0.8+0.035/0.2))) = 28.604 * 1.5837 = 45.30 ohm
check("stripline", im.stripline_z0(0.2, 0.5, 0.035, 4.4), 45.30, 0.03)
# Edge-coupled: 2*50*(1 - 0.48*exp(-0.96)) = 81.62 ohm at s = h
check("zdiff", im.zdiff(50.0, 0.2, 0.2), 81.62, 0.02)

# Solvers must invert the forward formulas.
w = im.solve_width("microstrip", 50.0, 0.2104, 4.4, 0.035)
check("width round trip", im.microstrip_z0(w, 0.2104, 0.035, 4.4), 50.0, 0.01)
s = im.solve_gap(0.25, 90.0, 0.2104, 4.4, 0.035)
check("gap round trip", im.zdiff(im.microstrip_z0(0.25, 0.2104, 0.035, 4.4), s, 0.2104), 90.0, 0.05)

# Wider trace, lower impedance.
if not im.microstrip_z0(0.5, 0.2104, 0.035, 4.4) < im.microstrip_z0(0.3, 0.2104, 0.035, 4.4):
    fails.append("microstrip is not decreasing in width")

# The example stackup solves on F.Cu.
example = os.path.join(ROOT, "examples", "stackup-4layer.example.yaml")
try:
    import yaml  # noqa: F401
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        rc = im.main(["from-stackup", example, "--layer", "F.Cu", "--target", "50"])
    if rc not in (0, None) or "width" not in buf.getvalue():
        fails.append("from-stackup on the example failed (rc %s)" % rc)
except ImportError:
    pass

if fails:
    print("FAIL:\n  " + "\n  ".join(fails)); sys.exit(1)
print("PASS: impedance self-check (microstrip, stripline, diff, solvers, example stackup)")
