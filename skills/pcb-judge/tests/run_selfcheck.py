#!/usr/bin/env python3
"""Self-check for pcb_judge.py: builds tiny boards and asserts known rules.

Run with KiCad's Python (pcbnew):
  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
      tests/run_selfcheck.py

Exit code 0 = all checks pass. The fixtures are generated in a temp folder and
removed; nothing in the project is touched.
"""
import argparse
import datetime
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

import pcbnew  # noqa: E402
import pcb_judge  # noqa: E402

sys.path.insert(0, HERE)
import easyeda_cases
import rule_cases  # noqa: E402


def make_board(path, tracks, vias):
    b = pcbnew.BOARD()
    pts = [(0, 0), (30, 0), (30, 20), (0, 20), (0, 0)]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
        s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        b.Add(s)
    net = pcbnew.NETINFO_ITEM(b, "SIG")
    b.Add(net)
    for (x1, y1, x2, y2, w) in tracks:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
        t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
        t.SetWidth(pcbnew.FromMM(w))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(net)
        b.Add(t)
    for (x, y, drill, dia) in vias:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        v.SetDrill(pcbnew.FromMM(drill))
        v.SetWidth(pcbnew.FromMM(dia))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(net)
        b.Add(v)
    pcbnew.SaveBoard(path, b)


def make_board_two_nets(path, y2):
    b = pcbnew.BOARD()
    pts = [(0, 0), (30, 0), (30, 20), (0, 20), (0, 0)]
    for (x1, y1), (x2, y2_) in zip(pts, pts[1:]):
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
        s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2_)))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        b.Add(s)
    nets = {}
    for name in ("HV", "LV"):
        n = pcbnew.NETINFO_ITEM(b, name)
        b.Add(n)
        nets[name] = n
    for name, y in (("HV", 10.0), ("LV", y2)):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(3), pcbnew.FromMM(y)))
        t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(27), pcbnew.FromMM(y)))
        t.SetWidth(pcbnew.FromMM(0.25))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(nets[name])
        b.Add(t)
    pcbnew.SaveBoard(path, b)


def args_for(board):
    return types.SimpleNamespace(
        board=board, rules=os.path.join(SCRIPTS, "rules.default.json"),
        json=None, md=None, pdf=None, baseline=None, drc=False, no_drc=True,
        kicad_cli=None, expect_size=None, expect_layers=None, current=None,
        thermal=None, waive=None, svg=None, fail_on="", voltage=None,
        fail_on_new=False, parity=False, design_db=None, top=5, quiet=True,
        date="selfcheck",
    )


def judge(path):
    cfg = pcb_judge.load_cfg(os.path.join(SCRIPTS, "rules.default.json"))
    a = args_for(path)
    j = pcb_judge.Judge(path, cfg, a)
    j.check_structure()
    j.check_power()
    j.check_rf()
    j.check_signal()
    j.check_stub()
    j.check_placement()
    j.check_manufacturing()
    j.check_thermal()
    return j


def judge_case(path, opts):
    """Run every check the CLI runs, except DRC, with per-case options."""
    a = args_for(path)
    for key, val in opts.items():
        setattr(a, key, val)
    j = pcb_judge.Judge(path, pcb_judge.load_cfg(a.rules), a)
    j.run_checks()
    return j


def make_board_rf_clk(path):
    b = pcbnew.BOARD()
    pts = [(0, 0), (40, 0), (40, 40), (0, 40), (0, 0)]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
        s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        b.Add(s)
    rf_net = pcbnew.NETINFO_ITEM(b, "RF_OUT")
    clk_net = pcbnew.NETINFO_ITEM(b, "SPI_CLK")
    b.Add(rf_net)
    b.Add(clk_net)
    # RF trace with no GND reference plane -> should trigger R03
    t_rf = pcbnew.PCB_TRACK(b)
    t_rf.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(5), pcbnew.FromMM(10)))
    t_rf.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(25), pcbnew.FromMM(10)))
    t_rf.SetWidth(pcbnew.FromMM(0.3))
    t_rf.SetLayer(pcbnew.F_Cu)
    t_rf.SetNet(rf_net)
    b.Add(t_rf)
    # Clock trace + via without nearby GND return via -> should trigger G01
    t_clk = pcbnew.PCB_TRACK(b)
    t_clk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(5), pcbnew.FromMM(20)))
    t_clk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(25), pcbnew.FromMM(20)))
    t_clk.SetWidth(pcbnew.FromMM(0.2))
    t_clk.SetLayer(pcbnew.F_Cu)
    t_clk.SetNet(clk_net)
    b.Add(t_clk)
    v_clk = pcbnew.PCB_VIA(b)
    v_clk.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(25), pcbnew.FromMM(20)))
    v_clk.SetDrill(pcbnew.FromMM(0.3))
    v_clk.SetWidth(pcbnew.FromMM(0.6))
    v_clk.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v_clk.SetNet(clk_net)
    b.Add(v_clk)
    # Connector J1 placed at center (20, 20), >10 mm from every edge -> should trigger PL01
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference("J1")
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(20), pcbnew.FromMM(20)))
    b.Add(fp)
    pcbnew.SaveBoard(path, b)


