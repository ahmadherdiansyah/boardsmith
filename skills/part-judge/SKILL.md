---
name: part-judge
description: >-
  Judge the parts of an electronics design (EasyEDA, KiCad, BOM CSV or LCSC
  Cxxxx codes) on their datasheets and on availability, and find better,
  easier-to-get replacements. Use when the user asks whether parts are
  reasonable, available, obsolete, too expensive or hard to solder, "masuk
  akal", "mudah didapat", wants a BOM review before ordering, wants cheaper or
  JLC-basic substitutes, or must replace an out-of-stock part, even without
  saying "BOM". Checks LCSC/JLC stock, lifecycle, basic vs extended fees,
  package, ratings margin, why each IC was chosen, and ranks alternatives.
argument-hint: "[design.json | netlist.xml | bom.csv | C1234 ...]"
---

# Part judge

Every judgement here rests on a datasheet. A distributor description, a forum post or memory is a lead, not
evidence. If the datasheet cannot be obtained, the part is reported as **unverified** and the user is asked to
download it (see "Datasheets").

Questions, answered in order, for every part in a design:

0. **Why this part, and what else could do the job?** For ICs and other key parts, state the job in numbers,
   find (or infer) the reason it was chosen, check it on its datasheet and compare 2–4 real alternatives,
   including a different approach. Method: `references/ic-choice.md`.

1. **Does this part make sense here?** Right function, ratings with margin, sensible package and dielectric, not
   overkill or a lone exotic part where a common one does the job.
2. **Can the user actually get it?** In stock, not end-of-life, ideally a JLCPCB *basic* part (no loading fee),
   bought in a sane quantity.

A part that fails (2) is a blocker no matter how good it is; a part that fails (1) is a bug no matter how easy
it is to buy. Report both, but never swap a part on availability alone without checking that the replacement is
electrically right.

## 1. Collect the parts and audit availability

```bash
PJ=~/.claude/skills/part-judge/scripts
python3 $PJ/part_audit.py --design design.json --boards 5 --json audit.json    # easyeda-wired-schematic design file
python3 $PJ/part_audit.py --kicad-netlist analysis/netlist.xml --boards 10      # KiCad XML netlist ("LCSC Part" field)
python3 $PJ/part_audit.py --csv bom.csv                                         # any BOM with an LCSC column
python3 $PJ/part_audit.py C2452568 C470892                                       # bare codes
python3 $PJ/part_audit.py --design design.json --supplied J1,U1                  # parts the user buys and fits themselves
```

Not every part has to come from LCSC/JLC. Users often buy commodity parts locally (pin headers, sockets, connectors,
batteries) or source a chip elsewhere. Before calling such a part a blocker, check the project notes or ask; mark it with
`--supplied` (or `"supplied": "<where>"` on the part in design.json) and, in the EDA tool, take it out of the assembly BOM
(EasyEDA: `"Add into BOM": "no"`, footprint stays). A supplied part still needs a datasheet or drawing for the footprint.

For an open EasyEDA project without a design file, list parts per page with the easyeda-pro-cli skill's
`parts.js` and pass the codes. The script asks LCSC's product-detail endpoint and the jlcsearch community API
(only part numbers are sent), sorts blockers first and exits 1 when any part blocks. Flags:

| Flag | Meaning | Severity |
|---|---|---|
| `LIFECYCLE:stop_product` (or anything not `normal`) | Discontinued / not recommended | blocker: replace |
| `OUT_OF_STOCK` | LCSC stock 0 | blocker unless JLC assembly stock or another distributor has it |
| `NOT_FOUND` | code unknown to LCSC | blocker: wrong or delisted code, look up the MPN |
| `EASYEDA_LIB_ID_NOT_LCSC` | a `C99…` id from the EasyEDA library, not a stock code | blocker for ordering: find the real `Cxxxx` |
| `NO_LCSC_CODE` | part has no code at all | needs sourcing |
| `LOW_STOCK` | under 20× what the build needs (min 100) | warning: may vanish before the order |
| `EXTENDED` / `PREFERRED` / `BASIC` | JLC class; each extended part costs a loading fee per order | cost |
| `FINE_PITCH_OR_TINY` | 0402 or smaller, QFN/DFN/BGA | fine for JLC assembly, hard by hand |
| `MIN_BUY:n` | minimum purchase that costs over $5 | cost |
| `SUPPLIED_BY_USER` | bought and fitted by the user; LCSC flags shown in brackets for information | not a blocker |

LCSC stock is LCSC's warehouse; JLCPCB assembly keeps its own stock (jlcsearch `stock` on search rows is that
one). If they disagree, say which you mean. Numbers change daily: quote them with the date.

## 2. Datasheets (before any judgement)

