"use strict";
// All project text goes in through textContent; nothing from a project file is ever parsed as HTML.
const T = {
  id: { project: "Proyek", overview: "Ringkasan", checks: "Pemeriksaan", board: "Papan", power: "KiPI: daya & panas", decisions: "Keputusan", files: "Berkas",
    stage: ["Kebutuhan", "Arsitektur", "Komponen", "Skematik", "Persiapan layout", "Routing", "Pemeriksaan", "Rilis"],
    check: { pcb_judge: "Tata letak (pcb-judge)", kipi: "Daya di papan (KiPI)", thermal: "Panas", mechanical: "Mekanik", test_access: "Akses uji" },
    finished: "Semua tahap selesai.", held: "Ada yang harus dibereskan dulu.", work: n => `Sedang di tahap ${n}.`, approve: n => `Tahap ${n} menunggu persetujuan Anda.`,
    unreadable: "Catatan proyek tidak bisa dibaca.", approved: "disetujui", needs: "perlu persetujuan", done: "selesai", open: "belum",
    you: "Menunggu Anda", old: "Usang: papan berubah setelah laporan ini dibuat", oldList: n => `${n} berkas lebih tua dari papan`, oldWhy: at => `Papan terakhir berubah ${at}. Minta agent AI Anda membuat ulang berkas ini sebelum dipakai.`, oldHead: "Tetapi papan berubah setelahnya, jadi ada laporan yang usang.", oldNo: "Tidak bisa memastikan apakah laporan cocok dengan papan", oldNoWhy: "Berkas papannya tidak ditemukan. Minta agent AI Anda mengisi lokasi papan di catatan proyek.", oldChecks: "Papan berubah setelah pemeriksaan. Hasil di bawah ini belum tentu berlaku untuk papan yang sekarang.", nothing: "Tidak ada yang menunggu Anda.", tell: "Beri tahu agent AI Anda di percakapan; halaman ini hanya untuk melihat.",
    unverified: n => `${n} angka belum punya sumber`, req: "Kebutuhan", noReq: "Kebutuhan belum diisi.", skipped: "Dilewati", ran: "Centang berarti pemeriksaan sudah dijalankan. Baca hasilnya; isinya bisa berupa masalah.", notRun: "Belum ada hasil", 
    not_done: h => `Tahap ${h.stage} ditandai selesai, padahal tahap ${h.earlier} belum.`, not_approved: h => `Tahap ${h.stage} sudah dikerjakan, tetapi tahap ${h.earlier} belum disetujui.`,
    approved_early: h => `Tahap ${h.stage} disetujui sebelum selesai.`, check_missing: (h, t) => `Pemeriksaan "${t.check[h.check]}" belum punya hasil.`,
    check_both: (h, t) => `Pemeriksaan "${t.check[h.check]}" berisi hasil dan alasan dilewati sekaligus.`, check_unknown: h => `Nama pemeriksaan tidak dikenal: ${h.check}.`, router: () => "Belum dipilih siapa yang merutekan papan.",
    sev: { critical: "Kritis", high: "Tinggi", medium: "Sedang", low: "Rendah", info: "Info" }, all: "Semua", findings: "Temuan tata letak", noJudge: "Belum ada laporan pcb-judge di proyek ini.",
    notJudged: "Tidak dinilai", notJudgedWhy: "Bagian ini tidak diperiksa, jadi belum tentu aman.", drc: "DRC", drcOk: "0 pelanggaran, 0 tak tersambung", drcNo: "DRC tidak dijalankan", drcBad: d => `${d.violations} pelanggaran, ${d.unconnected} tak tersambung`,
    map: "Peta temuan", pick: "Klik temuan untuk melihat letaknya.", noPlace: "Tanpa lokasi", noPics: "Belum ada gambar papan.", waived: "diterima",
    volts: "Tegangan di tiap chip", heat: "Suhu tiap chip", imp: "Impedansi jalur daya", range: "rentang yang diizinkan", value: "tegangan terendah", temp: "suhu, mulai dari suhu udara", limit: "batas", noLimit: "batas tidak ada", pass: "lulus", fail: "gagal",
    junction: "inti chip", boardT: "papan", drop: "turun", air: "Udara", peak: "titik terpanas papan", noKipi: "Belum ada hasil KiPI yang bisa ditampilkan. Jalankan solve.py dengan --json dan --report.", kFind: "Temuan KiPI", kMaps: "Peta simulasi", kRep: "Laporan lengkap", kRep3: "Laporan lengkap (3D)", kNoRep: "Kasus ini dijalankan tanpa peta dan laporan (--report).", kCase: "Kasus", kWhat: "Isi peta", kOpen: "Lihat hasil dan peta KiPI",
    kBad: (n, w) => `${n} gagal: ${w}`, kOk: n => `${n} chip lulus`, kNone: n => `${n} tanpa batas`, kLow: (w, v) => `terendah ${v} V di ${w}`, kHot: (w, v) => `inti chip terpanas ${v} °C di ${w}`, kSpot: v => `titik terpanas papan ${v} °C`, kVia: (a, x, y) => `arus via tertinggi ${a} A di x ${x}, y ${y} mm`, kWarn: "Peringatan dari KiPI",
    kind: { voltage: "Tegangan", current: "Kepadatan arus", temperature: "Suhu", impedance: "Impedansi", probes: "Titik ukur dan kapasitor" }, sim: "Hasil simulasi, bukan pengukuran.",
    probe: "Titik", worst: "Tertinggi di bawah 100 MHz", at: "Pada", setTo: "diatur", noTarget: "Belum ada target, jadi tidak ada lulus atau gagal.",
    noSource: "tanpa sumber", noDec: "Belum ada keputusan yang dicatat.", why: "Alasan", source: "Sumber", search: "Cari keputusan", none: "Tidak ada yang cocok.",
    main: "Proyek", cut: "Hanya 5000 berkas pertama yang ditampilkan.", errors: "Tidak bisa dibaca", updated: t => `Diperbarui ${t}`, off: t => `Server berhenti. Data dari ${t}.`, empty: "Tidak ada proyek (design.toml) di folder ini.", other: "English",
    lookup: "Datasheet", serious: "temuan kritis atau tinggi", rest: (a, b, c) => `${a} sedang, ${b} rendah, ${c} info`, drcHit: "pelanggaran DRC", open2: n => `${n} belum tersambung`, okVolt: "tegangan chip lulus", okVoltOf: "di semua kasus simulasi", hotTop: "inti chip terpanas", hotAt: (w, l) => l ? `${w}, batas ${l} °C` : `${w}, tanpa batas`, latest: "Keputusan terbaru", allDec: n => `Lihat semua (${n})`, seeChecks: "Lihat semua pemeriksaan", front: "Gambar papan, buka tab Papan" },
  en: { project: "Project", overview: "Overview", checks: "Checks", board: "Board", power: "KiPI: power & heat", decisions: "Decisions", files: "Files",
    stage: ["Requirements", "Architecture", "Parts", "Schematic", "Layout preparation", "Routing", "Checks", "Release"],
    check: { pcb_judge: "Layout (pcb-judge)", kipi: "Power on the board (KiPI)", thermal: "Heat", mechanical: "Mechanical", test_access: "Test access" },
    finished: "All stages are done.", held: "Something has to be cleared first.", work: n => `Working on stage ${n}.`, approve: n => `Stage ${n} is waiting for your approval.`,
    unreadable: "The project record cannot be read.", approved: "approved", needs: "needs approval", done: "done", open: "open",
    you: "Waiting for you", old: "Out of date: the board changed after this was made", oldList: n => `${n} files are older than the board`, oldWhy: at => `The board last changed ${at}. Ask your AI agent to make these again before you use them.`, oldHead: "But the board changed afterwards, so some reports are out of date.", oldNo: "Cannot tell whether the reports fit the board", oldNoWhy: "The board file was not found. Ask your AI agent to fill in its location in the project record.", oldChecks: "The board changed after the checks. The results below may not hold for the board as it is now.", nothing: "Nothing is waiting for you.", tell: "Tell your AI agent in the conversation; this page only shows.",
    unverified: n => `${n} numbers have no source yet`, req: "Requirements", noReq: "Requirements are not filled in.", skipped: "Skipped", ran: "A tick means the check was run. Read the result; it can describe a problem.", notRun: "No result yet",
    not_done: h => `Stage ${h.stage} is marked done but stage ${h.earlier} is not.`, not_approved: h => `Stage ${h.stage} was worked on but stage ${h.earlier} is not approved.`,
    approved_early: h => `Stage ${h.stage} was approved before it was done.`, check_missing: (h, t) => `The check "${t.check[h.check]}" has no result.`,
    check_both: (h, t) => `The check "${t.check[h.check]}" has both a result and a skip reason.`, check_unknown: h => `Unknown check: ${h.check}.`, router: () => "Nobody has been chosen to route the board.",
    sev: { critical: "Critical", high: "High", medium: "Medium", low: "Low", info: "Info" }, all: "All", findings: "Layout findings", noJudge: "This project has no pcb-judge report yet.",
    notJudged: "Not judged", notJudgedWhy: "These areas were not checked, so they have not passed.", drc: "DRC", drcOk: "0 violations, 0 unconnected", drcNo: "DRC was not run", drcBad: d => `${d.violations} violations, ${d.unconnected} unconnected`,
    map: "Findings map", pick: "Click a finding to see where it is.", noPlace: "No location", noPics: "No board pictures yet.", waived: "accepted",
    volts: "Voltage at each chip", heat: "Temperature of each chip", imp: "Supply impedance", range: "allowed range", value: "lowest voltage", temp: "temperature, starting at air", limit: "limit", noLimit: "no limit given", pass: "pass", fail: "fail",
    junction: "chip core", boardT: "board", drop: "drop", air: "Air", peak: "hottest board spot", noKipi: "No KiPI result to show yet. Run solve.py with --json and --report.", kFind: "KiPI findings", kMaps: "Simulation maps", kRep: "Full report", kRep3: "Full report (3D)", kNoRep: "This case was run without maps and report (--report).", kCase: "Case", kWhat: "Map shows", kOpen: "See KiPI results and maps",
    kBad: (n, w) => `${n} failed: ${w}`, kOk: n => `${n} chips pass`, kNone: n => `${n} without a limit`, kLow: (w, v) => `lowest ${v} V at ${w}`, kHot: (w, v) => `hottest chip core ${v} °C at ${w}`, kSpot: v => `hottest board spot ${v} °C`, kVia: (a, x, y) => `highest via current ${a} A at x ${x}, y ${y} mm`, kWarn: "Warnings from KiPI",
    kind: { voltage: "Voltage", current: "Current density", temperature: "Temperature", impedance: "Impedance", probes: "Probes and capacitors" }, sim: "Simulated, not measured.",
    probe: "Probe", worst: "Highest below 100 MHz", at: "At", setTo: "set", noTarget: "No target is given, so there is no pass or fail.",
    noSource: "no source", noDec: "No decisions recorded yet.", why: "Why", source: "Source", search: "Search decisions", none: "Nothing matches.",
    main: "Project", cut: "Only the first 5000 files are shown.", errors: "Could not be read", updated: t => `Updated ${t}`, off: t => `The server has stopped. Data from ${t}.`, empty: "No project (design.toml) in this folder.", other: "Bahasa Indonesia",
    lookup: "Datasheets", serious: "critical or high findings", rest: (a, b, c) => `${a} medium, ${b} low, ${c} info`, drcHit: "DRC violations", open2: n => `${n} unconnected`, okVolt: "chip voltages pass", okVoltOf: "in all simulated cases", hotTop: "hottest chip core", hotAt: (w, l) => l ? `${w}, limit ${l} °C` : `${w}, no limit given`, latest: "Latest decisions", allDec: n => `See all (${n})`, seeChecks: "See all checks", front: "Picture of the board, open the Board tab" } };
