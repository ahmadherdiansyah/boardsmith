#!/usr/bin/env python3
"""Review a schematic's connections before layout. Read-only: nothing is written beside the schematic.

    python sch_review.py PROJECT                      # KiCad .kicad_sch/.net, EasyEDA Pro folder/.eprj3/.esch2, Protel 2
    python sch_review.py PROJECT --limits limits.json # supply range of each IC, from its datasheet
    python sch_review.py PROJECT --fall 5V=5:4:0.1:3m # rail falls from 5 to 4 V at 0.1 A; it must take 3 ms
    python sch_review.py PROJECT --rise 5V=5:1m:0.5   # rail rises 5 V in 1 ms; the source gives 0.5 A
    python sch_review.py PROJECT --volt VSYS=4.2      # voltage of a rail whose name does not tell it
    python sch_review.py PROJECT --json

limits.json: {"U3": {"supply": [3.0, 3.6], "source": "TI SLAS859C p5"}}; a limit without a source is refused.
Exit code: 0 = nothing high, 1 = at least one high finding, 2 = the input could not be read or makes no sense.
A finding is a question to answer with the datasheet, not a verdict. Basis and pages: references/schematic-method.md.
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sch_calc as calc  # noqa: E402
import sch_netlist  # noqa: E402

RULES = {
    "SC01": {"title": "Control input left open", "basis": "[SCBA004 p3-5]"},
    "SC02": {"title": "Control input undefined until the firmware runs", "basis": "[SCBA004 p4-5]"},
    "SC03": {"title": "MOSFET gate without a resistor to a defined level", "basis": "[SLUA618 p21]"},
    "SC04": {"title": "I2C pull-up", "basis": "[UM10204 p8, p43-44, p50; SLVA689 p3]"},
    "SC05": {"title": "USB-C CC resistors", "basis": "[AN5225 p8, p10]"},
    "SC06": {"title": "Capacitance on USB VBUS", "basis": "[SLVS490 p24]"},
    "SC07": {"title": "Crystal without load capacitors", "basis": "[AN2867 p12-13]"},
    "SC08": {"title": "Op-amp output straight into a connector", "basis": "[SLYT858 p3-4; SLOA020 p19-20]"},
    "SC09": {"title": "Signal between parts on different supplies", "basis": "[SCDA015 p1; MCHPIO 1.3]"},
    "SC10": {"title": "Rail falls too fast when the power goes", "basis": "[SLVA670 p2]"},
    "SC11": {"title": "Inrush current above the source", "basis": "[SLVA670 p2]"},
    "SC12": {"title": "Relay coil without suppression", "basis": "[TESUPP]"},
    "SC13": {"title": "Capacitor rated below its rail", "basis": "the capacitor's own rating"},
    "SC14": {"title": "Supply pin on a rail without a capacitor", "basis": "[SLYT194 p1; AN4661 p11]"},
    "SC15": {"title": "Pins that do not belong together", "basis": "[TYPEDSCH p5, p12]"},
    "SC16": {"title": "Supply outside the part's range", "basis": "the datasheet given in --limits; [TYPEDSCH p12]"},
    "SC17": {"title": "Battery without reverse protection", "basis": "[SLVA139 p1-2]"},
    "SC18": {"title": "Named net with one pin", "basis": "principle: a name that connects nothing is often a typing error"},
}
ORDER = ("high", "medium", "low")

GROUND = re.compile(r"^([ADPSCE]|SIG|CHASSIS_?|PWR_?|USB_?)?GND([_\d].*|[AD])?$|^V?SS(_.*)?$|^0V$|^EP$|^PAD$|^EPAD$", re.I)
SUPPLY = re.compile(r"^(V(DD|CC|IN|BAT|BUS|SYS|PP|PWR|POS|SUP)\w*|V[SM]\d?|\w{0,3}VDD\w*|\w{0,3}VCC\w*|IOVDD|V\+|\+?\d+V\d*\w*|\+?\d+\.\d+V|VCCIO|CPVDD)$", re.I)
NEGATIVE = re.compile(r"^(V-|VEE|VNEG|-V\w*)$", re.I)
OUTPUTS = re.compile(r"^(V?OUT\w*|VO|SW|LX|OUTPUT|\w*LDOO?|VREG\w*|3V3_?OUT)$", re.I)
RAIL = re.compile(r"^(\+?\d+V\d*.*|\+?\d+\.\d+V.*|V\d+V?\d*A?|\+?V(CC|DD|BUS|BAT|SYS|IN|PP|EE)\w*|\w+_VDD|\w+_VCC|\+?BATT?\+?.*|[AD]VDD.*|.*_(\d+V\d*|VCC|VDD))$", re.I)
CONTROL = re.compile(r"^(EN\d?|CE|CHIP_?EN|\w{0,6}_EN|EN(ABLE|_\w+)|N?RE?SE?T\w{0,2}|NRST|MCLR|RUN|SHDN|SHUTDOWN|SD_?(MODE|N|B)|STBY|STANDBY|XSMT|"
                     r"N?MUTE|PWDN|PDN?|N?SLEEP|OE\d?|ON/?OFF|BOOT0?|CHIP_PU)$", re.I)
GATE = re.compile(r"^G(ATE)?\d?$", re.I)


def options(limits=None, fall=(), rise=(), volt=()):
    out = {"limits": limits or {}, "fall": {}, "rise": {}, "volt": {}}
    for ref, row in out["limits"].items():
        lo_hi = row.get("supply") if isinstance(row, dict) else None
        if not (isinstance(lo_hi, list) and len(lo_hi) == 2 and all(isinstance(v, (int, float)) for v in lo_hi) and lo_hi[0] < lo_hi[1]):
            raise ValueError("limits, %s: \"supply\" must be [lowest, highest] in volts" % ref)
        if not str(row.get("source") or "").strip():
            raise ValueError("limits, %s: give the \"source\" (datasheet and page)" % ref)
    for kind, items, size in (("fall", fall, 4), ("rise", rise, 3), ("volt", volt, 1)):
        for item in items:
            net, eq, rest = item.rpartition("=")
            try:
                values = [calc.number(x) for x in rest.split(":")]
            except argparse.ArgumentTypeError as e:
                raise ValueError("--%s %s: %s" % (kind, item, e))
            if not eq or not net or len(values) != size:
                raise ValueError("--%s %s: see the examples at the top of this script" % (kind, item))
            if kind == "fall":
                calc.holdup(1e-6, *values[:3])
                calc.pos(time=values[3])
            elif kind == "rise":
                calc.inrush(1e-6, values[0], values[1])
                calc.pos(max=values[2])
            out[kind][net] = values if size > 1 else values[0]
    return out


def value(text):
    """'4k7', '2.2uF/25V', '0R' -> number in ohm, farad or henry; None when the text is not a value."""
    text = (text or "").strip().replace("Ω", "").replace("ohm", "").replace("μ", "u").replace("µ", "u")
    m = re.match(r"^(\d+(?:\.\d+)?|\.\d+)\s*([pnumkKMR]?)(\d*)\s*([FfHh]?)(?=$|[\s/,;(±])", text)
    if not m:
        m2 = re.match(r"^R(\d+)$", text)
        return float("0." + m2.group(1)) if m2 else None
    whole, unit, tail, _ = m.groups()
    if tail:
        if not unit or "." in whole:
            return None
        whole += "." + tail
    return float(whole) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6}.get(unit, 1)


def short(net):
    return (net or "").rsplit("/", 1)[-1].strip()


def volts(net):
    """The voltage that a rail's name tells, or None."""
    name = short(net).upper()
    if name.startswith(("VBUS", "USB_VBUS")):
        return 5
    m = re.match(r"^([+-]?)V?(\d+)V(\d+)?(?![\dA-Z])", name) or re.match(r"^([+-]?)V?(\d+)\.(\d+)V", name)
    if not m:
        m = re.match(r"^([+-]?)V(\d+)()(?=A?$|_)", name)
    if not m:
        return None
    v = float("%s.%s" % (m.group(2), m.group(3) or 0))
    v = -v if m.group(1) == "-" else v
    return int(v) if v == int(v) else v