def rules_of(j):
    return {f["rule"] for f in j.findings}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Self-check for pcb_judge.py")
    ap.add_argument("--keep-fixtures", action="store_true",
                    help="keep temporary fixture directory after running")
    cli_args = ap.parse_args(argv)

    failures = []
    tmp = tempfile.mkdtemp(prefix="pcb_judge_selfcheck_")
    try:
        return _run_checks(tmp, failures)
    finally:
        if cli_args.keep_fixtures:
            print("fixtures:", tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)


def _run_checks(tmp, failures):

    def case(name, tracks, vias):
        path = os.path.join(tmp, name + ".kicad_pcb")
        make_board(path, tracks, vias)
        return judge(path)

    clean = case("clean", [(3, 10, 27, 10, 0.25)], [])
    if "S01" in rules_of(clean):
        failures.append("clean: outline should be closed (S01 fired)")
    if "S09" in rules_of(clean):
        failures.append("clean: no edge-clearance finding expected (S09 fired)")
    if "S08" in rules_of(clean):
        failures.append("clean: no drill finding expected (S08 fired)")
    rep = clean.report()
    if rep.get("schema") != pcb_judge.SCHEMA_VERSION:
        failures.append("clean: report schema version missing")
    state = rep["board"]
    if len(state.get("sha256", "")) != 64 or abs(state.get("modified", 0) - os.path.getmtime(state["path"])) > 1:
        failures.append("clean: board hash and save time missing")

    edge = case("bad_edge", [(0.05, 10, 10, 10, 0.25)], [])
    if "S09" not in rules_of(edge):
        failures.append("bad_edge: expected S09 copper-to-edge")

    via = case("bad_via", [(3, 5, 27, 5, 0.25)], [(10, 10, 0.1, 0.3)])
    if "S08" not in rules_of(via):
        failures.append("bad_via: expected S08 drill below minimum")
    if "S07" not in rules_of(via):
        failures.append("bad_via: expected S07 annular ring")

    # IPC-2221 voltage clearance: 100 V pair at 0.25 mm must fail, at 1.2 mm pass
    close = os.path.join(tmp, "hv_close.kicad_pcb")
    make_board_two_nets(close, 10.5)
    j_close = judge(close)
    j_close.args.voltage = ["HV=100", "LV=0"]
    j_close.check_voltage_clearance()
    if "V01" not in {f["rule"] for f in j_close.findings}:
        failures.append("voltage: expected V01 for 0.25 mm at 100 V")
    far = os.path.join(tmp, "hv_far.kicad_pcb")
    make_board_two_nets(far, 11.3)
    j_far = judge(far)
    j_far.args.voltage = ["HV=100", "LV=0"]
    j_far.check_voltage_clearance()
    if "V01" in {f["rule"] for f in j_far.findings}:
        failures.append("voltage: unexpected V01 at 1.05 mm for 100 V")

    # IPC-2152 curve fit sanity: 1 mm, 35 um, 10 C should be ~1.8 A
    amps = pcb_judge.ampacity_a(1.0, 35.0, 10.0)
    if not (1.5 < amps < 2.0):
        failures.append("ampacity: IPC-2152 fit gave %.2f A for 1 mm/1 oz/10 C" % amps)

    # design-db drift: a part in the DB that is not on the board
    db_path = os.path.join(tmp, "db.json")
    with open(db_path, "w", encoding="utf-8") as fh:
        json.dump({"comps": [{"ref": "R99", "notes": ""}], "nets": {}}, fh)
    db_board = os.path.join(tmp, "db_board.kicad_pcb")
    make_board(db_board, [(3, 10, 27, 10, 0.25)], [])
    j_db = judge(db_board)
    j_db.args.design_db = db_path
    j_db.check_design_db()
    if "DB01" not in {f["rule"] for f in j_db.findings}:
        failures.append("design-db: expected DB01 for R99 absent from the board")

    # waiver: suppress the drill finding for SIG
    target = [f for f in via.findings if f["rule"] == "S08"]
    waived = pcb_judge.apply_waivers(
        target, [{"rule": "S08", "net": "SIG", "reason": "selfcheck"}], datetime.date.today())
    if waived != 1 or not target or not target[0].get("waived"):
        failures.append("waiver: S08 was not waived")

    # expired waiver must not suppress
    target2 = [dict(f) for f in via.findings if f["rule"] == "S08"]
    waived2 = pcb_judge.apply_waivers(
        target2, [{"rule": "S08", "net": "SIG", "expires": "2000-01-01"}], datetime.date.today())
    if waived2 != 0:
        failures.append("waiver: expired waiver suppressed a finding")

    # load_cfg deep-merge preserves defaults and rejects missing paths
    partial_path = os.path.join(tmp, "partial_rules.json")
    with open(partial_path, "w", encoding="utf-8") as fh:
        json.dump({"thresholds": {"min_drill_mm": 0.15}}, fh)
    merged = pcb_judge.load_cfg(partial_path)
    if merged.get("thresholds", {}).get("min_drill_mm") != 0.15:
        failures.append("load_cfg: override threshold not applied")
    if merged.get("thresholds", {}).get("edge_clearance_mm") != pcb_judge.DEFAULT_THRESHOLDS["edge_clearance_mm"]:
        failures.append("load_cfg: default threshold lost during merge")
    if not merged.get("rf", {}).get("netclasses"):
        failures.append("load_cfg: default rf section lost during merge")
    try:
        pcb_judge.load_cfg(os.path.join(tmp, "does_not_exist.json"))
        failures.append("load_cfg: missing rules file did not raise")
    except FileNotFoundError:
        pass

    # fingerprint distinguishes layers and at=None vs (0, 0)
    fp_f = pcb_judge.fingerprint({"rule": "S09", "net": "SIG", "layer": "F.Cu", "at": [1.0, 2.0]})
    fp_b = pcb_judge.fingerprint({"rule": "S09", "net": "SIG", "layer": "B.Cu", "at": [1.0, 2.0]})
    fp_none = pcb_judge.fingerprint({"rule": "S09", "net": "SIG", "layer": "F.Cu", "at": None})
    fp_zero = pcb_judge.fingerprint({"rule": "S09", "net": "SIG", "layer": "F.Cu", "at": [0.0, 0.0]})
    if fp_f == fp_b:
        failures.append("fingerprint: F.Cu and B.Cu collided")
    if fp_none == fp_zero:
        failures.append("fingerprint: at=None and at=[0,0] collided")

    # RF (R03), Signal (G01)
    rf_clk_path = os.path.join(tmp, "rf_clk.kicad_pcb")
    make_board_rf_clk(rf_clk_path)
    j_rf = judge(rf_clk_path)
    rf_rules = rules_of(j_rf)
    if "R03" not in rf_rules:
        failures.append("rf: expected R03 (missing RF reference plane)")
    if "G01" not in rf_rules:
        failures.append("signal: expected G01 (clock via without return via)")

    # PDF export (primary renderer + pure-Python minimal fallback)
    pdf_path = os.path.join(tmp, "report.pdf")
    mode = j_rf.to_pdf(pdf_path, j_rf.report())
    if not os.path.exists(pdf_path) or os.path.getsize(pdf_path) < 200:
        failures.append("pdf: to_pdf (%s) did not produce a valid file" % mode)
    else:
        with open(pdf_path, "rb") as fh:
            raw_pdf = fh.read()
        if not raw_pdf.startswith(b"%PDF-") or b"%%EOF" not in raw_pdf[-64:]:
            failures.append("pdf: to_pdf (%s) output missing PDF header/EOF" % mode)

    min_pdf_path = os.path.join(tmp, "minimal.pdf")
    pcb_judge._write_minimal_pdf(min_pdf_path, j_rf.to_markdown(j_rf.report()))
    if not os.path.exists(min_pdf_path) or os.path.getsize(min_pdf_path) < 200:
        failures.append("pdf: _write_minimal_pdf did not produce a valid file")
    else:
        with open(min_pdf_path, "rb") as fh:
            raw_min = fh.read()
        if not raw_min.startswith(b"%PDF-") or b"%%EOF" not in raw_min[-64:]:
            failures.append("pdf: _write_minimal_pdf output missing PDF header/EOF")

    failures.extend(rule_cases.run(tmp, judge_case))
    failures.extend(easyeda_cases.run(tmp, judge_case, rule_cases.B, rule_cases.CASES))

    for f in failures:
        print("FAIL:", f)
    if not failures:
        print("PASS: core checks (pdf[%s]) and %d rule cases, each also as EasyEDA %s" % (
            mode, len(rule_cases.CASES), ", ".join("." + f for f in easyeda_cases.FORMATS)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
