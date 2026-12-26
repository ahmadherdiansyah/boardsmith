"use strict";
// The datasheet half of the page. Uses h, icon, sec, rows, num, store and lang from app.js, all at call time.
const S = {
  id: { projects: "Proyek", sheets: "Datasheet", find: "Cari", library: "Pustaka", ask: "Apa yang ingin Anda ketahui?", label: "Nomor komponen dan yang dicari", group: "Kelompok", every: "Semua kelompok", go: "Cari", recent: "Pencarian terakhir",
    hint: "Tulis nomor komponennya, lalu yang dicari, misalnya \"arus bocor BAT54\". Kalau tidak ketemu, coba istilah Inggris seperti di datasheet.",
    fact: "Nilai yang sudah diperiksa", more: (n, m) => `${n} nilai tersimpan lainnya untuk ${m}`, best: "Halaman yang paling cocok", page: "hal.", lead: "Ini petunjuk, bukan jawaban. Baca halamannya sebelum memakai angkanya.",
    prev: "Halaman sebelumnya", next: "Halaman berikutnya", of: (a, b) => `${a} dari ${b}`, open: "Buka PDF", copy: "Salin sumber", copied: "Sumber tersalin", copyNo: "Tidak bisa menyalin", noPic: "Halaman ini tidak bisa digambar. Buka PDF-nya.", loading: "Memuat…", pageAlt: (f, n) => `${f}, halaman ${n}`,
    unknown: x => `${x} belum ada di pustaka`, unknownWhy: "Halaman tentang komponen lain tidak ditampilkan, karena angkanya bisa salah untuk komponen ini. Untuk menambahkannya, minta Claude mencarikan datasheet-nya.", anyway: "Cari di semua komponen", others: x => `${x} belum ada di pustaka. Halaman di bawah ini tentang komponen lain.`,
    nothing: "Tidak ada halaman yang cocok", nothingWhy: "Coba istilah Inggris yang dipakai datasheet, atau lihat daftar di Pustaka.", scan: x => `Datasheet ${x.mpn} ini tidak bisa dicari`, scanWhy: x => `${x.file} berupa gambar di ${x.blank} dari ${x.pages} halaman. Buka dan lihat langsung.`,
    all: n => `Semua (${n})`, bad: n => `Tidak bisa dicari (${n})`, filter: "Saring nama komponen atau berkas", part: "Komponen", file: "Berkas", pages: "Halaman", facts: "Nilai tersimpan", noFact: "belum ada", noPart: "tanpa komponen", why: "Sebab", badWhy: "PDF ini berupa gambar, jadi teksnya tidak terbaca komputer dan pencarian tidak menemukannya. Buka dan lihat langsung.", badNone: "Semua PDF bisa dicari.", blank: (a, b) => a >= b ? "Semua halaman berupa gambar" : `${a} dari ${b} halaman berupa gambar`, lost: "Berkas tidak ditemukan", other: "Lainnya",
    back: "Kembali ke pustaka", param: "Parameter", value: "Nilai", cite: "Sumber", noFacts: "Belum ada nilai yang disimpan untuk komponen ini.", addFact: "Untuk menambah nilai, minta Claude membacanya dari datasheet.", used: "Dipakai di proyek", unused: "Belum tercatat dipakai di proyek.", here: x => `Cari di ${x}`, noSuch: "Komponen ini tidak ada di pustaka.", sheet: "Datasheet", n: n => `${n} halaman`,
    lag: n => `${n} dokumen baru belum bisa dicari. Minta Claude menjalankan satu pencarian datasheet agar daftarnya diperbarui.`,
    err: { no_skill: "Skill datasheet-db tidak terpasang, atau versinya terlalu lama.", no_library: "Pustaka datasheet belum dibuat. Minta Claude menyiapkannya dengan skill datasheet-db.", no_index: "Isi pustaka belum disiapkan untuk pencarian. Minta Claude menjalankan satu pencarian datasheet.", off: "Pustaka tidak bisa dibaca saat ini." } },
  en: { projects: "Projects", sheets: "Datasheets", find: "Search", library: "Library", ask: "What do you want to know?", label: "Part number and what you are looking for", group: "Group", every: "All groups", go: "Search", recent: "Recent searches",
    hint: "Use the datasheet's own English terms, for example \"dropout voltage\" or \"absolute maximum\".",
    fact: "Checked value", more: (n, m) => `${n} more recorded values for ${m}`, best: "Best matching pages", page: "p.", lead: "These are leads, not answers. Read the page before you use a number.",
    prev: "Previous page", next: "Next page", of: (a, b) => `${a} of ${b}`, open: "Open PDF", copy: "Copy source", copied: "Source copied", copyNo: "Could not copy", noPic: "This page cannot be drawn. Open the PDF.", loading: "Loading…", pageAlt: (f, n) => `${f}, page ${n}`,
    unknown: x => `${x} is not in the library`, unknownWhy: "Pages about other parts are not shown, because their numbers may be wrong for this one. To add it, ask Claude to get its datasheet.", anyway: "Search all parts", others: x => `${x} is not in the library. The pages below are about other parts.`,
    nothing: "No page matches", nothingWhy: "Try the English terms the datasheet uses, or look through the Library.", scan: x => `This ${x.mpn} datasheet cannot be searched`, scanWhy: x => `${x.file} is a picture on ${x.blank} of ${x.pages} pages. Open it and look.`,
    all: n => `All (${n})`, bad: n => `Not searchable (${n})`, filter: "Filter by part or file name", part: "Part", file: "File", pages: "Pages", facts: "Recorded values", noFact: "none yet", noPart: "no part", why: "Reason", badWhy: "These PDFs are pictures, so a computer cannot read their text and search does not find them. Open them and look.", badNone: "Every PDF can be searched.", blank: (a, b) => a >= b ? "Every page is a picture" : `${a} of ${b} pages are pictures`, lost: "File not found", other: "Other",
    back: "Back to the library", param: "Parameter", value: "Value", cite: "Source", noFacts: "No values recorded for this part yet.", addFact: "To add one, ask Claude to read it from the datasheet.", used: "Used in projects", unused: "No recorded use in a project.", here: x => `Search ${x}`, noSuch: "This part is not in the library.", sheet: "Datasheet", n: n => `${n} pages`,
    lag: n => `${n} new documents cannot be searched yet. Ask Claude to run one datasheet search to bring the index up to date.`,
    err: { no_skill: "The datasheet-db skill is not installed, or is too old.", no_library: "There is no datasheet library yet. Ask Claude to set it up with the datasheet-db skill.", no_index: "The library is not ready for search yet. Ask Claude to run one datasheet search.", off: "The library cannot be read right now." } } };

