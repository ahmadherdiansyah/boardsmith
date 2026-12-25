#!/usr/bin/env python3
"""Run KiPI's own solvers from the terminal. Reads the board and setup; never writes to either (except `stackup`).

    solve.py snapshot BOARD.zip OUT.kipi.json.gz --expect-layers 4      ODB++/HyperLynx to a snapshot
    solve.py stackup SNAPSHOT SETUP --mm .035,.21,... --er 4.4,4.6,4.4 --material 7628,core,7628   the fab's stackup
    solve.py dc SNAPSHOT SETUP                                          voltage at each load, via current
    solve.py heat SNAPSHOT SETUP --ambient 40 --theta U2=54.1:125       board and junction temperature
    solve.py ac SNAPSHOT SETUP VRM_NAME                                 impedance at the setup's probes

--set NAME=VALUE (repeatable) overrides a VRM's volts or a load's amps for this run, by its name in the setup.
--json FILE                      also write the result as JSON, for pcb-dashboard.
--report                         with --json NAME.result.json: also KiPI's own report, NAME.kipi-report.html (3D view, all
                                 tables), and its maps as pictures in NAME-maps/. Do this for every run you keep.
--theta REF=C_PER_W[:LIMIT_C]   junction-to-board resistance from the datasheet.
--pad REF=NUMBER[,NUMBER]       pins the heat of REF leaves by, when the automatic choice is wrong.
--skip REF                      a part whose heat does not enter the board (a module on sockets).

Exit 0 = solved, nothing failed; 1 = a load, junction or layer count failed; 2 = could not run as asked.
Uses KiPI 1.0.2 internals: after a KiPI update run tests/selfcheck.py first.
"""
import argparse, os, statistics, sys

SRC = os.path.expanduser(os.environ.get("KIPI_SRC", "~/Downloads/KiPI"))
PYTHON = os.path.expanduser(os.environ.get("KIPI_PYTHON", "~/Library/Application Support/KiPI/venv/bin/python"))


def heat_pads(pads):
    """[(number, area, connected)] -> the pads a chip's heat leaves by: a clearly larger thermal pad, else every
    connected pin. A pin with no net has no copper to carry heat away; a share put there makes a false hot spot."""
    pads = [p for p in pads if p[2]] or pads
    if len(pads) > 2:
        big = max(pads, key=lambda p: p[1])
        if big[1] >= 4 * statistics.median(p[1] for p in pads):
            return [big[0]]
    return [p[0] for p in pads]


def grid(outline, n=6):
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    return [(min(xs) + w * (i + .5) / n, min(ys) + h * (j + .5) / n) for i in range(n) for j in range(n)]


def area(o):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(o, o[1:] + o[:1]))) / 2


def pair(text):
    name, eq, value = text.rpartition("=")
    if not eq or not name or not value:
        raise ValueError(f"{text!r}: want NAME=VALUE")
    return name, value


def theta(text):
    ref, value = pair(text)
    r, _, limit = value.partition(":")
    return ref, float(r), float(limit) if limit else None


def refuse(msg):
    print("error: " + msg, file=sys.stderr)
    sys.exit(2)


def load(a):
    from kipi.core.model import snapshot_io, stackup
    from kipi.dc.pi.model import PISetup, validate
    board, setup = snapshot_io.load(a.snapshot), PISetup.load(a.setup)
    if setup.stackup:
        new, why = stackup.from_setup(board.stackup, setup.stackup)
        if new is None:
            refuse("stackup in the setup does not fit the board: " + why)
        board.stackup = new
    else:
        print("NOTE: the setup has no stackup; using the board file's own: " + stackup.summary(board.stackup))
    for text in getattr(a, "set", []):
        name, value = pair(text)
        hit = [(v, "voltage") for v in setup.vrms if v.name == name] + [(l, "current") for l in setup.loads if l.name == name]
        if not hit:
            refuse(f"no VRM or load named {name!r}; there are: " + ", ".join(repr(x.name) for x in setup.vrms + setup.loads))
        for obj, key in hit:
            setattr(obj, key, float(value))
    errors = validate(setup)
    if errors:
        refuse("setup: " + "; ".join(map(str, errors)))
    return board, setup


def stem(a):
    return a.json.removesuffix(".json").removesuffix(".result")


