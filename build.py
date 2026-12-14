#!/usr/bin/env python3
"""Schwarzbuch 2026 – Build: content/*/*.md -> book.html -> book.pdf
Zwei Durchläufe: 1) rendern + Seitenzahlen per Marker ermitteln, 2) Inhaltsverzeichnis befüllen."""
import re, glob, html, io, sys, datetime as dt
from pathlib import Path
import qrcode, qrcode.image.svg
from pypdf import PdfReader
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
_POS = [a for a in sys.argv[1:] if not a.startswith("--")]
VORWORT = _POS[0] if _POS else "schwarz"   # Empfänger: schwarz | chrzanowski | vorstand
DRUCK = "--druck" in sys.argv               # Druckfassung: Anrede + Unterschrift bleiben frei (werden von Hand ergänzt)
OUTFILE = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--out=")), "Schwarzbuch_2026.pdf")
CHAPTER_BG = "g-dark"   # Kapitelseiten: "g-dark" (blau) oder "g-light" (hell)
LEITMOTIV = "Verantwortung übernehmen, Deutschlands Wirtschaft stärken, Europas Zukunft gestalten."
MONATE = ["Januar","Februar","März","April","Mai","Juni","Juli","August","September","Oktober","November","Dezember"]
MON3 = ["JAN","FEB","MÄR","APR","MAI","JUN","JUL","AUG","SEP","OKT","NOV","DEZ"]
E = html.escape

def svg(name, fill="currentColor"):
    s = (ROOT/"assets"/name).read_text()
    s = re.sub(r'<\?xml.*?\?>|<!DOCTYPE.*?>', '', s, flags=re.S)
    return s.replace("fill:rgb(59,69,242)", f"fill:{fill}").replace('width="100%" height="100%"', '')

def qr(url):
    q = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_L)
    q.add_data(url); q.make()
    img = q.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    b = io.BytesIO(); img.save(b)
    return re.sub(r'<\?xml.*?\?>', '', b.getvalue().decode())

def parse(path, web=False):
    raw = Path(path).read_text()
    _, fm, body = raw.split("---", 2)
    meta = {}
    for line in fm.strip().splitlines():
        k, v = line.split(":", 1); meta[k.strip()] = v.strip().strip('"')
    meta["d"] = dt.date.fromisoformat(meta["date"])
    meta["paras"] = [p.strip() for p in body.strip().split("\n\n") if p.strip()]
    meta.setdefault("layout", "standard")
    fit = int(meta.get("fit", 0) or 0)                 # Einpassung gegen fast leere Restseiten (nur Buch)
    if web: fit = 0                                    # Website: Bild und Zitat immer zeigen
    if fit >= 1: meta.pop("quote", None)
    if fit >= 3 and meta["layout"] == "standard" and not meta.get("keep_image"): meta.pop("image", None)
    meta["fit"] = fit
    return meta

def body_html(a, quote_after=3, endbox=True):
    out, n = [], 0
    for i, p in enumerate(a["paras"]):
        if p.startswith("## "):
            out.append(f"<h3>{E(p[3:])}</h3>"); continue
        if p.startswith("?? "):
            out.append(f'<p class="q">{E(p[3:])}</p>'); continue
        if p.startswith("• "):
            out.append('<p class="li">' + re.sub(r"\*\*(.+?)\*\*", r'<b class="hl">\1</b>', E(p[2:])) + '</p>'); continue
        cls = ' class="dc"' if n == 0 else ""
        txt = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", E(p))
        out.append(f"<p{cls}>{txt}</p>"); n += 1
        if n == 1 and a.get("image"): out.append(figure(a))
        if n == quote_after and a.get("quote"):
            out.append(f'<blockquote class="pq"><q>{E(a["quote"])}</q><cite>{E(a.get("quote_by",""))}</cite></blockquote>')
    if endbox: out.append(f'<div class="endbox">{orig(a, full=True)}</div>')
    return "<div class='body'>" + "".join(out) + "</div>"

def figure(a):
    """Bild auf volle Spaltenbreite."""
    from PIL import Image
    px = Image.open(ROOT/"assets/bilder"/a["image"]).width
    maxmm = 999                                         # Kundenwunsch 14.12.: Bilder immer bündig mit der Textspalte (alle >= 150 dpi)
    if px / 81 * 25.4 < 150: print(f"WARNUNG: Bild {a['image']} auf Spaltenbreite nur {px/81*25.4:.0f} dpi")
    cap = E(a.get("image_caption", "")); cr = E(a.get("image_credit", ""))
    st = "width:100%;height:46mm;object-fit:cover" if a.get("fit", 0) >= 2 else f"max-width:{maxmm:.1f}mm"   # Einpassung: Bild bündig, aber flacher beschnitten
    return (f'<figure class="fig"><img src="assets/bilder/{a["image"]}" style="{st}">'
            f'<figcaption>{cap}{" · Foto: " + cr if cr else ""}</figcaption></figure>')