const D = { lib: null, q: "", cat: "", res: null, asked: null, at: null, copied: "", group: null, filter: "", bad: false, turn: 0 };
const place = () => { const [a, b, ...c] = location.hash.slice(1).split("/"); let rest = c.join("/"); try { rest = decodeURIComponent(rest); } catch {} return { on: a === "sheets", view: ["library", "part"].includes(b) ? b : "find", rest }; };
const toSheets = (view, rest) => { const x = "#sheets" + (view ? "/" + view + (rest ? "/" + encodeURIComponent(rest) : "") : ""); if (location.hash === x) sheetsOpen(); else location.hash = x; };
const bad = d => d.missing || d.blank * 2 > d.pages;
const recent = () => { try { const x = JSON.parse(store.get("asked")); return Array.isArray(x) ? x.filter(q => typeof q === "string").slice(0, 5) : []; } catch { return []; } };
const pdfLink = (doc, label) => h("a", { class: "btn", href: `/sheet/${doc}/file`, target: "_blank", rel: "noopener", "aria-label": label && `${S[lang].open}: ${label}` }, S[lang].open);
const partLink = mpn => h("a", { href: "#sheets/part/" + encodeURIComponent(mpn) }, h("b", {}, mpn));
const table = (head, body) => h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, head.map(x => h("th", { scope: "col" }, x)))), h("tbody", {}, body)));
const message = (title, text, ...more) => h("section", { class: "say" }, h("h2", {}, title), text && h("p", {}, text), more);

async function sheetsOpen() {
  const at = place(), turn = ++D.turn;
  if (at.view === "find") {
    if (at.rest !== (D.asked ?? "")) { D.q = at.rest; D.res = null; D.asked = at.rest || null; D.at = null; }
  }
  drawSheets();
  const failed = () => ({ error: "off" });
  if (at.view === "find" && D.asked && !D.res) {
    const r = await get("/api/ask?" + new URLSearchParams({ q: D.asked, category: D.cat })).catch(failed);
    if (turn !== D.turn) return;
    D.res = r; D.at = r.pages && r.pages[0] ? { doc: r.pages[0].doc, page: r.pages[0].page } : null;
    if (!r.error) store.set("asked", JSON.stringify([D.asked, ...recent().filter(x => x !== D.asked)].slice(0, 5)));
    drawSheets();
  }
  const lib = await get("/api/library").catch(failed);
  if (turn !== D.turn) return;
  if (JSON.stringify(lib) !== JSON.stringify(D.lib)) { D.lib = lib; drawSheets(); }
}

