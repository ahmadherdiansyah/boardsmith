"""Rule fixtures for pcb_judge.py: one small board per behaviour.

Each case builds a board with a known defect (or a known-good layout) and says
which rules must fire and which must not. Add a case here before changing or
adding a rule, watch it fail, then change the rule.

Run through tests/run_selfcheck.py with KiCad's Python.
"""
import json
import os
import re

import pcbnew

CASES = []


def case(fire=(), quiet=(), **opts):
    """Register a builder. fire/quiet are rule IDs that must / must not appear."""
    def wrap(fn):
        CASES.append((fn.__name__, fn, tuple(fire), tuple(quiet), opts))
        return fn
    return wrap


def rules_and_levels(j):
    """{"S09", "S09:high", ...}: a case may ask for a rule or for a rule at one severity."""
    return {f["rule"] for f in j.findings} | {"%s:%s" % (f["rule"], f["severity"]) for f in j.findings}


class B:
    """Minimal board builder in millimetres."""

    def __init__(self, w=60, h=40, layers=2, stackup=None):
        self.b = pcbnew.BOARD()
        self.b.SetCopperLayerCount(layers)
        self.stackup = stackup
        self.nets = {}
        pts = [(0, 0), (w, 0), (w, h), (0, h), (0, 0)]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            s = pcbnew.PCB_SHAPE(self.b)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(self.v(x1, y1))
            s.SetEnd(self.v(x2, y2))
            s.SetLayer(pcbnew.Edge_Cuts)
            s.SetWidth(pcbnew.FromMM(0.1))
            self.b.Add(s)

    @staticmethod
    def v(x, y):
        return pcbnew.VECTOR2I(pcbnew.FromMM(float(x)), pcbnew.FromMM(float(y)))

    def net(self, name):
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def track(self, net, pts, w=0.2, layer=pcbnew.F_Cu):
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(self.v(*a))
            t.SetEnd(self.v(*c))
            t.SetWidth(pcbnew.FromMM(w))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            self.b.Add(t)

    def arc(self, net, start, mid, end, w=0.2, layer=pcbnew.F_Cu):
        a = pcbnew.PCB_ARC(self.b)
        a.SetStart(self.v(*start))
        a.SetMid(self.v(*mid))
        a.SetEnd(self.v(*end))
        a.SetWidth(pcbnew.FromMM(w))
        a.SetLayer(layer)
        a.SetNet(self.net(net))
        self.b.Add(a)

    def via(self, net, x, y, drill=0.3, dia=0.6):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(self.v(x, y))
        v.SetDrill(pcbnew.FromMM(drill))
        v.SetWidth(pcbnew.FromMM(dia))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(self.net(net))
        self.b.Add(v)

    def part(self, ref, x, y, pads, value="", side="F"):
        """pads: (number, net, dx, dy, w, h[, drill])"""
        fp = pcbnew.FOOTPRINT(self.b)
        fp.SetReference(ref)
        fp.SetValue(value)
        self.b.Add(fp)
        for spec in pads:
            num, net, dx, dy, w, h = spec[:6]
            drill = spec[6] if len(spec) > 6 else 0
            p = pcbnew.PAD(fp)
            p.SetNumber(str(num))
            p.SetShape(pcbnew.PAD_SHAPE_RECT)
            p.SetSize(self.v(w, h))
            if drill:
                p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
                p.SetDrillSize(self.v(drill, drill))
                p.SetLayerSet(pcbnew.PAD.PTHMask())
            else:
                p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
                p.SetLayerSet(pcbnew.PAD.SMDMask())
            if net:
                p.SetNet(self.net(net))
            fp.Add(p)
            p.SetPosition(self.v(dx, dy))
        fp.SetPosition(self.v(x, y))
        if side == "B":
            fp.Flip(fp.GetPosition(), False)
        return fp

    def zone(self, net, layer, box, fill=True, relief=None):
        z = pcbnew.ZONE(self.b)
        x0, y0, x1, y1 = box
        o = z.Outline()
        o.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.Append(self.v(x, y))
        z.SetLayer(layer)
        z.SetNet(self.net(net))
        if relief == "solid":
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        self.b.Add(z)
        if fill:
            self.fill = True
        return z

    def text(self, text, x, y, layer=pcbnew.F_SilkS):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(text)
        t.SetPosition(self.v(x, y))
        t.SetLayer(layer)
        self.b.Add(t)

    def save(self, path):
        if getattr(self, "fill", False):
            self.b.BuildConnectivity()
            pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones())
        pcbnew.SaveBoard(path, self.b)
        if self.stackup:  # ((thickness_mm, Er or None for copper), ...) from top to bottom
            names = iter([self.b.GetLayerName(l) for l in self.b.GetEnabledLayers().CuStack()])
            rows = ['(layer "%s" (type "copper") (thickness %g))' % (next(names), t) if er is None else
                    '(layer "dielectric %d" (type "core") (thickness %g) (material "FR4") (epsilon_r %g) (loss_tangent 0.02))'
                    % (i, t, er) for i, (t, er) in enumerate(self.stackup)]
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text.replace("(setup", "(setup (stackup %s)" % " ".join(rows), 1))


def split(x0, x1, y, step=1.0):
    """A straight horizontal run drawn as many short segments (autorouter style)."""
    n = int(round((x1 - x0) / step))
    return [(x0 + i * step, y) for i in range(n + 1)]


# --------------------------------------------------- net naming (KiCad style)
@case(fire=("R03",))
def rf_net_with_sheet_path():
    """KiCad writes hierarchical labels as /RF_OUT; the RF domain must still run."""
    b = B()
    b.track("/RF_OUT", [(5, 10), (35, 10)], w=0.3)
    return b


@case(fire=("R03",))
def rf_net_antenna_suffix():
    b = B()
    b.track("/Radio/SMA_ANT", [(5, 10), (35, 10)], w=0.3)
    return b


@case(fire=("P03",))
def rail_named_like_a_power_symbol():
    """+3.3V is KiCad's own power-symbol name."""
    b = B()
    b.part("U1", 10, 10, [(1, "+3.3V", 0, 0, 0.6, 0.6), (2, "GND", 2, 0, 0.6, 0.6)])
    b.part("C1", 45, 10, [(1, "+3.3V", 0, 0, 0.6, 0.6), (2, "GND", 1, 0, 0.6, 0.6)])
    return b


@case(quiet=("G02",))
def unconnected_pin_nets_are_not_signals():
    b = B()
    b.part("U1", 10, 10, [(1, "unconnected-(U1-CLK_OUT-Pad1)", 0, 0, 0.6, 0.6)])
    b.track("USB_DP", [(5, 5), (8, 5)])
    b.part("R1", 5, 5, [(1, "USB_DP", 0, 0, 0.6, 0.6), (2, "X", 1, 0, 0.6, 0.6)])
    return b


@case(quiet=("R03",))
def agnd_plane_is_a_ground_plane():
    b = B()
    b.track("RF_OUT", [(5, 10), (35, 10)], w=0.3)
    b.zone("AGND", pcbnew.B_Cu, (1, 1, 59, 39))
    return b


# ------------------------------------------------------------ decoupling
@case(fire=("P07",), quiet=("P03",))
def power_pin_without_any_capacitor():
    b = B()
    b.part("U1", 10, 10, [(1, "3V3", 0, 0, 0.6, 0.6), (2, "GND", 2, 0, 0.6, 0.6)])
    b.part("C1", 12, 14, [(1, "5V", 0, 0, 0.6, 0.6), (2, "GND", 1, 0, 0.6, 0.6)])
    return b


@case(quiet=("P03", "P07"))
def power_pin_with_local_capacitor():
    b = B()
    b.part("U1", 10, 10, [(1, "+3.3V", 0, 0, 0.6, 0.6), (2, "GND", 2, 0, 0.6, 0.6)])
    b.part("C1", 10, 12, [(1, "+3.3V", 0, 0, 0.6, 0.6), (2, "GND", 1, 0, 0.6, 0.6)])
    return b


# ------------------------------------ thresholds, each at the value its source gives
def _via_with_ground(distance, net="SPI_SCK"):
    b = B()
    b.track(net, [(5, 10), (20, 10)])
    b.via(net, 20, 10)
    b.track(net, [(20, 10), (35, 10)], layer=pcbnew.B_Cu)
    b.via("GND", 20, 10 + distance)
    return b


@case(quiet=("G01",))
def clock_via_with_ground_at_200_mil():
    return _via_with_ground(5.0)


@case(fire=("G01:medium",))
def clock_via_with_ground_beyond_200_mil():
    return _via_with_ground(5.3)


@case(quiet=("R02",))
def rf_via_with_ground_close():
    return _via_with_ground(1.5, "RF_OUT")


@case(fire=("R02:info",), quiet=("R02:medium",))
def rf_via_with_ground_beyond_a_twentieth_wave():
    return _via_with_ground(5, "RF_OUT")


@case(fire=("R02:medium",))
def rf_via_with_ground_beyond_a_quarter_wave():
    return _via_with_ground(25, "RF_OUT")


@case(fire=("G02:info",))
def clock_without_series_resistor():
    b = B()
    b.track("SPI_SCK", [(5, 10), (20, 10)])
    return b


@case(quiet=("G02",))
def usb_pair_needs_no_series_resistor():
    b = B()
    b.track("USB_DP", [(5, 10), (20, 10)])
    b.track("USB_DM", [(5, 10.4), (20, 10.4)])
    return b


def _pair_with_skew(a, b_, skew):
    b = B()
    b.track(a, [(5, 10), (30, 10)])
    b.track(b_, [(5, 10.4), (30 - skew, 10.4)])
    return b


@case(quiet=("G03",))
def pair_skew_one_mm():
    return _pair_with_skew("USB_DP", "USB_DM", 1.0)


@case(fire=("G03:info",), quiet=("G03:medium",))
def usb2_pair_skew_two_mm():
    return _pair_with_skew("USB_DP", "USB_DM", 2.0)


@case(fire=("G03:medium",))
def fast_pair_skew_two_mm():
    return _pair_with_skew("PCIE_TX_P", "PCIE_TX_N", 2.0)


def _clock_beside_data(gap):
    b = B()
    b.track("SPI_SCK", split(5, 25, 10.0))
    b.track("DATA", split(5.5, 25.5, 10.2 + gap))
    return b


