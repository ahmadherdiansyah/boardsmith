#!/usr/bin/env python3
"""pcb_judge.py - read-only PCB layout judgement.

Measures a KiCad board and reports evidence-backed findings for layout,
RF paths, power blocks, signal routing and manufacturability. It never moves,
routes, refills or saves the board; --save-board / --refill-zones are never
passed to kicad-cli.

Run with KiCad's own Python (pcbnew).
"""
from __future__ import annotations

import argparse
import hashlib
import html as _html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from collections import Counter, defaultdict

try:
    import pcbnew
    HAS_PCBNEW = True
except Exception as _pcbnew_exc:  # pragma: no cover - environment guard
    pcbnew = None
    HAS_PCBNEW = False

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import easyeda_loader  # noqa: E402

if HAS_PCBNEW:
    easyeda_loader.use_pcbnew_layers(pcbnew)
F_CU, B_CU = easyeda_loader.F_CU, easyeda_loader.B_CU
F_SILKS, B_SILKS = easyeda_loader.F_SILKS, easyeda_loader.B_SILKS
F_CRTYD, B_CRTYD = easyeda_loader.F_CRTYD, easyeda_loader.B_CRTYD

SCHEMA_VERSION = 1


def board_state(path):
    """Content hash and save time of the judged board, so that a later change is noticed (pcbflow.py freshness)."""
    files, root = [path], path if os.path.isdir(path) else os.path.dirname(path)
    pcb = os.path.join(root, "pcb")
    if (os.path.isdir(path) or path.lower().endswith(".eprj3")) and os.path.isdir(pcb):
        files = sorted(os.path.join(pcb, f) for f in os.listdir(pcb) if f.endswith(".epcb2")) or files
    digest = hashlib.sha256()
    try:
        for name in files:
            with open(name, "rb") as fh:
                digest.update(fh.read())
        return {"sha256": digest.hexdigest(), "modified": max(map(os.path.getmtime, files))}
    except OSError:
        return {}
TOOL_VERSION = "1.2.0"

SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SEV_LABEL = {k: k.upper() for k in SEV_ORDER}

REFILL_CODE = """
import json, sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
def areas():
    out = {}
    for i, z in enumerate(b.Zones()):
        if z.GetIsRuleArea():
            continue
        for l in z.GetLayerSet().Seq():
            has = z.HasFilledPolysForLayer(l)
            out[(i, l)] = (z.GetFilledPolysList(l).Area() / 1e12 if has else 0.0, z.GetNetname())
    return out
old = areas()
b.BuildConnectivity()
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
new = areas()
with open(sys.argv[2], "w") as fh:
    json.dump([{"net": n, "layer": b.GetLayerName(k[1]), "old": a, "new": new[k][0]}
               for k, (a, n) in old.items()], fh)
"""

# kicad-cli --schematic-parity types; the rest default to medium.
PARITY_SEVERITY = {
    "net_conflict": "high",
    "missing_footprint": "high",
    "extra_footprint": "low",
    "duplicate_footprints": "low",
}

DRC_SEVERITY = {
    "shorting_items": "critical",
    "clearance": "critical",
    "copper_edge_clearance": "high",
    "creepage": "high",
    "hole_clearance": "high",
    "hole_near_hole": "medium",
    "annular_width": "medium",
    "drilled_holes": "medium",
    "unconnected_items": "high",
    "track_dangling": "medium",
    "via_dangling": "low",
    "starved_thermal": "medium",
    "zone_has_empty_net": "high",
    "isolated_copper": "low",
    "silk_over_copper": "low",
    "silk_overlap": "low",
    "silk_edge_clearance": "low",
    "courtyard_overlap": "low",
    "pth_annular_ring": "medium",
    "npth_annular_ring": "low",
    "lib_footprint_issues": "low",
    "lib_footprint_mismatch": "low",
    "text_height": "low",
    "text_thickness": "low",
}

DEFAULT_THRESHOLDS = {
    "edge_clearance_mm": 0.25,
    "edge_clearance_min_mm": 0.2,
    "min_drill_mm": 0.2,
    "min_drill_hard_mm": 0.15,
    "min_annular_mm": 0.125,
    "pad_ring_mm": 0.2,
    "aspect_ratio": 8.0,
    "aspect_ratio_max": 10.0,
    "fine_track_mm": 0.127,
    "heavy_copper_track_mm": 0.178,
    "test_point_mm": 0.89,
    "test_point_top_mm": 1.02,
    "test_point_good_mm": 1.27,
    "probe_clearance_mm": 2.54,
    "screw_clearance_mm": 0.5,
    "reference_cap_mm": 5.0,
    "plane_margin_mm": 2.29,
    "decoupling_good_mm": 5.0,
    "decoupling_mm": 10.0,
    "delta_t_c": 10.0,
    "via_plating_um": 18.0,
    "parallel_gap_mm": 25.0,
    "parallel_close_mm": 2.54,
    "parallel_len_mm": 10.0,
    "gnd_coverage_min": 0.45,
    "rf_plane_min": 0.95,
    "rf_parallel_mm": 5.0,
    "spacing_heights": 3.0,
    "spacing_mm": 0.762,
    "crosstalk_len_mm": 10.0,
    "speaker_width_mm": 0.762,
    "return_via_radius_mm": 5.08,
    "pair_skew_mm": 1.27,
    "pair_skew_usb2_mm": 3.81,
    "diff_pair_gap_uniformity": 1.5,
    "pair_fanout_mm": 3.0,
    "stub_mm_gbps": 7.62,
    "silk_pad_overlap_mm2": 0.05,
}

def _load_evidence():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence.json"), encoding="utf-8") as fh:
        return json.load(fh)


EVIDENCE = _load_evidence()
READ_AS = {"text": "", "summary": ", read as a summary", "abstract": ", abstract read", "secondary": ", read second-hand"}


def basis_of(rule):
    """What a finding rests on: {"kind", "text", "sources"} from evidence.json."""
    entry = EVIDENCE["rules"].get(rule) or EVIDENCE["rules"]["D-*" if rule.startswith("D-") else rule]
    cites = ["%s %s (%s%s)" % (key, where, EVIDENCE["sources"][key]["kind"], READ_AS[EVIDENCE["sources"][key]["read"]])
             for key, where in entry.get("cite") or []]
    lead = {"file": "Fact from the files", "sourced": "Sourced", "principle": "Principle sourced, the source gives no number",
            "screening": "Screening value"}[entry["basis"]]
    return {"kind": entry["basis"], "text": "%s. %s%s" % (lead, entry["note"], " [" + "; ".join(cites) + "]" if cites else ""),
            "sources": [key for key, _ in entry.get("cite") or []]}


# IPC-2221B table 6-1, conductor spacing in mm for a voltage (DC or AC peak):
# (up to V, column B1 internal, column B2 external uncoated below 3050 m).
# Read in a full reproduction (Altair PollEx help), not in the standard itself.
# IPC-2221C (December 2023) replaced this table; its values were not readable.
CLEARANCE_TABLE = (
    (15, 0.05, 0.10),
    (30, 0.05, 0.10),
    (50, 0.10, 0.60),
    (100, 0.10, 0.60),
    (150, 0.20, 0.60),
    (170, 0.20, 1.25),
    (250, 0.20, 1.25),
    (300, 0.20, 1.25),
    (500, 0.25, 2.50),
)
CLEARANCE_PER_VOLT = (0.0025, 0.005)  # mm for every volt above 500 V, B1 and B2


def required_clearance(dv, internal):
    column = 1 if internal else 2
    for row in CLEARANCE_TABLE:
        if dv <= row[0]:
            return row[column]
    return CLEARANCE_TABLE[-1][column] + (dv - CLEARANCE_TABLE[-1][0]) * CLEARANCE_PER_VOLT[column - 1]


RF_PATTERNS = [r"^RF_", r"^ANT_", r"GPS_RF", r"PA_OUT"]
POWER_PATTERNS = [r"^3V3", r"^5V", r"^1V8", r"^VBUS", r"^VBAT", r"^PACK", r"^BATT", r"^PA_DRAIN", r"^VIN$", r"^VDD", r"^VCC",
                  r"^(?!(EN|PG|PGOOD|ADC|SNS|SENSE|DET|SEL|FB)_).*_\d+V\d*$"]
POWER_EXCLUDE = [r"_EN$", r"_NTC$", r"_FB$", r"_SENSE$", r"_STAT$", r"_PG$", r"_CS$", r"_INT$",
                 r"_ONOFF$", r"RST$", r"PPS$", r"ISET", r"CHG_FAST", r"TR_SW$"]


GND_RX = re.compile(r"^(A|D|P|S|RF)?GND|_GND$|^[AD]?VSS(A|D)?$", re.I)


def bare_net(net):
    """Net name without KiCad's sheet path: /Radio/RF_OUT -> RF_OUT.

    A slash that belongs to the name itself is stored as {slash}, so splitting
    on "/" is safe.
    """
    return (net or "").rsplit("/", 1)[-1]


def net_aliases(net):
    """Spellings of one net that the patterns are tried against.

    KiCad power symbols are +3.3V and +BATT while the patterns are written as
    3V3 and BATT; without the aliases a whole domain is skipped silently.
    """
    bare = bare_net(net)
    canon = re.sub(r"^(\d+)\.(\d+)V", r"\1V\2", bare.lstrip("+"))
    return {net or "", bare, canon}


def shadow_project(path, tmp):
    """Stand-in for the project folder, for tools that write beside the board.

    The project's own files are copied and everything else (libraries, 3D
    models, subfolders) is linked, so what the tool writes lands in tmp. Parent
    folders are mirrored as far as "${KIPRJMOD}/.." paths reach.
    """
    src = os.path.dirname(os.path.abspath(path))
    up = 0
    for name in ("fp-lib-table", "sym-lib-table"):
        try:
            with open(os.path.join(src, name), encoding="utf-8", errors="replace") as fh:
                up = max([up] + [m.count("..") for m in re.findall(r"KIPRJMOD\}((?:/\.\.)+)", fh.read())])
        except OSError:
            pass
    chain = [src]
    for _ in range(up):
        chain.append(os.path.dirname(chain[-1]))
    dst = os.path.join(tmp, "p")
    os.mkdir(dst)
    for here, child in zip(chain[:0:-1], chain[-2::-1]):
        keep = os.path.basename(child)
        for name in os.listdir(here):
            if name != keep:
                os.symlink(os.path.join(here, name), os.path.join(dst, name))
        dst = os.path.join(dst, keep)
        os.mkdir(dst)
    for name in os.listdir(src):
        full, new = os.path.join(src, name), os.path.join(dst, name)
        if name.endswith(".lck"):
            continue
        if os.path.isfile(full) and (name.startswith(("fp-", "sym-")) or ".kicad_" in name):
            shutil.copyfile(full, new)
        else:
            os.symlink(full, new)
    return os.path.join(dst, os.path.basename(path))


def schematic_values(cli, sch, tmp):
    """{reference: value} from the schematic, or {} when it cannot be read."""
    out = os.path.join(tmp, "values.net")
    try:
        subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, sch],
                       capture_output=True, timeout=300)
        with open(out, encoding="utf-8") as fh:
            return dict(re.findall(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]*)"\)', fh.read()))
    except Exception:
        return {}


def net_hit(rxs, net):
    names = net_aliases(net)
    return any(r.search(n) for r in rxs for n in names)


def is_no_connect(net):
    return (net or "").startswith("unconnected-(")


def arc_points(x1, y1, xm, ym, x2, y2, step_deg=10.0):
    """Polyline through an arc given by start/mid/end, so length and spacing
    are measured on the copper instead of on the chord."""
    d = 2.0 * (x1 * (ym - y2) + xm * (y2 - y1) + x2 * (y1 - ym))
    if abs(d) < 1e-9:
        return [(x1, y1), (x2, y2)]
    s1, sm, s2 = x1 * x1 + y1 * y1, xm * xm + ym * ym, x2 * x2 + y2 * y2
    cx = (s1 * (ym - y2) + sm * (y2 - y1) + s2 * (y1 - ym)) / d
    cy = (s1 * (x2 - xm) + sm * (x1 - x2) + s2 * (xm - x1)) / d
    r = math.hypot(x1 - cx, y1 - cy)
    a1 = math.atan2(y1 - cy, x1 - cx)
    am = (math.atan2(ym - cy, xm - cx) - a1) % (2 * math.pi)
    a2 = (math.atan2(y2 - cy, x2 - cx) - a1) % (2 * math.pi)
    sweep = a2 if am <= a2 else a2 - 2 * math.pi
    n = max(2, int(math.ceil(abs(math.degrees(sweep)) / step_deg)))
    pts = [(cx + r * math.cos(a1 + sweep * i / n), cy + r * math.sin(a1 + sweep * i / n))
           for i in range(n + 1)]
    pts[0], pts[-1] = (x1, y1), (x2, y2)
    return pts


def mm(v):
    return pcbnew.ToMM(v) if HAS_PCBNEW else easyeda_loader.mm(v)


def iu(v):
    return pcbnew.FromMM(float(v)) if HAS_PCBNEW else easyeda_loader.iu(v)


def _vec2(x, y):
    return pcbnew.VECTOR2I(iu(x), iu(y)) if HAS_PCBNEW else easyeda_loader.Vec2(iu(x), iu(y))


def point_seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / l2
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _orient(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def seg_seg_dist(a, b):
    ax, ay, bx, by = a
    cx, cy, dx, dy = b
    d1 = _orient(ax, ay, bx, by, cx, cy)
    d2 = _orient(ax, ay, bx, by, dx, dy)
    d3 = _orient(cx, cy, dx, dy, ax, ay)
    d4 = _orient(cx, cy, dx, dy, bx, by)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(
        point_seg_dist(ax, ay, cx, cy, dx, dy),
        point_seg_dist(bx, by, cx, cy, dx, dy),
        point_seg_dist(cx, cy, ax, ay, bx, by),
        point_seg_dist(dx, dy, ax, ay, bx, by),
    )


def parallel_span(a, b):
    """(lo, hi) of segment b projected on segment a, or None if not parallel."""
    ax, ay, bx, by = a
    cx, cy, dx, dy = b
    ux, uy = bx - ax, by - ay
    la = math.hypot(ux, uy)
    vx, vy = dx - cx, dy - cy
    lb = math.hypot(vx, vy)
    if la < 1e-9 or lb < 1e-9:
        return None
    ux, uy = ux / la, uy / la
    cross = abs(ux * (vy / lb) - uy * (vx / lb))
    if cross > 0.34:  # more than ~20 degrees apart
        return None
    t1 = (cx - ax) * ux + (cy - ay) * uy
    t2 = (dx - ax) * ux + (dy - ay) * uy
    lo, hi = max(min(t1, t2), 0.0), min(max(t1, t2), la)
    return (lo, hi) if hi > lo else None


def parallel_overlap(a, b):
    """Overlap length of segment b projected on segment a, or 0 if not parallel."""
    span = parallel_span(a, b)
    return span[1] - span[0] if span else 0.0


def seg_of(t):
    return (t["x1"], t["y1"], t["x2"], t["y2"])


def seg_len(t):
    return math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])


def _box(points, margin):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin


def coupled_runs(segs, others, max_gap):
    """Total length the tracks in segs run beside each net in others.

    max_gap(s, o) is the edge-to-edge limit. Lengths add up over segments, so a
    run drawn as many short pieces counts the same as one long track; spans on
    one segment are merged so copper on both sides is not counted twice.
    Returns {(other net, layer): {"len", "gap", "at", "widths"}}; widths are the
    narrowest of each net inside the run.
    """
    spans = defaultdict(list)
    gaps, widths = {}, {}
    for i, s in enumerate(segs):
        a = seg_of(s)
        x0, x1 = min(a[0], a[2]), max(a[0], a[2])
        y0, y1 = min(a[1], a[3]), max(a[1], a[3])
        for o in others:
            if o["layer"] != s["layer"] or o["net"] == s["net"]:
                continue
            lim = max_gap(s, o)
            reach = lim + (s["w"] + o["w"]) / 2.0
            if (max(o["x1"], o["x2"]) < x0 - reach or min(o["x1"], o["x2"]) > x1 + reach
                    or max(o["y1"], o["y2"]) < y0 - reach or min(o["y1"], o["y2"]) > y1 + reach):
                continue
            b = seg_of(o)
            span = parallel_span(a, b)
            if span is None:
                continue
            gap = seg_seg_dist(a, b) - (s["w"] + o["w"]) / 2.0
            if gap < 0 or gap > lim:
                continue
            key = (o["net"], s["layer"])
            spans[(key, i)].append(span)
            if span[1] - span[0] > 0.1:  # a corner that only touches the run does not count
                old = widths.get(key, (s["w"], o["w"]))
                widths[key] = (min(old[0], s["w"]), min(old[1], o["w"]))
            if key not in gaps or gap < gaps[key][0]:
                gaps[key] = (gap, s["x1"], s["y1"])
    total = defaultdict(float)
    for (key, _), items in spans.items():
        end = None
        for lo, hi in sorted(items):
            if end is None or lo > end:
                total[key] += hi - lo
                end = hi
            elif hi > end:
                total[key] += hi - end
                end = hi
    return {k: {"len": v, "gap": gaps[k][0], "at": [gaps[k][1], gaps[k][2]], "widths": widths.get(k, (0.0, 0.0))}
            for k, v in total.items()}


def ampacity_a(width_mm, copper_um, delta_t):
    """Track current for a temperature rise, from the curve fit in ECSS-Q-ST-70-12C D.2.

    I = k0 * dT^k1 * (1550 * A_mm2)^(m0 * dT^m1); valid to 30 A and 100 C rise.
    The fit is of the vacuum chart of IPC-2152 (fig. 5-14), so in still air it
    reads some 10 to 15 % low, on the safe side. IPC-2152 has one chart for
    inner and outer copper, hence no layer factor.
    """
    return _ampacity_of_area(width_mm * copper_um / 1000.0, delta_t)


def _ampacity_of_area(area_mm2, delta_t):
    if area_mm2 <= 0 or delta_t <= 0:
        return 0.0
    k0, k1, m0, m1 = 0.0756, 0.4375, 0.5, 0.0301
    return k0 * delta_t ** k1 * (1550.0 * area_mm2) ** (m0 * delta_t ** m1)


def via_current_a(hole_mm, plating_um, delta_t):
    """A via is rated as a track with the barrel's cross section (ECSS 13.6.3; IPC-2152 A.3.4)."""
    t = plating_um / 1000.0
    return _ampacity_of_area(math.pi * (hole_mm + t) * t, delta_t) if hole_mm > 0 else 0.0


# Rates in Gb/s used when the project names none; the slowest common version of each interface.
BIT_RATES = {"SERDES": 10.0, "JESD": 10.0, "USB3": 5.0, "PCIE": 2.5, "HDMI": 3.4, "MIPI": 1.5, "DDR": 1.6}

BUS_ROLES = (
    {"SCK", "SCLK", "CLK", "MOSI", "MISO", "SDI", "SDO", "COPI", "CIPO", "CS", "NSS", "SS",
     "CMD", "D0", "D1", "D2", "D3", "DAT0", "DAT1", "DAT2", "DAT3"},
    {"BCLK", "BCK", "MCLK", "SCLK", "LRCK", "LRCLK", "WS", "DIN", "DOUT", "SD", "FS"},
)


def same_bus(a, b):
    """True when two nets look like lines of one synchronous bus."""
    ra, rb = (bare_net(n).upper().rsplit("_", 1)[-1] for n in (a, b))
    pa, pb = (bare_net(n).upper().rsplit("_", 1)[0] for n in (a, b))
    if any(ra in fam and rb in fam for fam in BUS_ROLES):
        return True
    return pa == pb and "_" in bare_net(a) and "_" in bare_net(b)


def _stackup_block(path):
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    start = text.find("(stackup")
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(text)):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


def _layer_chunks(block):
    chunks = []
    for m in re.finditer(r'\(layer\s+"', block):
        start = m.start()
        depth = 0
        for j in range(start, len(block)):
            if block[j] == "(":
                depth += 1
            elif block[j] == ")":
                depth -= 1
                if depth == 0:
                    chunks.append(block[start:j + 1])
                    break
    return chunks


def _series_dielectric(sheets):
    """(height, Er) of sheets between two copper layers, as capacitors in series; Er None when unknown."""
    height = sum(h for h, _ in sheets)
    if len(sheets) == 1:
        return sheets[0]
    if not height or any(not er for h, er in sheets if h > 0):
        return height, None
    return height, height / sum(h / er for h, er in sheets if h > 0)


def parse_stackup(path):
    """Ordered copper/dielectric model from the board's (stackup ...) block.

    Keeps the physical order so a signal layer's reference height and Er can be
    read directly. Values are the file's declared numbers, not fab measurements.
    """
    block = _stackup_block(path)
    if block is None:
        return None
    ordered = []
    for chunk in _layer_chunks(block):
        m = re.match(r'\(layer\s+"([^"]+)"', chunk)
        if not m:
            continue
        name = m.group(1)
        typ = re.search(r'\(type\s+"?([^")]+)"?\)', chunk)
        sheets = [(float(h.group(1)) if h else 0.0, float(e.group(1)) if e else None) for h, e in (
            (re.search(r"\(thickness\s+([\d.]+)", part), re.search(r"\(epsilon_r\s+([\d.]+)\)", part))
            for part in chunk.split("addsublayer"))]
        height, er = _series_dielectric(sheets)
        mat = re.search(r'\(material\s+"([^"]+)"\)', chunk)
        kind = None
        if typ and typ.group(1) == "copper":
            kind = "copper"
        elif typ and typ.group(1) in ("prepreg", "core"):
            kind = "dielectric"
        elif name.startswith("dielectric"):
            kind = "dielectric"
        if kind is None:
            continue
        ordered.append({
            "kind": kind,
            "name": name,
            "type": (typ.group(1) if typ else ""),
            "thickness_mm": height,
            "er": er,
            "material": (mat.group(1) if mat else ""),
        })
    copper = [{"layer": o["name"], "thickness_mm": o["thickness_mm"]}
              for o in ordered if o["kind"] == "copper"]
    total = sum(o["thickness_mm"] for o in ordered)
    return {"ordered": ordered, "copper": copper, "total_mm": round(total, 3)}


Z_FREE = 376.730313668  # ohm


def _microstrip(w, h, t, er):
    """Hammerstad and Jensen 1980: under 0.3 % for 0.01 <= w/h <= 100 and Er <= 128, zero thickness.

    The thickness step widens the strip; with 35 um copper a 2-D field solver
    agrees within about 1 % down to h = 0.1 mm. None outside the range.
    """
    if w <= 0 or h <= 0 or er < 1 or er > 128 or not 0.01 <= w / h <= 100:
        return None
    u, tn = w / h, t / h

    def air(u):
        f = 6 + (2 * math.pi - 6) * math.exp(-(30.666 / u) ** 0.7528)
        return Z_FREE / (2 * math.pi) * math.log(f / u + math.sqrt(1 + (2 / u) ** 2))
    if tn > 0:
        du = tn / math.pi * math.log(1 + 4 * math.e * math.tanh(math.sqrt(6.517 * u)) ** 2 / tn)
        u += 0.5 * du * (1 + 1 / math.cosh(math.sqrt(er - 1)))
    a = (1 + math.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49
         + math.log(1 + (u / 18.1) ** 3) / 18.7)
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    e_eff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
    return air(u) / math.sqrt(e_eff)


def _screw_head_mm(hole):
    """Largest pan head (ISO 7045) of the metric screw that fits this hole; 1.8 times the hole above M4."""
    for limit, head in ((2.4, 4.0), (2.9, 5.0), (3.6, 5.6), (4.8, 8.0)):
        if hole <= limit:
            return head
    return 1.8 * hole


def _via_nh(drill, h):
    """Inductance in nH of a via of this drill through a height h, both mm (Goldfarb and Pucel 1991)."""
    r = drill / 2.0
    q = math.sqrt(r * r + h * h)
    return 0.2 * (h * math.log((h + q) / r) + 1.5 * (r - q))


def _ellip_k(k):
    a, b = 1.0, math.sqrt(1.0 - k * k)
    while abs(a - b) > 1e-12:
        a, b = (a + b) / 2.0, math.sqrt(a * b)
    return math.pi / (2.0 * a)


def _coplanar(w, gap, h, er):
    """Coplanar line over a ground plane (Ghione and Naldi 1983/1987, zero thickness).

    GND beside the trace lowers Z0, so a wide-gap result is capped by the
    microstrip value where it is used. Copper of 35 um lowers the real value by
    a further 3 to 5 ohm (own field-solver check, no published figure found).
    """
    if min(w, gap, h) <= 0 or er <= 1:
        return None
    a, b = w / 2.0, w / 2.0 + gap
    k = a / b
    k1 = math.tanh(math.pi * a / (2 * h)) / math.tanh(math.pi * b / (2 * h))
    r = _ellip_k(k) / _ellip_k(math.sqrt(1 - k * k))
    r1 = _ellip_k(k1) / _ellip_k(math.sqrt(1 - k1 * k1))
    e_eff = (1 + er * r1 / r) / (1 + r1 / r)
    return 60 * math.pi / math.sqrt(e_eff) / (r + r1)


def _stripline(w, h_above, h_below, t, er_above, er_below):
    """Strip between two planes at different distances.

    Each side is half of a centred line (Wheeler 1978, with thickness) and the
    halves add as capacitances. Equal heights give Wheeler's value; for heights
    1:5 a 2-D field solver reads up to 7 % lower.
    """
    if min(w, h_above, h_below) <= 0 or min(er_above, er_below) < 1:
        return None

    def air(h):
        b = 2 * h + t
        dw = 0.0
        if t > 0:
            x = t / b
            m = 2 / (1 + 2.0 / 3.0 * x / (1 - x))
            dw = t / math.pi * (1 - 0.5 * math.log(
                (x / (2 - x)) ** 2 + (0.0796 * x / (w / b + 1.1 * x)) ** m))
        a = 8 * (b - t) / (math.pi * (w + dw))
        return 30 * math.log(1 + a / 2 * (a + math.sqrt(a * a + 6.27)))
    ya, yb = 1 / air(h_above), 1 / air(h_below)
    return 2 / math.sqrt((ya + yb) * (ya * er_above + yb * er_below))


def _zdiff_microstrip(z0, s, h):
    """Empirical pair factor of TI SNLA035 (AN-905); s is the edge gap, h the height.

    Refused below s/h = 0.5: there a field solver reads up to 14 % lower.
    """
    if z0 is None or h <= 0 or s / h < 0.5:
        return None
    return 2.0 * z0 * (1.0 - 0.48 * math.exp(-0.96 * s / h))


def _zdiff_stripline(z0, s, h_above, h_below):
    """Empirical pair factor of TI SNLA035 (AN-905) for a pair midway between its planes.

    Refused below s/b = 0.4 and when one plane is over twice as far as the other.
    """
    b = h_above + h_below
    if z0 is None or b <= 0 or s / b < 0.4 or max(h_above, h_below) > 2 * min(h_above, h_below):
        return None
    return 2.0 * z0 * (1.0 - 0.374 * math.exp(-2.9 * s / b))


