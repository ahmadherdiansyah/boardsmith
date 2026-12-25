#!/usr/bin/env python3
"""Find replacement candidates on LCSC/JLCPCB, ranked for availability.

  find_alt.py --cap 470p --package 0603 [--dielectric C0G]     passives by value (parametric, reliable)
  find_alt.py --res 10k --package 0805                         (free-text search is poor at values)

  find_alt.py "26MHz TCXO" [--package 2520] [--basic] [--min-stock 500] [--must 26MHz --must ppm] [--limit 15]
Ranks: JLC basic > preferred > extended, then stock (log scale), then price. Prints the description so the
electrical fit can be judged; always confirm on the datasheet before recommending a part.
"""
import argparse, json, math, re, sys, time, urllib.parse, urllib.request

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?", default="")
    ap.add_argument("--cap"); ap.add_argument("--res"); ap.add_argument("--dielectric"); ap.add_argument("--package"); ap.add_argument("--basic", action="store_true")
    ap.add_argument("--min-stock", type=int, default=100); ap.add_argument("--must", action="append", default=[])
    ap.add_argument("--limit", type=int, default=15); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    def val(t, unit):
        m = re.fullmatch(r"([0-9.]+)\s*([pnumkKMR]?)" + unit + r"?", t.strip())
        if not m: sys.exit(f"cannot read value {t}")
        mul = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "R": 1, "": 1}[m.group(2)]
        return float(m.group(1)) * mul
    if a.cap or a.res:
        cat, key, v = ("capacitors", "capacitance", val(a.cap, "F")) if a.cap else ("resistors", "resistance", val(a.res, "[RΩ]"))
        q = {key: f"{v:.6g}"}
        if a.package: q["package"] = a.package
        url = f"https://jlcsearch.tscircuit.com/{cat}/list.json?" + urllib.parse.urlencode(q)
    else:
        url = f"https://jlcsearch.tscircuit.com/api/search?q={urllib.parse.quote(a.query)}&limit=100&full=true"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (part-judge)"})
    d, err = None, None
    for wait in (0, 3, 10):                    # jlcsearch sometimes answers 500 or an empty list under load
        if wait: time.sleep(wait)
        try:
            d = json.loads(urllib.request.urlopen(req, timeout=30).read())
            if d.get("components") or any(isinstance(v, list) and v for v in d.values()): break
        except Exception as e:
            err = e
    if d is None:
        sys.exit(f"jlcsearch unavailable ({err}); retry later or search in EasyEDA (easyeda-pro-cli search.js)")
    rows = d.get("components") or next((v for v in d.values() if isinstance(v, list)), [])
    for c in rows:
        if not c.get("description") and c.get("attributes"):
            try: c["description"] = " ".join(f"{k}={v}" for k, v in json.loads(c["attributes"]).items())
            except Exception: c["description"] = str(c["attributes"])
        if c.get("price") is None: c["price"] = c.get("price1")
    keep = []
    for c in rows:
        txt = f"{c.get('mfr','')} {c.get('package','')} {c.get('description','')}".lower()
        if a.package and a.package.lower() not in (c.get("package") or "").lower(): continue
        if a.basic and not c.get("is_basic"): continue
        if any(m.lower() not in txt for m in a.must): continue
        if a.dielectric and not any(x.lower() in txt for x in a.dielectric.replace("NP0", "C0G").split("/") + (["np0"] if "C0G" in a.dielectric.upper() else [])): continue
        if c.get("in_stock") is False: continue
        st = c.get("stock")
        if st is not None and st < a.min_stock: continue
        tier = 0 if c.get("is_basic") else 1 if c.get("is_preferred") else 2
        keep.append((tier, -math.log10((st or 0) + 1), c.get("price") or 9e9, c))
    keep.sort(key=lambda t: t[:3])
    res = [t[3] for t in keep[:a.limit]]
    if a.json: print(json.dumps(res, indent=1, ensure_ascii=False)); return
    print("| LCSC | MPN | Package | Class | Stock | $ | Description |\n|---|---|---|---|---|---|---|")
    for c in res:
        cls = "basic" if c.get("is_basic") else "preferred" if c.get("is_preferred") else "extended"
        print(f"| C{c['lcsc']} | {c.get('mfr')} | {c.get('package')} | {cls} | {c.get('stock')} | {c.get('price')} | {(c.get('description') or '')[:110]} |")
    if not res: print("no candidates: loosen --package/--must/--min-stock or rephrase the query")

if __name__ == "__main__":
    main()