def report(a, board, setup, tree=None, result=None):
    """KiPI's own report, and its maps as PNG files beside the JSON. Returns what the JSON says about them."""
    if not a.report:
        return {}
    import base64, re
    folder, pics = stem(a) + "-maps", []
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        if re.fullmatch(r"\d\d-[a-z]+\.png", old):
            os.remove(os.path.join(folder, old))

    def keep(png, kind, title, layer="", group=""):
        if png:
            file = os.path.join(folder, f"{len(pics) + 1:02d}-{kind}.png")
            with open(file, "wb") as f:
                f.write(base64.b64decode(png.split(",", 1)[1]))
            pics.append({"file": os.path.relpath(file, os.path.dirname(a.json) or "."), "kind": kind, "title": title, "layer": layer, "group": group})
        return png

    path = stem(a) + ".kipi-report.html"
    if result is not None:
        from kipi.ac import html_report as page
        page.write_ac_report(path, result, board, setup)
        keep(page._impedance_png(result), "impedance", "impedance", group=a.vrm)
        keep(page._board_map_png(result, setup, board), "probes", "probes and capacitors", group=a.vrm)
    else:
        from kipi.dc.report import html as page
        from kipi.dc.viz.results import build_scenes
        layer_map, thermal_map, now = page._layer_map, page._thermal_map, [""]

        class Follow:  # the report names each net group just before it draws its maps
            def info(self, text):
                if text.startswith("Report: "):
                    now[0] = text[8:]

        def layer(lr, values, cell, title, *r, **k):
            png, name = layer_map(lr, values, cell, title, *r, **k), title.rpartition(": ")
            return png if a.cmd == "heat" else keep(png, "current" if name[2] == "current density" else "voltage", title, name[0], now[0])

        def thermal(th, outline, lid, title, *r, **k):
            return keep(thermal_map(th, outline, lid, title, *r, **k), "temperature", title, title)
        page._layer_map, page._thermal_map = layer, thermal
        try:
            page.write_report(path, tree, build_scenes(tree, board), board, setup, Follow())
        finally:
            page._layer_map, page._thermal_map = layer_map, thermal_map
    print(f"wrote {path} and {len(pics)} maps in {folder}")
    return {"report": os.path.basename(path), "maps": pics}


def save(a, mode, tree=None, **more):
    """--json: the same numbers for pcb-dashboard and later sessions."""
    if not a.json:
        return
    import datetime, json, math
    out = {"schema": "kipi-result/1", "mode": mode, "date": datetime.datetime.now().isoformat(timespec="minutes"),
           "board": os.path.basename(a.snapshot), "board_date": os.path.getmtime(a.snapshot), "setup": os.path.basename(a.setup), "set": a.set, **more}
    if tree:
        out["loads"] = [{"name": l.name, "volts": l.v_worst, "drop_v": l.drop_worst, "limit_low": l.limit_low,
                         "limit_high": l.limit_high, "verdict": l.verdict or ""} for l in tree.loads]
        out["warnings"] = [str(w) for w in tree.warnings]
    clean = lambda v: ({k: clean(x) for k, x in v.items()} if isinstance(v, dict) else [clean(x) for x in v] if isinstance(v, list)
                       else None if isinstance(v, float) and not math.isfinite(v) else round(v, 6) if isinstance(v, float) else v)
    with open(a.json, "w", encoding="utf-8") as f:
        json.dump(clean(out), f, indent=1)


def show_dc(tree):
    failed = 0
    for l in tree.loads:
        failed += l.verdict == "FAIL"
        print(f"load {l.name}: {l.v_worst:.3f} V, drop {l.drop_worst * 1e3:.1f} mV, {l.verdict or 'no limit given'}")
    for v in tree.vrms:
        print(f"vrm {v.name}:" + (f" in {v.v_in:.3f} V" if v.v_in else "") + (f" {v.i_in:.3f} A" if v.i_in else "")
              + (f", loses {v.p_loss * 1e3:.0f} mW" if v.p_loss else ""))
    for w in tree.warnings:
        print("WARNING " + str(w))
    return failed


def dc(a):
    from kipi.dc.pi.report import via_rows
    from kipi.dc.pi.tree import solve_tree
    board, setup = load(a)
    tree = solve_tree(board, setup)
    failed = show_dc(tree)
    print("highest via current:")
    for v in via_rows(tree, board)[:5]:
        print(f"  via {v.current:.3f} A at {v.x:.2f}, {v.y:.2f} drill {v.drill_mm} ({v.group})")
    save(a, "dc", tree, vias=[{"amps": float(v.current), "x": float(v.x), "y": float(v.y), "group": v.group} for v in via_rows(tree, board)[:5]],
         **report(a, board, setup, tree))
    return 1 if failed else 0


