#!/usr/bin/env python3
"""Download and verify datasheets so every judgement can cite one.

  fetch_datasheet.py C470892 C2452568 --out datasheets/
  fetch_datasheet.py --audit audit.json --out datasheets/ [--only U1,Y1]    (uses part_audit.py --json output)
  fetch_datasheet.py --url https://... --mpn PE4259 --out datasheets/      (a manufacturer link you found)

A download counts only when the file starts with %PDF and its text (pdftotext) mentions the MPN or its family.
Everything else is listed under "ASK THE USER" with the link, so they can fetch it in a browser and save it
into --out under the given file name. Writes <out>/manifest.json (sha256, pages, source, status).
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept": "application/pdf,*/*"}

def lcsc(code):
    req = urllib.request.Request(f"https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={code}", headers=UA)
    r = json.loads(urllib.request.urlopen(req, timeout=30).read()).get("result") or {}
    return r.get("productModel"), r.get("brandNameEn"), r.get("pdfUrl")

def stems(mpn):
    """MPN spellings a datasheet title may use: TLV74333PDBVR -> TLV74333PDBVR, TLV74333P, TLV743."""
    m = (mpn or "").upper().replace(" ", "")
    out = [m]
    a = re.match(r"[A-Z]*\d+[A-Z]?", m)
    if a: out.append(a.group(0))
    b = re.match(r"([A-Z]*)(\d{1,3})", m)
    if b and b.group(1): out.append(b.group(1) + b.group(2))
    return [x for x in out if len(x) >= 2]

def text_of(path):
    if not shutil.which("pdftotext"): return None, None
    t = subprocess.run(["pdftotext", "-l", "3", path, "-"], capture_output=True, text=True).stdout
    info = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout if shutil.which("pdfinfo") else ""
    pages = re.search(r"Pages:\s+(\d+)", info)
    return t, int(pages.group(1)) if pages else None

def fetch(url, dest):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        f.write(r.read())
    with open(dest, "rb") as f:
        return f.read(5) == b"%PDF-"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="*"); ap.add_argument("--audit"); ap.add_argument("--only")
    ap.add_argument("--url"); ap.add_argument("--mpn"); ap.add_argument("--out", default="datasheets")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    man_p = os.path.join(a.out, "manifest.json")
    man = json.load(open(man_p)) if os.path.exists(man_p) else {}
    jobs = []                                  # (key, mpn, brand, url, refs)
    if a.url: jobs.append((a.mpn or a.url, a.mpn, None, a.url, []))
    if a.audit:
        only = set(a.only.split(",")) if a.only else None
        for r in json.load(open(a.audit)):
            if only and not (only & set(r.get("refs", []))): continue
            jobs.append((r.get("code") or r.get("mpn"), r.get("mpn"), r.get("brand"), r.get("datasheet"), r.get("refs", [])))
    for c in a.codes:
        try: mpn, brand, url = lcsc(c); time.sleep(0.4)
        except Exception as e: mpn, brand, url = None, None, None
        jobs.append((c, mpn, brand, url, []))
    ask = []
    for key, mpn, brand, url, refs in jobs:
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{brand or 'x'}-{mpn or key}").strip("-") + ".pdf"
        dest = os.path.join(a.out, name)
        rec = {"key": key, "mpn": mpn, "brand": brand, "refs": refs, "url": url, "file": name}
        if os.path.exists(dest) and man.get(key, {}).get("status") == "ok":
            print(f"have  {name}"); continue
        if os.path.exists(dest) and not man.get(key):
            rec["source"] = "already in folder (user-supplied?)"
        elif not url:
            rec["status"] = "no-url"; ask.append(rec); man[key] = rec; continue
        else:
            try:
                ok = fetch(url, dest)
            except Exception as e:
                ok = False; rec["error"] = str(e)[:120]
            if not ok:
                if os.path.exists(dest): os.remove(dest)
                rec["status"] = "download-failed"; ask.append(rec); man[key] = rec; continue
            rec["source"] = url
        t, pages = text_of(dest)
        rec["sha256"] = hashlib.sha256(open(dest, "rb").read()).hexdigest(); rec["pages"] = pages
        st = stems(mpn); flat = (t or "").upper().replace(" ", "")
        if t is None: rec["status"] = "ok-unchecked (no pdftotext)"
        elif st and not any(x in flat for x in st):
            rec["status"] = f"wrong-or-unclear (text does not mention {st[-1]})"; ask.append(rec)
        elif pages is not None and pages <= 2:
            rec["status"] = "ok-short (1-2 pages: may be a catalogue stub without full specs)"
        else: rec["status"] = "ok"
        man[key] = rec
        print(f"{rec['status']:<10} {name} ({pages} p)")
        time.sleep(0.5)
    json.dump(man, open(man_p, "w"), indent=1, ensure_ascii=False)
    if ask:
        print("\nASK THE USER to download these (open the link in a browser, or the maker's site) and save as:")
        for r in ask:
            print(f"  {r['refs'] or r['key']}: {r.get('brand') or ''} {r.get('mpn') or ''} -> {os.path.join(a.out, r['file'])}"
                  f"\n     link: {r.get('url') or '(none known: search the maker site for the MPN)'}  [{r['status']}]")
        sys.exit(2)

if __name__ == "__main__":
    main()
