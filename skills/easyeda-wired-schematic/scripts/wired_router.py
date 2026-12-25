#!/usr/bin/env python3
#!/usr/bin/env python3
"""Plan a schematic with real wires for EasyEDA Pro from a design file.

usage: wired_router.py DESIGN.json GEO.json OUTDIR

Every connection inside a page becomes an orthogonal wire found by A* on a 5-unit grid (bends and crossings cost
extra, wires never overlap or turn on a foreign wire, and they leave each pin outward). Power nets get Ground/Power
symbols (one per group of adjacent pins, or one per "cluster" of pins wired together); a signal that also appears on
another page ends in a short wire that carries its net name. Each local net shows its name once, on its longest wire.

Writes OUTDIR/wired_plan.json (parts, wires, flags, no-connect pins per page), OUTDIR/intended_nets.json (pins per net,
as REF-PIN, for cmpnet.py) and OUTDIR/wired_<page>.png previews. Exit 1 when a net could not be routed.
Units: EasyEDA schematic units (10 mil), y up. Rotation is CCW and is applied before the x-mirror.
See references/design-format.md for DESIGN.json.
"""
import heapq, json, math, sys
from pathlib import Path

if len(sys.argv) != 4:
    raise SystemExit(__doc__)
DESIGN = json.load(open(sys.argv[1]))
GEO = json.load(open(sys.argv[2]))
GEO.update(DESIGN.get('geo', {}))
OUT = Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
POWER = DESIGN.get('power', {'GND': 'Ground'})
G = 5                                                                     # router grid

CONN = {}
for ref, p in DESIGN['parts'].items():
    key = p.get('geo') or p['lcsc']
    if key not in GEO:
        raise SystemExit(f'{ref}: no symbol geometry for {key} (run easyeda-pro-cli js/lcsc.js and add it to GEO.json)')
    pins = {str(k): v for k, v in p['pins'].items()}
    missing = sorted({q[0] for q in GEO[key]['pins']} - set(pins), key=lambda n: (len(n), n))
    if missing:
        raise SystemExit(f'{ref}: pins {missing} have no net (use null for a no-connect)')
    CONN[ref] = (key, pins)

# ref: [x, y, rot, mirror] or [x, y, 'h'|'h-'|'v'|'v-']. 'h' = pin 1 left, 'h-' = pin 1 right, 'v' = pin 1 bottom, 'v-' = pin 1 top.
O2 = {'h': (0, False), 'h-': (180, False), 'v': (90, False), 'v-': (270, False)}
PAGES = {pg: {r: tuple(v) for r, v in d['place'].items()} for pg, d in DESIGN['pages'].items()}
CLUSTERS = {pg: [(n, m) for n, m in d.get('clusters', [])] for pg, d in DESIGN['pages'].items()}
STUB_AT = {(pg, net): pin for pg, d in DESIGN['pages'].items() for net, pin in d.get('stubs', {}).items()}
_placed = [r for pg in PAGES.values() for r in pg]
for r in DESIGN['parts']:
    if _placed.count(r) != 1:
        raise SystemExit(f'{r} is placed {_placed.count(r)} times (every part goes on exactly one page)')
PINCOUNT = {}
for _, (_, _pins) in CONN.items():
    for _net in _pins.values():
        if _net:
            PINCOUNT[_net] = PINCOUNT.get(_net, 0) + 1
for _net, _n in sorted(PINCOUNT.items()):
    if _n == 1 and _net not in POWER:
        print(f'note: net {_net} has one pin in the whole design (it gets a named stub; check it is meant to)')
PAGE_BOX = tuple(DESIGN.get('page_box', (40, 40, 1130, 790)))
TITLE = tuple(DESIGN.get('title_block', (455, 30, 1150, 205)))


def rot(v, deg):
    a = math.radians(deg)
    return (round(v[0] * math.cos(a) - v[1] * math.sin(a), 6), round(v[0] * math.sin(a) + v[1] * math.cos(a), 6))


SIDE = {'left': (-1, 0), 'right': (1, 0), 'top': (0, 1), 'bottom': (0, -1)}


