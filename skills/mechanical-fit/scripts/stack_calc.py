#!/usr/bin/env python3
"""Worst-case and RSS tolerance stack for a mechanical stack.

    python stack_calc.py --file stack.yaml
    python stack_calc.py --file stack.yaml --limit 12.0
    python stack_calc.py --dim "pcb=1.6:0.16:0.16:1" --dim "standoff=5:0.1:0.1:1"

A dimension is name=nominal:plus:minus[:direction], direction +1 adds to the
stack, -1 subtracts. The file form is:

    name: display stack
    dims:
      - {name: pcb, nominal: 1.6, plus: 0.16, minus: 0.16, direction: 1}
      - {name: gap, nominal: 1.0, plus: 0.2,  minus: 0.2,  direction: 1}

Worst case adds every tolerance in the same direction; RSS combines them as
sqrt(sum(tol^2)). Use worst case for hard interference, RSS for a statistical
estimate; both assume the tolerances are independent and the process is
centred.
"""
import argparse
import json
import math
import sys

try:
    import yaml
except Exception:
    yaml = None


def parse_dim(text):
    name, rest = text.split("=", 1)
    parts = rest.split(":")
    nominal = float(parts[0])
    plus = float(parts[1]) if len(parts) > 1 and parts[1] else 0.0
    minus = float(parts[2]) if len(parts) > 2 and parts[2] else 0.0
    direction = float(parts[3]) if len(parts) > 3 and parts[3] else 1.0
    return {"name": name, "nominal": nominal, "plus": plus, "minus": minus,
            "direction": direction}


def load(path):
    if yaml is None:
        raise SystemExit("stack_calc.py needs PyYAML for --file; use --dim instead")
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data.get("name", path), [normalize(d) for d in (data.get("dims") or [])]


def normalize(d):
    return {"name": str(d.get("name", "?")), "nominal": float(d["nominal"]),
            "plus": float(d.get("plus", 0.0)), "minus": float(d.get("minus", 0.0)),
            "direction": float(d.get("direction", 1.0))}


def compute(dims, limit=None, min_limit=None):
    """Worst case and RSS of a stack.

    A dimension with direction +1 raises the total by its plus tolerance and
    lowers it by its minus tolerance; with direction -1 it is the other way
    round (a thicker subtracted part makes the total smaller).
    """
    nominal = sum(d["nominal"] * d["direction"] for d in dims)
    up = sum((d["plus"] if d["direction"] >= 0 else d["minus"]) * abs(d["direction"]) for d in dims)
    down = sum((d["minus"] if d["direction"] >= 0 else d["plus"]) * abs(d["direction"]) for d in dims)
    rss = math.sqrt(sum((max(d["plus"], d["minus"]) * abs(d["direction"])) ** 2 for d in dims))
    out = {
        "nominal": round(nominal, 3),
        "worst_case": [round(nominal - down, 3), round(nominal + up, 3)],
        "rss": [round(nominal - rss, 3), round(nominal + rss, 3)],
        "dims": dims,
    }
    ok = []
    if limit is not None:
        out["limit"] = limit
        out["worst_case_ok"] = out["worst_case"][1] <= limit
        out["rss_ok"] = out["rss"][1] <= limit
        out["margin_worst_case"] = round(limit - out["worst_case"][1], 3)
    if min_limit is not None:
        out["min_limit"] = min_limit
        out["min_worst_case_ok"] = out["worst_case"][0] >= min_limit
        out["min_rss_ok"] = out["rss"][0] >= min_limit
        out["min_margin_worst_case"] = round(out["worst_case"][0] - min_limit, 3)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file")
    ap.add_argument("--dim", action="append", default=[])
    ap.add_argument("--limit", type=float, help="allowed maximum of the stack (interference)")
    ap.add_argument("--min-limit", type=float, help="required minimum of the stack (a gap that must stay open)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.file:
        name, dims = load(args.file)
    else:
        name, dims = "stack", [parse_dim(d) for d in args.dim]
    if not dims:
        ap.error("give --file or at least one --dim")
    out = dict(name=name, **compute(dims, args.limit, args.min_limit))
    if args.json:
        print(json.dumps(out, indent=1))
    else:
        print("%s: nominal %.3f, worst case %.3f..%.3f, RSS %.3f..%.3f" % (
            name, out["nominal"], out["worst_case"][0], out["worst_case"][1],
            out["rss"][0], out["rss"][1]))
        if args.limit is not None:
            print("limit %.3f: worst-case %s (margin %.3f), RSS %s" % (
                args.limit, "OK" if out["worst_case_ok"] else "FAIL",
                out["margin_worst_case"], "OK" if out["rss_ok"] else "FAIL"))
        if args.min_limit is not None:
            print("min limit %.3f: worst-case %s (margin %.3f), RSS %s" % (
                args.min_limit, "OK" if out["min_worst_case_ok"] else "FAIL",
                out["min_margin_worst_case"], "OK" if out["min_rss_ok"] else "FAIL"))
        for d in dims:
            print("  %-18s %+8.3f  +%.3f/-%.3f  dir %+.0f" % (
                d["name"], d["nominal"], d["plus"], d["minus"], d["direction"]))
    return 0 if out.get("worst_case_ok", True) and out.get("min_worst_case_ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
