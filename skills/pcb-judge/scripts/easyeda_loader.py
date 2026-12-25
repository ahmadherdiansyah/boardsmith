#!/usr/bin/env python3
"""easyeda_loader.py - read-only EasyEDA Pro and Standard board reader for pcb_judge.

Containers
  EasyEDA Pro       .eprj3 (file or its folder), .epcb2, .epro2     v4 append log
                    .epro, .eprj (SQLite), .epcb                    v2 arrays
  EasyEDA Standard  PCB .json (docType 3)

v2 arrays are translated into v4 records first, so one builder makes every Pro
board. Nothing is written: SQLite is opened immutable, archives are read in
memory, and the live DRC only asks an editor session that is already open.

Where the layouts come from (details in references/easyeda-format.md): the v4
types published by the client itself (`EasyEDA-Pro doc format`), the v2 and
Standard format pages, KiCad's importers, and measurements on saved boards
where those disagree.
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import zipfile
from collections import defaultdict

IU_PER_MM = 1_000_000.0
MIL = 0.0254
TEN_MIL = 0.254  # unit of EasyEDA Standard, and of poured copper in EasyEDA Pro
ARC_STEP = 7.5  # degrees per chord
ASSUMED_THICKNESS_MM = 1.6

# Layer numbers. pcb_judge calls use_pcbnew_layers() when pcbnew is importable:
# KiCad 9 renumbered the copper layers, and both sides must use the same ones.
F_CU, B_CU = 0, 31
F_SILKS, B_SILKS = 37, 36
F_CRTYD, B_CRTYD = 47, 46
INNER = {k: k for k in range(1, 31)}


def use_pcbnew_layers(pcbnew):
    global F_CU, B_CU, F_SILKS, B_SILKS, F_CRTYD, B_CRTYD
    F_CU, B_CU = pcbnew.F_Cu, pcbnew.B_Cu
    F_SILKS, B_SILKS = pcbnew.F_SilkS, pcbnew.B_SilkS
    F_CRTYD, B_CRTYD = pcbnew.F_CrtYd, pcbnew.B_CrtYd
    INNER.update({k: getattr(pcbnew, "In%d_Cu" % k) for k in range(1, 31)})


def is_copper(lid):
    return lid in (F_CU, B_CU) or lid in INNER.values()


def layer_label(lid):
    if lid == F_CU:
        return "F.Cu"
    if lid == B_CU:
        return "B.Cu"
    return next(("In%d.Cu" % k for k, v in INNER.items() if v == lid), str(lid))


def iu(v_mm):
    return int(round(float(v_mm) * IU_PER_MM))


def mm(v_iu):
    return float(v_iu) / IU_PER_MM


# ------------------------------------------------------------------ geometry
class Vec2:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x = int(x)
        self.y = int(y)


class BBox:
    def __init__(self, x0, y0, x1, y1):
        self._x0 = int(min(x0, x1))
        self._y0 = int(min(y0, y1))
        self._x1 = int(max(x0, x1))
        self._y1 = int(max(y0, y1))

    @classmethod
    def around(cls, pts):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return cls(min(xs), min(ys), max(xs), max(ys)) if xs else cls(0, 0, 0, 0)

    def GetLeft(self):
        return self._x0

    def GetTop(self):
        return self._y0

    def GetRight(self):
        return self._x1

    def GetBottom(self):
        return self._y1

    def GetWidth(self):
        return self._x1 - self._x0

    def GetHeight(self):
        return self._y1 - self._y0

    def Merge(self, other):
        self._x0 = min(self._x0, other.GetLeft())
        self._y0 = min(self._y0, other.GetTop())
        self._x1 = max(self._x1, other.GetRight())
        self._y1 = max(self._y1, other.GetBottom())


class SimpleOutline:
    def __init__(self, pts_iu):
        self._pts = [Vec2(p[0], p[1]) for p in pts_iu]

    def PointCount(self):
        return len(self._pts)

    def CPoint(self, idx):
        return self._pts[idx]


def _ring_area_iu2(pts):
    a = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        a += x1 * y2 - x2 * y1
    return abs(a) * 0.5


def _ring_length(pts):
    return sum(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(pts, pts[1:] + pts[:1]))


def _point_in_ring(px, py, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / float(yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def _near(px, py, x1, y1, x2, y2, r):
    dx, dy = x2 - x1, y2 - y1
    den = dx * dx + dy * dy
    t = 0.0 if den == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / den))
    ex, ey = px - x1 - t * dx, py - y1 - t * dy
    return ex * ex + ey * ey <= r * r


class SimplePoly:
    """Pure-Python subset of pcbnew.SHAPE_POLY_SET used by pcb_judge.

    grow_mm: the copper reaches this far past the stored line (a pour is drawn
    with a pen of width `fineness`). strokes: (x1, y1, x2, y2, half width) in IU,
    the thermal spokes, which are copper but not part of an outline.
    """
    BAND = iu(0.5)

    def __init__(self, polygons=None, grow_mm=0.0, strokes=None):
        self._polys = [([(int(p[0]), int(p[1])) for p in outer],
                        [[(int(q[0]), int(q[1])) for q in h] for h in holes if len(h) >= 3])
                       for outer, holes in (polygons or []) if len(outer) >= 3]
        self.grow_mm = float(grow_mm or 0.0)
        self._strokes = list(strokes or [])
        self._index = None

    def OutlineCount(self):
        return len(self._polys)

    def Outline(self, idx):
        return SimpleOutline(self._polys[idx][0])

    def HoleCount(self, idx):
        return len(self._polys[idx][1])

    def Hole(self, idx, hidx):
        return SimpleOutline(self._polys[idx][1][hidx])

    def Area(self):
        total, grow = 0.0, iu(self.grow_mm)
        for outer, holes in self._polys:
            total += _ring_area_iu2(outer) - sum(_ring_area_iu2(h) for h in holes)
            total += grow * (_ring_length(outer) + sum(_ring_length(h) for h in holes))
        return max(0.0, total)

    def BBox(self):
        return BBox.around([p for outer, _ in self._polys for p in outer])

    def _bands(self):
        """Edges and strokes listed by the horizontal bands they can matter in."""
        grow = iu(self.grow_mm)
        index = []
        for outer, holes in self._polys:
            bands = defaultdict(list)
            for ring in [outer] + holes:
                for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                    for k in range((min(y1, y2) - grow) // self.BAND, (max(y1, y2) + grow) // self.BAND + 1):
                        bands[k].append((x1, y1, x2, y2))
            index.append(bands)
        strokes = defaultdict(list)
        for s in self._strokes:
            r = int(s[4])
            for k in range(int(min(s[1], s[3]) - r) // self.BAND, int(max(s[1], s[3]) + r) // self.BAND + 1):
                strokes[k].append(s)
        return index, strokes

    def Contains(self, pt):
        if self._index is None:
            self._index = self._bands()
        px, py = int(pt.x), int(pt.y)
        k, grow = py // self.BAND, iu(self.grow_mm)
        for bands in self._index[0]:
            inside = False
            for x1, y1, x2, y2 in bands.get(k, ()):
                if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / float(y2 - y1) + x1:
                    inside = not inside
            if inside or (grow and any(_near(px, py, *e, grow) for e in bands.get(k, ()))):
                return True
        return any(_near(px, py, *s) for s in self._index[1].get(k, ()))


def _nest(rings):
    """Rings of one shape as [(outer, [holes])]: a ring inside another is its hole."""
    order = sorted((r for r in rings if len(r) >= 3), key=_ring_area_iu2, reverse=True)
    out, owners = [], []
    for ring in order:
        around = [o for o in owners if _point_in_ring(ring[0][0], ring[0][1], o[0])]
        if len(around) % 2:
            around[-1][1][1].append(ring)
            owners.append((ring, around[-1][1]))
        else:
            out.append((ring, []))
            owners.append((ring, out[-1]))
    return out


def _arc(x1, y1, x2, y2, sweep):
    """Points after the start of an arc; sweep in degrees, counter-clockwise positive, y up."""
    if not 1e-6 < abs(sweep) < 359.999 or math.hypot(x2 - x1, y2 - y1) < 1e-9:
        return [(x2, y2)]
    k = 1.0 / math.tan(math.radians(sweep) / 2.0)
    cx = (x1 + x2) / 2.0 - (y2 - y1) / 2.0 * k
    cy = (y1 + y2) / 2.0 + (x2 - x1) / 2.0 * k
    r, a0 = math.hypot(x1 - cx, y1 - cy), math.atan2(y1 - cy, x1 - cx)
    n = max(1, int(math.ceil(abs(sweep) / ARC_STEP)))
    return [(cx + r * math.cos(a0 + math.radians(sweep) * i / n), cy + r * math.sin(a0 + math.radians(sweep) * i / n))
            for i in range(1, n)] + [(x2, y2)]


def _circle(cx, cy, r):
    n = int(360 / ARC_STEP)
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _path_points(path):
    """One EasyEDA single polygon as (points, closed), in file units with y up.

    `x y L x y ...`, `ARC|CARC sweep x y`, `C x y x y x y` (cubic), or a whole
    shape: `R x y w h rotation radius` (x, y is the top-left corner and the
    centre of rotation) or `CIRCLE cx cy r`.
    """
    path = list(path or [])
    if not path:
        return [], False
    if path[0] == "CIRCLE":
        return _circle(*[float(v) for v in path[1:4]]), True
    if path[0] == "R":
        x, y, w, h = [float(v) for v in path[1:5]]
        rot = math.radians(float(path[5] or 0)) if len(path) > 5 else 0.0
        r = min(float(path[6] or 0) if len(path) > 6 else 0.0, abs(w) / 2.0, abs(h) / 2.0)
        if r <= 0:
            pts = [(0, 0), (w, 0), (w, -h), (0, -h)]
        else:
            pts = []
            for cx, cy, a in ((w - r, -r, 90), (w - r, r - h, 0), (r, r - h, -90), (r, -r, -180)):
                pts += [(cx + r * math.cos(math.radians(a - k * 15)), cy + r * math.sin(math.radians(a - k * 15)))
                        for k in range(7)]
        c, s = math.cos(rot), math.sin(rot)
        return [(x + px * c - py * s, y + px * s + py * c) for px, py in pts], True
    pts, i, cmd = [], 0, "L"
    while i < len(path):
        if isinstance(path[i], str):
            cmd = path[i].upper()
            i += 1
            continue
        size = {"ARC": 3, "CARC": 3, "C": 6}.get(cmd, 2) if pts else 2
        v = path[i:i + size]
        if len(v) < size or any(isinstance(q, str) or q is None for q in v):
            break
        v = [float(q) for q in v]
        if size == 3:
            pts += _arc(pts[-1][0], pts[-1][1], v[1], v[2], v[0])
        elif size == 6:
            (x0, y0), n = pts[-1], 16
            for k in range(1, n + 1):
                t = k / float(n)
                a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
                pts.append((a * x0 + b * v[0] + c * v[2] + d * v[4], a * y0 + b * v[1] + c * v[3] + d * v[5]))
        else:
            pts.append((v[0], v[1]))
        i += size
    closed = len(pts) > 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.5
    return (pts[:-1] if closed else pts), closed


def _subpaths(path):
    """A record's path as a list of single polygons, whichever way it was stored."""
    if not isinstance(path, list) or not path:
        return []
    return path if isinstance(path[0], list) else [path]


