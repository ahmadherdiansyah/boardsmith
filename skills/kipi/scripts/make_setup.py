#!/usr/bin/env python3
"""Create a starter KiPI setup from a board snapshot.

    python make_setup.py BOARD.kipi.json.gz -o BOARD.kipi-setup.yml [--nets auto|all|none]

Copies the default settings block, selects the power-like nets (or all/none),
and prints the parts that sit on those nets so the VRMs/loads/links can be
filled in. It does not invent loads: every current and tolerance must come
from a datasheet or a design budget.
"""
import argparse
import collections
import gzip
import json
import os
import re
import sys

try:
    import yaml
except Exception:
    print("make_setup.py needs PyYAML", file=sys.stderr)
    raise SystemExit(2)

POWER_RX = re.compile(
    r"(^|_)(GND|AGND|PGND|VCC|VDD|VSS|VBUS|VBAT|VIN|VOUT|VREF|PACK|BATT|3V3|5V|1V8|2V5|4V2|12V|24V|PWR)(_|$)",
    re.I,
)
HERE = os.path.dirname(os.path.abspath(__file__))


def load(path):
    if path.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("snapshot")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--nets", choices=("auto", "all", "none"), default="auto")
    ap.add_argument("--template", default=os.path.join(HERE, "..", "examples", "setup-template.yml"))
    args = ap.parse_args(argv)
    snap = load(args.snapshot)
    with open(args.template, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    nets = [(n.get("name"), n.get("netclass") or "") for n in snap.get("nets", []) if n.get("name")]
    power = [n for n, _ in nets if POWER_RX.search(n)]
    if args.nets == "all":
        chosen = [n for n, _ in nets]
    elif args.nets == "none":
        chosen = None
    else:
        chosen = sorted(power)
    cfg["nets"] = chosen
    with open(args.output, "w", encoding="utf-8") as fh:
        yaml.safe_dump(cfg, fh, sort_keys=False)

    pads = snap.get("pads", [])
    by_ref = collections.defaultdict(list)
    for p in pads:
        by_ref[p.get("footprint")].append(p)
    selected = set(chosen or [])
    print("wrote", args.output)
    print("nets:", "all" if chosen is None else "%d (%s)" % (
        len(chosen), args.nets))
    if chosen:
        print("power-like nets:", ", ".join(sorted(chosen)[:30]))
    print()
    print("parts with pins on those nets (fill vrms/loads/links from here):")
    shown = 0
    for fp in snap.get("footprints", []):
        pin_rows = []
        for p in by_ref.get(fp.get("reference"), []):
            if chosen is None or p.get("net") in selected:
                pin_rows.append("%s:%s" % (p.get("net"), p.get("number")))
        if not pin_rows:
            continue
        print("  %-8s %-24s %s" % (fp.get("reference"), (fp.get("value") or "")[:24],
                                    " ".join(pin_rows[:10])))
        shown += 1
        if shown >= 40:
            print("  ... limit reached")
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
