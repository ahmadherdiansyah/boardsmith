#!/usr/bin/env python3
"""Audio numbers for a PCB. Every result names the source of its formula or limit.

    python audio_calc.py speaker  --ohm 8 --vdd 5 --length 40 --width 0.5
    python audio_calc.py filter   --ohm 4 --fc 40k --vdd 12 --fsw 400k
    python audio_calc.py filter   --ohm 8 --l 10u --cap 0.68u --rating 25 --bias 6
    python audio_calc.py coupling --ohm 10k --low 20 --droop 0.5
    python audio_calc.py coupling --ohm 2.5k --low 20 --cap 4.7u --dielectric x7r
    python audio_calc.py mic      --sens -38 --spl 100 --target 1 --snr 63
    python audio_calc.py clock    --fs 48000 --bits 32 --part max98357 --jitter 500p
    python audio_calc.py pickup   --mm 50 --mhz 433 --er 4.4

Values take p, n, u, m, k and M (4.7u, 10k). --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced limit is broken, 2 = the input makes no sense.
Formulas, pages and links: references/audio-method.md. Estimates, not a simulation or a listening test.
"""
import argparse
import json
import math
import sys

SOURCES = {
    "SLAA701": "TI SLAA701B, LC Filter Design",
    "SLYT199": "TI SLYT199, Decoupling and filtering for the Class-D amplifier",
    "SLYT796": "TI SLYT796A, Capacitor distortion in audio couplings",
    "TIDU765": "TI TIDU765, Electret microphone preamplifier",
    "AN4426": "ST AN4426, Tutorial for MEMS microphones",
    "UM11732": "NXP UM11732, I2S bus specification",
    "MAX98357": "ADI MAX98357A/B datasheet",
    "SLAS859": "TI SLAS859C, PCM510xA datasheet",
    "SLYT075": "TI SLYT075, Clocking high-speed data converters",
    "ASHIHARA05": "Ashihara et al., Acoust. Sci. & Tech. 26(1), 2005",
    "SNAA050": "TI SNAA050B, Managing EMI in Class D",
    "HB100": "NBS Handbook 100, Copper Wire Tables",
}

COPPER_OHM_MM2_M = 1 / 58.0   # HB100 pdf p17: 100/58 microhm-cm at 20 C
CLASS2 = ("x7r", "x5r", "y5v")
DIELECTRICS = ("c0g", "film", "electrolytic", "tantalum") + CLASS2


def _pos(**values):
    for name, v in values.items():
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
            raise ValueError("%s must be a number above zero" % name)


# ---------------------------------------------------------------- output filter
def lc_filter(ohm, fc_hz):
    """Butterworth values for a bridge output: one coil per leg (SLAA701 p9-11, p17)."""
    _pos(ohm=ohm, fc=fc_hz)
    half, w = ohm / 2.0, 2 * math.pi * fc_hz
    c = 1 / (w * half * math.sqrt(2))
    return {"l_h": half * math.sqrt(2) / w, "c_btl_f": c / 2, "c_ground_f": c}


def lc_response(ohm, l_h, c_btl_f, at_hz=20e3):
    """Corner, Q and gain of a filter with one coil per leg and c_btl across the speaker."""
    _pos(ohm=ohm, l=l_h, cap=c_btl_f, at=at_hz)
    c = 2 * c_btl_f
    f0, q = 1 / (2 * math.pi * math.sqrt(l_h * c)), ohm / 2.0 * math.sqrt(c / l_h)
    x = at_hz / f0
    gain = -10 * math.log10((1 - x * x) ** 2 + (x / q) ** 2)
    return {"f0_hz": f0, "q": q, "gain_f0_db": 20 * math.log10(q), "at_hz": at_hz, "gain_at_db": gain}


def ripple_a(vdd, l_h, fsw_hz):
    """Peak coil ripple at idle (SLAA701 p22 eq. 12)."""
    _pos(vdd=vdd, l=l_h, fsw=fsw_hz)
    return vdd / (8 * l_h * fsw_hz)