def part_geom(ref, spec):
    x, y = spec[0], spec[1]
    if isinstance(spec[2], str):
        r, m = O2[spec[2]]
    else:
        r, m = spec[2], spec[3]
    lcsc = CONN[ref][0]
    g = GEO[lcsc]

    def tf(p):
        q = rot(p, r)
        return (-q[0] if m else q[0], q[1])
    pins = {}
    for num, _, px, py, side, _ in g['pins']:
        q = tf((px, py))
        o = tf(SIDE[side])
        pins[num] = (x + q[0], y + q[1], (round(o[0]), round(o[1])))
    b = g['bbox']
    cs = [tf((bx, by)) for bx in (b['minX'], b['maxX']) for by in (b['minY'], b['maxY'])]
    bb = (x + min(c[0] for c in cs), y + min(c[1] for c in cs), x + max(c[0] for c in cs), y + max(c[1] for c in cs))
    return {'ref': ref, 'lcsc': lcsc, 'x': x, 'y': y, 'rot': r, 'mirror': m, 'pins': pins, 'bb': bb,
            'two': len(g['pins']) == 2}


def cell(p):
    return (round(p[0] / G), round(p[1] / G))


def textlen(net):
    return len(net) * 7 + 10


class Page:
    def __init__(self, name):
        self.name = name
        self.parts = {ref: part_geom(ref, s) for ref, s in PAGES[name].items()}
        for ref, p in self.parts.items():
            for num, (px, py, _) in p['pins'].items():
                if px % G or py % G:
                    raise SystemExit(f'{name}: {ref}.{num} off grid at {px},{py}')
        self.block = set()           # statically blocked cells
        self.own = {}                # cell -> net reserved for that net only
        self.occ = {}                # cell -> {net: set of 'H'/'V'}
        self.node = {}               # cell -> net (pin ends, bends, junctions, ends)
        self.segs = {}               # net -> list of (p, q) straight segments in cells
        self.flags, self.stubs, self.fail, self.failkeys = [], [], [], []
        self.pinnet = {}
        for ref, p in self.parts.items():
            conn = CONN[ref][1]
            for num, (px, py, o) in p['pins'].items():
                self.pinnet[(ref, num)] = conn[num]
        self._static()

    # ------------------------------------------------------------------ obstacles
    def _box(self, x0, y0, x1, y1):
        return {(cx, cy) for cx in range(math.floor(x0 / G), math.ceil(x1 / G) + 1)
                for cy in range(math.floor(y0 / G), math.ceil(y1 / G) + 1)}

    def _static(self):
        X0, Y0, X1, Y1 = PAGE_BOX
        self.bounds = (X0 // G, Y0 // G, X1 // G, Y1 // G)
        self.block |= self._box(*TITLE)
        for ref, p in self.parts.items():
            x0, y0, x1, y1 = p['bb']
            sides = {o for _, _, o in p['pins'].values()}
            # keep the box 10 inside every pin end, then pad: 5 on sides with pins, 15 (text) elsewhere
            for px, py, o in p['pins'].values():
                if o == (1, 0): x1 = min(x1, px - 10)
                if o == (-1, 0): x0 = max(x0, px + 10)
                if o == (0, 1): y1 = min(y1, py - 10)
                if o == (0, -1): y0 = max(y0, py + 10)
            pl = 5 if (-1, 0) in sides else 10
            pr = 5 if (1, 0) in sides else 10
            pt = 5 if (0, 1) in sides else 15
            pb = 5 if (0, -1) in sides else 15
            self.block |= self._box(x0 - pl, y0 - pb, x1 + pr, y1 + pt)
        for (ref, num), net in self.pinnet.items():
            px, py, o = self.parts[ref]['pins'][num]
            c = cell((px, py))
            self.block.discard(c)
            self.own[c] = net or '__NC__'
            self.node[c] = net or '__NC__'

    def _ibox(self, x0, y0, x1, y1):
        return {(cx, cy) for cx in range(math.ceil(x0 / G), math.floor(x1 / G) + 1)
                for cy in range(math.ceil(y0 / G), math.floor(y1 / G) + 1)}

    def free_static(self, c, net=None):
        x0, y0, x1, y1 = self.bounds
        if not (x0 <= c[0] <= x1 and y0 <= c[1] <= y1):
            return False
        if c in self.block:
            return False
        o = self.own.get(c)
        if o is not None and o != net:
            return False
        if c in self.node and self.node[c] != net:
            return False
        if net is None and (c in self.occ):
            return False
        return True

    def reserve(self, cells, net=None):
        for c in cells:
            if net is None:
                self.block.add(c)
            else:
                self.own[c] = net

    # ------------------------------------------------------------------ wires bookkeeping
    def add_path(self, net, cells):
        """cells: list of grid cells, consecutive orthogonal neighbours."""
        if len(cells) < 2:
            return
        for a, b in zip(cells, cells[1:]):
            d = 'H' if a[1] == b[1] else 'V'
            for c in (a, b):
                self.occ.setdefault(c, {}).setdefault(net, set()).add(d)
        # corner points
        pts = [cells[0]]
        for i in range(1, len(cells) - 1):
            a, b, c = cells[i - 1], cells[i], cells[i + 1]
            if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
                pts.append(b)
        pts.append(cells[-1])
        for c in pts:
            self.node[c] = net
        # split an existing own segment if the path ends on its middle
        for end in (cells[0], cells[-1]):
            self._split(net, end)
        S = self.segs.setdefault(net, [])
        for a, b in zip(pts, pts[1:]):
            S.append((a, b))

    def _split(self, net, c):
        S = self.segs.get(net, [])
        for i, (a, b) in enumerate(S):
            if c in (a, b):
                continue
            if a[0] == b[0] == c[0] and min(a[1], b[1]) < c[1] < max(a[1], b[1]) or \
               a[1] == b[1] == c[1] and min(a[0], b[0]) < c[0] < max(a[0], b[0]):
                S[i] = (a, c)
                S.append((c, b))
                return

    # ------------------------------------------------------------------ router
    def route(self, net, start, sdir, targets, tree):
        """A* from start (first move along sdir) to any cell in tree (set) or targets {cell: required entry dir}."""
        DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        tgt_cells = set(tree) | set(targets)
        if not tgt_cells:
            return None

        def h(c):
            return min(abs(c[0] - t[0]) + abs(c[1] - t[1]) for t in tgt_cells) if len(tgt_cells) < 40 else 0

        def ok_enter(c, d, net):
            if not self.free_static(c, net) and c not in tree and c not in targets:
                return False
            occ = self.occ.get(c, {})
            orient = 'H' if d[1] == 0 else 'V'
            for n, ds in occ.items():
                if n == net:
                    continue
                if orient in ds:
                    return False
            # spacing: no parallel foreign wire one grid step to the side
            side = [(c[0], c[1] + 1), (c[0], c[1] - 1)] if orient == 'H' else [(c[0] + 1, c[1]), (c[0] - 1, c[1])]
            for s in side:
                for n, ds in self.occ.get(s, {}).items():
                    if n != net and orient in ds:
                        return False
                if s in self.node and self.node[s] not in (net, '__NC__') and s not in self.occ:
                    pass
            return True

        def crossing(c, net):
            return any(n != net for n in self.occ.get(c, {}))

        first = (start[0] + sdir[0], start[1] + sdir[1])
        if first in tgt_cells and (first not in targets or targets[first] == sdir) and first not in self.own or \
           (first in tree):
            pass
        if not ok_enter(first, sdir, net):
            return None
        pq = [(1 + h(first), 1, first, sdir, (start, first))]
        best = {(first, sdir): 1}
        prev = {(first, sdir): (start, None)}
        it = 0
        while pq:
            it += 1
            if it > 200000:
                return None
            f, g, c, d, _ = heapq.heappop(pq)
            if best.get((c, d), 1e9) < g:
                continue
            if c in tree or (c in targets and targets[c] == d):
                # rebuild
                path = [c]
                key = (c, d)
                while True:
                    pc, pd = prev[key]
                    path.append(pc)
                    if pd is None:
                        break
                    key = (pc, pd)
                return path[::-1]
            for nd in DIRS:
                if nd == (-d[0], -d[1]):
                    continue
                turn = nd != d
                if turn:
                    # cannot turn on a foreign wire or on an off-10 grid point if avoidable
                    if crossing(c, net):
                        continue
                    if c in self.own and self.own[c] != net:
                        continue
                n2 = (c[0] + nd[0], c[1] + nd[1])
                if n2 in targets and targets[n2] != nd and n2 not in tree:
                    continue
                if not ok_enter(n2, nd, net):
                    continue
                cost = 1 + (6 if turn else 0) + (10 if crossing(n2, net) else 0)
                off10 = (n2[1] % 2) if nd[1] == 0 else (n2[0] % 2)
                cost += off10
                ng = g + cost
                if ng < best.get((n2, nd), 1e9):
                    best[(n2, nd)] = ng
                    prev[(n2, nd)] = (c, d)
                    heapq.heappush(pq, (ng + h(n2), ng, n2, nd, None))
        return None

    def connect(self, net, terms):
        """terms: list of (cell, exit dir away from the terminal). Returns True when all joined."""
        tree = {terms[0][0]}
        tree_targets = {}
        done = [terms[0]]
        rest = terms[1:]
        while rest:
            # nearest remaining terminal to the tree
            rest.sort(key=lambda t: min(abs(t[0][0] - c[0]) + abs(t[0][1] - c[1]) for c in tree))
            t = rest.pop(0)
            # the tree's terminal cells may only be entered against their exit direction
            targets = {}
            treecells = set()
            for c in tree:
                if c in self.occ and net in self.occ[c]:
                    treecells.add(c)
            for tc, td in done:
                if tc not in treecells:
                    targets[tc] = (-td[0], -td[1])
            path = self.route(net, t[0], t[1], targets, treecells)
            if path is None:
                return False
            self.add_path(net, path)
            tree |= set(path)
            done.append(t)
        return True


# ---------------------------------------------------------------------------------------------- planning
def flag_box(kind, a, r=0):
    x, y = a
    b = (-10, -25, 10, -5) if kind == 'Ground' else (-20, 5, 20, 35)
    cs = [rot((bx, by), r) for bx in (b[0], b[2]) for by in (b[1], b[3])]
    return (x + min(c[0] for c in cs), y + min(c[1] for c in cs), x + max(c[0] for c in cs), y + max(c[1] for c in cs))


def flag_appr(kind, r):
    """direction from the anchor toward where the wire comes from"""
    base = (0, 1) if kind == 'Ground' else (0, -1)
    v = rot(base, r)
    return (round(v[0]), round(v[1]))


def plan_page(name, first=()):
    P = Page(name)
    nets_here = {}
    for (ref, num), net in P.pinnet.items():
        if net:
            nets_here.setdefault(net, []).append((ref, num))
    # page-crossing signal nets
    pages_of = {}
    for pg in PAGES:
        for ref in PAGES[pg]:
            for net in CONN[ref][1].values():
                if net:
                    pages_of.setdefault(net, set()).add(pg)
    # a net that leaves the page, or has a single pin in the whole design, ends in a short wire carrying its name
    cross = sorted(n for n in nets_here if n not in POWER and (len(pages_of[n]) > 1 or PINCOUNT[n] == 1))
    work = []          # (net, terminals, flagkind or None)

    # 1. named page-link stubs
    for net in cross:
        pins = nets_here[net]
        choice = STUB_AT.get((name, net))
        cand = [tuple(choice.split('.'))] if choice else pins
        L = max(40, math.ceil(textlen(net) / 10) * 10)
        placed = None
        for ref, num in cand:
            px, py, o = P.parts[ref]['pins'][num]
            cells = [cell((px + o[0] * k, py + o[1] * k)) for k in range(G, L + 1, G)]
            if o[1] == 0:
                tb = P._ibox(min(px, px + o[0] * L) + 5, py + 3, max(px, px + o[0] * L), py + 8)
            else:
                tb = P._ibox(px - 8, min(py, py + o[1] * L) + 5, px - 3, max(py, py + o[1] * L))
            if all(P.free_static(c, net) for c in cells) and not (tb & P.block):
                placed = (ref, num, px, py, o, L, cells, tb)
                break
        if not placed:
            P.fail.append(f'stub {net}')
            continue
        ref, num, px, py, o, L, cells, tb = placed
        P.add_path(net, [cell((px, py))] + cells)
        P.reserve(tb)
        P.stubs.append({'net': net, 'pts': [[px, py], [px + o[0] * L, py + o[1] * L]]})
        others = [(r, n) for r, n in pins if (r, n) != (ref, num)]
        if others:
            terms = [(cell((px + o[0] * L, py + o[1] * L)), (-o[0], -o[1]))]
            terms += [(cell(P.parts[r]['pins'][n][:2]), P.parts[r]['pins'][n][2]) for r, n in others]
            work.append((net, terms, None, None))

    # 2. power clusters
    used = set()
    clusters = []
    for net, members in CLUSTERS[name]:
        pins = [tuple(m.split('.')) for m in members]
        used |= set(pins)
        clusters.append((net, pins))
    for net in POWER:
        byref = {}
        for ref, num in nets_here.get(net, []):
            if (ref, num) not in used:
                byref.setdefault(ref, []).append((ref, num))
        for ref, pins in byref.items():
            # split a part's pins into groups of adjacent pins on one side (no other pin between)
            groups = []
            for side in {P.parts[ref]['pins'][n][2] for _, n in pins}:
                sp = sorted([p for p in pins if P.parts[ref]['pins'][p[1]][2] == side],
                            key=lambda p: (P.parts[ref]['pins'][p[1]][0], P.parts[ref]['pins'][p[1]][1]))
                allside = sorted([n for n, v in P.parts[ref]['pins'].items() if v[2] == side],
                                 key=lambda n: (P.parts[ref]['pins'][n][0], P.parts[ref]['pins'][n][1]))
                cur = []
                for n in allside:
                    if (ref, n) in sp:
                        cur.append((ref, n))
                    else:
                        if cur: groups.append(cur)
                        cur = []
                if cur: groups.append(cur)
            for gp in groups:
                clusters.append((net, gp))

    # 3. ordinary local nets
    for net, pins in nets_here.items():
        if net in POWER or net in cross:
            continue
        terms = [(cell(P.parts[r]['pins'][n][:2]), P.parts[r]['pins'][n][2]) for r, n in pins]
        work.append((net, terms, None, None))
    for net, pins in clusters:
        work.append((net, [(cell(P.parts[r]['pins'][n][:2]), P.parts[r]['pins'][n][2]) for r, n in pins], POWER[net], pins))

    def span(w):
        cs = [t[0] for t in w[1]]
        return (max(c[0] for c in cs) - min(c[0] for c in cs)) + (max(c[1] for c in cs) - min(c[1] for c in cs))

    # flags of single-pin clusters that point straight at their symbol go first (they are short and fixed)
    work.sort(key=lambda w: (w[2] is None, span(w)))
    order = [w for w in work if w[2] is not None] + sorted([w for w in work if w[2] is None], key=span)
    pri = [w for f in first for w in order if (w[0], tuple(w[3] or ())) == f]
    order = pri + [w for w in order if w not in pri]
    for net, terms, kind, pins in order:
        if kind is None:
            if not P.connect(net, list(terms)):
                P.fail.append(f'net {net}')
                P.failkeys.append((net, ()))
            continue
        # place the symbol, then wire the cluster to it
        cands = flag_candidates(P, kind, pins)
        ok = False
        for a, fr in cands[:60]:
            fb = P._box(*flag_box(kind, a, fr))
            if fb & P.block or any(c in P.occ or (c in P.own) for c in fb):
                continue
            ac = cell(a)
            if ac in P.occ or ac in P.node or ac in P.own or ac in P.block or not P.free_static(ac, net):
                continue
            appr = flag_appr(kind, fr)
            snap = ({k: (dict(v) if isinstance(v, dict) else v) for k, v in P.occ.items()}, dict(P.node),
                    {k: list(v) for k, v in P.segs.items()})
            P.own[ac] = net
            P.node[ac] = net
            saved_block = set(P.block)
            P.block |= fb
            if P.connect(net, [(ac, appr)] + list(terms)):
                P.flags.append({'type': kind, 'net': net, 'x': a[0], 'y': a[1], 'rot': fr})
                ok = True
                break
            P.occ, P.node, P.segs = snap[0], snap[1], {k: v for k, v in snap[2].items()}
            P.occ = {k: {n: set(s) for n, s in v.items()} for k, v in P.occ.items()}
            P.block = saved_block
            del P.own[ac]
        if not ok:
            P.fail.append(f'{kind} {net} {pins}')
            P.failkeys.append((net, tuple(pins)))
    return P


def flag_candidates(P, kind, pins):
    pts = [P.parts[r]['pins'][n] for r, n in pins]
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = {}
    for px, py, o in pts:
        for k in range(10, 90, 10):
            bx, by = px + o[0] * k, py + o[1] * k
            for d1 in range(-60, 70, 10):
                for d2 in (0, -10, 10, -20, 20, -30, 30):
                    for fr in (0, 90, 270, 180):
                        if fr in (0, 180):
                            a = (bx + d2, by + d1)
                        else:
                            a = (bx + d1, by + d2)
                        appr = flag_appr(kind, fr)
                        # the symbol must hang away from the pin it serves
                        if kind == 'Ground':
                            pen = {0: 0, 90: 35, 270: 35, 180: 80}[fr]
                        else:   # a power symbol may point along a horizontal pin
                            along = (o[1] == 0) and appr == (-o[0], -o[1])
                            pen = 0 if (fr == 0 or along) else (80 if fr == 180 else 35)
                        sc = abs(a[0] - cx) + abs(a[1] - cy) + pen
                        if (appr[0] * (px - a[0]) + appr[1] * (py - a[1])) < 0:
                            continue
                        if (a, fr) not in out or out[(a, fr)] > sc:
                            out[(a, fr)] = sc
    return sorted(out, key=lambda k: out[k])


# ---------------------------------------------------------------------------------------------- output
def chains(P, net, extra=()):
    """Split a net's segments into polylines between node points (pins, junctions, ends)."""
    segs = list(P.segs.get(net, []))
    pts = {q for sg in segs for q in sg}
    changed = True
    while changed:
        changed = False
        for i, (a, b) in enumerate(segs):
            for c in pts:
                if c in (a, b):
                    continue
                if a[0] == b[0] == c[0] and min(a[1], b[1]) < c[1] < max(a[1], b[1]) or \
                   a[1] == b[1] == c[1] and min(a[0], b[0]) < c[0] < max(a[0], b[0]):
                    segs[i] = (a, c); segs.append((c, b)); changed = True
                    break
            if changed:
                break
    deg = {}
    for a, b in segs:
        deg[a] = deg.get(a, 0) + 1
        deg[b] = deg.get(b, 0) + 1
    pinpts = {cell(P.parts[r]['pins'][n][:2]) for (r, n), nn in P.pinnet.items() if nn == net}
    stop = {c for c, d in deg.items() if d != 2} | pinpts | {cell(q) for q in extra}
    adj = {}
    for i, (a, b) in enumerate(segs):
        adj.setdefault(a, []).append((i, b))
        adj.setdefault(b, []).append((i, a))
    used = set()
    out = []
    for s in list(stop) + list(deg):
        for i, nb in adj.get(s, []):
            if i in used:
                continue
            line = [s]
            used.add(i)
            cur = nb
            line.append(cur)
            while cur not in stop:
                nxt = [(j, q) for j, q in adj[cur] if j not in used]
                if not nxt:
                    break
                j, q = nxt[0]
                used.add(j)
                cur = q
                line.append(cur)
            out.append([[c[0] * G, c[1] * G] for c in line])
    return out


def main():
    plan = {}
    allfail = []
    for name in PAGES:
        first, best = [], None
        for attempt in range(12):
            P = plan_page(name, first)
            if best is None or len(P.fail) < len(best.fail):
                best = P
            if not P.fail:
                break
            first = [k for k in P.failkeys if k not in first] + first
        P = best
        stubnets = {s['net'] for s in P.stubs}
        wires = []
        for net in P.segs:
            ex = [st['pts'][1] for st in P.stubs if st['net'] == net]
            for ch in chains(P, net, ex):
                wires.append({'net': net, 'pts': ch})
        # name: page-link stubs carry the name; the longest chain of each local signal net carries it once
        for w in wires:
            w['name'] = None
        bynet = {}
        for w in wires:
            bynet.setdefault(w['net'], []).append(w)
        for net, ws in bynet.items():
            if net in POWER:
                continue
            if net in stubnets:
                st = next(s for s in P.stubs if s['net'] == net)
                hit = [w for w in ws if sorted(map(tuple, (w['pts'][0], w['pts'][-1]))) == sorted(map(tuple, st['pts'])) and len(w['pts']) == 2]
                if len(hit) != 1:
                    # another branch joined the stub on its way out, so the stub became part of a longer chain:
                    # name the chain that runs through the stub's free end instead
                    hit = [w for w in ws if list(st['pts'][1]) in [list(q) for q in w['pts']]][:1]
                if len(hit) != 1:
                    raise SystemExit(f'{name}: stub {net} is not a single wire')
                hit[0]['name'] = net
                continue
            longest = max(ws, key=lambda w: sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(w['pts'], w['pts'][1:])))
            longest['name'] = net
        nc = [f'{r}.{n}' for (r, n), net in P.pinnet.items() if net is None]
        plan[name] = {'parts': {r: {'lcsc': p['lcsc'], 'name': GEO[p['lcsc']]['name'], 'x': p['x'], 'y': p['y'], 'rot': p['rot'],
                                    'mirror': p['mirror'], 'pins': {k: v[:2] for k, v in p['pins'].items()}}
                                for r, p in P.parts.items()},
                      'wires': wires, 'flags': P.flags, 'nc': nc, 'fail': P.fail}
        draw(P, wires, OUT / f'wired_{name}.png')
        print(name, 'parts', len(P.parts), 'wires', len(wires), 'flags', len(P.flags), 'FAIL' if P.fail else 'ok', P.fail)
        allfail += P.fail
    for pg, d in plan.items():
        d['existing'] = {r: True for r in d['parts'] if DESIGN['parts'][r].get('existing')}
    json.dump(plan, open(OUT / 'wired_plan.json', 'w'), indent=0)
    nets = {}
    for ref, (_, pins) in CONN.items():
        for n, net in pins.items():
            if net:
                nets.setdefault(net, []).append(f'{ref}-{n}')
    json.dump({k: sorted(v) for k, v in sorted(nets.items())}, open(OUT / 'intended_nets.json', 'w'), indent=0)
    bad = check(plan, nets)
    print('\n'.join(bad) if bad else f'plan check: all {len(nets)} nets formed, no wire end inside another segment')
    allfail += bad
    return 1 if allfail else 0


