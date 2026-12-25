#!/usr/bin/env python3
"""Validate a KiPI .kipi-setup.yml, optionally against a board snapshot.

    python validate_setup.py BOARD.kipi-setup.yml [--snapshot BOARD.kipi.json.gz]

Checks structure (format_version 2, vrms/loads/links, PinRef shape, pin types,
duplicate names, tolerance sanity) and, when a snapshot is given, that every
ref/net/pin exists and that the pin really is on the stated net. Exit 0 = no
errors (warnings allowed), 1 = errors.
"""
import argparse
import gzip
import json
import sys

try:
    import yaml
except Exception:
    print("validate_setup.py needs PyYAML (pip install pyyaml)", file=sys.stderr)
    raise SystemExit(2)

KINDS = {"source", "ldo", "smps", "isolated"}
RULES = ("vrms", "loads", "links")


def load_snapshot(path):
    if path.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def pinref_errors(obj, where, allow_empty=False):
    errs = []
    if not isinstance(obj, dict):
        return ["%s: expected a mapping with ref/net/pins" % where]
    for key in ("ref", "net"):
        if not obj.get(key):
            errs.append("%s: missing %s" % (where, key))
    pins = obj.get("pins")
    if not isinstance(pins, list) or (not pins and not allow_empty):
        errs.append("%s: pins must be a non-empty list" % where)
    else:
        for p in pins:
            if not isinstance(p, str):
                errs.append("%s: pin %r is %s; quote pins as strings in YAML" % (
                    where, p, type(p).__name__))
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("setup")
    ap.add_argument("--snapshot")
    args = ap.parse_args(argv)
    try:
        with open(args.setup, encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)
    except Exception as e:
        print("FAIL: cannot parse YAML: %s" % e)
        return 1
    if not isinstance(cfg, dict):
        print("FAIL: setup must be a mapping")
        return 1

    errors = []
    warnings = []
    fv = cfg.get("format_version")
    if fv not in (1, 2):
        errors.append("format_version must be 1 or 2 (found %r)" % fv)
    elif fv == 1:
        warnings.append("format_version 1 is legacy; KiPI migrates it on load - re-save as v2")
    for key in RULES:
        if key not in cfg:
            errors.append("missing top-level list: %s" % key)
        elif not isinstance(cfg[key], list):
            errors.append("%s must be a list" % key)
    if cfg.get("settings") is not None and not isinstance(cfg.get("settings"), dict):
        errors.append("settings must be a mapping")

    snap = load_snapshot(args.snapshot) if args.snapshot else None
    nets = None
    pads = None
    refs = None
    if snap:
        nets = {n.get("name") for n in snap.get("nets", []) if n.get("name")}
        pads = {(p.get("footprint"), p.get("number")): p.get("net") for p in snap.get("pads", [])}
        refs = {fp.get("reference") for fp in snap.get("footprints", [])}

    def check_ref(net, ref, pins, where):
        if snap is None:
            return
        if ref not in refs:
            errors.append("%s: ref %s is not in the snapshot" % (where, ref))
            return
        if net not in nets:
            errors.append("%s: net %s is not in the snapshot" % (where, net))
            return
        for pin in pins:
            actual = pads.get((ref, pin))
            if actual is None:
                errors.append("%s: %s pin %s does not exist" % (where, ref, pin))
            elif actual != net:
                errors.append("%s: %s pin %s is on net %s, not %s" % (
                    where, ref, pin, actual, net))

    seen = set()
    for i, v in enumerate(cfg.get("vrms") or []):
        where = "vrms[%d]" % i
        if not isinstance(v, dict):
            errors.append(where + ": expected mapping")
            continue
        name = v.get("name")
        if not name:
            errors.append(where + ": missing name")
        elif name in seen:
            warnings.append("%s: duplicate name %s" % (where, name))
        seen.add(name)
        try:
            volt = float(v.get("voltage"))
            if volt <= 0:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(where + ": voltage must be a positive number")
        kind = v.get("kind", "source")
        if kind not in KINDS:
            errors.append("%s: kind %r not in %s" % (where, kind, sorted(KINDS)))
        if kind in ("ldo", "smps") and not v.get("input"):
            errors.append(where + ": %s needs an input PinRef" % kind)
        for field in ("output", "input", "ground", "input_ground", "sense", "ground_sense"):
            val = v.get(field)
            if val:
                errors.extend(pinref_errors(
                    val, "%s.%s" % (where, field),
                    allow_empty=field in ("ground", "ground_sense", "input_ground")))
                if field in ("output", "input", "ground", "input_ground"):
                    check_ref(val.get("net"), val.get("ref"), val.get("pins") or [], where + "." + field)

    for i, ld in enumerate(cfg.get("loads") or []):
        where = "loads[%d]" % i
        if not isinstance(ld, dict):
            errors.append(where + ": expected mapping")
            continue
        if not ld.get("name"):
            errors.append(where + ": missing name")
        try:
            if float(ld.get("current")) < 0:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(where + ": current must be >= 0")
        supply = ld.get("supply")
        if supply:
            errors.extend(pinref_errors(supply, where + ".supply", allow_empty=True))
            if not supply.get("pins"):
                warnings.append(where + ": supply pins empty; the pin/net cannot be verified")
            check_ref(supply.get("net"), supply.get("ref"), supply.get("pins") or [],
                      where + ".supply")
        if ld.get("ground"):
            errors.extend(pinref_errors(ld["ground"], where + ".ground", allow_empty=True))
        lo, hi = ld.get("tol_min"), ld.get("tol_max")
        if lo is not None and hi is not None and float(lo) > float(hi):
            errors.append(where + ": tol_min > tol_max")

    for i, lk in enumerate(cfg.get("links") or []):
        where = "links[%d]" % i
        if not isinstance(lk, dict):
            errors.append(where + ": expected mapping")
            continue
        for side in ("side_a", "side_b"):
            val = lk.get(side)
            if not val:
                errors.append("%s: missing %s" % (where, side))
            else:
                errors.extend(pinref_errors(val, "%s.%s" % (where, side)))
                check_ref(val.get("net"), val.get("ref"), val.get("pins") or [],
                          where + "." + side)
        if float(lk.get("resistance") or 0) < 0:
            errors.append(where + ": resistance must be >= 0")

    net_list = cfg.get("nets")
    if net_list is not None:
        if not isinstance(net_list, list):
            errors.append("nets must be null or a list of net names")
        elif snap:
            for n in net_list:
                if n not in nets:
                    errors.append("nets: %s is not in the snapshot" % n)

    for e in errors:
        print("FAIL:", e)
    for w in warnings:
        print("WARN:", w)
    if errors:
        print("%d error(s), %d warning(s)" % (len(errors), len(warnings)))
        return 1
    print("OK: %s (%d VRM, %d load, %d link)%s" % (
        args.setup, len(cfg.get("vrms") or []), len(cfg.get("loads") or []),
        len(cfg.get("links") or []), " - checked against snapshot" if snap else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
