"""Write a pcbnew board as EasyEDA files, so every rule case also runs on them.

Record layouts follow files saved by EasyEDA Pro (v4 append log and v2 arrays)
and, for EasyEDA Standard, the published format page plus KiCad's importer.
This module shares no code with scripts/easyeda_loader.py on purpose: a mistake
in one of them must not hide in the other.
"""
import base64
import gzip
import json
import math
import os
import sqlite3
import zipfile

import pcbnew

MIL = 25400.0  # nm
STROKE = 101600  # half of `fineness` 8 mil: pour copper reaches this far past the stored path


def _u(v):
    return round(v / MIL, 4)


def _xy(p):
    return _u(p.x), -_u(p.y)


def _sweep(s, m, e):
    """Signed arc angle in degrees, counter-clockwise positive, y up."""
    ax, ay, bx, by, cx, cy = s[0], s[1], m[0], m[1], e[0], e[1]
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    a0, a1 = math.atan2(ay - uy, ax - ux), math.atan2(cy - uy, cx - ux)
    ccw = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0
    span = math.degrees(a1 - a0) % 360.0
    return span if ccw else span - 360.0


def facts(board):
    """The board as plain numbers in mil, y up, layers in EasyEDA Pro numbers."""
    copper = [l for l in board.GetEnabledLayers().Seq() if pcbnew.IsCopperLayer(l)]
    inner = sorted(l for l in copper if l not in (pcbnew.F_Cu, pcbnew.B_Cu))
    lid = {pcbnew.F_Cu: 1, pcbnew.B_Cu: 2, pcbnew.F_SilkS: 3, pcbnew.B_SilkS: 4}
    lid.update({l: 15 + i for i, l in enumerate(inner)})
    out = {"inner": len(inner), "tracks": [], "arcs": [], "vias": [], "parts": [], "zones": [], "texts": [], "edges": []}
    for d in board.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts:
            out["edges"].append(_xy(d.GetStart()) + _xy(d.GetEnd()))
        elif hasattr(d, "GetText") and d.GetLayer() in lid:
            out["texts"].append((d.GetText(), lid[d.GetLayer()]) + _xy(d.GetPosition()))
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            out["vias"].append((t.GetNetname(),) + _xy(t.GetPosition()) + (_u(t.GetDrillValue()), _u(t.GetWidth(pcbnew.F_Cu))))
        else:
            s, e = _xy(t.GetStart()), _xy(t.GetEnd())
            if t.GetClass() == "PCB_ARC":
                out["arcs"].append((t.GetNetname(), lid[t.GetLayer()]) + s + e + (_sweep(s, _xy(t.GetMid()), e), _u(t.GetWidth())))
            else:
                out["tracks"].append((t.GetNetname(), lid[t.GetLayer()]) + s + e + (_u(t.GetWidth()),))
    for fp in board.GetFootprints():
        bottom = fp.GetLayer() == pcbnew.B_Cu
        cx, cy = _xy(fp.GetPosition())
        pads = []
        for p in fp.Pads():
            x, y = _xy(p.GetPosition())
            ang = p.GetOrientation().AsDegrees()
            drill = _u(p.GetDrillSize().x)
            pads.append({"num": p.GetNumber(), "net": p.GetNetname(), "x": x - cx, "y": (cy - y) if bottom else (y - cy),
                         "angle": -ang if bottom else ang, "w": _u(p.GetSize().x), "h": _u(p.GetSize().y),
                         "drill": drill, "layer": 12 if drill else 1,
                         "plated": p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH})
        out["parts"].append({"ref": fp.GetReference(), "value": fp.GetValue(), "bottom": bottom, "x": cx, "y": cy, "pads": pads})
    for z in board.Zones():
        o = z.Outline().Outline(0)
        rec = {"net": z.GetNetname(), "layer": lid[z.GetLayer()], "fill": None, "exact": None,
               "outline": [_xy(o.CPoint(i)) for i in range(o.PointCount())]}
        poly = z.GetFilledPolysList(z.GetLayer())
        if poly.OutlineCount():
            exact = pcbnew.SHAPE_POLY_SET(poly)
            exact.Unfracture()
            thin = pcbnew.SHAPE_POLY_SET(exact)
            thin.Inflate(-STROKE, pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 5000)
            rec["exact"], rec["fill"] = _rings(exact), _rings(thin)
        out["zones"].append(rec)
    return out


