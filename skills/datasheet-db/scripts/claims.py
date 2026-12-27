"""Is this value really written on that page? Compares a value and a copied quote with the text of a PDF page.

OK    the quote stands on the page as copied, and the value (with its sign and unit) is in the quote
LOOK  the text cannot decide: the page is a scan, or the quote was given in pieces. Look at the picture
NO    the value or the quote is not there

It proves that the words are on the page, not that they are the right row or column (min, typ, max)."""
import re, unicodedata
from decimal import Decimal

OK, LOOK, NO = "OK", "LOOK", "NO"
LOW_TEXT = 40       # characters; a page below this is a scan, a drawing or blank
NUM = r"\d+(?:\.\d+)?|\.\d+"
UNIT = re.compile(r"\s*((?:[umkMGnp]?(?:V|A|W|Hz|Ω|F|H|s)|dBm|dBc|dB|°C|%|ppm))(?![\w/])")


def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub("[\u2010-\u2015\u2212\uf02d]", "-", s).replace("+/-", "±").replace("\u03bc", "u").replace("\u2126", "Ω")
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)          # 1,000 is a thousand
    return " ".join(s.split())


def unit_name(u):
    u = re.sub(r"(?i)ohms?$", "Ω", norm(u)); return {"C": "°C", "degC": "°C", "deg C": "°C", "° C": "°C"}.get(u, u)


def numbers(s):
    """[(signed value, end)] in normalised text. A dash between two numbers is a range, not a minus; LDO100 holds no value."""
    out = []
    for m in re.finditer(rf"(?<![A-Za-z\d.])(?:{NUM})", s):
        before = s[:m.start()]
        minus = before.endswith("-") and not re.search(r"\d-$", before)
        if re.search(r"[A-Za-z]\d*-$", before) and not re.search(r"(?:^|\s)[A-Za-z]{1,4}-$", before): minus = False
        out.append((Decimal(m.group()) * (-1 if minus else 1), m.end()))
    return out


def pattern(quote):
    """A regular expression for the quote that forgives line breaks and spaces, but keeps every number whole."""
    parts, prev = [], None
    for m in re.finditer(rf"\s+|{NUM}|.", quote):
        t = m.group()
        if t.isspace(): prev = prev and (prev[0], True); continue
        num = t[-1].isdigit()
        if prev: parts.append(r"\s+" if prev[1] and prev[0] and num else r"\s*")
        parts.append(re.escape(t)); prev = (num, False)
    head = r"(?<!\d)(?<!\d\.)" if re.match(r"\.?\d", quote) else (r"(?<!\w)" if quote[:1].isalnum() else "")
    tail = r"(?!\d)(?!\.\d)" if quote[-1:].isdigit() else (r"(?!\w)" if quote[-1:].isalnum() else "")
    return re.compile(head + "".join(parts) + tail, re.I)


def pieces(quote):
    return [p for p in (x.strip() for x in re.split(r"\.{3,}|…", quote or "")) if p]


def on_page(quote, page):
    """How many pieces the quote has when all of them stand on the page in this order; 0 when they do not."""
    at, ps, page = 0, [norm(p) for p in pieces(quote)], norm(page)
    for p in ps:
        m = pattern(p).search(page, at)
        if not m: return 0
        at = m.end()
    return len(ps)


def judge(pages, n, value, quote, unit=None, rows=""):
    """(OK | LOOK | NO, reason). `pages` is the text of every page of the document, `rows` that page read row by row."""
    if not 1 <= n <= len(pages): return NO, f"the document has {len(pages)} pages"
    q, v = norm(" ".join(pieces(quote))), norm(value)
    if not v: return NO, "no value given"
    if not re.search(r"[^\W\d_]", q): return NO, "the quote needs words around the value: copy the row or the sentence"
    want, have = [x for x, _ in numbers(v)], numbers(q)
    lost = [str(x) for x in want if x not in [h for h, _ in have]]
    if lost: return NO, f"{', '.join(lost)} is not in the quote; give the value as printed, with its sign"
    if not want and not pattern(v).search(q): return NO, f"'{v}' is not in the quote"
    if unit:
        u = unit_name(unit)
        found = {m.group(1) for x, end in have if x in want for m in [UNIT.match(q, end)] if m}
        found -= {m.group(1) for _, end in numbers(v) for m in [UNIT.match(v, end)] if m and m.group(1) != u}      # 3.3 ±5 %
        if UNIT.fullmatch(u) and found and u not in found: return NO, f"the quote says {', '.join(sorted(found))}, not {u}"
    if len(pages[n - 1].strip()) < LOW_TEXT: return LOOK, "this page has no readable text; look at its picture"
    k = on_page(quote, rows or pages[n - 1])
    if not k and rows and on_page(quote, pages[n - 1]):     # column by column, a name can stand next to another row's value
        return LOOK, "these words are on the page, but not in one row; copy the row as `page` prints it, or look at the picture"
    if not k:
        other = [i for i, p in enumerate(pages, 1) if on_page(quote, p)]
        return NO, f"the quote is not on p.{n}" + (f"; it is on p.{', p.'.join(map(str, other[:3]))}" if other else "; copy it exactly as `page` prints it")
    if k > 1: return LOOK, "the pieces of the quote are on the page, but not side by side; look at the picture to see that they belong together"
    split = " The quote runs over several lines: be sure that the value belongs to your row." if rows and not any(on_page(quote, x) for x in rows.splitlines()) else ""
    rest = [str(x) for x, _ in have if x not in want]
    return OK, "the value stands in this quote on the page." + (f" The quote also holds {', '.join(dict.fromkeys(rest))}: be sure that yours is the right column." if want and rest else "") + split
