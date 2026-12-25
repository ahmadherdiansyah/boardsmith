#!/usr/bin/env python3
"""Audit test access on a KiCad board (read-only).

    python dft_audit.py --board board.kicad_pcb [--json]

Reports test points, their nets and sides, fiducials, and the nets without a
test point. It does not decide the DFT strategy: ICT, flying probe and JTAG
have different access rules, and coverage targets come from the product.
"""
import argparse
import json
import re
import sys

TP_RX = re.compile(r"^(TP|TEST)", re.I)
FID_RX = re.compile(r"^(FID|FIDUCIAL)", re.I)


def audit(path):
    import pcbnew
    b = pcbnew.LoadBoard(path)
    nets = {}
    tps = []
    fids = []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        side = "F" if fp.GetLayer() == pcbnew.F_Cu else "B"
        if TP_RX.match(ref):
            pads = list(fp.Pads())
            size = min((min(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y))
                        for p in pads), default=0.0)
            tps.append({"ref": ref, "side": side, "min_pad_mm": round(size, 2),
                        "nets": sorted({p.GetNetname() for p in pads if p.GetNetname()})})
        if FID_RX.match(ref) or "fiduc" in (fp.GetValue() or "").lower():
            fids.append(ref)
        for p in fp.Pads():
            n = p.GetNetname()
            if n:
                nets.setdefault(n, 0)
                nets[n] += 1
    tp_nets = {n for tp in tps for n in tp["nets"]}
    all_nets = sorted(nets)
    uncovered = [n for n in all_nets if n not in tp_nets]
    sides = {"F": sum(1 for t in tps if t["side"] == "F"),
             "B": sum(1 for t in tps if t["side"] == "B")}
    min_pad = min((t["min_pad_mm"] for t in tps), default=0.0)
    return {
        "board": path,
        "footprints": len(list(b.GetFootprints())),
        "nets": len(all_nets),
        "test_points": tps,
        "test_point_count": len(tps),
        "tp_sides": sides,
        "tp_min_pad_mm": min_pad,
        "fiducials": fids,
        "nets_without_tp": uncovered,
        "coverage_pct": round(100.0 * len(tp_nets & set(all_nets)) / max(1, len(all_nets)), 1),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--board", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        d = audit(args.board)
    except Exception as e:
        print("cannot audit board: %s" % e, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(d, indent=1))
    else:
        print("board: %s" % d["board"])
        print("nets: %d | test points: %d (F %d / B %d) | fiducials: %d" % (
            d["nets"], d["test_point_count"], d["tp_sides"]["F"], d["tp_sides"]["B"],
            len(d["fiducials"])))
        print("nets with a test point: %.1f%% (informational; not every net needs one)" % d["coverage_pct"])
        if d["test_points"]:
            print("smallest TP pad: %.2f mm" % d["tp_min_pad_mm"])
        print("nets without a test point: %s" % (
            ", ".join(d["nets_without_tp"][:40]) or "(none)"))
        if d["test_points"]:
            print()
            for t in d["test_points"][:40]:
                print("  %-8s %s pad>=%.2f mm  %s" % (
                    t["ref"], t["side"], t["min_pad_mm"], ", ".join(t["nets"][:4])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
