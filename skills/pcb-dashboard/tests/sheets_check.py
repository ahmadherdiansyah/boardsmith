#!/usr/bin/env python3
"""Self-check for the datasheet half of the dashboard, in a temporary library. Needs no PDF tools. Exit 0 = pass."""
import http.client, json, os, sqlite3, sys, tempfile, threading, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.dont_write_bytecode = True
top = tempfile.TemporaryDirectory(); home = os.path.join(os.path.realpath(top.name), "lib"); os.environ["DSDB_HOME"] = home
import dashboard as d
import sheets

fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", str(detail)[:500])


# stand-ins for poppler: the page picture and the word positions
tools = os.path.join(top.name, "bin"); os.makedirs(tools)
for name, body in (("pdftoppm", 'printf "PNG %s" "$2"'),
                   ("pdftotext", """printf '<page width="600" height="800"><word xMin="60" yMin="80" xMax="120" yMax="96">Dropout</word><word xMin="1" yMin="1" xMax="2" yMax="2">other</word><word xMin="3" yMin="1" xMax="9" yMax="2">V&lt;5</word></page>'""")):
    p = os.path.join(tools, name)
    with open(p, "w") as f:
        f.write("#!/bin/sh\n" + body + "\n")
    os.chmod(p, 0o755)
os.environ["PATH"] = tools + os.pathsep + os.environ["PATH"]

srv = d.make_server([top.name], 0); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()


def get(path, host=None):
    h = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h.request("GET", path, headers={"Host": host or f"127.0.0.1:{port}"}); r = h.getresponse(); return r.status, dict(r.getheaders()), r.read()


def ask(q, **more):
    s, _, b = get("/api/ask?" + urllib.parse.urlencode({"q": q, **more})); return json.loads(b)


check("no library yet: said, not made", json.loads(get("/api/library")[2]) == {"error": "no_library"} and not os.path.exists(home), get("/api/library"))
check("no library yet: ask says the same", ask("x") == {"error": "no_library"}, ask("x"))

db = sheets.dsdb.con()
text = "General description of the device and its many uses in portable equipment. " * 3


def doc(i, name, mpn, cat, pages, path=None):
    p = path or os.path.join(home, name)
    if not path:
        with open(p, "w") as f:
            f.write("%PDF " + name)
    db.execute("insert into docs(id,sha256,path,title,pages,category,verified) values(?,?,?,?,?,?,1)", (i, str(i), p, name, len(pages), cat))
    db.execute("insert into fts(text,doc_id) values(?,?)", ("\f".join(pages) + "\f", i))
    db.execute("insert into parts(id,mpn,maker,lcsc) values(?,?,'Acme','C1')", (i, mpn)); db.execute("insert into part_docs(part_id,doc_id) values(?,?)", (i, i)); db.commit()


doc(1, "Acme-LDO100.pdf", "LDO100DBVR", "Power/LDO", [text + "LDO100", "Absolute maximum ratings [note 1]. Input voltage VIN 6.5 V. " + text, "Dropout voltage 140 mV. " + text])
doc(2, "Acme-LDO200.pdf", "LDO200DBVR", "Power/LDO", [text + "LDO200", "Absolute maximum ratings. Input voltage VIN 20 V. " + text])
doc(3, "Scan.pdf", "SW420", "RF/Switch", ["", ""])
secret = os.path.join(top.name, "secret.txt")
with open(secret, "w") as f:
    f.write("SECRET")
doc(4, "x", "BADPATH1", "Docs/Evidence", [text], path=secret)
doc(5, "gone.pdf", "GONE100", "Docs/Evidence", [text], path=os.path.join(home, "gone.pdf"))
for param, value in (("VIN abs max", "6.5"), ("output accuracy", "1")):
    db.execute("insert into facts(part_id,doc_id,param,value,unit,cite) values(1,1,?,?,'V','p.2')", (param, value))
db.execute("insert into usage values(1,'Radio','U2',null)"); db.commit()

check("index not made yet: said, never written from here", ask("LDO100")["error"] == "no_index" and db.execute("select count(*) from page_docs").fetchone()[0] == 0, ask("LDO100"))
sheets.dsdb.sync_pages(db); db.commit()