@case(fire=("G05",))
def clock_coupling_over_short_segments():
    return _clock_beside_data(0.6)


@case(quiet=("G05",))
def clock_thirty_mil_from_its_neighbour():
    return _clock_beside_data(0.9)


@case(quiet=("G06",))
def loosely_coupled_pair_is_allowed():
    """A wide, constant gap is a legal pair: only its impedance matters."""
    b = B()
    for i in range(4):
        b.track("USB_DP", [(5 + 5 * i, 10), (10 + 5 * i, 10)])
        b.track("USB_DM", [(5 + 5 * i, 11), (10 + 5 * i, 11)])
    return b


@case(fire=("G06:low",))
def pair_gap_changes_along_the_run():
    b = B()
    for i, gap in enumerate((0.4, 0.4, 1.0, 1.0, 0.4, 0.4)):
        b.track("USB_DP", [(5 + 5 * i, 10), (10 + 5 * i, 10)])
        b.track("USB_DM", [(5 + 5 * i, 10 + gap), (10 + 5 * i, 10 + gap)])
    return b


def _stub(net):
    b = B(layers=4)
    b.track(net, [(5, 10), (20, 10)])
    b.via(net, 20, 10)
    b.track(net, [(20, 10), (35, 10)], layer=pcbnew.In1_Cu)
    return b


@case(quiet=("G08",))
def one_mm_stub_on_usb2_is_harmless():
    return _stub("USB_DP")


@case(quiet=("G08",))
def one_mm_stub_at_five_gigabit():
    """300 mil / 5 Gb/s allows 1.52 mm; the stub is about 1.07 mm."""
    return _stub("USB3_TX_P")


@case(fire=("G08",))
def one_mm_stub_at_ten_gigabit():
    return _stub("SERDES_TX_P")


@case(fire=("S14:info",), quiet=("S14:high",))
def track_below_five_mil():
    b = B()
    b.track("DATA", [(5, 10), (15, 10)], w=0.1)
    return b


@case(fire=("S14:high",))
def track_below_the_fab_minimum():
    b = B()
    b.track("DATA", [(5, 10), (15, 10)], w=0.08)
    return b


def _track_at_the_edge(distance):
    b = B()
    b.track("DATA", [(5, distance + 0.1), (15, distance + 0.1)])
    return b


@case(quiet=("S09",))
def track_a_quarter_mm_from_the_edge():
    return _track_at_the_edge(0.27)


@case(fire=("S09:medium",), quiet=("S09:high",))
def track_below_a_quarter_mm_from_the_edge():
    return _track_at_the_edge(0.22)


@case(fire=("S09:high",))
def track_below_the_routing_minimum():
    return _track_at_the_edge(0.17)


def _deep_via(drill):
    b = B()
    b.via("DATA", 10, 10, drill=drill, dia=drill + 0.3)
    return b


@case(quiet=("S12",))
def via_at_eight_to_one():
    return _deep_via(0.2)


@case(fire=("S12:info",), quiet=("S12:medium",))
def via_at_nine_to_one():
    return _deep_via(0.178)


@case(fire=("S12:medium", "S08:low"))
def via_deeper_than_ten_to_one():
    return _deep_via(0.15)


@case(fire=("S08:high",))
def drill_below_every_mechanical_minimum():
    return _deep_via(0.12)


def _header(ring, layers=2):
    b = B(layers=layers)
    b.part("J1", 5, 20, [(1, "DATA", 0, 0, 1.0 + 2 * ring, 1.0 + 2 * ring, 1.0)])
    return b


@case(fire=("S13:medium",))
def two_layer_pad_ring_below_018():
    return _header(0.16)


@case(fire=("S13:info",), quiet=("S13:medium",))
def four_layer_pad_ring_above_015():
    return _header(0.16, layers=4)


@case(quiet=("S13",))
def pad_ring_of_a_quarter_mm():
    return _header(0.25)


def _chip_in_a_pour(w, h, pitch):
    b = B()
    b.zone("GND", pcbnew.F_Cu, (12 + pitch / 2, 5, 30, 35), relief="solid")
    b.part("R1", 12, 20, [(1, "DATA", 0, 0, w, h), (2, "GND", pitch, 0, w, h)])
    b.track("DATA", [(12, 20), (6, 20)], w=0.15)
    return b


@case(fire=("M05:low",))
def chip_0402_with_one_pad_buried():
    return _chip_in_a_pour(0.54, 0.64, 1.02)


@case(fire=("M05:info",), quiet=("M05:low",))
def chip_0603_with_one_pad_buried():
    return _chip_in_a_pour(0.8, 0.95, 1.65)


@case(quiet=("M05",))
def chip_0805_with_one_pad_buried():
    """The published experiment saw no tombstoning on 0805 and 1206."""
    return _chip_in_a_pour(1.03, 1.4, 1.83)


def _test_point(size, side="F"):
    b = B()
    b.part("TP1", 20, 20, [(1, "DATA", 0, 0, size, size)], side=side)
    return b


@case(fire=("M07:low",))
def test_point_on_top_below_forty_mil():
    return _test_point(0.95)


@case(fire=("M07:info",), quiet=("M07:low",))
def test_point_on_the_bottom_above_35_mil():
    return _test_point(0.95, side="B")


@case(quiet=("M07",))
def test_point_of_fifty_mil():
    return _test_point(1.3)


def _two_rails(w, gap):
    b = B()
    b.track("5V", split(5, 25, 10.0), w=w)
    b.track("3V3", split(5.5, 25.5, 10.0 + w + gap), w=w)
    return b


@case(fire=("P06:medium",), current=["5V=2", "3V3=2"])
def hot_rails_over_short_segments():
    return _two_rails(0.5, 0.3)


@case(fire=("P06:info",), quiet=("P06:medium",), current=["5V=2", "3V3=2"])
def hot_rails_ten_mm_apart():
    return _two_rails(0.5, 10)


@case(quiet=("P06",), current=["5V=0.5", "3V3=0.5"])
def rails_with_a_thin_sense_branch_elsewhere():
    """Only the copper that runs side by side carries the joint current, not a thin branch far away."""
    b = _two_rails(1.0, 0.3)
    b.track("5V", [(5, 10), (5, 2)], w=0.2)
    b.track("3V3", [(25.5, 11.3), (25.5, 20)], w=0.2)
    return b


@case(quiet=("P06",), current=["5V=0.5", "3V3=0.5"])
def rails_wide_enough_for_their_joint_current():
    return _two_rails(1.0, 0.3)


def _exposed_pad():
    b = B()
    b.part("U1", 20, 20, [(i, "N%d" % i, -2.5, i * 0.5 - 1, 0.6, 0.3) for i in range(1, 5)]
           + [(5, "GND", 0, 0, 3, 3)])
    return b


@case(fire=("P09:info",))
def exposed_pad_without_vias():
    return _exposed_pad()


@case(fire=("P09:medium",), thermal=["U1=1:2:40"])
def exposed_pad_of_a_declared_heat_source():
    return _exposed_pad()


def _crystal(distance):
    b = B()
    b.part("Y1", 20, 20, [(1, "XIN", 0, 0, 1, 1), (2, "XOUT", 2.5, 0, 1, 1)], value="8MHz")
    b.part("U1", 20 - distance, 20, [(1, "XIN", 0, 0, 0.6, 0.3), (2, "GND", 0, 2, 0.6, 0.3)])
    return b


@case(quiet=("C01",))
def crystal_eleven_mm_away():
    return _crystal(11)


@case(fire=("C01",))
def crystal_thirteen_mm_away():
    return _crystal(13)


def _tvs(connector_to_tvs, tvs_to_ic):
    b = B()
    b.part("J1", 5, 20, [(1, "DATA", 0, 0, 0.6, 1.5), (2, "GND", 1.5, 0, 0.6, 1.5)])
    b.part("D1", 5 + connector_to_tvs, 20, [(1, "DATA", 0, 0, 0.6, 0.6), (2, "GND", 0, 1.5, 0.6, 0.6)], value="PESD5V0")
    b.part("U1", 5 + connector_to_tvs + tvs_to_ic, 20, [(1, "DATA", 0, 0, 0.6, 0.3), (2, "GND", 0, 2, 0.6, 0.3)])
    return b


@case(fire=("E01:medium",))
def tvs_nearer_to_the_chip_than_to_the_connector():
    return _tvs(10, 3)


@case(quiet=("E01",))
def tvs_nearer_to_the_connector():
    return _tvs(4, 25)


def _track_beside_a_screw(distance):
    """An M3 pan head is 5.6 mm wide (ISO 7045); ECSS asks for 0.5 mm more."""
    b = B()
    b.part("H1", 10, 10, [("", None, 0, 0, 3.2, 3.2, 3.2)])
    b.track("DATA", [(5, 10 + distance + 0.1), (20, 10 + distance + 0.1)])
    return b


@case(fire=("M08",))
def track_within_half_a_mm_of_a_screw_head():
    return _track_beside_a_screw(3.2)


@case(quiet=("M08",))
def track_more_than_half_a_mm_from_a_screw_head():
    return _track_beside_a_screw(3.4)


@case(fire=("G12",))
def clock_two_mm_inside_its_plane():
    b = B()
    b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 21.8))
    b.track("SPI_SCK", [(5, 19.8), (45, 19.8)])
    return b


# --------------------------------------------------- lengths, pairs, coupling
@case(fire=("G03",))
def pair_skew_hidden_in_an_arc():
    """The chord of the arc matches the straight side; the copper is 5.7 mm longer."""
    b = B()
    b.track("USB_DP", [(5, 10), (25, 10)])
    b.track("USB_DM", [(5, 10.4), (10, 10.4)])
    b.arc("USB_DM", (10, 10.4), (15, 15.4), (20, 10.4))
    b.track("USB_DM", [(20, 10.4), (25, 10.4)])
    return b


@case(fire=("G03",))
def pair_with_sheet_path():
    b = B()
    b.track("/USB_DP", [(5, 10), (30, 10)])
    b.track("/USB_DN", [(5, 10.4), (22, 10.4)])
    return b


@case(fire=("G03",))
def pair_found_by_suffix():
    b = B()
    b.track("ETH_TX_P", [(5, 10), (30, 10)])
    b.track("ETH_TX_N", [(5, 10.4), (22, 10.4)])
    return b