def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("ä","ae").replace("ö","oe").replace("ü","ue"))

MEDIEN_ALIAS = {"heilbronnerstimme": "heilbronnerstimme", "stimme": "heilbronnerstimme", "frankfurterallgemeinezeitung": "faz",
                "derspiegel": "spiegel", "spiegel": "spiegel", "wiwo": "wirtschaftswoche", "tablemedia": "tablebriefings",
                "lz": "lebensmittelzeitung", "zeitonline": "zeit", "diezeit": "zeit", "zdf": "zdf", "zdfheute": "zdf"}
def medlogo(a, dark=False):
    n = norm(a["medium"]); n = MEDIEN_ALIAS.get(n, n)
    f = ROOT/"assets/medien"/f"{n}.png"
    if f.exists():
        from PIL import Image
        if Image.open(f).mode != "RGBA": dark = False      # Logo mit eigenem Grund (z. B. BILD) nicht einfärben
        return f'<div class="medlogo{" inv" if dark else ""}"><img src="assets/medien/{n}.png" alt="{E(a["medium"])}"></div>'
    return f'<div class="medlogo txt{" inv" if dark else ""}"><span>{E(a["medium"])}</span></div>'

def has_url(a): return str(a.get("url", "")).startswith("http")

def orig(a, full=False):
    if not has_url(a):    # Print-/E-Paper-Artikel ohne Online-Fassung: kein QR-Code
        return (f'<div class="orig"><img class="th" src="assets/{a["thumb"]}">'
                f'<div class="tx"><b>Originalartikel · {E(a["medium"])}</b>{E(a.get("source_note") or "Erschienen in der Print- bzw. E-Paper-Ausgabe.")}</div></div>')
    u = a["url"]; L = len(u)      # Link möglichst einzeilig; sehr lange Links ausgewogen auf zwei Zeilen
    if L <= 100: fs, txt = "", E(u)
    elif L <= 152: fs, txt = f' style="font-size:{6.5*100/L:.2f}pt"', E(u)
    else:
        cut = min((i for i, c in enumerate(u) if c in "/-" and 0.35*L < i < 0.65*L), key=lambda i: abs(i - L/2), default=L//2) + 1
        fs, txt = ' style="font-size:5.6pt;word-break:normal"', E(u[:cut]) + "<br>" + E(u[cut:])
    link = f'<a href="{E(u)}"{fs}>{txt}</a>' if full else "Scannen und den Artikel im Original lesen."
    return (f'<div class="orig"><div class="qr">{qr(a["url"])}</div>'
            f'<img class="th" src="assets/{a["thumb"]}">'
            f'<div class="tx"><b>Originalartikel · {E(a["medium"])}</b>{link}</div></div>')

def meta_html(a):
    return (f'<div class="meta"><div><b>Medium</b><i>{E(a["medium"])}</i></div>'
            f'<div><b>Datum</b><i>{a["d"]:%d.%m.%Y}</i></div>'
            f'<div><b>Autor</b><i>{E(a.get("author","–"))}</i></div></div>')

# ---------- Seitentypen ----------
def cover():
    return f'''<section class="bleed g-dark cover"><div class="ghost icon">{svg("christ-und-company_icon_blue.svg")}</div><div class="c">
<div class="logo">{svg("christ-und-company_logo_blue.svg")}</div>
<div class="h1">Die Schwarz Gruppe<br>im Medienjahr 2026</div>
<div class="accent">{E(LEITMOTIV)}</div></div>
{logos()}<div class="foot label">Pressechronik · Ausgabe 2026</div></section>'''

LOGOS = ["Lidl", "Kaufland", "Schwarz Produktion", "PreZero", "Schwarz Digits"]
def logos():
    """Logos aus assets/logos/<name>.(svg|png); fehlt eine Datei, erscheint ein Platzhalter."""
    out = []
    for n in LOGOS:
        slug = n.lower().replace(" ", "-")
        f = next((p for p in (ROOT/"assets/logos").glob(slug + ".*")), None)
        out.append(f'<img src="assets/logos/{f.name}" alt="{n}">' if f else f'<span class="ph">{n}</span>')
    return '<div class="logos">' + "".join(out) + '</div>'

def vorwort(key):
    p = ROOT/"content/vorwort"/f"{key}.md"
    if not p.exists(): return ""
    _, fm, body = p.read_text().split("---", 2)
    m = dict((l.split(":",1)[0].strip(), l.split(":",1)[1].strip()) for l in fm.strip().splitlines())
    paras = "".join(f"<p>{E(x.strip())}</p>" for x in body.strip().split("\n\n"))
    return (f'<section class="flow vw"><div class="label">Vorwort</div>'
            f'<div class="hand">{"" if DRUCK else '<span class="hint">[Anrede wird handschriftlich ergänzt]</span>'}</div><div class="txt">{paras}</div>'
            f'<div class="sig">{E(m["gruss"])}<div class="hand"></div><div class="label">{E(m["unterschrift"])}</div></div></section>')

def sequence(arts):
    """Ganzes Jahr laut Artikelliste. Gebaute Artikel (content/) ersetzen ihren Listeneintrag, alle anderen werden Platzhalter."""
    import json
    bynr = {int(a["nr"]): a for a in arts if a.get("nr")}
    built = {(a["d"].isoformat(), norm(a["medium"])[:5]): a for a in arts if not a.get("nr")}
    seq = []
    for k, r in enumerate(json.loads((ROOT/"artikelliste.json").read_text())):
        d = dt.date.fromisoformat(r["date"])
        a = bynr.pop(k, None) or built.pop((r["date"], norm(r["medium"])[:5]), None)
        if a is None:
            a = {"d": d, "medium": r["medium"], "title": r["title"], "url": r.get("url",""), "layout": "platzhalter", "date_label": r.get("date_label")}
        seq.append(a)
    seq += list(built.values())                     # gebaute Artikel ohne Listeneintrag
    seq.sort(key=lambda a: a["d"])
    for i, a in enumerate(seq): a["i"] = i
    return seq

def toc(seq, pages):
    by = {}
    for a in seq: by.setdefault(a["d"].month, []).append(a)
    h = ['<section class="flow toc"><h2>Inhalt</h2>']
    for m, lst in by.items():
        h.append(f'<div class="m"><div class="label"><span class="n">{m:02d}</span>{MONATE[m-1]}</div><div>')
        for a in lst:
            h.append(f'<a class="e" href="#a{a["i"]}"><span class="ti"><span class="me">{a.get("date_label") or format(a["d"], "%d.%m.")} · {E(a["medium"])}</span>{E(a["title"])}</span><span class="p">{pages.get("A%d" % a["i"], "–")}</span></a>')
        h.append('</div></div>')
    return "".join(h) + "</section>"

def chapter(m, lst):
    items = "".join(f'<li><span>{a.get("date_label") or format(a["d"], "%d.%m.")} · {E(a["medium"])}</span>{E(a["title"])}</li>' for a in lst)
    return (f'<section class="bleed {CHAPTER_BG} chapter{" blue" if CHAPTER_BG=="g-dark" else ""}"><div class="ghost">{m:02d}</div><div class="t">'
            f'<div class="label">Kapitel {m:02d} · 2026</div><div class="h1">{MONATE[m-1]}</div><ol>{items}</ol></div></section>')

def art_platzhalter(a, i):
    return (f'<section class="flow ph" id="a{i}"><span class="mk">@@A{i}@@</span>{medlogo(a)}'
            f'<div class="h1">{E(a["title"])}</div><div class="label">{a.get("date_label") or format(a["d"], "%d.%m.%Y")} · {E(a["medium"])}</div>'
            f'<div class="phnote">Artikel wird noch eingebaut</div></section>')

def closing():
    return f'''<section class="bleed g-light closing"><div class="c">
<div class="h1 danke">Danke.</div>
<p>Ein Jahr voller Bewegung – und voller Geschichten, die erzählt werden wollten. Wir danken der Schwarz Gruppe und allen, die daran mitgewirkt haben, für das Vertrauen, den offenen Austausch und die Möglichkeit, diesen Weg kommunikativ zu begleiten. Wir freuen uns auf alles, was 2027 bringt.</p>
<div class="cc">{svg("christ-und-company_logo_blue.svg", "#3B45F2")}</div>
<div class="sub"><div class="qr">{qr("https://christ-company.com/")}</div><div class="adr">Christ &amp; Company GmbH &amp; Co. KG<br>Kurfürstendamm 212<br>10719 Berlin<br><b>christ-company.com</b></div></div>
</div></section>'''

def art_feature(a, i):
    return f'''<section class="bleed g-dark feat" id="a{i}"><span class="mk">@@A{i}@@</span>
<div class="ghost">{a["d"]:%d}</div>
<div class="top"><span></span><span class="label">{MONATE[a["d"].month-1]} 2026</span></div>
<div class="t"><div class="label kick">{E(a.get("kicker",""))}</div><div class="h1">{E(a["title"])}</div><div class="intro">{E(a["teaser"])}</div></div>
<div class="bot">{meta_html(a)}{orig(a)}</div></section>
<section class="flow">{medlogo(a)}{body_html(a, endbox=False)}</section>'''

def art_bild(a, i):
    """Hell, zentrierter Kopf mit Medienlogo, Lead zweispaltig, großes Foto randabfallend unten (wie 2025 „Göbber“)."""
    from PIL import Image
    im = Image.open(ROOT/"assets/bilder"/a["hero"])
    dpi = im.height / (150/25.4)
    if dpi < 250: print(f"WARNUNG: Großbild {a['hero']} nur {dpi:.0f} dpi")
    paras = [p for p in a["paras"]]
    lead, rest = paras[0], dict(a, paras=paras[1:])
    cr = E(a.get("image_credit", ""))
    return f'''<section class="bleed g-light bildop" id="a{i}"><span class="mk">@@A{i}@@</span>
{medlogo(a)}<div class="t"><div class="h1">{E(a["title"])}</div><div class="intro">{E(a["teaser"])}</div>
<div class="by">{a["d"]:%d.%m.%Y}{"" if a.get("author","–") in ("", "–") else f'<i>|</i><b>{E(a["author"])}</b>'}</div></div>
<div class="lead"><p class="dc">{E(lead)}</p></div>
<div class="hero" style="background-image:url(assets/bilder/{a["hero"]})"></div>
<div class="cap">{E(a.get("image_caption",""))}{" · Foto: " + cr if cr else ""}</div></section>
<section class="flow">{body_html(rest, quote_after=3).replace(' class="dc"', '', 1)}</section>'''

def art_standard(a, i):
    return f'''<section class="flow std" id="a{i}"><span class="mk">@@A{i}@@</span>
{medlogo(a)}
<div class="h1">{E(a["title"])}</div><div class="intro">{E(a["teaser"])}</div>{meta_mini(a) if a.get("fit",0) >= 4 else meta_html(a)}{body_html(a, endbox=a.get("fit",0) < 4)}</section>'''

def meta_mini(a):
    """Kurze Artikel: Original-QR in der Meta-Zeile statt Link-Box am Ende (spart die Restseite)."""
    if not has_url(a):
        note = E(a.get("source_note") or "Erschienen in der Print- bzw. E-Paper-Ausgabe.")
        return meta_html(a).replace("</div></div>", f'</div><div class="qmini qnote"><span>Originalartikel<br>{note}</span></div></div>', 1)
    return meta_html(a).replace("</div></div>", f'</div><div class="qmini"><div class="qr">{qr(a["url"])}</div><span>Original<br>scannen</span></div></div>', 1)

def art_kompakt(a, i, pages):
    p = pages.get(f"A{i}", "")
    side = "l" if isinstance(p, int) and p % 2 == 0 else ""
    return f'''<section class="bleed kmp" id="a{i}"><span class="mk">@@A{i}@@</span>
<div class="side g-dark"><div class="day">{a["d"]:%d}</div><div class="label mon">{MON3[a["d"].month-1]} 2026</div>
<div class="meta"><div><b>Medium</b><i>{E(a["medium"])}</i></div><div><b>Autor</b><i>{E(a.get("author","–"))}</i></div></div>
<div class="orig"><div class="row">{f'<div class="qr">{qr(a["url"])}</div>' if has_url(a) else ""}<img class="th" src="assets/{a["thumb"]}"></div>
<div class="tx"><b>Originalartikel</b>{"Scannen und im Original lesen." if has_url(a) else "Print- bzw. E-Paper-Ausgabe."}</div></div></div>
<div class="main"><div class="label kick">{E(a.get("kicker",""))}</div><div class="h1">{E(a["title"])}</div>
<div class="intro">{E(a["teaser"])}</div>{body_html(a, endbox=False)}</div>
<div class="pn {side}">{p}</div></section>'''

def runheads(seq):
    """Kopfzeile je Artikel: außen Monat + Zähler im Monat, innen Artikeltitel (wie Webversion)."""
    def css(t): return t.replace("\\", "").replace('"', "'")
    out = []
    for a in seq:
        mon = [x for x in seq if x["d"].month == a["d"].month]
        n = mon.index(a) + 1
        t = re.sub(r"\s+", " ", a["title"]).strip("„“\" ")
        if len(t) > 62: t = t[:60].rsplit(" ", 1)[0] + " …"
        m = f'{MONATE[a["d"].month-1].upper()}  ·  {n} / {len(mon)}'
        mb = 'font:500 6.5pt Outfit;color:var(--indigo);letter-spacing:.18em;vertical-align:bottom;padding-bottom:7mm'
        tb = 'font:400 6.5pt Outfit;color:var(--grau);letter-spacing:.06em;vertical-align:bottom;padding-bottom:7mm'
        out.append(f'@page p{a["i"]}:right{{@top-right{{content:"{css(m)}";{mb};text-align:right}} @top-left{{content:"{css(t)}";{tb};text-align:left}}}}'
                   f'@page p{a["i"]}:left{{@top-left{{content:"{css(m)}";{mb};text-align:left}} @top-right{{content:"{css(t)}";{tb};text-align:right}}}}')
    return "".join(out)

def build_html(arts, pages):
    seq = sequence(arts)
    parts = [cover(), vorwort(VORWORT), toc(seq, pages)]
    cur = None
    for a in seq:
        if a["d"].month != cur:
            cur = a["d"].month
            parts.append(chapter(cur, [x for x in seq if x["d"].month == cur]))
        i, lay = a["i"], a["layout"]
        h = (art_feature(a, i) if lay == "feature" else art_bild(a, i) if lay == "bild"
             else art_platzhalter(a, i) if lay == "platzhalter" else art_standard(a, i))
        parts.append(h.replace('<section class="flow', f'<section style="page:p{i}" class="flow'))
    parts.append(f"<style>{runheads(seq)}</style>")
    parts.append(closing())
    if DRUCK: parts.append('<section class="bleed vakat"></section>')   # Vakatseite: gerade Seitenzahl für den Druck
    return f'<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Schwarzbuch 2026</title><link rel="stylesheet" href="style.css"></head><body>{"".join(parts)}</body></html>'

MM = 96/25.4
# Inhaltsverzeichnis selbst umbrechen: letzter Eintrag je Seite ohne Trennlinie; Monatslisten: letzter Eintrag je Spalte ohne Linie
PAGINATE_JS = """(H) => {
  const toc = document.querySelector('.toc'); if (toc) {
    let start = toc.getBoundingClientRect().top, prev = null;
    for (const e of toc.querySelectorAll('.e')) {
      const r = e.getBoundingClientRect();
      if (r.bottom - start > H && prev) { prev.classList.add('last'); e.style.breakBefore = 'page'; start = r.top; }
      prev = e;
    }
  }
  for (const ol of document.querySelectorAll('.chapter ol')) {
    const li = [...ol.children];
    li.forEach((x, i) => { const n = li[i+1]; if (!n || n.offsetLeft !== x.offsetLeft) x.classList.add('last'); });
  }
}"""

def render(htmlstr, pdf):
    (ROOT/"book.html").write_text(htmlstr)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = b.new_page(viewport={"width": round(170*MM), "height": 1000}); pg.emulate_media(media="print")
        pg.goto((ROOT/"book.html").as_uri()); pg.evaluate("document.fonts.ready")
        pg.evaluate(PAGINATE_JS, 238*MM)
        over = pg.evaluate("""[...document.querySelectorAll('.bleed')].filter(s=>!s.classList.contains('cover')).filter(s=>s.querySelector('.main,.t')&&[...s.querySelectorAll('.main')].some(m=>m.scrollHeight>m.clientHeight+2)||s.scrollHeight>s.clientHeight+2).map(s=>s.id||s.className)""")
        if over: print("WARNUNG Überlauf:", over)
        if DRUCK:                                   # Druck (PDF/X-3): Transparenzen → deckende CMYK-Mischfarben
            sys.path.insert(0, str(ROOT/"_werkzeuge")); import deckend, druckfarben
            deckend.anwenden(pg); druckfarben.save(str(pdf) + ".farben.json")
        pg.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True)
        b.close()

def find_pages(pdf):
    pages = {}
    R = PdfReader(str(pdf)); pages["END"] = len(R.pages)
    for n, pg in enumerate(R.pages, 1):
        for m in re.findall(r"@@(A\d+)@@", pg.extract_text() or ""):
            pages.setdefault(m, n)
    return pages

if __name__ == "__main__":
    files = sorted(glob.glob(str(ROOT/"content/2026-*/*.md")))
    arts = sorted((parse(f) for f in files), key=lambda a: a["d"])
    out = ROOT/OUTFILE
    render(build_html(arts, {}), out)
    pages = find_pages(out)
    render(build_html(arts, pages), out)
    assert find_pages(out) == pages, "Seitenzahlen haben sich verschoben"
    print("OK", len(PdfReader(str(out)).pages), "Seiten", pages)
