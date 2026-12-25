#!/usr/bin/env python3
"""Self-check for eco_check.py: the PyYAML-free reader and the BOM diff. Exit 0 = pass.

The fallback reader is what runs under KiCad's Python (pcbnew, no PyYAML), so it
must read a record exactly as PyYAML does.
"""
import csv, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import eco_check as ec  # noqa: E402

fails = []
example = open(os.path.join(ROOT, "examples", "eco.example.yaml"), encoding="utf-8").read()
tricky = """id: "ECO-002"   # quoted
title: Swap C10, keep #this is a YAML comment
reason: 'pad: too small'
date: 2026-12-14
affected:
  refs:
    - C10
    - C11
  nets: []
files: [a.kicad_sch, "b # not a comment.kicad_pcb"]
verification:
  -
    check: drc
    status: pass
  - check: erc
    command: kicad-cli sch erc --exit-code-violations x.kicad_sch
    status: waived
approvals:
  - {reviewer: a, date: 2026-12-14}
"""
want_tricky = {
    "id": "ECO-002", "title": "Swap C10, keep", "reason": "pad: too small",
    "date": "2026-12-14", "affected": {"refs": ["C10", "C11"], "nets": []},
    "files": ["a.kicad_sch", "b # not a comment.kicad_pcb"],
    "verification": [{"check": "drc", "status": "pass"},
                     {"check": "erc", "command": "kicad-cli sch erc --exit-code-violations x.kicad_sch",
                      "status": "waived"}],
    "approvals": [{"reviewer": "a", "date": "2026-12-14"}],
}
got = ec._simple_yaml(tricky)
if got != want_tricky:
    fails.append("fallback reader, tricky record:\n    got  %r\n    want %r" % (got, want_tricky))

try:
    import yaml, json
    norm = lambda d: json.loads(json.dumps(d, default=str))
    for label, text in (("examples/eco.example.yaml", example), ("tricky record", tricky)):
        if norm(yaml.safe_load(text)) != norm(ec._simple_yaml(text)):
            fails.append("fallback reader differs from PyYAML on " + label)
except ImportError:
    pass

with tempfile.TemporaryDirectory() as tmp:
    def bom(name, rows):
        p = os.path.join(tmp, name)
        with open(p, "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["Reference", "Value", "MPN"]); w.writerows(rows)
        return ec.read_bom(p)
    old = bom("old.csv", [["U5", "LDO", "AP2112K"], ["C10", "1u", "X"], ["R1", "10k", "Y"]])
    new = bom("new.csv", [["U5", "LDO", "TLV75533"], ["C10", "1u", "X"], ["C11", "1u", "X"]])
    added, removed, changed = ec.diff_bom(old, new)
    if added != ["C11"] or removed != ["R1"] or [c[0] for c in changed] != ["U5"]:
        fails.append("BOM diff: %r %r %r" % (added, removed, [c[0] for c in changed]))

if fails:
    print("FAIL:\n  " + "\n  ".join(fails)); sys.exit(1)
print("PASS: eco_check self-check (PyYAML-free reader, BOM diff)")