@case(quiet=("G03", "G04", "G06"))
def battery_and_speaker_are_not_pairs():
    b = B()
    b.track("BATT+", [(5, 10), (30, 10)], w=1.0)
    b.track("BATT-", [(5, 14), (12, 14)], w=1.0)
    b.track("SPK_P", [(5, 20), (30, 20)])
    b.track("SPK_N", [(5, 24), (12, 24)])
    b.track("USB_CC1", [(5, 30), (6, 30)])
    return b


@case(fire=("R05",))
def rf_coupling_over_short_segments():
    b = B()
    b.track("RF_OUT", split(5, 25, 10.0), w=0.3)
    b.track("DATA", split(5.5, 25.5, 10.6))
    return b


# ------------------------------------------------------------- file state
@case(fire=("S11",))
def zone_saved_without_a_fill():
    b = B()
    b.track("RF_OUT", [(5, 10), (35, 10)], w=0.3)
    b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 39), fill=False)
    return b


@case(quiet=("S11",))
def zone_saved_with_a_fill():
    b = B()
    b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 39))
    return b


# ------------------------------------------------ fabrication and assembly
@case(quiet=("M09", "P09"))
def via_array_in_an_exposed_pad():
    b = B()
    b.part("U1", 20, 20, [(9, "GND", 0, 0, 1.6, 1.6)] + [
        (i + 1, "S%d" % i, -1.5 if i < 4 else 1.5, -0.75 + 0.5 * (i % 4), 0.6, 0.25) for i in range(8)])
    for dx in (-0.5, 0.5):
        for dy in (-0.5, 0.5):
            b.via("GND", 20 + dx, 20 + dy, drill=0.2, dia=0.45)
    return b


@case(quiet=("M09",))
def capped_via_in_a_small_pad():
    b = B()
    b.part("C1", 20, 20, [(1, "3V3", 0, 0, 0.9, 0.95), (2, "GND", 1.6, 0, 0.9, 0.95)])
    b.via("GND", 21.6, 20)
    for v in b.b.GetTracks():
        v.SetFillingMode(pcbnew.FILLING_MODE_FILLED)
        v.SetCappingMode(pcbnew.CAPPING_MODE_CAPPED)
    return b


@case(quiet=("P03", "P07"))
def battery_negative_is_a_return_not_a_rail():
    b = B()
    b.part("U1", 20, 20, [(i + 1, n, 0, i * 0.65, 1.2, 0.35) for i, n in enumerate(
        ("BATT_N", "OD", "OC", "CS", "TD", "PACK_N"))])
    b.part("C1", 45, 20, [(1, "BATT_N", 0, 0, 0.9, 0.95), (2, "GND", 1.6, 0, 0.9, 0.95)])
    return b


@case(fire=("M11",))
def board_without_a_revision():
    b = B()
    b.text("POWER IN", 20, 5)
    return b


@case(quiet=("M11",))
def board_with_a_revision():
    b = B()
    b.text("Radio rev C", 20, 5)
    return b


@case(fire=("S09",))
def pour_too_close_to_the_edge():
    b = B()
    # KiCad's own default keeps 0.5 mm; a project that lowers it gets the defect.
    b.b.GetDesignSettings().m_CopperEdgeClearance = pcbnew.FromMM(0.05)
    b.zone("GND", pcbnew.B_Cu, (0.05, 0.05, 59.95, 39.95))
    return b


@case(fire=("S09",))
def pad_too_close_to_the_edge():
    b = B()
    b.part("C1", 0.6, 20, [(1, "DATA", 0, 0, 0.9, 0.95), (2, "GND", 1.6, 0, 0.9, 0.95)])
    return b


def _antenna_feed(part):
    b = B()
    b.part("U1", 10, 20, [(1, "RF_ANT", 0, 0, 1, 1), (2, "GND", 2, 0, 1, 1)])
    b.track("RF_ANT", [(10, 20), (40, 20)], w=0.3)
    b.part(part[0], 40, 20, [(1, "RF_ANT", 0, 0, 1, 1), (2, "GND", 0, 4, 1, 1)], value=part[1])
    return b


@case(fire=("R07",))
def chip_antenna_without_a_keepout():
    return _antenna_feed(("AE1", "Chip antenna 868 MHz"))


@case(quiet=("R07",))
def coax_connector_needs_no_antenna_keepout():
    return _antenna_feed(("J1", "SMA antenna connector"))


@case(fire=("P03",))
def rail_with_its_voltage_at_the_end():
    b = B()
    b.part("U1", 10, 10, [(1, "VSA_4V0", 0, 0, 0.6, 0.6), (2, "GND", 2, 0, 0.6, 0.6)])
    b.part("C1", 45, 10, [(1, "VSA_4V0", 0, 0, 0.6, 0.6), (2, "GND", 1, 0, 0.6, 0.6)])
    return b


@case(quiet=("P03",))
def enable_line_named_after_a_rail():
    b = B()
    b.part("U1", 10, 10, [(1, "EN_3V3", 0, 0, 0.6, 0.6), (2, "GND", 2, 0, 0.6, 0.6)])
    b.part("C1", 45, 10, [(1, "EN_3V3", 0, 0, 0.6, 0.6), (2, "GND", 1, 0, 0.6, 0.6)])
    return b


@case(fire=("M08",))
def battery_pad_under_an_unnamed_screw():
    b = B()
    b.part("", 20, 20, [("", "", 0, 0, 3.2, 3.2, 3.2)])
    b.part("R4", 22.2, 20, [(1, "+BATT", 0, 0, 0.9, 0.95), (2, "SENSE", 1.6, 0, 0.9, 0.95)])
    return b


@case(quiet=("S09",))
def part_parked_outside_the_outline():
    b = B()
    b.part("C1", -20, 20, [(1, "DATA", 0, 0, 0.9, 0.95), (2, "GND", 1.6, 0, 0.9, 0.95)])
    return b


@case(quiet=("M08",))
def unconnected_pad_under_a_screw():
    b = B()
    b.part("", 20, 20, [("", "", 0, 0, 3.2, 3.2, 3.2)])
    b.part("J1", 22.2, 20, [(1, "unconnected-(J1-Pin_1-Pad1)", 0, 0, 0.9, 0.95)])
    return b


@case(quiet=("M08",))
def connector_with_its_own_large_holes():
    b = B()
    b.part("J1", 20, 20, [("", "", 0, 0, 3.2, 3.2, 3.2), (1, "VBUS", 2.4, 0, 0.9, 0.95), (2, "GND", 4, 0, 0.9, 0.95)])
    return b


@case(quiet=("S09", "S12", "S13"))
def ordinary_board_edges_and_holes():
    b = B()
    b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 39))
    b.via("GND", 10, 10)
    b.part("J1", 5, 20, [(1, "DATA", 0, 0, 1.7, 1.7, 1.0), (2, "GND", 2.54, 0, 1.7, 1.7, 1.0)])
    return b


@case(quiet=("S07",))
def half_mm_via_is_a_normal_via():
    """0.25/0.50 mm is the metric 10/20 mil via; its 0.125 mm ring is standard."""
    b = B()
    b.via("DATA", 10, 10, drill=0.25, dia=0.5)
    return b


@case(fire=("M05",))
def chip_part_with_one_pad_buried_in_copper():
    b = B()
    b.zone("GND", pcbnew.F_Cu, (12.2, 5, 30, 35), relief="solid")
    b.part("R1", 12, 20, [(1, "DATA", 0, 0, 0.6, 0.7), (2, "GND", 1.4, 0, 0.6, 0.7)])
    b.track("DATA", [(12, 20), (6, 20)], w=0.15)
    return b


@case(quiet=("M05",))
def chip_part_with_thermal_relief():
    b = B()
    b.zone("GND", pcbnew.F_Cu, (12.2, 5, 30, 35))
    b.part("R1", 12, 20, [(1, "DATA", 0, 0, 0.6, 0.7), (2, "GND", 1.4, 0, 0.6, 0.7)])
    b.track("DATA", [(12, 20), (6, 20)], w=0.15)
    return b


@case(fire=("M06",))
def through_hole_pin_solid_in_a_plane():
    b = B()
    b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 39), relief="solid")
    b.part("J1", 20, 20, [(1, "DATA", 0, 0, 1.7, 1.7, 1.0), (2, "GND", 2.54, 0, 1.7, 1.7, 1.0)])
    return b


@case(fire=("M08",))
def track_under_a_screw_head():
    b = B()
    b.part("H1", 10, 10, [("", None, 0, 0, 3.2, 3.2, 3.2)])
    b.track("DATA", [(5, 12.2), (20, 12.2)])
    return b


@case(quiet=("M08",))
def track_clear_of_a_screw_head():
    b = B()
    b.part("H1", 10, 10, [("", None, 0, 0, 3.2, 3.2, 3.2)])
    b.track("DATA", [(5, 14), (20, 14)])
    return b


@case(fire=("M09",))
def open_via_in_a_small_pad():
    b = B()
    b.part("C1", 20, 20, [(1, "DATA", 0, 0, 0.9, 0.9), (2, "GND", 1.6, 0, 0.9, 0.9)])
    b.via("DATA", 20, 20)
    return b


@case(quiet=("M09", "P09"))
def vias_in_a_thermal_pad():
    b = B()
    b.part("U1", 20, 20, [(i, "N%d" % i, -2.5, i * 0.5 - 1, 0.6, 0.3) for i in range(1, 5)]
           + [(5, "GND", 0, 0, 3, 3)])
    for dx in (-0.7, 0.7):
        for dy in (-0.7, 0.7):
            b.via("GND", 20 + dx, 20 + dy)
    return b


# ------------------------------------------------ return path and symmetry
def _four_layer_with_split_reference(cap):
    b = B(layers=4)
    b.zone("GND", pcbnew.In1_Cu, (1, 1, 59, 39))
    b.zone("3V3", pcbnew.In2_Cu, (1, 1, 59, 39))
    b.track("SPI_SCK", [(5, 10), (20, 10)])
    b.via("SPI_SCK", 20, 10)
    b.track("SPI_SCK", [(20, 10), (35, 10)], layer=pcbnew.B_Cu)
    b.via("GND", 21, 11)
    if cap:
        b.part("C1", 20, 12, [(1, "3V3", 0, 0, 0.6, 0.6), (2, "GND", 1.2, 0, 0.6, 0.6)])
    return b