def _ring(path, unit_mm):
    return [(iu(x * unit_mm), iu(-y * unit_mm)) for x, y in _path_points(path)[0]]


def _rings(path, unit_mm):
    return [r for r in (_ring(sub, unit_mm) for sub in _subpaths(path)) if len(r) >= 3]


# -------------------------------------------------- pcbnew-like board objects
class SimpleLayerSet:
    def __init__(self, layers):
        self._layers = list(layers)

    def Seq(self):
        return list(self._layers)


class SimpleFPID:
    def __init__(self, name):
        self._name = name or ""

    def GetLibItemName(self):
        return self._name


class SimpleGraphic:
    def __init__(self, layer, bbox):
        self._layer = layer
        self._bbox = bbox

    def GetLayer(self):
        return self._layer

    def GetBoundingBox(self):
        return self._bbox


class SimplePad:
    """w, h and the drill lie along the pad's own axes; angle is counter-clockwise
    as seen from the top, the way pcbnew reports it."""

    def __init__(self, num, net, x_mm, y_mm, w_mm, h_mm, layers, drill=(0.0, 0.0), shape="rect", angle=0.0,
                 npth=False, ring=None):
        self._num, self._net = str(num or ""), str(net or "")
        self._x, self._y, self._w, self._h = x_mm, y_mm, w_mm, h_mm
        self._pos = Vec2(iu(x_mm), iu(y_mm))
        self._size = Vec2(iu(w_mm), iu(h_mm))
        self._drill = Vec2(iu(drill[0]), iu(drill[1]))
        self._layers = SimpleLayerSet(layers)
        self._shape, self._ring = shape, ring
        self.angle, self.npth = angle, npth
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        self._cs = c, s
        if ring:
            self._bbox = BBox.around(ring)
            return
        hw, hh = w_mm / 2.0, h_mm / 2.0
        if shape == "ellipse":
            ex, ey = math.hypot(hw * c, hh * s), math.hypot(hw * s, hh * c)
        elif shape == "oval":
            r = min(hw, hh)
            ex, ey = r + (hw - r) * abs(c) + (hh - r) * abs(s), r + (hw - r) * abs(s) + (hh - r) * abs(c)
        else:
            ex, ey = hw * abs(c) + hh * abs(s), hw * abs(s) + hh * abs(c)
        self._bbox = BBox(iu(x_mm - ex), iu(y_mm - ey), iu(x_mm + ex), iu(y_mm + ey))

    def GetNumber(self):
        return self._num

    def GetNetname(self):
        return self._net

    def GetPosition(self):
        return self._pos

    def GetSize(self):
        return self._size

    def GetDrillSize(self):
        return self._drill

    def GetShape(self):
        return self._shape

    def GetLayerSet(self):
        return self._layers

    def GetBoundingBox(self):
        return self._bbox

    def HitTest(self, pt):
        if self._ring:
            return _point_in_ring(int(pt.x), int(pt.y), self._ring)
        dx, dy, (c, s) = mm(pt.x) - self._x, mm(pt.y) - self._y, self._cs
        lx, ly = abs(dx * c - dy * s), abs(dx * s + dy * c)
        hw, hh = self._w / 2.0, self._h / 2.0
        if lx > hw or ly > hh:
            return False
        if self._shape == "ellipse":
            return (lx / hw) ** 2 + (ly / hh) ** 2 <= 1.0
        if self._shape == "oval":
            r = min(hw, hh)
            return math.hypot(max(0.0, lx - (hw - r)), max(0.0, ly - (hh - r))) <= r
        return True


class SimpleFootprint:
    def __init__(self, ref, value, lib_name, layer, x_mm, y_mm, pads=None, graphics=None):
        self._ref, self._value = str(ref or ""), str(value or "")
        self._fpid = SimpleFPID(lib_name)
        self._layer = layer
        self._pos = Vec2(iu(x_mm), iu(y_mm))
        self._pads, self._graphics = list(pads or []), list(graphics or [])
        if self._pads:
            self._bbox = BBox(self._pos.x, self._pos.y, self._pos.x, self._pos.y)
            first = self._pads[0].GetBoundingBox()
            self._bbox = BBox(first.GetLeft(), first.GetTop(), first.GetRight(), first.GetBottom())
            for p in self._pads[1:]:
                self._bbox.Merge(p.GetBoundingBox())
        else:
            self._bbox = BBox(iu(x_mm - 0.5), iu(y_mm - 0.5), iu(x_mm + 0.5), iu(y_mm + 0.5))

    def GetReference(self):
        return self._ref

    def GetValue(self):
        return self._value

    def GetFPID(self):
        return self._fpid

    def GetLayer(self):
        return self._layer

    def GetPosition(self):
        return self._pos

    def Pads(self):
        return self._pads

    def GraphicalItems(self):
        return self._graphics

    def GetBoundingBox(self, include_text=False, include_fp=False):
        return self._bbox


class SimpleDesignSettings:
    def __init__(self, thickness_mm):
        self._thickness_iu = iu(thickness_mm)

    def GetBoardThickness(self):
        return self._thickness_iu


class SimpleBoard:
    def __init__(self, footprints, edges_bbox, thickness_mm):
        self._fps = list(footprints)
        self._by_ref = {fp.GetReference(): fp for fp in self._fps if fp.GetReference()}
        self._edges_bbox = edges_bbox
        self._ds = SimpleDesignSettings(thickness_mm)

    def GetDesignSettings(self):
        return self._ds

    def GetFootprints(self):
        return self._fps

    def FindFootprintByReference(self, ref):
        return self._by_ref.get(ref)

    def GetBoardEdgesBoundingBox(self):
        return self._edges_bbox


# ------------------------------------------------------- containers -> records
class EasyEdaError(ValueError):
    """The file cannot be read as an EasyEDA board; the message says why."""


FORMATS = "EasyEDA Pro .eprj3 (file or folder), .epcb2, .epro2, .epro, .eprj, .epcb; EasyEDA Standard PCB .json"
V2_PROHIBIT = {2: "COMPONENT", 3: "VIA", 5: "TRACK", 6: "FILL", 7: "COPPER", 8: "PLANE"}
V2_RULE = {"1": "SAFE", "3": "TRACK", "4": "BLIND", "10": "DIFFER_ENTAIL"}


