#!/usr/bin/env python3
"""Summarise a KiPI board snapshot (.kipi.json.gz) without opening the GUI.

    python snapshot_info.py BOARD.kipi.json.gz [--json] [--limit N]

Lists board identity, stackup, nets, and which parts/pins sit on power-like
nets - the raw material for the VRMs/loads/links sections of a .kipi-setup.yml.
"""
import argparse
import collections
import gzip
import json
import re
import sys

POWER_RX = re.compile(
    r"(^|_)(GND|AGND|PGND|VCC|VDD|VSS|VBUS|VBAT|VIN|VOUT|VREF|PACK|BATT|3V3|5V|1V8|2V5|4V2|12V|24V|PWR)(_|$)",
    re.I,
)


def load(path):
    if path.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("snapshot")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--limit", type=int, default=40, help="max parts listed")
    args = ap.parse_args(argv)
    try:
        d = load(args.snapshot)
    except Exception as e:
        print("cannot read snapshot: %s" % e, file=sys.stderr)
        return 2

    nets = [n for n in d.get("nets", []) if n.get("name")]
    names = [n["name"] for n in nets]
    power = [n for n in nets if POWER_RX.search(n["name"])]
    pads = d.get("pads", [])
    by_ref = collections.defaultdict(list)
    for p in pads:
        by_ref[p.get("footprint")].append(p)
    fps = d.get("footprints", [])
    stack = d.get("stackup") or {}
    copper = stack.get("copper") or []

    out = {
        "board": d.get("board_name"),
        "source": d.get("source"),
        "source_format": d.get("source_format"),
        "kicad_version": d.get("kicad_version"),
        "copper_layers": [c.get("name") for c in copper],
        "net_count": len(names),
        "power_nets": [n["name"] for n in power],
        "footprints": [],
    }
    for fp in fps:
        ref = fp.get("reference")
        fp_pads = by_ref.get(ref, [])
        pwr = []
        for p in fp_pads:
            if p.get("net") in {n["name"] for n in power}:
                pwr.append({"net": p.get("net"), "pin": p.get("number")})
        out["footprints"].append({
            "ref": ref, "value": fp.get("value"), "pads": len(fp_pads),
            "power_pins": pwr[:12],
        })

    if args.json:
        print(json.dumps(out, indent=1))
        return 0

    print("board:", out["board"], "| source:", out["source"], out["source_format"] or "")
    print("kicad:", out["kicad_version"] or "unknown", "| copper:", ", ".join(out["copper_layers"]))
    print("nets:", len(names), "| power-like:", len(power))
    print("power nets:", ", ".join(sorted(n["name"] for n in power)) or "(none matched)")
    print()
    print("parts on power-like nets (ref value power_net:pin ...):")
    shown = 0
    for row in out["footprints"]:
        if not row["power_pins"]:
            continue
        pins = ", ".join("%s:%s" % (p["net"], p["pin"]) for p in row["power_pins"])
        print("  %-8s %-24s %s" % (row["ref"], (row["value"] or "")[:24], pins))
        shown += 1
        if shown >= args.limit:
            print("  ... limit reached")
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
