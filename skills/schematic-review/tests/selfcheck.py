#!/usr/bin/env python3
"""Self-check. Exit 0 = pass. Standard library only; reads no project and needs no KiCad.

1. sch_calc.py against the worked examples printed in its sources
2. every rule of sch_review.py: a circuit where it must speak, and one where it must stay quiet
3. the readers: KiCad netlist, Protel 2, EasyEDA Pro .esch2
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sch_calc as calc  # noqa: E402
import sch_netlist as nl  # noqa: E402
import sch_review as rv  # noqa: E402

fails, count = [], [0]


def true(name, ok):
    count[0] += 1
    if not ok:
        fails.append(name)


def close(name, got, want, rel=0.01):
    true("%s: got %s, want %s" % (name, got, want), got is not None and abs(got - want) <= rel * abs(want))


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
        try:
            code = fn(*a, **k)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue() + err.getvalue()


# ------------------------------------------------------------ 1. the formulas
r = calc.pullup(3.3, 200e-12, "fast")                                   # SLVA689 p5
close("SLVA689 p5 Rp(max)", r["r_max"], 1770)
close("SLVA689 p5 Rp(min)", r["r_min"], 966.667, 1e-4)
close("UM10204 p50 0.8473 RC", calc.pullup(5, 100e-12, "standard")["r_max"], 1e-6 / (0.8473 * 100e-12), 1e-6)
close("UM10204 p43 VDD <= 2 V uses 0.2 VDD at 2 mA", calc.pullup(1.8, 50e-12, "fast")["r_min"], (1.8 - 0.36) / 2e-3, 1e-6)
close("AN2867 p14 gmcrit", calc.crystal(8e6, 80, 7e-12, 10e-12, gm=25e-3)["gm_crit"], 0.23e-3, 0.02)
close("AN2867 p14 gain margin", calc.crystal(8e6, 80, 7e-12, 10e-12, gm=25e-3)["margin"], 107, 0.02)
close("AN2867 p13 CL 15 pF, Cs 5 pF needs 10 pF in series", calc.crystal_caps(15e-12, 5e-12), 20e-12, 1e-6)
close("SLVA670 p2 I = C dV/dt", calc.inrush(47e-6, 3.3, 1e-3), 0.1551, 1e-6)
close("SLVA670 p2 turned round", calc.holdup(220e-6, 5, 4, 0.1), 2.2e-3, 1e-6)
close("SLUA618 p21 eq 20", calc.gate_resistor(1.0, 100e-12, 1e6), 10e3, 1e-6)
close("SLYT858 p4 Riso minimum", calc.riso(1e6, 1e-9), 159.15, 1e-3)
# SLVA115A p3 prints 72.3 kHz for these values; its own equation 1 gives ten times that
close("SLVA115A p3 eq 1", calc.esr_zero(0.1, 2.2e-6), 723.4e3, 0.001)
for name, fn in (("cap 0", lambda: calc.pullup(3.3, 0, "fast")), ("nan", lambda: calc.inrush(float("nan"), 1, 1)),
                 ("rising while falling", lambda: calc.holdup(1e-6, 3, 4, 0.1)), ("CL below stray", lambda: calc.crystal_caps(3e-12, 5e-12))):
    try:
        fn()
        true("calc accepts nonsense: " + name, False)
    except ValueError:
        true(name, True)
code, text = quiet(calc.main, ["pullup", "--vdd", "3.3", "--cap", "200p", "--ohm", "4.7k"])
true("calc: 4.7k at 200 pF fast must fail", code == 1 and "SLVA689" in text)
true("calc: 1.2k passes", quiet(calc.main, ["pullup", "--vdd", "3.3", "--cap", "200p", "--ohm", "1.2k"])[0] == 0)
true("calc: nonsense exits 2", quiet(calc.main, ["inrush", "--cap", "-1u", "--volt", "5", "--time", "1m"])[0] == 2)
code, text = quiet(calc.main, ["holdup", "--cap", "220u", "--from", "5", "--to", "4", "--amp", "0.1", "--need", "3m"])
true("calc: 2.2 ms is not 3 ms", code == 1)
true("calc: --json is JSON", json.loads(quiet(calc.main, ["inrush", "--cap", "47u", "--volt", "3.3", "--time", "1m", "--json"])[1])["amp"] > 0)
for text, want in (("4k7", 4700), ("100nF", 1e-7), ("2.2uF/25V", 2.2e-6), ("0R", 0), ("5.1k", 5100), ("22", 22), ("10K 1%", 1e4),
                   ("R010", 0.01), ("1M", 1e6), ("15pF", 15e-12), ("4.7µF", 4.7e-6), ("2R2", 2.2), ("0.1u", 1e-7)):
    got = rv.value(text)
    true("value %s -> %s" % (text, got), got is not None and abs(got - want) <= 1e-6 * max(want, 1e-30) + 1e-18)
true("value of a part number is unknown", rv.value("CL21B225KAFNNNE") is None and rv.value("RP2040-Zero") is None and rv.value("") is None)
for name, want in (("3V3_MCU", 3.3), ("+5V", 5), ("V5A", 5), ("1V8", 1.8), ("+3.3V", 3.3), ("VBUS", 5), ("/Power/12V", 12),
                   ("VDD", None), ("GPIO5", None), ("-5V", -5), ("OUT3", None)):
    true("volts(%s) = %s" % (name, rv.volts(name)), rv.volts(name) == want)


# --------------------------------------------------------------- 2. the rules
def circuit(**parts):
    """ref=("value", "pin:name=net pin=net ...", "description")"""
    out = {}
    for ref, spec in parts.items():
        pins = {}
        for item in spec[1].split():
            left, net = item.split("=")
            num, _, name = left.partition(":")
            pins[num] = {"name": name, "type": "", "net": None if net in ("-", "nc") else net, "nc": net == "nc"}
        out[ref] = {"value": spec[0], "mpn": "", "desc": spec[2] if len(spec) > 2 else "", "pins": pins}
    nets = {}
    for ref, part in out.items():
        for num, pin in part["pins"].items():
            if pin["net"]:
                nets.setdefault(pin["net"], []).append([ref, num])
    return {"parts": out, "nets": nets, "notes": []}


def rules(data, **options):
    return {f["rule"] for f in rv.review(data, rv.options(**options))["findings"]}


def pair(rule, bad, good, **options):
    got, clean = rules(bad, **options), rules(good, **options)
    true("%s must speak (got %s)" % (rule, sorted(got)), rule in got)
    true("%s must stay quiet" % rule, rule not in clean)


MCU = ("MCU", "1:VDD=3V3 2:GND=GND 3:GPIO1=%s 4:GPIO2=%s")
CAP, SUP = ("100nF", "1=3V3 2=GND"), ("LDO", "1:VIN=5V 2:GND=GND 3:VOUT=3V3")
CIN = ("1uF", "1=5V 2=GND")


def board(**more):
    base = dict(U1=(MCU[0], MCU[1] % ("A1", "A2")), C1=CAP, U9=SUP, C9=CIN)
    base.update(more)
    return circuit(**base)


pair("SC01", board(U2=("AMP", "1:VDD=3V3 2:GND=GND 3:EN=-")), board(U2=("AMP", "1:VDD=3V3 2:GND=GND 3:EN=3V3")))
true("SC01 asks when the pin is marked as unused on purpose",
     any(f["rule"] == "SC01" and f["severity"] == "low" for f in
         rv.review(board(U2=("AMP", "1:VDD=3V3 2:GND=GND 3:EN=nc")), rv.options())["findings"]))
pair("SC02", board(U2=("AMP", "1:VDD=3V3 2:GND=GND 3:~{SHDN}=A1")),
     board(U2=("AMP", "1:VDD=3V3 2:GND=GND 3:~{SHDN}=A1"), R1=("100k", "1=A1 2=GND")))
pair("SC03", board(Q1=("AO3400A", "1:G=A1 2:S=GND 3:D=LOAD"), R1=("1k", "1=LOAD 2=5V")),
     board(Q1=("AO3400A", "1:G=A1 2:S=GND 3:D=LOAD"), R1=("1k", "1=LOAD 2=5V"), R2=("100k", "1=A1 2=GND")))
true("SC03 finds the pull-down behind a series gate resistor", "SC03" not in rules(board(
    Q1=("AO3400A", "1:G=GX 2:S=GND 3:D=LOAD"), R1=("1k", "1=LOAD 2=5V"), R2=("100k", "1=A1 2=GND"), R3=("100", "1=A1 2=GX"))))
I2C = dict(U1=(MCU[0], MCU[1] % ("SDA", "SCL")), U2=("SENSOR", "1:VDD=3V3 2:GND=GND 3:SDA=SDA 4:SCL=SCL"))
pair("SC04", board(**I2C), board(R1=("4.7k", "1=SDA 2=3V3"), R2=("4.7k", "1=SCL 2=3V3"), **I2C))
true("SC04 too strong", "SC04" in rules(board(R1=("470", "1=SDA 2=3V3"), R2=("4.7k", "1=SCL 2=3V3"), **I2C)))
true("SC04 leaves I2S alone", "SC04" not in rules(board(U1=(MCU[0], MCU[1] % ("I2S_SDATA", "I2S_SCLK")),
     U2=("DAC", "1:VDD=3V3 2:GND=GND 3:DIN=I2S_SDATA 4:BCK=I2S_SCLK"))))
USB = "A4:VBUS=5V A1:GND=GND A5:CC1=%s B5:CC2=%s"
pair("SC05", board(J1=("USB-C", USB % ("CC", "CC")), R1=("5.1k", "1=CC 2=GND")),
     board(J1=("USB-C", USB % ("CC1", "CC2")), R1=("5.1k", "1=CC1 2=GND"), R2=("5.1k", "1=CC2 2=GND")))
true("SC05 missing on one side", "SC05" in rules(board(J1=("USB-C", USB % ("CC1", "CC2")), R1=("5.1k", "1=CC1 2=GND"))))
true("SC05 wrong value", "SC05" in rules(board(J1=("USB-C", USB % ("CC1", "CC2")), R1=("10k", "1=CC1 2=GND"), R2=("5.1k", "1=CC2 2=GND"))))
pair("SC06", board(J1=("USB-C", "A4:VBUS=VBUS A1:GND=GND"), C2=("22uF", "1=VBUS 2=GND")),
     board(J1=("USB-C", "A4:VBUS=VBUS A1:GND=GND"), C2=("4.7uF", "1=VBUS 2=GND")))
true("SC06 looks through a diode", "SC06" in rules(board(J1=("USB-C", "A4:VBUS=VBUS A1:GND=GND"), D1=("SS14", "1:K=VX 2:A=VBUS"),
                                                        C2=("22uF", "1=VX 2=GND"))))
pair("SC07", board(Y1=("12MHz", "1=XI 2=XO")), board(Y1=("12MHz", "1=XI 2=XO"), C2=("15pF", "1=XI 2=GND"), C3=("15pF", "1=XO 2=GND")))
AMP = "1:OUT=%s 2:-IN=%s 3:+IN=IN 4:V-=GND 5:V+=5V"
pair("SC08", board(U3=("OPA1688", AMP % ("OUT", "OUT")), J2=("JACK", "1=OUT 2=GND")),
     board(U3=("OPA1688", AMP % ("OUT", "OUT")), R1=("47", "1=OUT 2=TIP"), J2=("JACK", "1=TIP 2=GND")))
true("SC08 looks through a relay contact", "SC08" in rules(board(U3=("OPA1688", AMP % ("OUT", "OUT")), J2=("JACK", "1=TIP 2=GND"),
     K1=("HFD4", "1:COIL+=5V 8:COIL-=GND 3:COM=OUT 4:NO=TIP"))))
pair("SC09", board(U2=("RADIO", "1:VDD=VRAD 2:GND=GND 3:RX=A1"), C2=("100nF", "1=VRAD 2=GND")),
     board(U2=("RADIO", "1:VDD=3V3 2:GND=GND 3:RX=A1")))
bad, good = board(), board(C2=("1000uF", "1=5V 2=GND"))
pair("SC10", bad, good, fall=["5V=5:4:0.1:3m"])
pair("SC11", good, bad, rise=["5V=5:1m:0.5"])
COIL = dict(K1=("HFD4", "1:COIL+=5V 8:COIL-=DRV 3:COM=X1 4:NO=X2"), Q1=("AO3400A", "1:G=A1 2:S=GND 3:D=DRV"), R2=("100k", "1=A1 2=GND"))
pair("SC12", board(**COIL), board(D1=("1N4148W", "1:K=5V 2:A=DRV"), **COIL))
pair("SC13", board(C2=("10uF", "1=5V 2=GND", "10uF 4V X5R")), board(C2=("10uF", "1=5V 2=GND", "10uF 16V X5R")))
pair("SC14", circuit(U9=SUP, C9=CIN, U1=(MCU[0], MCU[1] % ("A1", "A2"))), board())
pair("SC15", board(U1=(MCU[0], "1:VDD=3V3 2:GND=GND 3:SDA=SCL 4:SCL=SDA"), U2=I2C["U2"], R1=("4.7k", "1=SDA 2=3V3"), R2=("4.7k", "1=SCL 2=3V3")),
     board(R1=("4.7k", "1=SDA 2=3V3"), R2=("4.7k", "1=SCL 2=3V3"), **I2C))
true("SC15 TX to TX", "SC15" in rules(board(U1=(MCU[0], "1:VDD=3V3 2:GND=GND 3:TXD=A"), U2=("GPS", "1:VDD=3V3 2:GND=GND 3:TXD=A"))))
LIM = {"U2": {"supply": [1.8, 3.6], "source": "example datasheet p1"}}
pair("SC16", board(U2=("RADIO", "1:VDD=5V 2:GND=GND")), board(U2=("RADIO", "1:VDD=3V3 2:GND=GND")), limits=LIM)
pair("SC17", board(BT1=("LiPo", "1:+=VBAT 2:-=GND"), U3=("IC", "1:VDD=VBAT 2:GND=GND"), C3=("1uF", "1=VBAT 2=GND")),
     board(BT1=("LiPo", "1:+=VCELL 2:-=GND"), D2=("SS14", "1:K=VBAT 2:A=VCELL"), U3=("IC", "1:VDD=VBAT 2:GND=GND"), C3=("1uF", "1=VBAT 2=GND")))
PULLS = dict(R5=("1k", "1=A1 2=GND"), R6=("1k", "1=A2 2=GND"))
pair("SC18", board(R7=("1k", "1=LED_SIG 2=GND"), **PULLS), board(**PULLS))


def level(data, rule, **options):
    return [f["severity"] for f in rv.review(data, rv.options(**options))["findings"] if f["rule"] == rule]


# noise and misses met on real boards
true("SC18 a supply name with one pin is more than a typing error",
     level(board(J3=("GPS", "1=GPS_VDD 2=GND"), **PULLS), "SC18") == ["medium"])
true("SC08 leaves a comparator alone (no path from output to minus)", "SC08" not in rules(board(
    U3=("TLV3501", AMP % ("OUT", "THR")), J2=("HDR", "1=OUT 2=GND"))))
true("SC08 sees feedback through a resistor", "SC08" in rules(board(U3=("OPA", AMP % ("OUT", "FB")), R1=("10k", "1=OUT 2=FB"),
     J2=("JACK", "1=OUT 2=GND"))))
f = [f for f in rv.review(board(U3=("OPA", AMP % ("OUT", "OUT")), R1=("0R", "1=OUT 2=T"), J2=("JACK", "1=T 2=GND")), rv.options())["findings"]
     if f["rule"] == "SC08"]
true("SC08 names a 0 ohm place that can take a resistor", len(f) == 1 and "R1" in f[0]["text"] and "0 ohm" in f[0]["text"])
true("SC04 is milder when a module may carry the resistors", level(board(U1=I2C["U1"], J2=("OLED", "1=SDA 2=SCL")), "SC04") == ["medium"] * 2)
true("SC12 finds the coil through the transistor when the relay's pins have no names", "SC12" in rules(board(
    K1=("HFD4", "1=5V 8=DRV 3=X1 4=X2"), Q1=COIL["Q1"], R2=COIL["R2"])))
true("SC12 accepts a diode from a nameless coil to its rail", "SC12" not in rules(board(
    K1=("HFD4", "1=5V 8=DRV 3=X1 4=X2"), Q1=COIL["Q1"], R2=COIL["R2"], D1=("SS14", "1:K=5V 2:A=DRV"))))
true("SC06 a 10 uF part plus 100 nF is within tolerance", level(board(J1=("USB-C", "A4:VBUS=VBUS A1:GND=GND"),
     C2=("10uF", "1=VBUS 2=GND"), C3=("100nF", "1=VBUS 2=GND")), "SC06") == ["low"])
true("a sense line is not a rail", "VBAT_SENSE" not in rv.Board(board(R7=("1k", "1=VBAT_SENSE 2=A1")), rv.options()).rails)
true("SC06 does not count backwards through a diode", "SC06" not in rules(board(J1=("USB-C", "A4:VBUS=VBUS A1:GND=GND"),
     D1=("SS14", "1:K=VBUS 2:A=VX"), C2=("22uF", "1=VX 2=GND"))))
true("a detector's VSET is not a supply", "SC14" not in rules(board(U2=("AD8314", "1:VPOS=3V3 2:COMM=GND 3:VSET=DET 4:V/UP=DET"))))
try:
    rv.options(limits={"U2": {"supply": [1, 2]}})
    true("a limit without a source must be refused", False)
except ValueError:
    true("limit", True)
for bad in ("5V=5", "5V=4:5:0.1:1m", "5V=5:4:x:1m"):
    try:
        rv.options(fall=[bad])
        true("--fall %s must be refused" % bad, False)
    except ValueError:
        true("fall", True)
try:
    rv.review(board(), rv.options(fall=["NOPE=5:4:0.1:1m"]))
    true("an unknown net must be refused", False)
except ValueError:
    true("net", True)
rep = rv.review(board(), rv.options())
true("not judged names the ICs without a supply limit", any("U1" in x for x in rep["not_judged"]))
rep = rv.review(circuit(U9=SUP, C1=CAP), rv.options(rise=["5V=5:1m:0.5"]))
true("inrush of a rail without a capacitor is not judged", any("5V" in x and "SC11" in x for x in rep["not_judged"])
     and not any("charging" in x for x in rep["measured"]))
used = {k for v in rv.RULES.values() for k in re.findall(r"\[([A-Z0-9]+)", v["basis"])}
true("every basis key is a known source: %s" % sorted(used - set(calc.SOURCES)), used <= set(calc.SOURCES))
with open(os.path.join(ROOT, "references", "schematic-method.md"), encoding="utf-8") as fh:
    method = fh.read()
for k in calc.SOURCES:
    true("source %s is in the method file" % k, "| %s |" % k in method)
for k in rv.RULES:
    true("rule %s is in the method file" % k, "| %s |" % k in method)

# ------------------------------------------------------------- 3. the readers
NET = '''(export (version "E") (components
 (comp (ref "U1") (value "X (1)") (libsource (lib "L") (part "P") (description "d")))
 (comp (ref "R1") (value "10k") (libsource (lib "D") (part "R") (description ""))))
 (libparts (libpart (lib "L") (part "P") (pins (pin (num "1") (name "EN") (type "input")) (pin (num "2") (name "GND") (type "power_in"))
   (pin (num "3") (name "Q") (type "output")))))
 (nets (net (code "1") (name "GND") (node (ref "U1") (pin "2") (pinfunction "GND") (pintype "power_in")) (node (ref "R1") (pin "2") (pintype "passive")))
  (net (code "2") (name "unconnected-(U1-EN-Pad1)") (node (ref "U1") (pin "1") (pinfunction "EN") (pintype "input")))
  (net (code "3") (name "unconnected-(U1-Q-Pad3)") (node (ref "U1") (pin "3") (pinfunction "Q") (pintype "output+no_connect")))))'''
PRO = "PROTEL NETLIST 2.0\n[\nDESIGNATOR\nU1\nFOOTPRINT\nSOT\nPARTTYPE\nA-B\nDESCRIPTION\n\n]\n[\nDESIGNATOR\nR1\nFOOTPRINT\n0603\nPARTTYPE\n10k\nDESCRIPTION\n\n]\n(\nGND\nU1-2 A-B-V- Passive\nR1-1 10k-1 Passive\n)\n"


def esch(rot=0, mirror=False, wire=(110, 100, 200, 100)):
    rows = [({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "s1"}), ({"type": "META", "id": "META"}, {"docType": 2, "title": "X"}),
            ({"type": "PIN", "id": "p1"}, {"partId": "x.1", "x": 10, "y": 0}),
            ({"type": "ATTR", "id": "a1"}, {"parentId": "p1", "key": "Pin Number", "value": "1"}),
            ({"type": "ATTR", "id": "a2"}, {"parentId": "p1", "key": "Pin Name", "value": "EN"}),
            ({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "g"})]
    for i, (ref, x) in enumerate((("U1", 100), ("U2", 190))):
        rows += [({"type": "COMPONENT", "id": "c%d" % i}, {"partId": "x.1", "x": x, "y": 100, "rotation": rot, "isMirror": mirror}),
                 ({"type": "ATTR", "id": "d%d" % i}, {"parentId": "c%d" % i, "key": "Designator", "value": ref}),
                 ({"type": "ATTR", "id": "e%d" % i}, {"parentId": "c%d" % i, "key": "Symbol", "value": "s1"})]
    rows += [({"type": "WIRE", "id": "w"}, {"z": 1}), ({"type": "ATTR", "id": "n"}, {"parentId": "w", "key": "NET", "value": "SIG"}),
             ({"type": "LINE", "id": "l"}, dict(zip(("lineGroup", "startX", "startY", "endX", "endY"), ("w",) + wire)))]
    return "\n".join("%s||%s|" % (json.dumps(a), json.dumps(b)) for a, b in rows) + "\n"


with tempfile.TemporaryDirectory() as tmp:
    def put(name, text):
        path = os.path.join(tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    d = nl.load(put("a.net", NET))
    pins = d["parts"]["U1"]["pins"]
    true("kicad: a bracket in a value", d["parts"]["U1"]["value"] == "X (1)" and d["nets"]["GND"] == [["U1", "2"], ["R1", "2"]])
    true("kicad: open pin, and a pin marked no-connect", pins["1"]["net"] is None and not pins["1"]["nc"] and pins["3"]["nc"])
    d = nl.load(put("b.net", PRO))
    true("protel: minus in the pin name", d["parts"]["U1"]["pins"]["2"]["name"] == "V-" and len(d["nets"]["GND"]) == 2)
    d = nl.load(put("c.json", json.dumps({"ok": True, "value": PRO})))
    true("protel inside the EasyEDA wrapper", len(d["parts"]) == 2)
    d = nl.load(put("p.esch2", esch()))
    true("easyeda: wire joins two pins", d["nets"].get("SIG") == [["U1", "1"], ["U2", "1"]])
    d = nl.load(put("q.esch2", esch(rot=90, wire=(100, 110, 190, 110))))
    true("easyeda: rotation is counterclockwise", len(d["nets"].get("SIG", [])) == 2)
    d = nl.load(put("m.esch2", esch(mirror=True, wire=(90, 100, 180, 100))))
    true("easyeda: mirror", len(d["nets"].get("SIG", [])) == 2)
    d = nl.load(put("o.esch2", esch(wire=(300, 300, 400, 300))))
    true("easyeda: untouched pins stay open", d["parts"]["U1"]["pins"]["1"]["net"] is None)
    for name, text in (("x.net", "hello"), ("y.json", "{}"), ("z.net", NET[:-30]), ("e.esch2", "")):
        try:
            nl.load(put(name, text))
            true("reader accepts rubbish: " + name, False)
        except nl.NetlistError:
            true(name, True)
    path = put("a.net", NET)
    before = sorted(os.listdir(tmp))
    code, text = quiet(rv.main, [path])
    true("the report says what was not judged", "Not judged" in text and code in (0, 1))
    code, text = quiet(rv.main, [path, "--json"])
    true("--json is JSON", "findings" in json.loads(text))
    true("a missing file exits 2", quiet(rv.main, [os.path.join(tmp, "none.net")])[0] == 2)
    true("nothing is written beside the schematic", sorted(os.listdir(tmp)) == before)
    # KiCad's own exporter writes a .kicad_prl beside the file it reads, so it must work on a copy
    fake = put("fake-cli", '#!/bin/sh\nwhile [ $# -gt 1 ]; do [ "$1" = -o ] && out="$2"; shift; done\n'
                           'touch "$(dirname "$1")/side.kicad_prl"\ncp "%s" "$out"\n' % path)
    os.chmod(fake, 0o755)
    proj = os.path.join(tmp, "proj")
    os.mkdir(proj)
    put("proj/top.kicad_sch", "(kicad_sch)")
    if os.name != "nt":
        old, nl.KICAD_CLI = nl.KICAD_CLI, (fake,)
        d = nl.load(os.path.join(proj, "top.kicad_sch"))
        nl.KICAD_CLI = old
        true("kicad-cli works on a copy", len(d["parts"]) == 2 and os.listdir(proj) == ["top.kicad_sch"])

for f in fails:
    print("FAIL", f)
print("%d checks, %d failed" % (count[0], len(fails)))
sys.exit(1 if fails else 0)