@case(fire=("G11",), quiet=("G01",))
def reference_moves_from_gnd_to_power():
    """A GND via beside the signal via does not help when the new plane is 3V3."""
    return _four_layer_with_split_reference(cap=False)


@case(quiet=("G11", "G01"))
def reference_change_bridged_by_a_capacitor():
    return _four_layer_with_split_reference(cap=True)


@case(fire=("G12",))
def clock_along_the_edge_of_its_plane():
    b = B()
    b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 20))
    b.track("SPI_SCK", [(5, 19.8), (45, 19.8)])
    return b


@case(quiet=("G12", "G09"))
def clock_well_inside_its_plane():
    b = B()
    b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 39))
    b.track("SPI_SCK", [(5, 19.8), (45, 19.8)])
    return b


@case(fire=("G13",))
def pair_with_a_via_on_one_side_only():
    b = B()
    b.track("USB_DP", [(5, 10), (25, 10)])
    b.track("USB_DM", [(5, 10.4), (15, 10.4)])
    b.via("USB_DM", 15, 10.4)
    b.track("USB_DM", [(15, 10.4), (25, 10.4)], layer=pcbnew.B_Cu)
    return b


@case(fire=("G14",))
def tight_serpentine():
    b = B()
    pts = [(5, 10)]
    for i in range(6):
        x = 5 + 0.5 * i
        pts += [(x, 14), (x + 0.5, 14)] if i % 2 == 0 else [(x, 10), (x + 0.5, 10)]
    b.track("SPI_SCK", pts)
    return b


@case(quiet=("G14",))
def open_serpentine():
    b = B()
    pts = [(5, 10)]
    for i in range(6):
        x = 5 + 1.2 * i
        pts += [(x, 14), (x + 1.2, 14)] if i % 2 == 0 else [(x, 10), (x + 1.2, 10)]
    b.track("SPI_SCK", pts)
    return b


@case(fire=("P08",), current=["5V=3"])
def three_amps_through_one_via():
    b = B()
    b.track("5V", [(5, 10), (20, 10)], w=3)
    b.via("5V", 20, 10)
    b.track("5V", [(20, 10), (35, 10)], w=3, layer=pcbnew.B_Cu)
    return b


@case(quiet=("P08",), current=["5V=3"])
def three_amps_through_a_via_group():
    b = B()
    b.track("5V", [(5, 10), (20, 10)], w=3)
    for dx in (-0.8, 0, 0.8):
        for dy in (-0.8, 0, 0.8):
            b.via("5V", 20 + dx, 10 + dy)
    b.track("5V", [(20, 10), (35, 10)], w=3, layer=pcbnew.B_Cu)
    return b


@case(fire=("V01",), voltage=["HV=800", "LV=0"])
def voltage_above_the_table():
    b = B()
    b.track("HV", [(5, 10), (25, 10)])
    b.track("LV", [(5, 14), (25, 14)])
    return b


@case(fire=("E03",))
def tvs_on_the_other_side_of_the_board():
    b = B()
    b.part("J1", 5, 20, [(1, "DATA", 0, 0, 0.6, 1.5), (2, "GND", 1.5, 0, 0.6, 1.5)])
    b.part("D1", 9, 20, [(1, "DATA", 0, 0, 0.6, 0.6), (2, "GND", 1.2, 0, 0.6, 0.6)],
           value="PESD5V0", side="B")
    return b


@case(fire=("P10",))
def feedback_beside_the_switch_node():
    b = B()
    b.track("Net-(U5-FB)", [(5, 10), (15, 10)])
    b.track("Net-(U5-SW)", [(5, 10.8), (15, 10.8)], w=0.8)
    return b


@case(quiet=("P10",))
def feedback_away_from_the_switch_node():
    b = B()
    b.track("Net-(U5-FB)", [(5, 10), (15, 10)])
    b.track("Net-(U5-SW)", [(5, 15), (15, 15)], w=0.8)
    return b


def check_same_bus(tmp, make_judge):
    """A clock beside its own data lines is low; beside another bus it is medium."""
    b = B()
    b.track("SPI_SCK", [(5, 10), (30, 10)])
    b.track("SPI_MOSI", [(5, 10.4), (30, 10.4)])
    b.track("AF_OUT", [(5, 9.6), (30, 9.6)])
    path = os.path.join(tmp, "same_bus.kicad_pcb")
    b.save(path)
    sev = {f["severity"]: f["evidence"] for f in make_judge(path, {}).findings if f["rule"] == "G05"}
    if "SPI_MOSI" not in sev.get("low", "") or "AF_OUT" not in sev.get("medium", ""):
        return ["same_bus: want MOSI low and AF_OUT medium, got %s" % sev]
    return []


def check_audio_summary(tmp, make_judge):
    """Thin speaker tracks are one finding; AF_ nets are audio; I2S without a known speaker net is not "no audio"."""
    bad = []
    b = B()
    for i, net in enumerate(("SPK_P", "SPK_N", "SPK_P2")):
        b.track(net, [(5, 5 + 5 * i), (30, 5 + 5 * i)], w=0.2)
    b.track("AF_IN", [(5, 30), (30, 30)])
    path = os.path.join(tmp, "audio.kicad_pcb")
    b.save(path)
    j = make_judge(path, {})
    thin = [f for f in j.findings if f["rule"] == "A02"]
    if len(thin) != 1 or any(n not in thin[0]["evidence"] for n in ("SPK_P", "SPK_N", "SPK_P2")):
        bad.append("audio: want one A02 naming the three nets, got %s" % [f["evidence"] for f in thin])
    if j.metrics["audio_nets"]["input"] != ["AF_IN"]:
        bad.append("audio: AF_IN is an audio input, got %s" % j.metrics["audio_nets"])
    b = B()
    b.track("I2S_BCLK", [(5, 10), (30, 10)])
    path = os.path.join(tmp, "i2s.kicad_pcb")
    b.save(path)
    row = [c for c in make_judge(path, {}).report()["coverage"] if c["area"].startswith("Audio")][0]
    if row["judged"] or "I2S_BCLK" not in row["detail"]:
        bad.append("audio: a board with I2S nets must be told so, got %s" % row)
    return bad


def check_coverage(tmp, make_judge):
    """A domain with nothing to look at must be reported as not judged."""
    failures = []
    b = B()
    b.track("DATA", [(5, 10), (35, 10)])
    b.part("J1", 5, 10, [(1, "DATA", 0, 0, 1, 1), (2, "GND", 2, 0, 1, 1)], value="SMA")
    path = os.path.join(tmp, "coverage.kicad_pcb")
    b.save(path)
    j = make_judge(path, {})
    rows = {c["area"].split(" (")[0]: c for c in j.report()["coverage"]}
    for area in ("RF paths", "Power rails", "Ampacity", "Impedance", "DRC"):
        if area not in rows or rows[area]["judged"]:
            failures.append("coverage: %s should be reported as not judged" % area)
    if "DATA" not in rows.get("RF paths", {}).get("detail", ""):
        failures.append("coverage: the net on the SMA connector should be named")
    if "## Not judged" not in j.to_markdown(j.report()):
        failures.append("coverage: markdown report has no Not judged section")
    return failures


def _epcb2_v4():
    """A small EasyEDA Pro v4 file: rotated pads, a slot, a polygon pad, an
    unplated board hole, a keep-out region, a copper fill and the stackup."""
    rows = []

    def add(kind, rid, body):
        rows.append(json.dumps({"type": kind, "ticket": len(rows), "id": rid}) + "||" + json.dumps(body) + "|")

    def pad(num, x, w, h, angle=0, hole=None, rel=0, plated=True, layer=1, **shape):
        body = {"layerId": layer, "num": num, "centerX": x, "centerY": 0, "padAngle": angle, "hole": hole,
                "defaultPad": dict({"padType": "RECT", "width": w, "height": h}, **shape),
                "relativeAngle": rel, "plated": plated, "netName": ""}
        return body

    add("DOCHEAD", None, {"docType": "FOOTPRINT", "uuid": "fp1"})
    add("PAD", "e1", pad("1", 0, 100, 30, angle=90))
    add("PAD", "e2", pad("2", 50, 100, 30, angle=90))
    add("PAD", "e3", pad("3", 200, 40, 80, layer=12, rel=90, padType="OVAL",
                         hole={"holeType": "SLOT", "width": 60, "height": 20}))
    poly = pad("4", 300, 0, 0, padType="POLYGON", path=[290, -40, "L", 310, -40, 310, 40, 290, 40, 290, -40])
    del poly["defaultPad"]["width"], poly["defaultPad"]["height"]
    add("PAD", "e4", poly)
    add("PAD", "e5", pad("5", 400, 40, 100, layer=2))
    add("DOCHEAD", None, {"docType": "PCB", "uuid": "pcb1"})
    for lid, kind in ((1, "TOP"), (2, "BOTTOM"), (15, "SIGNAL"), (16, "SIGNAL")):
        add("LAYER", json.dumps(["LAYER", lid]), {"layerId": lid, "layerType": kind, "use": True})
    for z, (lid, mil, er) in enumerate(((5, 0.4, 3.3), (1, 1.4, None), (361, 8.3, 4.4), (15, 0.6, None),
                                        (362, 42.0, 4.6), (16, 0.6, None), (363, 8.3, 4.4), (2, 1.4, None),
                                        (6, 0.4, 3.3))):
        add("LAYER_PHYS", json.dumps(["LAYER_PHYS", lid]),
            {"material": "FR4" if lid > 300 else None, "thickness": mil, "permittivity": er, "zIndex": z})
    add("POLY", "o1", {"layerId": 11, "path": ["R", 0, 0, 2000, 2000, 0, 0]})
    add("COMPONENT", "c1", {"layerId": 1, "x": 500, "y": -500, "angle": 0, "attrs": {"Designator": "J1"}})
    add("ATTR", "c1a", {"parentId": "c1", "key": "Footprint", "value": "fp1"})
    add("ATTR", "c1b", {"parentId": "c1", "key": "Designator", "value": "J1"})
    for num, net in (("1", "A"), ("2", "B"), ("3", "GND"), ("4", "C"), ("5", "GND")):
        add("PAD_NET", json.dumps(["PAD_NET", "c1", num, "e" + num]), {"padNet": net})
    add("PAD", "h1", dict(pad("H1", 0, 126, 126, layer=12, plated=False,
                              hole={"holeType": "ROUND", "width": 126, "height": 126}), centerX=1500, centerY=-1500))
    add("REGION", "r1", {"layerId": 12, "path": [["R", 1000, -200, 400, 300, 0, 0]], "name": "ANT",
                         "regionType": "PROHIBIT", "prohibitType": ["TRACK", "COPPER"]})
    add("FILL", "f1", {"netName": "GND", "layerId": 15, "path": [["R", 100, -100, 1800, 1800, 0, 0]]})
    add("LINE", "l1", {"netName": "RF_OUT", "layerId": 1, "startX": 1100, "startY": -300,
                       "endX": 1300, "endY": -300, "width": 14})
    return "\n".join(rows) + "\n"