def bare(name):
    """Pin name without the marks for 'active low'."""
    return re.sub(r"[~{}#*]|^/|\\", "", (name or "").split("/")[0].strip()).strip("_") or (name or "")


class Board:
    def __init__(self, data, opt):
        self.parts, self.nets, self.opt = data["parts"], data["nets"], opt
        self.kind = {ref: self._kind(ref, p) for ref, p in self.parts.items()}
        self.ground = {n for n in self.nets if GROUND.match(short(n))}
        self.rails = {n for n in self.nets if n not in self.ground and RAIL.match(short(n))
                      and not CONTROL.match(short(n)) and not re.search(r"SENSE|_ADC|_DIV|_FB|PGOOD|_PG$|_DET", short(n), re.I)}
        for ref, part in self.parts.items():
            if self.kind[ref] == "U":
                for pin in part["pins"].values():
                    if pin["net"] and pin["net"] not in self.ground and self.is_supply(pin):
                        self.rails.add(pin["net"])
        for group in ("fall", "rise", "volt"):
            for net in opt[group]:
                if net not in self.nets:
                    raise ValueError("--%s: there is no net %s; the rails are %s" % (group, net, ", ".join(sorted(self.rails))))

    @staticmethod
    def _kind(ref, part):
        letters = re.match(r"^[A-Za-z]*", ref).group(0).upper()
        names = {bare(p["name"]).upper() for p in part["pins"].values()}
        text = (part["value"] + " " + part["desc"]).lower()
        if letters in ("FB", "F", "R", "C", "L", "D", "Q", "K", "Y", "BT", "TP", "SW"):
            return letters
        if letters in ("X", "XTAL"):
            return "Y"
        if letters in ("RL", "RLY", "RELAY"):
            return "K"
        if letters in ("J", "P", "CN", "CON", "USB", "JP", "H", "X1"):
            return "J"
        if letters in ("LED", "ZD", "TVS"):
            return "D"
        if letters == "T" and {"G", "S", "D"} <= names:
            return "Q"
        if letters in ("U", "IC", "MOD", "M", "A", "T", "VR", "REG"):
            return "Q" if names and names <= {"G", "S", "D"} else "K" if "relay" in text else "U"
        return "?"

    def is_supply(self, pin):
        if "power_in" in pin["type"]:
            return not GROUND.match(bare(pin["name"])) and not NEGATIVE.match(pin["name"])
        return bool(SUPPLY.match(bare(pin["name"]))) and not OUTPUTS.match(bare(pin["name"]))

    def on(self, net):
        return [(ref, num, self.parts[ref]["pins"][num]) for ref, num in self.nets.get(net, [])]

    def fixed(self, net):
        return net in self.ground or net in self.rails

    def two(self, net, kinds):
        """(ref, value, the net on the other side) of every two-pin part of these kinds on this net."""
        for ref, num, _ in self.on(net):
            pins = self.parts[ref]["pins"]
            if self.kind[ref] in kinds and len(pins) == 2:
                other = next((p["net"] for k, p in pins.items() if k != num), None)
                if other and other != net:
                    yield ref, value(self.parts[ref]["value"]), other

    def held(self, net, seen=()):
        """Is this net tied to a rail or ground, directly or through resistors?"""
        if self.fixed(net):
            return True
        return any(self.fixed(o) or (len(seen) < 2 and o not in seen and self.held(o, seen + (net,)))
                   for _, _, o in self.two(net, "R"))

    def caps(self, net):
        return [(ref, v or 0.0) for ref, v, o in self.two(net, "C") if o in self.ground]

    def volt(self, net):
        return self.opt["volt"].get(net, volts(net))


