#!/usr/bin/env python3
"""Audit the parts of a design against LCSC/JLCPCB: stock, lifecycle, basic/extended, price, package.

Inputs (any mix):
  C12345 C67890 ...             LCSC codes on the command line
  --design design.json          easyeda-wired-schematic design file (parts.<ref>.lcsc)
  --kicad-netlist net.xml       KiCad XML netlist (field "LCSC Part" / "LCSC" / "JLCPCB Part #")
  --csv bom.csv                 any BOM CSV with an LCSC column (and optionally a Designator column)
  --boards N                    number of boards to build (default 5); need = qty per board x N
Output: a markdown table on stdout, and --json FILE for the full records.
Only part numbers leave the machine (LCSC product-detail endpoint and the jlcsearch community API).
"""
import argparse, csv, json, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict

UA = {"User-Agent": "Mozilla/5.0 (part-judge)"}
CODE = re.compile(r"^C\d{3,10}$", re.I)

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def lcsc_detail(code):
    try:
        d = get(f"https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={code}")
        return d.get("result") or {}
    except Exception as e:
        return {"_error": str(e)}

def jlc_row(code):
    try:
        d = get(f"https://jlcsearch.tscircuit.com/api/search?q={urllib.parse.quote(code)}&limit=3&full=true")
        for c in d.get("components", []):
            if f"C{c.get('lcsc')}".upper() == code.upper():
                return c
    except Exception as e:
        return {"_error": str(e)}
    return {}

def collect(a):
    refs = defaultdict(list)          # code -> [refs]
    for c in a.codes:
        if CODE.match(c): refs[c.upper()].append("-")
    if a.design:
        d = json.load(open(a.design))
        for ref, p in d.get("parts", {}).items():
            if p.get("lcsc"): refs[p["lcsc"].upper()].append(ref)
    if a.kicad_netlist:
        for comp in ET.parse(a.kicad_netlist).getroot().iter("comp"):
            f = {x.get("name"): (x.text or "") for x in comp.iter("field")}
            code = f.get("LCSC Part") or f.get("LCSC") or f.get("JLCPCB Part #") or ""
            (refs[code.upper()] if CODE.match(code.strip()) else refs["(none)"]).append(comp.get("ref"))
    if a.csv:
        rows = list(csv.DictReader(open(a.csv, newline="", encoding="utf-8-sig")))
        if rows:
            kc = next((k for k in rows[0] if k and "lcsc" in k.lower()), None)
            kr = next((k for k in rows[0] if k and k.lower() in ("designator", "reference", "references", "ref")), None)
            for r in rows:
                code = (r.get(kc) or "").strip() if kc else ""
                des = [x.strip() for x in re.split(r"[,\s]+", r.get(kr) or "-") if x.strip()] if kr else ["-"]
                (refs[code.upper()] if CODE.match(code) else refs["(none)"]).extend(des)
    return refs

TINY = re.compile(r"\b(0201|01005|0402)\b|QFN|DFN|BGA|WLCSP|TSNP|XSON|SON", re.I)

