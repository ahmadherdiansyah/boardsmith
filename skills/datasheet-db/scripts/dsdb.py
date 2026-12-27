#!/usr/bin/env python3
"""Datasheet database: one SQLite index of every datasheet, grouped by category, full-text searchable,
with cited facts and where each part is used.

Home: $DSDB_HOME or ~/Datasheets  (datasheets.db, files/<Category>/<Sub>/..., INDEX.md)

  dsdb.py init
  dsdb.py import-dir DIR [--sources SOURCES.md] [--project NAME]   index PDFs in place (no copy)
  dsdb.py add FILE [--mpn X --maker Y --lcsc C1 --url U --type datasheet --category "RF/Switch" --copy]
  dsdb.py fetch C470892 [C...]                       LCSC code -> download, verify, file into the library
  dsdb.py search "abs max 6 V LDO" [--category Power]     full text + part fields
  dsdb.py ask "TPS7A20 absolute maximum input voltage" [--mpn X] [--category Power] [--limit 5] [--json]
                                                    best PAGES for a question, with recorded facts of the parts it names
  dsdb.py page DOC_ID N [--png OUT.png]             read one page as text, or as a picture (tables, graphs, drawings)
  dsdb.py health                                    missing files and pages without readable text (exit 1 if any)
  dsdb.py eval QUESTIONS.json                       how often the right page comes first: [{"q":..,"file":..,"pages":[5]}]
  dsdb.py show MPN|LCSC|doc-id                      part, docs, facts, usage
  dsdb.py list [--category RF] [--unverified] [--uncategorized]
  dsdb.py set-category DOC_ID "Power/LDO"           manual override (kept by later auto runs)
  dsdb.py link DOC_ID --mpn X [--maker Y --lcsc C --package P]   (check the doc with `show DOC_ID` first)
  dsdb.py unlink DOC_ID --mpn X
  dsdb.py set-part DOC_ID --mpn X [--mpn Y] [--maker M --lcsc C]   replace the doc's part links (rechecks the text)
  dsdb.py verify DOC_ID --how text|eye|no [--note ..]   eye = checked by looking at the page (drawing-only PDFs)
  dsdb.py set-type DOC_ID "app note"                 datasheet / app note / register map / manual / schematic / drawing / compliance
  dsdb.py reverify                                    recheck unverified docs against their linked parts
  dsdb.py check DOC_ID N --value 6.5 --quote "text copied from the page" [--unit V]
                                                    is this value really on that page? exit 0 OK, 1 NO, 3 LOOK at the picture
  dsdb.py fact MPN PARAM VALUE --page N --quote "..." [--doc ID --unit V --cond "..." --cite "§6.1"] [--eye]
                                                    record a value that passes `check`; --eye = read from the picture
  dsdb.py facts [--unchecked] [--recheck]            recorded facts and whether they were checked (exit 1 if one was not)
  dsdb.py use MPN --project NAME --ref U2 [--note ...]
  dsdb.py categorize [--all]                        auto-group (skips manual ones unless --all)
  dsdb.py index                                     write INDEX.md grouped by category
  dsdb.py stats
"""
import argparse, datetime, hashlib, json, os, re, shutil, sqlite3, subprocess, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from terms_id import TERMS
import claims

HOME = os.path.expanduser(os.environ.get("DSDB_HOME", "~/Datasheets"))
DB = os.path.join(HOME, "datasheets.db")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"}

SCHEMA = """
create table if not exists docs(id integer primary key, sha256 text unique, path text, title text, doc_type text,
  maker text, doc_number text, revision text, pages integer, source_url text, category text, cat_manual integer default 0,
  verified integer default 0, notes text, added_at text);
create table if not exists parts(id integer primary key, mpn text unique, maker text, lcsc text, category text,
  package text, description text, lifecycle text);
create table if not exists part_docs(part_id integer, doc_id integer, role text default 'datasheet', primary key(part_id, doc_id));
create table if not exists facts(id integer primary key, part_id integer, doc_id integer, param text, value text, unit text,
  cond text, cite text, added_at text, page integer, quote text, checked integer default 0);
create table if not exists usage(part_id integer, project text, ref text, note text, primary key(part_id, project, ref));
create virtual table if not exists fts using fts5(text, doc_id unindexed, tokenize='porter unicode61');
create virtual table if not exists page_fts using fts5(label, text, doc_id unindexed, page unindexed, tokenize='porter unicode61');
create table if not exists page_docs(doc_id integer primary key, label text);
"""