def review(data, opt):
    b, found = Board(data, opt), []
    not_judged, measured = [], []

    def add(rule, severity, where, text, action):
        found.append({"rule": rule, "severity": severity, "where": where, "text": text, "action": action,
                      "title": RULES[rule]["title"], "basis": RULES[rule]["basis"]})

    supplies = collections.OrderedDict()
    for ref, part in b.parts.items():
        kind = b.kind[ref]
        names = {num: bare(p["name"]) for num, p in part["pins"].items()}
        if kind == "U":
            supplies[ref] = sorted({p["net"] for p in part["pins"].values() if p["net"] in b.rails and b.is_supply(p)})
            for num, pin in part["pins"].items():
                if not CONTROL.match(names[num]) or "output" in pin["type"]:
                    continue
                label = "%s pin %s (%s)" % (ref, num, pin["name"])
                if not pin["net"] or len(b.on(pin["net"])) == 1:
                    if pin["nc"]:
                        add("SC01", "low", [ref], "%s is open on purpose" % label, "Find in the datasheet that this pin has its own pull-up or pull-down.")
                    else:
                        add("SC01", "high", [ref], "%s is connected to nothing" % label,
                            "Tie it to the level the datasheet asks for, or mark it as unused if the datasheet allows that.")
                elif not b.held(pin["net"]):
                    others = [x for x in b.on(pin["net"]) if x[0] != ref]
                    if all(b.kind[r] == "U" for r, _, _ in others) and not any(OUTPUTS.match(bare(p["name"])) or p["type"] in ("output", "power_out")
                                                                               or RESETOUT.search(p["name"] or "") for _, _, p in others):
                        add("SC02", "medium", [ref, pin["net"]],
                            "%s is driven only by %s; there is no resistor on net %s" % (label, ", ".join(sorted({r for r, _, _ in others})), pin["net"]),
                            "Look up both pins' state during reset. If neither has an internal pull, add a resistor to the safe level.")
            # op-amps
            minus = [n for n in names.values() if re.match(r"^(\d?IN\d?-|-\s?IN\s?\w?|IN\w?-|VIN-|\w?IN-|-)$", n, re.I)]
            plus = [n for n in names.values() if re.match(r"^(\d?IN\d?\+|\+\s?IN\s?\w?|IN\w?\+|VIN\+|\w?IN\+|\+)$", n, re.I)]
            if minus and plus and len(minus) == len(plus):
                for num, pin in part["pins"].items():
                    if pin["net"] and re.match(r"^(\d?OUT\s?\w?|VOUT\w?)$", names[num], re.I) and not b.fixed(pin["net"]):
                        if not _feedback(b, pin["net"], {p["net"] for k, p in part["pins"].items() if names[k] in minus}):
                            continue                     # a comparator, or a loop this script cannot follow
                        path = _to_connector(b, pin["net"])
                        if path:
                            zero = [r for r in path if b.kind.get(r) == "R"]
                            add("SC08", "medium", [ref, path[-1]],
                                "%s pin %s (%s) reaches %s with %s in the path (%s)" % (
                                    ref, num, pin["name"], path[-1], "only the 0 ohm %s" % ", ".join(zero) if zero else "no resistor", " > ".join(path)),
                                "A cable is a capacitor. Compare its capacitance with the part's largest capacitive load in this "
                                "very circuit (gain, supply); if the datasheet does not cover it, add a series resistor and check it on a scope.")
        if kind == "Q":
            for num, pin in part["pins"].items():
                if not GATE.match(names[num]):
                    continue
                if not pin["net"]:
                    add("SC03", "high", [ref], "%s has an open gate" % ref, "Connect the gate.")
                elif not b.held(pin["net"]):
                    source = {p["net"] for k, p in part["pins"].items() if re.match(r"^S(OURCE)?\d?$", names[k], re.I)}
                    if not any(o in source for _, _, o in b.two(pin["net"], "R")):
                        add("SC03", "medium", [ref, pin["net"]], "gate net %s of %s has no resistor to its source or a rail" % (pin["net"], ref),
                            "Until the driver wakes up the gate floats. Add a resistor from gate to source; size it with sch_calc.py gate.")
        if kind == "K":
            coil = [p["net"] for num, p in part["pins"].items() if p["net"] and re.search(r"COIL|^A[12]$|^[+-]$", part["pins"][num]["name"] or "", re.I)]
            if not coil:                                     # symbols without pin names: a transistor pulls on the coil
                coil = [p["net"] for p in part["pins"].values() if p["net"] and not b.fixed(p["net"])
                        and any(b.kind[r] == "Q" and re.match(r"^[DC]", bare(q["name"]), re.I) for r, _, q in b.on(p["net"]))]
            switched = [r for n in coil for r, _, p in b.on(n) if b.kind[r] == "Q" and re.match(r"^[DC]", bare(p["name"]), re.I)]
            if not coil:
                not_judged.append("SC12: %s has no pin named as a coil and no transistor on any pin; check its suppression by hand" % ref)
            elif switched and not any(o in coil or b.fixed(o) for n in coil if not b.fixed(n) for _, _, o in b.two(n, "D")):
                add("SC12", "high", [ref] + switched, "%s is switched by %s and no diode sits across the coil" % (ref, ", ".join(sorted(set(switched)))),
                    "A 12 V relay can make 1000 to 1500 V at turn-off. Add a diode, or a diode with a Zener when the release must be fast.")
            elif switched:
                measured.append("%s has a plain diode across its coil: this protects the transistor but slows the release [TELIFE]. "
                                "Use the release time WITH diode in any power-down calculation." % ref)
        if kind == "Y":
            ends = [p["net"] for p in part["pins"].values() if p["net"] and not b.fixed(p["net"])]
            if len(set(ends)) == 2:
                caps = [sum(v for _, v in b.caps(n)) for n in ends]
                if not all(caps):
                    add("SC07", "medium", [ref], "%s has no load capacitor on %s" % (ref, " and ".join(n for n, c in zip(ends, caps) if not c)),
                        "Fine only if the chip has them inside. Otherwise size them with sch_calc.py caps.")
                else:
                    series = caps[0] * caps[1] / (caps[0] + caps[1])
                    measured.append("%s sees %.3g pF from its two capacitors, plus the stray capacitance; compare with CL in its datasheet [AN2867 p13]"
                                    % (ref, series * 1e12))
        if kind == "C" and len(part["pins"]) == 2:
            nets = [p["net"] for p in part["pins"].values()]
            if None not in nets:
                levels = [0 if n in b.ground else b.volt(n) for n in nets]
                rated = [float(x) for x in re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)\s?V(?![A-Za-z\d])", part["value"] + " " + part["desc"])]
                if rated and None not in levels:
                    across = abs(levels[0] - levels[1])
                    if across > min(rated):
                        add("SC13", "high", [ref], "%s is rated %g V and sits across %g V" % (ref, min(rated), across), "Choose a higher rating.")
        if kind == "BT":
            for pin in part["pins"].values():
                net = pin["net"]
                if net and net not in b.ground:
                    direct = sorted({r for r, _, p in b.on(net) if b.kind[r] == "U" and b.is_supply(p)})
                    if direct:
                        add("SC17", "medium", [ref] + direct, "%s feeds %s with nothing in between" % (ref, ", ".join(direct)),
                            "If the battery can be put in the wrong way round, add a MOSFET or a diode in the path, or use a keyed connector.")

    _i2c(b, add, measured)
    _usb(b, add, measured)
    _pins_together(b, add)

    # rails
    for net in sorted(b.rails):
        users = sorted({r for r, _, p in b.on(net) if b.kind[r] == "U" and (b.is_supply(p) or OUTPUTS.match(bare(p["name"])))})
        caps = b.caps(net)
        if users and not caps:
            add("SC14", "medium", [net] + users, "no capacitor to ground on %s, which feeds or leaves %s" % (net, ", ".join(users)),
                "Put the capacitors of the datasheet's typical circuit on this rail.")
        elif caps:
            measured.append("rail %s: %.3g uF printed, in %d capacitors" % (net, sum(v for _, v in caps) * 1e6, len(caps)))
            unread = [r for r, v in caps if not v]
            if unread:
                not_judged.append("rail %s: no value could be read for %s" % (net, ", ".join(unread)))
    for net, (start, end, amp, need) in opt["fall"].items():
        cap = sum(v for _, v in b.caps(net))
        got = calc.holdup(cap, start, end, amp) if cap else 0
        if got < need:
            add("SC10", "high", [net], "%s falls from %g to %g V in %s, but %s is needed" % (net, start, end, calc.show(got, "s"), calc.show(need, "s")),
                "Needs about %s that stay on this rail, or an earlier warning, or a faster switch." % calc.show(amp * need / (start - end), "F"))
        else:
            measured.append("%s falls from %g to %g V in %s (needed %s), with the printed capacitance" % (net, start, end, calc.show(got, "s"), calc.show(need, "s")))
    for net, (volt, time, limit) in opt["rise"].items():
        cap = sum(v for _, v in b.caps(net))
        if not cap:
            not_judged.append("SC11: %s has no capacitor of its own; name the rail that holds them" % net)
            continue
        got = calc.inrush(cap, volt, time)
        if got > limit:
            add("SC11", "high", [net], "charging %s takes %s, but the source gives %s" % (net, calc.show(got, "A"), calc.show(limit, "A")),
                "Slow the rise (soft start or load switch), or use less capacitance.")
        else:
            measured.append("charging %s takes %s of the %s available" % (net, calc.show(got, "A"), calc.show(limit, "A")))

    # signals between supplies
    crossing = collections.defaultdict(set)
    for net in b.nets:
        if b.fixed(net):
            continue
        users = {r: tuple(supplies[r]) for r, _, _ in b.on(net) if b.kind[r] == "U" and supplies.get(r)}
        for x in users:
            for y in users:
                if x < y and not set(users[x]) & set(users[y]):
                    crossing[(x, y)].add(net)
    for (x, y), nets in sorted(crossing.items()):
        add("SC09", "low", [x, y], "%s (%s) and %s (%s) share %s" % (x, "+".join(supplies[x]), y, "+".join(supplies[y]), _few(nets)),
            "Can one be on while the other is off? Then current flows through the input protection of the dead part. "
            "Check its rating for a voltage on a pin at VDD = 0.")

    # supply ranges
    unknown = []
    for ref, rails in supplies.items():
        if ref in opt["limits"]:
            low, high = opt["limits"][ref]["supply"]
            for net in rails:
                v = b.volt(net)
                if v is None:
                    not_judged.append("SC16: the voltage of %s is unknown; give --volt '%s=...'" % (net, net))
                elif not low <= v <= high:
                    add("SC16", "high", [ref, net], "%s gets %g V on %s, but takes %g to %g V (%s)" % (ref, v, net, low, high, opt["limits"][ref]["source"]),
                        "Move it to another rail or choose another part.")
        elif rails:
            unknown.append("%s on %s" % (ref, "+".join(rails)))
    missing = sorted(set(opt["limits"]) - set(supplies))
    if missing:
        not_judged.append("SC16: the limits file names %s, which is no IC here" % ", ".join(missing))
    if unknown:
        not_judged.append("SC16: supply range of %s; read it in each datasheet and pass --limits" % "; ".join(unknown))

    for net, pins in b.nets.items():
        if len(pins) == 1 and not net.startswith(("$", "Net-(", "unconnected-")):
            ref = pins[0][0]
            if b.kind[ref] not in ("TP",):
                add("SC18", "medium" if RAIL.match(short(net)) else "low", [net, ref], "net %s has one pin only (%s pin %s)" % (net, ref, pins[0][1]), "Compare the spelling with the other end.")

    if not opt["fall"]:
        not_judged.append("SC10: what happens when the power is pulled; give each critical rail's load and the time needed with --fall")
    if not opt["rise"]:
        not_judged.append("SC11: inrush current; give the rise time and the source's limit with --rise")
    strange = [r for r, k in b.kind.items() if k == "?"]
    if strange:
        not_judged.append("unknown kind of part, skipped: %s" % _few(strange))
    not_judged.append("whether each part's circuit equals its datasheet's typical circuit, and whether each pin number is right")
    not_judged += data.get("notes", [])
    found.sort(key=lambda f: (ORDER.index(f["severity"]), f["rule"], str(f["where"])))
    return {"parts": len(b.parts), "nets": len(b.nets), "findings": found, "measured": measured, "not_judged": not_judged}