const TABS = ["overview", "checks", "board", "power", "decisions", "files"], SEV = ["critical", "high", "medium", "low", "info"];
const $ = s => document.querySelector(s), store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
const asked = new URLSearchParams(location.search).get("lang");
let lang = T[asked] ? asked : T[store.get("lang")] ? store.get("lang") : navigator.language.startsWith("id") ? "id" : "en";
let t = T[lang], list = [], p = null, seen = null, ui = { sev: "all", pick: null, pic: null, q: "" };

const NS = "http://www.w3.org/2000/svg", SVG = new Set(["svg", "path", "circle", "rect", "line"]);
function h(tag, attrs, ...kids) {
  const e = SVG.has(tag) ? document.createElementNS(NS, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat(9).filter(x => x != null && x !== false).map(x => x instanceof Node ? x : String(x)));
  return e;
}
const SHAPE = { good: ["--good", "M4 9.5l3.2 3.2L14 6"], ran: ["--soft", "M4 9.5l3.2 3.2L14 6"], bad: ["--bad", "M5 5l8 8M13 5l-8 8"], warn: ["--warn", "M9 4.5v5.5M9 13v.4"], serious: ["--serious", "M9 4.5v5.5M9 13v.4"], none: ["--soft", "M5 9h8"] };
function icon(kind, label) {
  const [c, d] = SHAPE[kind];
  const s = h("svg", { class: "ic", viewBox: "0 0 18 18", role: "img", "aria-label": label || "" }, h("circle", { cx: 9, cy: 9, r: 9 }), h("path", { d, fill: "none", "stroke-width": 2.2, "stroke-linecap": "round", "stroke-linejoin": "round" }));
  s.firstChild.style.fill = `var(${c})`; s.lastChild.style.stroke = kind === "warn" || kind === "serious" ? "#0b0b0b" : "#fff";
  return s;
}
const sevIcon = s => icon({ critical: "bad", high: "bad", medium: "serious", low: "warn" }[s] || "none", t.sev[s] || s);
const sec = (title, ...kids) => h("section", {}, title && h("h2", {}, title), kids);
const rows = items => h("ul", { class: "rows" }, items.map(([ic, ...body]) => h("li", {}, ic, h("div", {}, body))));
const url = path => `/file/${p.id}/` + path.split("/").map(encodeURIComponent).join("/");
const link = (path, text) => h("a", { href: url(path), target: "_blank", rel: "noopener" }, text || path);
const num = (v, n) => v == null ? "–" : v.toLocaleString(lang, { minimumFractionDigits: n, maximumFractionDigits: n });
const when = s => new Date(s * 1000).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" });
const text = v => v == null ? "" : Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : String(v);