def _rings(poly):
    def pts(c):
        return [_xy(c.CPoint(i)) for i in range(c.PointCount())]
    return [[pts(poly.Outline(i))] + [pts(poly.Hole(i, h)) for h in range(poly.HoleCount(i))]
            for i in range(poly.OutlineCount())]


def _path(pts, k=1.0):
    ring = list(pts) + [pts[0]]
    flat = [round(v * k, 5) for p in ring for v in p]
    return flat[:2] + ["L"] + flat[2:]


def _layers(f):
    return [(1, "TOP"), (2, "BOTTOM"), (3, "TOP_SILK"), (4, "BOT_SILK"), (11, "OUTLINE"), (12, "MULTI")] + [
        (15 + i, "SIGNAL") for i in range(f["inner"])]


# ------------------------------------------------------------------ Pro v4
def v4_text(f, title="PCB1", uuid="pcb1"):
    rows = []

    def add(kind, rid, body):
        rows.append(json.dumps({"type": kind, "ticket": len(rows), "id": rid}) + "||" + json.dumps(body) + "|")

    for i, part in enumerate(f["parts"]):
        add("DOCHEAD", None, {"docType": "DEVICE", "uuid": "%s-dev%d" % (uuid, i)})
        add("META", "META", {"title": "part %d" % i, "attributes": {"Name": "={Value}", "Value": part["value"]}})
        add("DOCHEAD", None, {"docType": "FOOTPRINT", "uuid": "%s-fp%d" % (uuid, i)})
        for n, p in enumerate(part["pads"]):
            hole = {"holeType": "ROUND", "width": p["drill"], "height": p["drill"]} if p["drill"] else None
            add("PAD", "e%d" % n, {"layerId": p["layer"], "num": p["num"], "netName": "", "centerX": p["x"],
                                   "centerY": p["y"], "padAngle": p["angle"], "hole": hole,
                                   "defaultPad": {"padType": "RECT", "width": p["w"], "height": p["h"], "radius": 0},
                                   "specialPad": [], "relativeAngle": 0, "plated": p["plated"]})
    add("DOCHEAD", None, {"docType": "PCB", "uuid": uuid})
    add("META", "META", {"title": title})
    add("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "unit": "mm"})
    for lid, kind in _layers(f) + [(15 + f["inner"], "SIGNAL")]:
        add("LAYER", json.dumps(["LAYER", lid]), {"layerId": lid, "layerType": kind, "use": lid < 15 + f["inner"]})
    add("RULE", json.dumps(["RULE", "SAFE", "Default"]), {"ruleState": "DEFAULT", "ruleContext": {
        "unit": "mm", "safeSpacing": [{"layerId": 1, "isOpen": True, "content": [[6], [6, 6]]}]}})
    add("RULE", json.dumps(["RULE", "TRACK", "Default"]), {"ruleState": "DEFAULT", "ruleContext": {
        "unit": "mm", "track": {"isOpen": True, "content": [{"layerId": 1, "stroMin": 3, "stroDef": 7.874, "stroMax": 100}]}}})
    xs = [v for e in f["edges"] for v in (e[0], e[2])]
    ys = [v for e in f["edges"] for v in (e[1], e[3])]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    add("POLY", "outline", {"layerId": 11, "netName": "", "width": 4, "polyType": "BOARD_OUTLINE",
                            "path": _path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])})
    n = 0
    for net, lid, ax, ay, bx, by, w in f["tracks"]:
        n += 1
        add("LINE", "l%d" % n, {"netName": net, "layerId": lid, "startX": ax, "startY": ay, "endX": bx, "endY": by, "width": w})
    for net, lid, ax, ay, bx, by, sweep, w in f["arcs"]:
        n += 1
        add("ARC", "l%d" % n, {"netName": net, "layerId": lid, "startX": ax, "startY": ay, "endX": bx, "endY": by,
                               "angle": sweep, "width": w, "arcType": "DOT"})
    for net, x, y, drill, dia in f["vias"]:
        n += 1
        add("VIA", "v%d" % n, {"netName": net, "ruleName": "", "centerX": x, "centerY": y, "holeDiameter": drill,
                               "viaDiameter": dia, "viaType": "NORMAL", "unusedInnerLayers": []})
    for i, part in enumerate(f["parts"]):
        cid = "c%d" % i
        add("COMPONENT", cid, {"layerId": 2 if part["bottom"] else 1, "x": part["x"], "y": part["y"], "angle": 0, "attrs": {}})
        for key, value in (("Footprint", "%s-fp%d" % (uuid, i)), ("Designator", part["ref"]), ("Device", "%s-dev%d" % (uuid, i))):
            add("ATTR", cid + key, {"parentId": cid, "key": key, "value": value})
        for k, p in enumerate(part["pads"]):
            add("PAD_NET", json.dumps(["PAD_NET", cid, p["num"], "e%d" % k]), {"padNet": p["net"]})
    for i, z in enumerate(f["zones"]):
        add("POUR", "z%d" % i, {"netName": z["net"], "layerId": z["layer"], "name": "", "order": i, "width": 8,
                                "path": [_path(z["outline"])], "pourType": {"pourType": "SOLID", "fineness": 8}})
        if z["fill"]:
            add("POURED", json.dumps(["POURED", "z%d" % i]), {"pourFill": [
                {"id": "s%d" % k, "fill": True, "path": [_path(r, 0.1) for r in rings]} for k, rings in enumerate(z["fill"])]})
    for i, (text, lid, x, y) in enumerate(f["texts"]):
        add("STRING", "t%d" % i, {"layerId": lid, "x": x, "y": y, "text": text})
    return "\n".join(rows) + "\n"