function finder() {
  const s = S[lang], r = D.res, groups = D.lib && D.lib.docs ? [...new Set(D.lib.docs.map(d => d.category.split("/")[0]))].filter(Boolean) : [];
  const search = () => { const q = D.q.trim(); if (!q) return; D.asked = null; D.res = null; toSheets("find", q); };
  const old = recent();
  return [h("h1", {}, s.ask),
    h("form", { class: "ask", role: "search", onsubmit: e => { e.preventDefault(); search(); } },
      h("label", { class: "wide" }, h("span", {}, s.label), h("input", { type: "search", "data-key": "ask", maxlength: 300, value: D.q, autocomplete: "off", oninput: e => { D.q = e.target.value; } })),
      h("label", {}, h("span", {}, s.group), h("select", { "data-key": "cat", onchange: e => { D.cat = e.target.value; if (D.asked) search(); } }, [["", s.every], ...groups.map(g => [g, g])].map(([v, x]) => h("option", { value: v, selected: v === D.cat }, x)))),
      h("button", { class: "main", type: "submit", "data-key": "go" }, s.go)),
    old.length > 0 && h("p", { class: "recent" }, h("span", { class: "soft small" }, s.recent), old.map(q => h("button", { type: "button", class: "chip", onclick: () => { D.asked = null; D.res = null; toSheets("find", q); } }, q))),
    D.lib && D.lib.unindexed > 0 && !(r && r.error) && h("p", { class: "old" }, icon("warn"), s.lag(D.lib.unindexed)),
    !D.asked ? h("p", { class: "soft" }, s.hint) : !r ? h("p", { class: "soft", role: "status" }, s.loading) : r.error ? message(s.err[r.error] || s.err.off) : answer(r)];
}
function answer(r) {
  const s = S[lang], names = r.unknown.join(", ");
  const known = [r.facts.slice(0, 3).map(f => h("div", { class: "fact" }, h("span", { class: "small" }, s.fact), h("strong", {}, [f.value, f.unit].filter(Boolean).join(" ")), h("span", {}, [`${f.mpn}: ${f.param}`, f.cond].filter(Boolean).join(", ")), h("span", { class: "small" }, f.cite))),
    r.more_facts > 0 && h("p", { class: "small gap" }, r.parts.map(m => h("a", { href: "#sheets/part/" + encodeURIComponent(m) }, s.more(r.more_facts, m))).slice(0, 1)),
    r.scans.map(x => h("div", { class: "note" }, h("b", {}, s.scan(x)), h("p", {}, s.scanWhy(x)), pdfLink(x.doc, x.file)))];
  if (!r.pages.length && r.unknown.length) return message(s.unknown(names), s.unknownWhy, h("p", {}, h("button", { type: "button", onclick: everything }, s.anyway)));
  if (!r.pages.length) return [known, message(s.nothing, s.nothingWhy)];
  const on = p => D.at && p.doc === D.at.doc && p.page === D.at.page;
  return h("div", { class: "found" }, h("div", {}, r.unknown.length > 0 && h("p", { class: "old" }, icon("warn"), s.others(names)), known, h("h2", {}, s.best),
    h("div", { class: "hits" }, r.pages.map((p, i) => h("button", { type: "button", "data-key": "hit" + i, "aria-pressed": on(p) ? "true" : "false", onclick: () => { D.at = { doc: p.doc, page: p.page }; D.copied = ""; drawSheets(); if (innerWidth <= 820) $(".view").scrollIntoView(); } },
      h("span", { class: "no" }, s.page, h("b", {}, p.page)), h("span", {}, h("b", {}, p.file), h("span", {}, p.snippet.map(([x, m]) => m ? h("mark", {}, x) : x)))))),
    h("p", { class: "soft small gap" }, s.lead)), viewer(r));
}
async function everything() {
  const turn = ++D.turn, r = await get("/api/ask?" + new URLSearchParams({ q: D.asked, category: D.cat, all: 1 })).catch(() => ({ error: "off" }));
  if (turn !== D.turn) return;
  D.res = r; D.at = r.pages && r.pages[0] ? { doc: r.pages[0].doc, page: r.pages[0].page } : null; drawSheets();
}
function viewer(r) {
  const s = S[lang], { doc, page } = D.at, d = D.lib && D.lib.docs && D.lib.docs.find(x => x.id === doc), file = d ? d.file : r.pages.find(p => p.doc === doc).file, last = d ? d.pages : page;
  const step = (n, label, path) => h("button", { type: "button", class: "step", "data-key": "step" + n, "aria-label": label, disabled: page + n < 1 || page + n > last, onclick: () => { D.at = { doc, page: page + n }; D.copied = ""; drawSheets(); } }, h("svg", { viewBox: "0 0 18 18", "aria-hidden": "true" }, h("path", { d: path })));
  const pic = h("div", { class: "paper" }), img = h("img", { src: `/sheet/${doc}/${page}.png`, alt: s.pageAlt(file, page), onerror: () => pic.replaceChildren(h("p", { class: "soft" }, s.noPic)) });
  pic.append(img);
  get(`/api/words/${doc}/${page}?` + new URLSearchParams({ q: r.question })).then(w => pic.contains(img) && pic.append(h("svg", { viewBox: "0 0 1 1", preserveAspectRatio: "none", "aria-hidden": "true" }, w.map(([x, y, a, b]) => h("rect", { x, y, width: a, height: b }))))).catch(() => {});
  const copy = () => navigator.clipboard.writeText(`${file} ${s.page} ${page}`).then(() => s.copied, () => s.copyNo).then(x => { D.copied = x; drawSheets(); });
  return h("section", { class: "view" }, h("div", { class: "bar2" }, h("b", {}, file), step(-1, s.prev, "M11 3L5 9l6 6"), h("span", {}, s.of(page, last)), step(1, s.next, "M7 3l6 6-6 6"),
    h("button", { type: "button", "data-key": "copy", onclick: copy }, D.copied || s.copy), pdfLink(doc)), pic);
}