def derated(c_f, volts, rating):
    """First guess for a class 2 ceramic under DC (SLAA701 p32); the maker's curve wins."""
    _pos(cap=c_f, bias=volts, rating=rating)
    if volts >= rating:
        raise ValueError("the bias voltage reaches the capacitor's rating")
    return c_f * (1 - volts / rating)


# ---------------------------------------------------------------- microphone
def pascal(spl_db):
    return 20e-6 * 10 ** (spl_db / 20.0)


def sensitivity_v(db_v_pa):
    """Volts per pascal from dBV/Pa (TIDU765 p5)."""
    return 10 ** (db_v_pa / 20.0)


def mic(sens_db, spl_db, target_vrms):
    _pos(target=target_vrms)
    v = sensitivity_v(sens_db) * pascal(spl_db)
    return {"v_rms": v, "gain": target_vrms / v, "gain_db": 20 * math.log10(target_vrms / v)}


def mic_noise_spl(snr_db):
    return 94.0 - snr_db


def full_scale_spl(sens_dbfs):
    return 94.0 - sens_dbfs


# ---------------------------------------------------------------- coupling
def corner_hz(ohm, c_f):
    _pos(ohm=ohm, cap=c_f)
    return 1 / (2 * math.pi * ohm * c_f)


def capacitor_f(ohm, fc_hz):
    _pos(ohm=ohm, fc=fc_hz)
    return 1 / (2 * math.pi * ohm * fc_hz)


def corner_for_droop(low_hz, ratio):
    """Corner that leaves `ratio` of the level at low_hz (TIDU765 p7 eq. 16)."""
    _pos(low=low_hz, ratio=ratio)
    if ratio >= 1:
        raise ValueError("the droop must leave less than the full level")
    return low_hz * math.sqrt(1 / ratio ** 2 - 1)


def coupling(ohm, low_hz, c_f=None, droop_db=None, dielectric=None):
    """Size a coupling capacitor, or judge one."""
    _pos(ohm=ohm, low=low_hz)
    if dielectric is not None and dielectric not in DIELECTRICS:
        raise ValueError("unknown dielectric %s" % dielectric)
    out = {}
    if c_f is None:
        _pos(droop=droop_db or 0.5)
        c_f = capacitor_f(ohm, corner_for_droop(low_hz, 10 ** (-(droop_db or 0.5) / 20)))
        if dielectric in CLASS2:
            c_f = max(c_f, capacitor_f(ohm, low_hz / 100.0))
    fc = corner_hz(ohm, c_f)
    lost = 10 * math.log10(1 + (fc / low_hz) ** 2)
    notes = []
    if fc >= low_hz:
        notes.append("the -3 dB corner is inside the band")
    if droop_db is not None and lost > droop_db * 1.001:
        notes.append("loses %.2f dB at %g Hz, more than the %.2f dB allowed" % (lost, low_hz, droop_db))
    if dielectric in CLASS2 and fc > low_hz / 100.0 * 1.001:
        notes.append("a class 2 ceramic distorts near its corner; keep the corner two decades below the band "
                     "(%s) or use C0G, film or electrolytic" % eng(capacitor_f(ohm, low_hz / 100.0), "F"))
    out.update(c_f=c_f, corner_hz=fc, droop_db=lost, ok=not notes, notes=notes)
    return out


def slew_v_per_us(f_hz, v_peak):
    """Steepest slope of a sine; choose an op-amp with ten times this (TIDU765 p8)."""
    _pos(f=f_hz, v=v_peak)
    return 2 * math.pi * f_hz * v_peak / 1e6


# ---------------------------------------------------------------- clocks
def i2s(fs_hz, bits, slots=2):
    """Clock rates and the UM11732 p5-7 limits as parts of one clock period."""
    _pos(fs=fs_hz, bits=bits, slots=slots)
    per_frame = bits * slots
    t = 1.0 / (fs_hz * per_frame)
    return {"bclk_hz": fs_hz * per_frame, "bclk_per_frame": per_frame, "t_high_min_s": 0.35 * t, "t_low_min_s": 0.35 * t,
            "t_delay_max_s": 0.8 * t, "t_setup_min_s": 0.2 * t}