def _key(*parts):
    return json.dumps(list(parts), ensure_ascii=False)


def _id_parts(rid):
    try:
        parts = json.loads(rid)
        return parts if isinstance(parts, list) else [rid]
    except (TypeError, ValueError):
        return [rid]


def _v4_documents(text):
    """Replay an append log. A later record replaces an earlier one, an empty body deletes it."""
    docs, cur = [], None
    for line in text.splitlines():
        if not line.startswith("{") or "||" not in line:
            continue
        head, body = line.split("||", 1)
        body = body[:-1] if body.endswith("|") else body
        try:
            head = json.loads(head)
            body = json.loads(body) if body.strip("| ") else None
        except ValueError:
            continue
        kind = head.get("type")
        if kind == "DOCHEAD":
            cur = {"docType": (body or {}).get("docType"), "uuid": (body or {}).get("uuid"), "title": "", "rec": {}}
            docs.append(cur)
        elif cur is None:
            continue
        elif body is None:
            cur["rec"].pop(head.get("id"), None)
        elif isinstance(body, dict):
            cur["rec"][head.get("id")] = (kind, body)
            if kind == "META":
                cur["title"] = str(body.get("title") or "")
    return docs


def _v2_pad(r):
    shape = r[10] or ["RECT", 0, 0, 0]
    if shape[0] in ("POLY", "POLYGON"):
        pad = {"padType": "POLYGON", "path": shape[1]}
    else:
        pad = {"padType": shape[0], "width": shape[1], "height": shape[2]}
    hole = {"holeType": r[9][0], "width": r[9][1], "height": r[9][2]} if r[9] else None
    return {"netName": r[3], "layerId": r[4], "num": r[5], "centerX": r[6], "centerY": r[7], "padAngle": r[8], "hole": hole,
            "defaultPad": pad, "specialPad": r[11], "relativeAngle": r[14] if len(r) > 14 else 0,
            "plated": bool(r[15]) if len(r) > 15 else True}


def _v2_fill_path(path):
    """v2 stores the arc angles of a FILL, and only of a FILL, ten times too large."""
    out, scale = [], False
    for v in path:
        out.append(v / 10.0 if scale and isinstance(v, (int, float)) else v)
        scale = v in ("ARC", "CARC") if isinstance(v, str) else False
    return out


def _v2_rule(r):
    kind = V2_RULE.get(str(r[1]))
    data = r[4] if len(r) > 4 and isinstance(r[4], list) else []
    ctx = {}
    if kind in ("TRACK", "SAFE") and len(data) > 1:
        val = data[1]
        if isinstance(val, dict):
            val = next(iter(val.values()), None)
        elif kind == "TRACK":
            val = data[1:4]
        if kind == "TRACK" and val and len(val) >= 3:
            ctx = {"track": {"content": [{"stroMin": val[0], "stroDef": val[1], "stroMax": val[2]}]}}
        elif kind == "SAFE" and val:
            ctx = {"safeSpacing": [{"content": val}]}
    return kind, {"ruleState": "DEFAULT" if r[3] else "NORMAL", "ruleContext": ctx}


def _v2_records(text):
    """The v2 array rows of one document as v4 records."""
    rec, order, title = {}, 0, ""
    for line in text.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, list) or not r or not isinstance(r[0], str):
            continue
        t, order = r[0], order + 1
        try:
            rid = r[1] if len(r) > 1 else t
            body = None
            if t == "HEAD":
                title = str((r[1] or {}).get("title") or "")
            elif t == "LAYER":
                rid, body = _key(t, r[1]), {"layerId": r[1], "layerType": r[2], "use": bool(r[4])}
            elif t == "LAYER_PHYS":
                rid, body = _key(t, r[1]), {"material": r[2], "thickness": r[3], "permittivity": r[4], "zIndex": order}
            elif t == "NET":
                rid = _key(t, r[1])
                body = {"differentialName": r[5] if len(r) > 5 else None, "isPositiveNet": bool(r[6]) if len(r) > 6 else False}
            elif t == "RULE":
                kind, body = _v2_rule(r)
                rid = _key(t, kind, r[2])
                body = body if kind else None
            elif t == "RULE_SELECTOR":
                rid = _key(t, r[1])
                keys = r[3] if isinstance(r[3], dict) else {}
                body = {"ruleOrder": r[2], "ruleKeyValue": {V2_RULE[k]: v for k, v in keys.items() if k in V2_RULE}}
            elif t == "VIA":
                body = {"netName": r[3], "ruleName": r[4], "centerX": r[5], "centerY": r[6], "holeDiameter": r[7], "viaDiameter": r[8]}
            elif t in ("LINE", "ARC"):
                body = {"netName": r[3], "layerId": r[4], "startX": r[5], "startY": r[6], "endX": r[7], "endY": r[8],
                        "width": r[10] if t == "ARC" else r[9]}
                if t == "ARC":
                    body["angle"] = r[9]
            elif t == "POLY":
                body = {"netName": r[3], "layerId": r[4], "width": r[5], "path": r[6]}
            elif t == "FILL":
                body = {"netName": r[3], "layerId": r[4], "path": [_v2_fill_path(p) for p in _subpaths(r[7])]}
            elif t == "POUR":
                kind = r[9] if len(r) > 9 and isinstance(r[9], list) else []
                body = {"netName": r[3], "layerId": r[4], "name": r[6], "path": r[8],
                        "pourType": {"pourType": kind[0] if kind else "", "fineness": kind[1] if len(kind) > 1 else 0}}
            elif t == "POURED":
                rid = _key(t, r[2])
                body = rec.get(rid, (t, {"pourFill": []}))[1]
                item = {"id": r[1], "strokeWidth": r[3], "fill": bool(r[4]), "path": r[5]}
                body["pourFill"] = [i for i in body["pourFill"] if i["id"] != r[1]] + [item]
            elif t == "TEARDROP":
                body = {"netName": r[2], "layerId": r[3], "path": r[4]}
            elif t == "REGION":
                body = {"layerId": r[3], "path": r[6], "regionType": "PROHIBIT",
                        "prohibitType": [V2_PROHIBIT[k] for k in r[5] or [] if k in V2_PROHIBIT]}
            elif t == "PAD":
                body = _v2_pad(r)
            elif t == "COMPONENT":
                body = {"layerId": r[3], "x": r[4], "y": r[5], "angle": r[6], "attrs": r[7] or {}}
            elif t == "ATTR":
                body = {"parentId": r[3], "key": r[7], "value": r[8]}
            elif t == "PAD_NET":
                rid, body = _key(t, r[1], r[2], r[4] if len(r) > 4 else ""), {"padNet": r[3]}
            elif t == "STRING":
                body = {"layerId": r[3], "x": r[4], "y": r[5], "text": r[6]}
            elif t == "IMAGE":
                body = {"layerId": r[3]}
            if body is not None:
                rec[rid] = (t, body)
        except (IndexError, KeyError, TypeError, ValueError, AttributeError):
            bad = rec.setdefault("?" + t, ("UNREADABLE", {"kind": t, "count": 0}))[1]
            bad["count"] += 1
    return rec, title


def _v2_doc(kind, uuid, title, text):
    rec, inner = _v2_records(text)
    return {"docType": kind, "uuid": uuid, "title": title or inner, "rec": rec}


def _device_doc(uuid, attributes, title=""):
    return {"docType": "DEVICE", "uuid": uuid, "title": title,
            "rec": {"META": ("META", {"title": title, "attributes": attributes or {}})}}