RESETOUT = re.compile(r"RESET|RST|PG|POWER_?GOOD|OUT", re.I)


def _few(items, most=6):
    items = sorted(items)
    return ", ".join(items[:most]) + (" and %d more" % (len(items) - most) if len(items) > most else "")


def _to_connector(b, net):
    """Nets and parts from here to a connector, through relays, ferrites, switches and 0 ohm only."""
    todo, seen = [(net, [net])], {net}
    while todo:
        here, path = todo.pop(0)
        for ref, num, pin in b.on(here):
            if b.kind[ref] == "J":
                return path + [ref]
            pins = b.parts[ref]["pins"]
            through = []
            if b.kind[ref] == "K" and not re.search(r"COIL", pin["name"] or "", re.I):
                through = _contacts(b.parts[ref], num)
            elif len(pins) == 2 and (b.kind[ref] == "FB" or b.kind[ref] == "SW" or (b.kind[ref] == "R" and value(b.parts[ref]["value"]) == 0)):
                through = [k for k in pins if k != num]
            for k in through:
                nxt = pins[k]["net"]
                if nxt and nxt not in seen and not b.fixed(nxt) and len(path) < 7:
                    seen.add(nxt)
                    known = b.kind[ref] != "K" or pins[k]["name"]      # without names the pole is a guess, so do not print it
                    todo.append((nxt, path + ([ref, nxt] if known else [ref])))
    return None