# (category, keywords) - first match wins, so specific before general. Matched on filename + title + first pages.
RULES = [
 ("Docs/Schematic", r"\bschematic|sch_pdf|block diagram"),
 ("Docs/Register map", r"register (list|map|description)"),
 ("Docs/Application note", r"application note|\bapp(lication)?[- ]?note\b|\ban\d{2,4}\b"),
 ("Docs/Reference manual", r"reference manual|technical reference|user manual|programming manual"),
 ("Docs/Evidence", r"evidence"),
 ("Memory/Flash & RAM", r"\bflash\b|sdram|psram|eeprom|\bfram\b|w25q|is42s|nor flash|nand"),
 ("MCU/SoC & modules", r"esp32|stm32|rp2040|nrf52|\bmcu\b|microcontroller|wroom|cortex-m"),
 ("RF/Transceiver", r"transceiver|bk4819|sx126|sx127|lora|cc1101|si4463|walkie|sa818|sa518|at1846"),
 ("RF/Power amplifier", r"power amplifier|rd0\dmus|ra07|ra\d\dm|aft05|\bldmos\b|rf power (mosfet|transistor)"),
 ("RF/LNA & gain block", r"low[- ]noise amplifier|\blna\b|gain block|mmic amplifier"),
 ("RF/Switch", r"rf switch|spdt|sp3t|sp4t|pe42|pe4259|sky133|pin diode|bar64|antenna switch"),
 ("RF/Filter, balun, coupler", r"saw filter|band[- ]?pass|low[- ]?pass filter|lfcn|balun|coupler|diplexer|splitter|power divider"),
 ("RF/Detector & attenuator", r"log(arithmic)? (amp|detector)|ad8307|power detector|attenuator"),
 ("RF/Antenna & RF connector", r"antenna|\bsma\b|u\.fl|ipex|mmcx|rf connector"),
 ("Sensor/GNSS", r"gnss|\bgps\b|max-m10|neo-m|e108|ublox|u-blox"),
 ("Sensor/IMU & environment", r"accelerometer|gyroscope|\bimu\b|bmi\d{3}|bme\d{3}|magnetometer|humidity sensor|pressure sensor"),
 ("Power/Charger & battery", r"charger|charging|battery management|battery protection|fuel gauge|max1704|cw2015|bq2\d|tp4056|ip5\d|hy2120|dw01|ip23\d\d|ip53\d\d"),
 ("Power/LDO", r"\bldo\b|low[- ]dropout|linear regulator|me6211|tlv7|ap2112"),
 ("Power/DC-DC", r"buck|boost|dc[- ]dc|step[- ]down|step[- ]up|switching regulator|synchronous (buck|step)|tlv625|tps5\d|tps6"),
 ("Power/Supervisor & reset", r"supervisor|watchdog|reset ic|voltage detector|voltage monitor"),
 ("Power/Load switch & protection", r"load switch|efuse|ideal diode|power switch|tps229|overvoltage|reverse polarity"),
 ("Protection/TVS & ESD", r"\btvs\b|esd protection|transient voltage|smaj|smbj|pesd|fuse|ptc"),
 ("Audio/Amplifier & codec", r"audio (power )?amplifier|headphone|class[- ]?ab?\b|class[- ]d|lm48\d\d|codec|pam8\d|es8\d|max9\d|tlv320|speaker driver|microphone"),
 ("Analog/Op-amp & comparator", r"op[- ]?amp|operational amplifier|comparator|current[- ]sense amplifier|\bina\d{3}"),
 ("Analog/Switch & mux", r"analog switch|multiplexer|\bmux\b|tmux|74hc4\d"),
 ("Analog/Data converter", r"\badc\b|\bdac\b|analog-to-digital|digital-to-analog"),
 ("Interface/IO expander & keypad", r"i/?o expander|keypad|tca\d|pcf857|aw95"),
 ("Interface/Level shift & logic", r"level (shift|translat)|logic gate|inverter|buffer|74lvc|74hc|sn74"),
 ("Interface/USB & UART bridge", r"\busb\b|uart bridge|ch340|cp210|ft232"),
 ("Display & UI/Display", r"display|lcd|oled|tft|st7789|ili9|ssd1"),
 ("Display & UI/LED & driver", r"led driver|pt4115|\bleds?\b|kt 0603|chip led"),
 ("Discrete/MOSFET", r"mosfet|\bao\d{4}|\bsi23\d|2n7002|field[- ]effect"),
 ("Discrete/BJT", r"\bbjt\b|bipolar|npn|pnp|bc84\d|bc85\d|mmbt"),
 ("Discrete/Diode", r"schottky|rectifier|zener|\bdiode\b|bat54|ss34|1n4148"),
 ("Passive/Crystal & oscillator", r"crystal|oscillator|tcxo|xtal|\bppm\b"),
 ("Passive/Inductor & ferrite", r"inductor|ferrite|bead|choke|coilcraft|lqw|swpa|blm\d|pspm"),
 ("Passive/Capacitor", r"capacitor|mlcc|tantalum|electrolytic|\bc0g\b|\bx7r\b"),
 ("Passive/Resistor", r"resistor|potentiometer|thick film|thin film|\brtt\d|ptfr|\brc\d{4}"),
 ("Electromechanical/Connector", r"connector|header|socket|receptacle|jack|terminal|fpc|ffc|wire to board|type c|usb c|micro ?sd|battery holder|coin cell"),
 ("Electromechanical/Switch & button", r"tactile|push ?button|encoder|slide switch|toggle switch|dip switch|skrw"),
 ("Electromechanical/Audio transducer", r"speaker|buzzer|transducer"),
]

def now(): return datetime.datetime.now().isoformat(timespec="seconds")
def con():
    os.makedirs(HOME, exist_ok=True)
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; c.executescript(SCHEMA)
    have = {r["name"] for r in c.execute("pragma table_info(facts)")}
    for k, t in (("page", "integer"), ("quote", "text"), ("checked", "integer default 0")):     # a library from before the check
        if k not in have: c.execute(f"alter table facts add column {k} {t}")
    return c
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def pdftext(path, last=None):
    args = ["pdftotext", "-q", "-enc", "UTF-8"] + (["-l", str(last)] if last else []) + [path, "-"]
    try: return subprocess.run(args, capture_output=True, text=True, timeout=120).stdout
    except Exception: return ""
def pdfinfo(path):
    try: out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=30).stdout
    except Exception: return {}
    return {k.strip(): v.strip() for k, v in (l.split(":", 1) for l in out.splitlines() if ":" in l)}

DOC_ONLY_IN_NAME = {"Docs/Schematic", "Docs/Evidence"}

def classify(name, text, hint=""):
    """Score each category: a hit in the file name/title or hint counts 5, in the first page 1.
    The first page is where a datasheet says what the part is; later pages mention everything."""
    head = re.sub(r"[_\-]+", " ", f"{name} {hint}").lower()
    fname = re.sub(r"[_\-]+", " ", name).lower()
    page1 = (text.split("\f", 1)[0] if text else "")[:3000].lower()
    best, score = None, 0
    for i, (cat, rx) in enumerate(RULES):
        s = (20 if cat in DOC_ONLY_IN_NAME else 5) * len(re.findall(rx, fname if cat in DOC_ONLY_IN_NAME else head))
        if cat not in DOC_ONLY_IN_NAME:      # the title block says what the part is; the rest only hints
            s += 3 * min(len(re.findall(rx, page1[:500])), 2) + min(len(re.findall(rx, page1[500:])), 2)
        if s > score: best, score = cat, s       # ties keep the earlier (more specific) rule
    return best

def doc_type(name, text):
    c = classify(name, text) or ""
    return {"Docs/Schematic": "schematic", "Docs/Register map": "register map", "Docs/Application note": "app note",
            "Docs/Reference manual": "manual", "Docs/Evidence": "evidence"}.get(c, "datasheet")