def check(plan, want):
    """Re-derive connectivity from the plan alone (wires, pins, symbols, names) and compare with the design."""
    par = {}
    def f(a):
        while par.setdefault(a, a) != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    def u(a, b): par[f(a)] = f(b)
    errs = []
    for pg, d in plan.items():
        for w in d['wires']:
            P_ = [(pg, tuple(p)) for p in w['pts']]
            for a, b in zip(P_, P_[1:]): u(a, b)
            if w['name']: u(P_[0], ('NAME', w['net']))   # only visible names count, so a gap in the drawing fails
        for fl in d['flags']: u((pg, (fl['x'], fl['y'])), ('NAME', fl['net']))
        for ref, p in d['parts'].items():
            for n, xy in p['pins'].items(): u(('PIN', ref, n), (pg, tuple(xy)))
        segs = [(tuple(a), tuple(b)) for w in d['wires'] for a, b in zip(w['pts'], w['pts'][1:])]
        pts = {tuple(w['pts'][i]) for w in d['wires'] for i in (0, -1)}
        pts |= {tuple(xy) for p in d['parts'].values() for xy in p['pins'].values()} | {(fl['x'], fl['y']) for fl in d['flags']}
        for e in pts:
            for a, b in segs:
                if e in (a, b): continue
                if (a[0] == b[0] == e[0] and min(a[1], b[1]) < e[1] < max(a[1], b[1])) or (a[1] == b[1] == e[1] and min(a[0], b[0]) < e[0] < max(a[0], b[0])):
                    errs.append(f'{pg}: point {e} lies inside segment {a}-{b} (EasyEDA would not connect it)')
    got = {}
    for k in list(par):
        if k[0] == 'PIN': got.setdefault(f(k), set()).add(f'{k[1]}-{k[2]}')
    have = {frozenset(v) for v in got.values()}
    for net, pins in want.items():
        if frozenset(pins) not in have: errs.append(f'plan check: net {net} not formed exactly')
    return errs


