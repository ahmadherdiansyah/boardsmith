"""The datasheet half of the dashboard: reads the library of the datasheet-db skill, never writes to it."""
import html, os, pathlib, re, sqlite3, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "datasheet-db", "scripts"))
try:
    import dsdb
    if not hasattr(dsdb, "rank_pages"):
        dsdb = None             # an older datasheet-db, without page search
except ImportError:
    dsdb = None

# Letters followed by three digits or more, as in TPS62840, 2N7002, 74HC595. Not 100MHz, 3.3V or SOT23.
PART = re.compile(r"\d{0,2}[A-Z]+\d{3,}")
LONGEST = 300                   # characters of a question


class Missing(Exception):
    """The library cannot be used; the argument says why."""


def connect():
    if dsdb is None:
        raise Missing("no_skill")
    if not os.path.isfile(dsdb.DB):
        raise Missing("no_library")
    c = sqlite3.connect(pathlib.Path(dsdb.DB).absolute().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def unindexed(c):
    try:
        return c.execute("select count(*) from docs where id not in (select doc_id from page_docs)").fetchone()[0]
    except sqlite3.OperationalError:            # a library from before page search
        return c.execute("select count(*) from docs").fetchone()[0]


BLANK = {}      # database time -> {doc: pages without readable text}


def blanks(c):
    at = os.path.getmtime(dsdb.DB)
    if at not in BLANK:
        out = {r["doc_id"]: sum(len(x.strip()) < dsdb.LOW_TEXT for x in dsdb.split_pages(r["text"])) for r in c.execute("select doc_id, text from fts")}
        BLANK.clear(); BLANK[at] = out
    return BLANK[at]


def library(c):
    low, docs, parts = blanks(c), {}, {}
    for r in c.execute("select id, path, category, pages, verified, doc_type, maker from docs order by category, path"):
        docs[r["id"]] = {"id": r["id"], "file": os.path.basename(r["path"] or ""), "category": r["category"] or "", "pages": r["pages"] or 0, "type": r["doc_type"],
                         "verified": r["verified"], "blank": low.get(r["id"], r["pages"] or 0), "missing": not os.path.isfile(r["path"] or ""), "parts": []}
    for r in c.execute("select id, mpn, maker, lcsc, category, package, description from parts order by mpn"):
        parts[r["id"]] = {k: r[k] for k in r.keys() if k != "id"} | {"docs": [], "facts": [], "usage": []}
    for r in c.execute("select part_id, doc_id from part_docs order by doc_id"):
        if r["part_id"] in parts and r["doc_id"] in docs:
            parts[r["part_id"]]["docs"].append(r["doc_id"]); docs[r["doc_id"]]["parts"].append(parts[r["part_id"]]["mpn"])
    for r in c.execute("select part_id, param, value, unit, cond, cite, doc_id from facts order by id"):
        if r["part_id"] in parts:
            parts[r["part_id"]]["facts"].append({k: r[k] for k in r.keys() if k != "part_id"})
    for r in c.execute("select part_id, project, ref, note from usage order by project, ref"):
        if r["part_id"] in parts:
            parts[r["part_id"]]["usage"].append({k: r[k] for k in ("project", "ref", "note")})
    return {"docs": list(docs.values()), "parts": list(parts.values()), "unindexed": unindexed(c)}


def alike(a, b):
    """'max' and 'maximum', 'abs' and 'absolute'."""
    return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))


def pieces(snippet):
    """[[text, marked], ...] from a snippet marked with characters 2 and 3."""
    out = []
    for x in re.split("(\x02[^\x03]*\x03)", " ".join(snippet.split(" "))):
        if x:
            out.append([x.strip("\x02\x03"), x.startswith("\x02")])
    return out


def ask(c, q, category=None, everything=False):
    q = q[:LONGEST].replace("\x00", " ")
    out = {"question": q, "pages": [], "facts": [], "more_facts": 0, "unknown": [], "scans": [], "parts": []}
    if unindexed(c) and not c.execute("select count(*) from sqlite_master where name='page_docs'").fetchone()[0]:
        return out | {"error": "no_index"}
    if c.execute("select count(*) from docs").fetchone()[0] and not c.execute("select count(*) from page_docs").fetchone()[0]:
        return out | {"error": "no_index"}
    named = dsdb.named_parts(c, q)
    for x in dsdb.part_words(q):
        if PART.match(x) and not dsdb.named_parts(c, x) and not c.execute("select 1 from page_fts where page_fts match ? and page=1", (f'"{x}"',)).fetchone():
            out["unknown"].append(x)
    asked = {w.lower() for w in dsdb.words(q)} - {w.lower() for x in dsdb.part_words(q) for w in re.findall(r"\w+", x)}
    low = blanks(c)
    for p in named:
        out["parts"].append(p["mpn"])
        for f in c.execute("select param, value, unit, cond, cite, doc_id from facts where part_id=? order by id", (p["id"],)):
            fit = sum(any(alike(w, a) for a in asked) for w in re.findall(r"\w+", (f["param"] or "").lower()))
            if fit >= 2 or fit == len(re.findall(r"\w+", f["param"] or "")) > 0:
                out["facts"].append({"mpn": p["mpn"], "fit": fit, **{k: f[k] for k in f.keys()}})
            else:
                out["more_facts"] += 1
        for d in c.execute("select d.id, d.path, d.pages from docs d join part_docs pd on pd.doc_id=d.id where pd.part_id=?", (p["id"],)):
            n = low.get(d["id"], 0)
            if n * 2 > (d["pages"] or 0):
                out["scans"].append({"doc": d["id"], "file": os.path.basename(d["path"] or ""), "blank": n, "pages": d["pages"], "mpn": p["mpn"]})
    out["facts"].sort(key=lambda f: -f["fit"])
    if out["unknown"] and not everything:
        return out
    for r in dsdb.rank_pages(c, q, category=category or None, limit=8, marks=("\x02", "\x03")):
        out["pages"].append({"doc": r["doc_id"], "page": r["page"], "file": os.path.basename(r["path"] or ""), "category": r["category"], "snippet": pieces(r["s"])})
    return out


def pdf(c, doc):
    """Path of a document of the library, or None. Only PDF files are handed out."""
    r = c.execute("select path from docs where id=?", (doc,)).fetchone()
    path = r and r["path"]
    return path if path and path.lower().endswith(".pdf") and os.path.isfile(path) else None


def has_page(c, doc, page):
    r = c.execute("select pages from docs where id=?", (doc,)).fetchone()
    return bool(r) and 1 <= page <= (r["pages"] or 0)


def picture(path, page):
    return subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "130", "-png", "-singlefile", path], capture_output=True, timeout=60, check=True).stdout


def places(path, page, q):
    """Where the words of the question stand on the page: [left, top, width, height], each as a part of the page."""
    ws = [w.lower() for w in dsdb.words(q[:LONGEST]) if len(w) > 1]
    x = subprocess.run(["pdftotext", "-q", "-bbox", "-f", str(page), "-l", str(page), path, "-"], capture_output=True, text=True, errors="replace", timeout=60, check=True).stdout
    size = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', x)
    if not size or not ws:
        return []
    w, h = map(float, size.groups()); out = []
    if not w or not h:
        return []
    for m in re.finditer(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>', x):
        a, b, e, f = map(float, m.groups()[:4])
        if any(alike(p, y) for p in re.findall(r"\w+", html.unescape(m.group(5)).lower()) for y in ws):
            out.append([round(v, 5) for v in (a / w, b / h, (e - a) / w, (f - b) / h)])
    return out[:300]