def _read_text(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _from_epro(path):
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        if "project.json" not in names:
            raise EasyEdaError("%s has no project.json, so it is not an EasyEDA Pro .epro export" % os.path.basename(path))
        project = json.loads(zf.read("project.json").decode("utf-8", "replace"))
        files = {n: zf.read(n).decode("utf-8", "replace") for n in names if n.lower().endswith((".epcb", ".efoo"))}
    return _v2_project(project, files)


def _v2_project(project, files):
    docs = []
    for name, text in files.items():
        uuid, ext = os.path.splitext(name.replace("\\", "/").split("/")[-1])
        kind, index = ("PCB", project.get("pcbs")) if ext.lower() == ".epcb" else ("FOOTPRINT", project.get("footprints"))
        title = (index or {}).get(uuid) or ""
        docs.append(_v2_doc(kind, uuid, title.get("title") if isinstance(title, dict) else title, text))
    for uuid, dev in (project.get("devices") or {}).items():
        docs.append(_device_doc(uuid, dev.get("attributes"), str(dev.get("title") or "")))
    return docs


def _from_epcb(path):
    """A single v2 board; its footprints are read when the unzipped project is around it."""
    folder = os.path.dirname(path)
    root = os.path.dirname(folder)
    index = os.path.join(root, "project.json")
    files, project = {os.path.basename(path): _read_text(path)}, {}
    if os.path.exists(index):
        project = json.loads(_read_text(index))
        lib = next((os.path.join(root, d) for d in os.listdir(root) if d.upper() == "FOOTPRINT"), None)
        for name in sorted(os.listdir(lib)) if lib else ():
            if name.lower().endswith(".efoo"):
                files[name] = _read_text(os.path.join(lib, name))
    return _v2_project(project, files)


def _from_eprj(path):
    def unpack(blob):
        if not blob:
            return ""
        blob = blob if isinstance(blob, str) else blob.decode("ascii", "replace")
        return gzip.decompress(base64.b64decode(blob[6:])).decode("utf-8", "replace") if blob.startswith("base64") else blob

    uri = "file:" + path.replace("%", "%25").replace("?", "%3f").replace("#", "%23") + "?immutable=1"
    db = sqlite3.connect(uri, uri=True)
    try:
        docs = []
        for table, doc_type, kind in (("documents", 3, "PCB"), ("components", 4, "FOOTPRINT")):
            columns = {row[1] for row in db.execute("pragma table_info(%s)" % table)}
            title = "coalesce(nullif(display_title, ''), title)" if "display_title" in columns else "title"  # title is lower case
            docs += [_v2_doc(kind, u, t, unpack(d)) for u, t, d in
                     db.execute("select uuid, %s, dataStr from %s where docType = %d" % (title, table, doc_type))]
        attrs = defaultdict(dict)
        for key, value, device in db.execute("select key, value, device_uuid from attributes"):
            attrs[device][key] = value
    finally:
        db.close()
    return docs + [_device_doc(u, a) for u, a in attrs.items()]


def _from_epro2(path):
    with zipfile.ZipFile(path) as zf:
        logs = [n for n in zf.namelist() if n.lower().endswith((".epru", ".epcb2"))]
        return [d for n in logs for d in _v4_documents(zf.read(n).decode("utf-8", "replace"))]


def _project_folder(path):
    """The folder of the .eprj3 project that holds this file, or None."""
    d = path if os.path.isdir(path) else os.path.dirname(path)
    for _ in range(4):
        try:
            if any(n.lower().endswith(".eprj3") and os.path.isfile(os.path.join(d, n)) for n in os.listdir(d)):
                return d
        except OSError:
            return None
        if os.path.dirname(d) == d:
            break
        d = os.path.dirname(d)
    return None


def _from_folder(folder):
    boards = []
    for sub in ("pcb", "PCB", ""):
        d = os.path.join(folder, sub)
        if os.path.isdir(d):
            boards = [os.path.join(d, n) for n in sorted(os.listdir(d)) if n.lower().endswith(".epcb2")]
        if boards:
            break
    if not boards:
        raise EasyEdaError("%s holds no pcb/*.epcb2, so there is no EasyEDA Pro board to judge" % folder)
    docs = []
    for p in boards:
        part = _v4_documents(_read_text(p))
        for d in part:
            d["title"] = d["title"] or (os.path.splitext(os.path.basename(p))[0] if d["docType"] == "PCB" else "")
        docs += part
    return docs


def _content(doc):
    return sum(1 for t, _ in doc["rec"].values() if t in ("LINE", "ARC", "VIA", "COMPONENT", "PAD_NET", "POUR", "FILL"))


def load(path, pcb=None):
    """Read an EasyEDA board; raises EasyEdaError when there is none in the file.

    pcb: title (any case) or uuid of the board to judge when a project has more
    than one. Without it the board with the most content is judged and the
    others are named in the result.
    """
    path = os.path.abspath(path)
    low, name = path.lower(), os.path.basename(path)
    if not os.path.exists(path):
        raise EasyEdaError("%s does not exist (EasyEDA path)" % path)
    project = None
    try:
        if os.path.isdir(path):
            project, docs = path, _from_folder(path)
        elif low.endswith(".eprj3"):
            project = os.path.dirname(path)
            docs = _from_folder(project)
        elif low.endswith(".epcb2"):
            project, docs = _project_folder(path), _v4_documents(_read_text(path))
        elif low.endswith(".epro2"):
            docs = _from_epro2(path)
        elif low.endswith(".epro"):
            docs = _from_epro(path)
        elif low.endswith(".eprj"):
            project, docs = path, _from_eprj(path)
        elif low.endswith(".epcb"):
            docs = _from_epcb(path)
        elif low.endswith(".json"):
            return _load_std(path)
        else:
            raise EasyEdaError("%s is not a board format pcb-judge reads: KiCad .kicad_pcb; %s" % (name, FORMATS))
    except EasyEdaError:
        raise
    except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile, sqlite3.Error) as exc:
        raise EasyEdaError("%s could not be read as an EasyEDA file: %s: %s" % (name, type(exc).__name__, str(exc)[:160]))
    boards = [d for d in docs if d["docType"] == "PCB"]
    if not boards:
        raise EasyEdaError("%s holds no EasyEDA PCB document" % name)
    titles = ", ".join(d["title"] or str(d["uuid"]) for d in boards)
    if pcb:
        want = str(pcb).strip().lower()
        pick = [d for d in boards if want in (d["title"].strip().lower(), str(d["uuid"]).lower())]
        if not pick:
            raise EasyEdaError("no EasyEDA PCB named %r in %s; it has: %s" % (pcb, name, titles))
        board = pick[0]
    else:
        board = max(boards, key=_content)
    data = _build_pro(board, docs, path)
    data["project_dir"] = project
    others = [d["title"] or str(d["uuid"]) for d in boards if d is not board]
    if others:
        data["not_judged"].insert(0, ("Other boards in the project", "judged %s; not judged: %s (choose one with --pcb NAME)" % (
            board["title"] or board["uuid"], ", ".join(others))))
    wal = path + "-wal"
    if low.endswith(".eprj") and os.path.exists(wal) and os.path.getsize(wal):
        data["not_judged"].append(("Changes the editor has not written yet",
                                   "%s exists; close the project in EasyEDA Pro so the file is complete" % os.path.basename(wal)))
    return data


# --------------------------------------------------------- shared assembly
class _Board:
    """Collects copper, cut-outs and parts, then hands pcb_judge its data."""

    def __init__(self, layers):
        self.layers = layers  # copper layers, top to bottom
        self.tracks, self.vias, self.zones, self.rule_areas = [], [], [], []
        self.footprints, self.cutouts, self.rings, self.segs = [], [], [], []
        self.texts, self.unparsed = [], defaultdict(int)

    def line(self, net, layer, pts, width):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.tracks.append({"class": "PCB_TRACK" if len(pts) == 2 else "PCB_ARC", "net": net, "layer": layer,
                                "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": width})

    def copper(self, net, layer, rings, name, outline=None, grow=0.0, strokes=None):
        poly = SimplePoly(_nest(rings), grow, strokes) if rings or strokes else None
        self.zones.append({"net": net, "name": name, "layers": [layer], "is_rule": False,
                           "outline": _ring_edges(outline if outline is not None else rings), "forbid": {},
                           "filled": {layer: poly} if poly else {}, "areas": {layer: poly.Area() / 1e12} if poly else {}})

    def keepout(self, layers, rings, tracks, vias, pads, parts):
        rec = {"net": "", "name": "keep-out", "layers": layers, "is_rule": True, "outline": _ring_edges(rings), "filled": {},
               "areas": {}, "forbid": {"tracks": tracks, "vias": vias, "pads": pads, "footprints": parts}}
        self.zones.append(rec)
        self.rule_areas.append(rec)

    def finish(self, backend, version, title, thickness, stack):
        rings = self.rings + _chain(self.segs)
        polys = _nest(rings)
        for cut in self.cutouts:
            for outer, holes in polys:
                if any(_point_in_ring(p[0], p[1], outer) for p in cut):
                    holes.append(cut)
                    break
        outline = SimplePoly(polys)
        edges = _ring_edges([r for outer, holes in polys for r in [outer] + holes])
        if not polys:
            edges = [tuple(s) for s in self.segs]
        box = BBox.around([(iu(e[k]), iu(e[k + 1])) for e in edges for k in (0, 2)])
        pads = []
        for fp in self.footprints:
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                pads.append({
                    "ref": fp.GetReference(), "num": p.GetNumber(), "net": p.GetNetname(), "obj": p,
                    "x": mm(p.GetPosition().x), "y": mm(p.GetPosition().y), "w": mm(p.GetSize().x), "h": mm(p.GetSize().y),
                    "drill": mm(p.GetDrillSize().x), "drill_h": mm(p.GetDrillSize().y), "angle": p.angle,
                    "shape": p.GetShape(), "npth": p.npth, "custom": p.GetShape() == "polygon",
                    "side": "F" if fp.GetLayer() == F_CU else "B", "layers": list(p.GetLayerSet().Seq()),
                    "bbox": [mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())]})
        notes = []
        if not thickness:
            notes.append(("Board thickness", "not in the file; %.1f mm assumed for the via aspect ratio and depth" % ASSUMED_THICKNESS_MM))
        return {"backend": backend, "version": version, "title": title,
                "board": SimpleBoard(self.footprints, box, thickness or ASSUMED_THICKNESS_MM),
                "copper_layers": self.layers, "layer_name": {l: layer_label(l) for l in self.layers},
                "outline": outline, "outline_closed": bool(polys), "edges": edges, "stack": stack,
                "footprints": self.footprints, "tracks": self.tracks, "vias": self.vias, "pads": pads, "zones": self.zones,
                "rule_areas": self.rule_areas, "texts": self.texts, "unparsed": dict(self.unparsed), "netclass": {},
                "default_class": None, "diff_pairs": [], "not_judged": notes, "project_dir": None}


