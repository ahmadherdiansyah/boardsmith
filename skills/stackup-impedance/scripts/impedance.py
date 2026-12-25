#!/usr/bin/env python3
"""Controlled-impedance calculator for PCB stackups (IPC-2141A closed forms).

    python impedance.py microstrip --w 0.38 --h 0.21 --er 4.4 --t 0.035
    python impedance.py width --type microstrip --target 50 --h 0.21 --er 4.4 --t 0.035
    python impedance.py diff --w 0.25 --s 0.20 --h 0.21 --er 4.4 --t 0.035
    python impedance.py diff-gap --w 0.25 --target 90 --h 0.21 --er 4.4 --t 0.035
    python impedance.py from-stackup stackup.yaml --layer F.Cu --target 50

All dimensions are millimetres. The forms are estimates: confirm with the
fab's impedance coupon or a 2D field solver. Validity ranges are reported.
"""
import argparse
import json
import math
import sys


def microstrip_z0(w, h, t, er):
    if min(w, h, t) <= 0 or er <= 1:
        return None
    return 87.0 / math.sqrt(er + 1.41) * math.log(5.98 * h / (0.8 * w + t))


def stripline_z0(w, b, t, er):
    if min(w, b, t) <= 0 or er <= 1:
        return None
    return 60.0 / math.sqrt(er) * math.log(4.0 * b / (0.67 * math.pi * w * (0.8 + t / w)))


def zdiff(z0, s, h):
    if z0 is None or h <= 0:
        return None
    return 2.0 * z0 * (1.0 - 0.48 * math.exp(-0.96 * s / h))


def validity(kind, w, h, t, er):
    notes = []
    if kind == "microstrip":
        r = w / h
        if not (0.1 <= r <= 2.0):
            notes.append("w/h=%.2f outside 0.1-2.0" % r)
        if t / h > 0.2:
            notes.append("t/h=%.3f above 0.2" % (t / h))
    else:
        if w / h > 0.35:
            notes.append("w/b=%.2f above 0.35" % (w / h))
    if not (1.0 < er < 15.0):
        notes.append("Er=%.2f outside 1-15" % er)
    return notes


def solve_width(kind, target, h, er, t, lo=0.03, hi=5.0, iters=80):
    for _ in range(iters):
        mid = (lo + hi) / 2.0
        z = microstrip_z0(mid, h, t, er) if kind == "microstrip" else stripline_z0(mid, h, t, er)
        if z is None:
            return None
        if z > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def solve_gap(w, target, h, er, t, lo=0.02, hi=5.0, iters=80):
    z0 = microstrip_z0(w, h, t, er)
    if z0 is None or target >= 2.0 * z0:
        return None
    for _ in range(iters):
        mid = (lo + hi) / 2.0
        zd = zdiff(z0, mid, h)
        if zd > target:
            hi = mid   # tighter coupling lowers Zdiff
        else:
            lo = mid
    return (lo + hi) / 2.0


def load_stackup(path):
    try:
        import yaml
    except Exception:
        raise SystemExit("from-stackup needs PyYAML")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def geometry(data, layer):
    layers = data.get("layers") or []
    idx = None
    for i, item in enumerate(layers):
        if item.get("type") == "copper" and item.get("name") == layer:
            idx = i
            break
    if idx is None:
        raise SystemExit("layer %s is not a copper layer in the stackup" % layer)
    cu = layers[idx]
    above = layers[idx - 1] if idx > 0 and layers[idx - 1].get("type") == "dielectric" else None
    below = layers[idx + 1] if idx + 1 < len(layers) and layers[idx + 1].get("type") == "dielectric" else None
    t = float(cu.get("thickness_mm") or 0.035)
    if above is None and below is None:
        raise SystemExit("no dielectric next to %s" % layer)
    if above is None or below is None:
        d = below or above
        return "microstrip", float(d["thickness_mm"]), float(d.get("er") or 4.4), t
    b = float(above["thickness_mm"]) + float(below["thickness_mm"]) + t
    er = (float(above.get("er") or 4.4) + float(below.get("er") or 4.4)) / 2.0
    return "stripline", b, er, t


