#!/usr/bin/env python3
"""Compare an EasyEDA Protel2 netlist with the intended nets, by pin sets (names are reported, not required).

usage: cmpnet.py NETLIST INTENDED.json [--refs R1,C2,...]
  --refs    only judge these parts (pins of other parts are ignored): use it after pushing some pages only
  NETLIST   output of `inv.sh js/netlist.js` (the {"ok":true,"value":"..."} JSON) or the raw Protel2 text
  INTENDED  {"NET": ["R1-1", "U1-7", ...], ...}  (pins as REF-PIN)
Exit 0 only when every intended net exists with exactly its pins and no other multi-pin net exists.
"""
import json, re, sys

raw = open(sys.argv[1]).read()
try:
    txt = json.loads(raw)['value']
except (ValueError, KeyError, TypeError):
    txt = raw
want = json.load(open(sys.argv[2]))
refs = set(sys.argv[sys.argv.index('--refs') + 1].split(',')) if '--refs' in sys.argv else None
keep = (lambda pin: pin.rsplit('-', 1)[0] in refs) if refs else (lambda pin: True)
want = {k: [p for p in v if keep(p)] for k, v in want.items()}
want = {k: v for k, v in want.items() if v}
nets = {}
for blk in re.findall(r'\(\s*\n(.*?)\n\)', txt, re.S):
    lines = [l.strip() for l in blk.splitlines() if l.strip()]
    if len(lines) < 2 or not re.match(r'^[A-Za-z]+\d+-\S+', lines[1]):
        continue
    pins = {l.split()[0] for l in lines[1:] if keep(l.split()[0])}
    if pins:
        nets[lines[0]] = pins
got = {frozenset(v): k for k, v in nets.items()}
bad, ok = 0, 0
for n, pins in want.items():
    s = frozenset(pins)
    if s in got:
        ok += 1
        if got[s] != n and not got[s].startswith('$'):
            print(f'name differs: {n} is called {got[s]}')
    else:
        bad += 1
        print(f'MISSING {n} {sorted(s)}\n   found in: {({k: sorted(v) for k, v in nets.items() if v & s})}')
wantsets = {frozenset(p) for p in want.values()}
extra = {k: sorted(v) for k, v in nets.items() if frozenset(v) not in wantsets and len(v) > 1}
single = sorted(k for k, v in nets.items() if len(v) == 1 and frozenset(v) not in wantsets)
print(f'matched {ok} of {len(want)}; unexpected multi-pin nets: {extra or "none"}; unexpected single-pin nets: {single or "none"}')
sys.exit(1 if bad or extra or single else 0)