function headline() {
  const r = p.review; if (!r) return t.unreadable;
  return r.now.stage ? t[r.now.code](`${r.now.stage} (${t.stage[r.now.stage - 1]})`) : t[r.now.code];
}
const stale = path => p.fresh.stale.some(x => x.path === path);
const oldTag = (yes, label) => yes && h("p", { class: "old" }, icon("warn"), label || t.old);
const errorBox = () => p.errors.length > 0 && sec(t.errors, rows(p.errors.map(e => [icon("bad", t.errors), h("b", {}, e.file), h("p", { class: "soft" }, e.text)])));

const views = {
  overview() {
    const r = p.review, wait = [];
    if (r) {
      if (r.now.code === "approve") wait.push([icon("warn"), t.approve(`${r.now.stage} (${t.stage[r.now.stage - 1]})`)]);
      for (const x of r.holds) wait.push([icon("bad"), t[x.code] ? t[x.code](x, t) : x.text]);
    }
    if (p.fresh.stale.length) wait.push([icon("warn"), t.oldList(p.fresh.stale.length), h("p", { class: "soft small" }, p.fresh.stale.map(x => x.path).join(", ")), h("p", { class: "soft small" }, t.oldWhy(when(p.fresh.changed)))]);
    else if (p.fresh.reports && !p.fresh.board) wait.push([icon("warn"), t.oldNo, h("p", { class: "soft small" }, t.oldNoWhy)]);
    if (p.unverified.length) wait.push([icon("warn"), t.unverified(p.unverified.length), h("p", { class: "soft small" }, p.unverified.join(", "))]);
    const req = Object.entries(p.requirements).filter(([, v]) => text(v)), done = [...p.decisions].reverse().slice(0, 4);
    return [stats(), h("div", { class: "two" }, h("div", {},
      sec(t.you, wait.length ? [rows(wait), h("p", { class: "soft small" }, t.tell)] : r ? rows([[icon("good"), t.nothing]]) : rows([[icon("bad"), t.unreadable]])),
      sec(t.req, req.length ? h("dl", {}, req.map(([k, v]) => [h("dt", {}, k.replaceAll("_", " ")), h("dd", {}, text(v))])) : h("p", { class: "soft" }, t.noReq))), h("div", {},
      r && sec(t.checks, rows(r.checks.map(c => [c.result && !c.skipped ? icon("ran", t.done) : icon(c.skipped ? "warn" : "none", c.skipped ? t.skipped : t.notRun), h("b", {}, t.check[c.name]), h("p", { class: "soft small clip" }, c.skipped ? `${t.skipped}: ${c.skipped}` : c.result || t.notRun)])), h("p", { class: "more" }, h("a", { href: "#checks" }, t.seeChecks))),
      sec(t.latest, done.length ? [h("ol", { class: "log" }, done.map(d => h("li", {}, h("span", { class: "soft small" }, [text(d.date), t.stage[d.stage - 1]].filter(Boolean).join(" · ")), h("p", { class: "clip" }, text(d.what))))), h("p", { class: "more" }, h("a", { href: "#decisions" }, t.allDec(p.decisions.length)))] : h("p", { class: "soft" }, t.noDec))))];
  },
  checks() {
    const j = p.judge, d = j && j.drc;
    return [p.review && sec(null, oldTag(p.fresh.stale.some(x => x.kind !== "order"), t.oldChecks), rows(p.review.checks.map(c => [c.result && !c.skipped ? icon("ran", t.done) : icon(c.skipped ? "warn" : "none", c.skipped ? t.skipped : t.notRun),
      h("h3", {}, t.check[c.name]), h("p", {}, c.result || (c.skipped ? "" : t.notRun)), c.skipped && h("p", {}, `${t.skipped}: ${c.skipped}`)])), h("p", { class: "soft small" }, t.ran)),
      j ? sec("pcb-judge", oldTag(stale(j.path)), rows([
        ...SEV.filter(s => j.counts[s]).map(s => [sevIcon(s), h("button", { onclick: () => { ui.sev = s; go("board"); } }, `${t.sev[s]}: ${j.counts[s]}`)]),
        d ? [icon(d.violations || d.unconnected ? "bad" : "good"), `${t.drc}: `, d.violations || d.unconnected ? t.drcBad(d) : t.drcOk] : [icon("warn"), t.drcNo]]),
        h("p", { class: "soft small" }, link(j.path), " · ", when(j.mtime)),
        j.not_judged.length > 0 && h("details", { open: true }, h("summary", {}, `${t.notJudged} (${j.not_judged.length})`), h("p", { class: "soft" }, t.notJudgedWhy), rows(j.not_judged.map(c => [icon("none"), h("b", {}, c.area), h("p", { class: "soft" }, c.detail)])))) : sec("pcb-judge", h("p", { class: "soft" }, t.noJudge)),
      p.kipi.length > 0 && sec(t.kFind, kipiRows(false), h("p", {}, h("button", { onclick: () => go("power") }, t.kOpen)))];
  },
  board() {
    const j = p.judge, pics = p.files.map(f => f.path).filter(x => /\.(png|jpe?g)$/i.test(x) && /^(docs|release|fab|analysis)\//.test(x) && !p.kipi.some(k => k.maps.some(m => m.path === x)));
    const options = [...(j && j.svg ? [j.svg] : []), ...pics];
    if (!options.includes(ui.pic)) ui.pic = options[0] || null;
    const f = j && j.findings.find(x => x.id === ui.pick), map = j && ui.pic === j.svg;
    const ring = map && f && f.at && h("svg", { viewBox: j.view.join(" "), "aria-hidden": "true" }, ["ring", "ring in"].map(c => h("circle", { class: c, cx: f.at[0], cy: f.at[1], r: 2.6 })));
    const shown = j ? j.findings.filter(x => ui.sev === "all" || x.severity === ui.sev).sort((a, b) => SEV.indexOf(a.severity) - SEV.indexOf(b.severity)) : [];
    const sevs = j ? ["all", ...SEV.filter(s => j.findings.some(x => x.severity === s))] : [];
    return [h("div", { class: "board" },
      sec(null, options.length ? [h("select", { "aria-label": t.board, onchange: e => { ui.pic = e.target.value; draw(); } }, options.map(o => h("option", { value: o, selected: o === ui.pic }, j && o === j.svg ? t.map : o))),
        h("div", { class: "pic" }, h("img", { src: `${url(ui.pic)}?v=${p.version}`, alt: map ? t.map : ui.pic, class: map ? "map" : null }), ring)] : h("p", { class: "soft" }, t.noPics)),
      sec(t.findings, j ? [oldTag(stale(j.path)), h("div", { class: "filters" }, sevs.map(s => h("button", { "aria-pressed": ui.sev === s ? "true" : "false", onclick: () => { ui.sev = s; draw(); } }, s === "all" ? t.all : t.sev[s]))),
        j.svg && h("p", { class: "soft small" }, t.pick),
        shown.map(x => h("button", { class: "finding", "data-key": x.id, "aria-pressed": x.id === ui.pick ? "true" : "false", onclick: () => { ui.pick = x.id; if (x.at && j.svg) ui.pic = j.svg; draw(); } }, sevIcon(x.severity),
          h("span", {}, h("b", {}, x.title), h("span", {}, x.evidence), x.id === ui.pick && h("span", {}, x.recommendation),
            h("span", { class: "soft small" }, [x.rule, t.sev[x.severity], x.net, x.layer, x.waived && t.waived, !x.at && t.noPlace].filter(Boolean).join(" · ")))))] : h("p", { class: "soft" }, t.noJudge)))];
  },
  power() {
    if (!p.kipi.length) return [sec(null, h("p", { class: "soft" }, t.noKipi))];
    const about = k => h("p", { class: "soft small" }, [k.ambient_c != null && `${t.air} ${num(k.ambient_c, 0)} °C, ${t.peak} ${num(k.peak_c, 0)} °C`, (k.set || []).length > 0 && `${t.setTo}: ${k.set.join(", ")}`, t.sim].filter(Boolean).join(" · "), " ", link(k.path));
    return [sec(t.kFind, kipiRows(true), h("p", { class: "soft small" }, t.sim)), kipiMaps(), ...runs().map(k => k.mode === "heat" ? heat(k, about) : k.mode === "dc" ? volts(k, about) : k.mode === "ac" ? impedance(k, about) : null)];
  },
  decisions() {
    const out = h("div", {}), box = h("input", { type: "search", placeholder: t.search, "aria-label": t.search, "data-key": "q", value: ui.q, oninput: e => { ui.q = e.target.value; fill(); } });
    const all = [...p.decisions].reverse();
    const fill = () => { const hit = all.filter(d => Object.values(d).some(v => text(v).toLowerCase().includes(ui.q.toLowerCase())));
      out.replaceChildren(hit.length ? h("ul", { class: "rows" }, hit.map(d => h("li", {}, d.source ? icon("none") : icon("warn", t.noSource), h("div", {}, h("b", {}, text(d.what)), d.why && h("p", {}, `${t.why}: ${text(d.why)}`),
        h("p", { class: "soft small" }, [text(d.date), d.stage && (t.stage[d.stage - 1] || text(d.stage)), d.source ? `${t.source}: ${text(d.source)}` : t.noSource].filter(Boolean).join(" · ")))))) : h("p", { class: "soft" }, t.none)); };
    fill();
    return [sec(null, p.decisions.length ? [box, out] : h("p", { class: "soft" }, t.noDec))];
  },
  files() {
    const groups = {}; for (const f of p.files) (groups[f.path.includes("/") ? f.path.split("/")[0] : ""] ??= []).push(f);
    const rank = g => ["release", "docs", "analysis", ""].indexOf(g) + 1 || 9;
    return [p.cut && sec(null, t.cut), ...Object.keys(groups).sort((a, b) => rank(a) - rank(b) || a.localeCompare(b)).map(g => h("section", {}, h("details", { open: rank(g) < 3 }, h("summary", {}, `${g || t.main} (${groups[g].length})`),
      h("div", { class: "scroll" }, h("table", {}, h("tbody", {}, groups[g].map(f => h("tr", {}, h("td", {}, link(f.path, g ? f.path.slice(g.length + 1) : f.path), stale(f.path) && icon("warn", t.old)), h("td", { class: "num soft" }, size(f.size)), h("td", { class: "num soft" }, when(f.mtime))))))))))];
  } };
// The picture that looks most like the finished board: a silkscreen or 3D view of the top, then any board picture, then the findings map.
function cover() {
  const pics = p.files.map(f => f.path).filter(x => /^(docs|release|fab|analysis)\/[^/]*\.(png|jpe?g)$/i.test(x));
  for (const like of [/(silk|3d|render)[^/]*top|top[^/]*(silk|3d|render)/i, /3d|render/i, /board[^/]*top|top[^/]*board/i, /board|routing|layout/i]) { const x = pics.find(f => like.test(f)); if (x) return x; }
  return p.judge && p.judge.svg;
}
function stats() {
  const j = p.judge, c = j && j.counts, d = j && j.drc, dc = p.kipi.filter(k => k.mode === "dc").flatMap(k => k.loads || []).filter(l => l.verdict), ok = dc.filter(l => l.verdict === "PASS").length;
  const hot = p.kipi.filter(k => k.mode === "heat").flatMap(k => k.parts || []).filter(q => q.junction_c != null).sort((a, b) => b.junction_c - a.junction_c)[0], n = c ? (c.critical || 0) + (c.high || 0) : 0;
  const one = (to, value, label, note, bad) => h("a", { class: "stat" + (value == null ? " none" : bad ? " bad" : ""), href: "#" + to }, h("strong", {}, value ?? "–"), h("b", {}, label), h("span", { class: "soft small" }, value == null ? t.notRun : note));
  return h("div", { class: "stats" }, one("board", c && n, t.serious, c && t.rest(c.medium || 0, c.low || 0, c.info || 0), n > 0),
    one("checks", d ? d.violations : null, t.drcHit, d && t.open2(d.unconnected), d && (d.violations || d.unconnected)),
    one("power", dc.length ? `${ok}/${dc.length}` : null, t.okVolt, t.okVoltOf, ok < dc.length),
    one("power", hot ? `${num(hot.junction_c, 0)} °C` : null, t.hotTop, hot && t.hotAt(hot.ref, hot.limit_c != null && num(hot.limit_c, 0)), hot && hot.verdict === "FAIL"));
}
const size = n => n < 1024 ? `${n} B` : n < 1048576 ? `${num(n / 1024, 0)} KB` : `${num(n / 1048576, 1)} MB`;

const runs = () => { const order = { heat: 0, dc: 1, ac: 2 }; return [...p.kipi].sort((a, b) => (order[a.mode] ?? 9) - (order[b.mode] ?? 9) || a.path.localeCompare(b.path)); };
const caseName = k => k.path.split("/").pop().replace(/(\.result)?\.json$/, "");
function kipiRows(full) {
  const out = runs().map(k => {
    const all = [...(k.loads || []).map(l => ({ n: l.name, v: l.verdict })), ...(k.parts || []).filter(q => q.limit_c != null).map(q => ({ n: q.ref, v: q.verdict }))];
    const bad = all.filter(x => x.v === "FAIL"), low = (k.loads || []).filter(l => l.volts != null && l.verdict).sort((a, b) => a.volts - b.volts)[0], none = (k.loads || []).filter(l => !l.verdict).length;
    const hot = (k.parts || []).filter(q => q.junction_c != null).sort((a, b) => b.junction_c - a.junction_c)[0], via = (k.vias || [])[0];
    const good = (k.loads || []).filter(l => l.verdict === "PASS").length;
    const say = k.mode === "ac" ? [k.vrm, t.noTarget] : [bad.length > 0 && t.kBad(bad.length, bad.map(x => x.n).join(", ")), good > 0 && t.kOk(good), none > 0 && t.kNone(none),
      k.mode === "heat" ? hot && t.kHot(hot.ref, num(hot.junction_c, 0)) : low && t.kLow(low.name, num(low.volts, 3)), k.mode === "heat" && t.kSpot(num(k.peak_c, 0)), full && via && t.kVia(num(via.amps, 2), num(via.x, 1), num(via.y, 1))];
    return [stale(k.path) ? icon("warn", t.old) : bad.length ? icon("bad", t.fail) : all.some(x => x.v === "PASS") ? icon("good", t.pass) : icon("none", t.noLimit), h("b", {}, `${caseName(k)}: ${{ dc: t.kind.voltage, heat: t.kind.temperature, ac: t.kind.impedance }[k.mode] || k.mode}`),
      h("p", {}, say.filter(Boolean).join(" · ")), oldTag(stale(k.path)), full && (k.set || []).length > 0 && h("p", { class: "soft small" }, `${t.setTo}: ${k.set.join(", ")}`), full && h("p", { class: "small" }, k.report ? link(k.report, k.mode === "ac" ? t.kRep : t.kRep3) : h("span", { class: "soft" }, t.kNoRep))];
  });
  const warn = {}; for (const k of runs()) for (const w of k.warnings || []) (warn[w] ??= []).push(caseName(k));
  if (full) for (const [w, where] of Object.entries(warn)) out.push([icon("warn", t.kWarn), h("b", {}, t.kWarn), h("p", {}, w), h("p", { class: "soft small" }, where.join(", "))]);
  return rows(out);
}
function kipiMaps() {
  const have = runs().filter(k => k.maps.length); if (!have.length) return null;
  const k = have.find(x => x.path === ui.run) || have[0], label = m => [t.kind[m.kind] || m.kind, m.group].filter(Boolean).join(": ");
  const what = [...new Set(k.maps.map(label))], now = what.includes(ui.what) ? ui.what : what[0];
  const pick = (name, list, value, set) => h("label", {}, name, " ", h("select", { "data-key": name, onchange: e => { set(e.target.value); draw(); } }, list.map(([v, s]) => h("option", { value: v, selected: v === value }, s))));
  return sec(t.kMaps, oldTag(stale(k.path)), h("div", { class: "filters" }, pick(t.kCase, have.map(x => [x.path, caseName(x)]), k.path, v => { ui.run = v; }), pick(t.kWhat, what.map(w => [w, w]), now, v => { ui.what = v; })),
    h("div", { class: "maps" }, k.maps.filter(m => label(m) === now).map(m => h("a", { href: url(m.path), target: "_blank", rel: "noopener" }, h("img", { src: `${url(m.path)}?v=${p.version}`, alt: `${label(m)} ${m.title}`, loading: "lazy" })))));
}
const verdict = v => v === "PASS" ? icon("good", t.pass) : v === "FAIL" ? icon("bad", t.fail) : icon("none", t.noLimit);
const swatch = (node, label) => h("span", {}, h("svg", { viewBox: "0 0 18 12", "aria-hidden": "true" }, node), label);
function meter(name, plot, value, v, note) {
  return h("div", { class: "meter", tabindex: 0, onpointermove: e => tip(note, e.clientX, e.clientY), onpointerleave: () => tip(), onblur: () => tip(),
    onfocus: e => { const b = e.target.getBoundingClientRect(); if (e.target.matches(":focus-visible")) tip(note, b.left + 40, b.bottom); } }, h("span", {}, name), plot, h("span", { class: "val" }, verdict(v), value));
}
function volts(k, about) {
  const L = k.loads || [], all = L.flatMap(l => [l.limit_low, l.limit_high, l.volts]).filter(v => v != null), lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * .04 || .1;
  const x = v => `${(v - lo + pad) / (hi - lo + 2 * pad) * 100}%`;
  return sec(`${t.volts}: ${caseName(k)}`, oldTag(stale(k.path)), about(k), h("p", { class: "key" }, swatch(h("rect", { class: "band", width: 18, height: 8, y: 2, rx: 2 }), t.range), swatch(h("circle", { class: "mark", cx: 9, cy: 6, r: 5 }), t.value)),
    L.map(l => { const a = l.limit_low ?? lo - pad, b = l.limit_high ?? hi + pad, bounded = l.limit_low != null || l.limit_high != null;
      return meter(l.name, h("svg", { class: "plot", "aria-hidden": "true" }, bounded && h("rect", { class: "band", x: x(a), width: `${(b - a) / (hi - lo + 2 * pad) * 100}%`, y: 8, height: 10, rx: 3 }), l.volts != null && h("circle", { class: "mark", cx: x(l.volts), cy: 13, r: 6 })),
        `${num(l.volts, 3)} V`, l.verdict, `${l.name}\n${num(l.volts, 3)} V, ${t.drop} ${num(l.drop_v * 1000, 1)} mV\n${bounded ? `${t.range}: ${num(l.limit_low, 2)}–${num(l.limit_high, 2)} V` : t.noLimit}`); }));
}
function heat(k, about) {
  const L = k.parts || [], air = k.ambient_c, top = Math.max(air + 10, ...L.flatMap(q => [q.junction_c, q.limit_c, q.board_c].filter(v => v != null))) * 1.04;
  const x = v => Math.max(0, Math.min(100, (v - air) / (top - air) * 100));
  return sec(`${t.heat}: ${caseName(k)}`, oldTag(stale(k.path)), about(k), h("p", { class: "key" }, swatch(h("rect", { class: "bar", width: 18, height: 8, y: 2, rx: 2 }), t.temp), swatch(h("line", { class: "limit", x1: 9, x2: 9, y1: 0, y2: 12 }), t.limit)),
    L.map(q => { const c = q.junction_c ?? q.board_c, kind = q.junction_c != null ? t.junction : t.boardT;
      return meter(q.ref, h("svg", { class: "plot", "aria-hidden": "true" }, h("rect", { class: "bar", x: 0, width: `${x(c)}%`, y: 8, height: 10, rx: 3 }), q.limit_c != null && h("line", { class: "limit", x1: `${x(q.limit_c)}%`, x2: `${x(q.limit_c)}%`, y1: 3, y2: 23 })),
        `${num(c, 0)} °C ${kind}${q.limit_c != null ? ` / ${num(q.limit_c, 0)}` : ""}`, q.verdict, `${q.ref}: ${num(q.watts * 1000, 0)} mW\n${t.boardT} ${num(q.board_c, 1)} °C${q.junction_c != null ? `, ${t.junction} ${num(q.junction_c, 0)} °C` : ""}\n${q.limit_c != null ? `${t.limit} ${num(q.limit_c, 0)} °C` : t.noLimit}`); }));
}
function impedance(k, about) {
  return sec(`${t.imp}: ${k.vrm}`, oldTag(stale(k.path)), about(k), h("p", { class: "soft small" }, t.noTarget), h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, [t.probe, t.worst, t.at].map(s => h("th", {}, s)))), h("tbody", {}, (k.probes || []).map(q => {
    let m = -1; q.hz.forEach((f, i) => { if (f < 1e8 && (m < 0 || q.ohm[i] > q.ohm[m])) m = i; });
    return h("tr", {}, h("td", {}, q.name), h("td", { class: "num" }, m < 0 ? "–" : `${num(q.ohm[m], 2)} Ω`), h("td", { class: "num" }, m < 0 ? "–" : q.hz[m] < 1e6 ? `${num(q.hz[m] / 1e3, 0)} kHz` : `${num(q.hz[m] / 1e6, 1)} MHz`)); })))));
}
function tip(s, x, y) { const e = $("#tip"); e.hidden = !s; if (!s) return; e.textContent = s; e.style.left = Math.min(x + 14, innerWidth - e.offsetWidth - 8) + "px"; e.style.top = Math.min(y + 14, innerHeight - e.offsetHeight - 8) + "px"; }

