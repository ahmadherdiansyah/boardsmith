"""EasyEDA side of the self-check.

1. Every rule case of rule_cases.py is replayed on EasyEDA Pro v4, v2 and
   Standard files written from the same board: the same rules must fire.
2. Every container the editor writes must open and give the same board.
3. Shapes, rules and nets that exist only in EasyEDA files are read as the
   format documents them, and nothing is made up when a file lacks them.
"""
import json
import math
import os
import re
import stat
import subprocess
import sys

import pcbnew
from rule_cases import rules_and_levels

import easyeda_export as ex
import easyeda_loader

MIL = 0.0254
FORMATS = ("epcb2", "epro", "json")

# A case an EasyEDA file cannot express. Every entry needs its reason.
NOT_IN_FILE = {
    "capped_via_in_a_small_pad": "EasyEDA files have no field for a filled or capped via",
}


def write(fmt, path, facts):
    if fmt == "epcb2":
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(ex.v4_text(facts))
    elif fmt == "epro":
        ex.write_epro(path, [("PCB1", facts)])
    else:
        ex.write_std(path, facts)


def check_every_case(tmp, make_judge, cases):
    bad = []
    for name, fn, fire, quiet, opts in cases:
        if name in NOT_IN_FILE:
            continue
        b = fn()
        b.save(os.path.join(tmp, "ee_%s.kicad_pcb" % name))  # fills the zones
        facts = ex.facts(b.b)
        for fmt in FORMATS:
            path = os.path.join(tmp, "ee_%s.%s" % (name, fmt))
            write(fmt, path, facts)
            try:
                found = rules_and_levels(make_judge(path, opts))
            except Exception as exc:
                bad.append("%s as .%s: %s: %s" % (name, fmt, type(exc).__name__, str(exc)[:120]))
                continue
            bad += ["%s as .%s: expected %s, got %s" % (name, fmt, r, sorted(found)) for r in fire if r not in found]
            bad += ["%s as .%s: %s must not fire" % (name, fmt, r) for r in quiet if r in found]
    return bad


def _sample(B, part="U1"):
    b = B(layers=4)
    b.track("DATA", [(5, 10), (20, 10), (25, 15)])
    b.arc("DATA", (25, 15), (30, 20), (25, 25))
    b.via("DATA", 25, 25)
    b.part(part, 20, 30, [(1, "DATA", 0, 0, 0.9, 0.5), (2, "GND", 1.6, 0, 0.9, 0.5)], value="10k")
    b.part("C9", 40, 30, [(1, "DATA", 0, 0, 0.9, 0.5), (2, "GND", 1.6, 0, 0.9, 0.5)], value="100n", side="B")
    b.zone("GND", pcbnew.In1_Cu, (1, 1, 59, 39))
    return b