# ------------------------------------------------------------------ Pro v2
def v2_docs(f, uuid="pcb1"):
    """(pcb text, {footprint uuid: text}, {device uuid: attributes})"""
    fps, devices = {}, {}
    rows = [["DOCTYPE", "PCB", "1.8"], ["CANVAS", 0, 0, "mm", 5, 5, 5, 5, 1, 1, 0, 0, 5]]
    for lid, kind in _layers(f) + [(15 + f["inner"], "SIGNAL")]:
        rows.append(["LAYER", lid, kind, kind, 3 if lid < 15 + f["inner"] else 0, "#ff0000", 1, "#7f0000", 1])
    rows += [["RULE", "1", "Default", 1, ["mm", [[6], [6, 6]]]], ["RULE", "3", "Default", 1, ["mm", 3, 7.874, 100]]]
    for net in sorted({t[0] for t in f["tracks"] + f["arcs"] + f["vias"]}):
        rows.append(["NET", net, None, None, 1, None, 0, None])
    xs = [v for e in f["edges"] for v in (e[0], e[2])]
    ys = [v for e in f["edges"] for v in (e[1], e[3])]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    rows.append(["POLY", "outline", 0, "", 11, 4, _path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), 0])
    n = 0
    for net, x, y, drill, dia in f["vias"]:
        n += 1
        rows.append(["VIA", "v%d" % n, 0, net, "", x, y, drill, dia, 0, None, None, 0, []])
    for net, lid, ax, ay, bx, by, w in f["tracks"]:
        n += 1
        rows.append(["LINE", "l%d" % n, 0, net, lid, ax, ay, bx, by, w, 0])
    for net, lid, ax, ay, bx, by, sweep, w in f["arcs"]:
        n += 1
        rows.append(["ARC", "l%d" % n, 0, net, lid, ax, ay, bx, by, sweep, w, 0])
    for i, z in enumerate(f["zones"]):
        rows.append(["POUR", "z%d" % i, 0, z["net"], z["layer"], 0.2, "z%d" % i, i, [_path(z["outline"])], ["SOLID", 8], 0, 0])
        for k, rings in enumerate(z["fill"] or []):
            rows.append(["POURED", "p%d_%d" % (i, k), "z%d" % i, 0, True, [_path(r, 0.1) for r in rings]])
    for i, (text, lid, x, y) in enumerate(f["texts"]):
        rows.append(["STRING", "t%d" % i, 0, lid, x, y, text, "default", 40, 6, 0, 0, 3, 0, 0, 0, 0, 0])
    for i, part in enumerate(f["parts"]):
        cid, fp, dev = "c%d" % i, "%s-fp%d" % (uuid, i), "%s-dev%d" % (uuid, i)
        rows.append(["COMPONENT", cid, 0, 2 if part["bottom"] else 1, part["x"], part["y"], 0, {}, 0, None])
        for key, value in (("Designator", part["ref"]), ("Device", dev)):
            rows.append(["ATTR", cid + key, 0, cid, 3, part["x"], part["y"], key, value, 0, 0, "default", 40, 6, 0, 0, 5, 0, 0, 0, 0, 0])
        pads = [["DOCTYPE", "FOOTPRINT", "1.8"]]
        for k, p in enumerate(part["pads"]):
            pads.append(["PAD", "e%d" % k, 0, "", p["layer"], p["num"], p["x"], p["y"], p["angle"],
                         ["ROUND", p["drill"], p["drill"]] if p["drill"] else None, ["RECT", p["w"], p["h"], 0], [],
                         0, 0, 0, 1 if p["plated"] else 0, 0, 0, 0, 0, 0])
            rows.append(["PAD_NET", cid, p["num"], p["net"], "e%d" % k])
        fps[fp] = "\n".join(json.dumps(r) for r in pads)
        devices[dev] = {"title": "part", "attributes": {"Footprint": fp, "Name": "={Value}", "Value": part["value"]}}
    return "\n".join(json.dumps(r) for r in rows), fps, devices


