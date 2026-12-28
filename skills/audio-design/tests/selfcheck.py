#!/usr/bin/env python3
"""Self-check for audio_calc.py against worked examples printed in its sources. Exit 0 = pass.

The key in front of each group is the one in references/audio-method.md; the page is where the source prints the number.
"""
import contextlib
import io
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import audio_calc as ac  # noqa: E402

fails = []


def check(name, got, want, rel=0.01):
    if got is None or abs(got - want) > rel * abs(want):
        fails.append("%s: got %s, want %.5g" % (name, got, want))


def true(name, ok):
    if not ok:
        fails.append(name)


def refuses(name, fn, *args, **kw):
    try:
        fn(*args, **kw)
    except ValueError:
        return
    fails.append("%s: a value that makes no sense must be refused" % name)


def cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = ac.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


# --- output filter. SLAA701 p10-11: 4 ohm, 40 kHz -> 11.25 uH and 1.4 uF; with 10 uH and 0.68 uF: Q 0.737, 43156 Hz
f = ac.lc_filter(4, 40e3)
check("filter L", f["l_h"], 11.25e-6)
check("filter C across the load", f["c_btl_f"], 0.70e-6, rel=0.02)
check("filter Cg", f["c_ground_f"], 1.4e-6, rel=0.02)
r = ac.lc_response(4, 10e-6, 0.68e-6)
check("filter f0", r["f0_hz"], 43156)
check("filter Q", r["q"], 0.737)
check("filter gain at f0", r["gain_f0_db"], -2.65)
# SLYT199 p3 table 1, a second author: 8 ohm, 30 kHz -> 30 uH and 0.47 uF across the load
f = ac.lc_filter(8, 30e3)
check("filter L (SLYT199)", f["l_h"], 30e-6)
check("filter C (SLYT199)", f["c_btl_f"], 0.47e-6, rel=0.01)
# the same coil and capacitor with a higher impedance speaker must peak
true("filter: 8 ohm on a 4 ohm filter peaks", ac.lc_response(8, 10e-6, 0.68e-6)["q"] > 1.4)
# SLAA701 p22 eq. 12: PVDD / (8 L f)
check("ripple", ac.ripple_a(12, 10e-6, 400e3), 12 / (8 * 10e-6 * 400e3))
# SLAA701 p32: 50 V on a 100 V ceramic halves it
check("derating", ac.derated(1e-6, 50, 100), 0.5e-6)

# --- microphone. TIDU765 p5-6: -35 dB -> 17.78 mV/Pa -> 8.083 uA/Pa in 2.2 k; 100 dB SPL = 2 Pa
check("pascal at 94 dB", ac.pascal(94), 1.0, rel=0.003)
check("pascal at 100 dB", ac.pascal(100), 2.0, rel=0.003)
check("sensitivity", ac.sensitivity_v(-35), 17.78e-3)
check("sensitivity (AN1534 p2)", ac.sensitivity_v(-44), 6.3e-3)
m = ac.mic(-35, 100, 1.228)
check("mic level", m["v_rms"], 2 * 17.78e-3, rel=0.005)
check("mic gain", m["gain"], 1.228 / (2 * 17.78e-3), rel=0.005)
# TIDU765 p5: that gain is a 75 k transimpedance on 8.083 uA/Pa
check("mic gain as transimpedance", m["gain"] * 2.2e3, 75e3, rel=0.02)
# AN4426 p13-14: SNR 63 dB -> 31 dB SPL of own noise; -26 dBFS at 94 dB -> full scale at 120 dB SPL
check("own noise", ac.mic_noise_spl(63), 31)
check("digital mic full scale", ac.full_scale_spl(-26), 120)

# --- coupling capacitors. TIDU765 p7: 0.944 at 20 Hz -> 6.986 Hz; 10 k -> 2.278 uF
check("corner from droop", ac.corner_for_droop(20, 0.944), 6.986)
check("coupling C", ac.capacitor_f(10e3, 6.986), 2.278e-6)
# SLYT199 p2: 10 k and 1 uF -> 15.9 Hz. SLYT796 p2: 2.5 k and 4.7 uF -> about 13 Hz
check("corner", ac.corner_hz(10e3, 1e-6), 15.9)
check("corner (SLYT796)", ac.corner_hz(2.5e3, 4.7e-6), 13, rel=0.05)
true("X7R with its corner at 13 Hz is flagged for a 20 Hz band",
     not ac.coupling(2.5e3, 20, c_f=4.7e-6, dielectric="x7r")["ok"])
true("C0G at the same corner is accepted", ac.coupling(2.5e3, 20, c_f=4.7e-6, dielectric="c0g")["ok"])
true("X7R two decades below the band is accepted", ac.coupling(100e3, 300, c_f=1e-6, dielectric="x7r")["ok"])
true("a corner inside the band is refused", not ac.coupling(10e3, 20, c_f=100e-9, dielectric="c0g")["ok"])