def check_easyeda_pro(tmp, make_judge):
    path = os.path.join(tmp, "v4.epcb2")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_epcb2_v4())
    j = make_judge(path, {})
    bad = []

    def want(name, got, expected):
        if isinstance(expected, float):
            ok = got is not None and abs(got - expected) < 0.01
        else:
            ok = got == expected
        if not ok:
            bad.append("easyeda v4: %s is %r, want %r" % (name, got, expected))

    pads = {p["num"]: p for p in j.pads}
    mil = 0.0254
    want("pad width along its own axis", pads["1"]["w"], 100 * mil)
    want("pad height along its own axis", pads["1"]["h"], 30 * mil)
    want("pad angle", pads["1"]["angle"], 90.0)
    want("rotated pad is 30 mil wide on the board", pads["1"]["bbox"][2] - pads["1"]["bbox"][0], 30 * mil)
    want("slot x", pads["3"]["drill"], 20 * mil)
    want("slot y", pads["3"].get("drill_h"), 60 * mil)
    want("polygon pad width", pads["4"]["w"], 20 * mil)
    want("polygon pad height", pads["4"]["h"], 80 * mil)
    want("bottom pad of a top-side edge connector", pads["5"]["layers"], [j.copper_layers[-1]])
    want("board-level hole", (pads.get("H1") or {}).get("npth"), True)
    want("rule areas", len(j.rule_areas), 1)
    want("rule area blocks tracks", bool(j.rule_areas and j.rule_areas[0]["forbid"]["tracks"]), True)
    want("copper fill on In1", bool(j.gnd_zones.get(j.copper_layers[1])), True)
    want("unparsed fills", j.unparsed.get("FILL", 0), 0)
    want("stack copper", [c["layer"] for c in (j.stack or {}).get("copper", [])],
         ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"])
    geo = j.microstrip_geometry(j.copper_layers[0])
    want("dielectric under the top layer", geo and geo[0], 8.3 * mil)
    rules = {f["rule"] for f in j.findings}
    want("S13 on a slot with a wide ring", "S13" in rules, False)
    return bad


def check_coplanar(tmp, make_judge):
    """1.02 mm on a 1.5 mm core is ~85 ohm alone, ~50 ohm with GND 0.15 mm away."""
    def board(name, gap, thin=0):
        rows = [("DOCHEAD", None, {"docType": "PCB", "uuid": "p"}),
                ("POLY", "o", {"layerId": 11, "path": ["R", 0, 0, 2000, 2000, 0, 0]})]
        for z, (lid, mil, er) in enumerate(((1, 1.4, None), (361, 59.4, 4.5), (2, 1.4, None))):
            rows.append(("LAYER_PHYS", json.dumps(["LAYER_PHYS", lid]),
                         {"thickness": mil, "permittivity": er, "zIndex": z}))
        rows.append(("FILL", "b", {"netName": "GND", "layerId": 2, "path": [["R", 50, -50, 1900, 1900, 0, 0]]}))
        rows.append(("LINE", "l", {"netName": "RF_OUT", "layerId": 1, "startX": 300, "startY": -1000,
                                   "endX": 1500, "endY": -1000, "width": 40.16}))
        if thin:  # a narrower piece into a pad
            rows.append(("LINE", "t", {"netName": "RF_OUT", "layerId": 1, "startX": 1500, "startY": -1000,
                                       "endX": 1500 + thin, "endY": -1000, "width": 12}))
        if gap:
            edge = 20.08 + gap / 0.0254
            for i, top in enumerate((-1000 + edge + 300, -1000 - edge)):
                rows.append(("FILL", "g%d" % i, {"netName": "GND", "layerId": 1,
                                                 "path": [["R", 200, top, 1400, 300, 0, 0]]}))
        path = os.path.join(tmp, name + ".epcb2")
        with open(path, "w", encoding="utf-8") as fh:
            for n, (kind, rid, body) in enumerate(rows):
                fh.write(json.dumps({"type": kind, "ticket": n, "id": rid}) + "||" + json.dumps(body) + "|\n")
        j = make_judge(path, {})
        row = next((r for r in j.metrics.get("rf_nets") or [] if r["net"] == "RF_OUT"), {})
        return row, {f["rule"]: f["evidence"] for f in j.findings}

    bad = []
    row, rules = board("stub", 0.15, 60)
    if "R08" in rules or abs(row.get("z0_ohm", 0) - 49.7) > 1.5:
        bad.append("coplanar: 1.5 mm of thin track into a pad must not stand for the whole run, got %s" % row)
    row, rules = board("thin", 0.15, 300)
    if "0.30 mm wide over 7.6 mm" not in rules.get("R08", ""):
        bad.append("coplanar: 7.6 mm of thin track must fire R08 with its own width and length, got %s" % rules.get("R08"))
    row, rules = board("cpw", 0.15)
    if "R08" in rules or row.get("z0_type") != "coplanar" or abs(row.get("z0_ohm", 0) - 49.7) > 1.5:
        bad.append("coplanar: want ~50 ohm coplanar and no R08, got %s" % row)
    row, rules = board("microstrip", 0)
    if "R08" not in rules or row.get("z0_type") != "microstrip":
        bad.append("coplanar: the same trace without side copper must fire R08, got %s" % row)
    return bad


def check_currents(tmp, make_judge):
    """--current takes literal KiCad net names, and naming a net makes it a rail."""
    b = B()
    b.track("+BATT", [(5, 10), (35, 10)])
    b.track("Net-(JP1-A)", [(5, 15), (35, 15)])
    b.track("VBUS_A", [(5, 20), (35, 20)])
    path = os.path.join(tmp, "currents.kicad_pcb")
    b.save(path)
    want = {"+BATT": 2.0, "Net-(JP1-A)": 1.5, "VBUS_A": 3.0}
    j = make_judge(path, {"current": ["+BATT=2", "Net-(JP1-A)=1.5", "^VBUS.*=3"]})
    got = {r["net"]: r.get("expected_a") for r in j.metrics.get("power_nets") or []}
    return [] if got == want else ["currents: want %s, got %s" % (want, got)]


def check_drc_import(tmp, make_judge):
    """The worst violation is the one quoted, and parity issues are findings."""
    def edge(actual, pad, x):
        return {"type": "copper_edge_clearance", "severity": "error",
                "description": "Board edge clearance violation (edge clearance 0.5000 mm; actual %.4f mm)" % actual,
                "items": [{"description": "Segment on Edge.Cuts", "pos": {"x": 0, "y": 0}},
                          {"description": "Pad 1 [%s] of J6 on F.Cu" % pad, "pos": {"x": x, "y": 5}}]}

    data = {"violations": [edge(0.43, "A", 1), edge(0.0, "B", 2), edge(0.3, "C", 3)], "unconnected_items": [],
            "schematic_parity": [
                {"type": "footprint_symbol_mismatch", "description": "Value (R4) doesn't match symbol value (10M)",
                 "items": [{"description": "Footprint R4", "pos": {"x": 7, "y": 8}}]},
                {"type": "net_conflict", "description": "Pad net (X) doesn't match net given by schematic (Y)",
                 "items": [{"description": "Pad 1 [X] of U1", "pos": {"x": 9, "y": 9}}]}]}
    path = os.path.join(tmp, "drc.kicad_pcb")
    b = B()
    b.part("R4", 20, 20, [(1, "A", 0, 0, 0.9, 0.95), (2, "GND", 1.6, 0, 0.9, 0.95)])
    b.b.FindFootprintByReference("R4").SetValue("10M")
    b.save(path)
    j = make_judge(path, {"parity": True})
    drc = j.import_drc(data, {"R4": "1M"})
    found = {f["rule"]: f for f in j.findings}
    bad = []
    edge_f = found.get("D-copper_edge_clearance") or {}
    if "0.000" not in edge_f.get("evidence", "") or edge_f.get("at") != [2, 5]:
        bad.append("drc: the worst edge violation is not quoted: %s %s" % (edge_f.get("evidence"), edge_f.get("at")))
    # KiCad words this as "symbol value (10M)" although 10M is the board's value.
    text = (found.get("D-footprint_symbol_mismatch") or {}).get("evidence", "")
    if "R4: board 10M, schematic 1M" not in text or "symbol value" in text:
        bad.append("drc: R4 must name which side has which value, got: %s" % text)
    if (found.get("D-net_conflict") or {}).get("severity") != "high":
        bad.append("drc: a net conflict with the schematic must be high")
    if drc.get("parity") != 2:
        bad.append("drc: parity count is %r, want 2" % drc.get("parity"))
    rows = {c["area"]: c for c in make_judge(path, {}).report({"violations": 0, "unconnected": 0})["coverage"]}
    if rows.get("Schematic parity", {}).get("judged", True):
        bad.append("coverage: schematic parity must be listed as not judged when it was not run")
    return bad


def check_drc_leaves_the_project_alone(tmp, make_judge):
    """kicad-cli rewrites .kicad_prl beside the board it checks; ours must not change."""
    folder = os.path.join(tmp, "readonly")
    os.makedirs(os.path.join(folder, "lib.pretty"))
    path = os.path.join(folder, "ro.kicad_pcb")
    b = B()
    b.track("DATA", [(0.05, 5), (30, 5)])
    b.save(path)
    with open(os.path.join(folder, "ro.kicad_prl"), "w") as fh:
        fh.write('{"board": {}, "meta": {"filename": "ro.kicad_prl", "version": 3}}')

    def state():
        out = {}
        for root, _, names in os.walk(folder):
            for n in names:
                full = os.path.join(root, n)
                with open(full, "rb") as fh:
                    out[full] = (fh.read(), os.stat(full).st_mtime_ns)
        return out

    before = state()
    j = make_judge(path, {"no_drc": False, "drc": True})
    drc = j.run_drc()
    if drc is None:
        return []  # no kicad-cli on this machine
    bad = []
    if "copper_edge_clearance" not in drc["by_type"]:
        bad.append("read-only DRC: the edge violation was not found: %s" % drc["by_type"])
    after = state()
    changed = sorted(os.path.basename(k) for k in set(before) | set(after) if before.get(k) != after.get(k))
    if changed:
        bad.append("read-only DRC: files changed in the project folder: %s" % changed)
    # Parity that could not run is "not judged", never "0 differences".
    for what in ("missing", "unreadable"):
        if what == "unreadable":
            with open(os.path.join(folder, "ro.kicad_sch"), "w") as fh:
                fh.write("not a schematic")
        j = make_judge(path, {"no_drc": False, "drc": True, "parity": True})
        drc = j.run_drc() or {}
        if "copper_edge_clearance" not in drc.get("by_type", {}):
            bad.append("parity with a %s schematic: the DRC itself was lost" % what)
        rows = {c["area"]: c for c in j.report(drc)["coverage"]}
        if rows["Schematic parity"]["judged"]:
            bad.append("parity with a %s schematic is reported as judged: %s" % (what, rows["Schematic parity"]["detail"]))
    return bad


def check_stale_fill(tmp, make_judge):
    """Copper added after the last fill must be noticed; a fresh fill must not."""
    bad = []
    for name, stale in (("fresh", False), ("stale", True)):
        b = B()
        b.zone("GND", pcbnew.B_Cu, (1, 1, 59, 39))
        path = os.path.join(tmp, name + "_fill.kicad_pcb")
        b.save(path)
        if stale:
            b.fill = False
            b.track("DATA", [(5, 10), (55, 10)], w=0.5, layer=pcbnew.B_Cu)
            b.track("DATA", [(5, 20), (55, 20)], w=0.5, layer=pcbnew.B_Cu)
            b.save(path)
        with open(path, "rb") as fh:
            before = fh.read()
        j = make_judge(path, {})
        j.check_stale_fill()
        got = any(f["rule"] == "S11" for f in j.findings)
        if got != stale:
            bad.append("stale fill: S11 is %s on the %s board" % (got, name))
        with open(path, "rb") as fh:
            if fh.read() != before:
                bad.append("stale fill: the check changed the board file")
    return bad


def check_formulas(tmp, make_judge):
    """The closed forms against values printed by others, never against this script's own output."""
    import pcb_judge as pj
    bad = []

    def near(what, got, want, tol):
        if got is None or abs(got - want) > tol:
            bad.append("formula: %s gives %s, want %s +/- %s" % (what, got, want, tol))

    def none(what, got):
        if got is not None:
            bad.append("formula: %s must be refused, got %s" % (what, got))

    # Steer, Microwave and RF Design II, table 3.5.2 and the worked example of section 3.5 (zero thickness)
    near("microstrip Er 4, w/h 2.056", pj._microstrip(2.056, 1, 0, 4.0), 50.0, 0.2)
    near("microstrip Er 10, w/h 0.954", pj._microstrip(0.954, 1, 0, 10.0), 50.0, 0.2)
    near("microstrip 600/635 um, Er 4.1", pj._microstrip(0.6, 0.635, 0, 4.1), 75.3, 0.2)
    # scikit-rf test_mline.py, quoting the MIT mcalc calculator (35 um copper)
    near("microstrip 3.00/1.55 mm, Er 4.413", pj._microstrip(3.0, 1.55, 0.035, 4.413), 49.142, 0.2)
    # TI SNLA035 (AN-905) example: 25/20/1.4 mil, Er 4.3; the note claims about 3 %
    near("microstrip 25/20/1.4 mil", pj._microstrip(25, 20, 1.4, 4.3), 63.0, 1.9)
    none("microstrip narrower than h/100", pj._microstrip(0.005, 1.0, 0, 4.4))
    # Rautio, IEEE Trans. MTT 42(11) 1994, table I: exact zero-thickness striplines, Er 1, b 1
    for w, z in ((3.3260319, 25.0), (1.4423896, 50.0), (0.50396767, 100.0)):
        near("stripline w/b %.3f" % w, pj._stripline(w, 0.5, 0.5, 0, 1.0, 1.0), z, 0.5)
    # off-centre layers: 2-D field solver, quasi-static (own calculation, checked against the exact cases above)
    for w, h1, h2, t, er, z in ((0.12, 0.20, 0.20, 0.018, 4.2, 57.4), (0.12, 0.10, 0.50, 0.018, 4.2, 50.5),
                                (0.20, 0.21, 1.065, 0.0152, 4.4, 57.2)):
        near("stripline %.2f/%.2f mm from its planes" % (h1, h2), pj._stripline(w, h1, h2, t, er, er), z, 0.08 * z)
    # differential factors printed in TI SNLA035, appendix A; refused where they are more than about 5 % off
    near("microstrip pair factor at s/h 1", pj._zdiff_microstrip(50.0, 1.0, 1.0), 81.62, 0.05)
    near("stripline pair factor at s/b 0.5", pj._zdiff_stripline(50.0, 0.5, 0.5, 0.5), 91.23, 0.05)
    none("microstrip pair at s/h 0.25", pj._zdiff_microstrip(50.0, 0.25, 1.0))
    none("stripline pair at s/b 0.2", pj._zdiff_stripline(50.0, 0.2, 0.5, 0.5))
    # ECSS-Q-ST-70-12C D.2 worked example: 25 um x 925 um at 5 C carries 1 A
    near("ampacity of 0.925 x 0.025 mm at 5 C", pj.ampacity_a(0.925, 25.0, 5.0), 1.0, 0.01)
    # ECSS 13.6.3 and IPC-2152 A.3.4: a via is a track with the barrel's cross section
    near("via 0.3 mm, 20 um, 10 C", pj.via_current_a(0.3, 20.0, 10.0), 1.31, 0.02)
    near("via 0.3 mm, 20 um, 5 C", pj.via_current_a(0.3, 20.0, 5.0), 0.93, 0.02)
    # IPC-2221B table 6-1 and its per-volt rule above 500 V
    near("clearance inside at 600 V", pj.required_clearance(600, True), 0.50, 1e-6)
    near("clearance outside at 600 V", pj.required_clearance(600, False), 3.00, 1e-6)
    near("clearance outside at 48 V", pj.required_clearance(48, False), 0.60, 1e-6)
    return bad


def check_thermal_area(tmp, make_judge):
    """TI AN-2020 eq. 10 is the board area with copper on both faces, so one copper face counts half."""
    def verdict(name, both, half, power):
        b = B(w=2 * half + 10, h=2 * half + 10)
        c = half + 5
        b.part("U1", c, c, [(1, "VOUT", 0, 0, 3, 3)])
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu)[:2 if both else 1]:
            b.zone("VOUT", layer, (c - half, c - half, c + half, c + half), relief="solid")
        path = os.path.join(tmp, name + ".kicad_pcb")
        b.save(path)
        return make_judge(path, {"thermal": ["U1=%s:0:40" % power]}).metrics["thermal"][0]

    # 1 W and 40 C ask for 12.5 cm2; 5 W ask for 62.5 cm2
    bad = []
    for name, both, half, power, want in (("thermal_two_faces", True, 19, 1, "ok"),
                                          ("thermal_one_face", False, 19, 1, "short"),
                                          ("thermal_large", True, 42, 5, "ok")):
        row = verdict(name, both, half, power)
        if row["verdict"] != want:
            bad.append("%s: want %s, got %s" % (name, want, row))
    return bad