def _merge(boards):
    pcbs, fps, devices = {}, {}, {}
    for i, (title, f) in enumerate(boards):
        text, a, b = v2_docs(f, "pcb%d" % i)
        pcbs["pcb%d" % i] = (title, text)
        fps.update(a)
        devices.update(b)
    return pcbs, fps, devices


def write_epro(path, boards):
    """boards: [(title, facts)]"""
    pcbs, fps, devices = _merge(boards)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project.json", json.dumps({"pcbs": {u: t for u, (t, _) in pcbs.items()}, "devices": devices,
                                                "footprints": {u: {"title": u} for u in fps}}))
        for u, (_, text) in pcbs.items():
            zf.writestr("PCB/%s.epcb" % u, text)
        for u, text in fps.items():
            zf.writestr("FOOTPRINT/%s.efoo" % u, text)


def write_eprj(path, boards):
    pcbs, fps, devices = _merge(boards)

    def pack(text):
        return "base64" + base64.b64encode(gzip.compress(text.encode("utf-8"))).decode("ascii")

    db = sqlite3.connect(path)
    db.execute("create table documents (uuid text, title text, docType int, dataStr text)")
    db.execute("create table components (uuid text, title text, docType int, dataStr text)")
    db.execute("create table attributes (key text, value text, device_uuid text)")
    for u, (title, text) in pcbs.items():
        db.execute("insert into documents values (?,?,3,?)", (u, title, pack(text)))
    for u, text in fps.items():
        db.execute("insert into components values (?,?,4,?)", (u, u, pack(text)))
    for u, dev in devices.items():
        for key, value in dev["attributes"].items():
            db.execute("insert into attributes values (?,?,?)", (key, value, u))
    db.commit()
    db.close()


def write_epro2(path, boards):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", "{}")
        zf.writestr("project.epru", "".join(v4_text(f, t, "pcb%d" % i) for i, (t, f) in enumerate(boards)))


def write_eprj3(folder, boards):
    """A project folder as the editor keeps it; returns the .eprj3 index file."""
    name = os.path.basename(folder)
    os.makedirs(os.path.join(folder, "pcb"))
    for i, (title, f) in enumerate(boards):
        with open(os.path.join(folder, "pcb", title + ".epcb2"), "w", encoding="utf-8") as fh:
            fh.write(v4_text(f, title, "pcb%d" % i))
    index = os.path.join(folder, name + ".eprj3")
    with open(index, "w", encoding="utf-8") as fh:
        json.dump({"name": name}, fh)
    return index