def check_containers(tmp, make_judge, B):
    """The same board in every container, beside a second, emptier board."""
    b = _sample(B)
    ref = os.path.join(tmp, "containers.kicad_pcb")
    b.save(ref)
    f = ex.facts(b.b)
    small = B()
    small.track("X", [(5, 5), (9, 5)])
    g = ex.facts(small.b)
    boards = [("Empty one", g), ("Main", f)]
    files = {}
    for ext, writer in (("epro", ex.write_epro), ("eprj", ex.write_eprj), ("epro2", ex.write_epro2)):
        files[ext] = os.path.join(tmp, "box." + ext)
        writer(files[ext], boards)
    files["eprj3"] = ex.write_eprj3(os.path.join(tmp, "Box project"), boards)
    files["folder"] = os.path.dirname(files["eprj3"])
    files["epcb2"] = os.path.join(files["folder"], "pcb", "Main.epcb2")
    unzipped = os.path.join(tmp, "unzipped")
    import zipfile
    with zipfile.ZipFile(files["epro"]) as zf:
        zf.extractall(unzipped)
    files["epcb"] = os.path.join(unzipped, "PCB", "pcb1.epcb")

    def shape(j):
        return {"pads": sorted((p["ref"], p["num"], p["net"], round(p["x"], 2), round(p["y"], 2), round(p["w"], 2),
                                round(p["h"], 2), p["side"]) for p in j.pads),
                "vias": sorted((v["net"], round(v["x"], 2), round(v["y"], 2), round(v["drill"], 2), round(v["dia"], 2))
                               for v in j.vias),
                "length": round(sum(math.hypot(t["x1"] - t["x2"], t["y1"] - t["y2"]) for t in j.tracks), 1),
                "nets": sorted(j.nets), "size": [round(v, 2) for v in j.size_mm],
                "layers": [j.layer_name[l] for l in j.copper_layers],
                "values": sorted(fp.GetValue() for fp in j.footprints),
                "gnd": [round(a / 100.0, 1) for a in j.gnd_area.values()]}

    want, bad = shape(make_judge(ref, {})), []
    for name, path in files.items():
        before = {p: (os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in files.values()}
        try:
            j = make_judge(path, {})
        except (Exception, SystemExit) as exc:
            bad.append("container .%s: %s: %s" % (name, type(exc).__name__, str(exc)[:140]))
            continue
        got = shape(j)
        bad += ["container .%s: %s is %s, KiCad has %s" % (name, k, str(got[k])[:260], str(want[k])[:260])
                for k in want if got[k] != want[k]]
        if before != {p: (os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in files.values()}:
            bad.append("container .%s: reading it changed a file" % name)
        if name in ("epro", "eprj", "epro2", "eprj3", "folder"):
            rows = [r for r in j.report()["coverage"] if "Empty one" in r["detail"]]
            if not rows:
                bad.append("container .%s: the board that was not judged is not named in the coverage" % name)
            try:
                other = make_judge(path, {"pcb": "empty ONE"})
                if other.nets != ["X"]:
                    bad.append("container .%s: --pcb picked nets %s" % (name, other.nets))
            except (Exception, SystemExit) as exc:
                bad.append("container .%s: --pcb: %s: %s" % (name, type(exc).__name__, str(exc)[:140]))
            try:
                make_judge(path, {"pcb": "nope"})
                bad.append("container .%s: an unknown --pcb name must be an error" % name)
            except (Exception, SystemExit) as exc:
                if "Main" not in str(exc):
                    bad.append("container .%s: the --pcb error does not list the boards: %s" % (name, exc))
    leftovers = [n for n in os.listdir(tmp) if n.startswith("box.eprj-")]
    if leftovers:
        bad.append("container .eprj: SQLite left files behind: %s" % leftovers)
    return bad


def _v4(rows, docs=()):
    """docs: [(docType, uuid, rows)], then the PCB rows."""
    out = []
    for kind, uuid, body in list(docs) + [("PCB", "p", rows)]:
        out.append((("DOCHEAD", None), {"docType": kind, "uuid": uuid}))
        out += [((t, i), b) for t, i, b in body]
    return "".join(json.dumps({"type": h[0], "ticket": n, "id": h[1]}) + "||" + json.dumps(b) + "|\n"
                   for n, (h, b) in enumerate(out))


def _save(tmp, name, text):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


OUTLINE = ("POLY", "o", {"layerId": 11, "path": ["R", 0, 0, 2000, 2000, 0, 0]})


class Want:
    def __init__(self, label):
        self.label, self.bad = label, []

    def __call__(self, name, got, expected, tol=0.01):
        if isinstance(expected, float):
            ok = isinstance(got, (int, float)) and abs(got - expected) <= tol
        else:
            ok = got == expected
        if not ok:
            self.bad.append("%s: %s is %r, want %r" % (self.label, name, got, expected))


def check_shapes(tmp, make_judge, B):
    """Curves, cut-outs and copper drawn with every shape the format has."""
    q = 100 * math.sqrt(0.5)
    fp = [("PAD", "e1", {"layerId": 1, "num": "1", "centerX": 0, "centerY": 0, "padAngle": 0, "hole": None,
                         "defaultPad": {"padType": "RECT", "width": 100, "height": 20, "radius": 0}, "plated": True}),
          ("POLY", "s1", {"layerId": 48, "width": 2, "path": ["R", -100, 50, 200, 100, 0, 0]}),
          ("REGION", "k1", {"layerId": 1, "path": [["R", 100, 50, 300, 100, 0, 0]], "regionType": "PROHIBIT",
                            "prohibitType": ["COPPER", "TRACK"]})]
    dev = [("META", "META", {"title": "DEV", "attributes": {"Name": "={Manufacturer Part}", "Manufacturer Part": "PESD5V0",
                                                            "Value": ""}})]
    rows = [
        OUTLINE,
        ("RULE", '["RULE", "BLIND", "B1"]', {"ruleState": "NORMAL", "ruleContext": {"blinds": {"content": [
            {"name": "B1", "staLayerId": 1, "endLayerId": 15, "viaSizeRule": ""}]}}}),
        ("LAYER", '["LAYER", 15]', {"layerId": 15, "layerType": "SIGNAL", "use": True}),
        ("LAYER", '["LAYER", 16]', {"layerId": 16, "layerType": "SIGNAL", "use": True}),
        ("LINE", "l1", {"netName": "A", "layerId": 1, "startX": 100, "startY": -300, "endX": 300, "endY": -300, "width": 10}),
        ("ARC", "a1", {"netName": "A", "layerId": 1, "startX": 300, "startY": -300, "endX": 500, "endY": -300, "angle": 180, "width": 10}),
        ("POLY", "p1", {"netName": "B", "layerId": 1, "width": 12, "path": [100, -900, "L", 200, -900, "ARC", -90, 300, -1000]}),
        ("FILL", "f1", {"netName": "GND", "layerId": 2, "path": [["CIRCLE", 1000, -1000, 100]]}),
        ("FILL", "f2", {"netName": "RAIL", "layerId": 2, "path": [["R", 1500, -1000, 200, 100, 45, 0]]}),
        ("FILL", "f3", {"netName": "TWO", "layerId": 2, "path": [["R", 100, -1500, 100, 100, 0, 0], ["R", 400, -1500, 100, 100, 0, 0]]}),
        ("FILL", "f4", {"netName": "BEZ", "layerId": 2, "path": [[1000, -1500, "C", 1000, -1400, 1200, -1400, 1200, -1500, "L", 1000, -1500]]}),
        ("FILL", "slot", {"netName": "", "layerId": 12, "path": [["R", 800, -200, 200, 100, 0, 0]]}),
        ("TEARDROP", "td", {"netName": "A", "layerId": 1, "path": [100, -300, "L", 140, -290, 140, -310, 100, -300]}),
        ("VIA", "v1", {"netName": "A", "ruleName": "B1", "centerX": 300, "centerY": -300, "holeDiameter": 8, "viaDiameter": 18}),
        ("COMPONENT", "c1", {"layerId": 2, "x": 1200, "y": -300, "angle": 30, "attrs": {}}),
        ("ATTR", "x1", {"parentId": "c1", "key": "Footprint", "value": "fp"}),
        ("ATTR", "x2", {"parentId": "c1", "key": "Device", "value": "dv"}),
        ("ATTR", "x3", {"parentId": "c1", "key": "Designator", "value": "D1"}),
        ("PAD_NET", '["PAD_NET", "c1", "1", "e1"]', {"padNet": "A"}),
        ("COMPONENT", "c2", {"layerId": 1, "x": 1200, "y": -600, "angle": 0, "attrs": {}}),
        ("ATTR", "y1", {"parentId": "c2", "key": "Designator", "value": "U7"}),
        ("ATTR", "y2", {"parentId": "c2", "key": "Footprint", "value": "not embedded"}),
        ("POUR", "g", {"netName": "GND", "layerId": 1, "path": [["R", 1000, -1000, 800, 800, 0, 0]],
                       "pourType": {"pourType": "SOLID", "fineness": 8}}),
        ("POURED", '["POURED", "g"]', {"pourFill": [
            {"id": "a", "fill": True, "path": [[100, -100, "L", 180, -100, 180, -180, 100, -180, 100, -100],
                                               [120, -120, "L", 160, -120, 160, -160, 120, -160, 120, -120]]},
            {"id": "b", "fill": False, "strokeWidth": 1, "path": [[118, -140, "L", 132, -140]]}]}),
    ]
    j = make_judge(_save(tmp, "shapes.epcb2", _v4(rows, [("FOOTPRINT", "fp", fp), ("DEVICE", "dv", dev)])), {})
    w = Want("easyeda shapes")

    def length(net, layer=None):
        return sum(math.hypot(t["x1"] - t["x2"], t["y1"] - t["y2"]) for t in j.tracks if t["net"] == net)

    def area(net):
        return sum(sum(z["areas"].values()) for z in j.zones if z["net"] == net and z["name"] != "teardrop")

    def hit(net, layer, x, y):
        v = pcbnew.VECTOR2I(pcbnew.FromMM(x * MIL), pcbnew.FromMM(-y * MIL))
        return any(p.Contains(v) for p in j.zone_net_polys.get((net, layer), []))

    top, bottom = j.copper_layers[0], j.copper_layers[-1]
    w("line plus half circle", length("A"), (200 + math.pi * 100) * MIL, 0.06)
    w("polyline copper with a quarter arc", length("B"), (100 + math.pi * 50) * MIL, 0.05)
    ys = [t["y1"] for t in j.tracks if t["net"] == "A"]
    w("a counter-clockwise half circle from left to right dips down", max(ys), 400 * MIL, 0.02)
    w("circle fill", hit("GND", bottom, 1090, -1000) and not hit("GND", bottom, 1080, -1080), True)
    # The rectangle turns about its top-left corner, counter-clockwise.
    w("rotated rectangle", hit("RAIL", bottom, 1500 + 150 * 0.7071 + 50 * 0.7071, -1000 + 150 * 0.7071 - 50 * 0.7071), True)
    w("rotated rectangle leaves its unrotated place", hit("RAIL", bottom, 1690, -1090), False)
    w("two separate fills in one record", area("TWO"), 2 * (100 * MIL) ** 2, 0.05)
    w("bezier edge", hit("BEZ", bottom, 1100, -1440), True)
    w("slot region is a cut-out", j._inside(900 * MIL, 250 * MIL), False)
    w("board beside the cut-out", j._inside(900 * MIL, 350 * MIL), True)
    w("teardrop is copper of its net", hit("A", top, 130, -300), True)
    w("blind via layers", [j.layer_name[j.vias[0]["top"]], j.layer_name[j.vias[0]["bottom"]]], ["F.Cu", "In1.Cu"])
    w("pour copper reaches half its fineness past the stored line", hit("GND", top, 997, -1400), True)
    w("pour copper ends there", hit("GND", top, 994, -1400), False)
    w("pour hole", hit("GND", top, 1500, -1500), False)
    w("thermal spoke inside the hole", hit("GND", top, 1250, -1400), True)
    pad = next((p for p in j.pads if p["ref"] == "D1"), None) or {}
    w("pad size stays in the pad's own axes", [round(pad.get("w", 0) / MIL), round(pad.get("h", 0) / MIL)], [100, 20])
    c, s = 40 * math.cos(math.radians(30)), 40 * math.sin(math.radians(30))
    w("rotated pad on the bottom: end of the long axis",
      bool(pad) and j._in_pad(pad, (1200 + c) * MIL, (300 - s) * MIL), True)
    w("rotated pad on the bottom: mirrored end is bare board",
      bool(pad) and j._in_pad(pad, (1200 + c) * MIL, (300 + s) * MIL), False)
    w("bottom pad layer", pad.get("layers"), [bottom])
    w("value from the device", [fp.GetValue() for fp in j.footprints if fp.GetReference() == "D1"], ["PESD5V0"])
    w("keep-out inside a footprint", len(j.rule_areas), 1)
    rows = {r["area"]: r for r in j.report()["coverage"]}
    w("part without its footprint is named", any("U7" in r["detail"] and not r["judged"] for r in rows.values()), True)
    w("thickness that is not in the file is said", any("thickness" in a.lower() and not r["judged"] for a, r in rows.items()), True)
    # v2 stores the arc angles of a FILL ten times too large
    v2 = [["DOCTYPE", "PCB", "1.8"], ["POLY", "o", 0, "", 11, 4, ["R", 0, 0, 2000, 2000, 0, 0], 0],
          ["FILL", "f", 0, "GND", 1, 0.2, 0, [[900, -1000, "ARC", 1800, 1100, -1000, "ARC", 1800, 900, -1000]], 0],
          ["REGION", "r", 0, 1, 0.2, [5, 7], [["R", 100, -100, 200, 200, 0, 0]], 0],
          ["REGION", "s", 0, 1, 0.2, [2], [["R", 500, -100, 200, 200, 0, 0]], 0]]
    j = make_judge(_save(tmp, "fill.epcb", "\n".join(json.dumps(r) for r in v2)), {})
    top = j.copper_layers[0]
    w("v2 fill circle", [hit("GND", top, 1000, -1090), hit("GND", top, 1000, -910), hit("GND", top, 1080, -1080)], [True, True, False])
    w("v2 prohibit flags", [(z["forbid"]["tracks"], z["forbid"]["footprints"]) for z in j.rule_areas], [(True, False), (False, True)])
    return w.bad


def check_rules_from_file(tmp, make_judge, B):
    """Track rules, pairs and thickness come from the file, or are not claimed."""
    def rule(kind, name, state, **ctx):
        return ("RULE", json.dumps(["RULE", kind, name]), {"ruleState": state, "ruleContext": ctx})

    def track(name, state, lo, mid):
        return rule("TRACK", name, state, track={"content": [{"layerId": 1, "stroMin": lo, "stroDef": mid, "stroMax": 100}]})

    def net(name, pair=None, pos=False):
        return ("NET", json.dumps(["NET", name]), {"differentialName": pair, "isPositiveNet": pos, "equalLengthGroupName": None})

    def line(rid, n, y, w=10):
        return ("LINE", rid, {"netName": n, "layerId": 1, "startX": 300, "startY": y, "endX": 1500, "endY": y, "width": w})

    rows = [OUTLINE, track("one", "DEFAULT", 5, 10), track("RF", "NORMAL", 10, 14.1732),
            rule("SAFE", "s", "DEFAULT", safeSpacing=[{"layerId": 1, "content": [[4.0157], [6, 6]]}]),
            ("RULE_SELECTOR", '["RULE_SELECTOR", ["NET", "MATCH_OUT"]]', {"ruleOrder": 4, "ruleKeyValue": {"TRACK": "RF"}}),
            net("MATCH_OUT"), net("LANE0_A", "LANE0", True), net("LANE0_B", "LANE0", False),
            line("1", "MATCH_OUT", -300, 14.1732), line("2", "LANE0_A", -500), line("3", "LANE0_B", -516), line("4", "DATA", -900, 7),
            line("5", "THIN", -1100, 4)]
    j = make_judge(_save(tmp, "rules.epcb2", _v4(rows)), {})
    w = Want("easyeda rules")
    w("class assigned to a net", (j.netclass.get("MATCH_OUT") or {}).get("name"), "RF")
    w("class width in mm", (j.netclass.get("MATCH_OUT") or {}).get("width"), 0.36, 0.001)
    w("clearance in mm", (j.netclass.get("DATA") or {}).get("clearance"), 0.102, 0.001)
    w("RF class makes an RF net", "MATCH_OUT" in j._rf_nets(), True)
    w("pair named in the file", [sorted(p) for p in j.diff_pairs()], [["LANE0_A", "LANE0_B"]])
    s06 = " ".join(f["evidence"] for f in j.findings if f["rule"] == "S06")
    w("S06 reads the rule's minimum, not its default width", ("THIN" in s06, "DATA" in s06), (True, False))
    j = make_judge(_save(tmp, "norules.epcb2", _v4([OUTLINE, line("1", "DATA", -300, 3)])), {})
    w("no class is made up", j.netclass.get("DATA"), {"name": "?", "width": 0.0, "clearance": 0.0})
    w("no S06 without a class", any(f["rule"] == "S06" for f in j.findings), False)
    return w.bad


def check_standard(tmp, make_judge, B):
    """EasyEDA Standard: the shapes as documented, compared with KiCad's importer."""
    def u(v):
        return v / 0.254

    shape = [
        "TRACK~1~10~~4000 3000 4240 3000 4240 3160 4000 3160 4000 3000~o~0",
        "TRACK~1~1~SIG~4020 3020 4060 3020~t~0", "TRACK~1~21~IN~4020 3030 4060 3030~t2~0",
        "ARC~1~1~SIG~M4060 3020 A20 20 0 0 1 4080 3040~~a~0", "VIA~4080~3040~2.4~SIG~0.6~v~0",
        "HOLE~4100~3100~4~h~0",
        "PAD~OVAL~4120~3040~10~5~1~SIG~1~0~4115 3040 4125 3040~30~p1~0~~Y~0~0~0.2~4120,3040",
        "PAD~ELLIPSE~4140~3040~10~8~11~GND~2~2~4140 3040~0~p2~5~4139 3040 4141 3040~N~0~0~0.2~4140,3040",
        "COPPERAREA~1~1~GND~M4010 3110 L4100 3110 L4100 3150 L4010 3150 Z~1~solid~c1~spoke~none~"
        + json.dumps([["M4012 3112 L4098 3112 L4098 3148 L4012 3148 Z M4030 3120 L4050 3120 L4050 3140 L4030 3140 Z"]])
        + "~0~~0~1~1~1~0",
        "COPPERAREA~1~2~EMPTY~M4010 3010 L4230 3010 L4230 3150 L4010 3150 Z~1~solid~c2~spoke~none~[]~0~~0~1~1~1~0",
        "SOLIDREGION~1~SIG~M4150 3100 L4160 3100 L4160 3110 L4150 3110 Z~solid~r1~~~~0",
        "SOLIDREGION~11~~M4180 3100 L4190 3100 L4190 3110 L4180 3110 Z~npth~r2~~~~0",
        "SOLIDREGION~2~~M4200 3100 L4210 3100 L4210 3110 L4200 3110 Z~cutout~r3~~~~0",
        "TEXT~L~4100~3050~0.8~0~0~3~~8~Radio rev C~M 0 0~~x~~0~"]
    doc = {"head": {"docType": "3"}, "canvas": "CA~1000~1000~#000000~yes~#FFFFFF~10~1000~1000~line~0.5~mm~1~45~visible~0.5~4000~3000~0~yes",
           "shape": shape, "layers": ["1~TopLayer~#F00~true~true~true~", "2~BottomLayer~#00F~true~false~true~",
                                      "21~Inner1~#999~true~false~true~~", "22~Inner2~#080~true~false~true~~", "23~Inner3~#0F0~false~false~false~~"],
           "DRCRULE": {"Default": {"trackWidth": 1, "clearance": 0.6}}}
    path = _save(tmp, "shapes_std.json", json.dumps(doc))
    j = make_judge(path, {})
    w = Want("easyeda std")
    top, bottom = j.copper_layers[0], j.copper_layers[-1]

    def hit(net, layer, x, y):
        v = pcbnew.VECTOR2I(pcbnew.FromMM(x * 0.254), pcbnew.FromMM(y * 0.254))
        return any(p.Contains(v) for p in j.zone_net_polys.get((net, layer), []))

    w("copper layers in use", [j.layer_name[l] for l in j.copper_layers], ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"])
    w("track and arc length", sum(math.hypot(t["x1"] - t["x2"], t["y1"] - t["y2"]) for t in j.tracks if t["net"] == "SIG"),
      (40 + math.pi * 10) * 0.254, 0.05)
    holes = [p for p in j.pads if p["npth"] and p["w"] == p["drill"]]
    w("HOLE stores a radius", holes and holes[0]["drill"], 2.032)
    p1 = next((p for p in j.pads if p["num"] == "1"), {})
    w("pad rotation", p1.get("angle"), 30.0)
    p2 = next((p for p in j.pads if p["num"] == "2"), {})
    w("slot and plating", [round(p2.get("drill", 0), 2), round(p2.get("drill_h", 0), 2), p2.get("npth")], [1.27, 1.02, True])
    w("poured copper", [hit("GND", top, 20, 130), hit("GND", top, 40, 130), hit("GND", top, 11, 111)], [True, False, False])
    w("a pour saved without a fill has no copper", hit("EMPTY", bottom, 100, 100), False)
    w("solid region is copper", hit("SIG", top, 155, 105), True)
    w("npth region is a cut-out", j._inside(185 * 0.254, 105 * 0.254), False)
    w("cutout region only keeps pours away", [(z["forbid"]["tracks"], z["forbid"]["vias"]) for z in j.rule_areas], [(False, False)])
    w("board text", "M11" in {f["rule"] for f in j.findings}, False)
    w("rule from DRCRULE", (j.netclass.get("SIG") or {}).get("width"), 0.254, 0.001)
    # The same file through KiCad's own importer.
    k = pcbnew.PCB_IO_MGR.Load(pcbnew.PCB_IO_MGR.EASYEDA, path)
    bb = k.GetBoardEdgesBoundingBox()
    ox, oy = pcbnew.ToMM(bb.GetCenter().x) - 120 * 0.254, pcbnew.ToMM(bb.GetCenter().y) - 80 * 0.254

    def kpads():
        for fp in k.GetFootprints():
            for p in fp.Pads():
                pos, size, drill = p.GetPosition(), p.GetSize(), p.GetDrillSize()
                yield tuple(round(v, 2) + 0.0 for v in (
                    pcbnew.ToMM(pos.x) - ox, pcbnew.ToMM(pos.y) - oy, pcbnew.ToMM(size.x), pcbnew.ToMM(size.y),
                    pcbnew.ToMM(drill.x), pcbnew.ToMM(drill.y), p.GetOrientationDegrees()))

    mine = sorted(tuple(round(p[key], 2) + 0.0 for key in ("x", "y", "w", "h", "drill", "drill_h", "angle")) for p in j.pads)
    w("pads as KiCad imports them", mine, sorted(kpads()))
    return w.bad


def _judge_in_fresh_process(path, with_pcbnew):
    """(rule, severity, net, evidence) of a run where pcbnew is or is not importable."""
    scripts = os.path.dirname(os.path.abspath(easyeda_loader.__file__))
    code = ("import sys, runpy\n%s\nsys.argv = ['pcb_judge.py', %r, '--no-drc', '--quiet', '--json', %r]\n"
            "sys.path.insert(0, %r)\nrunpy.run_path(%r, run_name='__main__')\n" % (
                "" if with_pcbnew else "sys.modules['pcbnew'] = None", path, path + ".out.json", scripts,
                os.path.join(scripts, "pcb_judge.py")))
    proc = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=120)
    if not os.path.exists(path + ".out.json"):
        return "no report: " + proc.stderr[-300:]
    with open(path + ".out.json", encoding="utf-8") as fh:
        data = json.load(fh)
    os.remove(path + ".out.json")
    return sorted((f["rule"], f["severity"], f["net"] or "", f["evidence"]) for f in data["findings"])


def check_interpreter(tmp, make_judge, B):
    """An EasyEDA board gives one answer, with KiCad's Python or without it."""
    b = B(layers=4)
    b.zone("GND", pcbnew.In1_Cu, (1, 1, 59, 39))
    b.zone("3V3", pcbnew.In2_Cu, (1, 1, 59, 39))
    b.track("RF_OUT", [(5, 10), (35, 10)], w=0.15, layer=pcbnew.B_Cu)
    b.track("SPI_SCK", [(5, 20), (20, 20)])
    b.via("SPI_SCK", 20, 20)
    b.track("SPI_SCK", [(20, 20), (35, 20)], layer=pcbnew.B_Cu)
    b.save(os.path.join(tmp, "interp.kicad_pcb"))
    path = os.path.join(tmp, "interp.epcb2")
    write("epcb2", path, ex.facts(b.b))
    with open(path, "a", encoding="utf-8") as fh:  # the PCB document is the last one, so this appends to it
        for z, (lid, mil, er) in enumerate(((1, 1.4, None), (361, 8.3, 4.4), (15, 0.6, None), (362, 42.0, 4.6),
                                            (16, 0.6, None), (363, 8.3, 4.4), (2, 1.4, None))):
            fh.write(json.dumps({"type": "LAYER_PHYS", "ticket": 9000 + z, "id": json.dumps(["LAYER_PHYS", lid])}) + "||"
                     + json.dumps({"thickness": mil, "permittivity": er, "zIndex": z}) + "|\n")
    one, two = _judge_in_fresh_process(path, True), _judge_in_fresh_process(path, False)
    if one != two or not isinstance(one, list) or not one:
        only = [r for r in one if r not in two], [r for r in two if r not in one]
        return ["interpreter: findings differ with and without pcbnew: %s" % (only,)]
    return []


FAKE_CLI = """#!%s
import json, sys
if sys.argv[1:3] == ["session", "list"]:
    print(json.dumps({"ok": True, "value": [{"sessionId": "s1", "status": "%s", "projectPath": %r}]}))
else:
    print(json.dumps({"ok": True, "value": {"state": %r, "totalCount": 3, "failedItems": %d, "violations": [
        {"ruleName": "safeClearance", "errorType": "Clearance Error", "layerIds": [1], "position": {"x": 1000, "y": -500},
         "obj1": "GND", "obj1Type": "Track", "obj2": "RF", "obj2Type": "Pad", "explanation": "Track to Pad too close",
         "minDistance": 0.5, "clearance": 0.6, "globalIndex": "a"},
        {"ruleName": "safeClearance", "errorType": "Clearance Error", "layerIds": [1], "position": {"x": 2000, "y": -500},
         "obj1": "5V", "obj1Type": "Track", "obj2": "RF", "obj2Type": "Pad", "explanation": "Track to Pad too close",
         "minDistance": 0.1, "clearance": 0.6, "globalIndex": "b"},
        {"ruleName": "", "errorType": "Connection Error", "layerIds": [1], "position": {"x": 100, "y": -100},
         "obj1": "NET7", "obj1Type": "Pad", "explanation": "Net not routed", "globalIndex": "c"}]}}))
"""


def check_easyeda_drc(tmp, make_judge, B):
    """The live DRC is read with the field names the client documents."""
    b = B()
    b.track("DATA", [(5, 5), (30, 5)])
    b.save(os.path.join(tmp, "eedrc.kicad_pcb"))
    index = ex.write_eprj3(os.path.join(tmp, "Live"), [("PCB1", ex.facts(b.b))])
    bad = []

    def run(state, failed, status="alive", project=index):
        cli = _save(tmp, "fake_cli.py", FAKE_CLI % (sys.executable, status, project, state, failed))
        os.chmod(cli, os.stat(cli).st_mode | stat.S_IXUSR)
        j = make_judge(index, {"no_drc": False, "drc": True, "easyeda_cli": cli})
        return j, j.run_drc()

    j, drc = run("failed", 0)
    found = {f["rule"]: f for f in j.findings if f["domain"] == "drc"}
    clear = next((f for r, f in found.items() if "clearance" in r.lower()), {})
    if not drc or drc["violations"] != 2 or drc["unconnected"] != 1:
        bad.append("easyeda drc: want 2 violations and 1 unrouted, got %s" % drc)
    if "0.025" not in clear.get("evidence", "") or clear.get("at") != [50.8, 12.7]:
        bad.append("easyeda drc: the tightest gap must be quoted in mm with its place, got %s %s" % (
            clear.get("evidence"), clear.get("at")))
    if "NET7" not in json.dumps([f for r, f in found.items() if "onnection" in r]):
        bad.append("easyeda drc: the unrouted net is not named: %s" % sorted(found))
    j, drc = run("incomplete", 2)
    row = next(r for r in j.report(drc)["coverage"] if r["area"] == "DRC")
    if row["judged"]:
        bad.append("easyeda drc: an incomplete check must not count as judged: %s" % row["detail"])
    j, drc = run("failed", 0, status="closed")
    if drc is not None:
        bad.append("easyeda drc: a closed session must not be used")
    return bad


def check_real_format_names(tmp, make_judge, B):
    """A file that is not a board fails with a sentence that names the formats."""
    bad = []
    for name, body in (("x.json", '{"docType": "1", "shape": []}'), ("x.epro", "not a zip"), ("x.eprj", "not sqlite"),
                       ("x.epcb2", "hello"), ("x.txt", "hello")):
        path = _save(tmp, name, body)
        try:
            make_judge(path, {})
            bad.append("bad input %s was accepted" % name)
        except ValueError as exc:
            if not re.search(r"EasyEDA|format", str(exc)):
                bad.append("bad input %s: unclear message: %s" % (name, exc))
        except (Exception, SystemExit) as exc:
            bad.append("bad input %s: %s instead of a clear error: %s" % (name, type(exc).__name__, str(exc)[:80]))
    return bad


def check_stale_pour(tmp, make_judge, B):
    """Copper of other nets inside the saved pour proves the pour is older than the routing."""
    bad = []
    for name, stale in (("fresh", False), ("stale", True)):
        b = B()
        b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 39))
        if not stale:
            b.via("DATA", 20, 20)
            b.track("DATA", [(5, 10), (55, 10)], layer=pcbnew.B_Cu)
        b.save(os.path.join(tmp, name + "_pour.kicad_pcb"))
        if stale:
            b.via("DATA", 20, 20)
            b.track("DATA", [(5, 10), (55, 10)], layer=pcbnew.B_Cu)
        for fmt in FORMATS:
            path = os.path.join(tmp, "%s_pour.%s" % (name, fmt))
            write(fmt, path, ex.facts(b.b))
            j = make_judge(path, {})
            j.check_stale_fill()
            if any(f["rule"] == "S11" for f in j.findings) != stale:
                bad.append("stale pour: S11 is wrong on the %s .%s board" % (name, fmt))
    return bad


CHECKS = (check_containers, check_shapes, check_rules_from_file, check_standard, check_interpreter, check_easyeda_drc,
          check_stale_pour, check_real_format_names)


def run(tmp, make_judge, B, cases):
    failures = check_every_case(tmp, make_judge, cases)
    for check in CHECKS:
        try:
            failures += check(tmp, make_judge, B)
        except Exception as exc:
            failures.append("%s: %s: %s" % (check.__name__, type(exc).__name__, str(exc)[:200]))
    return failures