# SLAS859 p24 table 10: the highest master clock multiple listed per sample rate, and p25 table 11: bit clocks its PLL takes
_PCM_MULT = (64, 128, 192, 256, 384, 512, 768, 1024, 1152, 1536, 2048, 3072)
_PCM_MCLK = {8000: (128, 3072), 16000: (128, 3072), 32000: (128, 1536), 44100: (128, 1024), 48000: (128, 1024),
             88200: (128, 512), 96000: (128, 512), 176400: (128, 256), 192000: (128, 256), 384000: (64, 128)}
_PCM_BCLK = {16000: (64,), 32000: (32, 64), 44100: (32, 64), 48000: (32, 64), 96000: (32, 64), 192000: (32, 64),
             384000: (32, 64)}
_MAX_FS = (8000, 16000, 32000, 44100, 48000, 88200, 96000)
PARTS = {"max98357": "MAX98357", "pcm510x": "SLAS859"}


def part_accepts(part, fs_hz, bclk_per_frame, mclk_hz=None):
    """Does this converter take these clocks, by its own datasheet?"""
    notes = []
    if part == "max98357":
        if fs_hz not in _MAX_FS:
            notes.append("%g Hz is not a supported sample rate (p16)" % fs_hz)
        if bclk_per_frame not in (32, 48, 64):
            notes.append("needs 32, 48 or 64 bit clocks per frame, not %g (p6)" % bclk_per_frame)
    elif part == "pcm510x":
        if mclk_hz:
            lo, hi = _PCM_MCLK.get(fs_hz, (None, None))
            ratio = mclk_hz / fs_hz
            if lo is None:
                notes.append("%g Hz is not in its table of sample rates (p24)" % fs_hz)
            elif not any(abs(ratio - m) < 0.001 * m and lo <= m <= hi for m in _PCM_MULT):
                notes.append("a master clock of %.4g x the sample rate is not in its table (p24)" % ratio)
        elif bclk_per_frame not in _PCM_BCLK.get(fs_hz, ()):
            notes.append("without a master clock its PLL does not take %g Hz with %g bit clocks (p25)" % (fs_hz, bclk_per_frame))
    else:
        raise ValueError("no clock table for %s; read its datasheet" % part)
    return {"part": part, "ok": not notes, "notes": notes}


def jitter_snr_db(f_hz, jitter_s):
    """Best possible SNR of a sine sampled with this rms jitter (SLYT075 p2 eq. 2)."""
    _pos(f=f_hz, jitter=jitter_s)
    return -20 * math.log10(2 * math.pi * f_hz * jitter_s)


# ---------------------------------------------------------------- speaker
def track_ohm(length_mm, width_mm, copper_um):
    _pos(length=length_mm, width=width_mm, copper=copper_um)
    return COPPER_OHM_MM2_M * (length_mm / 1000.0) / (width_mm * copper_um / 1000.0)


def speaker(ohm, power_w=None, vdd=None, length_mm=None, width_mm=None, copper_um=35):
    """Sine into a resistive speaker from a bridge output; length_mm is one leg."""
    _pos(ohm=ohm)
    if power_w is None:
        if vdd is None:
            raise ValueError("give the power or the supply voltage")
        _pos(vdd=vdd)
        power_w = vdd ** 2 / (2.0 * ohm)
    _pos(power=power_w)
    i = math.sqrt(power_w / ohm)
    out = {"power_w": power_w, "i_rms_a": i, "i_peak_a": i * math.sqrt(2)}
    if length_mm is not None:
        r = track_ohm(2 * length_mm, width_mm, copper_um)
        out.update(track_ohm=r, loss_db=20 * math.log10(ohm / (ohm + r)), track_w=i * i * r)
    return out


# ---------------------------------------------------------------- radio pickup
def quarter_wave_mm(f_hz, er):
    """Length at which a track is an efficient antenna (SNAA050 p2)."""
    _pos(f=f_hz, er=er)
    return 299792458.0 / f_hz / math.sqrt(er) / 4 * 1000