def parse_sources(path):
    """SOURCES.md rows: | [file.pdf](file.pdf) | source ... | ... -> {filename: (row text, first url)}"""
    out = {}
    if not path or not os.path.exists(path): return out
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\|\s*\[([^\]]+\.pdf)\]\(([^)]+)\)\s*\|(.*)", line)
        if m:
            urls = re.findall(r"\((https?://[^)\s]+)\)", m.group(3))
            out[os.path.basename(m.group(2))] = (re.sub(r"\s+", " ", m.group(3))[:600], urls[0] if urls else None)
    return out

def add_file(c, path, mpn=None, maker=None, lcsc=None, url=None, dtype=None, category=None, notes=None, project=None, verified=None):
    path = os.path.abspath(path)
    h = sha(path)
    row = c.execute("select id from docs where sha256=?", (h,)).fetchone()
    info = pdfinfo(path)
    text = pdftext(path)
    first = text[:20000]
    title = (info.get("Title") or "").strip() or os.path.splitext(os.path.basename(path))[0]
    cat = category or classify(os.path.basename(path), first, (notes or "") + " " + (mpn or ""))
    if row:
        did = row["id"]
        c.execute("update docs set path=coalesce(path,?), source_url=coalesce(source_url,?), notes=coalesce(notes,?) where id=?",
                  (path, url, notes, did))
    else:
        ver = verified if verified is not None else int(bool(mpn and text_names(text, mpn)))
        cur = c.execute("insert into docs(sha256,path,title,doc_type,maker,pages,source_url,category,cat_manual,verified,notes,added_at)"
                        " values(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (h, path, title[:200], dtype or doc_type(os.path.basename(path), first), maker,
                         int(info.get("Pages", "0") or 0), url, cat, int(bool(category)), ver, notes, now()))
        did = cur.lastrowid
        c.execute("insert into fts(text, doc_id) values(?,?)", (text, did))
    if mpn:
        pid = upsert_part(c, mpn, maker, lcsc, category=cat)
        c.execute("insert or ignore into part_docs(part_id, doc_id) values(?,?)", (pid, did))
        if project: pass
    return did

def upsert_part(c, mpn, maker=None, lcsc=None, category=None, package=None, description=None, lifecycle=None):
    r = c.execute("select id from parts where mpn=?", (mpn,)).fetchone()
    if r:
        c.execute("update parts set maker=coalesce(maker,?), lcsc=coalesce(lcsc,?), category=coalesce(category,?),"
                  " package=coalesce(package,?), description=coalesce(description,?), lifecycle=coalesce(?,lifecycle) where id=?",
                  (maker, lcsc, category, package, description, lifecycle, r["id"]))
        return r["id"]
    return c.execute("insert into parts(mpn,maker,lcsc,category,package,description,lifecycle) values(?,?,?,?,?,?,?)",
                     (mpn, maker, lcsc, category, package, description, lifecycle)).lastrowid

def guess_mpn(fname, note):
    stem = os.path.splitext(fname)[0]
    if re.fullmatch(r"[0-9a-f]{32}|C\d+", stem):          # hashed or LCSC-code names: take from the SOURCES row
        m = re.search(r"`([A-Z0-9][A-Z0-9.\-_/+]{3,})`", note or "") or re.search(r"\b([A-Z]{2,}[0-9][A-Z0-9\-]{2,})\b", note or "")
        return m.group(1) if m else None
    parts = stem.split("-", 1)
    return parts[1] if len(parts) == 2 and parts[0][:1].isupper() and not parts[0][-1:].isdigit() else stem

def mpn_from_text(text):
    head = (text or "")[:1500]
    m = re.search(r"\b([A-Z]{2,}[0-9]{2,}[A-Z0-9]*)\b", head)
    return m.group(1) if m else None

def cmd_import(c, a):
    src = parse_sources(a.sources or os.path.join(a.dir, "SOURCES.md"))
    n = 0
    for root, _, files in os.walk(a.dir):
        for f in sorted(files):
            if not f.lower().endswith(".pdf"): continue
            note, url = src.get(f, (None, None))
            maker = f.split("-", 1)[0] if "-" in f and f[0].isupper() and not re.match(r"[0-9a-f]{32}", f) else None
            mpn = guess_mpn(f, note)
            if not mpn: mpn = mpn_from_text(pdftext(os.path.join(root, f), 1))
            add_file(c, os.path.join(root, f), mpn=mpn, maker=maker, url=url, notes=note)
            n += 1
            if n % 25 == 0: c.commit(); print(f"  {n} files", flush=True)
    c.commit(); print(f"indexed {n} PDFs from {a.dir}")

def lcsc_detail(code):
    req = urllib.request.Request(f"https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={code}", headers=UA)
    return json.loads(urllib.request.urlopen(req, timeout=30).read()).get("result") or {}

def cmd_fetch(c, a):
    ask = []
    for code in a.codes:
        r = lcsc_detail(code); time.sleep(0.4)
        mpn, maker, url = r.get("productModel"), r.get("brandNameEn"), r.get("pdfUrl")
        cat_hint = f"{r.get('parentCatalogName','')} {r.get('catalogName','')} {r.get('productIntroEn','')}"
        if not url: ask.append((code, mpn, maker, None, "no datasheet link at LCSC")); continue
        tmp = os.path.join(HOME, ".tmp.pdf")
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
            open(tmp, "wb").write(data)
        except Exception as e:
            ask.append((code, mpn, maker, url, str(e)[:80])); continue
        if not data.startswith(b"%PDF-"): ask.append((code, mpn, maker, url, "not a PDF")); continue
        text = pdftext(tmp, 3)
        cat = classify(mpn or "", text, cat_hint) or "Uncategorized"
        dest_dir = os.path.join(HOME, "files", *cat.split("/"))
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, re.sub(r"[^A-Za-z0-9._-]+", "-", f"{maker or 'x'}-{mpn or code}").strip("-") + ".pdf")
        shutil.move(tmp, dest)
        did = add_file(c, dest, mpn=mpn, maker=maker, lcsc=code, url=url, category=None)
        c.execute("update docs set category=? where id=? and cat_manual=0", (cat, did))
        upsert_part(c, mpn, maker, code, cat, r.get("encapStandard"), r.get("productIntroEn"), r.get("productCycle"))
        v = c.execute("select verified, category from docs where id=?", (did,)).fetchone()
        print(f"doc {did}: {maker} {mpn} -> {cat}  verified={v['verified']}")
        if not v["verified"]: ask.append((code, mpn, maker, url, "text does not name the part: check it"))
    c.commit()
    if ask:
        print("\nASK THE USER for these (download in a browser, then: dsdb.py add FILE --mpn ... --lcsc ...):")
        for code, mpn, maker, url, why in ask: print(f"  {code} {maker or ''} {mpn or ''}: {url or 'search the maker site'}  [{why}]")
        sys.exit(2)