def heat(a):
    import numpy as np
    import kipi.dc.thermal.cosim as cosim
    board, setup = load(a)
    forced = {r: n.split(",") for r, n in map(pair, a.pad)}
    thetas = {r: (t, lim) for r, t, lim in map(theta, a.theta)}
    refs = {p.footprint for p in board.pads}
    for r in [*forced, *thetas, *a.skip]:
        if r not in refs:
            refuse(f"{r} is not on this board")
    pads_of = {r: [p for p in board.pads if p.footprint == r and p.shapes] for r in refs}
    exits, power = {}, {}

    def sources(tree, snap, s, thermal=None):
        """KiPI puts a load's heat on its supply pin and a regulator's on its output pin. On a fine-pitch pin that
        gives a false hot spot, so put it where the package lets it out."""
        h = cosim._Heat(snap)
        cosim._copper_heat(h, tree, True)
        power.clear()
        for l in s.loads:
            power[l.supply.ref] = power.get(l.supply.ref, 0) + cosim.load_powers(tree, snap, s).get(l.name, (0, 0))[0]
        for v in s.vrms:
            loss = next((r.p_loss for r in tree.vrms if r.name == v.name), 0) or 0
            power[v.output.ref] = power.get(v.output.ref, 0) + loss
        for ref, watts in power.items():
            if watts <= 0 or ref in a.skip:
                continue
            pads = pads_of[ref]
            size = [(p.number, max(area(list(q.outline)) for s_ in p.shapes.values() for q in s_), bool(p.net)) for p in pads]
            exits[ref] = forced.get(ref) or heat_pads(size)
            use = [p for p in pads if p.number in exits[ref]]
            if not use:
                refuse(f"{ref} has no pad {exits[ref]}")
            for p in use:
                for layer, polys in p.shapes.items():
                    g = np.array(grid(polys[0].outline))
                    h.add_field("chips", g, np.full(len(g), watts / len(use) / len(p.shapes) / len(g)), layer)
        return (*h.arrays(), h.by_kind)

    cosim.heat_sources = sources
    t = setup.thermal
    t.enabled = t.component_heat = True
    t.ambient_c, t.iterations = a.ambient, max(3, t.iterations)
    tree = cosim.solve_electrothermal(board, setup, t)
    failed = show_dc(tree)
    r = tree.thermal
    top = np.nanmax(np.array(r.temps), axis=0)
    x, y = np.array(r.x), np.array(r.y)
    j, i = np.unravel_index(np.nanargmax(top), top.shape)
    print(f"ambient {a.ambient:g} C, {r.heat_w:.2f} W; hottest board spot {top[j, i]:.1f} C at {x[i]:.1f}, {y[j]:.1f}")
    parts = []
    for ref in sorted(power, key=power.get, reverse=True):
        if ref in a.skip:
            print(f"  {ref}: {power[ref] * 1e3:.0f} mW LEFT OUT (--skip)")
            continue
        if ref not in exits:
            continue
        T = max(float(top[np.argmin(abs(y - p.position[1])), np.argmin(abs(x - p.position[0]))]) for p in pads_of[ref] if p.number in exits[ref])
        line = f"  {ref}: {power[ref] * 1e3:.0f} mW through pad {','.join(exits[ref][:8])}; board there {T:.1f} C"
        parts.append({"ref": ref, "watts": float(power[ref]), "board_c": T, "junction_c": None, "limit_c": None, "verdict": ""})
        if ref in thetas:
            th, lim = thetas[ref]
            tj = T + th * power[ref]
            over = lim is not None and tj > lim
            failed += over
            parts[-1].update(junction_c=float(tj), limit_c=lim, verdict="" if lim is None else "FAIL" if over else "PASS")
            line += f"; junction about {tj:.0f} C" + (f", limit {lim:g} {'FAIL' if over else 'PASS'}" if lim is not None else "")
        print(line)
    print("Open board in still air. No enclosure, no neighbouring heat. Not a measurement.")
    save(a, "heat", tree, ambient_c=a.ambient, peak_c=float(top[j, i]), heat_w=float(r.heat_w), parts=parts, **report(a, board, setup, tree))
    return 1 if failed else 0