def _feedback(b, out, minus):
    """Does the output reach the inverting input directly or through at most two passive parts?"""
    near = {out}
    for _ in range(3):
        if near & minus:
            return True
        near |= {o for n in list(near) for _, _, o in b.two(n, "RCL") if not b.fixed(o)}
    return False


def _contacts(part, num):
    """The contacts of the same pole when the names tell the pole (COM1, NO1), else every contact."""
    pins = part["pins"]
    digit = re.findall(r"\d", pins[num]["name"] or "")
    out = [k for k, p in pins.items() if k != num and not re.search(r"COIL", p["name"] or "", re.I)]
    same = [k for k in out if digit and re.findall(r"\d", pins[k]["name"] or "") == digit]
    return same or out


def _i2c(b, add, measured):
    for net in sorted(b.nets):
        name = short(net).upper()
        pins = [(r, bare(p["name"]).upper()) for r, _, p in b.on(net) if b.kind[r] in "UJ"]
        line = re.compile(r"(^|[_\d])(SDA|SCL)\d?($|_)")
        if len(pins) < 2 or b.fixed(net) or re.search(r"I2S|SPI|QSPI", name) or not (line.search(name) or any(line.search(p) for _, p in pins)):
            continue
        pulls = [(ref, v, o) for ref, v, o in b.two(net, "R") if o in b.rails]
        if not pulls:
            add("SC04", "medium" if any(b.kind[r] == "J" for r, _ in pins) else "high", [net], "no pull-up on %s (%s)" % (net, ", ".join(sorted({r for r, _ in pins}))),
                "I2C pins only pull down. Add a resistor to the bus supply, unless a module on this net has one; then write that down.")
            continue
        if any(not v for _, v, _ in pulls):
            continue
        total = 1 / sum(1 / v for _, v, _ in pulls)
        rail = pulls[0][2]
        vdd = b.volt(rail)
        if vdd is None:
            continue
        window = calc.pullup(vdd, 100e-12, "standard")
        if total < window["r_min"]:
            add("SC04", "high", [net] + [r for r, _, _ in pulls], "%s has %.0f ohm of pull-up; at %g V the smallest allowed is %.0f ohm" % (net, total, vdd, window["r_min"]),
                "Use a larger resistor, or remove one of the parallel ones.")
        measured.append("%s: %.3g kohm pull-up is good for %.0f pF at 100 kHz and %.0f pF at 400 kHz [UM10204 p50]"
                        % (net, total / 1e3, min(400, 1e-6 / 0.8473 / total * 1e12), min(400, 300e-9 / 0.8473 / total * 1e12)))