def check_thermal_path(tmp, make_judge):
    """Equal pads: no heat pad to find, so the net with most copper is taken, and it is said so."""
    def judge(name, ground):
        b = B(w=60, h=60)
        b.part("U1", 30, 30, [(1, "VIN", -1, -0.95, 1.1, 0.6), (2, "GND", -1, 0, 1.1, 0.6), (3, "EN", -1, 0.95, 1.1, 0.6),
                              (4, "FB", 1, 0.95, 1.1, 0.6), (5, "VOUT", 1, -0.95, 1.1, 0.6)])
        if ground:
            for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                b.zone("GND", layer, (5, 5, 55, 55), relief="solid")
        path = os.path.join(tmp, name + ".kicad_pcb")
        b.save(path)
        j = make_judge(path, {"thermal": ["U1=0.22:0:40"]})
        return j.metrics["thermal"][0], [f for f in j.findings if f["rule"] == "P05"]

    bad = []
    row, found = judge("sot_ground", True)
    if row["verdict"] != "ok" or row.get("net") != "GND" or found:
        bad.append("thermal_path: a ground pour on both faces must count for a SOT-23-5, got %s" % row)
    row, found = judge("sot_bare", False)
    text = found[0]["evidence"] if found else ""
    if not found or found[0]["severity"] != "medium" or "over 200 C" not in text or "no pad is larger" not in text:
        bad.append("thermal_path: without copper want a medium finding that names its assumption, got %s" % found)
    return bad


def check_wording(tmp, make_judge):
    """A title may not claim more than was measured."""
    bad = []
    for name, x, want in (("margin", 3.2, "closer than 0.5 mm to a screw head"), ("under", 2.4, "under a screw head")):
        path = os.path.join(tmp, "screw_%s.kicad_pcb" % name)
        _track_beside_a_screw(x).save(path)
        titles = [f["title"] for f in make_judge(path, {}).findings if f["rule"] == "M08"]
        if len(titles) != 1 or want not in titles[0]:
            bad.append("wording: M08 %s: want '%s', got %s" % (name, want, titles))
    b = B()
    b.part("J1", 0.2, 20, [(1, "DATA", 0, 0, 0.9, 0.95), (2, "GND", 0.5, 3, 0.9, 0.95)])
    path = os.path.join(tmp, "over_edge.kicad_pcb")
    b.save(path)
    text = " ".join(f["evidence"] for f in make_judge(path, {}).findings if f["rule"] == "S09")
    if "J1-1 crosses the edge" not in text or "J1-2 crosses" in text:
        bad.append("wording: S09 must say which pad crosses the edge, got %s" % text)
    return bad