def stems(mpn):
    """Spellings a datasheet may use for an MPN: TLV74333PDBVR -> TLV74333PDBVR, TLV74333P, TLV743; series names too."""
    m = re.sub(r"[\s+]", "", (mpn or "").upper())
    out = {m}
    for rx in (r"[A-Z]*\d+[A-Z]?", r"[A-Z]+\d{1,3}", r"[A-Z]{2,}\d*-?[A-Z0-9]{2,4}", r"[A-Z]{3,}"):
        a = re.match(rx, m)
        if a and len(a.group(0)) >= 3: out.add(a.group(0))
    return [x for x in out if len(x) >= 3]

def text_names(text, mpn):
    flat = re.sub(r"[\s\-_]", "", (text or "")[:200000].upper())
    return any(re.sub(r"[\-_]", "", x) in flat for x in stems(mpn))

def drop_orphans(c):
    c.execute("delete from parts where id not in (select part_id from part_docs) and id not in (select part_id from facts)"
              " and id not in (select part_id from usage)")

def find_part(c, key):
    return c.execute("select * from parts where mpn=? or lcsc=? or mpn like ?", (key, key.upper(), key + "%")).fetchone()

def cmd_show(c, a):
    p = c.execute("select * from parts where mpn=? or lcsc=?", (a.key, a.key.upper())).fetchone()
    if not p:
        many = c.execute("select * from parts where mpn like ? or mpn like ?", (a.key + "%", "%" + a.key + "%")).fetchall()
        if len(many) > 1:
            print(f"{len(many)} parts match {a.key}: " + ", ".join(m["mpn"] for m in many[:20]) + "  (show one by exact MPN)")
        p = many[0] if many else None
    docs = []
    if p:
        print(f"{p['mpn']}  maker={p['maker']} lcsc={p['lcsc']} category={p['category']} package={p['package']} lifecycle={p['lifecycle']}")
        docs = c.execute("select d.* from docs d join part_docs pd on pd.doc_id=d.id where pd.part_id=?", (p["id"],)).fetchall()
        for f in c.execute("select * from facts where part_id=?", (p["id"],)): print("  " + fact_line(p["mpn"], f))
        for u in c.execute("select * from usage where part_id=?", (p["id"],)):
            print(f"  used in {u['project']} {u['ref']} {u['note'] or ''}")
    elif a.key.isdigit():
        docs = c.execute("select * from docs where id=?", (int(a.key),)).fetchall()
    for d in docs:
        print(f"  doc {d['id']} [{d['category']}] {d['doc_type']} {d['pages']}p verified={d['verified']} {d['path']}")
        if d["source_url"]: print(f"      source {d['source_url']}")
    if not p and not docs: print("not found"); sys.exit(1)

def cmd_search(c, a):
    q = " ".join(f'"{w}"' if re.search(r"\W", w) else w for w in a.query.split())
    sql = ("select d.id, d.category, d.title, d.path, snippet(fts, 0, '[', ']', ' … ', 12) s from fts join docs d on d.id=fts.doc_id"
           " where fts match ?" + (" and d.category like ?" if a.category else "") + " order by rank limit ?")
    args = [q] + ([a.category + "%"] if a.category else []) + [a.limit]
    for r in c.execute(sql, args):
        print(f"doc {r['id']} [{r['category']}] {os.path.basename(r['path'])}\n    {r['s'].replace(chr(10), ' ')}")
    for p in c.execute("select * from parts where mpn like ? or description like ?", (f"%{a.query}%", f"%{a.query}%")):
        print(f"part {p['mpn']} [{p['category']}] {p['lcsc'] or ''} {p['description'] or ''}")

# Words that carry no meaning in a question, English and Indonesian.
STOP = set("""a an and are as at be by can could do does for from give how i in is it its many me much of on or show tell that the
 this to use used what when where which who why will with ada adalah agar apa apakah atau bagaimana berapa bisa cara dan dari
 dengan di dimana ini itu jika kalau kapan ke kenapa mana mengapa oleh pada saat sampai sebelum untuk yang""".split())
LONGEST = max(map(len, TERMS))
LOW_TEXT = claims.LOW_TEXT

def sync_pages(c):
    """Bring the page index up to date with docs, their file names and their part names. Quick when nothing changed."""
    want = {r["id"]: f"{os.path.basename(r['path'] or '')} {r['mpns'] or ''}".strip() for r in c.execute(
        "select d.id, d.path, group_concat(p.mpn, ' ') mpns from docs d left join part_docs pd on pd.doc_id=d.id"
        " left join parts p on p.id=pd.part_id group by d.id")}
    have = {r["doc_id"]: r["label"] for r in c.execute("select doc_id, label from page_docs")}
    old = [i for i in have if have[i] != want.get(i)]
    new = [i for i in want if have.get(i) != want[i]]
    if not old and not new: return
    if old:
        marks = ",".join("?" * len(old))
        c.execute(f"delete from page_fts where doc_id in ({marks})", old); c.execute(f"delete from page_docs where doc_id in ({marks})", old)
    for i in new:
        t = c.execute("select text from fts where doc_id=?", (i,)).fetchone()
        for n, page in enumerate((t["text"] if t else "").split("\f"), 1):       # skipped pages keep their number
            if len(page.strip()) >= LOW_TEXT: c.execute("insert into page_fts(label, text, doc_id, page) values(?,?,?,?)", (want[i], page, i, n))
        c.execute("insert into page_docs values(?,?)", (i, want[i]))
    c.commit()

