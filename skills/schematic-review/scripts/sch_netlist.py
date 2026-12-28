#!/usr/bin/env python3
"""Read a schematic's connections, read-only, into one simple shape for sch_review.py.

    python3 sch_netlist.py FILE            # prints parts and nets as JSON

FILE is one of:
  KiCad         .kicad_sch (needs kicad-cli), or a netlist .net made with `kicad-cli sch export netlist`
  EasyEDA Pro   the project folder, its .eprj3, or one .esch2 page (format v4); nothing has to be open
  Protel 2      a netlist text, as EasyEDA exports it

Shape: {"parts": {ref: {"value", "mpn", "desc", "pins": {number: {"name", "type", "net", "nc"}}}},
        "nets": {name: [[ref, number], ...]}, "notes": [...]}
"""
import collections
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

KICAD_CLI = ("kicad-cli", "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli",
             r"C:\Program Files\KiCad\9.0\bin\kicad-cli.exe")


class NetlistError(Exception):
    pass


def _result(parts, notes):
    nets = collections.OrderedDict()
    for ref in parts:
        for num, pin in parts[ref]["pins"].items():
            if pin["net"]:
                nets.setdefault(pin["net"], []).append([ref, num])
    if not parts:
        raise NetlistError("no parts found; is this the right file?")
    return {"parts": parts, "nets": nets, "notes": notes}


def _pin(name="", kind="", net=None, nc=False):
    return {"name": name or "", "type": (kind or "").lower(), "net": net, "nc": nc}


# ---------------------------------------------------------------------- KiCad
def _sexpr(text):
    stack, token = [[]], re.compile(r'\(|\)|"((?:[^"\\]|\\.)*)"|[^\s()"]+')
    for m in token.finditer(text):
        t = m.group(0)
        if t == "(":
            stack.append([])
        elif t == ")":
            if len(stack) < 2:
                raise NetlistError("this netlist is damaged: a bracket too many")
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(re.sub(r"\\(.)", r"\1", m.group(1)) if m.group(1) is not None else t)
    if len(stack) != 1:
        raise NetlistError("this netlist is cut off")
    return stack[0]


def _kids(node, name):
    return [k for k in node if isinstance(k, list) and k and k[0] == name]


def _get(node, name, default=""):
    k = _kids(node, name)
    return k[0][1] if k and len(k[0]) > 1 and isinstance(k[0][1], str) else default


def _kicad(text):
    tree = _sexpr(text)
    root = next((n for n in tree if isinstance(n, list) and n and n[0] == "export"), None)
    if root is None:
        raise NetlistError("this is not a KiCad netlist (s-expression format)")
    parts, lib = collections.OrderedDict(), {}
    for lp in [p for group in _kids(root, "libparts") for p in _kids(group, "libpart")]:
        lib[(_get(lp, "lib"), _get(lp, "part"))] = [
            (_get(p, "num"), _get(p, "name"), _get(p, "type")) for g in _kids(lp, "pins") for p in _kids(g, "pin")]
    for c in [p for group in _kids(root, "components") for p in _kids(group, "comp")]:
        prop = {_get(p, "name").lower(): _get(p, "value") for p in _kids(c, "property")}
        for f in [f for g in _kids(c, "fields") for f in _kids(g, "field")]:
            prop.setdefault(_get(f, "name").lower(), f[-1] if isinstance(f[-1], str) else "")
        src = (_kids(c, "libsource") or [[]])[0]
        mpn = next((prop[k] for k in ("mpn", "manufacturer part", "manufacturer_part_number", "part number", "mfr. part #")
                    if prop.get(k)), "")
        parts[_get(c, "ref")] = {
            "value": _get(c, "value"), "mpn": mpn,
            "desc": " ".join(x for x in (_get(src, "part"), _get(src, "description") or _get(c, "description"),
                                         prop.get("voltage", "")) if x),
            "dnp": "dnp" in prop,
            "pins": collections.OrderedDict((n, _pin("" if name == "~" else name, kind))
                                            for n, name, kind in lib.get((_get(src, "lib"), _get(src, "part")), []))}
    for net in [n for group in _kids(root, "nets") for n in _kids(group, "net")]:
        for node in _kids(net, "node"):
            part = parts.setdefault(_get(node, "ref"), {"value": "", "mpn": "", "desc": "", "pins": collections.OrderedDict()})
            kind, name = _get(node, "pintype"), _get(node, "pinfunction")
            pin = part["pins"].setdefault(_get(node, "pin"), _pin())
            pin["name"] = pin["name"] or ("" if name == "~" else name)
            pin["type"] = (kind or pin["type"]).lower()
            pin["nc"] = "no_connect" in pin["type"]
            name = _get(net, "name")
            pin["net"] = None if pin["nc"] or name.startswith("unconnected-(") else name
    return _result(parts, [])


