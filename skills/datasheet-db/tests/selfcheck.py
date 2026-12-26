#!/usr/bin/env python3
"""Self-check for dsdb.py's page search (ask, page, health, eval), in a temporary library. Exit 0 = pass.
No PDF tools needed: the documents are written straight into the database, as an older dsdb.py left them."""
import json, os, sqlite3, subprocess, sys, tempfile
DS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "dsdb.py")
fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", str(detail)[:700])


with tempfile.TemporaryDirectory() as home:
    def run(*a):
        r = subprocess.run([sys.executable, DS, *a], capture_output=True, text=True, env={**os.environ, "DSDB_HOME": home})
        return r.returncode, r.stdout + r.stderr

    def ask(*a):
        rc, out = run("ask", *a, "--json")
        try: return json.loads(out)
        except ValueError: return {"pages": [], "facts": [], "bad": out}
    top = lambda j: (j["pages"][0]["doc"], j["pages"][0]["page"]) if j["pages"] else j.get("bad")

    run("init")
    db = sqlite3.connect(os.path.join(home, "datasheets.db"))

    def doc(i, name, mpn, cat, pages, exists=True):
        p = os.path.join(home, name)
        if exists: open(p, "w").write("x")
        db.execute("insert into docs(id,sha256,path,title,pages,category,verified) values(?,?,?,?,?,?,1)", (i, str(i), p, name, len(pages), cat))
        db.execute("insert into fts(text,doc_id) values(?,?)", ("\f".join(pages) + "\f", i))
        db.execute("insert into parts(id,mpn) values(?,?)", (i, mpn)); db.execute("insert into part_docs(part_id,doc_id) values(?,?)", (i, i)); db.commit()
    filler = "General description of the device and its many uses in portable equipment. " * 5
    doc(1, "Acme-LDO100.pdf", "LDO100DBVR", "Power/LDO", [filler + "LDO100", "", "Absolute maximum ratings. Input voltage VIN 6.5 V. " + filler, "Dropout voltage 140 mV at 300 mA. " + filler])
    doc(2, "Acme-LDO200.pdf", "LDO200DBVR", "Power/LDO", [filler + "LDO200", "Absolute maximum ratings. Input voltage VIN 20 V. " + filler])
    doc(3, "C999.pdf", "SW42", "RF/Switch", ["", ""], exists=False)
    db.execute("insert into facts(part_id,doc_id,param,value,unit,cite) values(1,1,'VIN abs max','6.5','V','p.3')"); db.commit()

    j = ask("LDO100 absolute maximum input voltage")
    check("names the document and the page, blank pages counted", top(j) == (1, 3), j)
    check("gives the file and the text to read", j["pages"] and j["pages"][0]["file"].endswith("Acme-LDO100.pdf") and "6.5 V" in j["pages"][0]["text"], j)
    check("shows recorded facts of a part that is named", [f["value"] for f in j["facts"]] == ["6.5"], j)
    check("no facts of other parts", ask("LDO200 absolute maximum input voltage")["facts"] == [], "")
    check("a whole sentence finds its page", top(ask("What is the dropout voltage of the LDO100 when it delivers 300 mA?")) == (1, 4), ask("What is the dropout voltage of the LDO100 when it delivers 300 mA?"))
    check("the part name alone ranks its own document first", top(ask("LDO200 maximum ratings")) == (2, 2), ask("LDO200 maximum ratings"))
    check("finds a part whose name is not in the text", (ask("SW42 insertion loss").get("notes") or [""])[0].find("SW42") >= 0, ask("SW42 insertion loss"))
    check("--mpn keeps to one part", {p["doc"] for p in ask("absolute maximum", "--mpn", "LDO200DBVR")["pages"]} == {2}, "")
    check("--category keeps to one group", ask("absolute maximum", "--category", "RF")["pages"] == [], "")
    check("punctuation does not break the query", top(ask('LDO100 "VIN" (6.5 V)? -AND* 0.1%')) == (1, 3), ask('LDO100 "VIN" (6.5 V)? -AND* 0.1%'))
    check("an Indonesian sentence finds its page", top(ask("Berapa tegangan jatuh LDO100 pada arus 300 mA?")) == (1, 4), ask("Berapa tegangan jatuh LDO100 pada arus 300 mA?"))
    sys.path.insert(0, os.path.dirname(DS)); sys.dont_write_bytecode = True
    import dsdb
    check("phrases before words, endings dropped", dsdb.words("Berapa arus bocornya?") == ["leakage", "current"], dsdb.words("Berapa arus bocornya?"))
    check("English words are left alone", dsdb.words("LDO100 air data sensor motor 6.5 V") == ["LDO100", "air", "data", "sensor", "motor", "6", "5", "V"], dsdb.words("LDO100 air data sensor motor 6.5 V"))
    rc, out = run("ask", "zebra quantum")
    check("says plainly that nothing was found", rc == 1 and "nothing found" in out.lower(), (rc, out))

    doc(5, "muAcme-IND27R.pdf", "muAcme-IND27R", "Passive/Inductor", [filler, "Self resonant frequency 730 MHz " + filler])
    doc(6, "Acme-IND99.pdf", "IND99", "Passive/Inductor", [filler, "Self resonant frequency. Self resonant frequency 100 MHz. Compare with IND27"])
    check("a part filed with its maker's name in front is still named", top(ask("IND27 self resonant frequency")) == (5, 2), ask("IND27 self resonant frequency"))
    doc(7, "Module-RX77.pdf", "RX77MOD", "RF/Transceiver", ["Module with the RX77 chip. Power supply and output connector. " + filler])
    doc(8, "Maker-RX76-7.pdf", "RX76-7", "RF/Transceiver", ["RX76/RX77 transceiver data sheet " + filler, "Maximum output power 22 dBm, PA settings. Output power table. " + filler])
    check("a sheet whose first page names the part counts as its own", top(ask("RX77 maximum output power PA settings")) == (8, 2), ask("RX77 maximum output power PA settings"))
    doc(9, "Scan-BJ55.pdf", "BJ55", "Discrete/BJT", ["BJ55 gain www.example.com 1", "BJ55 gain 2", "BJ55 gain 3"])
    j = ask("BJ55 current gain")
    check("pages with next to no text are not offered, and the scan is named", all(p["doc"] != 9 for p in j["pages"]) and "BJ55" in " ".join(j["notes"]), j)
    doc(4, "Acme-NEW1.pdf", "NEW1", "Power/LDO", ["Quiescent current 25 uA of the NEW1. " + filler])
    check("a document added later is found", top(ask("NEW1 quiescent current")) == (4, 1), ask("NEW1 quiescent current"))
    run("set-part", "4", "--mpn", "RENAMED7")
    check("a changed part name is found", top(ask("RENAMED7 quiescent current")) == (4, 1), ask("RENAMED7 quiescent current"))
    db.execute("delete from docs where id=4"); db.execute("delete from fts where doc_id=4"); db.commit()
    check("a removed document is gone", all(p["doc"] != 4 for p in ask("quiescent current NEW1")["pages"]), "")

    rc, out = run("page", "1", "3")
    check("page prints that page only", rc == 0 and "6.5 V" in out and "Dropout" not in out, out)
    check("page outside the document is an error", run("page", "1", "99")[0] != 0, "")
    check("page of a blank page says so", "no text" in run("page", "1", "2")[1], run("page", "1", "2"))

    rc, out = run("health")
    check("health names missing files and unreadable text", rc == 1 and "C999.pdf" in out and "missing" in out and "no text" in out and "LDO100" not in out, (rc, out))

    q = os.path.join(home, "q.json")
    json.dump([{"q": "LDO100 absolute maximum VIN", "file": "Acme-LDO100.pdf", "pages": [3]}, {"q": "LDO200 absolute maximum VIN", "file": "Acme-LDO200.pdf", "pages": [9]}], open(q, "w"))
    rc, out = run("eval", q)
    check("eval counts right pages and shows misses", "first 1/2" in out and "LDO200 absolute" in out, out)
    json.dump([{"q": "x", "file": "nowhere.pdf", "pages": [3]}], open(q, "w"))
    check("eval refuses a question about an unknown file", run("eval", q)[0] != 0 and "nowhere.pdf" in run("eval", q)[1], run("eval", q))

print("datasheet-db selfcheck:", "FAILED " + str(len(fails)) if fails else "passed"); sys.exit(bool(fails))