def report(args, kind, value, extra):
    out = {"kind": kind, "value": value}
    out.update(extra)
    if args.json:
        print(json.dumps(out, indent=1))
    else:
        print("%s: %s" % (kind, value))
        for k, v in extra.items():
            print("  %s: %s" % (k, v))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("microstrip")
    m.add_argument("--w", type=float, required=True)
    m.add_argument("--h", type=float, required=True)
    m.add_argument("--er", type=float, required=True)
    m.add_argument("--t", type=float, default=0.035)
    m.add_argument("--target", type=float, default=50.0)
    m.add_argument("--json", action="store_true")

    s = sub.add_parser("stripline")
    s.add_argument("--w", type=float, required=True)
    s.add_argument("--b", type=float, required=True)
    s.add_argument("--er", type=float, required=True)
    s.add_argument("--t", type=float, default=0.035)
    s.add_argument("--target", type=float, default=50.0)
    s.add_argument("--json", action="store_true")

    w = sub.add_parser("width")
    w.add_argument("--type", choices=("microstrip", "stripline"), required=True)
    w.add_argument("--target", type=float, default=50.0)
    w.add_argument("--h", type=float, required=True, help="dielectric height (microstrip) or plane spacing (stripline)")
    w.add_argument("--er", type=float, required=True)
    w.add_argument("--t", type=float, default=0.035)
    w.add_argument("--json", action="store_true")

    d = sub.add_parser("diff")
    d.add_argument("--w", type=float, required=True)
    d.add_argument("--s", type=float, required=True)
    d.add_argument("--h", type=float, required=True)
    d.add_argument("--er", type=float, required=True)
    d.add_argument("--t", type=float, default=0.035)
    d.add_argument("--target", type=float, default=90.0)
    d.add_argument("--json", action="store_true")

    g = sub.add_parser("diff-gap")
    g.add_argument("--w", type=float, required=True)
    g.add_argument("--target", type=float, default=90.0)
    g.add_argument("--h", type=float, required=True)
    g.add_argument("--er", type=float, required=True)
    g.add_argument("--t", type=float, default=0.035)
    g.add_argument("--json", action="store_true")

    f = sub.add_parser("from-stackup")
    f.add_argument("stackup")
    f.add_argument("--layer", required=True)
    f.add_argument("--target", type=float, default=50.0)
    f.add_argument("--w", type=float, help="check this width instead of solving for it")
    f.add_argument("--s", type=float, help="with --w and a diff target, check this gap")
    f.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "microstrip":
        z = microstrip_z0(args.w, args.h, args.t, args.er)
        notes = validity("microstrip", args.w, args.h, args.t, args.er)
        return report(args, "microstrip", "%.2f ohm" % z, {
            "w_mm": args.w, "h_mm": args.h, "er": args.er, "t_mm": args.t,
            "deviation_pct": round((z - args.target) / args.target * 100.0, 1),
            "validity": "; ".join(notes) or "within the closed-form range",
        })
    if args.cmd == "stripline":
        z = stripline_z0(args.w, args.b, args.t, args.er)
        notes = validity("stripline", args.w, args.b, args.t, args.er)
        return report(args, "stripline", "%.2f ohm" % z, {
            "w_mm": args.w, "b_mm": args.b, "er": args.er, "t_mm": args.t,
            "deviation_pct": round((z - args.target) / args.target * 100.0, 1),
            "validity": "; ".join(notes) or "within the closed-form range",
        })
    if args.cmd == "width":
        wmm = solve_width(args.type, args.target, args.h, args.er, args.t)
        if wmm is None:
            print("no solution in 0.03-5 mm", file=sys.stderr)
            return 1
        notes = validity(args.type, wmm, args.h, args.t, args.er)
        return report(args, "width", "%.3f mm" % wmm, {
            "type": args.type, "target_ohm": args.target,
            "validity": "; ".join(notes) or "within the closed-form range",
        })
    if args.cmd == "diff":
        z0 = microstrip_z0(args.w, args.h, args.t, args.er)
        zd = zdiff(z0, args.s, args.h)
        return report(args, "zdiff", "%.2f ohm" % zd, {
            "w_mm": args.w, "s_mm": args.s, "z0_ohm": round(z0, 2),
            "deviation_pct": round((zd - args.target) / args.target * 100.0, 1),
        })
    if args.cmd == "diff-gap":
        gap = solve_gap(args.w, args.target, args.h, args.er, args.t)
        if gap is None:
            print("target is above 2*Z0; use a narrower trace", file=sys.stderr)
            return 1
        return report(args, "gap", "%.3f mm" % gap, {
            "w_mm": args.w, "target_ohm": args.target,
        })
    if args.cmd == "from-stackup":
        data = load_stackup(args.stackup)
        kind, dim, er, t = geometry(data, args.layer)
        if kind == "microstrip":
            if args.w:
                z = microstrip_z0(args.w, dim, t, er)
                notes = validity("microstrip", args.w, dim, t, er)
                extra = {"layer": args.layer, "kind": kind, "h_mm": dim, "er": er, "t_mm": t,
                         "validity": "; ".join(notes) or "within range"}
                if args.s:
                    extra["zdiff_ohm"] = round(zdiff(z, args.s, dim), 2)
                return report(args, "z0", "%.2f ohm" % z, extra)
            wmm = solve_width("microstrip", args.target, dim, er, t)
            return report(args, "width", "%.3f mm" % wmm, {
                "layer": args.layer, "kind": kind, "h_mm": dim, "er": er, "t_mm": t,
                "target_ohm": args.target,
            })
        else:
            if args.w:
                z = stripline_z0(args.w, dim, t, er)
                return report(args, "z0", "%.2f ohm" % z, {
                    "layer": args.layer, "kind": kind, "b_mm": dim, "er": er, "t_mm": t})
            wmm = solve_width("stripline", args.target, dim, er, t)
            return report(args, "width", "%.3f mm" % wmm, {
                "layer": args.layer, "kind": kind, "b_mm": dim, "er": er, "t_mm": t,
                "target_ohm": args.target,
            })
    return 2


if __name__ == "__main__":
    sys.exit(main())