def draw(P, wires, fn):
    from PIL import Image, ImageDraw
    S = 1.6
    W, H = 1170, 827
    im = Image.new('RGB', (int(W * S), int(H * S)), 'white')
    g = ImageDraw.Draw(im)
    T = lambda x, y: (x * S, (H - y) * S)
    g.rectangle([T(TITLE[0], TITLE[3]), T(TITLE[2], TITLE[1])], outline='#cccccc')
    for ref, p in P.parts.items():
        x0, y0, x1, y1 = p['bb']
        g.rectangle([T(x0, y1), T(x1, y0)], outline='#aa2222')
        g.text(T(x0, y1 + 9), ref, fill='#aa2222')
        for num, (px, py, o) in p['pins'].items():
            g.line([T(px, py), T(px - o[0] * 10, py - o[1] * 10)], fill='#aa2222')
            net = P.pinnet[(ref, num)]
            if net is None:
                g.line([T(px - 3, py - 3), T(px + 3, py + 3)], fill='green'); g.line([T(px - 3, py + 3), T(px + 3, py - 3)], fill='green')
    for w in wires:
        pts = [T(*q) for q in w['pts']]
        g.line(pts, fill='#118811', width=2)
        if w['name']:
            a, b = w['pts'][0], w['pts'][1]
            g.text(T((a[0] + b[0]) / 2 - 10, (a[1] + b[1]) / 2 + 9), w['name'], fill='#1133cc')
    deg = {}
    for w in wires:
        for q in (w['pts'][0], w['pts'][-1]):
            deg[tuple(q)] = deg.get(tuple(q), 0) + 1
    for q, d in deg.items():
        if d >= 3:
            g.ellipse([T(q[0] - 2.5, q[1] + 2.5), T(q[0] + 2.5, q[1] - 2.5)], fill='#118811')
    for f in P.flags:
        x, y = f['x'], f['y']
        if f['rot']:
            b = flag_box(f['type'], (x, y), f['rot'])
            g.rectangle([T(b[0], b[3]), T(b[2], b[1])], outline='black')
            g.text(T(b[0], b[3] + 9), f['net'][:4], fill='black')
        elif f['type'] == 'Ground':
            g.line([T(x, y), T(x, y - 8)], fill='black')
            for i, w_ in enumerate((10, 6, 2)):
                g.line([T(x - w_, y - 8 - 3 * i), T(x + w_, y - 8 - 3 * i)], fill='black')
        else:
            g.line([T(x, y), T(x, y + 8)], fill='black'); g.line([T(x - 8, y + 8), T(x + 8, y + 8)], fill='black')
            g.text(T(x - 12, y + 22), f['net'], fill='black')
    im.save(fn)


if __name__ == '__main__':
    sys.exit(main())