def _usb(b, add, measured):
    for ref, part in b.parts.items():
        if b.kind[ref] != "J":
            continue
        pins = {bare(p["name"]).upper(): p for p in part["pins"].values()}
        cc = [pins.get("CC1"), pins.get("CC2")]
        if all(cc):
            nets = [p["net"] for p in cc]
            if nets[0] and nets[0] == nets[1]:
                add("SC05", "high", [ref], "CC1 and CC2 of %s are joined on %s" % (ref, nets[0]),
                    "Give each its own 5.1 kohm. A cable with a chip puts a second load on the other pin, and the charger then sees the wrong resistance.")
            else:
                for label, net in zip(("CC1", "CC2"), nets):
                    chips = net and any(b.kind[r] == "U" for r, _, _ in b.on(net))
                    down = [v for _, v, o in b.two(net, "R") if o in b.ground] if net else []
                    if not down and not chips:
                        add("SC05", "high", [ref], "%s of %s has no resistor to ground" % (label, ref), "Add 5.1 kohm to ground on both pins, or a charger will not switch on.")
                    elif down and down[0] and not 5100 * 0.8 <= down[0] <= 5100 * 1.2:
                        add("SC05", "high", [ref], "%s of %s has %.3g kohm; a device needs 5.1 kohm" % (label, ref, down[0] / 1e3), "Use 5.1 kohm (1 % if the current level is read).")
        start = [p["net"] for name, p in pins.items() if name.startswith("VBUS") and p["net"]]
        if start:
            seen, todo, caps, chain = set(start), list(start), [], []
            while todo:
                net = todo.pop()
                caps += b.caps(net)
                for r, v, o in b.two(net, ("D", "F", "FB", "L", "R")):
                    if b.kind[r] == "D" and any(p["net"] == net and re.match(r"^(K|C|CATHODE|-)$", p["name"] or "", re.I)
                                                for p in b.parts[r]["pins"].values()):
                        continue                         # the current would run backwards
                    if o not in seen and o not in b.ground and (b.kind[r] != "R" or (v is not None and v <= 1)):
                        seen.add(o)
                        todo.append(o)
                        chain.append(r)
            total = sum(v for _, v in dict(caps).items())
            text = "%.3g uF sit on VBUS of %s%s" % (total * 1e6, ref, " (counted through %s)" % _few(chain) if chain else "")
            if total > 10e-6 * 1.0001:
                # one 10 % capacitor tolerance over the limit is a remark, not a problem
                add("SC06", "medium" if total > 11e-6 else "low", [ref], text + "; above 10 uF the device must limit its inrush current", "Use less, or a load switch with a slow rise.")
            else:
                measured.append(text + ", limit 10 uF [SLVS490 p24]")