# ---------------------------------------------------------------- Standard
def write_std(path, f):
    """10 mil units, y down, canvas origin at 4000,3000."""
    def x(v):
        return round(4000 + v / 10.0, 5)

    def y(v):
        return round(3000 - v / 10.0, 5)

    def svg(pts):
        return "M " + " L ".join("%s %s" % (x(a), y(b)) for a, b in pts) + " Z"

    lay = {1: 1, 2: 2, 3: 3, 4: 4, 12: 11}
    lay.update({15 + i: 21 + i for i in range(f["inner"])})
    s, n = [], [0]

    def gid():
        n[0] += 1
        return "gge%d" % n[0]

    for ax, ay, bx, by in f["edges"]:
        s.append("TRACK~1~10~~%s %s %s %s~%s~0" % (x(ax), y(ay), x(bx), y(by), gid()))
    for net, lid, ax, ay, bx, by, w in f["tracks"]:
        s.append("TRACK~%s~%d~%s~%s %s %s %s~%s~0" % (w / 10, lay[lid], net, x(ax), y(ay), x(bx), y(by), gid()))
    for net, lid, ax, ay, bx, by, sweep, w in f["arcs"]:
        r = math.hypot(bx - ax, by - ay) / 2 / math.sin(math.radians(abs(sweep)) / 2) / 10
        s.append("ARC~%s~%d~%s~M %s %s A %s %s 0 %d %d %s %s~~%s~0" % (
            w / 10, lay[lid], net, x(ax), y(ay), r, r, abs(sweep) > 180, sweep < 0, x(bx), y(by), gid()))
    for net, vx, vy, drill, dia in f["vias"]:
        s.append("VIA~%s~%s~%s~%s~%s~%s~0" % (x(vx), y(vy), dia / 10, net, drill / 20, gid()))
    for part in f["parts"]:
        px, py = part["x"], part["y"]
        head = "LIB~%s~%s~package`FP`~0~~%s~%d~~~0~0~" % (x(px), y(py), gid(), 2 if part["bottom"] else 1)
        subs = ["TEXT~P~%s~%s~0.8~0~0~3~~4.5~%s~M 0 0~~%s~~0~pinpart" % (x(px), y(py), part["ref"], gid()),
                "TEXT~N~%s~%s~0.8~0~0~3~~4.5~%s~M 0 0~none~%s~~0~pinpart" % (x(px), y(py), part["value"], gid())]
        for p in part["pads"]:
            wx, wy = px + p["x"], py + (-p["y"] if part["bottom"] else p["y"])
            lid = 11 if p["layer"] == 12 else (2 if part["bottom"] else 1)
            subs.append("PAD~RECT~%s~%s~%s~%s~%d~%s~%s~%s~0 0~%s~%s~0~~%s~0~0~0.2~0,0" % (
                x(wx), y(wy), p["w"] / 10, p["h"] / 10, lid, p["net"], p["num"], p["drill"] / 20, 0, gid(),
                "Y" if p["plated"] else "N"))
        s.append("#@$".join([head] + subs))
    for z in f["zones"]:
        fill = [[" ".join(svg(r) for r in rings)] for rings in z["exact"] or []]
        s.append("COPPERAREA~1~%d~%s~%s~1~solid~%s~spoke~none~%s~0~~0~1~1~1~0" % (
            lay[z["layer"]], z["net"], svg(z["outline"]), gid(), json.dumps(fill)))
    for text, lid, tx, ty in f["texts"]:
        s.append("TEXT~L~%s~%s~0.8~0~0~%d~~8~%s~M 0 0~~%s~~0~" % (x(tx), y(ty), lay[lid], text, gid()))
    layers = ["1~TopLayer~#FF0000~true~true~true~", "2~BottomLayer~#0000FF~true~false~true~",
              "10~BoardOutLine~#FF00FF~true~false~true~", "11~Multi-Layer~#C0C0C0~true~false~true~"]
    layers += ["%d~Inner%d~#999966~%s~false~%s~~" % (21 + i, i + 1, *["true" if i < f["inner"] else "false"] * 2) for i in range(4)]
    doc = {"head": {"docType": "3", "editorVersion": "6.5.40", "x": "4000", "y": "3000"},
           "canvas": "CA~1000~1000~#000000~yes~#FFFFFF~10~1000~1000~line~0.5~mm~1~45~visible~0.5~4000~3000~0~yes",
           "shape": s, "layers": layers, "objects": [], "preference": {},
           "DRCRULE": {"Default": {"trackWidth": 0.7874, "clearance": 0.6, "viaHoleDiameter": 2.4, "viaHoleD": 1.2}}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