def check_open_nets(tmp, make_judge):
    """Pads of one net joined by tracks, vias and pours; the same answer from each file format."""
    import easyeda_cases as ec
    import easyeda_export as ex

    def board(broken):
        b = B()
        b.part("R1", 10, 10, [(1, "SIG", 0, 0, 1, 1), (2, "GND", 0, 4, 1, 1)])
        b.part("R2", 40, 10, [(1, "SIG", 0, 0, 1, 1), (2, "GND", 0, 4, 1, 1)])
        b.part("R3", 40, 30, [(1, "ONE_PAD", 0, 0, 1, 1), (2, "", 0, 4, 1, 1)])
        b.track("SIG", [(10, 10), (20, 10)])
        b.via("SIG", 20, 10)
        b.track("SIG", [(20, 10), (30 if not broken else 28, 10)], layer=pcbnew.B_Cu)
        b.via("SIG", 30, 10)
        b.track("SIG", [(30, 10), (40, 10)])
        b.zone("GND", pcbnew.F_Cu, (5, 12, 45 if broken != "pour" else 25, 38))
        return b

    bad = []
    for name, broken, want in (("whole", False, {}), ("gap", True, {"SIG": 1}), ("pour", "pour", {"SIG": 1, "GND": 1})):
        b = board(broken)
        path = os.path.join(tmp, "open_%s.kicad_pcb" % name)
        b.save(path)
        facts = ex.facts(b.b)
        paths = [path]
        for fmt in ec.FORMATS:
            paths.append(os.path.join(tmp, "open_%s.%s" % (name, fmt)))
            ec.write(fmt, paths[-1], facts)
        for q in paths:
            j = make_judge(q, {})
            j.check_open_nets()
            got = {r["net"]: r["missing"] for r in j.metrics["open_nets"]["nets"]}
            fired = [f["severity"] for f in j.findings if f["rule"] == "S15"]
            row = [c["detail"] for c in j.report()["coverage"] if c["area"] == "DRC"]
            if got != want or fired != (["high"] if want else []) or "%d net" % len(want) not in row[0]:
                bad.append("open_nets: %s: want %s, got %s %s %s" % (os.path.basename(q), want, got, fired, row))
    return bad


def check_stackup_sublayers(tmp, make_judge):
    """One KiCad dielectric may hold several sheets; the height is their sum."""
    from pcb_judge import parse_stackup
    path = os.path.join(tmp, "sublayers.kicad_pcb")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('''(kicad_pcb (setup (stackup
 (layer "F.Cu" (type "copper") (thickness 0.035))
 (layer "dielectric 1" (type "prepreg") (thickness 0.1) (material "A") (epsilon_r 4) (loss_tangent 0.02)
  addsublayer (thickness 0.1) (material "B") (epsilon_r 3) (loss_tangent 0.02))
 (layer "B.Cu" (type "copper") (thickness 0.035)))))''')
    d = parse_stackup(path)["ordered"][1]
    ok = abs(d["thickness_mm"] - 0.2) < 1e-9 and d["er"] and abs(d["er"] - 24.0 / 7.0) < 1e-3
    return [] if ok else ["stackup sublayers: want 0.2 mm and Er 3.43 (series), got %s" % d]


def check_footprint_keepout(tmp, make_judge):
    """A module brings its own antenna keep-out; it binds tracks, not the module itself."""
    b = B()
    fp = b.part("U1", 20, 20, [(1, "GND", 0, 0, 0.9, 0.9), (2, "DATA", 2, 0, 0.9, 0.9)])
    z = pcbnew.ZONE(fp)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowFootprints(True)
    z.SetLayerSet(pcbnew.LSET.AllCuMask())
    z.Outline().NewOutline()
    for x, y in ((15, 15), (30, 15), (30, 25), (15, 25)):
        z.Outline().Append(b.v(x, y))
    fp.Add(z)
    b.track("DATA", [(5, 17), (35, 17)])
    path = os.path.join(tmp, "module_keepout.kicad_pcb")
    b.save(path)
    rules = {f["rule"] for f in make_judge(path, {}).findings}
    bad = [] if "R06" in rules else ["footprint keep-out: a track through it must fire R06, got %s" % sorted(rules)]
    return bad + (["footprint keep-out: the module must not fire PL04 on itself"] if "PL04" in rules else [])


def check_diode_package_is_no_connector(tmp, make_judge):
    """SMA is a coaxial connector and also a diode package (DO-214AC)."""
    b = B()
    fp = b.part("D1", 20, 20, [(1, "VSYS", 0, 0, 0.9, 0.9), (2, "VBUS", 4, 0, 0.9, 0.9)], value="SS34")
    fp.SetFPID(pcbnew.LIB_ID("Diode_SMD", "D_SMA"))
    path = os.path.join(tmp, "sma_diode.kicad_pcb")
    b.save(path)
    row = next(r for r in make_judge(path, {}).report()["coverage"] if r["area"].startswith("RF paths"))
    return ["SMA diode: taken for an antenna connector: %s" % row["detail"]] if "VBUS" in row["detail"] else []


def check_spacing_follows_the_dielectric(tmp, make_judge):
    """Crosstalk spacing is three times the height above the plane, not the trace width."""
    bad = []
    for height, want in ((0.1, False), (0.3, True)):
        b = _clock_beside_data(0.6)
        path = os.path.join(tmp, "spacing_%d.kicad_pcb" % (height * 1000))
        b.stackup = ((0.035, None), (height, 4.4), (0.035, None))
        b.save(path)
        if ("G05" in rules_and_levels(make_judge(path, {}))) != want:
            bad.append("spacing: 0.6 mm gap over a %.1f mm dielectric: G05 must be %s" % (height, want))
    return bad


def check_courtyard_shapes(tmp, make_judge):
    """Two L-shaped courtyards that nest do not touch, although their boxes overlap."""
    bad = []
    for name, dx, want in (("nested", 0.0, False), ("touching", -3.0, True)):
        b = B()
        for ref, pts in (("U1", ((10, 10), (20, 10), (20, 12), (12, 12), (12, 20), (10, 20))),
                         ("U2", ((13 + dx, 13), (22, 13), (22, 22), (13 + dx, 22)))):
            fp = b.part(ref, pts[0][0] + 1, pts[0][1] + 1, [(1, "N", 0, 0, 0.5, 0.5)])
            s = pcbnew.PCB_SHAPE(fp)
            s.SetShape(pcbnew.SHAPE_T_POLY)
            s.SetPolyPoints([b.v(x, y) for x, y in pts])
            s.SetLayer(pcbnew.F_CrtYd)
            s.SetWidth(pcbnew.FromMM(0.05))
            fp.Add(s)
        path = os.path.join(tmp, "courtyard_%s.kicad_pcb" % name)
        b.save(path)
        if ("M02" in rules_and_levels(make_judge(path, {}))) != want:
            bad.append("courtyard: M02 is wrong for the %s pair" % name)
    return bad


def check_heat_source_distance(tmp, make_judge):
    """TI SNOAA01 table 1: 7.62 mm at 40 C, 15.24 mm at 60 C, 38.1 mm at 100 C."""
    import pcb_judge as pj
    b = B()
    b.part("U1", 10, 20, [(1, "A", 0, 0, 1, 1)])
    b.part("U2", 30, 20, [(1, "B", 0, 0, 1, 1)])
    path = os.path.join(tmp, "heat.kicad_pcb")
    b.save(path)
    bad = []
    for hot, want in ((["U1"], False), ({"U1": 40}, False), ({"U1": 60}, False), ({"U1": 100}, True)):
        rules = os.path.join(tmp, "heat.json")
        with open(rules, "w", encoding="utf-8") as fh:
            json.dump({"placement": {"hot_refs": hot, "sensitive_refs": ["U2"]}}, fh)
        if ("PL03" in rules_and_levels(make_judge(path, {"rules": rules}))) != want:
            bad.append("heat: 20 mm from %s: PL03 must be %s" % (hot, want))
    return bad


def check_evidence(tmp, make_judge):
    """Every rule names its basis, every basis names its source, and a screening value never outranks medium."""
    here = os.path.dirname(os.path.abspath(__file__))
    scripts = os.path.join(os.path.dirname(here), "scripts")
    with open(os.path.join(scripts, "evidence.json"), encoding="utf-8") as fh:
        ev = json.load(fh)
    with open(os.path.join(scripts, "pcb_judge.py"), encoding="utf-8") as fh:
        code = fh.read()
    emitted = set(re.findall(r'self\.add\(\s*"([A-Z]+\d\d)"', code)) | {"D-*"}
    bad = ["evidence: %s has no entry" % r for r in sorted(emitted - set(ev["rules"]))]
    bad += ["evidence: %s is not a rule" % r for r in sorted(set(ev["rules"]) - emitted)]
    used = set()
    for rule, e in ev["rules"].items():
        if e.get("basis") not in ("file", "sourced", "principle", "screening") or not e.get("note"):
            bad.append("evidence: %s needs a basis and a note" % rule)
        if e.get("basis") != "file" and not e.get("cite"):
            bad.append("evidence: %s cites nothing" % rule)
        for key, where in e.get("cite") or []:
            used.add(key)
            if key not in ev["sources"]:
                bad.append("evidence: %s cites the unknown source %s" % (rule, key))
    for key, src in ev["sources"].items():
        if key not in used:
            bad.append("evidence: source %s is never cited" % key)
        if src.get("kind") not in ("standard", "journal", "conference", "textbook", "vendor", "industry", "fab"):
            bad.append("evidence: source %s has no kind" % key)
        if src.get("read") not in ("text", "summary", "abstract", "secondary") or not src.get("title"):
            bad.append("evidence: source %s must say how it was read" % key)
        if not (src.get("doi") or src.get("url") or src.get("file")):
            bad.append("evidence: source %s has no DOI, URL or file" % key)
    path = os.path.join(tmp, "evidence.kicad_pcb")
    b = _tvs(10, 3)
    b.track("RF_OUT", [(5, 30), (35, 30)], w=0.3)
    b.track("DATA", [(5, 0.2), (15, 0.2)], w=0.08)
    b.save(path)
    j = make_judge(path, {})
    for f in j.findings:
        if not f.get("basis") or not f["basis"].get("text"):
            bad.append("evidence: the %s finding carries no basis" % f["rule"])
        elif f["basis"]["kind"] in ("principle", "screening") and f["severity"] in ("critical", "high") and f["rule"] != "R03":
            bad.append("evidence: %s is %s on a value without a source" % (f["rule"], f["severity"]))
    text = j.to_markdown(j.report())
    if "## Sources" not in text or "SPRAAR7" not in text + json.dumps(ev):
        bad.append("evidence: the report lists no sources")
    if "75 x 75 mm" not in text:
        bad.append("evidence: a 40 mm board is outside the range of the current formula, and the report does not say so")
    return bad