function shelf(at) {
  const s = S[lang], L = D.lib, worse = L.docs.filter(bad), facts = Object.fromEntries(L.parts.map(p => [p.mpn, p.facts.length])), main = d => d.category.split("/")[0] || s.other;
  const groups = {}; for (const d of L.docs) groups[main(d)] = (groups[main(d)] || 0) + 1;
  const group = groups[at.rest] ? at.rest : Object.keys(groups).sort()[0], list = h("div", {});
  const fill = () => { const q = D.filter.trim().toLowerCase(), hit = L.docs.filter(d => q ? [d.file, ...d.parts].some(x => x.toLowerCase().includes(q)) : main(d) === group), subs = {};
    for (const d of hit) (subs[d.category || s.other] ??= []).push(d);
    list.replaceChildren(...(hit.length ? Object.entries(subs).flatMap(([c, ds]) => [h("h3", {}, q ? c : c.split("/").slice(1).join("/") || c, " ", h("span", { class: "soft" }, ds.length)),
      table([s.part, s.file, s.pages, s.facts], ds.map(d => { const n = d.parts.reduce((a, m) => a + facts[m], 0); return h("tr", {}, h("td", {}, d.parts.length ? d.parts.map((m, i) => [i > 0 && ", ", partLink(m)]) : h("span", { class: "soft" }, s.noPart)),
        h("td", {}, d.missing ? [d.file, " ", h("span", { class: "soft" }, s.lost)] : h("a", { href: `/sheet/${d.id}/file`, target: "_blank", rel: "noopener" }, d.file)), h("td", { class: "num" }, d.pages), h("td", { class: "num" }, n || h("span", { class: "soft" }, s.noFact))); }))]) : [h("p", { class: "soft" }, t.none)])); };
  fill();
  return [h("h1", {}, s.library), h("div", { class: "filters top" }, [[false, s.all(L.docs.length)], [true, s.bad(worse.length)]].map(([v, x]) => h("button", { type: "button", "data-key": "bad" + v, "aria-pressed": D.bad === v ? "true" : "false", onclick: () => { D.bad = v; drawSheets(); } }, x))),
    D.bad ? sec(null, h("p", { class: "gap" }, worse.length ? s.badWhy : s.badNone), worse.length > 0 && table([s.file, s.why, s.sheet], worse.map(d => h("tr", {}, h("td", {}, h("b", {}, d.file)), h("td", {}, d.missing ? s.lost : s.blank(d.blank, d.pages)), h("td", {}, !d.missing && pdfLink(d.id, d.file)))))) :
    h("div", { class: "shelf" }, h("section", { class: "groups" }, Object.keys(groups).sort().map(g => h("a", { href: "#sheets/library/" + encodeURIComponent(g), "aria-current": g === group && !D.filter ? "true" : null, onclick: () => { D.filter = ""; } }, h("span", {}, g), h("span", { class: "soft" }, groups[g])))),
      sec(null, h("label", { class: "filter" }, h("span", { class: "soft small" }, s.filter), h("input", { type: "search", "data-key": "filter", value: D.filter, oninput: e => { D.filter = e.target.value; fill(); } })), list))];
}
function part(at) {
  const s = S[lang], p = D.lib.parts.find(x => x.mpn === at.rest), back = g => h("p", {}, h("a", { href: "#sheets/library" + (g ? "/" + encodeURIComponent(g) : "") }, s.back));
  if (!p) return [back(), message(s.noSuch)];
  const docs = D.lib.docs.filter(d => p.docs.includes(d.id)), used = {}; for (const u of p.usage) (used[u.project] ??= []).push(u.note ? `${u.ref} (${u.note})` : u.ref);
  return [back((docs[0] ? docs[0].category : "").split("/")[0]), h("div", { class: "title" }, h("div", {}, h("h1", {}, p.mpn), h("p", { class: "lead" }, [p.description || (docs[0] && docs[0].category), p.maker, p.package, p.lcsc && `LCSC ${p.lcsc}`].filter(Boolean).join(", "))),
      h("button", { type: "button", class: "main", onclick: () => { D.q = p.mpn + " "; D.asked = null; D.res = null; toSheets("find"); setTimeout(() => { const e = $("[data-key=ask]"); if (e) { e.focus(); e.setSelectionRange(D.q.length, D.q.length); } }, 50); } }, s.here(p.mpn))),
    h("div", { class: "partview" }, sec(s.fact, p.facts.length ? table([s.param, s.value, s.cite], p.facts.map(f => h("tr", {}, h("td", {}, f.param, f.cond && h("div", { class: "soft small" }, f.cond)), h("td", {}, h("b", { class: "big" }, [f.value, f.unit].filter(Boolean).join(" "))), h("td", {}, f.cite)))) : h("p", {}, s.noFacts), h("p", { class: "soft small gap" }, s.addFact)),
      h("div", {}, sec(s.sheet, rows(docs.map(d => [icon(bad(d) ? "warn" : "ran", ""), h("b", {}, d.file), h("p", { class: "soft small" }, d.missing ? s.lost : bad(d) ? s.blank(d.blank, d.pages) : s.n(d.pages)), !d.missing && pdfLink(d.id, d.file)]))),
        sec(s.used, Object.keys(used).length ? Object.entries(used).map(([k, v]) => [h("b", {}, k), h("p", {}, v.join(", "))]) : h("p", { class: "soft" }, s.unused))))];
}

function drawSheets() {
  const at = place(); if (!at.on) return;
  const s = S[lang], key = document.activeElement?.dataset?.key, here = at.view === "find" ? "find" : "library", e = document.activeElement, sel = key && e.type === "search" ? [e.selectionStart, e.selectionEnd] : null;
  document.title = `${s.sheets}: ${s[here]}`;
  const body = at.view === "find" ? finder() : !D.lib ? h("p", { class: "soft", role: "status" }, s.loading) : D.lib.error ? message(s.err[D.lib.error] || s.err.off) : at.view === "part" ? part(at) : shelf(at);
  $("#main").replaceChildren(h("nav", { "aria-label": s.sheets }, ["find", "library"].map(x => h("a", { href: x === "find" ? "#sheets" + (D.asked ? "/find/" + encodeURIComponent(D.asked) : "") : "#sheets/library", "aria-current": x === here ? "page" : null }, s[x]))), h("div", { class: "sheets" }, body));
  if (key) { const n = document.querySelector(`[data-key="${CSS.escape(key)}"]`); if (n) { n.focus({ preventScroll: true }); if (sel) n.setSelectionRange(...sel); } }
}