def _ring_edges(rings):
    return [(mm(a[0]), mm(a[1]), mm(b[0]), mm(b[1])) for r in rings or [] for a, b in zip(r, r[1:] + r[:1])]


def _chain(segs, tol=0.05):
    """Closed rings (IU) made of loose outline segments (mm)."""
    left, rings = [list(s) for s in segs if math.hypot(s[0] - s[2], s[1] - s[3]) > 1e-6], []
    while left:
        s = left.pop(0)
        pts, grown = [(s[0], s[1]), (s[2], s[3])], True
        while grown and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) > tol:
            grown = False
            for i, q in enumerate(left):
                for a, b in (((q[0], q[1]), (q[2], q[3])), ((q[2], q[3]), (q[0], q[1]))):
                    if math.hypot(a[0] - pts[-1][0], a[1] - pts[-1][1]) <= tol:
                        pts.append(b)
                        left.pop(i)
                        grown = True
                        break
                if grown:
                    break
        if len(pts) > 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= tol:
            rings.append([(iu(x), iu(y)) for x, y in pts[:-1]])
    return rings


# ---------------------------------------------------------- EasyEDA Pro board
def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _placement(x, y, angle, bottom):
    """Footprint mil -> board mil, y up. A bottom part is mirrored in y, then turned."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))

    def place(px, py):
        py = -py if bottom else py
        return x + px * c - py * s, y + px * s + py * c
    return place


def _pro_stack(rec):
    rows = []
    for rid, (t, b) in rec.items():
        if t != "LAYER_PHYS":
            continue
        lid, thick = _id_parts(rid)[-1], _num(b.get("thickness")) * MIL
        if not isinstance(lid, int) or thick <= 0 or 3 <= lid <= 8:
            continue  # silkscreen, mask and paste
        cu = F_CU if lid == 1 else B_CU if lid == 2 else INNER.get(lid - 14) if 15 <= lid <= 44 else None
        rows.append((_num(b.get("zIndex")), {
            "kind": "dielectric" if cu is None else "copper", "name": "dielectric %d" % lid if cu is None else layer_label(cu),
            "type": "dielectric" if cu is None else "copper", "thickness_mm": thick,
            "er": (_num(b.get("permittivity")) or None) if cu is None else None, "material": str(b.get("material") or "")}))
    ordered = [r for _, r in sorted(rows, key=lambda r: r[0])]
    copper = [{"layer": o["name"], "thickness_mm": o["thickness_mm"]} for o in ordered if o["kind"] == "copper"]
    if len(copper) < 2 or len(copper) == len(ordered):
        return None
    return {"ordered": ordered, "copper": copper, "total_mm": round(sum(o["thickness_mm"] for o in ordered), 3)}


class _Pro(_Board):
    def __init__(self, rec):
        used = {}
        for rid, (t, b) in rec.items():
            if t == "LAYER":
                used[_id_parts(rid)[-1]] = bool(b.get("use"))
        if used:
            inner = [k for k in range(1, 31) if used.get(14 + k)]
        else:
            inner = sorted({b["layerId"] - 14 for t, b in rec.values() if isinstance(b.get("layerId"), int) and 15 <= b["layerId"] <= 44})
        super().__init__([F_CU] + [INNER[k] for k in inner] + [B_CU])
        self.blind = {}
        for t, b in rec.values():
            for item in (((b.get("ruleContext") or {}).get("blinds") or {}).get("content") or []) if t == "RULE" else []:
                self.blind[item.get("name")] = (self.cu(item.get("staLayerId")), self.cu(item.get("endLayerId")))

    def cu(self, lid, bottom=False):
        """Our copper layer for an EasyEDA Pro layer number, None when it is not one in use."""
        if lid in (1, 2):
            return F_CU if (lid == 1) != bottom else B_CU
        layer = INNER.get(lid - 14) if isinstance(lid, int) and 15 <= lid <= 44 else None
        return layer if layer in self.layers else None

    def draw(self, rec, place, bottom=False, owner=None):
        """Copper, cut-outs and keep-outs of a board (owner None) or of one placed footprint."""
        def world(pts):
            return [(x * MIL, -y * MIL) for x, y in (place(*p) for p in pts)]

        def rings_of(path):
            out = [[(iu(x), iu(y)) for x, y in world(_path_points(sub)[0])] for sub in _subpaths(path)]
            return [r for r in out if len(r) >= 3]

        def net_of(b, layer, pts):
            if owner is None:
                return str(b.get("netName") or "")
            for p in owner:  # copper of a footprint belongs to the pad it touches
                if layer in p.GetLayerSet().Seq() and any(p.HitTest(Vec2(iu(x), iu(y))) for x, y in pts):
                    return p.GetNetname()
            return ""

        for t, b in rec.values():
            lid = b.get("layerId")
            layer = self.cu(lid, bottom)
            if t == "VIA":
                (x, y), = world([(_num(b.get("centerX")), _num(b.get("centerY")))])
                top, end = self.blind.get(b.get("ruleName")) or (F_CU, B_CU)
                self.vias.append({"net": net_of(b, F_CU, [(x, y)]) or net_of(b, B_CU, [(x, y)]), "x": x, "y": y,
                                  "dia": _num(b.get("viaDiameter")) * MIL, "drill": _num(b.get("holeDiameter")) * MIL,
                                  "top": F_CU if top is None else top, "bottom": B_CU if end is None else end, "sealed": False})
            elif t in ("LINE", "ARC", "POLY"):
                if layer is None and lid != 11:
                    continue
                closed = False
                if t == "POLY":
                    pts, closed = _path_points(b.get("path"))
                else:
                    pts = [(_num(b.get("startX")), _num(b.get("startY")))]
                    pts += _arc(*pts[0], _num(b.get("endX")), _num(b.get("endY")), _num(b.get("angle")) if t == "ARC" else 0.0)
                pts = world(pts + pts[:1] if closed else pts)
                if len(pts) < 2:
                    continue
                if lid == 11:
                    if closed:
                        self.rings.append([(iu(x), iu(y)) for x, y in pts[:-1]])
                    else:
                        self.segs += [p + q for p, q in zip(pts, pts[1:])]
                else:
                    self.line(net_of(b, layer, pts), layer, pts, _num(b.get("width")) * MIL)
            elif t == "FILL" or t == "TEARDROP":
                rings = rings_of(b.get("path"))
                if lid == 12 and t == "FILL":
                    self.cutouts += rings
                elif layer is not None and rings:
                    pts = [(mm(x), mm(y)) for r in rings for x, y in r]
                    self.copper(net_of(b, layer, pts), layer, rings, "teardrop" if t == "TEARDROP" else "fill")
            elif t == "REGION" and b.get("regionType") != "CONSTRAINT":
                no = set(b.get("prohibitType") or [])
                layers = self.layers if lid == 12 else [layer] if layer is not None else []
                rings = rings_of(b.get("path"))
                if layers and rings and no:
                    self.keepout(layers, rings, "TRACK" in no, "VIA" in no, False, "COMPONENT" in no)
            elif t == "BOARD":
                self.rings += rings_of(b.get("path"))[:1]
            elif t == "STRING":
                if lid in (3, 4) and owner is None:
                    self.texts.append(str(b.get("text") or ""))
                elif layer is not None:
                    self.unparsed["text on copper"] += 1
            elif t == "UNREADABLE":
                self.unparsed[str(b.get("kind"))] += b.get("count", 1)
            elif layer is not None and t in ("OBJ", "IMAGE", "CIRCLE", "RECT", "DIMENSION"):
                self.unparsed["%s on copper" % t] += 1

    def pad(self, b, net, place, angle, bottom):
        shape, hole = b.get("defaultPad") or {}, b.get("hole") or {}
        x, y = place(_num(b.get("centerX")), _num(b.get("centerY")))
        own = _num(b.get("padAngle"))
        drill = (_num(hole.get("width")) * MIL, _num(hole.get("height")) * MIL)
        if hole.get("holeType") != "SLOT":
            drill = (drill[0], drill[0])
        elif round(_num(b.get("relativeAngle")) / 90.0) % 2:
            drill = (drill[1], drill[0])
        layer = self.cu(b.get("layerId"), bottom)
        layers = self.layers if b.get("layerId") == 12 else [layer] if layer is not None else []
        kind, ring = str(shape.get("padType") or "RECT").lower(), None
        w, h = _num(shape.get("width")) * MIL, _num(shape.get("height")) * MIL
        if kind == "polygon":
            pts = _path_points(shape.get("path"))[0]
            if len(pts) >= 3:
                own = 0.0  # the path is already in footprint axes
                w = (max(p[0] for p in pts) - min(p[0] for p in pts)) * MIL
                h = (max(p[1] for p in pts) - min(p[1] for p in pts)) * MIL
                ring = [(iu(q[0] * MIL), iu(-q[1] * MIL)) for q in (place(*p) for p in pts)]
        turn = (angle - own if bottom else angle + own) % 360.0
        return SimplePad(b.get("num"), net, x * MIL, -y * MIL, w, h, layers, drill, kind, turn,
                         npth=drill[0] > 0 and not b.get("plated", True), ring=ring)

    def part(self, rec, pads, ref, value, lib, x, y, angle, bottom):
        """A placed footprint: its pads, body outline and any copper it brings along."""
        place = _placement(x, y, angle, bottom)
        graphics = []
        for t, b in rec.values():
            lid = b.get("layerId")
            if t not in ("POLY", "LINE", "ARC") or lid not in (3, 4, 48):
                continue
            if t == "POLY":
                pts = _path_points(b.get("path"))[0]
            else:
                start = (_num(b.get("startX")), _num(b.get("startY")))
                pts = [start] + _arc(*start, _num(b.get("endX")), _num(b.get("endY")), _num(b.get("angle")) if t == "ARC" else 0.0)
            pts = [(iu(q[0] * MIL), iu(-q[1] * MIL)) for q in (place(*p) for p in pts)]
            if pts:
                side = bottom != (lid == 4)
                layer = (B_CRTYD if bottom else F_CRTYD) if lid == 48 else (B_SILKS if side else F_SILKS)
                graphics.append(SimpleGraphic(layer, BBox.around(pts)))
        self.footprints.append(SimpleFootprint(ref, value, lib, B_CU if bottom else F_CU, x * MIL, -y * MIL, pads, graphics))
        self.draw(rec, place, bottom, pads)


def _resolve(attrs, value, depth=0):
    """`={Manufacturer Part}` points at another attribute."""
    value = str(value or "")
    if depth > 4 or not value.startswith("="):
        return value
    return re.sub(r"\{([^{}]+)\}", lambda m: _resolve(attrs, attrs.get(m.group(1)), depth + 1), value[1:]).strip()


def _pro_rules(rec, everything):
    """({net: class}, default class, [(positive, negative)], [classes without a member list])"""
    rules, default, pairs = {}, {}, defaultdict(dict)
    selectors, members, named = [], {}, []
    for rid, (t, b) in rec.items():
        parts = _id_parts(rid)
        if t == "RULE" and len(parts) > 2:
            rules[(parts[1], parts[2])] = b
            if b.get("ruleState") == "DEFAULT":
                default[parts[1]] = parts[2]
        elif t == "RULE_SELECTOR" and len(parts) > 1 and isinstance(parts[1], list):
            selectors.append((_num(b.get("ruleOrder")), parts[1], b.get("ruleKeyValue") or {}))
        elif t == "NET" and b.get("differentialName") and len(parts) > 1:
            pairs[b["differentialName"]]["p" if b.get("isPositiveNet") else "n"] = parts[1]
    for rid, (t, b) in everything:
        parts = _id_parts(rid)
        if t == "NET_CLASS" and len(parts) > 1:
            members[parts[1]] = b.get("nets") or []
        elif t == "DIFFERENTIAL_PAIR" and b.get("positiveNet") and b.get("negativeNet"):
            named.append((b["positiveNet"], b["negativeNet"]))

    def describe(chosen):
        track, safe = chosen.get("TRACK"), chosen.get("SAFE")
        out = {"name": str(track or "?"), "width": 0.0, "clearance": 0.0}
        content = (((rules.get(("TRACK", track)) or {}).get("ruleContext") or {}).get("track") or {}).get("content") or []
        if content:
            out["width"] = round(_num(content[0].get("stroDef")) * MIL, 4)
            out["min_width"] = round(_num(content[0].get("stroMin")) * MIL, 4)
        spacing = ((rules.get(("SAFE", safe)) or {}).get("ruleContext") or {}).get("safeSpacing") or []
        try:
            out["clearance"] = round(_num(spacing[0]["content"][0][0]) * MIL, 4)
        except (IndexError, KeyError, TypeError):
            pass
        if chosen.get("DIFFER_ENTAIL"):
            out["pair_rule"] = chosen["DIFFER_ENTAIL"]
        return out

    base = {k: default.get(k) for k in ("TRACK", "SAFE") if default.get(k)}
    pair_nets = {name: list(p.values()) for name, p in pairs.items()}
    chosen, unknown = defaultdict(dict), []
    for _, target, keys in sorted(selectors, key=lambda s: s[0]):
        kind, name = target[0], target[1] if len(target) > 1 else ""
        keys = {k: v for k, v in keys.items() if k in ("TRACK", "SAFE", "DIFFER_ENTAIL") and isinstance(v, str)}
        if not keys:
            continue
        if kind == "NET_CLASS" and name not in members:
            unknown.append(str(name))
        nets = {"NET": [name], "NET_CLASS": members.get(name, []), "DIFF_PAIR": pair_nets.get(name, [])}.get(kind, [])
        for net in nets:
            for k, v in keys.items():
                chosen[net].setdefault(k, v)
    found = [(p["p"], p["n"]) for p in pairs.values() if len(p) == 2]
    return ({net: describe(dict(base, **c)) for net, c in chosen.items()}, describe(base) if base else None,
            found + [p for p in named if p not in found], unknown)


def _build_pro(board, docs, path):
    rec = board["rec"]
    libs = {d["uuid"]: d for d in docs if d["docType"] == "FOOTPRINT"}
    devices = {d["uuid"]: (d["rec"].get("META") or ("", {}))[1].get("attributes") or {} for d in docs if d["docType"] == "DEVICE"}
    b = _Pro(rec)
    attrs, by_pad, by_num = defaultdict(dict), {}, {}
    for rid, (t, r) in rec.items():
        if t == "ATTR" and r.get("parentId"):
            attrs[r["parentId"]][r.get("key")] = r.get("value")
        elif t == "PAD_NET":
            parts = _id_parts(rid)
            if len(parts) > 3 and parts[3]:
                by_pad[(parts[1], str(parts[3]))] = str(r.get("padNet") or "")
            if len(parts) > 2:
                by_num.setdefault((parts[1], str(parts[2])), str(r.get("padNet") or ""))

    def flat(x, y):
        return x, y

    b.draw(rec, flat)
    special, missing = 0, []
    for cid, (t, r) in rec.items():
        if t == "PAD":  # a pad drawn on the board itself, usually a mounting hole
            pad = b.pad(r, str(r.get("netName") or ""), flat, 0.0, False)
            b.footprints.append(SimpleFootprint(r.get("num"), "", "", F_CU, mm(pad.GetPosition().x), mm(pad.GetPosition().y), [pad]))
            special += bool(r.get("specialPad"))
        if t != "COMPONENT":
            continue
        own = dict(r.get("attrs") or {}, **attrs[cid])
        dev = devices.get(str(own.get("Device") or "").split("|")[0]) or {}
        lib = next((libs[u] for u in (str(a.get("Footprint") or "").split("|")[0] for a in (own, dev)) if u in libs), None)
        ref = str(own.get("Designator") or "")
        both = dict(dev, **{k: v for k, v in own.items() if v not in (None, "")})
        value = next((v for v in (_resolve(both, both.get(k)) for k in ("Value", "Name", "Manufacturer Part")) if v), "")
        if lib is None:
            missing.append(ref or cid)
            continue
        x, y, angle, bottom = _num(r.get("x")), _num(r.get("y")), _num(r.get("angle")), r.get("layerId") == 2
        place, pads = _placement(x, y, angle, bottom), []
        for pid, (kind, p) in lib["rec"].items():
            if kind == "PAD":
                net = by_pad.get((cid, str(pid)))
                if net is None:
                    net = by_num.get((cid, str(p.get("num"))), "")
                pads.append(b.pad(p, net, place, angle, bottom))
                special += bool(p.get("specialPad"))
        b.part({k: v for k, v in lib["rec"].items() if v[0] != "PAD"}, pads, ref, value, lib["title"], x, y, angle, bottom)

    poured = {_id_parts(rid)[-1]: r.get("pourFill") or [] for rid, (t, r) in rec.items() if t == "POURED"}
    for rid, (t, r) in rec.items():
        layer = b.cu(r.get("layerId")) if t == "POUR" else None
        if layer is None:
            continue
        rings, strokes = [], []
        for item in poured.get(rid, []):
            if item.get("fill"):
                rings += _rings(item.get("path"), TEN_MIL)
            for sub in _subpaths(item.get("path")) if not item.get("fill") else []:
                pts = _ring(sub, TEN_MIL)
                half = iu(_num(item.get("strokeWidth")) * TEN_MIL / 2.0)
                strokes += [p + q + (half,) for p, q in zip(pts, pts[1:])]
        fine = _num((r.get("pourType") or {}).get("fineness"))
        b.copper(str(r.get("netName") or ""), layer, rings, str(r.get("name") or ""), _rings(r.get("path"), MIL),
                 fine / 2.0 * MIL, strokes)

    stack = _pro_stack(rec)
    data = b.finish("easyeda-pro", "EasyEDA Pro", board["title"], (stack or {}).get("total_mm"), stack)
    data["path"] = path
    extra = [kv for d in docs if d["docType"] not in ("FOOTPRINT", "SYMBOL", "DEVICE") for kv in d["rec"].items()]
    data["netclass"], data["default_class"], data["diff_pairs"], unknown = _pro_rules(rec, extra)
    notes = data["not_judged"]
    if missing:
        notes.append(("Parts without a footprint in the file", "%d part(s) have no pads here and were not judged: %s" % (
            len(missing), ", ".join(sorted(missing)[:12]))))
    if unknown:
        notes.append(("Net classes without a member list", "%s: the file names the class but not its nets, so the default rule was used" % (
            ", ".join(sorted(set(unknown))))))
    if special:
        notes.append(("Pads with a different shape per layer", "%d pad(s) judged with their default shape" % special))
    return data


# ----------------------------------------------------- EasyEDA Standard board
def _svg_rings(path):
    """Sub-paths of an SVG path as point lists in file units (y down)."""
    toks = re.findall(r"[MmLlHhVvCcQqAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", str(path or ""))
    out, cur, x, y, i, cmd = [], [], 0.0, 0.0, 0, "M"
    size = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "A": 7}
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if cur:
                    x, y = cur[0]
                continue
        up = cmd.upper()
        n = size.get(up, 2)
        if up == "Z" or i + n > len(toks) or any(t.isalpha() for t in toks[i:i + n]):
            break
        v = [float(t) for t in toks[i:i + n]]
        i += n
        ox, oy = (x, y) if cmd.islower() else (0.0, 0.0)
        if up == "M":
            if cur:
                out.append(cur)
            x, y = v[0] + ox, v[1] + oy
            cur, cmd = [(x, y)], "l" if cmd == "m" else "L"
        elif up in "LHV":
            x, y = (v[0] + ox if up != "V" else x), (v[-1] + oy if up != "H" else y)
            cur.append((x, y))
        elif up == "A":
            ex, ey = v[5] + ox, v[6] + oy
            r, d = max(abs(v[0]), 1e-9), math.hypot(ex - x, ey - y)
            half = math.degrees(math.asin(min(1.0, d / (2.0 * r)))) * 2.0
            sweep = (360.0 - half if v[3] else half) * (1 if v[4] else -1)
            cur += _arc(x, y, ex, ey, sweep)
            x, y = ex, ey
        else:
            c = [v[k] + (ox if k % 2 == 0 else oy) for k in range(n)]
            p1, p2, end = ((c[0], c[1]), (c[2], c[3]), (c[4], c[5])) if up == "C" else (
                (x + 2 * (c[0] - x) / 3, y + 2 * (c[1] - y) / 3), (c[2] + 2 * (c[0] - c[2]) / 3, c[3] + 2 * (c[1] - c[3]) / 3), (c[2], c[3]))
            for k in range(1, 9):
                t = k / 8.0
                q = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
                cur.append((q[0] * x + q[1] * p1[0] + q[2] * p2[0] + q[3] * end[0],
                            q[0] * y + q[1] * p1[1] + q[2] * p2[1] + q[3] * end[1]))
            x, y = end
    if cur:
        out.append(cur)
    return [r[:-1] if len(r) > 3 and math.hypot(r[0][0] - r[-1][0], r[0][1] - r[-1][1]) < 1e-3 else r for r in out]


class _Std(_Board):
    """EasyEDA Standard: `~` separated shapes in 10 mil units, y down."""

    def __init__(self, doc):
        head = str(doc.get("canvas") or "").split("~")
        self.ox, self.oy = (_num(head[16]), _num(head[17])) if len(head) > 17 else (0.0, 0.0)
        inner = []
        for row in doc.get("layers") or []:
            f = str(row).split("~")
            if len(f) > 5 and f[0].isdigit() and 21 <= int(f[0]) <= 50 and f[5] == "true":
                inner.append(int(f[0]) - 20)
        super().__init__([F_CU] + [INNER[k] for k in sorted(inner)] + [B_CU])

    def cu(self, lid):
        lid = str(lid).strip()
        if lid in ("1", "2"):
            return F_CU if lid == "1" else B_CU
        layer = INNER.get(int(lid) - 20) if lid.isdigit() and 21 <= int(lid) <= 50 else None
        return layer if layer in self.layers else None

    def at(self, x, y):
        return (_num(x) - self.ox) * TEN_MIL, (_num(y) - self.oy) * TEN_MIL

    def points(self, text):
        v = [t for t in re.split(r"[\s,]+", str(text).strip()) if t]
        return [self.at(a, b) for a, b in zip(v[::2], v[1::2])]

    def rings_of(self, path):
        out = [[(iu(p[0]), iu(p[1])) for p in (self.at(*q) for q in r)] for r in _svg_rings(path)]
        return [r for r in out if len(r) >= 3]

    def hole(self, f):
        x, y = self.at(f[1], f[2])
        d = 2.0 * _num(f[3]) * TEN_MIL
        pad = SimplePad("", "", x, y, d, d, self.layers, (d, d), "ellipse", 0.0, npth=True)
        return pad

    def pad(self, f):
        f = f + [""] * (17 - len(f))
        x, y = self.at(f[2], f[3])
        w, h = _num(f[4]) * TEN_MIL, _num(f[5]) * TEN_MIL
        d, slot = 2.0 * _num(f[9]) * TEN_MIL, _num(f[13]) * TEN_MIL
        drill = (d, d) if slot <= 0 or d <= 0 else (d, slot) if h > w else (slot, d)
        layer = self.cu(f[6])
        kind, ring = f[1].lower(), None
        if kind == "polygon":
            pts = self.points(f[10])
            ring = [(iu(p[0]), iu(p[1])) for p in pts] if len(pts) >= 3 else None
        layers = self.layers if f[6] == "11" else [layer] if layer is not None else []
        return SimplePad(f[8], f[7], x, y, w, h, layers, drill, kind, _num(f[11]) % 360.0,
                         npth=d > 0 and f[15] == "N", ring=ring)

    def draw(self, text, owner=None):
        """One shape; owner is the pad list when it belongs to a footprint."""
        f = text.split("~")
        kind = f[0]

        def net_of(net, layer, pts):
            if net or owner is None:
                return net
            hit = next((p for p in owner if layer in p.GetLayerSet().Seq()
                        and any(p.HitTest(Vec2(iu(x), iu(y))) for x, y in pts)), None)
            return hit.GetNetname() if hit else ""

        if kind in ("TRACK", "ARC", "CIRCLE"):
            if kind == "TRACK":
                width, lid, net, pts = f[1], f[2], f[3], self.points(f[4])
            elif kind == "ARC":
                width, lid, net = f[1], f[2], f[3]
                pts = [self.at(*q) for r in _svg_rings(f[4])[:1] for q in r]
            else:
                width, lid, net = f[4], f[5], ""
                pts = [self.at(*q) for q in _circle(_num(f[1]), _num(f[2]), _num(f[3]))]
                pts.append(pts[0])
            layer = self.cu(lid)
            if lid == "10":
                self.segs += [p + q for p, q in zip(pts, pts[1:])]
            elif layer is not None and len(pts) > 1:
                self.line(net_of(net, layer, pts), layer, pts, _num(width) * TEN_MIL)
        elif kind == "VIA":
            x, y = self.at(f[1], f[2])
            self.vias.append({"net": net_of(f[4], F_CU, [(x, y)]), "x": x, "y": y, "dia": _num(f[3]) * TEN_MIL,
                              "drill": 2.0 * _num(f[5]) * TEN_MIL, "top": F_CU, "bottom": B_CU, "sealed": False})
        elif kind == "SOLIDREGION":
            lid, net, rings, use = f[1], f[2], self.rings_of(f[3]), f[4] if len(f) > 4 else "solid"
            layer = self.cu(lid)
            if not rings:
                return
            if use == "npth" or lid == "11":
                self.cutouts += rings
            elif layer is not None and use == "cutout":
                self.keepout([layer], rings, False, False, False, False)  # keeps pours away, nothing else
            elif layer is not None:
                pts = [(mm(x), mm(y)) for r in rings for x, y in r]
                self.copper(net_of(net, layer, pts), layer, rings, "fill")
        elif kind == "COPPERAREA":
            layer = self.cu(f[2])
            if layer is None:
                return
            try:
                islands = json.loads(f[10]) if len(f) > 10 and f[10] else []
            except ValueError:
                islands = []
                self.unparsed["COPPERAREA fill"] += 1
            rings = [r for island in islands or [] for part in (island if isinstance(island, list) else [island])
                     for r in self.rings_of(part)]
            self.copper(f[3], layer, rings, f[7] if len(f) > 7 else "", self.rings_of(f[4]))
        elif kind == "TEXT" and len(f) > 10:
            if f[7] in ("3", "4") and f[1] == "L":
                self.texts.append(f[10])
            elif self.cu(f[7]) is not None:
                self.unparsed["text on copper"] += 1
        elif kind == "RECT" and len(f) > 5 and self.cu(f[5]) is not None:
            self.unparsed["RECT on copper"] += 1

    def part(self, text):
        subs = text.split("#@$")
        f = subs[0].split("~")
        info = f[3].split("`") if len(f) > 3 else []
        info = dict(zip(info[::2], info[1::2]))
        layer = B_CU if len(f) > 7 and f[7] == "2" else F_CU
        ref = value = ""
        pads, graphics, rest = [], [], []
        for s in subs[1:]:
            g = s.split("~")
            if g[0] == "PAD":
                pads.append(self.pad(g))
            elif g[0] == "HOLE":
                pads.append(self.hole(g))
            elif g[0] == "TEXT" and len(g) > 10 and g[1] in ("P", "N"):
                ref, value = (g[10], value) if g[1] == "P" else (ref, g[10])
            else:
                rest.append(s)
                pts, lid = [], ""
                if g[0] == "TRACK" and len(g) > 4:
                    lid, pts = g[2], self.points(g[4])
                elif g[0] == "SOLIDREGION" and len(g) > 3:
                    lid, pts = g[1], [(mm(x), mm(y)) for r in self.rings_of(g[3]) for x, y in r]
                elif g[0] == "CIRCLE" and len(g) > 5:
                    lid, pts = g[5], [self.at(*q) for q in _circle(_num(g[1]), _num(g[2]), _num(g[3]))]
                on = {"3": F_SILKS, "4": B_SILKS, "99": B_CRTYD if layer == B_CU else F_CRTYD}.get(lid)
                if pts and on is not None:
                    graphics.append(SimpleGraphic(on, BBox.around([(iu(x), iu(y)) for x, y in pts])))
        x, y = self.at(f[1], f[2])
        self.footprints.append(SimpleFootprint(ref, value, info.get("package", ""), layer, x, y, pads, graphics))
        for s in rest:
            self.draw(s, pads)


def _load_std(path):
    name = os.path.basename(path)
    doc = json.loads(_read_text(path))
    if isinstance(doc, dict) and "dataStr" in doc and "shape" not in doc:  # wrapped by the project export
        doc = json.loads(doc["dataStr"]) if isinstance(doc["dataStr"], str) else doc["dataStr"]
    if not isinstance(doc, dict) or not isinstance(doc.get("shape"), list):
        raise EasyEdaError("%s is JSON but not an EasyEDA Standard board (no shape list)" % name)
    head = doc.get("head")
    kind = str(head.get("docType") if isinstance(head, dict) else str(head or doc.get("docType") or "").split("~")[0])
    if kind != "3":
        raise EasyEdaError("%s is an EasyEDA Standard document of type %s; pcb-judge needs the PCB (docType 3)" % (name, kind or "?"))
    b = _Std(doc)
    for text in doc["shape"]:
        text = str(text)
        if text.startswith("LIB~"):
            b.part(text)
        elif text.startswith(("PAD~", "HOLE~")):
            f = text.split("~")
            pad = b.pad(f) if f[0] == "PAD" else b.hole(f)
            ref = f[8] if f[0] == "PAD" and not f[7] and _num(f[9]) > 0 else ""
            b.footprints.append(SimpleFootprint(ref, "", "", F_CU, mm(pad.GetPosition().x), mm(pad.GetPosition().y), [pad]))
        else:
            b.draw(text)
    data = b.finish("easyeda-std", "EasyEDA Standard", os.path.splitext(name)[0], None, None)
    data["path"] = path
    rule = (doc.get("DRCRULE") or {}).get("Default")
    if isinstance(rule, dict):
        width = round(_num(rule.get("trackWidth")) * TEN_MIL, 4)
        data["default_class"] = {"name": "Default", "width": width, "min_width": width,
                                 "clearance": round(_num(rule.get("clearance")) * TEN_MIL, 4)}
    return data


# ----------------------------------------------------- EasyEDA Pro CLI DRC
def find_easyeda_cli(explicit=None):
    if explicit:
        return explicit if os.path.exists(explicit) else None
    found = shutil.which("EasyEDA-Pro") or shutil.which("easyeda-pro")
    if found:
        return found
    mac = "/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro"
    return mac if os.path.exists(mac) else None


def _same_project(session, project):
    """True when any path the session reports is this project (its folder or its index file)."""
    want = {os.path.realpath(project)}
    if os.path.isdir(project):
        want |= {os.path.realpath(os.path.join(project, n)) for n in os.listdir(project) if n.lower().endswith(".eprj3")}
    return any(isinstance(v, str) and os.path.isabs(v) and os.path.realpath(v) in want for v in session.values())


def run_easyeda_drc(project, explicit_cli=None):
    """Ask an editor session that already has this project open for its DRC.

    Returns (result, error code, error text). Never opens or changes a project.
    """
    cli = find_easyeda_cli(explicit_cli)
    if not cli:
        return None, "D00", "EasyEDA-Pro CLI not found; live DRC skipped."
    if not project:
        return None, "D00", "Live DRC needs the .eprj3 or .eprj project open in EasyEDA Pro; an exported file has no session."
    try:
        proc = subprocess.run([cli, "session", "list"], capture_output=True, text=True, timeout=15)
        sessions = json.loads(proc.stdout or "{}").get("value") or []
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError) as exc:
        return None, "D02", "EasyEDA-Pro session list failed: %s" % str(exc)[:200]
    sid = next((s.get("sessionId") for s in sessions
                if isinstance(s, dict) and s.get("status") == "alive" and _same_project(s, project)), None)
    if not sid:
        return None, "D00", "No open EasyEDA Pro session for %s; open the project to enable live DRC." % project
    code = "return await eda.pcb_Drc.checkDetailed({ includeGroups: false });"
    try:
        proc = subprocess.run([cli, "invoke", "--session", str(sid), "--code", code], capture_output=True, text=True, timeout=120)
        payload = json.loads(proc.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return None, "D02", "EasyEDA-Pro DRC invoke failed: %s" % str(exc)[:200]
    if not payload.get("ok"):
        return None, "D01", str((payload.get("error") or {}).get("message") or proc.stderr or "the DRC call returned ok=false")[:250]
    value = payload.get("value") or {}
    items = []
    for v in value.get("violations") or []:
        pos = v.get("position") or {}
        items.append({
            "type": str(v.get("errorType") or v.get("ruleName") or "DRC"), "rule": str(v.get("ruleName") or ""),
            "at": [round(_num(pos.get("x")) * MIL, 3), round(-_num(pos.get("y")) * MIL, 3)] if pos else None,
            "text": str(v.get("explanation") or ""),
            "objects": [" ".join(str(v.get(k) or "") for k in (a + "Type", a)).strip() for a in ("obj1", "obj2") if v.get(a)],
            "actual_mm": round(_num(v["minDistance"]) * TEN_MIL, 4) if v.get("minDistance") is not None else None,
            "rule_mm": round(_num(v["clearance"]) * TEN_MIL, 4) if v.get("clearance") is not None else None})
    return {"cli": cli, "items": items, "state": str(value.get("state") or ""),
            "failed_items": value.get("failedItems") or 0, "total": value.get("totalCount") or len(items)}, None, None