class Judge:
    def __init__(self, path, cfg, args):
        kicad = str(path).lower().endswith(".kicad_pcb")
        data = None if kicad else easyeda_loader.load(path, getattr(args, "pcb", None))
        self.backend = "kicad" if kicad else data["backend"]
        self.project_dir = None if kicad else data["project_dir"]
        self.path = os.path.abspath(path)
        self.cfg = cfg
        self.args = args
        self.th = dict(DEFAULT_THRESHOLDS)
        self.th.update(cfg.get("thresholds") or {})
        self.findings = []
        self.pairs_out_of_range = []
        self.metrics = {}
        if self.backend == "kicad":
            if not HAS_PCBNEW:
                sys.stderr.write(
                    "pcb_judge.py needs KiCad Python with pcbnew for .kicad_pcb files.\n"
                    "macOS: /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/"
                    "Versions/Current/bin/python3\n"
                )
                raise SystemExit(1)
            self.cad_version = "KiCad %s" % pcbnew.Version()
            self.board = pcbnew.LoadBoard(self.path)
            self._extract()
        else:
            self._extract_easyeda(data)

    def _extract_easyeda(self, data):
        self.cad_version = data["version"]
        self.board = data["board"]
        self.ds = self.board.GetDesignSettings()
        self.ns = None
        self.copper_layers = data["copper_layers"]
        self.layer_name = data["layer_name"]
        self.layer_index = {l: i for i, l in enumerate(self.copper_layers)}
        self.outline = data["outline"]
        self.outline_closed = data["outline_closed"]
        self.edges = data["edges"]
        self.size_mm = self._board_size()
        self.stack = data.get("stack")
        self.stack_ids = {"F.Cu": F_CU, "B.Cu": B_CU}
        self.stack_ids.update({"In%d.Cu" % k: lid for k, lid in easyeda_loader.INNER.items()})
        self.footprints = data["footprints"]
        self.tracks = data["tracks"]
        self.track_items = len(self.tracks)
        self.unparsed = data["unparsed"]
        self.not_judged = data["not_judged"]
        self.board_texts = data["texts"]
        self.vias = data["vias"]
        self.pads = data["pads"]
        self.zones = data["zones"]
        self.rule_areas = data["rule_areas"]
        self.zone_net_polys = defaultdict(list)
        for z in self.zones:
            if z["is_rule"]:
                continue
            for l, poly in z["filled"].items():
                self.zone_net_polys[(z["net"], l)].append(poly)
        self.nets = sorted({p["net"] for p in self.pads if p["net"]} |
                           {t["net"] for t in self.tracks if t["net"]} |
                           {z["net"] for z in self.zones if z["net"] and not z["is_rule"]})
        self.nc_cache = {}
        # Rules come from the file. A net without one gets no width, never a made-up one.
        unknown = data["default_class"] or {"name": "?", "width": 0.0, "clearance": 0.0}
        self.netclass = {n: data["netclass"].get(n) or unknown for n in self.nets}
        self.file_pairs = [p for p in data["diff_pairs"] if set(p) <= set(self.nets)]
        self.gnd_vias = [v for v in self.vias if self._is_gnd(v["net"])]
        self.gnd_zones = defaultdict(list)
        self.zone_polys = defaultdict(list)
        self.gnd_area = defaultdict(float)
        for z in self.zones:
            if z["is_rule"]:
                continue
            for l, poly in z["filled"].items():
                self.zone_polys[l].append(poly)
            if not self._is_gnd(z["net"]):
                continue
            for l, poly in z["filled"].items():
                self.gnd_zones[l].append(poly)
                self.gnd_area[l] += poly.Area() / 1e12

    # ---------------------------------------------------------------- data
    def _extract(self):
        b = self.board
        self.ds = b.GetDesignSettings()
        self.ns = self.ds.m_NetSettings
        try:
            raw = [l for l in b.GetEnabledLayers().Seq() if pcbnew.IsCopperLayer(l)]
            inner = sorted([l for l in raw if l not in (pcbnew.F_Cu, pcbnew.B_Cu)])
            self.copper_layers = (([pcbnew.F_Cu] if pcbnew.F_Cu in raw else [])
                                  + inner
                                  + ([pcbnew.B_Cu] if pcbnew.B_Cu in raw else []))
        except Exception:
            self.copper_layers = [pcbnew.F_Cu, pcbnew.B_Cu]
        self.layer_name = {l: b.GetLayerName(l) for l in self.copper_layers}
        self.layer_index = {l: i for i, l in enumerate(self.copper_layers)}

        self.outline = pcbnew.SHAPE_POLY_SET()
        self.outline_closed = bool(b.GetBoardPolygonOutlines(self.outline, False))
        self.edges = self._poly_edges(self.outline) if self.outline_closed else []
        self.size_mm = self._board_size()
        self.stack = parse_stackup(self.path)
        self.stack_ids = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
        for k in range(1, 31):
            lid = getattr(pcbnew, "In%d_Cu" % k, None)
            if lid is not None:
                self.stack_ids["In%d.Cu" % k] = lid

        self.footprints = list(b.GetFootprints())
        self.unparsed = {}
        self.not_judged = []
        self.file_pairs = []
        self.board_texts = [d.GetShownText(False) for d in b.GetDrawings()
                            if hasattr(d, "GetShownText") and d.GetLayer() in (F_SILKS, B_SILKS, F_CU, B_CU)]
        self.tracks = []
        self.track_items = 0
        self.vias = []
        for t in b.GetTracks():
            cls = t.GetClass()
            if cls == "PCB_VIA":
                try:
                    top = t.TopLayer()
                    dia = mm(t.GetWidth(top))
                except Exception:
                    dia = mm(t.GetWidth())
                self.vias.append({
                    "net": t.GetNetname(),
                    "x": mm(t.GetPosition().x),
                    "y": mm(t.GetPosition().y),
                    "dia": dia,
                    "drill": mm(t.GetDrillValue()),
                    "top": t.TopLayer(),
                    "bottom": t.BottomLayer(),
                    "sealed": self._via_sealed(t),
                })
            else:
                pts = [(mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))]
                if cls == "PCB_ARC":
                    mid = t.GetMid()
                    pts = arc_points(pts[0][0], pts[0][1], mm(mid.x), mm(mid.y), pts[1][0], pts[1][1])
                self.track_items += 1
                for p, q in zip(pts, pts[1:]):
                    self.tracks.append({
                        "class": cls,
                        "net": t.GetNetname(),
                        "layer": t.GetLayer(),
                        "x1": p[0], "y1": p[1], "x2": q[0], "y2": q[1],
                        "w": mm(t.GetWidth()),
                    })

        self.pads = []
        for fp in self.footprints:
            ref = fp.GetReference()
            side = "F" if fp.GetLayer() == pcbnew.F_Cu else "B"
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                self.pads.append({
                    "ref": ref,
                    "num": p.GetNumber(),
                    "net": p.GetNetname(),
                    "x": mm(p.GetPosition().x),
                    "y": mm(p.GetPosition().y),
                    "w": mm(p.GetSize().x),
                    "h": mm(p.GetSize().y),
                    "drill": mm(p.GetDrillSize().x),
                    "drill_h": mm(p.GetDrillSize().y),
                    "npth": p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH,
                    "custom": p.GetShape() == pcbnew.PAD_SHAPE_CUSTOM,
                    "angle": p.GetOrientation().AsDegrees(),
                    "obj": p,
                    "shape": p.GetShape(),
                    "side": side,
                    "layers": list(p.GetLayerSet().Seq()),
                    "bbox": [mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())],
                })

        self.zones = []
        self.rule_areas = []
        owned = [(z, fp.GetReference()) for fp in self.footprints for z in fp.Zones()]
        for z, owner in [(z, None) for z in b.Zones()] + owned:
            is_rule = bool(z.GetIsRuleArea())
            layers = [l for l in z.GetLayerSet().Seq() if pcbnew.IsCopperLayer(l)]
            rec = {
                "net": z.GetNetname(),
                "name": z.GetZoneName(),
                "layers": layers,
                "is_rule": is_rule,
                "owner": owner,
                "outline": self._poly_edges(z.Outline()),
                "filled": {},
                "areas": {},
                "forbid": {},
            }
            if is_rule:
                for key, getter in (("tracks", "GetDoNotAllowTracks"),
                                    ("vias", "GetDoNotAllowVias"),
                                    ("pads", "GetDoNotAllowPads"),
                                    ("footprints", "GetDoNotAllowFootprints")):
                    try:
                        rec["forbid"][key] = bool(getattr(z, getter)())
                    except Exception:
                        rec["forbid"][key] = False
            if not is_rule:
                for l in layers:
                    poly = self._filled_poly(z, l)
                    if poly is not None:
                        rec["filled"][l] = poly
                        rec["areas"][l] = poly.Area() / 1e12
            self.zones.append(rec)
            if is_rule:
                self.rule_areas.append(rec)

        self.zone_net_polys = defaultdict(list)
        for z in self.zones:
            if z["is_rule"]:
                continue
            for l, poly in z["filled"].items():
                self.zone_net_polys[(z["net"], l)].append(poly)

        self.nets = sorted({p["net"] for p in self.pads if p["net"]} |
                           {t["net"] for t in self.tracks if t["net"]} |
                           {z["net"] for z in self.zones if z["net"] and not z["is_rule"]})
        self.nc_cache = {}
        self.netclass = {n: self._netclass(n) for n in self.nets}

        self.gnd_vias = [v for v in self.vias if self._is_gnd(v["net"])]
        self.gnd_zones = defaultdict(list)
        self.zone_polys = defaultdict(list)
        self.gnd_area = defaultdict(float)
        for z in self.zones:
            if z["is_rule"]:
                continue
            for l, poly in z["filled"].items():
                self.zone_polys[l].append(poly)
            if not self._is_gnd(z["net"]):
                continue
            for l, poly in z["filled"].items():
                self.gnd_zones[l].append(poly)
                self.gnd_area[l] += poly.Area() / 1e12

    def _via_sealed(self, via):
        """True when the via, or the whole board, asks for filling or capping."""
        for getter, yes, inherit, board in (("GetFillingMode", "FILLING_MODE_FILLED", "FILLING_MODE_FROM_BOARD", "m_FillVias"),
                                            ("GetCappingMode", "CAPPING_MODE_CAPPED", "CAPPING_MODE_FROM_BOARD", "m_CapVias")):
            mode = getattr(via, getter, lambda: None)()
            if mode is None:
                continue
            if mode == getattr(pcbnew, yes, object()):
                return True
            if mode == getattr(pcbnew, inherit, object()) and getattr(self.ds, board, False):
                return True
        return False

    def _poly_edges(self, poly):
        edges = []
        try:
            n_out = poly.OutlineCount()
        except Exception:
            return edges
        for i in range(n_out):
            chains = [poly.Outline(i)]
            try:
                for h in range(poly.HoleCount(i)):
                    chains.append(poly.Hole(i, h))
            except Exception:
                pass
            for ch in chains:
                pts = [(mm(ch.CPoint(k).x), mm(ch.CPoint(k).y)) for k in range(ch.PointCount())]
                for a, b in zip(pts, pts[1:] + pts[:1]):
                    edges.append((a[0], a[1], b[0], b[1]))
        return edges

    def _filled_poly(self, zone, layer):
        try:
            poly = zone.GetFilledPolysList(layer)
            if poly is not None and poly.OutlineCount() > 0:
                return poly
        except Exception:
            pass
        return None

    def _board_size(self):
        if self.outline_closed and self.outline.OutlineCount():
            bb = self.outline.BBox()
            return [round(mm(bb.GetWidth()), 3), round(mm(bb.GetHeight()), 3)]
        bb = self.board.GetBoardEdgesBoundingBox()
        return [round(mm(bb.GetWidth()), 3), round(mm(bb.GetHeight()), 3)]

    def _netclass(self, net):
        if net in self.nc_cache:
            return self.nc_cache[net]
        rec = {"name": "?", "width": 0.0, "clearance": 0.0, "via_d": 0.0, "via_drill": 0.0}
        try:
            nc = self.ns.GetEffectiveNetClass(net)
            rec = {
                "name": nc.GetName(),
                "width": mm(nc.GetTrackWidth()),
                "clearance": mm(nc.GetClearance()),
                "via_d": mm(nc.GetViaDiameter()),
                "via_drill": mm(nc.GetViaDrill()),
            }
        except Exception:
            pass
        self.nc_cache[net] = rec
        return rec

    def _stack_layer_id(self, name):
        return self.stack_ids.get(name)

    def _ordered_stack(self):
        return (self.stack or {}).get("ordered") or []

    def _dielectric_beside(self, layer_id, step):
        """(height_mm, Er) from this copper layer to the next copper layer up (-1) or down (+1)."""
        ordered = self._ordered_stack()
        at = next((i for i, o in enumerate(ordered)
                   if o["kind"] == "copper" and self._stack_layer_id(o["name"]) == layer_id), None)
        if at is None:
            return None
        sheets, i = [], at + step
        while 0 <= i < len(ordered) and ordered[i]["kind"] == "dielectric":
            sheets.append((ordered[i]["thickness_mm"], ordered[i].get("er")))
            i += step
        if not sheets or not 0 <= i < len(ordered):
            return None
        height, er = _series_dielectric(sheets)
        return (height, er) if height > 0 and er else None

    def spacing_limit(self, layer_id):
        """Edge gap that keeps crosstalk near -20 dB: three heights above the plane, but never more
        than the 30 mil TI asks for; the 30 mil alone when the height is unknown."""
        sides = [d for d in (self._dielectric_beside(layer_id, -1), self._dielectric_beside(layer_id, 1)) if d]
        if not sides:
            return self.th["spacing_mm"]
        return min(self.th["spacing_mm"], self.th["spacing_heights"] * min(h for h, _ in sides))

    def _copper_mm(self, layer_id):
        return next((o["thickness_mm"] for o in self._ordered_stack()
                     if o["kind"] == "copper" and self._stack_layer_id(o["name"]) == layer_id), 0.035)

    def microstrip_geometry(self, layer_id):
        """(h_mm, Er, t_mm) for a trace on an outer layer over its neighbour, or None."""
        if layer_id not in (self.copper_layers[0], self.copper_layers[-1]):
            return None
        side = self._dielectric_beside(layer_id, 1 if layer_id == self.copper_layers[0] else -1)
        return side + (self._copper_mm(layer_id),) if side else None

    def stripline_geometry(self, layer_id):
        """(h_above, h_below, t_mm, Er_above, Er_below) for a trace on an inner layer, or None."""
        above, below = self._dielectric_beside(layer_id, -1), self._dielectric_beside(layer_id, 1)
        if layer_id in (self.copper_layers[0], self.copper_layers[-1]) or not above or not below:
            return None
        return above[0], below[0], self._copper_mm(layer_id), above[1], below[1]

    def layer_depths(self):
        """Copper layer depth from the top face, in mm (stackup order or uniform)."""
        ordered = self._ordered_stack()
        depths = {}
        if ordered:
            z = 0.0
            for o in ordered:
                if o["kind"] == "copper":
                    lid = self._stack_layer_id(o["name"])
                    if lid is not None:
                        depths[lid] = z + o["thickness_mm"] / 2.0
                    z += o["thickness_mm"]
                else:
                    z += o["thickness_mm"]
            if depths:
                return depths
        n = len(self.copper_layers)
        th = mm(self.ds.GetBoardThickness())
        return {l: (i * th / max(1, n - 1)) for i, l in enumerate(self.copper_layers)}

    def impedance_of(self, layer_id, width_mm):
        """(Z0, kind, geometry), or three Nones when the stackup or the formula's range gives no answer."""
        geo = self.microstrip_geometry(layer_id)
        if geo:
            z0 = _microstrip(width_mm, geo[0], geo[2], geo[1])
            return (z0, "microstrip", geo) if z0 else (None, None, None)
        geo = self.stripline_geometry(layer_id)
        if geo:
            z0 = _stripline(width_mm, *geo)
            return (z0, "stripline", geo) if z0 else (None, None, None)
        return None, None, None

    def _rf_impedance(self, segs, layer):
        """(Z0, kind, geometry, GND gap or None) of tracks of one width on one layer."""
        width = segs[0]["w"]
        z0, kind, geo = self.impedance_of(layer, width)
        own = self.microstrip_geometry(layer) if layer in (self.copper_layers[0], self.copper_layers[-1]) else None
        gap = self.coplanar_gap(segs, layer, min(2.0, 2 * own[0])) if own else None
        side = _coplanar(width, gap, own[0], own[1]) if gap else None
        if side and (z0 is None or side < z0):
            return side, "coplanar", own, gap
        return z0, kind, geo, None

    def coplanar_gap(self, segs, layer, limit_mm):
        """Median gap to GND copper on both sides of a run, or None when most
        of the run has no GND beside it within limit_mm."""
        gaps, total, step = [], 0, 0.05
        for t in segs:
            length = seg_len(t)
            if t["layer"] != layer or length < 0.3:
                continue
            ux, uy = (t["x2"] - t["x1"]) / length, (t["y2"] - t["y1"]) / length
            n = max(1, min(40, int(length)))
            for i in range(n):
                f = (i + 0.5) * length / n
                x, y = t["x1"] + ux * f, t["y1"] + uy * f
                total += 1
                sides = []
                for sign in (1, -1):
                    for k in range(1, int(limit_mm / step) + 1):
                        off = sign * (t["w"] / 2.0 + k * step)
                        if not self._gnd_under(x - uy * off, y + ux * off, layer):
                            continue
                        lo, hi = (k - 1) * step, k * step
                        for _ in range(4):
                            mid = (lo + hi) / 2.0
                            off = sign * (t["w"] / 2.0 + mid)
                            if self._gnd_under(x - uy * off, y + ux * off, layer):
                                hi = mid
                            else:
                                lo = mid
                        sides.append(hi)
                        break
                if len(sides) == 2:
                    gaps.append(sum(sides) / 2.0)
        if not total or len(gaps) < 0.5 * total:
            return None
        return sorted(gaps)[len(gaps) // 2]

    @staticmethod
    def _is_gnd(net):
        return bool(GND_RX.search(bare_net(net)))

    def _gnd_returns(self):
        """Every plated ground barrel: GND vias plus through-hole GND pads."""
        if not hasattr(self, "_gnd_ret"):
            self._gnd_ret = [(v["x"], v["y"]) for v in self.gnd_vias] + [
                (p["x"], p["y"]) for p in self.pads
                if p["drill"] > 0 and self._is_gnd(p["net"])]
        return self._gnd_ret

    def _gnd_near(self, x, y, radius):
        return sum(1 for gx, gy in self._gnd_returns() if math.hypot(gx - x, gy - y) <= radius)

    # ------------------------------------------------------------- findings
    def add(self, rule, domain, severity, confidence, title, evidence,
            net=None, layer=None, at=None, refs=None, rec=None):
        at = at or [None, None]
        take = {
            "rule": rule,
            "domain": domain,
            "severity": severity,
            "confidence": confidence,
            "title": title,
            "evidence": evidence,
            "net": net,
            "layer": layer,
            "at": [None if at[0] is None else round(float(at[0]), 2),
                   None if at[1] is None else round(float(at[1]), 2)],
            "refs": sorted(set(refs or [])),
            "recommendation": rec,
            "basis": basis_of(rule),
        }
        take["id"] = "F-" + hashlib.sha1(
            ("%s|%s|%s|%s|%s" % (rule, net, title, at[0], at[1])).encode("utf-8")
        ).hexdigest()[:10]
        self.findings.append(take)
        return take

    def netclass_names(self, names):
        names = {str(n).lower() for n in names}
        return {n for n, c in self.netclass.items() if str(c["name"]).lower() in names}

    def match_nets(self, patterns, classes=()):
        rx = [re.compile(p) for p in patterns]
        out = {n for n in self.netclass_names(set(classes)) if not is_no_connect(n)}
        for n in self.nets:
            if not is_no_connect(n) and net_hit(rx, n):
                out.add(n)
        return out

    @property
    def unfilled_zones(self):
        """Copper zones whose saved file has no fill on any layer."""
        return [z for z in self.zones if not z["is_rule"] and not z["filled"]]

    def _planes_unknown(self):
        """True when a GND zone exists but none is filled: plane checks would lie."""
        gnd = [z for z in self.zones if not z["is_rule"] and self._is_gnd(z["net"])]
        return bool(gnd) and not any(z["filled"] for z in gnd)

    # -------------------------------------------------------------- checks
    def run_checks(self):
        """Every geometry/topology check, in report order. DRC runs separately."""
        self.check_structure()
        self.check_power()
        self.check_voltage_clearance()
        self.check_rule_areas()
        self.check_rf()
        self.check_rf_surroundings()
        self.check_signal()
        self.check_stub()
        self.check_return_path()
        self.check_audio()
        self.check_manufacturing()
        self.check_assembly()
        self.check_crystal_esd()
        self.check_placement()
        self.check_design_db()
        self.check_thermal()

    def check_structure(self):
        th = self.th
        if not self.outline_closed:
            self.add("S01", "structure", "critical", "measured",
                     "Board outline is not closed",
                     "GetBoardPolygonOutlines() returned false; fab and copper-edge checks are unreliable.",
                     rec="Close the Edge.Cuts contour before any fab export.")
        if self.args.expect_size:
            try:
                want = [float(x) for x in re.split("[xX*]", self.args.expect_size)]
                got = self.size_mm
                if abs(want[0] - got[0]) > 0.5 or abs(want[1] - got[1]) > 0.5:
                    self.add("S02", "structure", "low", "measured",
                             "Board size differs from expectation",
                             "expected %.2f x %.2f mm, measured %.2f x %.2f mm" % (want[0], want[1], got[0], got[1]),
                             rec="Confirm the mechanical envelope; a deliberate resize is fine, an accidental one is not.")
            except Exception:
                pass
        if self.args.expect_layers and len(self.copper_layers) != self.args.expect_layers:
            self.add("S03", "structure", "medium", "measured",
                     "Copper layer count differs from expectation",
                     "expected %d, board has %d" % (self.args.expect_layers, len(self.copper_layers)),
                     rec="Confirm stackup and fab quote; layer count changes reroute the whole board.")

        stack = self.stack
        self.metrics["stackup"] = stack
        if stack is None:
            self.add("S04", "structure", "info", "measured",
                     "No explicit stackup in the board file",
                     "The board carries no (stackup ...) block, so copper weight and dielectric heights are unknown.",
                     rec="Define the stackup (Board Setup > Physical Stackup) so impedance and ampacity can be judged.")
        else:
            board_th = mm(self.ds.GetBoardThickness())
            if abs(stack["total_mm"] - board_th) > 0.12:
                self.add("S05", "structure", "low", "measured",
                         "Stackup thickness does not add up to board thickness",
                         "stackup sums to %.3f mm, board thickness is %.3f mm" % (stack["total_mm"], board_th),
                         rec="Fix the Physical Stackup so the fab builds the intended thickness.")

        if self.unfilled_zones:
            nets = sorted({z["net"] or "(no net)" for z in self.unfilled_zones})
            every = len(self.unfilled_zones) == len([z for z in self.zones if not z["is_rule"]])
            self.add("S11", "structure", "high" if every or self._planes_unknown() else "info", "measured",
                     "Copper zones are saved without a fill",
                     "%d zone(s) have no filled copper in the file: %s" % (
                         len(self.unfilled_zones), ", ".join(nets[:6])),
                     net=nets[0],
                     rec="Fill all zones (B in KiCad, rebuild the pours in EasyEDA) and save before exporting or "
                         "judging: plane checks read the saved fill, and a CLI export plots it.")

        table = {}
        for n, c in self.netclass.items():
            key = (c["name"], c["width"], c["clearance"])
            table[key] = table.get(key, 0) + 1
        self.metrics["netclass_table"] = [
            {"class": k[0], "width_mm": k[1], "clearance_mm": k[2], "nets": v}
            for k, v in sorted(table.items(), key=lambda kv: str(kv[0]))
        ]

        narrow = defaultdict(list)
        for t in self.tracks:
            c = self.netclass.get(t["net"]) or {}
            w = c.get("min_width", c.get("width", 0))
            if w and t["w"] < w - 0.005:
                narrow[t["net"]].append(t)
        if narrow:
            parts = []
            for net, items in sorted(narrow.items()):
                wmin = min(i["w"] for i in items)
                c = self.netclass[net]
                parts.append("%s %.2f/%.2f mm" % (net, wmin, c.get("min_width", c["width"])))
            self.add("S06", "structure", "info", "measured",
                     "Tracks narrower than their netclass",
                     "%d net(s) neck below class width: %s" % (len(narrow), ", ".join(parts[:8])),
                     rec="Necking at pads is normal; a long narrow run on a power net is not.")

        thin_annular = [v for v in self.vias if (v["dia"] - v["drill"]) / 2.0 < th["min_annular_mm"] - 1e-6]
        small_drill = [v for v in self.vias if 0 < v["drill"] < th["min_drill_mm"] - 1e-6]
        if thin_annular:
            v = thin_annular[0]
            self.add("S07", "manufacturing", "medium", "measured",
                     "Via annular ring below common fab minimum",
                     "%d via(s) under %.3f mm annular ring; smallest %.3f mm (%s)" % (
                         len(thin_annular), th["min_annular_mm"], (v["dia"] - v["drill"]) / 2.0, v["net"]),
                     net=v["net"], at=[v["x"], v["y"]],
                     rec="Check the fab minimum annular ring; enlarge the via or its drill.")
        if small_drill:
            v = small_drill[0]
            v = min(small_drill, key=lambda q: q["drill"])
            hard = v["drill"] < th["min_drill_hard_mm"] - 1e-6
            self.add("S08", "manufacturing", "high" if hard else "low", "measured",
                     "Drill below the mechanical minimum" if hard else "Small drill at extra cost",
                     "%d hole(s) under %.2f mm; smallest %.3f mm (%s)" % (
                         len(small_drill), th["min_drill_mm"], v["drill"], v["net"]),
                     net=v["net"], at=[v["x"], v["y"]],
                     rec="Below %.2f mm the hole needs a laser or a special order; below %.2f mm fabs charge extra." % (
                         th["min_drill_hard_mm"], th["min_drill_mm"]))

        board_mm = mm(self.ds.GetBoardThickness())
        through = [v for v in self.vias if v["drill"] > 0
                   and v["top"] == self.copper_layers[0] and v["bottom"] == self.copper_layers[-1]]
        deep = [v for v in through if board_mm / v["drill"] > th["aspect_ratio"] + 0.05]
        if deep:
            v = min(deep, key=lambda q: q["drill"])
            ratio = board_mm / v["drill"]
            self.add("S12", "manufacturing", "medium" if ratio > th["aspect_ratio_max"] + 0.05 else "info", "measured",
                     "Via too deep for its drill" if ratio > th["aspect_ratio_max"] + 0.05 else "Via deeper than the normal process",
                     "%d via(s) above %.0f:1; %.2f mm drill through %.2f mm board is %.1f:1" % (
                         len(deep), th["aspect_ratio"], v["drill"], board_mm, ratio),
                     net=v["net"], at=[v["x"], v["y"]],
                     rec="Use a larger drill or a thinner board: 8:1 is a normal process, 10:1 the hard limit of many fabs.")
        thin = [(min(p["w"] - p["drill"], p["h"] - p.get("drill_h", p["drill"])) / 2.0, p) for p in self.pads
                if p["drill"] > 0 and not p.get("npth") and not p.get("custom") and p["net"]]
        thin = [t for t in thin if t[0] < th["pad_ring_mm"] - 1e-6]
        if thin:
            ring, p = min(thin, key=lambda t: t[0])
            floor = 0.18 if len(self.copper_layers) <= 2 else 0.15
            self.add("S13", "manufacturing", "medium" if ring < floor - 1e-6 else "info", "measured",
                     "Through-hole pad with a thin copper ring",
                     "%d pad(s) under %.2f mm; smallest %.3f mm on %s pad %s; the fab minimum for %d layers is %.2f mm" % (
                         len(thin), th["pad_ring_mm"], ring, p["ref"], p["num"], len(self.copper_layers), floor),
                     net=p["net"], refs=sorted({q["ref"] for _, q in thin})[:8], at=[p["x"], p["y"]],
                     rec="Make the pad 0.4 to 0.5 mm wider than its hole.")
        heavy = max([c["thickness_mm"] for c in (stack or {}).get("copper", [])] or [0]) >= 0.06
        floor = th["heavy_copper_track_mm"] if heavy else th["fine_track_mm"]
        multilayer = len(self.copper_layers) > 2
        hard = (0.15 if multilayer else 0.16) if heavy else (0.09 if multilayer else 0.10)
        fine = [t for t in self.tracks if 0 < t["w"] < floor - 0.002]
        if fine:
            t = min(fine, key=lambda q: q["w"])
            below = t["w"] < hard - 0.002
            self.add("S14", "manufacturing", "high" if below else "info", "measured",
                     "Tracks thinner than the fab can etch" if below else "Tracks finer than the normal process",
                     "%d segment(s) under %.3f mm on %s oz copper; thinnest %.3f mm on %s; the fab minimum is %.2f mm" % (
                         len(fine), floor, "2" if heavy else "1", t["w"], t["net"], hard),
                     net=t["net"], layer=self.layer_name.get(t["layer"]), at=[t["x1"], t["y1"]],
                     rec="Heavier copper needs wider tracks and gaps; check your fab's table for this copper weight.")

        if self.outline_closed and self.edges:
            worst = {}
            for t in self.tracks:
                d = min(seg_seg_dist((t["x1"], t["y1"], t["x2"], t["y2"]), e) for e in self.edges) - t["w"] / 2.0
                if d < th["edge_clearance_mm"]:
                    cur = worst.get(t["net"])
                    if cur is None or d < cur[0]:
                        worst[t["net"]] = (d, t["x1"], t["y1"], t["layer"])
            for v in self.vias:
                d = min(point_seg_dist(v["x"], v["y"], e[0], e[1], e[2], e[3]) for e in self.edges) - v["dia"] / 2.0
                if d < th["edge_clearance_mm"]:
                    cur = worst.get(v["net"])
                    if cur is None or d < cur[0]:
                        worst[v["net"]] = (d, v["x"], v["y"], v["top"])
            for net, (d, x, y, layer) in sorted(worst.items(), key=lambda kv: kv[1][0]):
                self.add("S09", "manufacturing", "high" if d < th["edge_clearance_min_mm"] - 0.005 else "medium", "measured",
                         "Copper closer to the board edge than %.2f mm" % th["edge_clearance_mm"],
                         "%s: %.3f mm at (%.2f, %.2f) on %s" % (net, d, x, y, self.layer_name.get(layer, "?")),
                         net=net, layer=self.layer_name.get(layer), at=[x, y],
                         rec="Keep copper 0.25 mm inside a routed edge, 0.40 mm inside a V-cut edge.")

            tight = []
            for p in self.pads:
                if not p["net"] or p.get("npth"):
                    continue
                c = self._pad_corners(p)
                d = min(seg_seg_dist(a + b, e) for a, b in zip(c, c[1:] + c[:1]) for e in self.edges)
                if d < th["edge_clearance_mm"] - 0.005:  # parts parked off the board are listed separately
                    p["over_edge"] = any(not self._inside(*q) and min(point_seg_dist(*q, *e) for e in self.edges) > 0.01 for q in c)
                    tight.append((d, p))
            if tight:
                tight.sort(key=lambda t: t[0])
                only_j = all(re.match(r"(J|P|X|CN|USB|ANT)\d*", p["ref"].upper()) for _, p in tight)
                self.add("S09", "manufacturing", "info" if only_j else "medium", "measured",
                         "Pads closer to the board edge than %.2f mm" % th["edge_clearance_mm"],
                         "%d pad(s): %s" % (len(tight), ", ".join(
                             "%s-%s crosses the edge" % (p["ref"], p["num"]) if p["over_edge"] else
                             "%s-%s %.2f mm" % (p["ref"], p["num"], d) for d, p in tight[:8])),
                         net=tight[0][1]["net"], refs=sorted({p["ref"] for _, p in tight})[:8],
                         at=[tight[0][1]["x"], tight[0][1]["y"]],
                         rec="Fine for edge connectors and castellations the fab knows about; otherwise the router cuts "
                             "or exposes the pad.")

            near = {}
            for z in self.zones:
                if z["is_rule"]:
                    continue
                for l, poly in z["filled"].items():
                    pts = {(round(e[0], 1), round(e[1], 1)): (e[0], e[1]) for e in self._poly_edges(poly)}
                    for x, y in pts.values():
                        if min(abs(x - self.bounds[0]), abs(x - self.bounds[2]),
                               abs(y - self.bounds[1]), abs(y - self.bounds[3])) > 1.0 and self.rectangular:
                            continue
                        d = min(point_seg_dist(x, y, *e) for e in self.edges) - getattr(poly, "grow_mm", 0.0)
                        if d < th["edge_clearance_mm"] - 0.005 and (z["net"] not in near or d < near[z["net"]][0]):
                            near[z["net"]] = (d, x, y, l)
            if near:
                net, (d, x, y, layer) = min(near.items(), key=lambda kv: kv[1][0])
                self.add("S09", "manufacturing", "medium", "measured",
                         "Copper pour closer to the board edge than %.2f mm" % th["edge_clearance_mm"],
                         "%d pour net(s); closest %s, %.3f mm at (%.2f, %.2f) on %s" % (
                             len(near), net or "(no net)", d, x, y, self.layer_name.get(layer, "?")),
                         net=net, layer=self.layer_name.get(layer), at=[x, y],
                         rec="Pull planes 0.5 to 1.0 mm back from Edge.Cuts; routing and depanelling cut into copper near the edge.")

            parked = []
            for fp in self.footprints:
                ref = fp.GetReference()
                if ref.upper().startswith("J"):
                    continue  # connectors legitimately overhang the edge
                pos = fp.GetPosition()
                x, y = mm(pos.x), mm(pos.y)
                if not self._inside(x, y):
                    parked.append((ref, x, y))
            if parked:
                refs = [p[0] for p in parked]
                self.add("S10", "structure", "low", "measured",
                         "Footprint(s) placed outside the board outline",
                         "%d footprint(s) outside Edge.Cuts: %s (parked parts are legal, but they are easy to lose)" % (
                             len(parked), ", ".join(refs[:10])),
                         refs=refs[:10], at=[parked[0][1], parked[0][2]],
                         rec="Confirm these are deliberately parked; anything meant to be on the board is missing from it.")

    @property
    def bounds(self):
        xs = [v for e in self.edges for v in (e[0], e[2])]
        ys = [v for e in self.edges for v in (e[1], e[3])]
        return min(xs), min(ys), max(xs), max(ys)

    @property
    def rectangular(self):
        """Every outline edge lies on the bounding box (no cut-outs or notches)."""
        x0, y0, x1, y1 = self.bounds
        return all((abs(e[0] - e[2]) < 0.01 and min(abs(e[0] - x0), abs(e[0] - x1)) < 0.01)
                   or (abs(e[1] - e[3]) < 0.01 and min(abs(e[1] - y0), abs(e[1] - y1)) < 0.01)
                   for e in self.edges)

    def _inside(self, x, y):
        if not self.outline_closed:
            return True
        return bool(self.outline.Contains(_vec2(x, y)))

    # --------------------------------------------------------------- power
    def _isolation_gap(self, layer_id):
        sides = [d for d in (self._dielectric_beside(layer_id, -1), self._dielectric_beside(layer_id, 1)) if d]
        return self.th["spacing_heights"] * min(h for h, _ in sides) if sides else 2.0

    def _via_ohm(self, x, y, freq_mhz):
        """(nH, ohm) of a 0.3 mm ground via down to the nearest plane, or None (Goldfarb and Pucel 1991)."""
        geo = self.microstrip_geometry(self.copper_layers[0])
        h = geo[0] if geo else mm(self.ds.GetBoardThickness())
        nh = _via_nh(0.3, h)
        return nh, 2 * math.pi * freq_mhz * 1e6 * nh * 1e-9

    def check_rf_surroundings(self):
        """RF surroundings: connector launch, nearby parts, TX/RX isolation,
        and the components attached to the RF path.

        Geometry and topology only. It cannot prove a matching network, a
        filter response or an antenna tune; it flags the cases that are worth
        a bench check.
        """
        rf_all = self._rf_nets()
        if not rf_all:
            return
        cfg = self.cfg.get("rf") or {}
        path_rx = [re.compile(p) for p in cfg.get("path_patterns", list(RF_PATTERNS))]
        ctrl_rx = [re.compile(p) for p in cfg.get("control_patterns", [])]
        path = {n for n in rf_all
                if net_hit(path_rx, n) and not net_hit(ctrl_rx, n)}
        if not path:
            return
        launch_r = float(cfg.get("launch_radius_mm", 2.0))
        comp_r = float(cfg.get("connector_component_mm", 10.0))
        iso_len = float(cfg.get("isolation_len_mm", 2.0))
        shunt_r = float(cfg.get("shunt_gnd_via_mm", 1.5))

        by_ref = defaultdict(list)
        for p in self.pads:
            by_ref[p["ref"]].append(p)
        conn = {ref: pads for ref, pads in by_ref.items()
                if ref.upper().startswith("J") and any(p["net"] in path for p in pads)}

        # R09 / R10: connector launch and nearby filter/ESD part
        for ref in sorted(conn):
            pads = [p for p in conn[ref] if p["net"] in path]
            if not pads:
                continue
            pad = pads[0]
            grounds = [p for p in conn[ref] if self._is_gnd(p["net"])]
            loose = [p for p in grounds if not self._gnd_near(p["x"], p["y"], launch_r + max(p["w"], p["h"]) / 2.0)]
            if loose or not grounds:
                self.add("R09", "rf", "low", "measured",
                         "RF connector ground is not tied to the plane at the launch",
                         "%s: %d of %d ground pad(s) have no GND via within %.1f mm of the pad" % (
                             ref, len(loose), len(grounds), launch_r) if grounds else
                         "%s: no pad of the connector is on a ground net" % ref,
                         net=pad["net"], at=[pad["x"], pad["y"]], refs=[ref],
                         rec="Tie every ground pad of the connector to the plane with its own via beside the pad.")
            nearby = []
            for oref, opads in by_ref.items():
                if oref == ref:
                    continue
                if not any(p["net"] == pad["net"] for p in opads):
                    continue
                d = min(math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for p in opads for q in pads)
                if d > comp_r:
                    continue
                nets = {p["net"] for p in opads if p["net"]}
                shunt = any(self._is_gnd(n) for n in nets) and len(nets) > 1
                series = len([n for n in nets if not self._is_gnd(n)]) >= 2
                if shunt or series:
                    nearby.append((oref, round(d, 1), "shunt" if shunt else "series"))
            if not nearby:
                self.add("R10", "rf", "info", "inferred",
                         "No filter/ESD part next to the RF connector",
                         "%s: no shunt or series part within %.1f mm of the %s pad" % (
                             ref, comp_r, pad["net"]),
                         net=pad["net"], at=[pad["x"], pad["y"]],
                         rec="Confirm the ESD/filter is before the connector (or intentionally absent); geometry alone does not prove the order.")

        # R11: TX and RX RF paths too close on the same layer
        tx_rx = [re.compile(p) for p in cfg.get("tx_patterns", [r"^PA_", r"PA_OUT", r"_TX$", r"^TX_", r"RF_DRV"])]
        rx_rx = [re.compile(p) for p in cfg.get("rx_patterns", [r"_RX$", r"^RX_", r"LNA", r"GPS_RF"])]
        tx = [n for n in path if net_hit(tx_rx, n)]
        rx = [n for n in path if net_hit(rx_rx, n)]
        worst = None
        for a in tx:
            segs_a = [t for t in self.tracks if t["net"] == a]
            segs_b = [t for t in self.tracks if t["net"] in rx and t["net"] != a]
            for (b, layer), r in coupled_runs(segs_a, segs_b, lambda s, o: self._isolation_gap(s["layer"])).items():
                if r["len"] >= iso_len and (worst is None or r["gap"] < worst[0]):
                    worst = (r["gap"], r["len"], a, b, layer, r["at"][0], r["at"][1])
        if worst:
            gap, ov, a, b, layer, x, y = worst
            self.add("R11", "rf", "medium", "measured",
                     "TX and RX RF paths run too close",
                     "%s and %s: %.2f mm edge gap over %.1f mm on %s; three heights above the plane are %.2f mm" % (
                         a, b, gap, ov, self.layer_name.get(layer, "?"), self._isolation_gap(layer)),
                     net=a, layer=self.layer_name.get(layer), at=[x, y],
                     rec="Separate TX and RX or cross at 90 degrees. Compare the coupling with the isolation your receiver needs.")

        # R12: series resistors and shunt parts without a local ground via
        self._fp_values = {fp.GetReference(): fp.GetValue() for fp in self.footprints}
        series = []
        no_gnd = []
        for net in sorted(path):
            for ref, pads in by_ref.items():
                nets = {p["net"] for p in pads if p["net"]}
                if net not in nets or len(pads) != 2:
                    continue
                others = [n for n in nets if n != net and not self._is_gnd(n)]
                if any(self._is_gnd(n) for n in nets):
                    gpad = next(p for p in pads if self._is_gnd(p["net"]))
                    near = self._gnd_near(gpad["x"], gpad["y"], shunt_r)
                    if near == 0:
                        no_gnd.append((net, ref, gpad["x"], gpad["y"]))
                elif others and ref.upper().startswith("R"):
                    val = (self._fp_values.get(ref) or "").strip()
                    if not re.match(r"^\s*0(\.0+)?\s*(R|Ω|ohm)\s*$", val, re.I):
                        series.append((net, ref, others[0]))
        if series:
            seen = set()
            uniq = []
            for net, ref, other in series:
                if ref in seen:
                    continue
                seen.add(ref)
                uniq.append((net, ref, other))
            self.add("R12", "rf", "medium", "inferred",
                     "Series resistor on an RF path",
                     "%d part(s): %s" % (
                         len(uniq), ", ".join("%s on %s (to %s)" % (r, n, o) for n, r, o in uniq[:8])),
                     refs=[r for _, r, _ in uniq[:8]],
                     rec="A series resistor adds loss and mismatch; confirm it is a 0 ohm jumper or a deliberate attenuator with the datasheet.")
        if no_gnd:
            self.add("R12", "rf", "low", "measured",
                     "Shunt RF part without a nearby ground via",
                     "%d part(s): %s; one 0.3 mm via here is about %.2f nH, %.1f ohm at %.0f MHz, before the track to it" % (
                         (len(no_gnd), ", ".join("%s on %s" % (r, n) for n, r, _, _ in no_gnd[:8]))
                         + self._via_ohm(no_gnd[0][2], no_gnd[0][3], self._rf_mhz()) + (self._rf_mhz(),)),
                     refs=[r for _, r, _, _ in no_gnd[:8]],
                     rec="A shunt element needs a short return to the plane; add a ground via at its ground pad.")
        self.metrics["rf_surroundings"] = {
            "connectors": sorted(conn),
            "series_resistors": [{"net": n, "ref": r, "other_net": o}
                                 for n, r, o in (uniq if series else [])],
            "shunt_without_gnd_via": [{"net": n, "ref": r} for n, r, _, _ in no_gnd],
        }

    def check_power(self):
        th = self.th
        cfg = self.cfg.get("power") or {}
        power_nets = self.match_nets(cfg.get("patterns", POWER_PATTERNS), cfg.get("netclasses", ["Power", "PA_Power"]))
        excl = [re.compile(p) for p in (cfg.get("exclude_patterns") or POWER_EXCLUDE)]
        # Battery negative carries current but needs no decoupling capacitor.
        returns = [re.compile(p) for p in (cfg.get("return_patterns") or [])]
        power_nets = {n for n in power_nets if not net_hit(excl, n) and not self._is_gnd(n)}
        currents = {}  # --current first: it must win over the rules file
        for spec in self.args.current or []:
            if "=" in spec:
                k, v = spec.rsplit("=", 1)
                exact = [n for n in self.nets if n == k] or [n for n in self.nets if k in net_aliases(n)]
                for n in exact:
                    currents["^%s$" % re.escape(n)] = float(v)
                    power_nets.add(n)  # naming a net here declares it a rail
                if not exact:
                    try:
                        re.compile(k)
                    except re.error:
                        k = re.escape(k)
                    currents[k] = float(v)
        for k, v in (cfg.get("current_a") or {}).items():
            currents.setdefault(k, v)

        stack = self.metrics.get("stackup") or {}
        copper_um = max([c["thickness_mm"] for c in stack.get("copper", [])] or [0]) * 1000.0
        if copper_um <= 0:
            copper_um = 35.0

        table = []
        for net in sorted(power_nets):
            segs = [t for t in self.tracks if t["net"] == net]
            if not segs and not any(v["net"] == net for v in self.vias):
                continue
            length = sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in segs)
            wmin = min([t["w"] for t in segs] or [0])
            layers = sorted({self.layer_name.get(t["layer"], "?") for t in segs})
            internal = any(self.layer_index.get(t["layer"], 0) not in (0, len(self.copper_layers) - 1) for t in segs)
            amps = ampacity_a(wmin, copper_um, th["delta_t_c"]) if wmin else 0.0
            via_count = sum(1 for v in self.vias if v["net"] == net)
            zone_layers = sorted({self.layer_name.get(l, "?") for z in self.zones
                                  if not z["is_rule"] and z["net"] == net for l in z["layers"]})
            want = None
            for pat, a in currents.items():
                rx = pat if pat.startswith("^") else ".*".join(re.escape(x) for x in pat.split("*"))
                if any(re.fullmatch(rx, n) for n in net_aliases(net) | {bare_net(net).lstrip("+")}):
                    want = a
                    break
            table.append({
                "net": net, "length_mm": round(length, 1), "min_width_mm": round(wmin, 2),
                "layers": layers, "vias": via_count, "zone_layers": zone_layers,
                "ampacity_a_10c": round(amps, 2), "expected_a": want,
            })
            neck_len = 0.0
            if want:
                for t in segs:
                    if ampacity_a(t["w"], copper_um, th["delta_t_c"]) < want:
                        neck_len += math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
            table[-1]["neck_mm"] = round(neck_len, 1)
            if want and neck_len > 10.0:
                self.add("P01", "power", "high" if (amps and amps < want * 0.5) else "medium", "inferred",
                         "Power path necks below its expected current",
                         "%s: %.0f mm of trace carries under %.2f A (10 C rise); narrowest %.2f mm; expected %.2f A" % (
                             net, neck_len, want, wmin, want),
                         net=net, layer=layers[0] if layers else None,
                         at=[segs[0]["x1"], segs[0]["y1"]] if segs else None,
                         rec="Widen, parallel, or move this net to a pour; confirm the current budget from the datasheet.")
        for row in table:
            want = row.get("expected_a")
            vias = [v for v in self.vias if v["net"] == row["net"]]
            if not want or not vias or len(set(row["layers"]) | set(row["zone_layers"])) < 2:
                continue
            total = sum(via_current_a(v["drill"], th["via_plating_um"], th["delta_t_c"]) for v in vias)
            row["via_capacity_a"] = round(total, 2)
            if total < want:
                self.add("P08", "power", "medium", "inferred",
                         "Too few vias for the expected current",
                         "%s: %d via(s) carry about %.1f A together (%.0f C rise, %.0f um plating); expected %.2f A" % (
                             row["net"], len(vias), total, th["delta_t_c"], th["via_plating_um"], want),
                         net=row["net"], at=[vias[0]["x"], vias[0]["y"]],
                         rec="Add vias where the current changes layer and spread them: parallel vias do not share "
                             "evenly, the ones nearest the source take more.")

        hot = {row["net"]: row["expected_a"] for row in table
               if row.get("expected_a") and row["expected_a"] >= 0.5}
        hot_nets = sorted(hot)
        pairs = []
        for i, a in enumerate(hot_nets):
            segs_a = [t for t in self.tracks if t["net"] == a]
            segs_b = [t for t in self.tracks if t["net"] in hot_nets[i + 1:]]
            for (b, layer), r in coupled_runs(segs_a, segs_b, lambda s, o: th["parallel_gap_mm"]).items():
                if r["len"] < th["parallel_len_mm"]:
                    continue
                joint = ampacity_a(sum(r["widths"]), copper_um, th["delta_t_c"])
                if joint < hot[a] + hot[b]:
                    pairs.append((r["gap"], r["len"], a, b, layer, r, joint))
        for gap, ov, a, b, layer, r, joint in sorted(pairs, key=lambda t: t[0])[:3]:
            self.add("P06", "power", "medium" if gap <= th["parallel_close_mm"] else "info", "inferred",
                     "Hot traces side by side exceed their joint rating",
                     "%s and %s run %.1f mm at %.2f mm edge gap, there %.2f and %.2f mm wide; together that copper carries "
                     "%.1f A at %.0f C rise, expected %.1f A" % (
                         a, b, ov, gap, r["widths"][0], r["widths"][1], joint, th["delta_t_c"], hot[a] + hot[b]),
                     net=a, layer=self.layer_name.get(layer), at=r["at"],
                     rec="Widen or separate them. A plane underneath lowers the rise; this estimate has none.")

        caps_by_net = defaultdict(list)
        for p in self.pads:
            if p["ref"].upper().startswith("C") and p["net"]:
                caps_by_net[p["net"]].append(p)
        ic_fps = [fp for fp in self.footprints if fp.GetReference().upper()[:1] in ("U", "M")]
        decoup = []
        uncapped = defaultdict(set)
        for fp in ic_fps:
            ref = fp.GetReference()
            power_pads = [p for p in fp.Pads() if p.GetNetname() in power_nets
                          and not net_hit(returns, p.GetNetname())]
            if not power_pads:
                continue
            worst = None
            for pp in power_pads:
                net = pp.GetNetname()
                if re.search(r"(_SW|_LX|BOOT)$", net):
                    continue
                cands = caps_by_net.get(net, [])
                if not cands:
                    uncapped[net].add(ref)
                    continue
                px, py = mm(pp.GetPosition().x), mm(pp.GetPosition().y)
                best = min(cands, key=lambda c: math.hypot(c["x"] - px, c["y"] - py))
                d = math.hypot(best["x"] - px, best["y"] - py)
                if worst is None or d > worst[0]:
                    other_side = best["drill"] == 0 and best["side"] != ("F" if fp.GetLayer() == F_CU else "B")
                    worst = (d, net, px, py, best["ref"], other_side)
            if worst:
                decoup.append({"ref": ref, "far_mm": round(worst[0], 2), "net": worst[1]})
                spread = self._plane_pair_mm()
                if worst[0] <= th["decoupling_good_mm"]:
                    sev = None
                elif spread is not None and spread <= 0.5:
                    sev = "info"  # closely spaced planes: the capacitor's place hardly matters
                else:
                    sev = "medium" if worst[0] > th["decoupling_mm"] else "low"
                if sev:
                    self.add("P03", "power", sev, "measured",
                             "Decoupling capacitor far from the power pin",
                             "%s pin on %s is %.1f mm from its nearest same-net capacitor (%s%s)%s" % (
                                 ref, worst[1], worst[0], worst[4],
                                 ", on the other side of the board" if worst[5] else "",
                                 "; the power and ground planes are %.2f mm apart, so the vias of the capacitor matter more "
                                 "than its distance" % spread if sev == "info" else ""),
                             net=worst[1], at=[worst[2], worst[3]], refs=[ref, worst[4]],
                             rec="Put a capacitor within 5 mm on the same side, no via between it and the pin, and a "
                                 "short ground return.")
        for net, refs in sorted(uncapped.items()):
            self.add("P07", "power", "medium", "inferred",
                     "IC power pin on a net without any capacitor",
                     "%s feeds %s and no C* part is on that net" % (net, ", ".join(sorted(refs)[:6])),
                     net=net, refs=sorted(refs)[:6],
                     rec="Check the datasheet: a supply pin needs its own bypass capacitor; a sense or "
                         "clamp pin does not. A cap behind a ferrite or resistor sits on another net.")
        self.metrics["decoupling"] = sorted(decoup, key=lambda d: -d["far_mm"])[:15]
        self.metrics["power_nets"] = table

        board_area = max(1.0, self.size_mm[0] * self.size_mm[1])
        cov = {}
        for l in self.copper_layers:
            cov[self.layer_name[l]] = round(self.gnd_area.get(l, 0.0) / board_area, 3)
        self.metrics["gnd_coverage"] = cov
        inner = [l for l in self.copper_layers if self.layer_index[l] not in (0, len(self.copper_layers) - 1)]
        if inner and self.gnd_area and not self._planes_unknown():
            inner_cov = max(cov.get(self.layer_name[l], 0.0) for l in inner)
            if inner_cov < th["gnd_coverage_min"]:
                self.add("P04", "power", "info", "measured",
                         "Thin ground coverage on the inner layers",
                         "best inner-layer GND pour covers %.0f%% of the board" % (inner_cov * 100),
                         rec="Keep one continuous inner layer as ground, or stitch split planes at every crossing.")

    def _plane_pair_mm(self):
        """Smallest dielectric between a filled ground layer and a filled supply layer next to it, or None."""
        best = None
        for i, layer in enumerate(self.copper_layers[:-1]):
            below = self.copper_layers[i + 1]
            nets = [{n for n, l in self.zone_net_polys if l == x} for x in (layer, below)]
            gnd = [any(self._is_gnd(n) for n in ns) for ns in nets]
            rail = [any(n and not self._is_gnd(n) for n in ns) for ns in nets]
            gap = self._dielectric_beside(layer, 1)
            if gap and ((gnd[0] and rail[1]) or (gnd[1] and rail[0])):
                best = gap[0] if best is None else min(best, gap[0])
        return best

    # ------------------------------------------------------------------ rf
    def _rf_mhz(self):
        """Highest RF frequency: rf.max_freq_mhz in the rules, else 2500 as an assumption."""
        return float((self.cfg.get("rf") or {}).get("max_freq_mhz") or 2500.0)

    def _wavelength_mm(self, layer_id, buried=False):
        """Wavelength at the highest RF frequency: along an outer track, or inside the board (buried)."""
        geo = self.microstrip_geometry(layer_id)
        er = geo[1] if geo else 4.4
        return 299792.458 / self._rf_mhz() / math.sqrt(er if buried else (er + 1) / 2.0)

    def _rf_nets(self):
        cfg = self.cfg.get("rf") or {}
        return self.match_nets(cfg.get("patterns", RF_PATTERNS), cfg.get("netclasses", ["RF"]))

    def _sample_segments(self, segs, step=0.5, limit=400):
        pts = []
        for s in segs:
            length = math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"])
            n = max(1, int(length / step))
            for i in range(n + 1):
                if len(pts) >= limit:
                    return pts
                t = i / float(n)
                pts.append((s["x1"] + (s["x2"] - s["x1"]) * t,
                            s["y1"] + (s["y2"] - s["y1"]) * t, s["layer"]))
        return pts

    def _gnd_under(self, x, y, layer):
        for poly in self.gnd_zones.get(layer, []):
            try:
                if poly.Contains(_vec2(x, y)):
                    return True
            except Exception:
                continue
        return False

    def _any_copper_under(self, x, y, layer):
        for poly in self.zone_polys.get(layer, []):
            try:
                if poly.Contains(_vec2(x, y)):
                    return True
            except Exception:
                continue
        return False

    def _near_pad_or_via(self, x, y, radius=1.0):
        for p in self.pads:
            if abs(p["x"] - x) <= radius and abs(p["y"] - y) <= radius:
                if math.hypot(p["x"] - x, p["y"] - y) <= radius:
                    return True
        for v in self.vias:
            if math.hypot(v["x"] - x, v["y"] - y) <= radius:
                return True
        return False

    def check_voltage_clearance(self):
        """IPC-2221 spacing for net pairs whose voltage difference is declared.

        Only pairs with |dV| >= 31 V are checked: below that the table asks for
        0.1 mm external / 0.05 mm internal, which the netclass DRC already
        covers. Voltages come from --voltage NET=V and are DC or AC peak, not
        RMS; GND is implicit 0 V. The table is not a safety standard: mains and
        isolation need the product standard. Track-to-track geometry only - pads
        and vias are left to DRC.
        """
        specs = self.args.voltage or []
        if not specs:
            return
        volts = {}
        for spec in specs:
            if "=" in spec:
                name, val = spec.split("=", 1)
                try:
                    volts[name] = float(val)
                except ValueError:
                    continue
        for net in self.nets:
            if self._is_gnd(net):
                volts.setdefault(net, 0.0)
        if len(volts) < 2:
            return
        n_layers = len(self.copper_layers)
        table = []
        for a in sorted(volts):
            for b in sorted(volts):
                if a >= b:
                    continue
                dv = abs(volts[a] - volts[b])
                if dv < 31:
                    continue
                segs_a = [t for t in self.tracks if t["net"] == a]
                segs_b = [t for t in self.tracks if t["net"] == b]
                worst = None
                for ta in segs_a:
                    for tb in segs_b:
                        if ta["layer"] != tb["layer"]:
                            continue
                        gap = seg_seg_dist((ta["x1"], ta["y1"], ta["x2"], ta["y2"]),
                                           (tb["x1"], tb["y1"], tb["x2"], tb["y2"])) - (ta["w"] + tb["w"]) / 2.0
                        idx = self.layer_index.get(ta["layer"], 0)
                        internal = idx not in (0, n_layers - 1)
                        req = required_clearance(dv, internal)
                        if gap < req - 0.01 and (worst is None or gap < worst[0]):
                            worst = (gap, req, ta, tb, internal)
                if worst:
                    gap, req, ta, tb, internal = worst
                    sev = "high" if gap < req * 0.5 else "medium"
                    self.add("V01", "power", sev, "inferred",
                             "Voltage clearance below the IPC-2221B table",
                             "%s (%.1f V) and %s (%.1f V): %.2f mm gap, required %.2f mm (%s)" % (
                                 a, volts[a], b, volts[b], gap, req,
                                 "internal" if internal else "external"),
                             net=a, layer=self.layer_name.get(ta["layer"]),
                             at=[ta["x1"], ta["y1"]],
                             rec="Increase spacing, add a slot, or confirm the product standard; the voltage map is user supplied."
                             + (" If this is mains, the table does not apply: start from about 8 mm to isolated "
                                "tracks and follow the safety standard." if dv >= 150 else ""))
                    table.append({"a": a, "b": b, "dv": dv, "gap_mm": round(gap, 2),
                                  "required_mm": req, "internal": internal})
        self.metrics["voltage_clearance"] = table

    def check_rf(self):
        th = self.th
        rf_all = self._rf_nets()
        if not rf_all:
            return
        cfg = self.cfg.get("rf") or {}
        ant_rx = [re.compile(p) for p in cfg.get("antenna_patterns", ["ANT"])]
        path_rx = [re.compile(p) for p in cfg.get("path_patterns", list(RF_PATTERNS))]
        ctrl_rx = [re.compile(p) for p in cfg.get("control_patterns", [])]
        path = {n for n in rf_all
                if net_hit(path_rx, n) and not net_hit(ctrl_rx, n)}
        rf = path
        table = []
        plane_issues = defaultdict(list)

        for net in sorted(path):
            segs = [t for t in self.tracks if t["net"] == net]
            if not segs:
                continue
            length = sum(math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"]) for s in segs)
            wmin = min(s["w"] for s in segs)
            c = self.netclass.get(net) or {}
            vias = [v for v in self.vias if v["net"] == net]
            layers = sorted({self.layer_name.get(s["layer"], "?") for s in segs})
            rec = {"net": net, "length_mm": round(length, 1), "min_width_mm": round(wmin, 2),
                   "netclass": c.get("name"), "class_width_mm": c.get("width"),
                   "vias": len(vias), "layers": layers}

            if c.get("width") and wmin < c["width"] - 0.01:
                self.add("R01", "rf", "medium", "measured",
                         "RF trace narrower than its RF netclass",
                         "%s: narrowest %.2f mm, netclass %s is %.2f mm; %.1f of %.1f mm is narrower than the class" % (
                             net, wmin, c.get("name"), c["width"],
                             sum(seg_len(s) for s in segs if s["w"] < c["width"] - 0.01), length),
                         net=net, layer=self.layer_name.get(segs[0]["layer"]), at=[segs[0]["x1"], segs[0]["y1"]],
                         rec="Keep one width for the whole 50 ohm run unless the narrow section is a deliberate taper.")

            by_layer = defaultdict(float)
            for s in segs:
                by_layer[s["layer"]] += math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"])
            dom_layer = max(by_layer, key=by_layer.get)
            # Each width stands for its own length: a short thin piece into a pad says nothing about the run.
            by_width = defaultdict(list)
            for s in segs:
                if s["layer"] == dom_layer:
                    by_width[round(s["w"], 2)].append(s)
            runs = sorted(((sum(map(seg_len, part)), part) for part in by_width.values()), key=lambda r: -r[0])
            rec["main_width_mm"] = round(runs[0][1][0]["w"], 2)
            judged = [(run, part) + self._rf_impedance(part, dom_layer) for run, part in runs]
            if judged[0][2] is not None:
                rec["z0_ohm"], rec["z0_type"] = round(judged[0][2], 1), judged[0][3]
                if judged[0][5] is not None:
                    rec["coplanar_gap_mm"] = round(judged[0][5], 2)
                off = [r for r in judged if r[2] is not None and r[0] > 3.0 and abs(r[2] - 50.0) / 50.0 > 0.15]
                if off:
                    run, part, z0, zkind, zgeo, gap = off[0]
                    self.add("R08", "rf", "medium", "measured",
                             "RF width does not give 50 ohm on this stackup",
                             "%s: %.2f mm wide over %.1f mm%s -> %.1f ohm %s (%s)" % (
                                 net, part[0]["w"], run, ", GND %.2f mm beside it" % gap
                                 if zkind == "coplanar" else "", z0, zkind,
                                 "%.3f and %.3f mm to the planes, Er %.2f and %.2f" % (zgeo[0], zgeo[1], zgeo[3], zgeo[4])
                                 if zkind == "stripline" else "%.3f mm dielectric, Er %.2f" % zgeo[:2]),
                             net=net, layer=self.layer_name.get(dom_layer),
                             at=[part[0]["x1"], part[0]["y1"]],
                             rec="Recalculate the width (and the GND gap beside it) for the actual stackup and confirm with the "
                                 "fab's impedance coupon; closed forms are estimates. A run under about 1/20 wavelength "
                                 "(9 mm at 900 MHz, 55 mm at 150 MHz on FR4) matters little.")

            if vias:
                wave = self._wavelength_mm(dom_layer, buried=True)
                far = [(min([math.hypot(gx - v["x"], gy - v["y"]) for gx, gy in self._gnd_returns()] or [999.0]), v)
                       for v in vias]
                d, v = max(far, key=lambda f: f[0])
                if d > wave / 20.0:
                    self.add("R02", "rf", "medium" if d > wave / 4.0 else "info", "measured",
                             "RF via far from its ground via",
                             "%s: %s; at %.0f MHz%s a quarter wave is %.1f mm and a twentieth %.1f mm" % (
                                 net, "no GND via on the board" if d >= 999 else "nearest GND via at %.1f mm" % d,
                                 self._rf_mhz(), "" if cfg.get("max_freq_mhz") else " (assumed; set rf.max_freq_mhz)",
                                 wave / 4.0, wave / 20.0),
                             net=net, at=[v["x"], v["y"]],
                             rec="Place a ground via beside each RF via so the return current changes layer with the signal.")

            if length > 5 and not self._planes_unknown():
                samples = self._sample_segments(segs)
                gnd_hits = 0
                other_hits = 0
                misses = []
                for (x, y, layer) in samples:
                    idx = self.layer_index.get(layer)
                    if idx is None:
                        continue
                    adj = [self.copper_layers[i] for i in (idx - 1, idx + 1)
                           if 0 <= i < len(self.copper_layers)]
                    if any(self._gnd_under(x, y, l) for l in adj):
                        gnd_hits += 1
                    elif any(self._any_copper_under(x, y, l) for l in adj):
                        other_hits += 1
                    else:
                        misses.append((x, y))
                n = float(max(1, len(samples)))
                frac = gnd_hits / n
                rec["gnd_reference"] = round(frac, 3)
                if frac < th["rf_plane_min"]:
                    x, y = misses[0] if misses else (samples[0][0], samples[0][1])
                    first_layer = segs[0]["layer"]
                    idx0 = self.layer_index.get(first_layer, 0)
                    adj0 = [self.copper_layers[i] for i in (idx0 - 1, idx0 + 1)
                            if 0 <= i < len(self.copper_layers)]
                    if other_hits / n >= 0.9:
                        kind = "power"
                    elif not any(self.zone_polys.get(l) for l in adj0):
                        kind = "none"
                    else:
                        kind = "gaps"
                    plane_issues[(self.layer_name.get(first_layer, "?"), kind)].append(
                        (net, frac, x, y, len(misses)))

            deg = defaultdict(int)
            for s in segs:
                deg[(round(s["x1"], 1), round(s["y1"], 1))] += 1
                deg[(round(s["x2"], 1), round(s["y2"], 1))] += 1
            branch = [p for p, d in deg.items() if d > 2 and not self._near_pad_or_via(p[0], p[1])]
            if branch:
                self.add("R04", "rf", "medium", "measured",
                         "RF net branches / stub",
                         "%s: %d node(s) join more than two segments; at %.0f MHz a twentieth of a wave is %.1f mm" % (
                             net, len(branch), self._rf_mhz(), self._wavelength_mm(dom_layer) / 20.0),
                         net=net, at=list(branch[0]),
                         rec="An open 50 ohm stub of a twentieth of a wave returns about 16 dB, a tenth about 9 dB "
                             "(calculation). A matching stub is fine; otherwise feed each load with one run.")

            others = [o for o in self.tracks if o["net"] not in rf and not self._is_gnd(o["net"])]
            runs = coupled_runs(segs, others,
                                lambda a, o: self.spacing_limit(a["layer"]))
            runs = {k: r for k, r in runs.items() if r["len"] >= th["rf_parallel_mm"]}
            if runs:
                (oname, lay), r = max(runs.items(), key=lambda kv: kv[1]["len"])
                self.add("R05", "rf", "medium", "measured",
                         "Parallel run couples into an RF line",
                         "%s runs %.1f mm alongside %s, %.2f mm edge to edge%s" % (
                             net, r["len"], oname, r["gap"],
                             "; %d more net(s)" % (len(runs) - 1) if len(runs) > 1 else ""),
                         net=net, layer=self.layer_name.get(lay), at=r["at"],
                         rec="Cross at 90 degrees or keep three heights above the plane between them (30 mil at most).")

            table.append(rec)

        for (layer, kind), items in sorted(plane_issues.items()):
            nets = [i[0] for i in items]
            fracs = ", ".join("%s %.0f%%" % (i[0], i[1] * 100) for i in items[:6])
            x, y = items[0][2], items[0][3]
            if kind == "power":
                self.add("R03", "rf", "medium", "measured",
                         "RF traces reference a power plane, not ground",
                         "on %s: %s" % (layer, fracs),
                         net=nets[0], layer=layer, at=[x, y],
                         rec="A decoupled power plane can return RF; confirm decoupling and continuity, or route over GND.")
            elif kind == "none":
                self.add("R03", "rf", "high", "measured",
                         "RF traces run with no reference plane on the adjacent layer",
                         "on %s: %s (adjacent layer carries no pour)" % (layer, fracs),
                         net=nets[0], layer=layer, at=[x, y],
                         rec="RF needs a continuous reference directly beneath it; add a ground plane or move the trace.")
            else:
                self.add("R03", "rf", "medium", "measured",
                         "RF traces lose their ground reference",
                         "on %s: %s" % (layer, fracs),
                         net=nets[0], layer=layer, at=[x, y],
                         rec="Route over continuous ground or add stitching; an RF trace over a plane split radiates.")

        if not self.rule_areas:
            coax, antenna = self._antenna_parts()
            for net in sorted(rf):
                if net_hit(ant_rx, net) and net not in coax and (antenna or not coax):
                    self.add("R07", "rf", "info", "inferred",
                             "Antenna net without a keepout rule area",
                             "%s looks like an antenna feed but the board defines no rule area" % net,
                             net=net,
                             rec="Add an all-layer keepout under the antenna so later edits cannot pour copper there.")

        self.metrics["rf_nets"] = sorted(table, key=lambda r: -r["length_mm"])[:20]

    def check_rule_areas(self):
        """R06: copper that a rule area on the board, or in a footprint, declares forbidden."""
        for ra in self.rule_areas:
            hits = []
            if ra["forbid"].get("tracks"):
                hits += [(t["net"], t["x1"], t["y1"]) for t in self.tracks
                         if t["layer"] in ra["layers"] and self._seg_in_poly(t, ra["outline"])]
            if ra["forbid"].get("vias"):
                hits += [(v["net"], v["x"], v["y"]) for v in self.vias if self._point_in_edges(v["x"], v["y"], ra["outline"])]
            if ra["forbid"].get("pads"):
                hits += [(p["net"], p["x"], p["y"]) for p in self.pads if set(p["layers"]) & set(ra["layers"])
                         and p["ref"] != ra.get("owner") and self._point_in_edges(p["x"], p["y"], ra["outline"])]
            if hits:
                self.add("R06", "rf", "high", "measured",
                         "Forbidden copper intrudes into a rule area",
                         "%s forbids this item type; copper nets %s" % (
                             ra["name"] or ("the keep-out of %s" % ra["owner"] if ra.get("owner") else "unnamed rule area"),
                             ", ".join(sorted({h[0] or "(no net)" for h in hits})[:6])),
                         at=[hits[0][1], hits[0][2]],
                         rec="A rule area only forbids what it declares; remove the listed copper or relax the rule deliberately.")

    def _point_in_edges(self, x, y, edges):
        inside = False
        for (x1, y1, x2, y2) in edges:
            if (y1 > y) != (y2 > y):
                xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
                if x < xin:
                    inside = not inside
        return inside

    def _seg_in_poly(self, t, edges):
        """True when any part of the track's centre line is inside, even if both ends are outside."""
        x1, y1, x2, y2 = t["x1"], t["y1"], t["x2"], t["y2"]
        if self._point_in_edges(x1, y1, edges) or self._point_in_edges(x2, y2, edges):
            return True

        def side(ax, ay, bx, by, px, py):
            return (bx - ax) * (py - ay) - (by - ay) * (px - ax)
        return any(side(x1, y1, x2, y2, a, b) * side(x1, y1, x2, y2, c, d) < 0
                   and side(a, b, c, d, x1, y1) * side(a, b, c, d, x2, y2) < 0 for a, b, c, d in edges)

    # -------------------------------------------------------------- signal
    def diff_pairs(self):
        """[(positive net, negative net)] from signal.usb_pairs plus suffix pairs.

        Configured names are matched without the sheet path. Suffix pairs
        (_P/_N, _DP/_DM, _DP/_DN, +/-, TXP/TXN) count only when the name also
        matches signal.diff_pair_patterns, so BATT+/BATT- and SPK_P/SPK_N stay out.
        """
        cfg = self.cfg.get("signal") or {}
        by_bare = defaultdict(list)
        for n in self.nets:
            if not is_no_connect(n):
                by_bare[bare_net(n)].append(n)
        out = list(self.file_pairs)  # pairs the EasyEDA file itself names

        def add(p, q):
            for a in by_bare.get(p, []):
                same = [b for b in by_bare.get(q, []) if b[:len(b) - len(q)] == a[:len(a) - len(p)]]
                for b in same or by_bare.get(q, [])[:1]:
                    if (a, b) not in out and (b, a) not in out:
                        out.append((a, b))

        for pair in cfg.get("usb_pairs", []):
            add(pair[0], pair[1])
        rx = [re.compile(x) for x in cfg.get("diff_pair_patterns") or []]
        swaps = ((r"(^|_)DP(?=$|_|\d)", ("DM", "DN")), (r"(^|_)D\+(?=$|_)", ("D-",)),
                 (r"_P(?=$|_)", ("_N",)), (r"(?<=[A-Z0-9])\+$", ("-",)), (r"(?<=[A-Z0-9])P$", ("N",)))
        for name in sorted(by_bare):
            if not any(r.search(name) for r in rx):
                continue
            for pat, partners in swaps:
                m = re.search(pat, name)
                if not m:
                    continue
                lead = m.group(1) if m.groups() else ""
                for q in partners:
                    add(name, name[:m.start()] + lead + q + name[m.end():])
        return out

    def check_signal(self):
        self.pairs_out_of_range = []
        th = self.th
        cfg = self.cfg.get("signal") or {}
        hs = self.match_nets(cfg.get("high_speed_patterns", ["USB_", "SD_", "SCK", "CLK", "SPI"]), [])
        clocks = self.match_nets(cfg.get("clock_patterns", ["SCK", "CLK"]), [])
        skip = [re.compile(p) for p in cfg.get("exclude_patterns") or []]
        hs = {n for n in hs if not net_hit(skip, n) and not self._is_gnd(n)}
        clocks = {n for n in clocks if not net_hit(skip, n)}
        pairs = self.diff_pairs()
        self.metrics["diff_pairs"] = [list(p) for p in pairs]
        hs |= {n for p in pairs for n in p}
        if not hs:
            return
        table = []
        for net in sorted(hs):
            segs = [t for t in self.tracks if t["net"] == net]
            if not segs:
                continue
            length = sum(math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"]) for s in segs)
            vias = [v for v in self.vias if v["net"] == net]
            table.append({"net": net, "length_mm": round(length, 1), "vias": len(vias),
                          "layers": sorted({self.layer_name.get(s["layer"], "?") for s in segs})})
            if vias:
                poor = []
                for v in vias:
                    near = self._gnd_near(v["x"], v["y"], th["return_via_radius_mm"])
                    if near == 0:
                        poor.append(v)
                if poor:
                    v = poor[0]
                    self.add("G01", "signal", "medium", "measured",
                             "Signal via without a nearby ground return via",
                             "%s: %d of %d via(s) have no GND via within %.1f mm" % (
                                 net, len(poor), len(vias), th["return_via_radius_mm"]),
                             net=net, at=[v["x"], v["y"]],
                             rec="Add a GND via beside every high-speed layer transition, the closer the better. If G11 also names this net, the return needs a capacitor instead.")

        term = self.match_nets(cfg.get("series_termination_patterns", []), [])
        for net in sorted(clocks | (hs & term)):
            has_r = any(p["net"] == net and p["ref"].upper().startswith("R") for p in self.pads)
            if not has_r:
                self.add("G02", "signal", "info", "inferred",
                         "No series termination resistor",
                         "%s has no resistor footprint; source termination may be missing" % net,
                         net=net,
                         rec="Check the driver's data sheet. If it needs one, the resistor belongs at the driver output.")

        fast_rx = [re.compile(p) for p in cfg.get("stub_patterns") or []]
        for pair in pairs:
            lens = {}
            for name in pair:
                ss = [t for t in self.tracks if t["net"] == name]
                if ss:
                    lens[name] = sum(math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"]) for s in ss)
            if len(lens) == 2:
                vals = list(lens.values())
                skew = abs(vals[0] - vals[1])
                limit = th["pair_skew_mm"] if net_hit(fast_rx, pair[0]) else th["pair_skew_usb2_mm"]
                if skew > th["pair_skew_mm"]:
                    self.add("G03", "signal", "medium" if skew > limit else "info", "measured",
                             "Differential pair length skew",
                             "%s/%s: %.1f mm vs %.1f mm (skew %.1f mm; 50 mil is 1.27 mm for fast links, 150 mil is "
                             "3.81 mm for USB 2.0)" % (pair[0], pair[1], vals[0], vals[1], skew) + (
                             "; more than 2x apart, so check for an unrouted side or a branch first"
                             if max(vals) > 2 * min(vals) else ""),
                             net=pair[0],
                             rec="Match the pair where the mismatch arises and keep the two traces side by side.")
                # the spacing of a pair stays constant except at its pads (ECSS 13.11.3)
                seg_p = [t for t in self.tracks if t["net"] == pair[0]]
                seg_n = [t for t in self.tracks if t["net"] == pair[1]]
                gaps, steady = [], []
                ends = [p for p in self.pads if p["net"] in pair]
                for s in seg_p:
                    best = None
                    for o in seg_n:
                        if o["layer"] != s["layer"]:
                            continue
                        ov = parallel_overlap(
                            (s["x1"], s["y1"], s["x2"], s["y2"]),
                            (o["x1"], o["y1"], o["x2"], o["y2"]))
                        if ov < 1.0:
                            continue
                        gap = seg_seg_dist(
                            (s["x1"], s["y1"], s["x2"], s["y2"]),
                            (o["x1"], o["y1"], o["x2"], o["y2"])) - (s["w"] + o["w"]) / 2.0
                        if gap > 0 and (best is None or gap < best):
                            best = gap
                    if best is not None:
                        gaps.append(best)
                        if all(point_seg_dist(p["x"], p["y"], *seg_of(s)) > th["pair_fanout_mm"] for p in ends):
                            steady.append(best)
                if len(gaps) >= 3:
                    ordered = sorted(gaps)
                    med = ordered[len(ordered) // 2]
                    wmax = max([s["w"] for s in seg_p] + [s["w"] for s in seg_n])
                    ratio = max(steady) / max(min(steady), 1e-3) if len(steady) >= 3 else 1.0
                    if ratio > th["diff_pair_gap_uniformity"]:
                        self.add("G06", "signal", "low", "measured",
                                 "Differential pair gap varies along the run",
                                 "%s/%s: away from the pads the edge gap ranges %.2f to %.2f mm (%.1fx)" % (
                                     pair[0], pair[1], min(steady), max(steady), ratio),
                                 net=pair[0],
                                 rec="A changing gap changes the odd-mode impedance; keep one gap along the whole run.")
                    target = 90.0 if re.search(r"USB|(^|_)D[PM+-]", bare_net(pair[0])) else 100.0
                    for pat, val in (cfg.get("diff_targets") or {}).items():
                        if re.search(pat, pair[0]):
                            target = float(val)
                            break
                    by_layer = defaultdict(float)
                    for s in seg_p:
                        by_layer[s["layer"]] += math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"])
                    dom = max(by_layer, key=by_layer.get) if by_layer else None
                    z0, kind, geo = self.impedance_of(dom, wmax) if dom is not None else (None, None, None)
                    zs = None
                    if z0:
                        zs = (_zdiff_microstrip(z0, med, geo[0]) if kind == "microstrip"
                              else _zdiff_stripline(z0, med, geo[0], geo[1]))
                        if zs is None:
                            self.pairs_out_of_range.append("%s/%s" % (pair[0], pair[1]))
                    if zs is not None:
                        if abs(zs - target) / target > 0.20:
                            self.add("G07", "signal", "medium", "measured",
                                     "Differential pair is not at its target impedance",
                                     "%s/%s: %.2f mm width, %.2f mm gap -> Zdiff ~%.0f ohm (target %.0f)" % (
                                         pair[0], pair[1], wmax, med, zs, target),
                                     net=pair[0],
                                     rec="Close the gap or adjust width to reach the target; confirm with the fab's impedance coupon or calculator.")
                classes = {self.netclass.get(n, {}).get("name") for n in pair}
                blob = " ".join(str(c) for c in classes).lower()
                own_rule = all((self.netclass.get(n) or {}).get("pair_rule") for n in pair)
                if min(vals) > 10 and "diff" not in blob and "dp" not in blob and not own_rule:
                    self.add("G04", "signal", "info", "inferred",
                             "Differential pair has no impedance-controlled netclass",
                             "%s/%s are in %s; a controlled-impedance pair needs its own width/gap rules" % (
                                 pair[0], pair[1], ", ".join(str(c) for c in classes)),
                             net=pair[0],
                             rec="Create a differential-pair netclass with stackup-derived width/gap, or accept the risk.")

        seen = set()
        for net in sorted(clocks):
            segs = [t for t in self.tracks if t["net"] == net]
            others = [o for o in self.tracks if not self._is_gnd(o["net"])]
            runs = coupled_runs(segs, others,
                                lambda a, o: self.spacing_limit(a["layer"]))
            groups = {"medium": [], "low": []}
            for (oname, lay), r in sorted(runs.items(), key=lambda kv: -kv[1]["len"]):
                key = (frozenset((net, oname)), lay)
                if r["len"] < th["crosstalk_len_mm"] or key in seen:
                    continue
                seen.add(key)
                groups["low" if same_bus(net, oname) else "medium"].append((oname, lay, r))
            for sev, items in groups.items():
                if not items:
                    continue
                oname, lay, r = items[0]
                self.add("G05", "signal", sev, "measured",
                         "Clock runs parallel to its own bus" if sev == "low"
                         else "Clock runs parallel to another net",
                         "%s and %s" % (net, "; ".join(
                             "%s share %.1f mm at %.2f mm gap on %s" % (
                                 o, q["len"], q["gap"], self.layer_name.get(l, "?"))
                             for o, l, q in items[:4])),
                         net=net, layer=self.layer_name.get(lay), at=r["at"],
                         rec="Keep three heights above the plane between a clock and its neighbours (30 mil at most), or cross at 90 degrees."
                         if sev == "medium" else
                         "Data lines settle before the sampling edge, so this matters mainly at high clock rates; "
                         "open the spacing where there is room.")

        # reference plane for the rest of the high-speed nets (RF has R03)
        plane_issues = defaultdict(list)
        rf_nets = self._rf_nets()
        for net in sorted(hs):
            if net in rf_nets or self._planes_unknown():
                continue
            segs = [t for t in self.tracks if t["net"] == net]
            length = sum(math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"]) for s in segs)
            if length < 10:
                continue
            samples = self._sample_segments(segs, step=1.0, limit=250)
            if not samples:
                continue
            per_layer = defaultdict(lambda: [0, 0, 0])
            bare = None
            for (x, y, layer) in samples:
                idx = self.layer_index.get(layer)
                if idx is None:
                    continue
                adj = [self.copper_layers[i] for i in (idx - 1, idx + 1)
                       if 0 <= i < len(self.copper_layers)]
                per_layer[layer][0] += 1
                if any(self._gnd_under(x, y, l) for l in adj):
                    per_layer[layer][1] += 1
                else:
                    bare = bare or (x, y)
                    if any(self._any_copper_under(x, y, l) for l in adj):
                        per_layer[layer][2] += 1
            by_layer = defaultdict(float)
            for s in segs:
                by_layer[s["layer"]] += math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"])
            dom = max(by_layer, key=by_layer.get)
            n_dom, gnd_dom, other_dom = per_layer.get(dom, [0, 0, 0])
            if n_dom == 0:
                continue
            frac = gnd_dom / float(n_dom)
            if frac >= 0.9:
                continue
            if other_dom / float(n_dom) >= 0.9:
                kind = "power"
            elif other_dom == 0 and gnd_dom == 0:
                kind = "none"
            else:
                kind = "gaps"
            plane_issues[(self.layer_name.get(dom, "?"), kind)].append(
                (net, round(frac, 2), bare[0], bare[1], (1 - frac) * by_layer[dom]))
        for (layer, kind), items in sorted(plane_issues.items()):
            items.sort(key=lambda i: -i[4])
            nets = [i[0] for i in items]
            sev = "info" if kind == "power" else "medium"
            if kind == "power":
                title = "High-speed nets reference a power plane"
            elif kind == "none":
                title = "High-speed nets run with no reference plane"
            else:
                title = "High-speed nets lose their GND reference"
            self.add("G09", "signal", sev, "measured", title,
                     "%s: %s" % (layer, ", ".join("%s %.0f mm without GND" % (i[0], i[4]) for i in items[:8])),
                     net=nets[0], layer=layer, at=[items[0][2], items[0][3]],
                     rec="A supply plane is an accepted reference when it is continuous and decoupled to ground at both ends."
                     if kind == "power" else "Route fast signals over a plane without gaps, or close the gap.")

        for grp in (cfg.get("matched_groups") or []):
            nets = grp.get("nets") or []
            lens = {}
            for net in nets:
                ss = [t for t in self.tracks if t["net"] == net]
                if ss:
                    lens[net] = sum(math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"]) for s in ss)
            if len(lens) < 2:
                continue
            spread = max(lens.values()) - min(lens.values())
            tol = float(grp.get("tolerance_mm", 2.0))
            if spread > tol:
                self.add("G10", "signal", "medium", "measured",
                         "Matched-length group is out of tolerance",
                         "%s: spread %.1f mm (tolerance %.1f mm); %s" % (
                             grp.get("name", "group"), spread, tol,
                             ", ".join("%s %.1f" % (k, v) for k, v in sorted(lens.items())[:6])),
                         net=sorted(lens)[0],
                         rec="Match the group to the interface's skew budget; confirm whether the tool counts pad/via delay.")

        self.metrics["high_speed_nets"] = sorted(table, key=lambda r: -r["length_mm"])[:20]

    # -------------------------------------------------------- manufacturing
    def check_stub(self):
        """Through-via stub length and quarter-wave resonance for fast interfaces."""
        if len(self.copper_layers) < 4:
            return
        cfg = self.cfg.get("signal") or {}
        pats = cfg.get("stub_patterns", ["SERDES", "PCIE", "USB3", "HDMI", "MIPI", "DDR", "JESD"])
        fast = self.match_nets(pats, [])
        if not fast:
            return
        depths = self.layer_depths()
        ers = [o["er"] for o in self._ordered_stack()
               if o["kind"] == "dielectric" and o.get("er")]
        er = (sum(ers) / len(ers)) if ers else 4.2
        top = self.copper_layers[0]
        bottom = self.copper_layers[-1]
        for net in sorted(fast):
            segs = [t for t in self.tracks if t["net"] == net]
            if not segs:
                continue
            used = [self.layer_index[s["layer"]] for s in segs if s["layer"] in self.layer_index]
            if not used:
                continue
            lo, hi = min(used), max(used)
            worst = None
            for v in self.vias:
                if v["net"] != net:
                    continue
                ti = self.layer_index.get(v["top"])
                bi = self.layer_index.get(v["bottom"])
                if ti is None or bi is None or ti != 0 or bi != len(self.copper_layers) - 1:
                    continue
                stub = 0.0
                if lo > 0:
                    stub = max(stub, depths.get(self.copper_layers[lo], 0.0))
                if hi < len(self.copper_layers) - 1:
                    stub = max(stub, depths.get(bottom, 0.0) - depths.get(self.copper_layers[hi], 0.0))
                if stub > 0 and (worst is None or stub > worst[0]):
                    worst = (stub, v["x"], v["y"])
            rate, assumed = self._bit_rate(net)
            if worst and worst[0] * rate > self.th["stub_mm_gbps"]:
                stub, x, y = worst
                f_res = 3.0e8 / (4.0 * (stub / 1000.0) * math.sqrt(er)) / 1e9
                self.add("G08", "signal", "medium", "measured",
                         "Through-via stub on a fast interface",
                         "%s: %.2f mm stub; at %.1f Gb/s%s the limit is %.2f mm; quarter-wave resonance ~%.1f GHz (Er %.1f), "
                         "0.70 to 0.75 of that measured on two thick many-layer boards" % (
                             net, stub, rate, " (assumed from the name)" if assumed else "",
                             self.th["stub_mm_gbps"] / rate, f_res, er),
                         net=net, at=[x, y],
                         rec="Backdrill, use blind or buried vias, or route the net on the far layer so the stub gets short.")

    def _bit_rate(self, net):
        """(Gb/s, assumed) for a fast net: signal.bit_rates first, then the interface's basic rate."""
        for table, assumed in (((self.cfg.get("signal") or {}).get("bit_rates") or {}, False), (BIT_RATES, True)):
            for pat, rate in table.items():
                if net_hit([re.compile(pat)], net):
                    return float(rate), assumed
        return 1.0, True

    @staticmethod
    def _fp_text(fp):
        bits = [fp.GetReference(), fp.GetValue() or "",
                str(fp.GetFPID().GetLibItemName())]
        return " ".join(bits).upper()

    @staticmethod
    def _pad_dist(a, b):
        return math.hypot(mm(a.GetPosition().x) - mm(b.GetPosition().x),
                          mm(a.GetPosition().y) - mm(b.GetPosition().y))

    def check_crystal_esd(self):
        """Crystal keep-short/guard rules (AN2867) and TVS-to-connector distance.

        Crystal rules: AN2867 Rev 25 section 7 (pp. 45-49) - close to the MCU,
        symmetric load caps, ground guard/local plane, no foreign copper, short
        paths. ESD: TI SLVA680A - the TVS sits much nearer to the connector than
        to the chip it protects.
        Both are geometric heuristics; confirm the part types against the BOM.
        """
        cfg = self.cfg.get("crystal_esd") or {}
        crys_rx = re.compile(cfg.get("crystal_pattern", r"CRYSTAL|XTAL|MHZ|32\.768"))
        tvs_rx = re.compile(cfg.get("tvs_pattern", r"TVS|PESD|ESD|USBLC|TPD|SM[ABCD]J|ESDA|RCLAMP"))

        def is_crystal(fp):
            ref = fp.GetReference().upper()
            val = (fp.GetValue() or "").upper()
            lib = str(fp.GetFPID().GetLibItemName()).upper()
            if ref.startswith(("Y", "X")):
                return True
            if re.search(r"CRYSTAL|XTAL|RESONATOR|32\.768", val + " " + lib):
                return True
            return bool(re.fullmatch(r"\d+(\.\d+)?\s*MHZ", val.strip()))

        crystals = [fp for fp in self.footprints if is_crystal(fp)]
        crys_table = []
        for fp in crystals:
            ref = fp.GetReference()
            pos = fp.GetPosition()
            x, y = mm(pos.x), mm(pos.y)
            nets = {p.GetNetname() for p in fp.Pads() if p.GetNetname()}
            if not nets:
                continue
            # nearest IC that shares a crystal net
            best = None
            for other in self.footprints:
                if not other.GetReference().upper().startswith(("U", "M")):
                    continue
                if other.GetReference() == ref:
                    continue
                for cp in fp.Pads():
                    n = cp.GetNetname()
                    if not n:
                        continue
                    for op in other.Pads():
                        if op.GetNetname() != n:
                            continue
                        d = self._pad_dist(cp, op)
                        if best is None or d < best[0]:
                            best = (d, other.GetReference(), n)
            if best and best[0] > 12.0:
                self.add("C01", "signal", "medium", "measured",
                         "Crystal far from its MCU pin",
                         "%s to %s on %s: %.1f mm; the limit is 12 mm" % (
                             ref, best[1], best[2], best[0]),
                         net=best[2], refs=[ref, best[1]], at=[x, y],
                         rec="Move the crystal next to the oscillator pins; long paths add stray C and noise pickup.")
            # load capacitors
            caps = []
            for p in self.pads:
                if p["ref"].upper().startswith("C") and p["net"] in nets:
                    caps.append((math.hypot(p["x"] - x, p["y"] - y), p["ref"]))
            caps.sort()
            if not caps:
                self.add("C02", "signal", "info", "inferred",
                         "No load capacitors found on the crystal nets",
                         "%s nets: %s" % (ref, ", ".join(sorted(nets)[:4])),
                         refs=[ref], at=[x, y],
                         rec="Confirm the oscillator is integrated or the load caps are on another sheet; AN2867 needs CL1/CL2 close and symmetric.")
            elif caps[0][0] > 5.0:
                self.add("C02", "signal", "info", "measured",
                         "Crystal load capacitor is far away",
                         "%s: nearest same-net capacitor %s at %.1f mm" % (ref, caps[0][1], caps[0][0]),
                         refs=[ref, caps[0][1]], at=[x, y],
                         rec="Place CL1/CL2 next to the crystal and keep the two sides symmetric.")
            # foreign copper under the crystal
            bb = fp.GetBoundingBox()
            x0, y0 = mm(bb.GetLeft()) - 1.0, mm(bb.GetTop()) - 1.0
            x1, y1 = mm(bb.GetRight()) + 1.0, mm(bb.GetBottom()) + 1.0
            foreign = set()
            for t in self.tracks:
                if t["layer"] != fp.GetLayer():
                    continue
                mx, my = (t["x1"] + t["x2"]) / 2.0, (t["y1"] + t["y2"]) / 2.0
                if x0 <= mx <= x1 and y0 <= my <= y1 and t["net"] not in nets and not self._is_gnd(t["net"]):
                    foreign.add(t["net"])
            for v in self.vias:
                if x0 <= v["x"] <= x1 and y0 <= v["y"] <= y1 and v["net"] not in nets and not self._is_gnd(v["net"]):
                    foreign.add(v["net"])
            if foreign:
                self.add("C03", "signal", "medium", "measured",
                         "Foreign copper under the crystal",
                         "%s: %s" % (ref, ", ".join(sorted(foreign)[:6])),
                         refs=[ref], at=[x, y],
                         rec="Keep signals (and their return currents) out from under the crystal; a grounded guard ring is fine.")
            crys_table.append({"ref": ref, "nets": sorted(nets)[:4],
                               "nearest_ic_mm": round(best[0], 1) if best else None,
                               "nearest_cap_mm": round(caps[0][0], 1) if caps else None})
        self.metrics["crystals"] = crys_table

        connectors = [fp for fp in self.footprints if fp.GetReference().upper().startswith("J")]
        tvs = [fp for fp in self.footprints
               if fp.GetReference().upper().startswith("D") and tvs_rx.search(self._fp_text(fp))]
        pcfg = self.cfg.get("power") or {}
        power_nets = self.match_nets(pcfg.get("patterns", POWER_PATTERNS),
                                     pcfg.get("netclasses", ["Power", "PA_Power"]))
        esd_table = []
        missing_esd = []
        for conn in connectors:
            cnets = {p.GetNetname() for p in conn.Pads() if p.GetNetname()}
            sig_nets = {n for n in cnets if not self._is_gnd(n) and n not in power_nets
                        and not is_no_connect(n)}
            if not sig_nets:
                continue
            best = None
            for d in tvs:
                for cp in conn.Pads():
                    n = cp.GetNetname()
                    if not n or n not in sig_nets:
                        continue
                    for dp in d.Pads():
                        if dp.GetNetname() != n:
                            continue
                        dist = self._pad_dist(cp, dp)
                        if best is None or dist < best[0]:
                            best = (dist, d.GetReference(), n)
            cref = conn.GetReference()
            cpos = conn.GetPosition()
            if best:
                chip = [(math.hypot(p["x"] - q["x"], p["y"] - q["y"]), q["ref"]) for p in self.pads for q in self.pads
                        if p["ref"] == best[1] and p["net"] == best[2] == q["net"] and re.match(r"(U|IC|M)\d", q["ref"].upper())]
                esd_table.append({"connector": cref, "tvs": best[1], "mm": round(best[0], 1),
                                  "chip_mm": round(min(chip)[0], 1) if chip else None})
                if chip and best[0] >= min(chip)[0]:
                    self.add("E01", "signal", "medium", "measured",
                             "ESD protection nearer to the chip than to the connector",
                             "%s: %s on %s is %.1f mm from the connector and %.1f mm from %s" % (
                                 cref, best[1], best[2], best[0], min(chip)[0], min(chip)[1]),
                             net=best[2], refs=[cref, best[1], min(chip)[1]],
                             at=[mm(cpos.x), mm(cpos.y)],
                             rec="Put the TVS at the connector with a short, wide return, and leave the longer trace to the chip.")
                tvs_fp = next(d for d in tvs if d.GetReference() == best[1])
                through = any(mm(p.GetDrillSize().x) > 0 for p in list(conn.Pads()) + list(tvs_fp.Pads())
                              if p.GetNetname() == best[2])
                if tvs_fp.GetLayer() != conn.GetLayer() and not through:
                    self.add("E03", "signal", "low", "measured",
                             "ESD protection on the other side from its connector",
                             "%s and %s are on opposite sides, so the surge path on %s needs a via" % (
                                 cref, best[1], best[2]),
                             net=best[2], refs=[cref, best[1]], at=[mm(cpos.x), mm(cpos.y)],
                             rec="Put the TVS on the connector's side and route connector, TVS, then circuit without a via.")
            elif sig_nets:
                esd_table.append({"connector": cref, "tvs": None, "mm": None})
                missing_esd.append((cref, sorted(sig_nets)[:5]))
        if missing_esd:
            self.add("E02", "signal", "info", "inferred",
                     "No ESD device detected on some connectors",
                     "%s" % "; ".join("%s (%s)" % (r, ", ".join(n)) for r, n in missing_esd[:8]),
                     refs=[r for r, _ in missing_esd[:8]],
                     rec="If any of these is user-accessible, add a TVS at the entry; confirm against the BOM.")
        self.metrics["esd"] = esd_table

    def _design_db_path(self):
        explicit = getattr(self.args, "design_db", None)
        if explicit:
            return explicit if os.path.exists(explicit) else None
        d = os.path.dirname(self.path)
        for _ in range(6):
            for rel in ("hardware/design/design-db.json", "design/design-db.json"):
                cand = os.path.join(d, rel)
                if os.path.exists(cand):
                    return self._db_covers_board(cand)
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
        return None

    def _db_covers_board(self, path):
        """Auto-detected DB only applies when a variant names this board file.

        The repo database describes the mainboard; running it against the
        keypad daughterboard would report every mainboard-only part as missing.
        An explicit --design-db bypasses this guard.
        """
        try:
            with open(path, encoding="utf-8") as fh:
                db = json.load(fh)
        except Exception:
            return path
        variants = db.get("variants") or {}
        names = {os.path.basename(v.get("pcb") or "") for v in variants.values() if v.get("pcb")}
        if names and os.path.basename(self.path) not in names:
            return None
        return path

    def check_design_db(self):
        """Semantic drift between hardware/design/design-db.json and the board.

        Compares component references and pad-to-net membership, not net names:
        a net renamed on the board is an alias, while the same DB net split
        across two board nets (or pads moved to another net) is a contract
        drift. Off-board/removed/keypad/daughterboard notes are filtered;
        mechanical, test-point, fiducial and logo references are expected to be
        absent from the database.
        """
        path = self._design_db_path()
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                db = json.load(fh)
        except Exception:
            return
        comps = {c["ref"]: c for c in (db.get("comps") or []) if c.get("ref")}
        nets = db.get("nets") or {}
        if not comps and not nets:
            return
        board_refs = {fp.GetReference() for fp in self.footprints}

        def offboard(comp):
            note = (comp.get("notes") or "").lower()
            return any(k in note for k in (
                "not in kicad", "off-board", "offboard", "removed", "intent",
                "dropped", "unresolved", "keypad", "display module",
                "daughterboard", "legacy",
            ))

        missing = sorted(r for r, c in comps.items()
                         if r not in board_refs and not offboard(c))
        mech = re.compile(r"^(H|MH|TP|FID|LOGO)\d", re.I)
        extra = sorted(r for r in board_refs if r not in comps and not mech.match(r))

        board_pad = {(p["ref"], p["num"]): p["net"] for p in self.pads}
        split = []
        alias = 0
        missing_pads = 0
        for net, pads in nets.items():
            present = []
            for item in pads:
                if "." not in item:
                    continue
                ref, num = item.split(".", 1)
                if (ref, num) in board_pad:
                    present.append((ref, num))
                else:
                    missing_pads += 1
            if len(present) < 2:
                continue
            bnets = {board_pad[k] for k in present}
            if len(bnets) > 1:
                split.append((net, sorted(bnets)[:4], len(present)))
            elif next(iter(bnets)) != net:
                alias += 1

        if missing:
            self.add("DB01", "database", "medium", "measured",
                     "Design database has components absent from the board",
                     "%d part(s): %s" % (len(missing), ", ".join(missing[:10])),
                     rec="Reconcile the design-db variant with the board (or note why the part is not fitted); the database is the intent, the board is the artifact.")
        if extra:
            self.add("DB02", "database", "medium", "measured",
                     "Board has components absent from the design database",
                     "%d part(s): %s" % (len(extra), ", ".join(extra[:10])),
                     rec="Add the parts to design-db (or confirm they are DNP/board-only); an untracked part escapes the netlist contract.")
        if split:
            worst = split[0]
            self.add("DB03", "database", "medium", "measured",
                     "Design-db net is split across board nets",
                     "%d net(s); e.g. %s -> %s (%d pads)" % (
                         len(split), worst[0], ", ".join(worst[1]), worst[2]),
                     net=worst[0],
                     rec="Decide which side is right, then merge the net or fix the database; split power/ground nets are the dangerous ones.")
        if alias:
            self.add("DB04", "database", "info", "measured",
                     "Net names differ between database and board",
                     "%d net(s) keep the same pad set under a different name (aliases, not errors)" % alias)
        self.metrics["design_db"] = {
            "path": path,
            "components_missing": missing[:20],
            "components_missing_count": len(missing),
            "components_extra": extra[:20],
            "components_extra_count": len(extra),
            "nets_split_count": len(split),
            "nets_split": [{"db_net": a, "board_nets": b, "pads": c} for a, b, c in split[:20]],
            "net_aliases": alias,
            "pads_missing_on_board": missing_pads,
        }

    def check_placement(self):
        """Placement heuristics: connector access, net span, thermal separation,
        footprint-in-keepout, and blocked test points.

        These are geometry checks on the user's placement, not an auto-placer.
        Connector access and thermal separation are practice, not standards;
        the keepout check is authoritative only for rule areas that declare
        footprints forbidden.
        """
        cfg = self.cfg.get("placement") or {}
        span_ratio = float(cfg.get("net_span_ratio", 0.6))
        size = self.size_mm or [0.0, 0.0]
        diag = math.hypot(size[0], size[1]) or 1.0

        def on_board(fp):
            if not self.edges:
                return True
            pos = fp.GetPosition()
            return self._point_in_edges(mm(pos.x), mm(pos.y), self.edges)

        far = []  # a question for the reader, reported as a measurement and not as a finding
        for fp in self.footprints if self.edges else []:
            if fp.GetReference().upper().startswith("J") and on_board(fp):
                x, y = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
                far.append((fp.GetReference(), round(min(point_seg_dist(x, y, *e) for e in self.edges), 1)))
        far.sort(key=lambda f: -f[1])

        # PL02: fast nets whose pads are spread over a large part of the board
        scfg = self.cfg.get("signal") or {}
        fast = self.match_nets((scfg.get("high_speed_patterns") or []) + (scfg.get("stub_patterns") or []), [])
        skip = [re.compile(p) for p in scfg.get("exclude_patterns") or []]
        by_net = defaultdict(list)
        for p in self.pads:
            if p["net"]:
                by_net[p["net"]].append(p)
        spread = []
        for net, pads in by_net.items():
            if net not in fast or net_hit(skip, net) or self._is_gnd(net):
                continue
            if self.edges:
                pads = [p for p in pads if self._point_in_edges(p["x"], p["y"], self.edges)]
            if len(pads) < 2:
                continue
            cls = (self.netclass.get(net) or {}).get("name")
            if cls in ("Power", "PA_Power", "RF"):
                continue
            if net.startswith("unconnected"):
                continue
            xs = [p["x"] for p in pads]
            ys = [p["y"] for p in pads]
            d = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
            if d > span_ratio * diag:
                spread.append((net, round(d, 1), len(pads)))
        if spread:
            spread.sort(key=lambda t: -t[1])
            self.add("PL02", "placement", "info", "measured",
                     "Fast nets span a large part of the board",
                     "%d net(s), e.g. %s (threshold %.0f mm)" % (
                         len(spread), ", ".join("%s %.0f mm/%d pads" % s for s in spread[:8]),
                         span_ratio * diag),
                     net=spread[0][0],
                     rec="Keep the parts of a fast interface together so its traces stay short.")

        # PL03: thermal separation of declared hot and sensitive parts
        # hot_refs is a list, or {"U5": 80} with the part's temperature in C
        hot_refs = cfg.get("hot_refs") or []
        temps = hot_refs if isinstance(hot_refs, dict) else {}

        def apart(ref):
            t = float(temps.get(ref, 60.0))
            return 7.62 if t <= 40 else 15.24 if t <= 60 else 38.1
        sens_refs = cfg.get("sensitive_refs") or []
        if hot_refs and sens_refs:
            def find(ref):
                fp = self.board.FindFootprintByReference(ref)
                if fp is None or not on_board(fp):
                    return None
                pos = fp.GetPosition()
                return (mm(pos.x), mm(pos.y), ref)
            hots = [p for p in (find(r) for r in hot_refs) if p]
            sens = [p for p in (find(r) for r in sens_refs) if p]
            if hots and sens:
                best = None
                for h in hots:
                    for s in sens:
                        d = math.hypot(h[0] - s[0], h[1] - s[1])
                        if best is None or d - apart(h[2]) < best[0] - apart(best[1]):
                            best = (d, h[2], s[2], h[0], h[1])
                if best and best[0] < apart(best[1]):
                    self.add("PL03", "placement", "medium" if best[1] in temps else "info", "measured",
                             "Hot and temperature-sensitive parts are close",
                             "%s and %s are %.1f mm apart; a source at %s wants %.1f mm" % (
                                 best[1], best[2], best[0], "%.0f C" % float(temps[best[1]]) if best[1] in temps
                                 else "60 C (assumed; give it in placement.hot_refs)", apart(best[1])),
                             refs=[best[1], best[2]], at=[best[3], best[4]],
                             rec="Separate them or cut an isolation slot between them, then check the sensitive part at the local temperature.")

        # PL04: footprint inside a rule area that forbids footprints
        blocked = []
        for ra in self.rule_areas:
            if not ra["forbid"].get("footprints"):
                continue
            for fp in self.footprints:
                pos = fp.GetPosition()
                x, y = mm(pos.x), mm(pos.y)
                if fp.GetReference() == ra.get("owner") or not self._point_in_edges(x, y, ra["outline"]):
                    continue
                if ra["layers"] and fp.GetLayer() not in ra["layers"]:
                    continue
                blocked.append((fp.GetReference(), ra["name"] or "unnamed rule area", x, y))
        if blocked:
            self.add("PL04", "placement", "high", "measured",
                     "Footprint inside a keepout that forbids footprints",
                     "%d part(s): %s" % (
                         len(blocked), "; ".join("%s in %s" % (r, n) for r, n, _, _ in blocked[:8])),
                     refs=[b[0] for b in blocked[:8]], at=[blocked[0][2], blocked[0][3]],
                     rec="Move the part out of the keepout or relax the rule deliberately; this is the rule area's own declaration.")

        # PL05: test points under or too close to another part on the same side
        tps = [fp for fp in self.footprints
               if fp.GetReference().upper().startswith(("TP", "TEST")) and on_board(fp)]
        if tps:
            blocked_tps, close_tps = [], []
            reach = self.th["probe_clearance_mm"]
            for tp in tps:
                pads = list(tp.Pads())
                if not pads:
                    continue
                boxes = []
                for pad in pads:
                    pb = pad.GetBoundingBox()
                    boxes.append((mm(pb.GetLeft()), mm(pb.GetTop()), mm(pb.GetRight()), mm(pb.GetBottom())))
                tbox = [min(b[0] for b in boxes), min(b[1] for b in boxes),
                        max(b[2] for b in boxes), max(b[3] for b in boxes)]
                side = tp.GetLayer()
                near_part = None
                for other in self.footprints:
                    oref = other.GetReference().upper()
                    if (other.GetReference() == tp.GetReference() or other.GetLayer() != side
                            or not on_board(other)
                            or oref.startswith(("TP", "TEST", "FID", "LOGO", "MH", "H"))):
                        continue
                    ob = other.GetBoundingBox()
                    obox = [mm(ob.GetLeft()), mm(ob.GetTop()), mm(ob.GetRight()), mm(ob.GetBottom())]
                    overlap = (min(tbox[2], obox[2]) > max(tbox[0], obox[0]) and
                               min(tbox[3], obox[3]) > max(tbox[1], obox[1]))
                    if overlap:
                        blocked_tps.append((tp.GetReference(), other.GetReference(), True))
                        break
                    gap = math.hypot(max(obox[0] - tbox[2], tbox[0] - obox[2], 0.0),
                                     max(obox[1] - tbox[3], tbox[1] - obox[3], 0.0))
                    if gap < reach:
                        near_part = min(near_part or (gap, oref), (gap, oref))
                else:
                    if near_part:
                        close_tps.append((tp.GetReference(), near_part[1], near_part[0]))
            if blocked_tps:
                self.add("PL05", "placement", "low", "inferred",
                         "Test point blocked by another part",
                         "%d TP(s): %s" % (
                             len(blocked_tps), "; ".join("%s/%s" % (t, o) for t, o, ov in blocked_tps[:8])),
                         refs=[b[0] for b in blocked_tps[:8]],
                         rec="Probe access matters: move the test point, or confirm the probe can still reach it.")
            if close_tps:
                close_tps.sort(key=lambda c: c[2])
                self.add("PL05", "placement", "info", "measured",
                         "Test points closer to a part than a fixture wants",
                         "%d of %d TP(s) within %.2f mm: %s" % (len(close_tps), len(tps), reach, ", ".join(
                             "%s to %s %.1f mm" % c for c in close_tps[:6])),
                         refs=[c[0] for c in close_tps[:6]],
                         rec="Matters for a bed-of-nails fixture only; hand probing is fine.")

        self.metrics["placement"] = {
            "connector_edge_distance_mm": far[:20],
            "spread_nets": spread[:20],
            "blocked_footprints": [{"ref": r, "area": n} for r, n, _, _ in blocked],
            "blocked_test_points": [{"tp": t, "part": o, "overlap": ov} for t, o, ov in blocked_tps] if tps else [],
        }

    def _courtyard_overlaps(self):
        """[(ref, ref, mm2)]: courtyard polygons in KiCad, boxes of the body outline in EasyEDA."""
        shapes = []
        for fp in self.footprints:
            back = fp.GetLayer() == B_CU
            layer = B_CRTYD if back else F_CRTYD
            if self.backend == "kicad":
                fp.BuildCourtyardCaches()
                poly = fp.GetCourtyard(layer)
                if not poly.OutlineCount():
                    continue
                bb = poly.BBox()
            else:
                items = [g for g in fp.GraphicalItems() if g.GetLayer() == layer]
                if not items:
                    continue
                poly, bb = None, items[0].GetBoundingBox()
                for g in items[1:]:
                    bb.Merge(g.GetBoundingBox())
            shapes.append((fp.GetReference(), back, poly,
                           [mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())]))
        out = []
        for i, (r1, s1, p1, b1) in enumerate(shapes):
            for r2, s2, p2, b2 in shapes[i + 1:]:
                w, h = min(b1[2], b2[2]) - max(b1[0], b2[0]), min(b1[3], b2[3]) - max(b1[1], b2[1])
                if s1 != s2 or w <= 0 or h <= 0:
                    continue
                area, limit = w * h, 2.0
                if p1 is not None:
                    common = pcbnew.SHAPE_POLY_SET(p1)
                    common.BooleanIntersection(p2)
                    area, limit = common.Area() / 1e12, 0.01
                if area > limit:
                    out.append((r1, r2, area))
        return out

    def _overlap_next_layer(self, segs, others):
        """{(other net, layer): length} where a track lies above or below another on the next copper layer.

        Next to each other in the copper order means that no plane is between them. Crossings do not count.
        """
        spans = defaultdict(list)
        for i, s in enumerate(segs):
            for o in others:
                a, b = self.layer_index.get(s["layer"]), self.layer_index.get(o["layer"])
                if o["net"] == s["net"] or a is None or b is None or abs(a - b) != 1:
                    continue
                span = parallel_span(seg_of(s), seg_of(o))
                if span and seg_seg_dist(seg_of(s), seg_of(o)) < (s["w"] + o["w"]) / 2.0:
                    spans[(o["net"], o["layer"], i)].append(span)
        total = defaultdict(float)
        for (net, layer, _), items in spans.items():
            end = float("-inf")
            for lo, hi in sorted(items):
                total[(net, layer)] += max(0.0, hi - max(lo, end))
                end = max(end, hi)
        return total

    def _audio_company(self, segs, others):
        """{other net: text} for nets that run beside or right above/below these tracks long enough to couple."""
        need, out = self.th["crosstalk_len_mm"], {}
        for (net, layer), r in coupled_runs(segs, others, lambda a, o: self.spacing_limit(a["layer"])).items():
            if r["len"] >= need:
                out[net] = "%s for %.1f mm at %.2f mm gap on %s" % (net, r["len"], r["gap"], self.layer_name.get(layer, "?"))
        for (net, layer), length in self._overlap_next_layer(segs, others).items():
            if length >= need:
                out[net] = "%s for %.1f mm on %s, with no ground between" % (net, length, self.layer_name.get(layer, "?"))
        return out

    def check_audio(self):
        cfg, power, sig = (self.cfg.get(k) or {} for k in ("audio", "power", "signal"))
        skip = [re.compile(p) for p in cfg.get("exclude_patterns") or []]

        def nets(key):
            found = self.match_nets(cfg.get(key) or [r"$^"])
            return {n for n in found if not net_hit(skip, n) and not self._is_gnd(n)}

        speakers = nets("speaker_patterns")
        inputs = nets("input_patterns") - speakers
        routed = defaultdict(list)
        for t in self.tracks:
            routed[t["net"]].append(t)
        self.metrics["audio_nets"] = {"speaker": sorted(n for n in speakers if n in routed),
                                      "input": sorted(n for n in inputs if n in routed)}
        rx = [re.compile(p) for p in power.get("patterns", POWER_PATTERNS)]
        quiet = {n for n in routed if not n or self._is_gnd(n) or net_hit(rx, n)}
        spk = [t for n in sorted(speakers) for t in routed.get(n, [])]
        others = [t for t in self.tracks if t["net"] not in quiet | speakers]
        worst = {True: {}, False: {}}
        for n in sorted(speakers):
            for other, text in self._audio_company(routed.get(n, []), others).items():
                worst[other in inputs].setdefault(n, []).append(text)
        for is_input, sev in ((True, "medium"), (False, "low")):
            for n, texts in sorted(worst[is_input].items()):
                self.add("A01", "audio", sev, "inferred",
                         "Speaker output runs beside %s" % ("an audio input" if is_input else "another signal"),
                         "%s and %s" % (n, "; ".join(sorted(texts)[:4])), net=n, at=[routed[n][0]["x1"], routed[n][0]["y1"]],
                         rec="A class D output switches all the time: move the tracks apart, put ground between them, "
                             "or cross at 90 degrees. Ignore this for a linear (class AB) amplifier.")
        thin = []
        for n in sorted({t["net"] for t in spk}):
            width = min(t["w"] for t in routed[n])
            if width < self.th["speaker_width_mm"] - 1e-6:
                ohm = sum(seg_len(t) / 1000.0 / (58.0 * t["w"] * self._copper_mm(t["layer"])) for t in routed[n])
                thin.append((-ohm, "%s %.2f mm wide, %.0f mm long, about %.0f mohm" % (
                    n, width, sum(seg_len(t) for t in routed[n]), ohm * 1000)))
        if thin:
            self.add("A02", "audio", "info", "measured", "Speaker tracks are thin", "; ".join(t for _, t in sorted(thin)[:8]),
                     rec="TI asks for 30 mil (0.76 mm) for amplifiers of about 6 W. For a smaller one, compare the "
                         "resistance of both legs together with the speaker's impedance (audio-design, speaker).")
        noisy = self.match_nets((power.get("switch_patterns") or []) or [r"$^"]) | self._rf_nets()
        clocks = [re.compile(p) for p in sig.get("clock_patterns") or []]   # G05 reports clocks
        noisy = {n for n in noisy - inputs - speakers if not net_hit(clocks, n) and not self._is_gnd(n)}
        radio = [n for n in self._rf_nets() if n in routed]
        for n in sorted(inputs):
            segs = routed.get(n)
            if not segs:
                continue
            hits = self._audio_company(segs, [t for t in self.tracks if t["net"] in noisy])
            at = [segs[0]["x1"], segs[0]["y1"]]
            if hits:
                self.add("A03", "audio", "medium", "inferred", "Audio input runs beside a switching or RF track",
                         "%s and %s" % (n, "; ".join(sorted(hits.values())[:4])), net=n, at=at,
                         rec="Keep the input short and away from switch nodes, coils and RF, or put ground between them.")
            length, quarter = sum(seg_len(t) for t in segs), self._wavelength_mm(segs[0]["layer"]) / 4.0
            if radio and length >= quarter:
                given = (self.cfg.get("rf") or {}).get("max_freq_mhz")
                self.add("A04", "audio", "low", "measured" if given else "inferred",
                         "Audio input is long enough to be an antenna",
                         "%s: %.0f mm of track; a quarter wave at %.0f MHz%s is %.0f mm" % (
                             n, length, self._rf_mhz(), "" if given else " (assumed)", quarter), net=n, at=at,
                         rec="Move the first amplifier to the microphone, or filter the radio signal at its input pin. "
                             "Set rf.max_freq_mhz to the transmitter's real frequency.")

    def check_manufacturing(self):
        th = self.th
        hits = Counter()
        examples = {}
        for fp in self.footprints:
            pads = list(fp.Pads())
            if not pads or fp.GetReference().upper().startswith(("TP", "H", "MH")):
                continue
            for g in fp.GraphicalItems():
                lay = g.GetLayer()
                if lay not in (F_SILKS, B_SILKS):
                    continue
                if lay == F_SILKS and fp.GetLayer() != F_CU:
                    continue
                if lay == B_SILKS and fp.GetLayer() != B_CU:
                    continue
                try:
                    gb = g.GetBoundingBox()
                except Exception:
                    continue
                gbox = [mm(gb.GetLeft()), mm(gb.GetTop()), mm(gb.GetRight()), mm(gb.GetBottom())]
                for p in pads:
                    pb = p.GetBoundingBox()
                    pbox = [mm(pb.GetLeft()), mm(pb.GetTop()), mm(pb.GetRight()), mm(pb.GetBottom())]
                    area = max(0.0, min(gbox[2], pbox[2]) - max(gbox[0], pbox[0])) * \
                           max(0.0, min(gbox[3], pbox[3]) - max(gbox[1], pbox[1]))
                    if area > th["silk_pad_overlap_mm2"]:
                        hits[fp.GetReference()] += 1
                        examples.setdefault(fp.GetReference(), (
                            p.GetNetname(), mm(p.GetPosition().x), mm(p.GetPosition().y)))
        if hits:
            refs = list(hits)
            x, y = examples[refs[0]][1], examples[refs[0]][2]
            self.add("M01", "manufacturing", "info", "inferred",
                     "Silkscreen overlaps exposed pads",
                     "%d footprint(s): %s" % (len(hits), ", ".join("%s x%d" % (r, hits[r]) for r in refs[:8])),
                     refs=refs[:8], at=[x, y],
                     rec="The fab clips legend within 0.15 mm of a pad. Check that no pin-1 or polarity mark gets lost.")

        overlaps = self._courtyard_overlaps()
        if overlaps:
            overlaps.sort(key=lambda o: -o[2])
            real = self.backend == "kicad"
            self.add("M02", "manufacturing", "low" if real else "info", "measured" if real else "inferred",
                     "Courtyards overlap" if real else "Body outline boxes overlap",
                     "%d pair(s), worst %s/%s (%.1f mm2)%s" % (
                         len(overlaps), overlaps[0][0], overlaps[0][1], overlaps[0][2],
                         "" if real else "; boxes overstate the real shapes"),
                     refs=[overlaps[0][0], overlaps[0][1]],
                     rec="Check that both parts can be placed and reworked." if real else
                         "Look at the parts in the editor before moving anything; this check uses bounding boxes.")

        tps = [fp.GetReference() for fp in self.footprints
               if fp.GetReference().upper().startswith("TP")]
        fids = [fp.GetReference() for fp in self.footprints
                if fp.GetReference().upper().startswith("FID")
                or "fiduc" in (fp.GetValue() or "").lower()
                or "fiduc" in str(fp.GetFPID().GetLibItemName()).lower()]
        if not tps:
            self.add("M03", "manufacturing", "info", "measured",
                     "No test points found",
                     "None of the %d footprints is named TP*; DFT/ICT access may be missing" % len(self.footprints),
                     rec="If the board needs in-circuit test, add test points (>= 0.035 inch, mask-free) on one side.")
        if not fids:
            self.add("M04", "manufacturing", "info", "measured",
                     "No fiducials found",
                     "No FID* footprint or fiducial value/libraries; pick-and-place alignment may rely on board features",
                     rec="Assembly houses often ask for three asymmetric fiducials; confirm with the EMS.")
        elif len(fids) < 3:
            self.add("M04", "manufacturing", "info", "measured",
                     "Fewer than three fiducials",
                     "%d fiducial(s): %s" % (len(fids), ", ".join(fids)),
                     refs=fids,
                     rec="Three per panel in an asymmetric pattern is the usual request; they may sit on the panel rails.")

    # -------------------------------------------------- return path, symmetry
    def _zone_nets_at(self, x, y, layer):
        out = set()
        for (net, l), polys in self.zone_net_polys.items():
            if l == layer and net not in out and any(p.Contains(_vec2(x, y)) for p in polys):
                out.add(net)
        return out

    def _reference_nets(self, x, y, layer):
        idx = self.layer_index.get(layer)
        if idx is None:
            return set()
        out = set()
        for i in (idx - 1, idx + 1):
            if 0 <= i < len(self.copper_layers):
                out |= self._zone_nets_at(x, y, self.copper_layers[i])
        return out

    def check_return_path(self):
        """G11 reference change, G12 plane margin, G13 pair symmetry, G14 serpentine."""
        th = self.th
        cfg = self.cfg.get("signal") or {}
        skip = [re.compile(p) for p in cfg.get("exclude_patterns") or []]
        pairs = self.metrics.get("diff_pairs") or []
        nets = {n for n in self.match_nets(cfg.get("high_speed_patterns", []), [])
                if not net_hit(skip, n) and not self._is_gnd(n)} | {n for p in pairs for n in p}
        by_net = defaultdict(list)
        for t in self.tracks:
            if t["net"] in nets or t["net"] in self._rf_nets():
                by_net[t["net"]].append(t)
        known = not self._planes_unknown()

        cap_nets = defaultdict(list)
        for p in self.pads:
            if p["ref"].upper().startswith("C") and p["net"]:
                cap_nets[p["ref"]].append(p)
        caps = [({p["net"] for p in ps}, ps) for ps in cap_nets.values()]

        if known:
            for net in sorted(nets):
                for v in (v for v in self.vias if v["net"] == net):
                    refs = {}
                    for t in by_net.get(net, []):
                        for (ax, ay), (bx, by) in (((t["x1"], t["y1"]), (t["x2"], t["y2"])),
                                                   ((t["x2"], t["y2"]), (t["x1"], t["y1"]))):
                            length = seg_len(t)
                            if length < 1.0 or math.hypot(ax - v["x"], ay - v["y"]) > v["dia"] / 2.0:
                                continue
                            f = min(1.5, length) / length
                            got = self._reference_nets(ax + (bx - ax) * f, ay + (by - ay) * f, t["layer"])
                            refs[t["layer"]] = refs.get(t["layer"], set()) | got
                    seen = [(l, r) for l, r in refs.items() if r]
                    if len(seen) < 2 or set.intersection(*[r for _, r in seen]):
                        continue
                    (la, ra), (lb, rb) = seen[0], seen[1]
                    near = any(ns & ra and ns & rb and min(math.hypot(p["x"] - v["x"], p["y"] - v["y"])
                                                           for p in ps) <= th["reference_cap_mm"]
                               for ns, ps in caps)
                    if not near:
                        self.add("G11", "signal", "medium", "measured",
                                 "Reference plane changes net at a layer change",
                                 "%s: %s runs over %s, %s runs over %s, no capacitor between those nets within %.0f mm" % (
                                     net, self.layer_name.get(la, "?"), "/".join(sorted(ra)),
                                     self.layer_name.get(lb, "?"), "/".join(sorted(rb)), th["reference_cap_mm"]),
                                 net=net, at=[v["x"], v["y"]],
                                 rec="A GND via alone cannot carry this return. Keep both layers on the same reference "
                                     "net, or put a 10 to 100 nF capacitor between the two nets beside the via.")
                        break

            thin = defaultdict(list)
            for net, segs in sorted(by_net.items()):
                inside = lost = 0
                at = None
                for t in segs:
                    length = seg_len(t)
                    if length < 0.5:
                        continue
                    ux, uy = (t["x2"] - t["x1"]) / length, (t["y2"] - t["y1"]) / length
                    off = t["w"] / 2.0 + th["plane_margin_mm"]
                    idx = self.layer_index.get(t["layer"], 0)
                    for k in range(int(length) + 1):
                        x, y = t["x1"] + ux * min(k + 0.5, length), t["y1"] + uy * min(k + 0.5, length)
                        adj = [self.copper_layers[i] for i in (idx - 1, idx + 1)
                               if 0 <= i < len(self.copper_layers)]
                        ref = next((l for l in adj if self._gnd_under(x, y, l)), None)
                        if ref is None or self._near_pad_or_via(x, y, 1.5):
                            continue
                        inside += 1
                        if any(not self._gnd_under(px, py, ref) and not self._near_pad_or_via(px, py, 1.0)
                               for px, py in ((x - uy * off, y + ux * off), (x + uy * off, y - ux * off))):
                            lost += 1
                            at = at or (x, y, t["layer"])
                if lost >= 5 and lost >= 0.25 * inside:
                    thin[at[2]].append((net, lost, inside, at))
            for layer, items in sorted(thin.items()):
                items.sort(key=lambda i: -i[1])
                self.add("G12", "signal", "low", "measured",
                         "Ground plane ends close beside a fast trace",
                         "%s: %s" % (self.layer_name.get(layer, "?"), ", ".join(
                             "%s along %d of the %d mm it has over GND" % (n, a, b) for n, a, b, _ in items[:6])),
                         net=items[0][0], layer=self.layer_name.get(layer), at=list(items[0][3][:2]),
                         rec="Keep fast traces 90 mil (2.29 mm) inside the plane edge or slot.")

        for a, b in pairs:
            sa, sb = by_net.get(a, []), by_net.get(b, [])
            if not sa or not sb:
                continue
            va, vb = (sum(1 for v in self.vias if v["net"] == n) for n in (a, b))
            la, lb = (sorted({self.layer_name.get(t["layer"], "?") for t in x}) for x in (sa, sb))
            if va != vb or la != lb:
                self.add("G13", "signal", "low", "measured",
                         "Differential pair is not symmetric",
                         "%s: %d via(s) on %s; %s: %d via(s) on %s" % (
                             a, va, "/".join(la), b, vb, "/".join(lb)),
                         net=a, at=[sa[0]["x1"], sa[0]["y1"]],
                         rec="Give both legs the same layers and the same vias, side by side; an extra via on one leg "
                             "turns part of the signal into common mode.")

        for net, segs in sorted(by_net.items()):
            tight, gap_min, at = 0.0, None, None
            for i, a in enumerate(segs):
                for b in segs[i + 1:]:
                    if a["layer"] != b["layer"] or a["class"] == "PCB_ARC" or b["class"] == "PCB_ARC":
                        continue
                    ov = parallel_overlap(seg_of(a), seg_of(b))
                    if ov < max(1.0, 3 * a["w"]):
                        continue
                    gap = seg_seg_dist(seg_of(a), seg_of(b)) - (a["w"] + b["w"]) / 2.0
                    if 0 < gap < self.spacing_limit(a["layer"]) - 0.01:
                        tight += ov
                        if gap_min is None or gap < gap_min:
                            gap_min, at = gap, [a["x1"], a["y1"]]
            if tight >= 5.0:
                self.add("G14", "signal", "low", "measured",
                         "Trace folds back too close to itself",
                         "%s: %.1f mm runs beside its own copper at %.2f mm; want %.2f mm" % (
                             net, tight, gap_min, self.spacing_limit(segs[0]["layer"])),
                         net=net, at=at,
                         rec="Open the serpentine: tight folds couple into each other and the tuned length is not the "
                             "delay you get. DRC skips this because it is one net.")

    # -------------------------------------------------------------- assembly
    @staticmethod
    def _in_pad(p, x, y):
        if p.get("obj") is not None:
            return bool(p["obj"].HitTest(_vec2(x, y)))
        b = p["bbox"]
        return b[0] <= x <= b[2] and b[1] <= y <= b[3]

    @staticmethod
    def _pad_corners(p):
        a = math.radians(p.get("angle", 0.0))
        ca, sa, w, h = math.cos(a), math.sin(a), p["w"] / 2.0, p["h"] / 2.0
        return [(p["x"] + dx * ca + dy * sa, p["y"] - dx * sa + dy * ca)
                for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h))]

    def _point_pad_dist(self, p, x, y):
        """Distance from a point to the pad's rectangle, 0 inside it."""
        if self._in_pad(p, x, y):
            return 0.0
        c = self._pad_corners(p)
        return min(point_seg_dist(x, y, *(a + b)) for a, b in zip(c, c[1:] + c[:1]))

    def _pad_buried(self, p, layer, out=0.12, partner=None):
        """Share of the pad's border that touches same-net pour: ~1 is a solid
        connection, spokes give much less, 0 is no pour. The edge that faces the
        part's other pad (partner) is left out: clearance keeps the pour away there."""
        polys = self.zone_net_polys.get((p["net"], layer))
        if not polys:
            return 0.0
        a = math.radians(p.get("angle", 0.0))
        ca, sa = math.cos(a), math.sin(a)
        w, h = p["w"] / 2.0 + out, p["h"] / 2.0 + out
        n, hits = 8, 0
        ring = []
        for i in range(n):
            f = -1 + (2 * i + 1) / float(n)
            ring += [(f * w, -h), (f * w, h), (-w, f * h), (w, f * h)]
        ring = [(dx * ca + dy * sa, -dx * sa + dy * ca) for dx, dy in ring]
        if partner:
            ux, uy = partner["x"] - p["x"], partner["y"] - p["y"]
            most = max(dx * ux + dy * uy for dx, dy in ring)
            ring = [(dx, dy) for dx, dy in ring if dx * ux + dy * uy < 0.9 * most]
        for dx, dy in ring:
            x, y = p["x"] + dx, p["y"] + dy
            hits += any(q.Contains(_vec2(x, y)) for q in polys)
        return hits / float(len(ring))

    def check_assembly(self):
        """Soldering, probing and hardware: M05-M09, M11, P09 and P10."""
        th = self.th
        by_ref = defaultdict(list)
        for p in self.pads:
            by_ref[p["ref"]].append(p)
        outer = {self.copper_layers[0], self.copper_layers[-1]}

        # M05 small two-pad parts with one side sunk in copper
        uneven = []
        for ref, pads in by_ref.items():
            if len(pads) != 2 or not re.match(r"(R|C|L|D|FB)\d", ref.upper()):
                continue
            if any(p["drill"] > 0 or p["w"] * p["h"] > 1.6 for p in pads):
                continue
            layer = next((l for l in pads[0]["layers"] if l in outer), None)
            a, b = (self._pad_buried(p, layer, partner=q) for p, q in (pads, pads[::-1]))
            pitch = math.hypot(pads[0]["x"] - pads[1]["x"], pads[0]["y"] - pads[1]["y"])
            if max(a, b) >= 0.9 and min(a, b) < 0.5 and pitch < 1.75:  # 0805 pads sit 1.8 mm apart or more
                uneven.append((pitch, ref, pads[0]))
        if uneven:
            uneven.sort(key=lambda u: u[0])
            pitch, _, p = uneven[0]
            self.add("M05", "manufacturing", "low" if pitch < 1.25 else "info", "measured",
                     "Small parts with one pad solid in a pour",
                     "%d part(s) of size 0603 or smaller: %s" % (len(uneven), ", ".join(r for _, r, _ in uneven[:12])),
                     refs=[r for _, r, _ in uneven[:12]], at=[p["x"], p["y"]],
                     rec="The buried pad heats later, which can lift the smallest parts; use thermal relief there unless "
                         "the pad carries real current or RF.")

        # M06 plated component holes with no relief
        solid = []
        carrying = {r["net"] for r in self.metrics.get("power_nets") or [] if (r.get("expected_a") or 0) >= 1.0}
        for p in self.pads:
            if p["drill"] < 0.6 or p.get("npth") or not p["net"] or re.match(r"(H|MH|TP)\d", p["ref"].upper()):
                continue
            if p["net"] in carrying:
                continue
            if any(self._pad_buried(p, l) >= 0.95 for l in self.copper_layers):
                solid.append(p)
        if solid:
            refs = sorted({p["ref"] for p in solid})
            self.add("M06", "manufacturing", "low", "measured",
                     "Through-hole pins without thermal relief",
                     "%d pin(s) join a pour solidly: %s" % (len(solid), ", ".join(refs[:10])),
                     net=solid[0]["net"], refs=refs[:10], at=[solid[0]["x"], solid[0]["y"]],
                     rec="The plane pulls the heat away and the joint stays cold; use spokes, usually four, except on "
                         "high-current pins.")

        # M07 test points
        tps = [p for ref, pads in by_ref.items() if ref.upper().startswith("TP") for p in pads]
        small = [p for p in tps if min(p["w"], p["h"]) < th["test_point_good_mm"] - 0.005]
        if small:
            tiny = [p for p in small if min(p["w"], p["h"]) < th[
                "test_point_mm" if self.copper_layers[0] not in p["layers"] else "test_point_top_mm"] - 0.005]
            small = tiny or small
            self.add("M07", "manufacturing", "low" if tiny else "info", "measured",
                     "Test points smaller than a fixture probe wants",
                     "%d of %d under %s mm: %s" % (len(small), len(tps),
                                                   "%.2f (bottom) or %.2f (top)" % (th["test_point_mm"], th["test_point_top_mm"])
                                                   if tiny else "the preferred %.2f" % th["test_point_good_mm"], ", ".join(
                         "%s %.2f mm" % (p["ref"], min(p["w"], p["h"])) for p in small[:8])),
                     refs=sorted({p["ref"] for p in small})[:8], at=[small[0]["x"], small[0]["y"]],
                     rec="For a bed-of-nails test use 1.27 mm pads on one side, clear of mask and legend.")

        # M08 copper under a screw head. Mounting holes often have no reference,
        # so a footprint that is nothing but one large hole counts as well.
        holes = []
        for fp in self.footprints:
            ref = fp.GetReference()
            pads = list(fp.Pads())
            big = [p for p in pads if mm(p.GetDrillSize().x) >= 2.0]
            if big and (re.match(r"(H|MH|MK|HOLE|SCREW)\d*$", ref.upper())
                        or len(pads) == len(big) == 1 or re.search(r"mounting.?hole", self._fp_text(fp), re.I)):
                for p in big:
                    holes.append((ref if ref and "*" not in ref else "hole", p.GetNetname(),
                                  mm(p.GetPosition().x), mm(p.GetPosition().y), mm(p.GetDrillSize().x)))
        worst = {}
        for ref, own, x, y, drill in holes:
            head = _screw_head_mm(drill) / 2.0 + th["screw_clearance_mm"]
            near = [(t["net"], point_seg_dist(x, y, *seg_of(t)) - t["w"] / 2.0, "")
                    for t in self.tracks if t["layer"] in outer]
            near += [(p["net"], self._point_pad_dist(p, x, y), " (%s pad %s)" % (p["ref"], p["num"]))
                     for p in self.pads if p["net"] and set(p["layers"]) & outer]
            for net, d, what in near:
                key = (round(x, 2), round(y, 2), net)
                if net and net != own and not is_no_connect(net) and not self._is_gnd(net) and d < head and (key not in worst or d < worst[key][3]):
                    worst[key] = (ref, net, what, d, head, x, y)
        if worst:
            items = sorted(worst.values(), key=lambda u: u[3])
            pads_hit = any(i[2] for i in items)
            self.add("M08", "manufacturing", "medium", "inferred",
                     "Copper closer than %g mm to a screw head" % th["screw_clearance_mm"]
                     if all(i[3] >= i[4] - th["screw_clearance_mm"] for i in items) else
                     "Bare pads or tracks under a screw head" if pads_hit else "Track runs under a screw head",
                     "; ".join("%s at (%.1f, %.1f): %s%s %.1f mm from the centre; screw head plus 0.5 mm reaches %.1f mm" % (
                         r, x, y, n, w, d, h) for r, n, w, d, h, x, y in items[:5]),
                     net=items[0][1], refs=sorted({i[0] for i in items if i[0] != "hole"}), at=[items[0][5], items[0][6]],
                     rec="A metal head or washer can short pads, and solder mask is not insulation. Move the copper "
                         "clear, or call for nylon hardware; check the real screw size.")

        # M09 open vias in solder pads, P09 exposed pads without vias
        exposed = {}
        for ref, pads in by_ref.items():
            smd = [p for p in pads if p["drill"] == 0 and p["net"]]
            if re.match(r"(U|Q|M|IC)\d", ref.upper()) and len(smd) >= 4:
                areas = sorted(p["w"] * p["h"] for p in smd)
                if areas[-1] >= 4 * areas[len(areas) // 2]:
                    exposed[ref] = max(smd, key=lambda p: p["w"] * p["h"])
        in_pad = []
        for v in self.vias:
            if v.get("sealed"):
                continue
            for p in self.pads:
                b = p["bbox"]
                if (p["net"] != v["net"] or p["drill"] > 0 or p["w"] * p["h"] > 4.0
                        or not (b[0] <= v["x"] <= b[2] and b[1] <= v["y"] <= b[3])
                        or p["ref"].upper().startswith(("TP", "FID"))
                        or (p["ref"] in exposed and p["num"] == exposed[p["ref"]]["num"])):
                    continue
                if self._in_pad(p, v["x"], v["y"]):
                    in_pad.append((p["ref"], v))
                    break
        if in_pad:
            refs = sorted({r for r, _ in in_pad})
            self.add("M09", "manufacturing", "medium", "measured",
                     "Vias inside solder pads",
                     "%d via(s) in the pads of %s" % (len(in_pad), ", ".join(refs[:12])),
                     net=in_pad[0][1]["net"], refs=refs[:12], at=[in_pad[0][1]["x"], in_pad[0][1]["y"]],
                     rec="An open via drinks the solder. Order filled and capped vias (say so in the fab notes) or move "
                         "them out of the pad.")
        bare = []
        for ref, ep in exposed.items():
            pads = by_ref[ref]
            if ep["w"] * ep["h"] < 2.0:
                continue
            b = ep["bbox"]
            inside = [v for v in self.vias if v["net"] == ep["net"]
                      and b[0] <= v["x"] <= b[2] and b[1] <= v["y"] <= b[3]]
            inside += [p for p in pads if p["drill"] > 0 and p["net"] == ep["net"]
                       and b[0] <= p["x"] <= b[2] and b[1] <= p["y"] <= b[3]]
            if not inside:
                bare.append((ref, ep))
        if bare:
            declared = {t.split("=")[0] for t in self.args.thermal or []} | set((self.cfg.get("placement") or {}).get("hot_refs") or [])
            bare.sort(key=lambda b: b[0] not in declared)
            self.add("P09", "power", "medium" if bare[0][0] in declared else "info", "measured",
                     "Exposed pad without vias to a plane",
                     "; ".join("%s pad %s (%s, %.1f x %.1f mm)" % (r, p["num"], p["net"], p["w"], p["h"])
                               for r, p in bare[:8]),
                     net=bare[0][1]["net"], refs=[r for r, _ in bare[:8]], at=[bare[0][1]["x"], bare[0][1]["y"]],
                     rec="Follow the data sheet's land pattern: the pad is the main heat path and often the ground, but not "
                         "every part needs vias there.")

        # M11 identification text
        texts = self.board_texts
        if not any(re.search(r"\b(rev|ver|v)[ ._-]?[0-9a-z]", t, re.I) or re.search(r"20\d\d", t) for t in texts):
            self.add("M11", "manufacturing", "info", "measured",
                     "No revision text on the board",
                     "%d board text(s) on copper or silkscreen, none looks like a revision or date" % len(texts),
                     rec="Print the board name and revision so two versions cannot be mixed up on the bench.")

        # P10 feedback beside the switching node
        cfg = self.cfg.get("power") or {}
        fb = self.match_nets(cfg.get("feedback_patterns") or [r"$^"], [])
        sw = self.match_nets(cfg.get("switch_patterns") or [r"$^"], [])
        runs = coupled_runs([t for t in self.tracks if t["net"] in fb],
                            [t for t in self.tracks if t["net"] in sw], lambda a, o: 1.0)
        close = {}
        for (other, layer), r in runs.items():
            if r["len"] >= 1.0:
                close[(other, layer)] = r
        for t in (t for t in self.tracks if t["net"] in fb):
            n = max(1, int(seg_len(t) / 0.5))
            for i in range(n + 1):
                x = t["x1"] + (t["x2"] - t["x1"]) * i / n
                y = t["y1"] + (t["y2"] - t["y1"]) * i / n
                for net in sw:
                    for l in self.copper_layers:
                        if any(q.Contains(_vec2(x, y)) for q in self.zone_net_polys.get((net, l), [])):
                            close.setdefault((net, t["layer"]), {"len": 0.0, "gap": 0.0, "at": [x, y]})["len"] += 0.5
        for (net, layer), r in sorted(close.items(), key=lambda kv: -kv[1]["len"])[:3]:
            self.add("P10", "power", "medium", "inferred",
                     "Feedback trace runs beside or under the switching node",
                     "%.1f mm next to %s, %.2f mm away, on %s" % (
                         r["len"], net, r["gap"], self.layer_name.get(layer, "?")),
                     net=net, layer=self.layer_name.get(layer), at=r["at"],
                     rec="Route feedback away from the inductor and switch copper, and take it from the output capacitor.")

    def _copper_area_cm2(self, x, y, net, layer, half_mm):
        """Sampled same-net copper area in a square around a point, on one layer (cm2)."""
        polys = self.zone_net_polys.get((net, layer), [])
        boxes = [p["bbox"] for p in self.pads if p["net"] == net and layer in p["layers"]]
        n = 60
        step = half_mm / n
        hits = 0
        for ix in range(-n, n):
            for iy in range(-n, n):
                px, py = x + (ix + 0.5) * step, y + (iy + 0.5) * step
                if (any(poly.Contains(_vec2(px, py)) for poly in polys)
                        or any(b[0] <= px <= b[2] and b[1] <= py <= b[3] for b in boxes)):
                    hits += 1
        return hits * step * step / 100.0

    def check_thermal(self):
        """Copper-area thermal estimate; P and theta_JC come from the datasheet.

        TI AN-2020 (SNVA419C) eq. 10: board area in cm2 = 500 / (dT/P - theta_JC),
        for natural convection at 10 W/m2K with copper on BOTH faces, so the
        mean of the two faces is compared with it. Copper counts inside a square
        of four times that area, since the formula assumes it lies around the part.
        """
        specs = self.args.thermal or []
        if not specs:
            return
        table = []
        for spec in specs:
            if "=" not in spec:
                continue
            ref, vals = spec.split("=", 1)
            parts = vals.split(":")
            try:
                power = float(parts[0])
            except ValueError:
                self.add("P05", "power", "info", "inferred",
                         "Thermal input could not be parsed",
                         "%s: expected REF=P[:theta_jc[:delta_t]]" % spec,
                         rec="Example: --thermal U17=5:2:40")
                continue
            theta_jc = float(parts[1]) if len(parts) > 1 and parts[1] else 0.0
            delta_t = float(parts[2]) if len(parts) > 2 and parts[2] else 40.0
            fp = self.board.FindFootprintByReference(ref)
            if fp is None:
                self.add("P05", "power", "info", "measured",
                         "Thermal check referenced a missing footprint",
                         "%s is not on this board" % ref)
                continue
            x, y = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
            pads = sorted(((p["w"] * p["h"], p["net"]) for p in self.pads if p["ref"] == ref and p["net"]), reverse=True)
            nets = sorted({n for _, n in pads if not is_no_connect(n)})
            heat_pad = bool(pads) and (len(nets) == 1 or pads[0][0] >= 1.5 * pads[len(pads) // 2][0])
            if heat_pad:
                nets = [pads[0][1]]
            net = nets[0] if nets else None
            denom = (delta_t / power - theta_jc) if power > 0 else None
            required = (500.0 / denom) if (denom is not None and denom > 0) else None
            area = 0.0
            if nets and required:
                half = math.sqrt(required * 100.0)
                area, net = max((sum(self._copper_area_cm2(x, y, n, layer, half) for layer in (F_CU, B_CU)) / 2.0, n)
                                for n in nets)
            rise = power * (500.0 / area + theta_jc) if area > 0 else None
            verdict = "ok"
            if required is None:
                verdict = "needs-heatsink"
                self.add("P05", "power", "medium", "inferred",
                         "Board copper alone cannot meet the thermal rise",
                         "%s: %.2f W with theta_JC %.1f C/W leaves no board-only budget for %.0f C rise" % (
                             ref, power, theta_jc, delta_t),
                         refs=[ref], at=[x, y],
                         rec="A heatsink, airflow or a bigger package is required; confirm with the datasheet thermal data.")
            elif area < required:
                verdict = "short"
                self.add("P05", "power", "high" if heat_pad and (rise is None or rise > 2 * delta_t) else "medium", "inferred",
                         "Thermal copper area below the AN-2020 estimate",
                         "%s: %.1f cm2 of %s copper per face vs %.1f cm2 on both faces; at %.2f W that is about %s C rise, "
                         "allowed %.0f C%s" % (
                             ref, area, net or "no-net", required, power,
                             "%.0f" % rise if rise and rise <= 200 else "over 200", delta_t,
                             "" if heat_pad else "; no pad is larger than the rest, so the net with most copper was taken "
                                                 "as the heat path"),
                         refs=[ref], at=[x, y],
                         rec="Spread copper, add thermal vias to the other face, or check the data sheet's theta_JA. "
                             "The estimate ignores inner planes, airflow and heat through the leads.")
            table.append({
                "ref": ref, "net": net, "heat_pad": heat_pad, "power_w": power, "theta_jc": theta_jc, "delta_t_c": delta_t,
                "required_cm2": round(required, 2) if required else None,
                "copper_cm2": round(area, 2), "rise_c": round(rise, 1) if rise else None, "verdict": verdict,
            })
        self.metrics["thermal"] = table

    # ---------------------------------------------------------- connectivity
    def check_open_nets(self, report=True):
        """Pads of one net that no copper in the file joins; stands in where no DRC ran.

        Pads, vias, tracks and islands of filled pour that touch on a shared layer
        form one group; a net needs all its pads in a single group. Pads count as
        rectangles, so a rare open at the corner of a round pad can be missed.
        """
        copper = self.copper_layers
        nodes, unfilled = defaultdict(list), set()
        for p in self.pads:
            layers = {l for l in p["layers"] if l in copper}
            if p["net"] and layers and not p.get("npth") and not is_no_connect(p["net"]):
                c = self._pad_corners(p)
                nodes[p["net"]].append(("pad", p, layers, _box(c, 0)))
        wanted = {n for n, found in nodes.items() if len(found) > 1}
        for v in self.vias:
            if v["net"] in wanted:
                ends = sorted((copper.index(v["top"]), copper.index(v["bottom"])))
                nodes[v["net"]].append(("wire", (v["x"], v["y"], v["x"], v["y"], v["dia"] / 2.0),
                                        set(copper[ends[0]:ends[1] + 1]), _box([(v["x"], v["y"])], v["dia"] / 2.0)))
        wires = [(t["net"], t["layer"], seg_of(t) + (t["w"] / 2.0,)) for t in self.tracks if t["net"] in wanted]
        for z in self.zones:
            if z["is_rule"] or z["net"] not in wanted:
                continue
            if not z["filled"]:
                unfilled.add(z["net"])
            for layer, poly in z["filled"].items():
                grow = getattr(poly, "grow_mm", 0.0)
                for i in range(poly.OutlineCount()):
                    rings = [poly.Outline(i)] + [poly.Hole(i, h) for h in range(poly.HoleCount(i))]
                    rings = [[(r.CPoint(k).x, r.CPoint(k).y) for k in range(r.PointCount())] for r in rings]
                    if len(rings[0]) < 3:
                        continue
                    island = easyeda_loader.SimplePoly([(rings[0], rings[1:])], grow)
                    edge = [(mm(x), mm(y)) for x, y in rings[0]]
                    nodes[z["net"]].append(("isle", (island, edge), {layer}, _box(edge, grow)))
                for x1, y1, x2, y2, half in getattr(poly, "_strokes", ()):  # thermal spokes
                    wires.append((z["net"], layer, (mm(x1), mm(y1), mm(x2), mm(y2), mm(half))))
        for net, layer, w in wires:
            nodes[net].append(("wire", w, {layer}, _box([w[:2], w[2:4]], w[4])))

        rows = []
        for net in sorted(wanted - unfilled):
            items = sorted(nodes[net], key=lambda n: n[3][0])
            root = list(range(len(items)))

            def top(i):
                while root[i] != i:
                    root[i] = root[root[i]]
                    i = root[i]
                return i
            for i, a in enumerate(items):
                for j in range(i + 1, len(items)):
                    b = items[j]
                    if b[3][0] > a[3][2] + 0.001:
                        break
                    if (b[3][1] <= a[3][3] + 0.001 and a[3][1] <= b[3][3] + 0.001 and a[2] & b[2]
                            and top(i) != top(j) and self._joined(a, b)):
                        root[top(i)] = top(j)
            groups = defaultdict(list)
            for i, item in enumerate(items):
                if item[0] == "pad":
                    groups[top(i)].append(item[1])
            if len(groups) > 1:
                cut = min(groups.values(), key=len)[0]
                rows.append({"net": net, "missing": len(groups) - 1, "pad": "%s-%s" % (cut["ref"], cut["num"]),
                             "at": [round(cut["x"], 2), round(cut["y"], 2)]})
        rows.sort(key=lambda r: (-r["missing"], r["net"]))
        self.metrics["open_nets"] = {"nets": rows, "judged": len(wanted - unfilled), "unfilled": sorted(unfilled)}
        if rows and report:
            self.add("S15", "structure", "high", "measured", "Nets with pads that no copper joins",
                     "%d connection(s) missing in %d of %d net(s): %s" % (
                         sum(r["missing"] for r in rows), len(rows), len(wanted - unfilled),
                         ", ".join("%s (%d, e.g. %s)" % (r["net"], r["missing"], r["pad"]) for r in rows[:8])),
                     net=rows[0]["net"], at=rows[0]["at"],
                     rec="Route them, or run the DRC of the editor, which decides. No DRC ran here; this is the skill's own check.")

    def _joined(self, a, b):
        """True when two pieces of copper of one net touch; the layers already match."""
        if b[0] == "isle" or (b[0] == "pad" and a[0] == "wire"):
            a, b = b, a
        if a[0] == "isle":
            hit = lambda isle, pts: any(isle[1][0].Contains(easyeda_loader.Vec2(easyeda_loader.iu(x), easyeda_loader.iu(y)))
                                        for x, y in pts)
            return hit(a, self._probe(b)) or (b[0] == "isle" and hit(b, self._probe(a)))
        if a[0] == "wire":
            return seg_seg_dist(a[1][:4], b[1][:4]) <= a[1][4] + b[1][4] + 0.001
        p, c = a[1], self._pad_corners(a[1])
        sides = [q + r for q, r in zip(c, c[1:] + c[:1])]
        if b[0] == "wire":
            return (self._in_pad(p, *b[1][:2]) or self._in_pad(p, *b[1][2:4])
                    or min(seg_seg_dist(b[1][:4], e) for e in sides) <= b[1][4] + 0.001)
        d = self._pad_corners(b[1])
        return (self._in_pad(p, *d[0]) or self._in_pad(b[1], *c[0])
                or min(seg_seg_dist(e, q + r) for e in sides for q, r in zip(d, d[1:] + d[:1])) <= 0.001)

    def _probe(self, node):
        """Points on a piece of copper, close enough together to hit a thermal spoke."""
        kind, body = node[:2]
        if kind == "isle":
            return body[1]
        if kind == "pad":
            c = self._pad_corners(body)
            nx, ny = (min(40, max(2, int(body[k] / 0.08) + 1)) for k in ("w", "h"))
            ux, uy = ((c[1][0] - c[0][0]) / nx, (c[1][1] - c[0][1]) / nx), ((c[3][0] - c[0][0]) / ny, (c[3][1] - c[0][1]) / ny)
            return [(c[0][0] + i * ux[0] + j * uy[0], c[0][1] + i * ux[1] + j * uy[1])
                    for i in range(nx + 1) for j in range(ny + 1)]
        x1, y1, x2, y2, r = body
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / 0.2))
        pts = [(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n) for i in range(n + 1)]
        return pts + [(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4))
                      for x, y in ((x1, y1), (x2, y2)) for k in range(8)]

    # ----------------------------------------------------------------- drc
    def run_drc(self):
        if self.args.no_drc:
            return None
        drc_enabled = (self.cfg.get("drc") or {}).get("enabled", True)
        if not drc_enabled and not self.args.drc:
            return None
        if self.backend.startswith("easyeda"):
            res, code, message = easyeda_loader.run_easyeda_drc(self.project_dir, getattr(self.args, "easyeda_cli", None))
            if code:
                self.add(code, "drc", "info", "measured", "EasyEDA live DRC skipped", message,
                         rec="Open the project in EasyEDA Pro and run again, or run Design > Check DRC in the editor.")
                return None
            return self.import_easyeda_drc(res)
        cli = (
            self.args.kicad_cli
            or shutil.which("kicad-cli")
            or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
        )
        if not os.path.exists(cli):
            self.add("D00", "drc", "info", "measured",
                     "kicad-cli not found; DRC skipped",
                     "looked for %s" % cli,
                     rec="Pass --kicad-cli PATH or install KiCad.")
            return None
        # kicad-cli rewrites .kicad_prl next to the board, so it gets a stand-in folder.
        tmp = tempfile.mkdtemp(prefix="pcb_judge_drc_")
        out = os.path.join(tmp, "drc.json")
        sch_values = {}
        try:
            board = shadow_project(self.path, tmp)
            cmd = [cli, "pcb", "drc", "--format", "json", "--severity-all",
                   "--units", "mm", "-o", out]
            parity = bool(self.args.parity)
            if parity and not os.path.exists(os.path.splitext(self.path)[0] + ".kicad_sch"):
                parity, self.parity_note = False, "no schematic named like the board beside it"
            proc = subprocess.run(cmd + (["--schematic-parity"] if parity else []) + [board],
                                  capture_output=True, text=True, timeout=900)
            said = (proc.stderr or "") + (proc.stdout or "")
            if parity and (not os.path.exists(out) or "Failed to fetch schematic netlist" in said):
                parity, self.parity_note = False, "KiCad could not read the schematic, or it is not fully annotated"
                if not os.path.exists(out):  # an unreadable schematic takes the whole DRC with it
                    proc = subprocess.run(cmd + [board], capture_output=True, text=True, timeout=900)
            if not os.path.exists(out) or os.path.getsize(out) == 0:
                self.add("D01", "drc", "info", "measured",
                         "DRC produced no report",
                         (proc.stderr or proc.stdout or "no output")[:300],
                         rec="Run kicad-cli pcb drc manually; the board may fail to load.")
                return None
            with open(out, encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("schematic_parity"):
                sch_values = schematic_values(cli, os.path.splitext(board)[0] + ".kicad_sch", tmp)
        except Exception as exc:
            self.add("D02", "drc", "info", "measured",
                     "DRC could not run", str(exc)[:300],
                     rec="Run kicad-cli pcb drc manually.")
            return None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        res = self.import_drc(data, sch_values)
        res["kicad_cli"] = cli
        if not parity:
            res["parity"] = None
        return res

    def import_easyeda_drc(self, res):
        """Turn the violations of an EasyEDA Pro session into findings; the tightest one is quoted."""
        by_type = defaultdict(list)
        for v in res["items"]:
            by_type[v["type"]].append(v)
        open_nets = 0
        for kind, items in sorted(by_type.items()):
            low = (kind + " " + items[0]["rule"]).lower()
            unrouted = "connect" in low
            open_nets += len(items) if unrouted else 0
            items = sorted(items, key=lambda v: math.inf if v["actual_mm"] is None else v["actual_mm"])
            v = items[0]
            gap = "" if v["actual_mm"] is None else "; worst %.3f mm%s" % (
                v["actual_mm"], "" if v["rule_mm"] is None else ", the rule is %.3f mm" % v["rule_mm"])
            names = sorted({o for i in items for o in i["objects"]})
            self.add("D-" + re.sub(r"\W+", "-", kind).strip("-"), "drc",
                     "critical" if "short" in low or "clearance" in low else "high" if unrouted else "medium", "measured",
                     "EasyEDA DRC: %s" % (v["text"] or kind)[:90],
                     "%d item(s)%s; %s" % (len(items), gap, "; ".join(v["objects"] if not unrouted else names[:8]) or "no object named"),
                     at=v["at"], rec="Open the DRC panel in EasyEDA Pro for the full list.")
        out = {"violations": len(res["items"]) - open_nets, "unconnected": open_nets,
               "by_type": {k: len(v) for k, v in sorted(by_type.items())}, "easyeda_cli": res["cli"], "state": res["state"]}
        if res["state"] not in ("passed", "failed") or res["failed_items"]:
            out["incomplete"] = "EasyEDA reports state '%s' with %s check(s) that did not run" % (res["state"] or "?", res["failed_items"])
        return out

    def import_drc(self, data, sch_values=None):
        """Turn a kicad-cli DRC report into findings; the worst item is quoted."""
        def actual(v):
            m = re.search(r"actual (-?[\d.]+) ?mm", v.get("description") or "")
            return float(m.group(1)) if m else math.inf

        violations = data.get("violations") or []
        unconnected = data.get("unconnected_items") or []
        by_type = defaultdict(list)
        for v in violations:
            by_type[v.get("type", "unknown")].append(v)
        maxs = int((self.cfg.get("drc") or {}).get("max_samples", 3))
        for vtype, items in sorted(by_type.items()):
            sev = DRC_SEVERITY.get(vtype, "medium")
            items = sorted(items, key=actual)
            sample = items[0]
            where = []
            nets = []
            for it in (sample.get("items") or []):
                pos = it.get("pos") or {}
                m = re.search(r"\[([^\]]+)\]", it.get("description") or "")
                if m:
                    nets.append(m.group(1))
                if pos:  # copper before the board edge or a graphic
                    where.insert(0 if m and len(nets) == 1 else len(where), (pos.get("x"), pos.get("y")))
            worst = "; worst %.3f mm" % actual(sample) if actual(sample) < math.inf else ""
            self.add("D-%s" % vtype, "drc", sev, "measured",
                     "DRC: %s" % (sample.get("description") or vtype),
                     "%d item(s)%s; nets %s; e.g. %s" % (
                         len(items), worst, ", ".join(sorted(set(nets))[:5]) or "n/a",
                         "; ".join((it.get("description") or "")[:80]
                                   for it in (sample.get("items") or [])[:maxs])),
                     net=(sorted(set(nets))[0] if nets else None),
                     at=list(where[0]) if where else None,
                     rec="Open the DRC panel for the full list; fix by priority, not by suppression.")
        power_nets = self.match_nets((self.cfg.get("power") or {}).get("patterns", POWER_PATTERNS),
                                     (self.cfg.get("power") or {}).get("netclasses", ["Power", "PA_Power"]))
        groups = defaultdict(list)
        for item in unconnected:
            nets = []
            for it in (item.get("items") or []):
                m = re.search(r"\[([^\]]+)\]", it.get("description") or "")
                if m:
                    nets.append(m.group(1))
            groups[nets[0] if nets else "unknown"].append(item)
        for net, items in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:8]:
            first = (items[0].get("items") or [{}])[0]
            pos = first.get("pos") or {}
            inside = self._inside(pos.get("x", 0), pos.get("y", 0)) if pos else True
            sev = "high" if net in power_nets else "medium"
            if not inside:
                sev = "info"
            sample = "; ".join((it.get("description") or "")[:70]
                               for it in (items[0].get("items") or [])[:3])
            self.add("D-unconnected", "drc", sev, "measured",
                     "DRC: unconnected item%s" % ("" if len(items) == 1 else "s"),
                     "%d item(s) on %s%s; e.g. %s" % (
                         len(items), net,
                         "" if inside else " (outside the board outline)",
                         sample),
                     net=net,
                     at=[pos.get("x"), pos.get("y")] if pos else None,
                     rec="An unrouted connection is an open circuit on the bench; route it or mark it no-connect.")
        if len(groups) > 8:
            self.add("D-unconnected", "drc", "info", "measured",
                     "DRC: more unconnected groups",
                     "%d further net group(s) not listed individually" % (len(groups) - 8),
                     rec="Read the DRC panel for the complete list.")
        parity = data.get("schematic_parity") or []
        board_values = {fp.GetReference(): fp.GetValue() for fp in self.footprints}
        by_kind = defaultdict(list)
        for v in parity:
            by_kind[v.get("type", "unknown")].append(v)
        for kind, items in sorted(by_kind.items()):
            def words(v):
                desc = v.get("description") or kind
                # KiCad prints the board's value as the "symbol value"; name both sides instead.
                m = re.match(r"Footprint (\S+)", ((v.get("items") or [{}])[0].get("description")) or "")
                if m and desc.startswith("Value ") and m.group(1) in board_values:
                    ref = m.group(1)
                    return "%s: board %s, schematic %s" % (
                        ref, board_values[ref], (sch_values or {}).get(ref, "has another value"))
                who = ", ".join((i.get("description") or "").replace("Footprint ", "") for i in v.get("items") or [])
                return desc if who and who in desc else "%s: %s" % (who, desc)
            pos = ((items[0].get("items") or [{}])[0].get("pos")) or {}
            self.add("D-%s" % kind, "drc", PARITY_SEVERITY.get(kind, "medium"), "measured",
                     "Board and schematic disagree (%s)" % kind.replace("_", " "),
                     "%d item(s); %s" % (len(items), "; ".join(words(v)[:150] for v in items[:6])),
                     at=[pos.get("x"), pos.get("y")] if pos else None,
                     rec="Decide which side is right, then update the other; a BOM exported from the wrong one builds "
                         "the wrong board.")
        return {"violations": len(violations), "unconnected": len(unconnected),
                "parity": len(parity) if self.args.parity else None,
                "by_type": {k: len(v) for k, v in sorted(by_type.items())}}

    def _stale_pours(self):
        """S11 for EasyEDA: other nets' copper inside a saved pour means the pour is older than the routing."""
        bad = {}
        for z in self.zones:
            if z["is_rule"] or z["name"] in ("fill", "teardrop"):
                continue
            for layer, poly in z["filled"].items():
                i = self.layer_index.get(layer, 0)
                spots = [(v["x"], v["y"]) for v in self.vias if v["net"] != z["net"]
                         and self.layer_index.get(v["top"], 0) <= i <= self.layer_index.get(v["bottom"], 99)]
                spots += [((t["x1"] + t["x2"]) / 2.0, (t["y1"] + t["y2"]) / 2.0) for t in self.tracks
                          if t["layer"] == layer and t["net"] != z["net"]]
                inside = [p for p in spots if poly.Contains(_vec2(*p))]
                if inside:
                    bad[(z["net"], layer)] = inside
        if bad:
            (net, layer), spots = max(bad.items(), key=lambda kv: len(kv[1]))
            self.add("S11", "structure", "medium", "measured",
                     "Zone fill in the file is out of date",
                     "%d via(s) or track(s) of other nets lie inside the saved %s copper on %s; %d pour layer(s) affected" % (
                         len(spots), net or "(no net)", self.layer_name.get(layer, "?"), len(bad)),
                     net=net or None, layer=self.layer_name.get(layer), at=list(spots[0]),
                     rec="Rebuild all pours in EasyEDA, save and judge again: the plane results here describe "
                         "the old copper. If they stay, it is a short.")

    def check_stale_fill(self):
        """S11: refill a second copy in memory and compare. Nothing is saved.

        Runs in its own process, so a crash in the filler cannot take the report
        with it and the board being judged keeps the copper that is in the file.
        """
        if self.backend != "kicad":
            self._stale_pours()
            return
        if not any(z["filled"] for z in self.zones):
            return
        fd, out = tempfile.mkstemp(prefix="pcb_judge_fill_", suffix=".json")
        os.close(fd)
        try:
            subprocess.run([sys.executable, "-B", "-c", REFILL_CODE, self.path, out],
                           capture_output=True, timeout=300)
            with open(out, encoding="utf-8") as fh:
                rows = json.load(fh)
        except Exception:
            return  # no second opinion; the plane rules still use the saved fill
        finally:
            try:
                os.unlink(out)
            except OSError:
                pass
        stale = [r for r in rows if abs(r["new"] - r["old"]) > max(2.0, 0.02 * max(r["new"], r["old"]))]
        if stale:
            stale.sort(key=lambda r: -abs(r["new"] - r["old"]))
            r = stale[0]
            self.add("S11", "structure", "medium", "measured",
                     "Zone fill in the file is out of date",
                     "%d zone layer(s) change after a refill in memory; largest %s on %s: %.0f mm2 saved, %.0f mm2 fresh" % (
                         len(stale), r["net"] or "(no net)", r["layer"], r["old"], r["new"]),
                     net=r["net"] or None, layer=r["layer"],
                     rec="Press B in KiCad, save, run DRC and judge again: the plane results here describe the old copper.")

    # -------------------------------------------------------------- report
    def _antenna_parts(self):
        """(antenna-named nets that end on a coax connector, True when an antenna part is on the board)."""
        rx = [re.compile(p) for p in (self.cfg.get("rf") or {}).get("antenna_patterns", ["ANT"])]
        coax, antenna = set(), False
        for fp in self.footprints:
            text, ref = self._fp_text(fp), fp.GetReference().upper()
            if re.search(r"SMA|U\.?FL|IPEX|IPX|MHF|MMCX|MCX|BNC|COAX", text) and not re.match(r"D\d", ref):
                coax |= {p.GetNetname() for p in fp.Pads() if net_hit(rx, p.GetNetname())}
            elif re.search(r"ANTENNA", text) or re.match(r"(AE|ANT)\d", ref):
                antenna = True
        return coax, antenna

    def _rf_connector_nets(self):
        """Signal nets on parts that look like an antenna connector."""
        rx = re.compile(r"SMA|U\.?FL|IPEX|IPX|MHF|MMCX|MCX|BNC|COAX|ANTENNA")
        out = set()
        for fp in self.footprints:
            if re.match(r"D\d", fp.GetReference().upper()):
                continue  # SMA is a diode package as well (DO-214AC)
            if rx.search(self._fp_text(fp)):
                out |= {p.GetNetname() for p in fp.Pads()
                        if p.GetNetname() and not self._is_gnd(p.GetNetname())
                        and not is_no_connect(p.GetNetname())}
        return out

    def coverage(self, drc=None):
        """What was judged and what was not, with the input that would change it.

        An empty domain looks the same as a clean one in the findings, so every
        domain states how much it actually looked at.
        """
        m = self.metrics
        rows = []
        if self.cfg.get("_unused"):
            rows.append({"area": "Settings in your rules file", "judged": False,
                         "detail": "no rule reads %s; they were removed or are misspelt, see rules.default.json" % ", ".join(
                             self.cfg["_unused"])})

        def row(area, judged, detail):
            rows.append({"area": area, "judged": bool(judged), "detail": detail})

        rf = [r["net"] for r in m.get("rf_nets") or []]
        missed = sorted(self._rf_connector_nets() - self._rf_nets())
        detail = "%d net(s): %s" % (len(rf), ", ".join(rf[:6])) if rf else (
            "no routed net matched rf.patterns or the RF netclass")
        if missed:
            detail += "; on an antenna-type connector but not matched: %s" % ", ".join(missed[:4])
        row("RF paths (R01-R12)", rf and not missed, detail)

        power = m.get("power_nets") or []
        row("Power rails (P03, P07)", power,
            "%d rail(s): %s" % (len(power), ", ".join(r["net"] for r in power[:6])) if power
            else "no net matched power.patterns or the Power netclass")
        withi = [r for r in power if r.get("expected_a")]
        row("Ampacity (P01, P02, P06, P08)", withi,
            "%d of %d rail(s) have a current" % (len(withi), len(power)) if withi
            else "no current given; pass --current NET=A from the datasheets")

        hs = m.get("high_speed_nets") or []
        pairs = m.get("diff_pairs") or []
        row("High-speed nets (G01-G14)", hs,
            "%d net(s), %d pair(s)%s" % (
                len(hs), len(pairs), ": " + ", ".join("%s/%s" % tuple(p) for p in pairs[:3]) if pairs else "")
            if hs else "no routed net matched signal.high_speed_patterns")
        audio = m.get("audio_nets") or {}
        heard = (audio.get("speaker") or []) + (audio.get("input") or [])
        i2s = sorted({t["net"] for t in self.tracks if "I2S" in (t["net"] or "").upper()})
        row("Audio (A01-A04)", heard, "%d speaker net(s), %d input net(s): %s" % (
            len(audio["speaker"]), len(audio["input"]), ", ".join(heard[:6])) if heard
            else "no routed net matched audio.speaker_patterns or audio.input_patterns; " + (
                "but there are I2S nets: %s" % ", ".join(i2s[:4]) if i2s else "fine for a board without audio"))
        geo = self.microstrip_geometry(F_CU)
        far = ("; %s is %.2f mm above the next layer, so plain microstrip needs very wide traces; use a coplanar line or a thinner dielectric" % (
            self.layer_name.get(F_CU, "top"), geo[0])) if geo and geo[0] > 0.4 and (hs or rf) else ""
        usable = any(self.microstrip_geometry(l) or self.stripline_geometry(l) for l in self.copper_layers)
        row("Impedance (R08, G07)", usable and not self.pairs_out_of_range,
            ("Zdiff not computed for %s: the gap is too small for the formula, or the planes are uneven" % ", ".join(
                self.pairs_out_of_range[:4]) if self.pairs_out_of_range else "from the stackup in the file") + far if usable
            else "the stackup in the file has no Er, so no Z0 or Zdiff was computed" if self._ordered_stack()
            else "no stackup in the file, so no Z0 or Zdiff was computed")
        apart = [e["connector"] for e in self.metrics.get("esd") or [] if e["tvs"] and e["chip_mm"] is None]
        if apart:
            row("ESD order (E01)", False, "%s: no chip on the protected net itself, so the two distances were not compared" %
                ", ".join(apart[:8]))
        if self._planes_unknown():
            row("Reference planes (R03, G09, G11, G12, P04)", False, "GND zones are saved without a fill")
        else:
            row("Reference planes (R03, G09, G11, G12, P04)", self.gnd_area,
                "%d GND zone layer(s) filled" % len(self.gnd_area) if self.gnd_area
                else "the file has no GND zone; any plane finding means no copper, not a bad split")
        row("Voltage spacing (V01)", self.args.voltage,
            "given by --voltage" if self.args.voltage else "no voltage given; only needed above 30 V")
        row("Thermal (P05)", self.args.thermal,
            "given by --thermal" if self.args.thermal else "no dissipation given; pass --thermal REF=P")
        partial = (drc or {}).get("incomplete")
        own = m.get("open_nets")
        row("DRC", drc and not partial, "%d violation(s), %d unconnected%s" % (
            drc["violations"], drc["unconnected"], "; " + partial if partial else "") if drc
            else "not run; shorts and clearance are unknown" + (
                "" if own is None else "; this script's own copper check: %d net(s) of %d with a missing connection%s" % (
                    len(own["nets"]), own["judged"], "; not checked, pour not filled: " + ", ".join(own["unfilled"][:6])
                    if own["unfilled"] else "")))
        if self.backend == "kicad":
            n = (drc or {}).get("parity")
            row("Schematic parity", n is not None, "%d difference(s)" % n if n is not None
                else getattr(self, "parity_note", None)
                or "not run; pass --parity with the .kicad_sch beside the board to compare values and nets")
        else:
            row("Via filling (M09)", False, "EasyEDA files do not record filled or capped vias, so every via in a pad counts as open")
            row("Schematic parity", False, "KiCad only; in EasyEDA Pro, Design > Import Changes lists what differs")
        for area, detail in self.not_judged:
            row(area, False, detail)
        for kind, count in sorted((self.unparsed or {}).items()):
            row("EasyEDA %s records" % kind, False,
                "%d copper record(s) of this type were not read" % count)
        return rows

    def report(self, drc=None):
        findings = sorted(self.findings,
                          key=lambda f: (SEV_ORDER.get(f["severity"], 9), f["domain"], f["rule"]))
        active = [f for f in findings if not f.get("waived")]
        counts = Counter(f["severity"] for f in active)
        used = {k for f in active for k in f["basis"]["sources"]}
        return {
            "schema": SCHEMA_VERSION,
            "tool": {"name": "pcb-judge", "script": "pcb_judge.py",
                     "version": TOOL_VERSION,
                     "backend": self.backend,
                     "kicad": self.cad_version, "date": self.args.date},
            "board": {
                "path": self.path,
                **board_state(self.path),
                "size_mm": self.size_mm,
                "copper_layers": len(self.copper_layers),
                "layer_names": [self.layer_name[l] for l in self.copper_layers],
                "thickness_mm": mm(self.ds.GetBoardThickness()),
                "footprints": len(self.footprints),
                "tracks": self.track_items,
                "vias": len(self.vias),
                "zones": len([z for z in self.zones if not z["is_rule"]]),
                "rule_areas": len(self.rule_areas),
                "nets": len(self.nets),
            },
            "coverage": self.coverage(drc),
            "metrics": self.metrics,
            "counts": dict(counts),
            "waived_count": len(findings) - len(active),
            "findings": findings,
            "sources": {k: EVIDENCE["sources"][k] for k in sorted(used)},
            "changed_thresholds": self.cfg.get("_changed") or [],
        }

    def render_svg(self):
        """Return a read-only SVG overlay of the board and findings, in mm coordinates."""
        if self.outline_closed and self.outline.OutlineCount():
            bb = self.outline.BBox()
            x0, y0 = mm(bb.GetLeft()), mm(bb.GetTop())
            x1, y1 = mm(bb.GetRight()), mm(bb.GetBottom())
        else:
            xs = [t["x1"] for t in self.tracks] + [v["x"] for v in self.vias] or [0, 10]
            ys = [t["y1"] for t in self.tracks] + [v["y"] for v in self.vias] or [0, 10]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        pad = 3.0
        w = max(1.0, x1 - x0 + 2 * pad)
        h = max(1.0, y1 - y0 + 2 * pad)
        scale = 4
        colors = {F_CU: "#c0392b", B_CU: "#2471a3"}
        sev_color = {"critical": "#7b241c", "high": "#e74c3c", "medium": "#e67e22",
                     "low": "#f1c40f", "info": "#7f8c8d"}
        parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="%f %f %f %f" width="%d" height="%d">' % (
            x0 - pad, y0 - pad, w, h, int(w * scale), int(h * scale))]
        parts.append('<rect x="%f" y="%f" width="%f" height="%f" fill="#ffffff"/>' % (
            x0 - pad, y0 - pad, w, h))
        for (a, b, c, d) in self.edges:
            parts.append('<line x1="%f" y1="%f" x2="%f" y2="%f" stroke="#111111" stroke-width="0.15"/>' % (
                a, b, c, d))
        for t in self.tracks:
            col = colors.get(t["layer"], "#7f8c8d")
            parts.append('<line x1="%f" y1="%f" x2="%f" y2="%f" stroke="%s" stroke-width="%f" '
                         'stroke-linecap="round" opacity="0.85"/>' % (
                             t["x1"], t["y1"], t["x2"], t["y2"], col, max(0.08, t["w"])))
        for v in self.vias:
            parts.append('<circle cx="%f" cy="%f" r="%f" fill="#566573" opacity="0.8"/>' % (
                v["x"], v["y"], max(0.1, v["dia"] / 2.0)))
        for fd in self.findings:
            if fd.get("waived") or not fd.get("at") or fd["at"][0] is None:
                continue
            x, y = fd["at"]
            col = sev_color.get(fd["severity"], "#7f8c8d")
            parts.append('<circle cx="%f" cy="%f" r="1.1" fill="none" stroke="%s" stroke-width="0.35"/>' % (
                x, y, col))
            label = "%s %s" % (fd["rule"], fd["severity"][:1].upper())
            parts.append('<text x="%f" y="%f" font-size="1.6" font-family="monospace" fill="%s">%s</text>' % (
                x + 1.4, y - 1.2, col, label.replace("&", "&amp;").replace("<", "&lt;")))
        parts.append('<text x="%f" y="%f" font-size="2.0" font-family="monospace" fill="#333">%s</text>' % (
            x0 - pad + 1, y0 - pad + 2.5, os.path.basename(self.path).replace("&", "&amp;")))
        parts.append("</svg>")
        return "\n".join(parts) + "\n"

    def to_svg(self, path):
        """Write a read-only SVG overlay of the board and the findings, in mm coordinates."""
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.render_svg())

    def _method(self):
        editor = "KiCad" if self.backend == "kicad" else "EasyEDA"
        return [
            "Geometry read from the %s file; the authority on clearances is the DRC of %s, not this script." % (editor, editor),
            "Ampacity is a curve fit of the IPC-2152 vacuum chart (ECSS-Q-ST-70-12C D.2), 10 to 15 % low in still air. "
            "It is not a thermal simulation." + (
                " ECSS accepts this model only for boards over 1.5 mm thick and 75 x 75 mm; this one is smaller or thinner, "
                "so leave more margin." if min(self.size_mm) <= 75 or mm(self.ds.GetBoardThickness()) <= 1.5 else ""),
            "Z0 uses Hammerstad-Jensen for microstrip, Wheeler for stripline and Ghione-Naldi with ground beside the trace; "
            "Zdiff uses the TI SNLA035 factors. A field solver or the fab's own calculator decides.",
            "Via-stub length (G08) assumes every via of a net connects its outermost used layers.",
            "Reference-plane coverage samples the filled GND pours stored in the file; if none is filled, plane rules are "
            "skipped and listed under Not judged.",
            "RF, power and signal nets are chosen by name and net class; confirm the intent on the schematic.",
            "Nothing here proves RF performance, EMC compliance or thermal margin.",
        ]

    @staticmethod
    def _basis_lines(r):
        """[(rule, text)] of the rules that fired, and [(key, text)] of their sources."""
        rules = {}
        for f in r["findings"]:
            if not f.get("waived"):
                rules.setdefault("D-*" if f["rule"].startswith("D-") else f["rule"], f["basis"]["text"])
        sources = []
        for key, src in r["sources"].items():
            link = " ".join(x for x in ("doi:" + src["doi"] if src.get("doi") else "", src.get("url") or "",
                                        src.get("file") or "") if x)
            sources.append((key, "%s (%s%s). %s" % (src["title"], src["kind"], READ_AS[src["read"]], link)))
        return sorted(rules.items()), sources

    @classmethod
    def _basis_intro(cls, r):
        own = r["changed_thresholds"]
        return cls.BASIS_INTRO + (" Your rules file replaces these thresholds, so the sources below do not vouch for "
                                  "them: %s." % ", ".join(own) if own else "")

    BASIS_INTRO = ("Severity is this tool's own ranking, not a clause of any standard. 'sourced' means the number is in "
                   "the source, 'principle' that the source gives no number, 'screening' that the number has no published "
                   "source, and 'file' that the finding is a fact from your files.")

    def to_html(self, report, baseline=None, include_svg=True):
        """Render a print-ready HTML report suitable for PDF export."""
        esc = _html.escape
        r = report
        b = r["board"]
        counts = r["counts"]
        sev_bg = {
            "critical": "#7b241c", "high": "#c0392b",
            "medium": "#d35400", "low": "#b7950b", "info": "#566573",
        }
        parts = [
            "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
            "<title>PCB Judgement - %s</title>" % esc(os.path.basename(b["path"])),
            "<style>",
            "@page { size: A4; margin: 14mm 12mm; }",
            "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; "
            "color: #1f2933; font-size: 9.5pt; line-height: 1.42; margin: 0; }",
            "h1 { font-size: 16pt; margin: 0 0 4px 0; color: #102a43; }",
            "h2 { font-size: 11.5pt; margin: 16px 0 6px 0; padding-bottom: 3px; "
            "border-bottom: 1.5px solid #d9e2ec; color: #102a43; page-break-after: avoid; }",
            ".meta { font-size: 8.5pt; color: #486581; margin-bottom: 10px; }",
            ".cards { display: flex; gap: 8px; margin: 10px 0 12px 0; }",
            ".card { flex: 1; border-radius: 5px; padding: 7px 8px; color: #fff; text-align: center; }",
            ".card .num { font-size: 15pt; font-weight: 700; line-height: 1.1; }",
            ".card .lbl { font-size: 7.5pt; letter-spacing: 0.5px; opacity: 0.92; }",
            ".banner { background: #f0f4f8; border-left: 3px solid #334e68; padding: 6px 10px; "
            "font-size: 8.8pt; margin: 8px 0; }",
            ".svg-box { border: 1px solid #d9e2ec; border-radius: 5px; padding: 8px; "
            "text-align: center; background: #fff; margin: 8px 0 12px 0; page-break-inside: avoid; }",
            ".svg-box svg { max-width: 100%; max-height: 85mm; height: auto; width: auto; }",
            "table { width: 100%; border-collapse: collapse; margin: 6px 0 10px 0; font-size: 8.5pt; }",
            "th, td { border: 1px solid #d9e2ec; padding: 4px 6px; text-align: left; vertical-align: top; }",
            "th { background: #f0f4f8; color: #243b53; font-weight: 600; }",
            "tr { page-break-inside: avoid; }",
            ".badge { display: inline-block; padding: 1px 5px; border-radius: 3px; color: #fff; "
            "font-size: 7.5pt; font-weight: 600; font-family: monospace; }",
            ".rec { color: #334e68; font-size: 8pt; margin-top: 2px; }",
            ".small { font-size: 8pt; color: #627d98; }",
            "ul { margin: 4px 0 10px 18px; padding: 0; }",
            "li { margin-bottom: 3px; }",
            "</style></head><body>",
            "<h1>PCB Judgement &mdash; %s</h1>" % esc(os.path.basename(b["path"])),
            "<div class='meta'><strong>Board:</strong> %s<br>"
            "%d Cu layers &middot; %.2f &times; %.2f mm &middot; %d footprints &middot; "
            "%d tracks &middot; %d vias &middot; %d nets<br>"
            "%s &middot; generated %s &middot; read-only analysis (board not modified)</div>" % (
                esc(b["path"]), b["copper_layers"], b["size_mm"][0], b["size_mm"][1],
                b["footprints"], b["tracks"], b["vias"], b["nets"],
                esc(str(r["tool"]["kicad"])), esc(str(r["tool"]["date"]))),
        ]
        parts.append("<div class='cards'>")
        for sev in ("critical", "high", "medium", "low", "info"):
            parts.append(
                "<div class='card' style='background:%s'><div class='num'>%d</div>"
                "<div class='lbl'>%s</div></div>" % (sev_bg[sev], counts.get(sev, 0), SEV_LABEL[sev]))
        parts.append("</div>")

        banner_bits = []
        if r.get("drc"):
            d = r["drc"]
            banner_bits.append("DRC: %d violation(s), %d unconnected" % (d["violations"], d["unconnected"]))
        if baseline:
            banner_bits.append("Baseline: %d new, %d pre-existing" % (baseline["new"], baseline["pre_existing"]))
        if r.get("waived_count"):
            banner_bits.append("Waived: %d" % r["waived_count"])
        if banner_bits:
            parts.append("<div class='banner'>%s</div>" % esc(" | ".join(banner_bits)))

        if include_svg:
            parts.append("<h2>Board Overlay</h2>")
            parts.append("<div class='svg-box'>%s</div>" % self.render_svg())

        gaps = [c for c in r.get("coverage") or [] if not c["judged"]]
        if gaps:
            parts.append("<h2>Not judged (%d)</h2><p class='small'>No finding in these areas means nothing "
                         "was checked, not that they are clean.</p><ul>" % len(gaps))
            for c in gaps:
                parts.append("<li><strong>%s</strong> &mdash; %s</li>" % (esc(c["area"]), esc(c["detail"])))
            parts.append("</ul>")

        for sev in ("critical", "high", "medium", "low"):
            group = [f for f in r["findings"] if f["severity"] == sev and not f.get("waived")]
            if not group:
                continue
            parts.append("<h2>%s (%d)</h2>" % (SEV_LABEL[sev], len(group)))
            parts.append("<table><thead><tr>"
                         "<th style='width:9%'>Rule</th><th style='width:27%'>Finding &amp; Action</th>"
                         "<th style='width:18%'>Where</th><th style='width:35%'>Evidence</th>"
                         "<th style='width:11%'>Confidence, basis</th></tr></thead><tbody>")
            for f in group:
                where = []
                if f.get("net"):
                    where.append("net %s" % f["net"])
                if f.get("refs"):
                    where.append(", ".join(f["refs"]))
                if f.get("layer"):
                    where.append(f["layer"])
                if f.get("at") and f["at"][0] is not None:
                    where.append("(%.2f, %.2f)" % (f["at"][0], f["at"][1]))
                rec_html = ("<div class='rec'>&rarr; %s</div>" % esc(f["recommendation"])) if f.get("recommendation") else ""
                parts.append(
                    "<tr><td><span class='badge' style='background:%s'>%s</span></td>"
                    "<td><strong>%s</strong>%s</td>"
                    "<td>%s</td><td>%s</td><td>%s<br><span class='small'>%s</span></td></tr>" % (
                        sev_bg[sev], esc(f["rule"]), esc(f["title"]), rec_html,
                        "<br>".join(esc(w) for w in where) or "-",
                        esc(f["evidence"]), esc(f["confidence"]), esc(f["basis"]["kind"])))
            parts.append("</tbody></table>")

        waived = [f for f in r["findings"] if f.get("waived")]
        if waived:
            parts.append("<h2>Waived (%d)</h2><ul>" % len(waived))
            for f in waived:
                parts.append("<li><strong>%s</strong> %s &mdash; %s</li>" % (
                    esc(f["rule"]), esc(f["title"]), esc(f.get("waiver_reason") or "no reason recorded")))
            parts.append("</ul>")

        info = [f for f in r["findings"] if f["severity"] == "info" and not f.get("waived")]
        if info:
            parts.append("<h2>Observations (%d)</h2><ul>" % len(info))
            for f in info:
                parts.append("<li><strong>%s %s</strong> &mdash; %s</li>" % (
                    esc(f["rule"]), esc(f["title"]), esc(f["evidence"])))
            parts.append("</ul>")

        m = r["metrics"]
        if m.get("netclass_table"):
            parts.append("<h2>Netclasses</h2><table><thead><tr>"
                         "<th>Class</th><th>Track width</th><th>Clearance</th><th>Nets</th></tr></thead><tbody>")
            for row in m["netclass_table"]:
                parts.append("<tr><td>%s</td><td>%.2f mm</td><td>%.2f mm</td><td>%d</td></tr>" % (
                    esc(row["class"]), row["width_mm"], row["clearance_mm"], row["nets"]))
            parts.append("</tbody></table>")
        if m.get("power_nets"):
            parts.append("<h2>Power Nets</h2><table><thead><tr>"
                         "<th>Net</th><th>Length</th><th>Min width</th><th>Vias</th>"
                         "<th>Ampacity (10 C, 1 oz)</th><th>Expected</th></tr></thead><tbody>")
            for row in m["power_nets"][:15]:
                parts.append("<tr><td>%s</td><td>%.0f mm</td><td>%.2f mm</td><td>%d</td>"
                             "<td>%.2f A</td><td>%s</td></tr>" % (
                                 esc(row["net"]), row["length_mm"], row["min_width_mm"], row["vias"],
                                 row["ampacity_a_10c"],
                                 ("%.2f A" % row["expected_a"]) if row["expected_a"] else "-"))
            parts.append("</tbody></table>")
        if m.get("rf_nets"):
            parts.append("<h2>RF Nets</h2><table><thead><tr>"
                         "<th>Net</th><th>Length</th><th>Width</th><th>Class</th>"
                         "<th>Z0</th><th>Vias</th><th>GND ref</th></tr></thead><tbody>")
            for row in m["rf_nets"][:15]:
                parts.append("<tr><td>%s</td><td>%.1f mm</td><td>%.2f mm</td><td>%s</td>"
                             "<td>%s</td><td>%d</td><td>%s</td></tr>" % (
                                 esc(row["net"]), row["length_mm"], row["main_width_mm"],
                                 esc(row.get("netclass") or "-"),
                                 ("%.0f ohm" % row["z0_ohm"]) if row.get("z0_ohm") else "-",
                                 row["vias"],
                                 ("%.0f%%" % (row["gnd_reference"] * 100))
                                 if row.get("gnd_reference") is not None else "-"))
            parts.append("</tbody></table>")
        if m.get("gnd_coverage"):
            parts.append("<h2>Ground Coverage</h2><table><thead><tr>"
                         "<th>Layer</th><th>GND pour</th></tr></thead><tbody>")
            for k, v in m["gnd_coverage"].items():
                parts.append("<tr><td>%s</td><td>%.0f%%</td></tr>" % (esc(k), v * 100))
            parts.append("</tbody></table>")
        if m.get("thermal"):
            parts.append("<h2>Thermal Estimate</h2><table><thead><tr>"
                         "<th>Ref</th><th>P</th><th>theta_JC</th><th>dT</th>"
                         "<th>Required area</th><th>Outer copper</th><th>Verdict</th></tr></thead><tbody>")
            for row in m["thermal"]:
                parts.append("<tr><td>%s</td><td>%.2f W</td><td>%.1f C/W</td><td>%.0f C</td>"
                             "<td>%s</td><td>%.1f cm2</td><td>%s</td></tr>" % (
                                 esc(row["ref"]), row["power_w"], row["theta_jc"], row["delta_t_c"],
                                 ("%.1f cm2" % row["required_cm2"]) if row["required_cm2"] else "n/a",
                                 row["copper_cm2"], esc(row["verdict"])))
            parts.append("</tbody></table>")
        if m.get("stackup"):
            st = m["stackup"]
            copper_txt = ", ".join("%s %.0f um" % (c["layer"], c["thickness_mm"] * 1000) for c in st["copper"])
            parts.append("<h2>Stackup</h2><p class='small'>Copper: %s<br>"
                         "Sum of declared thicknesses: %.3f mm</p>" % (esc(copper_txt), st["total_mm"]))
        if r.get("drc"):
            d = r["drc"]
            parts.append("<h2>DRC</h2><p class='small'>%d violation(s), %d unconnected item(s). "
                         "kicad-cli pcb drc, no save, no refill.</p>" % (d["violations"], d["unconnected"]))
            if d.get("by_type"):
                parts.append("<table><thead><tr><th>Type</th><th>Count</th></tr></thead><tbody>")
                for k, v in d["by_type"].items():
                    parts.append("<tr><td>%s</td><td>%d</td></tr>" % (esc(k), v))
                parts.append("</tbody></table>")

        rules, sources = self._basis_lines(r)
        if rules:
            parts.append("<h2>Basis of Each Rule</h2><p class='small'>%s</p><ul class='small'>" % esc(self._basis_intro(r)))
            parts.extend("<li><strong>%s</strong> &mdash; %s</li>" % (esc(k), esc(v)) for k, v in rules)
            parts.append("</ul><h2>Sources</h2><ul class='small'>")
            parts.extend("<li><strong>%s</strong> &mdash; %s</li>" % (esc(k), esc(v)) for k, v in sources)
            parts.append("</ul>")
        parts.append(
            "<h2>Method and Limits</h2><ul class='small'>"
            + "".join("<li>%s</li>" % esc(m) for m in self._method()) + "</ul></body></html>"
        )
        return "\n".join(parts)

    def to_pdf(self, path, report, baseline=None):
        """Render the judgement report to PDF (headless browser primary, pure-Python fallback)."""
        out_abs = os.path.abspath(path)
        os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)
        browser = _find_pdf_browser()
        if browser:
            fd, html_path = tempfile.mkstemp(prefix="pcb_judge_report_", suffix=".html")
            os.close(fd)
            try:
                with open(html_path, "w", encoding="utf-8") as fh:
                    fh.write(self.to_html(report, baseline, include_svg=True))
                cmd = [
                    browser, "--headless", "--disable-gpu", "--no-sandbox",
                    "--no-pdf-header-footer",
                    "--print-to-pdf=%s" % out_abs,
                    "file://%s" % html_path,
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                if proc.returncode == 0 and os.path.exists(out_abs) and os.path.getsize(out_abs) > 100:
                    with open(out_abs, "rb") as fh:
                        if fh.read(5) == b"%PDF-":
                            return "browser"
            except Exception:
                pass
            finally:
                try:
                    os.unlink(html_path)
                except OSError:
                    pass
        _write_minimal_pdf(out_abs, self.to_markdown(report, baseline))
        return "minimal"

    def to_markdown(self, report, baseline=None):
        r = report
        b = r["board"]
        lines = []
        lines.append("# PCB judgement - %s" % os.path.basename(b["path"]))
        lines.append("")
        lines.append("Board: %s" % b["path"])
        lines.append("")
        lines.append("%d Cu layers | %.2f x %.2f mm | %d footprints | %d tracks | %d vias | %d nets" % (
            b["copper_layers"], b["size_mm"][0], b["size_mm"][1],
            b["footprints"], b["tracks"], b["vias"], b["nets"]))
        lines.append("")
        lines.append("%s - generated %s - read-only analysis, board not modified." % (
            r["tool"]["kicad"], r["tool"]["date"]))
        lines.append("")
        counts = r["counts"]
        lines.append("## Verdict")
        lines.append("")
        lines.append("| Severity | Count |")
        lines.append("|---|---|")
        for sev in ("critical", "high", "medium", "low", "info"):
            lines.append("| %s | %d |" % (SEV_LABEL[sev], counts.get(sev, 0)))
        lines.append("")
        if baseline:
            lines.append("Baseline: %d new finding(s), %d pre-existing." % (
                baseline["new"], baseline["pre_existing"]))
            lines.append("")
        gaps = [c for c in r.get("coverage") or [] if not c["judged"]]
        lines.append("## Not judged")
        lines.append("")
        lines.append("No finding in these areas means nothing was checked, not that they are clean."
                     if gaps else "Every area had something to check.")
        lines.append("")
        lines.extend("- **%s** - %s" % (c["area"], c["detail"]) for c in gaps)
        if gaps:
            lines.append("")
        for sev in ("critical", "high", "medium", "low"):
            group = [f for f in r["findings"] if f["severity"] == sev and not f.get("waived")]
            if not group:
                continue
            lines.append("## %s" % SEV_LABEL[sev])
            lines.append("")
            lines.append("| Rule | Finding | Where | Evidence | Confidence | Basis |")
            lines.append("|---|---|---|---|---|---|")
            for f in group:
                where = []
                if f.get("net"):
                    where.append("net %s" % f["net"])
                if f.get("refs"):
                    where.append(", ".join(f["refs"]))
                if f.get("layer"):
                    where.append(f["layer"])
                if f.get("at") and f["at"][0] is not None:
                    where.append("(%.2f, %.2f)" % (f["at"][0], f["at"][1]))
                title = f["title"].replace("|", "/")
                ev = f["evidence"].replace("|", "/")
                lines.append("| %s | %s | %s | %s | %s | %s |" % (
                    f["rule"], title, "<br>".join(where) or "-", ev, f["confidence"], f["basis"]["kind"]))
            lines.append("")

        waived = [f for f in r["findings"] if f.get("waived")]
        if waived:
            lines.append("## Waived")
            lines.append("")
            lines.append("%d finding(s) waived by file; they still appear in the JSON." % len(waived))
            lines.append("")
            for f in waived:
                lines.append("- %s %s - %s" % (f["rule"], f["title"],
                                                f.get("waiver_reason") or "no reason recorded"))
            lines.append("")

        info = [f for f in r["findings"] if f["severity"] == "info" and not f.get("waived")]
        if info:
            lines.append("## Observations")
            lines.append("")
            for f in info:
                lines.append("- **%s %s** - %s" % (f["rule"], f["title"], f["evidence"]))
            lines.append("")

        m = r["metrics"]
        if m.get("netclass_table"):
            lines.append("## Netclasses")
            lines.append("")
            lines.append("| Class | Track width | Clearance | Nets |")
            lines.append("|---|---|---|---|")
            for row in m["netclass_table"]:
                lines.append("| %s | %.2f mm | %.2f mm | %d |" % (
                    row["class"], row["width_mm"], row["clearance_mm"], row["nets"]))
            lines.append("")
        if m.get("power_nets"):
            lines.append("## Power nets")
            lines.append("")
            lines.append("| Net | Length | Min width | Vias | Ampacity (10 C, 1 oz) | Expected |")
            lines.append("|---|---|---|---|---|---|")
            for row in m["power_nets"][:15]:
                lines.append("| %s | %.0f mm | %.2f mm | %d | %.2f A | %s |" % (
                    row["net"], row["length_mm"], row["min_width_mm"], row["vias"],
                    row["ampacity_a_10c"],
                    ("%.2f A" % row["expected_a"]) if row["expected_a"] else "-"))
            lines.append("")
        if m.get("rf_nets"):
            lines.append("## RF nets")
            lines.append("")
            lines.append("| Net | Length | Width | Class | Z0 | Vias | GND ref |")
            lines.append("|---|---|---|---|---|---|---|")
            for row in m["rf_nets"][:15]:
                lines.append("| %s | %.1f mm | %.2f mm | %s | %s | %d | %s |" % (
                    row["net"], row["length_mm"], row["main_width_mm"],
                    row.get("netclass") or "-",
                    ("%.0f ohm" % row["z0_ohm"]) if row.get("z0_ohm") else "-",
                    row["vias"],
                    ("%.0f%%" % (row["gnd_reference"] * 100))
                    if row.get("gnd_reference") is not None else "-"))
            lines.append("")
        if m.get("gnd_coverage"):
            lines.append("## Ground coverage")
            lines.append("")
            lines.append("| Layer | GND pour |")
            lines.append("|---|---|")
            for k, v in m["gnd_coverage"].items():
                lines.append("| %s | %.0f%% |" % (k, v * 100))
            lines.append("")
        if m.get("thermal"):
            lines.append("## Thermal estimate")
            lines.append("")
            lines.append("| Ref | P | theta_JC | dT | Required area | Outer copper | Verdict |")
            lines.append("|---|---|---|---|---|---|---|")
            for row in m["thermal"]:
                lines.append("| %s | %.2f W | %.1f C/W | %.0f C | %s | %.1f cm2 | %s |" % (
                    row["ref"], row["power_w"], row["theta_jc"], row["delta_t_c"],
                    ("%.1f cm2" % row["required_cm2"]) if row["required_cm2"] else "n/a",
                    row["copper_cm2"], row["verdict"]))
            lines.append("")
            lines.append("Estimate: TI AN-2020 rule of thumb, 500 cm2*C/W divided by (dT/P - theta_JC), "
                         "natural convection, copper on both sides. Not a simulation.")
            lines.append("")
        if m.get("stackup"):
            st = m["stackup"]
            lines.append("## Stackup")
            lines.append("")
            lines.append("Copper: " + ", ".join(
                "%s %.0f um" % (c["layer"], c["thickness_mm"] * 1000) for c in st["copper"]))
            lines.append("")
            lines.append("Sum of declared thicknesses: %.3f mm" % st["total_mm"])
            lines.append("")
        if r.get("drc"):
            d = r["drc"]
            lines.append("## DRC")
            lines.append("")
            lines.append("%d violation(s), %d unconnected item(s). kicad-cli pcb drc, no save, no refill." % (
                d["violations"], d["unconnected"]))
            if d.get("by_type"):
                lines.append("")
                lines.append("| Type | Count |")
                lines.append("|---|---|")
                for k, v in d["by_type"].items():
                    lines.append("| %s | %d |" % (k, v))
            lines.append("")
        judged = [c for c in r.get("coverage") or [] if c["judged"]]
        if judged:
            lines.append("## Judged")
            lines.append("")
            lines.extend("- **%s** - %s" % (c["area"], c["detail"]) for c in judged)
            lines.append("")
        rules, sources = self._basis_lines(r)
        if rules:
            lines.append("## Basis of each rule")
            lines.append("")
            lines.append(self._basis_intro(r))
            lines.append("")
            lines.extend("- **%s** - %s" % kv for kv in rules)
            lines.append("")
            lines.append("## Sources")
            lines.append("")
            lines.extend("- **%s** - %s" % kv for kv in sources)
            lines.append("")
        lines.append("## Method and limits")
        lines.append("")
        lines.extend("- " + m for m in self._method())
        lines.append("")
        return "\n".join(lines)


def _find_pdf_browser():
    for name in ("google-chrome", "chromium", "chromium-browser", "msedge", "brave-browser"):
        found = shutil.which(name)
        if found:
            return found
    for cand in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    ):
        if os.path.exists(cand):
            return cand
    return None