# --- clocks. UM11732 p5-7: half periods and set-up are parts of the clock period
c = ac.i2s(48000, 32, 2)
check("bit clock", c["bclk_hz"], 3.072e6)
check("bit clocks per frame", c["bclk_per_frame"], 64)
check("minimum high time", c["t_high_min_s"], 0.35 / 3.072e6)
check("minimum set-up time", c["t_setup_min_s"], 0.2 / 3.072e6)
# MAX98357 p6 and p16
true("max98357 takes 48 kHz x 64", ac.part_accepts("max98357", 48000, 64)["ok"])
true("max98357 refuses 22.05 kHz", not ac.part_accepts("max98357", 22050, 64)["ok"])
true("max98357 refuses 40 bit clocks", not ac.part_accepts("max98357", 48000, 40)["ok"])
# SLAS859C p24-25: 44.1 kHz with 11.2896 MHz; no 8 kHz from the bit clock alone
true("pcm510x takes 256 fs", ac.part_accepts("pcm510x", 44100, 64, mclk_hz=11.2896e6)["ok"])
true("pcm510x refuses 12 MHz at 44.1 kHz", not ac.part_accepts("pcm510x", 44100, 64, mclk_hz=12e6)["ok"])
true("pcm510x refuses 192 kHz x 512 (over 50 MHz)", not ac.part_accepts("pcm510x", 192000, 64, mclk_hz=98.304e6)["ok"])
true("pcm510x without a master clock takes 48 kHz x 64", ac.part_accepts("pcm510x", 48000, 64)["ok"])
true("pcm510x without a master clock refuses 8 kHz", not ac.part_accepts("pcm510x", 8000, 64)["ok"])
# jitter: SLYT075 p2 eq. 2, against ASHIHARA05 p1: 121.4 ps at 20 kHz is the 16-bit limit, 2^16 = 96.3 dB
check("jitter SNR", ac.jitter_snr_db(20e3, 121.4e-12), 96.33, rel=0.001)

# --- speaker. MAX98357 p5 measures 1.4 W into 8 ohm at 5 V and 1 % THD; the unclipped sine limit is 1.56 W
s = ac.speaker(8, vdd=5)
check("bridge power limit", s["power_w"], 25 / 16)
true("the measured 1.4 W is below the limit and within 15 %", 0.85 < 1.4 / s["power_w"] < 1)
check("rms current", s["i_rms_a"], (25 / 16 / 8) ** 0.5)
check("peak current", s["i_peak_a"], 5 / 8)
# HB100: 1/58 ohm mm2/m at 20 C. 100 mm out and 100 mm back, 0.5 mm x 35 um -> 0.197 ohm
check("track resistance", ac.track_ohm(200, 0.5, 35), 0.2 / 58 / (0.5 * 0.035))
s = ac.speaker(4, power_w=2, length_mm=100, width_mm=0.5, copper_um=35)
check("both legs count", s["track_ohm"], 0.19704)
check("loss in the tracks", s["loss_db"], 20 * math.log10(4 / 4.19704))

# --- radio pickup. SNAA050 p2 gives lambda = 300 / (f sqrt(Er)) and lambda/4 as the efficient length. Its own example
# (16.7 cm at 200 MHz) does not follow from that formula: 300/200/4 = 37.5 cm in air, 17.1 cm in Er 4.8.
check("quarter wave in air", ac.quarter_wave_mm(200e6, 1), 374.7)
check("quarter wave in the board", ac.quarter_wave_mm(200e6, 4.8), 171.0)

# --- slew rate. TIDU765 p8: 20 kHz at 1.736 V peak -> 0.2182 V/us
check("slew", ac.slew_v_per_us(20e3, 1.736), 0.2182)

for name, fn, args in (("zero ohm", ac.lc_filter, (0, 40e3)), ("negative corner", ac.corner_hz, (10e3, -1e-6)),
                       ("nan", ac.corner_hz, (float("nan"), 1e-6)), ("over the rating", ac.derated, (1e-6, 60, 50)),
                       ("droop over 1", ac.corner_for_droop, (20, 1.2))):
    refuses(name, fn, *args)
refuses("speaker without power or supply", ac.speaker, 8)

# --- command line: units people type, and an exit code a script can use
code, out = cli("filter", "--ohm", "4", "--fc", "40k", "--json")
true("cli filter", code == 0 and abs(json.loads(out)["l_h"] - 11.25e-6) < 1e-7)
true("cli: a bad coupling capacitor exits 1",
     cli("coupling", "--ohm", "2.5k", "--low", "20", "--cap", "4.7u", "--dielectric", "x7r")[0] == 1)
true("cli: a good one exits 0", cli("coupling", "--ohm", "10k", "--low", "20", "--droop", "0.5")[0] == 0)
true("cli: a clock the part refuses exits 1", cli("clock", "--fs", "22050", "--part", "max98357")[0] == 1)
true("cli: nonsense exits 2", cli("filter", "--ohm", "-4", "--fc", "40k")[0] == 2)
for argv in (("speaker", "--ohm", "8", "--vdd", "5"), ("mic", "--sens", "-38", "--spl", "100", "--target", "1"),
             ("clock", "--fs", "48000"), ("pickup", "--mm", "50", "--mhz", "433")):
    code, out = cli(*argv)
    true("cli %s names its source" % argv[0], code == 0 and "source" in out.lower())

# --- every source key the calculator prints is in the method file, with a link
with open(os.path.join(ROOT, "references", "audio-method.md"), encoding="utf-8") as fh:
    method = fh.read()
for key in ac.SOURCES:
    row = [ln for ln in method.splitlines() if ln.startswith("| %s |" % key)]
    true("source %s has one row with a link" % key, len(row) == 1 and "http" in row[0])
cited = set(re.findall(r"\[([A-Z][A-Z0-9-]+) p", method))
true("sources cited but not listed: %s" % sorted(cited - set(re.findall(r"^\| ([A-Z][A-Z0-9-]+) \|", method, re.M))),
     cited <= set(re.findall(r"^\| ([A-Z][A-Z0-9-]+) \|", method, re.M)))

if fails:
    print("FAIL:\n  " + "\n  ".join(fails))
    sys.exit(1)
print("PASS: audio_calc self-check (output filter, microphone, coupling, clocks, speaker, pickup)")