def _kicad_sch(path):
    cli = next((c for c in KICAD_CLI if shutil.which(c)), None)
    if not cli:
        raise NetlistError("kicad-cli was not found. In KiCad: File > Export > Netlist, and give me the .net file")
    with tempfile.TemporaryDirectory() as tmp:
        # kicad-cli writes a .kicad_prl beside the schematic it reads, so it gets a copy
        folder, out = os.path.dirname(os.path.abspath(path)), os.path.join(tmp, "sch.net")
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
            for name in files:
                if name.endswith((".kicad_sch", ".kicad_pro")):
                    to = os.path.join(tmp, "copy", os.path.relpath(root, folder))
                    os.makedirs(to, exist_ok=True)
                    shutil.copy(os.path.join(root, name), to)
        p = subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out,
                            os.path.join(tmp, "copy", os.path.basename(path))],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
        if not os.path.isfile(out):
            raise NetlistError("kicad-cli could not export the netlist: %s" % (p.stderr or p.stdout).strip()[-300:])
        with open(out, encoding="utf-8") as fh:
            return _kicad(fh.read())


# ------------------------------------------------------------------- Protel 2
def _protel(text):
    lines = text.replace("\r", "").split("\n")
    parts, i, notes = collections.OrderedDict(), 0, []
    while i < len(lines):
        head = lines[i].strip()
        end = {"[": "]", "(": ")"}.get(head)
        if not end:
            i += 1
            continue
        block = []
        i += 1
        while i < len(lines) and lines[i].strip() != end:
            block.append(lines[i].strip())
            i += 1
        if head == "[":
            field = {}
            for k, v in zip(block[0::2], block[1::2]):
                field[k.lower()] = v
            ref = field.get("designator")
            if ref:
                mpn = field.get("manufacturer part", "")
                parts[ref] = {"value": field.get("value") or field.get("parttype", ""), "mpn": mpn,
                              "desc": " ".join(x for x in (field.get("description", ""), field.get("voltage rating", "")) if x),
                              "pins": collections.OrderedDict()}
        elif block:
            for row in block[1:]:
                m = re.match(r"^(\S+?)-(\S+)\s+(.*?)(?:\s+(\w+))?$", row)
                if not m or m.group(1) not in parts:
                    if row:
                        notes.append("not understood in net %s: %s" % (block[0], row))
                    continue
                part, name = parts[m.group(1)], m.group(3)
                for label in (part["value"], part["mpn"]):       # the row holds "<part type>-<pin name>"
                    if label and name.startswith(label + "-"):
                        name = name[len(label) + 1:]
                        break
                else:
                    name = name.rsplit("-", 1)[-1] or name[-1:]
                part["pins"][m.group(2)] = _pin("" if name == m.group(2) else name, m.group(4), block[0])
        i += 1
    if parts:
        notes.append("a Protel netlist leaves out pins without a net, so open pins were not judged")
    return _result(parts, notes)


# ---------------------------------------------------------------- EasyEDA Pro
def _v4(text):
    docs = []
    for line in text.split("\n"):
        if "||" not in line:
            continue
        head, body = line.split("||", 1)
        try:
            head = json.loads(head)
            body = body.strip().rstrip("|")
            body = json.loads(body) if body else None
        except ValueError:
            continue
        if head.get("type") == "DOCHEAD":
            docs.append((body.get("docType"), body.get("uuid"), {}))
        elif docs:
            docs[-1][2][(head["type"], head.get("id"))] = body      # the last record of an id wins
    return docs


def _attrs(doc):
    out = collections.defaultdict(dict)
    for (kind, _), v in doc.items():
        if kind == "ATTR" and v:
            out[v.get("parentId")][v.get("key")] = v.get("value")
    return out


def _turn(x, y, comp):
    r = int(round((comp.get("rotation") or 0) / 90.0)) % 4
    for _ in range(r):
        x, y = -y, x                       # counterclockwise, before the mirror
    if comp.get("isMirror"):
        x = -x
    return round((comp.get("x") or 0) + x, 2), round((comp.get("y") or 0) + y, 2)