# ---------------------------------------------------------------- command line
def eng(v, unit):
    for limit, scale, prefix in ((1e6, 1e-6, "M"), (1e3, 1e-3, "k"), (1, 1, ""), (1e-3, 1e3, "m"), (1e-6, 1e6, "u"), (1e-9, 1e9, "n")):
        if abs(v) >= limit * 0.9995:
            return "%.4g %s%s" % (v * scale, prefix, unit)
    return "%.4g p%s" % (v * 1e12, unit)


def num(text):
    scale = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}
    try:
        return float(text[:-1]) * scale[text[-1]] if text[-1:] in scale else float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %s" % text)


def run(a):
    """(result, lines to print, source notes)"""
    if a.cmd == "speaker":
        if a.length and not a.width:
            raise ValueError("--length needs --width")
        r = speaker(a.ohm, a.power, a.vdd, a.length, a.width, a.copper)
        lines = ["power        %s%s" % (eng(r["power_w"], "W"), " (unclipped sine limit of a bridge; the datasheet's figure is lower)" if a.power is None else ""),
                 "current      %s rms, %s peak" % (eng(r["i_rms_a"], "A"), eng(r["i_peak_a"], "A"))]
        if a.length:
            lines.append("both tracks  %s, %.2f dB lost, %s of heat" % (eng(r["track_ohm"], "ohm"), r["loss_db"], eng(r["track_w"], "W")))
        return r, lines, ["Ohm's law for a sine; copper from HB100 pdf p17"]
    if a.cmd == "filter":
        if a.fc:
            r = lc_filter(a.ohm, a.fc)
            lines = ["coil per leg          %s" % eng(r["l_h"], "H"), "across the speaker    %s" % eng(r["c_btl_f"], "F"),
                     "or each leg to ground %s" % eng(r["c_ground_f"], "F")]
            coil, src = r["l_h"], ["SLAA701 p9-11, p17"]
        elif a.l and a.cap:
            c = derated(a.cap, a.bias, a.rating) if a.bias and a.rating else a.cap
            r = lc_response(a.ohm, a.l, c)
            r["c_used_f"] = c
            peak = r["q"] > 1 / math.sqrt(2) * 1.1
            r["ok"] = not peak
            r["notes"] = ["Q is %.2f: the response peaks; a Butterworth filter has 0.71" % r["q"]] if peak else []
            lines = ["corner   %s, Q %.3f" % (eng(r["f0_hz"], "Hz"), r["q"]), "at 20 kHz %+.2f dB" % r["gain_at_db"]]
            if c != a.cap:
                lines.append("used %s: what is left of the ceramic at %g V" % (eng(c, "F"), a.bias))
            coil, src = a.l, ["SLAA701 p7, p9-11" + (", p32" if c != a.cap else "")]
        else:
            raise ValueError("give --fc, or --l with --cap")
        if a.vdd and a.fsw:
            r["ripple_a"] = ripple_a(a.vdd, coil, a.fsw)
            lines.append("idle ripple %s peak; add it to the speaker's peak current for the coil rating" % eng(r["ripple_a"], "A"))
            src.append("SLAA701 p22 eq. 12, SLYT199 p3")
        return r, lines, src
    if a.cmd == "coupling":
        r = coupling(a.ohm, a.low, a.cap, a.droop, a.dielectric)
        lines = ["capacitor %s, corner %s, %.2f dB lost at %g Hz" % (eng(r["c_f"], "F"), eng(r["corner_hz"], "Hz"), r["droop_db"], a.low)]
        return r, lines, ["TIDU765 p7"] + (["SLYT796 p3-4"] if a.dielectric in CLASS2 else [])
    if a.cmd == "mic":
        r = mic(a.sens, a.spl, a.target)
        r["slew_v_per_us"] = 10 * slew_v_per_us(20e3, a.target * math.sqrt(2))
        lines = ["microphone  %s rms at %g dB SPL" % (eng(r["v_rms"], "V"), a.spl), "gain        %.1f (%.1f dB) for %s rms" % (r["gain"], r["gain_db"], eng(a.target, "V")),
                 "slew rate   at least %.2f V/us (ten times a 20 kHz sine)" % r["slew_v_per_us"]]
        src = ["TIDU765 p5, p8"]
        if a.snr:
            r["noise_spl"] = mic_noise_spl(a.snr)
            lines.append("own noise   %g dB SPL" % r["noise_spl"])
            src.append("AN4426 p13")
        return r, lines, src
    if a.cmd == "clock":
        r = i2s(a.fs, a.bits, a.slots)
        lines = ["bit clock   %s, %d per frame" % (eng(r["bclk_hz"], "Hz"), r["bclk_per_frame"]),
                 "I2S wants   high and low at least %s, set-up at least %s" % (eng(r["t_high_min_s"], "s"), eng(r["t_setup_min_s"], "s"))]
        src = ["UM11732 p5-7"]
        if a.part:
            r.update(part_accepts(a.part, a.fs, r["bclk_per_frame"], a.mclk))
            lines.append("%s    %s" % (a.part, "takes these clocks" if r["ok"] else "does not take these clocks"))
            src.append(PARTS[a.part])
        if a.jitter:
            r["jitter_snr_db"] = jitter_snr_db(20e3, a.jitter)
            lines.append("jitter      limits a 20 kHz sine to %.1f dB; no trained listener heard 250 ns of random jitter in music" % r["jitter_snr_db"])
            src.append("SLYT075 p2, ASHIHARA05 p52-53")
        return r, lines, src
    q = quarter_wave_mm(a.mhz * 1e6, a.er)
    _pos(mm=a.mm)
    r = {"quarter_wave_mm": q, "share": a.mm / q}
    word = "an efficient antenna; shorten it, or filter the radio signal at the input pin" if a.mm >= q else \
        "shorter than that, which still picks up some"
    return r, ["quarter wave %.0f mm in Er %g at %g MHz; %g mm is %.0f %% of it: %s" % (q, a.er, a.mhz, a.mm, 100 * a.mm / q, word)], ["SNAA050 p2"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(name, text, *opts):
        p = sub.add_parser(name, help=text, description=text)
        for flag, kw in opts:
            p.add_argument(flag, **dict({"type": num}, **kw))
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    need = {"required": True}
    cmd("speaker", "current, and what the tracks to the speaker lose", ("--ohm", need), ("--power", {}), ("--vdd", {}),
        ("--length", {"help": "one leg, mm"}), ("--width", {"help": "mm"}), ("--copper", {"default": 35.0, "help": "um"}))
    cmd("filter", "class D output filter: values for a corner, or the response of given values", ("--ohm", need), ("--fc", {}),
        ("--l", {"help": "coil per leg"}), ("--cap", {"help": "across the speaker"}), ("--rating", {"help": "capacitor voltage rating"}),
        ("--bias", {"help": "DC across the capacitor"}), ("--vdd", {}), ("--fsw", {}))
    cmd("coupling", "coupling capacitor: size it, or judge one", ("--ohm", dict(need, help="resistance the capacitor feeds")),
        ("--low", dict(need, help="lowest wanted frequency")), ("--droop", {"help": "dB allowed there"}), ("--cap", {}),
        ("--dielectric", {"type": str.lower, "choices": DIELECTRICS}))
    cmd("mic", "microphone level and preamplifier gain", ("--sens", dict(need, help="dBV/Pa")), ("--spl", dict(need, help="loudest sound, dB SPL")),
        ("--target", dict(need, help="V rms wanted")), ("--snr", {}))
    cmd("clock", "I2S clocks, and whether a converter takes them", ("--fs", need), ("--bits", {"type": int, "default": 32, "help": "bits per slot"}),
        ("--slots", {"type": int, "default": 2}), ("--mclk", {}), ("--part", {"type": str.lower, "choices": sorted(PARTS)}), ("--jitter", {"help": "s rms"}))
    cmd("pickup", "is a track long enough to be an antenna", ("--mm", need), ("--mhz", need), ("--er", {"default": 4.4}))
    a = ap.parse_args(argv)
    try:
        r, lines, src = run(a)
    except ValueError as e:
        ap.error(str(e))
    r["sources"] = src
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print("\n".join(lines + ["! " + n for n in r.get("notes", [])]))
        print("source: " + "; ".join(src))
    return 0 if r.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