def check_rules_file(tmp, make_judge):
    """A setting no rule reads is named, and a changed threshold is shown beside the sources."""
    import pcb_judge
    b = B()
    b.track("DATA", [(5, 10), (35, 10)], w=0.08)
    path = os.path.join(tmp, "rules_file.kicad_pcb")
    b.save(path)
    rules = os.path.join(tmp, "own_rules.json")
    with open(rules, "w", encoding="utf-8") as fh:
        json.dump({"$comment": "x", "thresholds": {"usb_skew_mm": 2, "return_via_radius_mm": 3, "min_drill_mm": 0.2},
                   "rf": {"isolation_mm": 2, "max_freq_mhz": 170}, "placement": {"hot_refs": {"U1": 80}},
                   "radio": {"a": 1}}, fh)
    bad = []
    for own in (None, rules):
        j = make_judge(path, {})
        j.cfg = pcb_judge.load_cfg(own)
        report = j.report()
        rows = [c["detail"] for c in report["coverage"] if c["area"].startswith("Settings")]
        text = j.to_markdown(report)
        if own is None and (rows or "return_via_radius_mm" in text):
            bad.append("rules_file: the defaults must not report settings, got %s" % rows)
        if own and (len(rows) != 1 or any(k not in rows[0] for k in ("thresholds.usb_skew_mm", "rf.isolation_mm", "radio"))
                    or any(k in rows[0] for k in ("return_via", "max_freq", "hot_refs", "comment"))):
            bad.append("rules_file: unused settings must be named, got %s" % rows)
        if own and ("return_via_radius_mm 5.08 -> 3" not in text or "min_drill_mm" in text):
            bad.append("rules_file: the changed threshold is not shown beside the sources")
    return bad


def check_docs(tmp, make_judge):
    """The rule index, SKILL.md links and the two threshold tables stay in step."""
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)

    def read(*parts):
        with open(os.path.join(root, *parts), encoding="utf-8") as fh:
            return fh.read()

    code = read("scripts", "pcb_judge.py")
    emitted = set(re.findall(r'self\.add\(\s*"([A-Z]+\d\d)"', code))
    indexed = set(re.findall(r"^\| ([A-Z]+\d\d) \|", read("references", "rule-index.md"), re.M))
    bad = ["docs: %s is in the script but not in rule-index.md" % r for r in sorted(emitted - indexed)]
    bad += ["docs: %s is in rule-index.md but not in the script" % r
            for r in sorted(indexed - set(re.findall(r'"([A-Z]+\d\d)"', code)))]
    for path in sorted(set(re.findall(r"(?:references|scripts|tests)/[\w.-]+\.\w+", read("SKILL.md")))):
        if not os.path.exists(os.path.join(root, path)):
            bad.append("docs: SKILL.md points at a missing file %s" % path)
    ev = json.loads(read("scripts", "evidence.json"))
    for line in read("references", "rule-index.md").split("\n"):
        m = re.match(r"\| ([A-Z]+\d\d|D-\*) \|", line)
        entry = ev["rules"].get(m.group(1)) if m else None
        if entry:
            basis = line.rstrip(" |").split("|")[-1]
            want = [entry["basis"]] + [key for key, _ in entry.get("cite") or []]
            missing = [w for w in want if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(w), basis)]
            if missing:
                bad.append("docs: rule-index.md, %s: the basis column lacks %s" % (m.group(1), ", ".join(missing)))
    texts = ["SKILL.md"] + ["references/" + n for n in sorted(os.listdir(os.path.join(root, "references"))) if n.endswith(".md")]
    for name in texts:
        text = read(*name.split("/"))
        for gone in ("P02", "M10", "PL01"):
            if re.search(r"\b%s\b" % gone, text):
                bad.append("docs: %s still mentions %s, which no longer exists" % (name, gone))
        for a, b in re.findall(r"\b((?:PL|[SPRGCEM])\d\d)-((?:PL|[SPRGCEM])\d\d)\b", text):
            for r in (a, b):
                if r not in emitted:
                    bad.append("docs: %s names the unknown rule %s" % (name, r))
    known = set(json.loads(read("scripts", "rules.default.json"))["placement"])
    for name in ("rules-placement.md", "project-profile.example.md"):
        for key in ("edge_connector_mm", "thermal_sep_mm"):
            if key not in known and key in read("references", name):
                bad.append("docs: %s names the unused setting %s" % (name, key))
    if not os.path.exists(os.path.join(root, "references", "easyeda-format.md")):
        bad.append("docs: references/easyeda-format.md is missing, but easyeda_loader.py points to it")
    from pcb_judge import DEFAULT_THRESHOLDS
    built_in = json.loads(read("scripts", "rules.default.json"))["thresholds"]
    for key in sorted(set(DEFAULT_THRESHOLDS) | set(built_in)):
        if DEFAULT_THRESHOLDS.get(key) != built_in.get(key):
            bad.append("docs: threshold %s is %s in the script, %s in rules.default.json" % (
                key, DEFAULT_THRESHOLDS.get(key), built_in.get(key)))
    return bad


def run(tmp, make_judge):
    """Build every case, judge it, return a list of failure strings."""
    failures = []
    for name, fn, fire, quiet, opts in CASES:
        path = os.path.join(tmp, "case_%s.kicad_pcb" % name)
        fn().save(path)
        found = rules_and_levels(make_judge(path, opts))
        for rule in fire:
            if rule not in found:
                failures.append("%s: expected %s, got %s" % (name, rule, sorted(found)))
        for rule in quiet:
            if rule in found:
                failures.append("%s: %s must not fire" % (name, rule))
    for check in (check_evidence, check_spacing_follows_the_dielectric, check_courtyard_shapes, check_heat_source_distance,
                  check_formulas, check_thermal_area, check_thermal_path, check_wording, check_open_nets, check_stackup_sublayers, check_coverage, check_same_bus, check_audio_summary, check_easyeda_pro, check_coplanar, check_currents,
                  check_drc_import, check_drc_leaves_the_project_alone, check_stale_fill, check_footprint_keepout,
                  check_diode_package_is_no_connector, check_rules_file, check_docs):
        failures += check(tmp, make_judge)
    return failures


# --- audio: speaker outputs and microphone inputs
def _speaker_beside(other, gap, layer=pcbnew.F_Cu, w=0.8):
    b = B()
    b.track("SPK_P", split(5, 25, 10.0), w=w)
    b.track(other, split(5.5, 25.5, 10.0 + (w / 2 + 0.1 + gap if layer == pcbnew.F_Cu else gap)), layer=layer)
    return b


@case(fire=("A01:medium",))
def speaker_output_beside_the_microphone():
    return _speaker_beside("MIC_IN", 0.3)


@case(fire=("A01:low",), quiet=("A01:medium",))
def speaker_output_beside_a_control_line():
    return _speaker_beside("BTN_1", 0.3)


@case(quiet=("A01",))
def speaker_output_well_away_from_the_microphone():
    return _speaker_beside("MIC_IN", 1.5)


@case(fire=("A01:medium",))
def speaker_output_over_the_microphone_on_the_next_layer():
    return _speaker_beside("MIC_IN", 0.0, layer=pcbnew.B_Cu)


@case(quiet=("A01",))
def speaker_output_crosses_the_microphone():
    b = B()
    b.track("SPK_P", split(5, 25, 10.0), w=0.8)
    b.track("MIC_IN", [(15, 2), (15, 25)], layer=pcbnew.B_Cu)
    return b


@case(quiet=("A01",))
def speaker_pair_runs_side_by_side():
    """The two legs belong together, and so do ground and the amplifier's supply."""
    b = B()
    b.track("SPK_P", split(5, 25, 10.0), w=0.8)
    b.track("SPK_N", split(5, 25, 11.0), w=0.8)
    b.track("GND", split(5, 25, 9.2))
    b.track("5V", split(5, 25, 11.8))
    return b


@case(quiet=("A01", "A02"))
def speaker_enable_is_not_an_output():
    b = B()
    b.track("SPK_EN", split(5, 25, 10.0))
    b.track("MIC_IN", split(5, 25, 10.4))
    return b


@case(fire=("A02:info",))
def thin_speaker_track():
    return _speaker_beside("BTN_1", 5, w=0.25)


@case(quiet=("A02",))
def wide_speaker_track():
    return _speaker_beside("BTN_1", 5, w=0.8)


def _microphone_beside(other, gap):
    b = B()
    b.track("MIC_IN", split(5, 25, 10.0))
    b.track(other, split(5.5, 25.5, 10.2 + gap))
    return b


@case(fire=("A03:medium",))
def microphone_beside_a_converter_switch_node():
    return _microphone_beside("BUCK_SW", 0.3)


@case(quiet=("A03",))
def microphone_away_from_the_switch_node():
    return _microphone_beside("BUCK_SW", 1.5)


@case(quiet=("A03",))
def microphone_beside_a_quiet_line():
    return _microphone_beside("BTN_1", 0.3)


def _microphone_and_radio(length, radio=True):
    b = B(w=90)
    b.track("MIC_IN", [(5, 10), (5 + length, 10)])
    if radio:
        b.track("RF_OUT", [(5, 30), (15, 30)], w=0.35)
    return b


@case(fire=("A04:low",))
def long_microphone_track_near_a_radio():
    """2500 MHz when not set: a quarter wave on an outer track is about 18 mm."""
    return _microphone_and_radio(40)


@case(quiet=("A04",))
def short_microphone_track_near_a_radio():
    return _microphone_and_radio(8)


@case(quiet=("A04",))
def long_microphone_track_without_a_radio():
    return _microphone_and_radio(40, radio=False)