def _easyeda(paths):
    parts, notes = collections.OrderedDict(), []
    parent, names, place = {}, collections.defaultdict(set), []

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def join(a, b):
        parent[find(a)] = find(b)

    for number, path in enumerate(paths):
        with open(path, encoding="utf-8", errors="replace") as fh:
            docs = _v4(fh.read())
        symbols = {u: d for t, u, d in docs if t == "SYMBOL"}
        devices = {u: d for t, u, d in docs if t == "DEVICE"}
        for page in [d for t, _, d in docs if t == "SCH_PAGE"]:
            attrs, lines, ends = _attrs(page), collections.defaultdict(list), []
            for (kind, _), v in page.items():
                if kind == "LINE" and v and v.get("lineGroup"):
                    lines[v["lineGroup"]].append((v["startX"], v["startY"], v["endX"], v["endY"]))
            for (kind, i), v in page.items():
                if kind == "WIRE" and v:
                    join(("w", number, i), ("w", number, i))
                    net = attrs[i].get("NET") or attrs[i].get("Name")
                    if net:
                        names[("w", number, i)].add(net)
            for (kind, i), v in page.items():
                if kind != "COMPONENT" or not v:
                    continue
                a = attrs[i]
                sym = symbols.get(a.get("Symbol"), {})
                meta = sym.get(("META", "META")) or {}
                sa, kindof = _attrs(sym), meta.get("docType")
                pins = [(sa[p].get("Pin Number") or "", sa[p].get("Pin Name") or "", sa[p].get("Pin Type") or "", p, q)
                        for (k, p), q in sym.items() if k == "PIN" and q and q.get("partId") in (None, "", v.get("partId"))]
                if kindof in (18, 19):                       # power symbol, or a net port
                    net = a.get("Global Net Name") or a.get("Name")
                    for _, _, _, p, q in pins:
                        node = ("f", number, i, p)
                        ends.append((node, _turn(q["x"], q["y"], v)))
                        find(node)
                        if net:
                            names[node].add(net)
                    continue
                ref = a.get("Designator")
                if kindof != 2 or not ref:
                    continue
                dev = ((devices.get(a.get("Device"), {}).get(("META", "META")) or {}).get("attributes") or {})
                get = lambda k: a.get(k) or dev.get(k) or ""  # noqa: E731
                part = parts.setdefault(ref, {"value": get("Value") or get("Manufacturer Part") or meta.get("title", ""),
                                              "mpn": get("Manufacturer Part"),
                                              "desc": " ".join(x for x in (meta.get("description") or "", get("Voltage Rating"),
                                                                           get("Rated Voltage")) if x),
                                              "dnp": str(get("Add into BOM")).lower() == "no",
                                              "pins": collections.OrderedDict()})
                for num, name, ptype, p, q in pins:
                    node = ("p", ref, num)
                    ends.append((node, _turn(q["x"], q["y"], v)))
                    find(node)
                    own = attrs.get(i + p, {})
                    part["pins"][num] = _pin("" if name == num else name, ptype, None, "NO_CONNECT" in json.dumps(own))
                    place.append((node, part["pins"][num]))
            spots = collections.defaultdict(list)
            for node, xy in ends:
                spots[xy].append(node)
            for group in spots.values():                     # pin on pin, or pin on a power symbol
                for other in group[1:]:
                    join(group[0], other)
            tips = collections.defaultdict(list)
            for wid, segs in lines.items():
                if ("w", number, wid) not in parent:
                    continue
                for x1, y1, x2, y2 in segs:
                    for x, y in ((x1, y1), (x2, y2)):
                        tips[(round(x, 2), round(y, 2))].append(("w", number, wid))
            for group in tips.values():
                for other in group[1:]:
                    join(group[0], other)
            for xy, group in spots.items():
                if xy in tips:
                    join(group[0], tips[xy][0])
    label = {}
    for node, found in names.items():                        # the same name is the same net, on every page
        for n in found:
            key = ("n", n)
            join(node, key)
    for node in list(parent):
        if node[0] == "n":
            label.setdefault(find(node), []).append(node[1])
    for root, found in label.items():
        if len(set(found)) > 1:
            notes.append("one net carries several names: %s" % ", ".join(sorted(set(found))))
    members = collections.Counter(find(node) for node, _ in place)
    serial = {}
    for node, pin in place:
        root = find(node)
        if root in label:
            pin["net"] = sorted(label[root])[0]
        elif members[root] > 1:
            pin["net"] = serial.setdefault(root, "$net%d" % (len(serial) + 1))
    return _result(parts, notes)


def load(path):
    """Read any supported file. Raises NetlistError with a sentence the user can act on."""
    if not os.path.exists(path):
        raise NetlistError("%s does not exist" % path)
    low = path.lower()
    if os.path.isdir(path) or low.endswith(".eprj3"):
        folder = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
        pages = sorted(glob.glob(os.path.join(glob.escape(folder), "sch", "**", "*.esch2"), recursive=True)
                       or glob.glob(os.path.join(glob.escape(folder), "*.esch2")))
        if not pages:
            raise NetlistError("%s holds no .esch2 schematic page" % folder)
        schematics = sorted({os.path.dirname(p) for p in pages})
        if len(schematics) > 1:
            raise NetlistError("this project holds several schematics; give one folder: %s" % ", ".join(schematics))
        return _easyeda(pages)
    if low.endswith(".esch2"):
        return _easyeda([path])
    if low.endswith(".kicad_sch"):
        return _kicad_sch(path)
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    if text.lstrip().startswith("{"):                        # the wrapper of the EasyEDA command line
        try:
            text = json.loads(text)["value"]
        except (ValueError, KeyError, TypeError):
            raise NetlistError("%s is JSON, but not an exported netlist" % path)
        if not isinstance(text, str):
            raise NetlistError("%s is JSON, but not an exported netlist" % path)
    if text.lstrip().startswith("(export"):
        return _kicad(text)
    if "PROTEL NETLIST" in text[:200].upper():
        return _protel(text)
    raise NetlistError("%s is not a format this reader knows; see the top of sch_netlist.py" % path)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        print(__doc__)
        sys.exit(2)
    try:
        json.dump(load(sys.argv[1]), sys.stdout, indent=1, ensure_ascii=False)
    except NetlistError as e:
        print("error: %s" % e, file=sys.stderr)
        sys.exit(2)
