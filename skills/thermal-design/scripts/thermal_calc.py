#!/usr/bin/env python3
"""Thermal estimates for a PCB: board area, thermal vias, current rating.

    python thermal_calc.py area --power 2 --dt 40 --theta_jc 5
    python thermal_calc.py via --drill 0.3 --plating 0.025 --length 1.6 --count 16
    python thermal_calc.py current --width 1.0 --copper 0.035 --dt 10
    python thermal_calc.py rise --power 2 --theta 20
    python thermal_calc.py junction --power 2 --theta_ja 25 --ambient 40

Formulas and assumptions are in references/thermal-method.md: TI AN-2020 for
board area and via resistance, the IPC-2152 curve fit from ECSS-Q-ST-70-12C
D.2 for current. These are estimates for natural convection, not a simulation.
"""
import argparse
import json
import math
import sys


def board_area_cm2(power_w, delta_t_c, theta_jc=0.0):
    denom = delta_t_c / power_w - theta_jc
    if power_w <= 0 or delta_t_c <= 0 or denom <= 0:
        return None
    return 500.0 / denom


def thermal_via_c(length_mm, drill_mm, plating_mm, k_w_mm_k=0.4):
    r_out = drill_mm / 2.0
    r_in = r_out - plating_mm
    if r_in <= 0 or length_mm <= 0:
        return None
    area = math.pi * (r_out ** 2 - r_in ** 2)
    return length_mm / (k_w_mm_k * area)


def ipc2152_current(width_mm, copper_mm, delta_t_c):
    area = width_mm * copper_mm
    if area <= 0 or delta_t_c <= 0:
        return None
    k0, k1, m0, m1, c1 = 0.0756, 0.4375, 0.5, 0.0301, 1550.0
    return k0 * (delta_t_c ** k1) * ((c1 * area) ** (m0 * (delta_t_c ** m1)))


def ldo_corners(vin, vout, amps, ambient, theta, limit):
    """Linear regulator at typical and at worst case. Each of vin, amps, ambient is (typical, maximum).
    The verdict uses all three maxima together; quiescent current is left out."""
    out = {}
    for name, k in (("nominal", 0), ("worst", 1)):
        p = max(vin[k] - vout, 0) * amps[k]
        out[name] = {"loss_w": round(p, 3), "junction_c": round(ambient[k] + p * theta, 1)}
    out["limit_c"] = limit
    out["ok"] = out["worst"]["junction_c"] <= limit
    return out


def _range(text):
    lo, _, hi = text.partition(":")
    lo, hi = float(lo), float(hi or "nan")
    if not hi >= lo:
        raise argparse.ArgumentTypeError("want TYPICAL:MAXIMUM, for example 5:5.25")
    return lo, hi


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("area")
    a.add_argument("--power", type=float, required=True)
    a.add_argument("--dt", type=float, required=True)
    a.add_argument("--theta_jc", type=float, default=0.0)
    a.add_argument("--json", action="store_true")

    v = sub.add_parser("via")
    v.add_argument("--drill", type=float, required=True)
    v.add_argument("--plating", type=float, default=0.025)
    v.add_argument("--length", type=float, required=True)
    v.add_argument("--count", type=int, default=1)
    v.add_argument("--json", action="store_true")

    c = sub.add_parser("current")
    c.add_argument("--width", type=float, required=True)
    c.add_argument("--copper", type=float, required=True)
    c.add_argument("--dt", type=float, default=10.0)
    c.add_argument("--json", action="store_true")

    r = sub.add_parser("rise")
    r.add_argument("--power", type=float, required=True)
    r.add_argument("--theta", type=float, required=True)
    r.add_argument("--json", action="store_true")

    j = sub.add_parser("junction")
    j.add_argument("--power", type=float, required=True)
    j.add_argument("--theta_ja", type=float, required=True)
    j.add_argument("--ambient", type=float, default=25.0)
    j.add_argument("--json", action="store_true")

    d = sub.add_parser("ldo", help="regulator junction at typical and worst case")
    for name in ("--vin", "--amps", "--ambient"):
        d.add_argument(name, type=_range, required=True, metavar="TYP:MAX")
    for name in ("--vout", "--theta_ja", "--limit"):
        d.add_argument(name, type=float, required=True)
    d.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "area":
        area = board_area_cm2(args.power, args.dt, args.theta_jc)
        out = {"area_cm2": round(area, 2) if area else None,
               "area_in2": round(area / 6.4516, 2) if area else None,
               "power_w": args.power, "delta_t_c": args.dt, "theta_jc": args.theta_jc,
               "note": "TI AN-2020 rule of thumb, natural convection, copper both sides"}
        if area is None:
            out["note"] = "no board-only solution; heatsink or airflow required"
    elif args.cmd == "via":
        r_via = thermal_via_c(args.length, args.drill, args.plating)
        out = {"r_per_via_c_per_w": round(r_via, 1) if r_via else None,
               "count": args.count,
               "r_array_c_per_w": round(r_via / args.count, 1) if r_via and args.count else None,
               "drill_mm": args.drill, "plating_mm": args.plating, "length_mm": args.length}
    elif args.cmd == "current":
        amps = ipc2152_current(args.width, args.copper, args.dt)
        out = {"current_a": round(amps, 2) if amps else None,
               "width_mm": args.width, "copper_mm": args.copper, "delta_t_c": args.dt}
    elif args.cmd == "ldo":
        out = ldo_corners(args.vin, args.vout, args.amps, args.ambient, args.theta_ja, args.limit)
    elif args.cmd == "rise":
        out = {"rise_c": round(args.power * args.theta, 1),
               "power_w": args.power, "theta_c_per_w": args.theta}
    else:
        out = {"junction_c": round(args.ambient + args.power * args.theta_ja, 1),
               "ambient_c": args.ambient, "power_w": args.power, "theta_ja": args.theta_ja}
    if args.json:
        print(json.dumps(out, indent=1))
    else:
        for k, v in out.items():
            print("%s: %s" % (k, v))
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
