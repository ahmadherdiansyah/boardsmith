#!/usr/bin/env python3
"""Generate a first-power and bring-up plan for any board.

    python bringup_plan.py --board board.kicad_pcb --rails rails.yaml --out plan.md
    python bringup_plan.py --rails rails.yaml                 # no board needed
    python bringup_plan.py --board board.kicad_pcb            # skeleton + detected nets

The rails file is the only place currents, voltages and sequence come from:

    board: my board rev B
    rails:
      - name: VBAT
        net: VBAT
        voltage: 7.4
        tolerance_v: 0.3
        max_current_a: 1.5
        source: bench supply
        sequence: 1
        test_point: TP1
        supply: external            # external = you connect it; onboard = the board makes it
        notes: current-limited first power

The script never edits the board. It reads references and test points, checks
that every rail/net/test point exists, and writes a Markdown plan with the
supply settings, sequence, measurement table, debug tree and sign-off.
"""
import argparse
import json
import math
import os
import re
import sys

POWER_RX = re.compile(
    r"(^|_)(GND|AGND|PGND|VCC|VDD|VSS|VBUS|VBAT|VIN|VOUT|VREF|PACK|BATT|3V3|5V|1V8|2V5|4V2|12V|24V|PWR)(_|$)",
    re.I,
)


ONBOARD_RX = re.compile(r"\b(ldo|buck|boost|smps|dc-?dc|regulators?|converter|charger|load switch|on-?board)\b", re.I)
EXTERNAL_RX = re.compile(r"\b(bench|battery|usb|adapter|external|mains|pack|poe)\b", re.I)


def supply_kind(rail):
    """external = you connect a supply; onboard = the board makes it, never feed it. None = not stated."""
    given = str(rail.get("supply") or "").strip().lower()
    if given:
        return given if given in ("external", "onboard") else None
    source = str(rail.get("source") or "")
    if ONBOARD_RX.search(source):
        return "onboard"
    return "external" if EXTERNAL_RX.search(source) else None


def _scalar(text):
    text = text.strip()
    if text[:1] in ("'", '"') and text[-1:] == text[:1]:
        return text[1:-1]
    low = text.lower()
    if low in ("true", "false"):
        return low == "true"
    if low in ("null", "~", ""):
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def _simple_yaml(text):
    """Tiny fallback for the rails schema when PyYAML is absent (KiCad Python)."""
    data = {"rails": []}
    current = None
    in_rails = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        s = line.strip()
        if s.startswith("board:"):
            data["board"] = _scalar(s.split(":", 1)[1])
            continue
        if s == "rails:":
            in_rails = True
            continue
        if not in_rails:
            continue
        if s.startswith("-"):
            rest = s[1:].strip()
            current = {}
            data["rails"].append(current)
            if rest.startswith("{"):
                body = rest.strip("{}")
                for part in body.split(","):
                    if ":" in part:
                        k, v = part.split(":", 1)
                        current[k.strip()] = _scalar(v)
                current = None
            elif rest and ":" in rest:
                k, v = rest.split(":", 1)
                current[k.strip()] = _scalar(v)
            continue
        if current is not None and ":" in s:
            k, v = s.split(":", 1)
            current[k.strip()] = _scalar(v)
    return data


def load_rails(path):
    text = None
    try:
        import yaml
    except Exception:
        yaml = None
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if yaml is not None:
        try:
            return yaml.safe_load(text)
        except Exception:
            pass
    try:
        return json.loads(text)
    except Exception:
        return _simple_yaml(text)


def board_facts(path):
    try:
        import pcbnew
    except Exception:
        raise SystemExit("reading a KiCad board needs pcbnew; run with KiCad Python, "
                         "or omit --board and supply the rails file only")
    b = pcbnew.LoadBoard(path)
    poly = pcbnew.SHAPE_POLY_SET()
    closed = b.GetBoardPolygonOutlines(poly, False)
    size = None
    if closed and poly.OutlineCount():
        bb = poly.BBox()
        size = (round(pcbnew.ToMM(bb.GetWidth()), 2), round(pcbnew.ToMM(bb.GetHeight()), 2))
    nets = sorted({p.GetNetname() for fp in b.GetFootprints()
                   for p in fp.Pads() if p.GetNetname()})
    tps = sorted(fp.GetReference() for fp in b.GetFootprints()
                 if fp.GetReference().upper().startswith(("TP", "TEST")))
    refs = sorted(fp.GetReference() for fp in b.GetFootprints())
    fps = b.GetFootprints()
    return {
        "path": os.path.abspath(path),
        "outline_closed": bool(closed),
        "size_mm": size,
        "copper_layers": [b.GetLayerName(l) for l in b.GetEnabledLayers().Seq()
                          if pcbnew.IsCopperLayer(l)],
        "footprints": len(fps),
        "nets": nets,
        "power_nets": [n for n in nets if POWER_RX.search(n)],
        "test_points": tps,
        "refs": refs,
    }