const tab = () => TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview";
const go = x => { if (tab() === x) draw(); else location.hash = x; };
const GLYPH = { overview: "M3 8l6-5 6 5v7H3z", checks: "M3 9.5l4 4L15 5", board: "M3 3h12v12H3zM7 7h4v4H7z", power: "M10 2L4 10h4l-1 6 6-8H9z", decisions: "M3 4h12M3 9h12M3 14h7", files: "M4 2h7l3 3v11H4zM11 2v3h3", find: "M12 12l4 4M13 7.5a5.500 5.500 0 1 1-11 0 5.500 5.500 0 0 1 11 0z", library: "M3 3h3v12H3zM8 3h3v12H8zM13 4l2.500 11" };
function drawNav() {
  const at = place(), here = at.on ? (at.view === "find" ? "find" : "library") : tab(), e = $("#nav"), key = e.contains(document.activeElement) && document.activeElement.dataset.key;
  const item = (k, href, label, n) => h("a", { href, "data-key": "nav-" + k, "aria-current": k === here ? "page" : null }, h("svg", { class: "gl", viewBox: "0 0 18 18", "aria-hidden": "true" }, h("path", { d: GLYPH[k] })), label, n > 0 && h("span", { class: "n" }, n));
  const count = p ? { board: p.judge ? p.judge.findings.length : 0, decisions: p.decisions.length, files: p.files.length } : {};
  e.setAttribute("aria-label", t.main);
  e.replaceChildren(...TABS.map(x => item(x, "#" + x, t[x], count[x])), h("h2", {}, t.lookup), item("find", "#sheets" + (D.asked ? "/find/" + encodeURIComponent(D.asked) : ""), S[lang].find), item("library", "#sheets/library", S[lang].library));
  if (key) e.querySelector(`[data-key="${key}"]`)?.focus({ preventScroll: true });
  const on = e.querySelector("[aria-current]"); if (on && e.scrollWidth > e.clientWidth) e.scrollLeft = on.offsetLeft - e.offsetLeft - 40;
}
function draw() {
  tip(); document.documentElement.lang = lang; $("#lang").textContent = t.other; $("[data-t=project]").textContent = t.project; drawNav();
  if (place().on) return drawSheets();
  if (!p) { document.title = "boardsmith"; $("#main").replaceChildren(h("div", { class: "page" }, sec(null, t.empty))); return; }
  const key = document.activeElement?.dataset?.key, here = tab(), r = p.review, old = oldTag(r && r.stages[6].done && p.fresh.stale.length > 0, t.oldHead), pic = here === "overview" && cover();
  document.title = `${p.name}: ${t[here]}`;
  const top = here !== "overview" ? null : h("div", { class: "hero" }, h("div", { class: pic ? "page in" : "page" }, h("div", {}, h("h1", {}, p.name), h("p", { class: "lead" }, headline()), old,
    r && h("ol", { class: "stages" }, r.stages.map(s => { const wait = s.done && s.gated && !s.approved;
      return h("li", { class: wait ? "wait" : s.done ? "done" : r.now.stage === s.n ? "now" : null }, h("b", {}, t.stage[s.n - 1]), h("span", {}, wait ? t.needs : s.gated && s.done ? t.approved : s.done ? t.done : t.open)); }))),
    pic && h("a", { class: "cover", href: "#board", "aria-label": t.front }, h("img", { src: `${url(pic)}?v=${p.version}`, alt: "" }))));
  $("#main").replaceChildren(...[top, h("div", { class: "page" }, !top && [h("h1", {}, t[here]), h("p", { class: "lead soft" }, `${p.name}. ${headline()}`), old], errorBox(), views[here]())].filter(Boolean));
  if (key) document.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
}
const get = async path => { const r = await fetch(path); if (!r.ok) throw new Error(r.status); return r.json(); };
const live = ok => { const e = $("#live"); e.className = ok ? "" : "off"; e.textContent = seen ? (ok ? t.updated : t.off)(seen.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" })) : ""; };
let first = true;
async function load(id) {
  list = await get("/api/projects");
  const want = list.find(x => x.id === id) || list.find(x => x.id === store.get("project")) || list[0];
  $("#project").replaceChildren(...list.map(x => h("option", { value: x.id, selected: want && x.id === want.id }, list.filter(y => y.name === x.name).length > 1 ? `${x.name} (${x.folder})` : x.name)));
  if (want) { p = await get("/api/project/" + want.id); p.id = want.id; store.set("project", want.id); } else p = null;
  seen = new Date(); if (!place().on || first) draw(); else drawNav(); first = false; live(true);
}
$("#project").onchange = e => { ui = { sev: "all", pick: null, pic: null, q: "" }; load(e.target.value).catch(() => live(false)); };
$("#lang").onclick = () => { lang = lang === "id" ? "en" : "id"; t = T[lang]; store.set("lang", lang); draw(); live(true); };
addEventListener("hashchange", () => { if (place().on) { scrollTo(0, 0); draw(); sheetsOpen(); } else { scrollTo(0, 0); draw(); } });
async function poll() {
  try { if (!p || (await get("/api/version/" + p.id)).version !== p.version) await load(p && p.id); else live(true); } catch { live(false); }
  setTimeout(poll, 3000);
}
if (place().on) { draw(); sheetsOpen(); }
load().catch(() => live(false)).finally(() => setTimeout(poll, 3000));