def _pdf_escape(text):
    clean = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in text)
    return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _write_minimal_pdf(path, md_text):
    """Zero-dependency A4 PDF 1.4 writer used as fallback when no headless browser is found."""
    page_w, page_h = 595, 842
    margin_x, top_y, bottom_y = 42, 800, 48
    styled = []
    for raw in md_text.splitlines():
        s = raw.rstrip()
        if s.startswith("# "):
            styled.append(("F2", 14, 20, s[2:]))
        elif s.startswith("## "):
            styled.append(("F2", 11, 16, s[3:]))
        elif not s:
            styled.append(("F1", 9, 8, ""))
        else:
            font = "F3" if s.startswith("|") else "F1"
            width = 92 if font == "F3" else 96
            for chunk in textwrap.wrap(s, width=width, replace_whitespace=False) or [""]:
                styled.append((font, 8.5 if font == "F3" else 9, 12, chunk))

    pages = []
    cur = []
    y = top_y
    for font, size, lead, line in styled:
        if y - lead < bottom_y and cur:
            pages.append(cur)
            cur = []
            y = top_y
        cur.append((font, size, y, line))
        y -= lead
    if cur or not pages:
        pages.append(cur)

    # Object layout:
    # 1: Catalog, 2: Pages, 3: Helvetica, 4: Helvetica-Bold, 5: Courier
    # 6..: pairs of (Page, Content)
    objs = []
    page_ids = []
    next_id = 6
    page_objs = []
    for idx, items in enumerate(pages, 1):
        pid = next_id
        cid = next_id + 1
        next_id += 2
        page_ids.append(pid)
        stream_lines = ["BT"]
        for font, size, ypos, line in items:
            if not line:
                continue
            stream_lines.append("/%s %.1f Tf 1 0 0 1 %d %.1f Tm (%s) Tj" % (
                font, size, margin_x, ypos, _pdf_escape(line)))
        stream_lines.append("/F1 8 Tf 1 0 0 1 %d 26 Tm (Page %d / %d) Tj" % (
            page_w - margin_x - 52, idx, len(pages)))
        stream_lines.append("ET")
        stream = ("\n".join(stream_lines) + "\n").encode("latin-1", "replace")
        page_objs.append((pid, ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
                                "/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
                                "/Contents %d 0 R >>" % (page_w, page_h, cid)).encode("ascii")))
        page_objs.append((cid, (b"<< /Length %d >>\nstream\n" % len(stream)) + stream + b"endstream"))

    kids = " ".join("%d 0 R" % pid for pid in page_ids)
    objs.append((1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    objs.append((2, ("<< /Type /Pages /Kids [ %s ] /Count %d >>" % (kids, len(page_ids))).encode("ascii")))
    objs.append((3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"))
    objs.append((4, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"))
    objs.append((5, b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"))
    objs.extend(page_objs)

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for oid, body in objs:
        offsets.append(len(buf))
        buf.extend(("%d 0 obj\n" % oid).encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")
    xref_pos = len(buf)
    buf.extend(("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode("ascii"))
    for off in offsets[1:]:
        buf.extend(("%010d 00000 n \n" % off).encode("ascii"))
    buf.extend(("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1, xref_pos)).encode("ascii"))
    with open(path, "wb") as fh:
        fh.write(buf)


def load_waivers(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        return data
    return data.get("waivers") or []


def waiver_matches(f, w):
    if w.get("id"):
        return f.get("id") == w["id"]
    if not any(k in w for k in ("rule", "net", "layer", "refs")):
        return False
    if w.get("rule") and f.get("rule") != w["rule"]:
        return False
    if w.get("net") and f.get("net") != w["net"]:
        return False
    if w.get("layer") and f.get("layer") != w["layer"]:
        return False
    if w.get("refs") and not set(w["refs"]).issubset(set(f.get("refs") or [])):
        return False
    return True


def apply_waivers(findings, waivers, today):
    count = 0
    for f in findings:
        for w in waivers:
            if not waiver_matches(f, w):
                continue
            exp = w.get("expires")
            if exp:
                try:
                    if __import__("datetime").date.fromisoformat(exp) < today:
                        f["waiver_expired"] = exp
                        continue
                except ValueError:
                    pass
            f["waived"] = True
            f["waiver_reason"] = w.get("reason", "")
            count += 1
            break
    return count


def fingerprint(f):
    at = f.get("at")
    if at and len(at) >= 2 and at[0] is not None and at[1] is not None:
        pos = "%.1f,%.1f" % (round(at[0], 1), round(at[1], 1))
    else:
        pos = "none"
    return hashlib.sha1(("%s|%s|%s|%s" % (
        f.get("rule"), f.get("net"), f.get("layer"), pos)).encode()).hexdigest()[:12]


def _deep_merge(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


DEFAULT_RULES_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "rules.default.json")


def load_cfg(path=None):
    cfg = {"thresholds": {}, "rf": {}, "power": {}, "signal": {}, "drc": {}}
    if os.path.exists(DEFAULT_RULES_PATH):
        with open(DEFAULT_RULES_PATH, encoding="utf-8") as fh:
            cfg = _deep_merge(cfg, json.load(fh))
    if path and os.path.abspath(path) != os.path.abspath(DEFAULT_RULES_PATH):
        if not os.path.exists(path):
            raise FileNotFoundError("rules file not found: %s" % path)
        with open(path, encoding="utf-8") as fh:
            own = json.load(fh)
        unused, changed = [], []
        for section, body in own.items():
            if section.startswith("$"):
                continue
            if section not in cfg or not isinstance(body, dict):
                unused.append(section)
                continue
            for key, value in body.items():
                if key.startswith("$"):
                    continue
                if key not in cfg[section]:
                    unused.append("%s.%s" % (section, key))
                elif section == "thresholds" and value != cfg[section][key]:
                    changed.append("%s %g -> %g" % (key, cfg[section][key], value))
        cfg = _deep_merge(cfg, own)
        cfg["_unused"], cfg["_changed"] = unused, changed
    return cfg


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Read-only PCB layout judgement (layout, RF, power, signal, manufacturing).")
    ap.add_argument("board", help="KiCad .kicad_pcb, or " + easyeda_loader.FORMATS)
    ap.add_argument("--pcb", help="EasyEDA project with several boards: title or uuid of the one to judge")
    ap.add_argument("--rules", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "rules.default.json"))
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--pdf", help="write a PDF judgement report (A4, with SVG overlay)")
    ap.add_argument("--baseline")
    ap.add_argument("--drc", action="store_true", help="run kicad-cli DRC (default when available)")
    ap.add_argument("--no-drc", action="store_true")
    ap.add_argument("--parity", action="store_true",
                    help="pass --schematic-parity to kicad-cli DRC")
    ap.add_argument("--kicad-cli")
    ap.add_argument("--easyeda-cli", help="path to EasyEDA-Pro binary for live DRC")
    ap.add_argument("--expect-size", help="WxH in mm, e.g. 66x98")
    ap.add_argument("--expect-layers", type=int)
    ap.add_argument("--current", action="append", help="NET=A overrides, repeatable")
    ap.add_argument("--voltage", action="append",
                    help="NET=V for IPC-2221 spacing checks, repeatable")
    ap.add_argument("--design-db",
                    help="design-db.json to cross-check (otherwise auto-detected near the board)")
    ap.add_argument("--thermal", action="append",
                    help="REF=P[:theta_jc[:delta_t]] thermal estimate, repeatable")
    ap.add_argument("--waive", help="JSON file of accepted findings")
    ap.add_argument("--svg", help="write a read-only overlay SVG of the findings")
    ap.add_argument("--fail-on", default="",
                    help="comma list of severities that make the process exit 2 (critical,high,...)")
    ap.add_argument("--fail-on-new", action="store_true",
                    help="with --baseline, only findings absent from the baseline can fail the gate")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    import datetime
    args.date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    try:
        cfg = load_cfg(args.rules)
    except (OSError, ValueError) as exc:
        sys.stderr.write("pcb-judge: %s\n" % exc)
        return 1
    try:
        j = Judge(args.board, cfg, args)
    except easyeda_loader.EasyEdaError as exc:
        sys.stderr.write("pcb-judge: %s\n" % exc)
        return 1
    j.run_checks()
    drc = j.run_drc()
    if not drc:
        j.check_open_nets(report=not args.no_drc)
    if drc or j.backend != "kicad":  # the KiCad check refills a copy, so it runs with the DRC
        j.check_stale_fill()
    import datetime as _dt
    waivers = load_waivers(args.waive)
    waived = apply_waivers(j.findings, waivers, _dt.date.today())
    report = j.report(drc)
    report["drc"] = drc
    report["waived_applied"] = waived

    baseline = None
    if args.baseline and os.path.exists(args.baseline):
        with open(args.baseline, encoding="utf-8") as fh:
            old = json.load(fh)
        old_fp = {fingerprint(f) for f in (old.get("findings") or [])}
        new = 0
        pre = 0
        for f in report["findings"]:
            f["pre_existing"] = fingerprint(f) in old_fp
            if f.get("waived"):
                continue
            if not f["pre_existing"]:
                new += 1
            else:
                pre += 1
        baseline = {"new": new, "pre_existing": pre}

    md = j.to_markdown(report, baseline)
    if args.md:
        with open(args.md, "w", encoding="utf-8") as fh:
            fh.write(md + "\n")
    if args.svg:
        j.to_svg(args.svg)
    if args.pdf:
        j.to_pdf(args.pdf, report, baseline)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
            fh.write("\n")

    if not args.quiet:
        print(md)
    else:
        c = report["counts"]
        print("%s: %d critical, %d high, %d medium, %d low, %d info%s%s" % (
            os.path.basename(args.board), c.get("critical", 0), c.get("high", 0),
            c.get("medium", 0), c.get("low", 0), c.get("info", 0),
            ("; %d new vs baseline" % baseline["new"]) if baseline else "",
            ("; %d waived" % report.get("waived_count", 0)) if report.get("waived_count") else ""))
        active_findings = [f for f in report["findings"] if not f.get("waived")]
        for f in active_findings[:args.top]:
            where = []
            if f.get("net"):
                where.append(f["net"])
            if f.get("at") and f["at"][0] is not None:
                where.append("(%.1f, %.1f)" % (f["at"][0], f["at"][1]))
            print("  [%s] %s %s - %s" % (
                f["severity"][:4].upper(), f["rule"], " ".join(where), f["title"]))
        gaps = [c["area"] for c in report["coverage"] if not c["judged"]]
        if gaps:
            print("  not judged: " + "; ".join(gaps))
    fail = {s.strip() for s in (args.fail_on or "").split(",") if s.strip()}
    if fail:
        bad = [f for f in report["findings"]
               if not f.get("waived") and f["severity"] in fail
               and not (args.fail_on_new and f.get("pre_existing"))]
        if bad:
            sys.stderr.write("pcb-judge: %d active finding(s) at %s\n" % (
                len(bad), ",".join(sorted(fail))))
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