def ac(a):
    import numpy as np
    from kipi.ac.solver.sweep import solve_ac
    from kipi.dc.pi.tree import solve_tree
    board, setup = load(a)
    if a.vrm not in [v.name for v in setup.vrms]:
        refuse(f"no VRM named {a.vrm!r}; there are: " + ", ".join(repr(v.name) for v in setup.vrms))
    if not setup.probes or not setup.caps:
        refuse("the setup needs probes (where to look) and caps (value, ESR, ESL) for an AC run")
    r = solve_ac(board, setup, a.vrm, a.ground, dc_result=solve_tree(board, setup))
    f = np.array(r.freqs)
    print("capacitors used:", ", ".join(map(str, r.caps)), "| without a model:", ", ".join(map(str, r.missing_caps)) or "none")
    for c in r.probes:
        z = np.asarray(c.mag)
        low = f < 1e8
        k = z[low].argmax()
        print(f"probe {c.name}: highest below 100 MHz {z[low][k]:.3f} ohm at {f[low][k] / 1e6:.3g} MHz | " + ", ".join(
            f"{h:.0e} Hz {np.interp(h, f, z):.3f}" for h in (1e4, 1e5, 1e6, 1e7, 1e8) if f[0] <= h <= f[-1]))
    for w in r.warnings:
        print("WARNING " + str(w))
    print("A verdict needs a target impedance from a datasheet or a stated budget; this prints none.")
    save(a, "ac", vrm=a.vrm, probes=[{"name": c.name, "hz": f.tolist(), "ohm": np.asarray(c.mag).tolist()} for c in r.probes],
         warnings=[str(w) for w in r.warnings], **report(a, board, setup, result=r))
    return 0


def snapshot(a):
    from kipi.core.model import snapshot_io, stackup
    if a.board.endswith((".kipi.json.gz", ".kipi.json")):
        board = snapshot_io.load(a.board)
    else:
        from kipi.sources.registry import open_board
        src = open_board(a.board)
        board = getattr(src, next(m for m in ("extract", "snapshot", "read", "load") if hasattr(src, m)))()
    n = len(board.stackup.copper)
    print(f"{len(board.footprints)} parts, {len(board.nets)} nets, {len(board.tracks)} tracks, {len(board.vias)} vias, "
          f"{len(board.zones)} zones, {n} copper layers")
    print("stackup: " + stackup.summary(board.stackup))
    if n != a.expect_layers:
        print(f"FAIL: expected {a.expect_layers} copper layers, found {n}. Nothing written; export ODB++ instead.")
        return 1
    snapshot_io.save(board, a.out)
    print("wrote " + a.out)
    return 0


def restack(a):
    from kipi.core.model import snapshot_io, stackup
    from kipi.dc.pi.model import PISetup
    board, setup = snapshot_io.load(a.snapshot), PISetup.load(a.setup)
    mm, er = ([float(x) for x in s.split(",")] for s in (a.mm, a.er))
    if len(mm) != len(stackup.stack_order(board.stackup)):
        refuse(f"--mm has {len(mm)} values, the board has {len(stackup.stack_order(board.stackup))} layers")
    if not len(er) == len(a.material.split(",")) == len(mm) - len(board.stackup.copper):
        refuse("--er and --material need one value per dielectric")
    new = stackup.restack(board.stackup, mm, er=er, materials=a.material.split(","))
    setup.stackup = stackup.to_setup(new)
    setup.save(a.setup)
    print("saved in setup: " + stackup.summary(new))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("snapshot"); p.add_argument("board"); p.add_argument("out"); p.add_argument("--expect-layers", type=int, required=True); p.set_defaults(f=snapshot)
    p = sub.add_parser("stackup"); p.add_argument("snapshot"); p.add_argument("setup"); p.add_argument("--mm", required=True); p.add_argument("--er", required=True); p.add_argument("--material", required=True, help="per dielectric; sets its heat conduction"); p.set_defaults(f=restack)
    for name, f in (("dc", dc), ("heat", heat), ("ac", ac)):
        p = sub.add_parser(name); p.add_argument("snapshot"); p.add_argument("setup"); p.add_argument("--set", action="append", default=[]); p.add_argument("--json", metavar="FILE"); p.add_argument("--report", action="store_true"); p.set_defaults(f=f)
        if name == "heat":
            p.add_argument("--ambient", type=float, required=True)
            for o in ("--theta", "--pad", "--skip"):
                p.add_argument(o, action="append", default=[])
        if name == "ac":
            p.add_argument("vrm"); p.add_argument("--ground", default="GND")
    a = ap.parse_args()
    if getattr(a, "report", False) and not a.json:
        refuse("--report needs --json NAME.result.json; the report and maps are written beside it")
    if os.path.abspath(sys.executable) != os.path.abspath(PYTHON) and not os.environ.get("KIPI_SOLVE_CHILD"):
        if not os.path.exists(PYTHON) or not os.path.isdir(SRC):
            refuse(f"KiPI not found (KIPI_SRC {SRC}, KIPI_PYTHON {PYTHON})")
        os.environ["KIPI_SOLVE_CHILD"] = "1"
        os.execv(PYTHON, [PYTHON, "-B", *sys.argv])
    sys.path.insert(0, SRC)
    try:
        sys.exit(a.f(a))
    except (ValueError, OSError) as e:
        refuse(str(e))


if __name__ == "__main__":
    main()