def validate(data, facts):
    errors = []
    warnings = []
    rails = data.get("rails") or []
    if not rails:
        errors.append("rails: at least one rail is required")
    seqs = {}
    for i, r in enumerate(rails):
        where = "rails[%d]" % i
        name = r.get("name")
        if not name:
            errors.append(where + ": name is required")
        try:
            v = float(r.get("voltage"))
            if v <= 0:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(where + ": voltage must be positive")
        try:
            if float(r.get("max_current_a")) <= 0:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(where + ": max_current_a must be positive")
        if supply_kind(r) is None:
            errors.append("%s: supply must be external (you connect it) or onboard (the board makes it), got %r" % (
                where, r.get("supply")))
        if r.get("tolerance_v") is not None:
            try:
                if float(r["tolerance_v"]) < 0:
                    raise ValueError
            except (TypeError, ValueError):
                errors.append(where + ": tolerance_v must be >= 0")
        seq = r.get("sequence")
        if seq is not None:
            if seq in seqs:
                warnings.append("%s: sequence %s also used by %s (same stage means they come up together)" % (
                    where, seq, seqs[seq]))
            seqs[seq] = name
        if facts:
            net = r.get("net")
            if net and net not in facts["nets"]:
                errors.append("%s: net %s is not on the board" % (where, net))
            tp = r.get("test_point")
            if tp and tp not in facts["test_points"]:
                errors.append("%s: test point %s is not on the board" % (where, tp))
            elif not tp:
                warnings.append("%s: no test_point; probing will need a via/pad" % where)
    if facts and not facts["test_points"]:
        warnings.append("board has no TP* footprints; add probe points or plan to probe pads")
    return errors, warnings


def fmt(x, n=3):
    return ("%." + str(n) + "f") % x