def flags_for(det, jl, need):
    f = []
    cyc = (det.get("productCycle") or "").lower()
    stock = det.get("stockNumber")
    if stock is None: stock = jl.get("stock")
    if det.get("_error") and not jl: f.append("LOOKUP_FAILED")
    if not det and not jl: f.append("NOT_FOUND")
    if cyc and cyc not in ("normal", "new_product"): f.append(f"LIFECYCLE:{cyc}")
    if stock == 0: f.append("OUT_OF_STOCK")
    elif isinstance(stock, int) and stock < max(need * 20, 100): f.append("LOW_STOCK")
    if "NOT_FOUND" in f: return f, stock, ""
    if jl and jl.get("is_basic"): f.append("BASIC")
    elif jl and jl.get("is_preferred"): f.append("PREFERRED")
    else: f.append("EXTENDED")
    pkg = det.get("encapStandard") or jl.get("package") or ""
    if TINY.search(pkg): f.append("FINE_PITCH_OR_TINY")
    mb = det.get("minBuyNumber")
    pr = next((x.get("usdPrice") for x in det.get("productPriceList") or []), None) or 0
    if isinstance(mb, int) and mb > max(need, 1) * 5 and mb * pr > 5: f.append(f"MIN_BUY:{mb}")
    return f, stock, pkg

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="*")
    ap.add_argument("--design"); ap.add_argument("--kicad-netlist"); ap.add_argument("--csv")
    ap.add_argument("--boards", type=int, default=5)
    ap.add_argument("--json")
    ap.add_argument("--supplied", default="", help="refs the user buys and fits themselves, e.g. J1,U1 (not ordered from LCSC/JLC)")
    a = ap.parse_args()
    refs = collect(a)
    supplied = {x.strip() for x in a.supplied.split(",") if x.strip()}
    if a.design:                       # design.json parts may carry "supplied": "<where>"
        for ref, p in json.load(open(a.design)).get("parts", {}).items():
            if p.get("supplied"): supplied.add(ref)
    out = []
    for code, rs in sorted(refs.items(), key=lambda kv: kv[0]):
        if code == "(none)":
            out.append({"code": None, "refs": rs, "flags": ["NO_LCSC_CODE"]}); continue
        if code.startswith("C99"):   # EasyEDA private-library id, not an LCSC stock code
            out.append({"code": code, "refs": rs, "flags": ["EASYEDA_LIB_ID_NOT_LCSC"]}); continue
        det = lcsc_detail(code); time.sleep(0.4); jl = jlc_row(code); time.sleep(0.4)
        need = len([r for r in rs if r != "-"]) * a.boards or a.boards
        fl, stock, pkg = flags_for(det, jl, need)
        price = None
        for p in det.get("productPriceList") or []:
            price = p.get("usdPrice"); break
        if price is None: price = jl.get("price")
        out.append({"code": code, "refs": rs, "need": need, "mpn": det.get("productModel") or jl.get("mfr"),
                    "brand": det.get("brandNameEn"), "package": pkg, "stock": stock, "price_usd_1": price,
                    "lifecycle": det.get("productCycle"), "category": det.get("catalogName"),
                    "min_buy": det.get("minBuyNumber"), "is_basic": jl.get("is_basic"),
                    "intro": det.get("productIntroEn") or jl.get("description"),
                    "alternates": [x.get("productCode") for x in (det.get("alternatePartList") or []) if isinstance(x, dict)][:5],
                    "datasheet": det.get("pdfUrl"), "flags": fl})
    for r in out:
        if r["refs"] and all(x in supplied for x in r["refs"]):
            r["flags"] = ["SUPPLIED_BY_USER"] + [f"(lcsc: {x})" for x in r["flags"] if x not in ("BASIC", "PREFERRED", "EXTENDED")]
    bad = lambda r: "SUPPLIED_BY_USER" not in r["flags"] and any(x.startswith(("LIFECYCLE", "OUT_OF", "NOT_FOUND", "NO_LCSC", "LOOKUP", "EASYEDA_LIB")) for x in r["flags"])
    out.sort(key=lambda r: (not bad(r), "LOW_STOCK" not in r["flags"], "EXTENDED" not in r["flags"], r["code"] or ""))
    print(f"| LCSC | MPN | Package | Refs | Need | Stock | $@1 | Flags |\n|---|---|---|---|---|---|---|---|")
    for r in out:
        rs = ",".join(r["refs"][:8]) + ("…" if len(r["refs"]) > 8 else "")
        print(f"| {r['code'] or '-'} | {r.get('mpn') or ''} | {r.get('package') or ''} | {rs} | {r.get('need','')} | "
              f"{r.get('stock') if r.get('stock') is not None else '?'} | {r.get('price_usd_1') or ''} | {' '.join(r['flags'])} |")
    n_ext = sum("EXTENDED" in r["flags"] for r in out)
    n_sup = sum("SUPPLIED_BY_USER" in r["flags"] for r in out)
    print("\nStock is LCSC's own warehouse; JLCPCB assembly keeps a separate stock. A C99... id is an EasyEDA library entry: find the real Cxxxx.")
    print(f"{len(out)} unique parts, {sum(bad(r) for r in out)} blocking, {n_ext} extended (JLC loading fee each), {n_sup} supplied by the user.")
    if a.json: json.dump(out, open(a.json, "w"), indent=1, ensure_ascii=False)
    sys.exit(1 if any(bad(r) for r in out) else 0)

if __name__ == "__main__":
    main()