L = json.loads(get("/api/library")[2])
D = {x["id"]: x for x in L["docs"]}; P = {x["mpn"]: x for x in L["parts"]}
check("library lists documents and parts", len(D) == 5 and D[1]["file"] == "Acme-LDO100.pdf" and D[1]["parts"] == ["LDO100DBVR"] and D[1]["pages"] == 3, D.get(1))
check("folders of this computer are not sent", home not in json.dumps(L), L)
check("facts and use belong to their part", [f["value"] for f in P["LDO100DBVR"]["facts"]] == ["6.5", "1"] and P["LDO100DBVR"]["usage"] == [{"project": "Radio", "ref": "U2", "note": None}] and P["LDO200DBVR"]["facts"] == [], P)
check("scans and lost files are marked", D[3]["blank"] == 2 and D[1]["blank"] == 0 and D[5]["missing"] and not D[1]["missing"], D)
check("nothing left to index", L["unindexed"] == 0, L["unindexed"])

j = ask("LDO100 absolute maximum input voltage")
check("right part, right page first", (j["pages"][0]["doc"], j["pages"][0]["page"]) == (1, 2), j)
check("marks tell words apart from brackets in the text", any(m for _, m in j["pages"][0]["snippet"]) and "[note 1]" in "".join(x for x, _ in j["pages"][0]["snippet"]), j["pages"][0]["snippet"])
check("the fact that fits the question, not the others", [f["value"] for f in j["facts"]] == ["6.5"] and j["more_facts"] == 1, j["facts"])
check("no fact is pushed forward for another question", ask("LDO100 dropout")["facts"] == [] and ask("LDO100 dropout")["more_facts"] == 2, ask("LDO100 dropout"))
j = ask("XYZ62840 absolute maximum voltage")
check("a part that is not in the library shows no pages of other parts", j["unknown"] == ["XYZ62840"] and j["pages"] == [], j)
j = ask("XYZ62840 absolute maximum voltage", all="1")
check("unless asked for", j["pages"] and j["unknown"] == ["XYZ62840"], j)
check("values are not taken for part names", ask("dropout at 100MHz 3.3V SOT23")["unknown"] == [], ask("dropout at 100MHz 3.3V SOT23"))
check("a part known only as a scan is known, and says so", ask("SW420 loss")["unknown"] == [] and ask("SW420 loss")["scans"] == [{"doc": 3, "file": "Scan.pdf", "blank": 2, "pages": 2, "mpn": "SW420"}], ask("SW420 loss"))
check("a group keeps to itself", ask("absolute maximum", category="RF")["pages"] == [], "")
check("odd questions do not break it", get("/api/ask")[0] == 200 and all(get("/api/ask?q=" + urllib.parse.quote(q))[0] == 200 for q in ('"', "*", "AND OR", "%_!", "a" * 5000, "\x00")), "")

s, h, b = get("/sheet/1/file"); check("PDF opens", s == 200 and b.startswith(b"%PDF") and h["Content-Type"] == "application/pdf", (s, h))
s, h, b = get("/sheet/1/2.png"); check("page picture", s == 200 and b == b"PNG 2" and h["Content-Type"] == "image/png", (s, h, b))
s, h, b = get("/api/words/1/2?q=dropout"); check("places of the words, as parts of the page", s == 200 and json.loads(b) == [[.1, .1, .1, .02]], b)
for bad in ("/sheet/4/file", "/sheet/4/1.png", "/sheet/5/file", "/sheet/99/file", "/sheet/1/0.png", "/sheet/1/4.png", "/sheet/1/../x", "/sheet/-1/file", "/sheet/a/file", "/sheet/1/2.png/x", "/api/words/4/1?q=x", "/api/words/1/9?q=x"):
    s, _, b = get(bad); check("refused " + bad, s == 404 and b"SECRET" not in b, (s, b))
check("foreign host refused", get("/api/library", "evil.example")[0] == 403)
s, h, b = get("/sheets.js"); check("page part is served", s == 200 and b"https://" not in b and b"innerHTML" not in b, s)
os.remove(os.path.join(tools, "pdftoppm")); path, os.environ["PATH"] = os.environ["PATH"], tools
check("no PDF tools: said", get("/sheet/1/2.png")[0] == 501, get("/sheet/1/2.png")); os.environ["PATH"] = path
before = os.path.getmtime(sheets.dsdb.DB); ask("LDO100"); get("/api/library"); check("the library is only read", os.path.getmtime(sheets.dsdb.DB) == before)
keep, sheets.dsdb = sheets.dsdb, None
check("without the datasheet-db skill the dashboard still runs", json.loads(get("/api/library")[2]) == {"error": "no_skill"} and get("/api/projects")[0] == 200); sheets.dsdb = keep
srv.shutdown(); db.close(); top.cleanup()
print("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}")
sys.exit(bool(fails))