def words(q):
    """Words to search for. Indonesian terms become the English ones that datasheets use; other words stay as they are."""
    ws, out, i = re.findall(r"\w+", q), [], 0
    low = [w.lower() for w in ws]; bare = [re.sub(r"(?<=\w{3})(nya|kah)$", "", w) for w in low]
    while i < len(ws):
        n = next((n for n in range(min(LONGEST, len(ws) - i), 0, -1) if tuple(low[i:i + n]) in TERMS or tuple(bare[i:i + n]) in TERMS), 0)
        if n: out += re.findall(r"\w+", " ".join(TERMS.get(tuple(low[i:i + n])) or TERMS[tuple(bare[i:i + n])]))
        elif low[i] not in STOP: out.append(ws[i])
        i += n or 1
    return list(dict.fromkeys(out))

def part_words(q):
    """Words that look like a part number: letters and digits, 4 characters or more."""
    ws = [w.strip("-.").upper() for w in re.findall(r"[\w\-.]+", q)]
    return [w for w in ws if len(w) >= 4 and re.search(r"[A-Z]", w) and re.search(r"\d", w)]

def named_parts(c, q):
    """Parts the question names: 'TPS7A20' names TPS7A2033PDBVR."""
    out = {}
    for w in part_words(q):
        x = re.sub(r"([!_%])", r"!\1", w) + "%"        # the name may be filed with its maker in front: muRata-LQW2BASR47J00L
        for p in c.execute("select * from parts where upper(mpn) like ? escape '!' or upper(mpn) like ? escape '!'", (x, "%-" + x)): out[p["id"]] = p
    return list(out.values())

def rank_pages(c, q, mpn=None, category=None, limit=5, marks=("[", "]")):
    """Best pages for a question by keyword (BM25). Another retriever can be added here and measured with `eval`.
    When the question names a part, pages of that part's documents come first: the same table of a neighbour part is a wrong answer."""
    w = words(q)
    if not w: return []
    own = set()
    for p in named_parts(c, q): own |= {r[0] for r in c.execute("select doc_id from part_docs where part_id=?", (p["id"],))}
    for x in part_words(q):         # a sheet for several parts (SX1261/2) says so on its first page
        own |= {r[0] for r in c.execute("select doc_id from page_fts where page_fts match ? and page=1", (f'text : "{x}"',))}
    own = sorted(own)
    sql = ("select f.doc_id, f.page, f.text, d.path, d.category, d.verified, snippet(page_fts, 1, ?, ?, ' … ', 28) s"
           " from page_fts f join docs d on d.id=f.doc_id where page_fts match ?")
    args = [*marks, " OR ".join(f'"{x}"' for x in w)]
    if category: sql += " and d.category like ?"; args.append(category + "%")
    if mpn:
        sql += " and f.doc_id in (select pd.doc_id from part_docs pd join parts p on p.id=pd.part_id where upper(p.mpn) like ?)"
        args.append(mpn.upper() + "%")
    first = f"f.doc_id in ({','.join('?' * len(own))}) desc, " if own else ""
    return c.execute(sql + f" order by {first}bm25(page_fts) limit ?", args + own + [limit]).fetchall()

def split_pages(text):
    p = (text or "").split("\f")
    return p[:-1] if len(p) > 1 and not p[-1].strip() else p       # pdftotext ends every page with a form feed

def page_texts(c, doc_id):
    t = c.execute("select text from fts where doc_id=?", (doc_id,)).fetchone()
    return split_pages(t["text"] if t else "")

HOW = {0: "not checked", 1: "checked", 2: "read from the picture"}

def fact_line(mpn, f):
    return (f"fact {mpn} {f['param']} = {f['value']} {f['unit'] or ''}".rstrip() + (f" [{f['cond']}]" if f["cond"] else "")
            + f" ({f['cite']}; {HOW[f['checked'] or 0]}{', doc ' + str(f['doc_id']) if f['doc_id'] else ''})")

SHORT = {"abs": "absolute", "max": "maximum", "min": "minimum", "typ": "typical", "temp": "temperature", "op": "operating", "rec": "recommended",
         "vin": "input voltage", "vout": "output voltage", "vdd": "supply voltage", "vcc": "supply voltage", "vs": "supply voltage", "iq": "quiescent current",
         "iout": "output current", "tj": "junction temperature", "ta": "ambient temperature", "tstg": "storage temperature"}
FILL = {"rating", "ratings", "value", "limit", "limits", "range", "datasheet"}

def meaning(ws):
    return {re.sub(r"s$", "", x) for w in ws for x in SHORT.get(w.lower(), w.lower()).split() if x not in FILL}

def fit(asked, f):
    """2 = the fact is what was asked, 1 = related, 0 = something else. `asked` is meaning() of the question without part names."""
    has = meaning(re.findall(r"\w+", f["param"] or "")); both = asked & has
    return 2 if has and has == asked else 1 if len(both) >= 2 or (both and both == has) else 0

def cmd_ask(c, a):
    q = " ".join(a.query); sync_pages(c)
    rows = rank_pages(c, q, a.mpn, a.category, a.limit); facts, notes, more, sure = [], [], [], False
    names = {w.lower() for x in part_words(q) for w in re.findall(r"\w+", x)}
    asked = meaning(w for w in words(q) if w.lower() not in names)
    for p in named_parts(c, q + " " + (a.mpn or "")):
        n = 0
        for f in c.execute("select * from facts where part_id=? order by id", (p["id"],)):
            k = fit(asked, f)
            if not k: n += 1; continue
            sure |= k == 2 and bool(f["checked"])
            facts.append((k, p["mpn"], f))
        if n: more.append(f"{n} more facts of {p['mpn']}: show {p['mpn']}")
        for d in c.execute("select d.id, d.path from docs d join part_docs pd on pd.doc_id=d.id where pd.part_id=?", (p["id"],)):
            t = page_texts(c, d["id"]); low = sum(len(x.strip()) < LOW_TEXT for x in t)
            if low * 2 > len(t):
                notes.append(f"{p['mpn']}: doc {d['id']} {os.path.basename(d['path'])} has no readable text on {low} of {len(t)} pages; look at them with: page {d['id']} N --png OUT.png")
    if a.json:
        print(json.dumps({"question": q, "facts": [{"mpn": m, **{k: f[k] for k in ("param", "value", "unit", "cond", "cite", "doc_id", "page", "checked")}} for _, m, f in facts], "notes": notes, "pages": [
            {"doc": r["doc_id"], "page": r["page"], "file": r["path"], "category": r["category"], "verified": r["verified"], "text": r["text"]} for r in rows]}, ensure_ascii=False))
    else:
        for _, m, f in sorted(facts, key=lambda x: -x[0]): print(fact_line(m, f))
        for x in more: print(x)
        if sure:            # answered: name the pages only, their text is not needed
            print("Quote a checked fact with its file and page. Other pages: " + ", ".join(f"doc {r['doc_id']} p.{r['page']}" for r in rows))
            return
        for r in rows: print(f"doc {r['doc_id']} p.{r['page']} [{r['category']}] {os.path.basename(r['path'])}\n    {' '.join(r['s'].split())}")
        for n in notes: print("note:", n)
        if rows: print("Leads, not answers: read the page before quoting it (page DOC N, or --png for a table or a graph).")
        else: print("Nothing found. Try the datasheet's own English terms, or add the datasheet.")
    if not rows and not facts and not a.json: sys.exit(1)