def plan_md(data, facts, errors, warnings, path):
    rails = sorted(data.get("rails") or [], key=lambda r: (r.get("sequence") is None,
                                                           r.get("sequence") or 0, r.get("name") or ""))
    title = data.get("board") or (os.path.basename(facts["path"]) if facts else "board")
    lines = []
    lines.append("# Bring-up plan - " + title)
    lines.append("")
    lines.append("Source: " + (facts["path"] if facts else "rails file only") +
                 " | generated by board-bringup")
    lines.append("")
    if facts:
        lines.append("Board: %d footprints, %d nets, %d copper layers%s" % (
            facts["footprints"], len(facts["nets"]), len(facts["copper_layers"]),
            (", %.2f x %.2f mm" % facts["size_mm"]) if facts["size_mm"] else ""))
        lines.append("")
    if errors:
        lines.append("## BLOCKERS")
        for e in errors:
            lines.append("- " + e)
        lines.append("")
    if warnings:
        lines.append("## Warnings")
        for w in warnings:
            lines.append("- " + w)
        lines.append("")

    lines.append("## 1. Pre-power checks")
    lines.append("")
    lines.append("- Inspect the board for solder bridges, tombstoned parts, reversed polarity and missing parts.")
    lines.append("- With the supply off, measure resistance from each rail to GND. Record it; a few ohms is a short, not a load.")
    lines.append("- Confirm every connector and test point is labelled and reachable.")
    lines.append("- Set the bench supply current limit before connecting the board (see the table).")
    lines.append("- Use a current-limited supply and a series ammeter or the supply current readout.")
    lines.append("")

    lines.append("## 2. Supply settings and sequence")
    lines.append("")
    lines.append("| Seq | Rail | Net | Voltage | Tolerance | Current limit | Source | Test point |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in rails:
        v = float(r.get("voltage"))
        tol = float(r.get("tolerance_v") or 0.0)
        limit = float(r.get("max_current_a")) * 1.2
        lines.append("| %s | %s | %s | %.2f V | +/- %.2f V | %s | %s | %s |" % (
            r.get("sequence") if r.get("sequence") is not None else "-",
            r.get("name") or "?", r.get("net") or "?", v, tol,
            "%.2f A" % limit if supply_kind(r) == "external" else "made on the board",
            r.get("source") or "not stated", r.get("test_point") or "probe pad"))
    lines.append("")
    lines.append("Current limit = 1.2 x the declared maximum, for rails you connect. Start at the lowest rail and keep earlier rails on.")
    lines.append("")

    lines.append("## 3. Power-up steps")
    lines.append("")
    for n, r in enumerate(rails, 1):
        v = float(r.get("voltage"))
        tol = float(r.get("tolerance_v") or 0.0)
        lo, hi = v - tol, v + tol
        where = r.get("test_point") or "the rail pad"
        kind = supply_kind(r)
        if kind == "external":
            lines.append("%d. **%s**: set %.2f V, limit %.2f A, apply. Measure at %s." % (
                n, r.get("name"), v, float(r.get("max_current_a")) * 1.2, where))
        elif kind == "onboard":
            lines.append("%d. **%s**: made on the board (%s). Do not connect a supply to it. %s. Measure at %s." % (
                n, r.get("name"), r.get("source") or "source not stated",
                "Enable: " + str(r["enable"]) if r.get("enable") else "Keep its input rail on", where))
        else:
            lines.append("%d. **%s**: BLOCKED, supply not stated. Measure only, at %s." % (n, r.get("name"), where))
        lines.append("   Pass: %.2f-%.2f V and current below %.2f A. Record both." % (
            lo, hi, float(r.get("max_current_a"))))
        if r.get("notes"):
            lines.append("   Note: " + str(r["notes"]))
    lines.append("")
    lines.append("After the last rail: check ripple (scope, 20 MHz bandwidth), then reset/clock, then boot.")
    lines.append("")

    lines.append("## 4. Stage gates")
    lines.append("")
    lines.append("| Stage | Pass criterion | Evidence |")
    lines.append("|---|---|---|")
    lines.append("| Rails | every rail in tolerance, current within budget, no thermal hot spot | DMM/scope table above |")
    lines.append("| Reset/clock | reset releases, clock present and at the right frequency | scope capture |")
    lines.append("| Boot | firmware banner/version on the debug UART/USB | terminal log |")
    lines.append("| Interfaces | each interface enumerates/links (USB, SD, radio, display) | log + photo |")
    lines.append("| Thermal | no part above its case limit after 10 minutes at load | thermal camera/thermocouple |")
    lines.append("")

    if facts:
        lines.append("## 5. Detected power nets and test points")
        lines.append("")
        lines.append("Power-like nets: " + (", ".join(facts["power_nets"][:40]) or "(none matched)"))
        lines.append("")
        lines.append("Test points: " + (", ".join(facts["test_points"][:40]) or "(none)"))
        lines.append("")

    lines.append("## 6. Debug tree")
    lines.append("")
    lines.append("| Symptom | First checks |")
    lines.append("|---|---|")
    lines.append("| Rail below tolerance | supply current limit tripped? short on the rail? upstream rail present? feedback divider? |")
    lines.append("| Rail above tolerance | feedback open/shifted, wrong divider, regulator in bypass |")
    lines.append("| Current above budget at low voltage | short, reversed part, latch-up, wrong population |")
    lines.append("| Rail good, no boot | reset line, clock, boot straps, firmware image, debug UART pins |")
    lines.append("| Brownout when a load switches | supply transient, bulk cap, trace drop, current limit |")
    lines.append("| Hot part | current path, missing thermal pad, wrong part, short |")
    lines.append("")

    lines.append("## 7. Sign-off")
    lines.append("")
    lines.append("| Check | Result | By | Date |")
    lines.append("|---|---|---|---|")
    lines.append("| Pre-power resistance | | | |")
    lines.append("| Rails in tolerance | | | |")
    lines.append("| Boot | | | |")
    lines.append("| Interfaces | | | |")
    lines.append("| Thermal at load | | | |")
    lines.append("")
    lines.append("### Notes")
    lines.append("")
    lines.append("Power-up is a measurement exercise: record the actual voltage and current, not just PASS.")
    lines.append("If a rail is marginal, stop and fix it before connecting the next stage.")
    lines.append("")
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--board", help="KiCad .kicad_pcb (optional; needs pcbnew)")
    ap.add_argument("--rails", help="YAML with the rails and currents")
    ap.add_argument("--out", help="write the Markdown plan here")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.board and not args.rails:
        ap.error("give --board and/or --rails")
    data = load_rails(args.rails) if args.rails else {"rails": []}
    facts = board_facts(args.board) if args.board else None
    errors, warnings = validate(data, facts)
    md = plan_md(data, facts, errors, warnings, args.out)
    if args.json:
        print(json.dumps({
            "board": facts,
            "rails": data.get("rails") or [],
            "errors": errors,
            "warnings": warnings,
            "plan": md,
        }, indent=1))
    elif not args.out:
        print(md)
    else:
        print("wrote", args.out)
        if errors:
            print("%d blocker(s)" % len(errors))
            return 1
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
