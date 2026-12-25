#!/usr/bin/env python3
"""Self-check for stack_calc.py against hand-computed stacks. Exit 0 = pass."""
import io, os, sys, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import stack_calc as sc  # noqa: E402

fails = []
def check(name, got, want, tol=1e-3):
    if abs(got - want) > tol:
        fails.append("%s: got %.4f, want %.4f" % (name, got, want))

# Example display stack: 1.6+5+1+2.2-1 = 8.8; tolerances add to 0.61;
# RSS = sqrt(.16^2+.1^2+.1^2+.15^2+.1^2) = 0.27946
dims = [sc.parse_dim(s) for s in ("pcb=1.6:0.16:0.16:1", "standoff=5:0.1:0.1:1",
        "dpcb=1:0.1:0.1:1", "glass=2.2:0.15:0.15:1", "recess=1:0.1:0.1:-1")]
out = sc.compute(dims, limit=12.0)
check("nominal", out["nominal"], 8.8)
check("wc low", out["worst_case"][0], 8.19)
check("wc high", out["worst_case"][1], 9.41)
check("rss low", out["rss"][0], 8.521)
check("rss high", out["rss"][1], 9.079)
check("margin", out["margin_worst_case"], 2.59)

# Asymmetric subtracted part: a=10 +/-0.1 (+1), b=3 +0.5/-0 (-1).
# Max total = 10.1 - 3.0 = 7.1; min total = 9.9 - 3.5 = 6.4.
out = sc.compute([sc.parse_dim("a=10:0.1:0.1:1"), sc.parse_dim("b=3:0.5:0:-1")], min_limit=6.5)
check("asym wc low", out["worst_case"][0], 6.4)
check("asym wc high", out["worst_case"][1], 7.1)
if out["min_worst_case_ok"]:
    fails.append("min-limit 6.5 should fail at 6.4")

# CLI exit codes
with contextlib.redirect_stdout(io.StringIO()):
    if sc.main(["--dim", "a=5:0.1:0.1", "--limit", "5.05"]) != 1:
        fails.append("--limit overrun should exit 1")
    if sc.main(["--dim", "a=5:0.1:0.1", "--limit", "5.2"]) != 0:
        fails.append("--limit inside should exit 0")
    example = os.path.join(os.path.dirname(HERE), "examples", "display-stack.example.yaml")
    if sc.yaml is not None and sc.main(["--file", example, "--limit", "12"]) != 0:
        fails.append("example file should pass")
    plug = os.path.join(os.path.dirname(HERE), "examples", "cable-plug.example.yaml")
    if not os.path.exists(plug):
        fails.append("no example for a plugged-in cable")
    elif sc.yaml is not None and sc.main(["--file", plug, "--min-limit", "0.3"]) != 1:
        fails.append("cable example: the receptacle clears but the plug must not")

if fails:
    print("FAIL:\n  " + "\n  ".join(fails)); sys.exit(1)
print("PASS: stack_calc self-check (worst case, RSS, asymmetric -1 dims, limits, CLI)")