def _pins_together(b, add):
    for net in b.nets:
        pins = [(r, bare(p["name"]).upper()) for r, _, p in b.on(net) if b.kind[r] == "U"]
        have = {tag: sorted({r for r, n in pins if re.search(r"(^|_)%s\d?$" % tag, n)}) for tag in ("SDA", "SCL")}
        if have["SDA"] and have["SCL"]:
            add("SC15", "high", [net], "%s joins SDA of %s with SCL of %s" % (net, ", ".join(have["SDA"]), ", ".join(have["SCL"])), "Swap the two lines.")
        for tag in ("TXD?", "RXD?"):
            same = sorted({r for r, n in pins if re.match(r"^(UART\d?_?)?%s\d?$" % tag, n)})
            if len(same) > 1 and not re.search(r"SPI|CAN", short(net).upper()):
                add("SC15", "medium", [net], "%s joins the %s pins of %s" % (net, tag[:2], " and ".join(same)),
                    "Transmit must meet receive. Some makers name the pin after the other side: read both pin descriptions.")


def text_report(path, rep):
    n = collections.Counter(f["severity"] for f in rep["findings"])
    out = ["Schematic review: %s" % path, "%d parts, %d nets | %s" % (rep["parts"], rep["nets"], ", ".join("%d %s" % (n[s], s) for s in ORDER)), ""]
    for f in rep["findings"]:
        out += ["[%s] %s: %s" % (f["severity"], f["rule"], f["title"]), "    " + f["text"], "    do:    " + f["action"], "    basis: " + f["basis"]]
    out += ["", "Measured"] + ["  - " + m for m in rep["measured"]] + ["", "Not judged"] + ["  - " + m for m in rep["not_judged"]]
    keys = sorted({k for k in calc.SOURCES if any(k in x for x in [f["basis"] for f in rep["findings"]] + rep["measured"])})
    return "\n".join(out + ["", "Sources (links in references/schematic-method.md)"] + ["  %s: %s" % (k, calc.SOURCES[k]) for k in keys])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("schematic")
    ap.add_argument("--limits", help="JSON file with supply ranges and their sources")
    for name in ("fall", "rise", "volt"):
        ap.add_argument("--" + name, action="append", default=[])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        limits = None
        if a.limits:
            with open(a.limits, encoding="utf-8") as fh:
                limits = json.load(fh)
            if not isinstance(limits, dict):
                raise ValueError("%s must hold an object: {\"U1\": {...}}" % a.limits)
        rep = review(sch_netlist.load(a.schematic), options(limits, a.fall, a.rise, a.volt))
    except (sch_netlist.NetlistError, ValueError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps(rep, indent=1, ensure_ascii=False) if a.json else text_report(a.schematic, rep))
    return 1 if any(f["severity"] == "high" for f in rep["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