def verdict(c, doc, page, value, quote, unit):
    d = c.execute("select path, pages from docs where id=?", (doc,)).fetchone()
    if not d: return claims.NO, f"no doc {doc}", ""
    t = page_texts(c, doc); t += [""] * ((d["pages"] or 0) - len(t))
    rows = page_rows(d["path"], page) if 1 <= page <= len(t) else ""
    return *claims.judge(t, page, value, quote, unit, rows), os.path.basename(d["path"] or "")

CODE = {claims.OK: 0, claims.NO: 1, claims.LOOK: 3}

def cmd_check(c, a):
    say, why, name = verdict(c, a.doc_id, a.page, a.value, a.quote, a.unit)
    print(f"{say}: {why}" + (f" ({name} p.{a.page})" if name else "")); sys.exit(CODE[say])

def cmd_fact(c, a):
    p = find_part(c, a.mpn) or sys.exit(f"unknown part {a.mpn}: link a datasheet first")
    docs = [r[0] for r in c.execute("select doc_id from part_docs where part_id=? order by doc_id", (p["id"],))]
    if a.doc is None and len(docs) != 1: sys.exit(f"{p['mpn']} has {len(docs)} documents ({', '.join(map(str, docs))}): name one with --doc")
    doc = a.doc or docs[0]
    if doc not in docs: print(f"NO: doc {doc} is not a document of {p['mpn']}; link it first if it covers this part"); sys.exit(1)
    if not a.quote and not a.eye: sys.exit("copy the row with --quote, or use --eye for a value read from the page's picture")
    if a.quote: say, why, name = verdict(c, doc, a.page, a.value, a.quote, a.unit)
    else:
        d = c.execute("select path, pages from docs where id=?", (doc,)).fetchone()
        name = os.path.basename(d["path"]); say, why = (claims.LOOK, "") if a.value.strip() and 1 <= a.page <= (d["pages"] or 0) else (claims.NO, "no value, or no such page")
    if say == claims.NO or (say == claims.LOOK and not a.eye):
        print(f"{say}: {why} ({name} p.{a.page}). Not recorded." + (" After looking (page DOC N --png), add --eye." if say == claims.LOOK else "")); sys.exit(CODE[say])
    how = 1 if say == claims.OK else 2
    c.execute("delete from facts where part_id=? and lower(param)=lower(?) and coalesce(cond,'')=coalesce(?,'')", (p["id"], a.param, a.cond))
    c.execute("insert into facts(part_id,doc_id,param,value,unit,cond,cite,added_at,page,quote,checked) values(?,?,?,?,?,?,?,?,?,?,?)",
              (p["id"], doc, a.param, a.value, a.unit, a.cond, f"{name} p.{a.page}" + (f", {a.cite}" if a.cite else ""), now(), a.page, a.quote, how)); c.commit()
    print(f"recorded, {HOW[how]}: {p['mpn']} {a.param} = {a.value} {a.unit or ''} ({name} p.{a.page})" + (f"\n{why}" if how == 1 else ""))

def cmd_facts(c, a):
    if a.recheck:
        for f in c.execute("select * from facts where page is not null and quote is not null and checked<>2").fetchall():
            say, why, _ = verdict(c, f["doc_id"], f["page"], f["value"], f["quote"], f["unit"])
            c.execute("update facts set checked=? where id=?", (int(say == claims.OK), f["id"]))
            if say != claims.OK: print(f"{say}: {why}")
        c.commit()
    left = 0
    for f in c.execute("select f.*, p.mpn from facts f join parts p on p.id=f.part_id order by p.mpn, f.id").fetchall():
        left += not f["checked"]
        if not f["checked"] or not a.unchecked: print(fact_line(f["mpn"], f))
    print(f"{left} facts not checked" if left else "every fact is checked"); sys.exit(bool(left))