```bash
python3 $PJ/fetch_datasheet.py --audit audit.json --out <datasheet dir>            # all parts from the audit
python3 $PJ/fetch_datasheet.py C408972 --out <dir>                                 # by LCSC code
python3 $PJ/fetch_datasheet.py --url <maker PDF link> --mpn PE4259 --out <dir>     # a link you found
```

- First look in the datasheet database (datasheet-db skill: `dsdb.py show MPN`, `dsdb.py search ...`); it also holds
  facts already read with their citations. File every datasheet you fetch there (`dsdb.py add` / `dsdb.py fetch`),
  record the facts you rely on with `dsdb.py fact ... --page N --quote "..."`, and the refdes with `dsdb.py use`.
- Then look for datasheets the project already keeps (e.g. `docs/datasheet/` with a `SOURCES.md` index) and use
  those; put new ones where the project's rules say and record them the way it does.
- The script keeps a PDF only if it is a real PDF whose text names the MPN or its family, and writes a manifest
  with sha256 and page count. `ok-short` (1–2 pages) is often a catalogue stub: check it has the tables you need,
  else look for the full datasheet on the maker's site.
- For a candidate replacement, fetch its datasheet too, before recommending it.
- **When a datasheet cannot be fetched** (no URL, bot protection, login, wrong file, exit code 2): stop judging that
  part and ask the user. Give, per part: refdes, maker and MPN, the link (or "search <maker site> for <MPN>"), and
  the exact path and file name to save it to. Continue with the parts you could verify, and come back to the rest
  when the user says the files are there. Do not fill the gap from memory.
- Cite datasheet facts as "value (doc, page/table)", e.g. "VIN abs max 6.0 V (TI SBVS310, §6.1)".

## 3. Judge each part on engineering sense

Read `references/judging.md` for the checklist by category (passives, RF parts, regulators, oscillators,
connectors, ICs). The short version:

- Check the **datasheet**, not just the LCSC description, before calling a part right or wrong: absolute maximum
  ratings, operating range, pinout. LCSC's `pdfUrl` from the audit JSON is a direct link. In a repo that keeps
  vendored datasheets (e.g. `docs/datasheet/`), look there first and follow its rules for adding new ones.
- Use the design's own nets to know the operating conditions (rail voltage on a capacitor, current through an
  inductor, frequency on an RF part). Say what condition you assumed when the design does not tell you.
- Prefer one common part over several near-identical ones (consolidate values and packages: each unique
  extended part is a loading fee and another reel to stock).

## 4. Find replacements

```bash
python3 $PJ/find_alt.py --cap 470p --package 0603 [--dielectric C0G]     # passives: parametric, reliable
python3 $PJ/find_alt.py --res 10k --package 0805
python3 $PJ/find_alt.py "26MHz TCXO" --must "clipped" --min-stock 500    # anything else: free text
```

Ranking is basic > preferred > extended, then stock, then price. Free-text search matches description words, so
try a few phrasings (MPN family, function plus key spec, package) and use the easyeda-pro-cli `search.js` too when
the design is in EasyEDA (it also proves the part has a symbol and footprint). For each serious candidate:

1. Fetch and read its datasheet and compare against the original on the parameters that matter in this circuit.
2. Compare package and pinout. Same footprint = drop-in; different pin numbering (common for LEDs, diodes,
   oscillators, SOT-23 regulators) means the schematic changes too. In EasyEDA, `lcsc.js` returns pin names.
3. Check it is not itself `stop_product` or near-zero stock (run `part_audit.py` on the candidate).

If nothing good exists, say so and propose a design change instead (different topology, a common module, a
through-hole part for hand assembly).

## 5. Report

Lead with the verdict, then the table. Write in the user's language.

```
Verdict: N blockers, M warnings, K extended parts (≈$X loading fees per JLC order), U parts unverified (no datasheet).

| Ref | Part now | Problem | Replace with | Why it is right | Drop-in? |
```

Then, for each IC/key part, the "why this part" block from `references/ic-choice.md`: job in numbers, reason chosen
(quoted or "inferred"), datasheet check with citations, alternatives table, verdict (keep / keep + second source /
replace / redesign).

End with **Datasheets needed from you**: the list of parts you could not verify, with links and save paths.

- Blockers first, then engineering issues, then cost/consolidation suggestions.
- Every proposed part: LCSC code, MPN, package, class, stock (with date), and the datasheet fact that makes it fit.
- Mark what you could not verify (no datasheet found, spec only from a distributor page); never present an
  unverified part as the recommendation.

## Ground rules

- Changing the design is a separate step: report first, and edit the schematic or BOM only when the user asks.
  Then follow the project's own rules (e.g. datasheet-check and contract-sync rules in its CLAUDE.md or AGENTS.md, the
  easyeda-pro-cli swap procedure, PCB placement owned by the user).
- Never place orders or call ordering APIs.