def tidy(text):
    """Page text for reading: gaps between columns cut to three spaces, at most one empty line."""
    ls = [re.sub(r" {3,}", "   ", x).strip() for x in (text or "").replace("\f", "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(ls)).strip()

def page_rows(path, n):
    """The page read row by row, so that a table keeps a parameter and its value on one line. '' without pdftotext."""
    try: return tidy(subprocess.run(["pdftotext", "-q", "-layout", "-enc", "UTF-8", "-f", str(n), "-l", str(n), path, "-"], capture_output=True, text=True, timeout=30).stdout)
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError): return ""

def cmd_page(c, a):
    d = c.execute("select path, pages from docs where id=?", (a.doc_id,)).fetchone() or sys.exit(f"no doc {a.doc_id}")
    t = page_texts(c, a.doc_id); n = max(len(t), d["pages"] or 0)
    if not 1 <= a.page <= n: sys.exit(f"{os.path.basename(d['path'])} has {n} pages")
    if a.png:
        out = os.path.abspath(os.path.expanduser(a.png)); out = out[:-4] if out.lower().endswith(".png") else out
        try: subprocess.run(["pdftoppm", "-f", str(a.page), "-l", str(a.page), "-r", "130", "-png", "-singlefile", d["path"], out], check=True)
        except (OSError, subprocess.CalledProcessError) as e: sys.exit(f"cannot draw the page: {e}")
        print(out + ".png"); return
    x = page_rows(d["path"], a.page) or (t[a.page - 1].strip() if a.page <= len(t) else "")
    print(f"{d['path']} p.{a.page}\n\n" + (x or "(no text on this page: look at it with --png)"))

def cmd_health(c, a):
    bad = 0
    for d in c.execute("select id, path from docs order by id").fetchall():
        t = page_texts(c, d["id"]); low = [i for i, x in enumerate(t, 1) if len(x.strip()) < LOW_TEXT]; say = []
        if not os.path.exists(d["path"] or ""): say.append("file is missing")
        if len(low) == len(t): say.append("no text on any page (scan or drawing): ask cannot find it")
        elif len(low) * 2 > len(t): say.append(f"no text on {len(low)} of {len(t)} pages")
        if say: bad += 1; print(f"doc {d['id']} {os.path.basename(d['path'] or '')}: {'; '.join(say)}")
    print(f"{bad} documents need a look" if bad else "all files present and readable"); sys.exit(bool(bad))

def cmd_eval(c, a):
    sync_pages(c); qs = json.load(open(a.file, encoding="utf-8")); ranks = []
    names = {os.path.basename(r["path"]) for r in c.execute("select path from docs")}
    lost = sorted({q["file"] for q in qs} - names)
    if lost: sys.exit("not in the library: " + ", ".join(lost))
    for q in qs:
        rows = rank_pages(c, q["q"], limit=20)
        k = next((i for i, r in enumerate(rows, 1) if os.path.basename(r["path"]) == q["file"] and r["page"] in q["pages"]), None)
        ranks.append(k)
        if k is None or k > 5: print(f"miss (rank {k or 'over 20'}): {q['q']}  -> {q['file']} p.{q['pages']}")
        elif k > 1 and a.verbose: print(f"rank {k}: {q['q']}")
    print("right page: " + ", ".join(f"{t} {sum(1 for k in ranks if k and k <= n)}/{len(ranks)}" for t, n in (("first", 1), ("top 3", 3), ("top 5", 5))))

def cmd_list(c, a):
    sql = "select * from docs where 1=1"; args = []
    if a.category: sql += " and category like ?"; args.append(a.category + "%")
    if a.unverified: sql += " and verified=0"
    if a.uncategorized: sql += " and category is null"
    for d in c.execute(sql + " order by category, title", args):
        print(f"{d['id']:>4} [{d['category'] or '-'}] {d['doc_type']:<10} {d['pages'] or '?':>3}p v{d['verified']} {os.path.basename(d['path'])}")

def cmd_categorize(c, a):
    n = 0
    for d in c.execute("select d.id, d.path, d.notes, d.cat_manual, f.text from docs d join fts f on f.doc_id=d.id").fetchall():
        if d["cat_manual"] and not a.all: continue
        cat = classify(os.path.basename(d["path"] or ""), d["text"] or "", d["notes"] or "")
        c.execute("update docs set category=?, doc_type=? where id=?", (cat, doc_type(os.path.basename(d["path"] or ""), d["text"] or ""), d["id"])); n += 1
    c.execute("update parts set category=(select d.category from docs d join part_docs pd on pd.doc_id=d.id where pd.part_id=parts.id limit 1)")
    c.commit(); print(f"categorized {n} docs")

def cmd_index(c, a):
    rows = c.execute("select d.*, group_concat(p.mpn, ', ') mpns from docs d left join part_docs pd on pd.doc_id=d.id"
                     " left join parts p on p.id=pd.part_id group by d.id order by coalesce(d.category,'~'), d.title").fetchall()
    out = [f"# Datasheet library\n\n{len(rows)} documents. Generated {now()} by dsdb.py; do not edit by hand.\n"]
    cur = None
    for d in rows:
        cat = d["category"] or "Uncategorized"
        if cat != cur:
            out.append(f"\n## {cat}\n\n| Doc | Part(s) | Type | Pages | Verified | File |\n|---|---|---|---|---|---|"); cur = cat
        out.append(f"| {d['id']} | {d['mpns'] or ''} | {d['doc_type']} | {d['pages'] or ''} | {['no', 'yes', 'by eye'][d['verified'] or 0]} | "
                   f"[{os.path.basename(d['path'])}]({d['path'].replace(' ', '%20')}) |")
    open(os.path.join(HOME, "INDEX.md"), "w").write("\n".join(out) + "\n"); print(os.path.join(HOME, "INDEX.md"))

def main(argv=None):
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init"); sp.add_parser("stats"); sp.add_parser("index")
    p = sp.add_parser("import-dir"); p.add_argument("dir"); p.add_argument("--sources"); p.add_argument("--project")
    p = sp.add_parser("add"); p.add_argument("file")
    for k in ("mpn", "maker", "lcsc", "url", "type", "category", "notes"): p.add_argument("--" + k)
    p.add_argument("--copy", action="store_true")
    p = sp.add_parser("fetch"); p.add_argument("codes", nargs="+")
    p = sp.add_parser("search"); p.add_argument("query"); p.add_argument("--category"); p.add_argument("--limit", type=int, default=10)
    p = sp.add_parser("ask"); p.add_argument("query", nargs="+"); p.add_argument("--mpn"); p.add_argument("--category")
    p.add_argument("--limit", type=int, default=5); p.add_argument("--json", action="store_true")
    p = sp.add_parser("page"); p.add_argument("doc_id", type=int); p.add_argument("page", type=int); p.add_argument("--png")
    sp.add_parser("health")
    p = sp.add_parser("eval"); p.add_argument("file"); p.add_argument("--verbose", action="store_true")
    p = sp.add_parser("show"); p.add_argument("key")
    p = sp.add_parser("list"); p.add_argument("--category"); p.add_argument("--unverified", action="store_true"); p.add_argument("--uncategorized", action="store_true")
    p = sp.add_parser("set-category"); p.add_argument("doc_id", type=int); p.add_argument("category")
    p = sp.add_parser("link"); p.add_argument("doc_id", type=int); p.add_argument("--mpn", required=True)
    for k in ("maker", "lcsc", "package"): p.add_argument("--" + k)
    p = sp.add_parser("set-part"); p.add_argument("doc_id", type=int); p.add_argument("--mpn", required=True, action="append")
    p.add_argument("--maker"); p.add_argument("--lcsc")
    p = sp.add_parser("verify"); p.add_argument("doc_id", type=int); p.add_argument("--how", choices=["text", "eye", "no"], required=True)
    p.add_argument("--note")
    p = sp.add_parser("set-type"); p.add_argument("doc_id", type=int); p.add_argument("type")
    sp.add_parser("reverify")
    p = sp.add_parser("unlink"); p.add_argument("doc_id", type=int); p.add_argument("--mpn", required=True)
    p = sp.add_parser("fact"); p.add_argument("mpn"); p.add_argument("param"); p.add_argument("value"); p.add_argument("--page", type=int, required=True)
    for k in ("quote", "cite", "unit", "cond"): p.add_argument("--" + k)
    p.add_argument("--doc", type=int); p.add_argument("--eye", action="store_true")
    p = sp.add_parser("check"); p.add_argument("doc_id", type=int); p.add_argument("page", type=int)
    p.add_argument("--value", required=True); p.add_argument("--quote", required=True); p.add_argument("--unit")
    p = sp.add_parser("facts"); p.add_argument("--unchecked", action="store_true"); p.add_argument("--recheck", action="store_true")
    p = sp.add_parser("use"); p.add_argument("mpn"); p.add_argument("--project", required=True); p.add_argument("--ref", required=True); p.add_argument("--note")
    p = sp.add_parser("categorize"); p.add_argument("--all", action="store_true")
    a = ap.parse_args(argv); c = con()
    if a.cmd == "init": print(DB)
    elif a.cmd == "import-dir": cmd_import(c, a)
    elif a.cmd == "add":
        f = a.file
        if a.copy:
            cat = a.category or "Uncategorized"; d = os.path.join(HOME, "files", *cat.split("/")); os.makedirs(d, exist_ok=True)
            f = shutil.copy2(f, os.path.join(d, os.path.basename(f)))
        did = add_file(c, f, a.mpn, a.maker, a.lcsc, a.url, a.type, a.category, a.notes); c.commit()
        print(f"doc {did}", dict(c.execute("select category, verified, pages from docs where id=?", (did,)).fetchone()))
    elif a.cmd == "fetch": cmd_fetch(c, a)
    elif a.cmd == "search": cmd_search(c, a)
    elif a.cmd in ("ask", "page", "health", "eval"): {"ask": cmd_ask, "page": cmd_page, "health": cmd_health, "eval": cmd_eval}[a.cmd](c, a)
    elif a.cmd == "show": cmd_show(c, a)
    elif a.cmd == "list": cmd_list(c, a)
    elif a.cmd == "set-category": c.execute("update docs set category=?, cat_manual=1 where id=?", (a.category, a.doc_id)); c.commit()
    elif a.cmd == "link":
        d = c.execute("select path from docs where id=?", (a.doc_id,)).fetchone() or sys.exit(f"no doc {a.doc_id}")
        print(f"linking {a.mpn} -> {os.path.basename(d['path'])}")
        pid = upsert_part(c, a.mpn, a.maker, a.lcsc, package=a.package)
        c.execute("insert or ignore into part_docs(part_id, doc_id) values(?,?)", (pid, a.doc_id)); c.commit()
    elif a.cmd == "set-part":
        d = c.execute("select d.path, f.text from docs d join fts f on f.doc_id=d.id where d.id=?", (a.doc_id,)).fetchone() or sys.exit(f"no doc {a.doc_id}")
        c.execute("delete from part_docs where doc_id=?", (a.doc_id,))
        cat = c.execute("select category from docs where id=?", (a.doc_id,)).fetchone()[0]
        for m in a.mpn:
            pid = upsert_part(c, m, a.maker, a.lcsc, category=cat)
            c.execute("insert or ignore into part_docs(part_id, doc_id) values(?,?)", (pid, a.doc_id))
        c.execute("update docs set maker=coalesce(?, maker) where id=?", (a.maker, a.doc_id))
        ok = any(text_names(d["text"], m) for m in a.mpn)
        if ok: c.execute("update docs set verified=1 where id=? and verified=0", (a.doc_id,))
        drop_orphans(c); c.commit()
        print(f"doc {a.doc_id} {os.path.basename(d['path'])} -> {', '.join(a.mpn)}  text names it: {ok}")
    elif a.cmd == "verify":
        v = {"text": 1, "eye": 2, "no": 0}[a.how]
        c.execute("update docs set verified=?, notes=trim(coalesce(notes,'') || ' ' || coalesce(?,'')) where id=?", (v, a.note, a.doc_id)); c.commit()
    elif a.cmd == "set-type":
        c.execute("update docs set doc_type=? where id=?", (a.type, a.doc_id)); c.commit()
    elif a.cmd == "reverify":
        n = 0
        for d in c.execute("select d.id, f.text from docs d join fts f on f.doc_id=d.id where d.verified=0").fetchall():
            ms = [r[0] for r in c.execute("select p.mpn from parts p join part_docs pd on pd.part_id=p.id where pd.doc_id=?", (d["id"],))]
            if any(text_names(d["text"], m) for m in ms): c.execute("update docs set verified=1 where id=?", (d["id"],)); n += 1
        c.commit(); print(f"{n} docs now verified by text")
    elif a.cmd == "unlink":
        p = find_part(c, a.mpn) or sys.exit(f"unknown part {a.mpn}")
        c.execute("delete from part_docs where part_id=? and doc_id=?", (p["id"], a.doc_id)); c.commit()
    elif a.cmd in ("check", "fact", "facts"): {"check": cmd_check, "fact": cmd_fact, "facts": cmd_facts}[a.cmd](c, a)
    elif a.cmd == "use":
        p = find_part(c, a.mpn) or sys.exit(f"unknown part {a.mpn}")
        c.execute("insert or replace into usage values(?,?,?,?)", (p["id"], a.project, a.ref, a.note)); c.commit()
    elif a.cmd == "categorize": cmd_categorize(c, a)
    elif a.cmd == "index": cmd_index(c, a)
    elif a.cmd == "stats":
        print(dict(c.execute("select count(*) docs, sum(verified=1) verified_text, sum(verified=2) verified_eye, sum(verified=0) unverified, sum(category is null) uncategorized from docs").fetchone()),
              dict(c.execute("select count(*) parts from parts").fetchone()), dict(c.execute("select count(*) facts from facts").fetchone()))
        for r in c.execute("select coalesce(category,'(none)') k, count(*) n from docs group by k order by n desc"): print(f"  {r['n']:>4} {r['k']}")

if __name__ == "__main__":
    main()
