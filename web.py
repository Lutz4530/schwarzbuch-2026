#!/usr/bin/env python3
"""Schwarzbuch 2026 – Website-Version (Onepager).
Nutzt dieselben Inhalte wie das Buch (content/, artikelliste.json) und schreibt einen statischen Ordner:

  python3 web.py [zielordner] [--pdf-base=PFAD]

  zielordner   Standard: web/
  --book-pdf   Download-Link zum Gesamtbuch (Standard ../Schwarzbuch_2026_komplett_v15.pdf), --book-info="PDF · 131 Seiten · 2,2 MB"
  --pdf-base   Pfad zu den Original-PDFs, relativ zur index.html.
               Lokal (Entwürfe/Website_vX):  ../../../Artikelsammlung PDF/   (Standard)
               Server:                        pdf/   (PDFs vorher in web/pdf/<MM_Monat>/ kopieren)
"""
import sys, re, json, shutil, html, difflib, datetime as dt
from pathlib import Path
from urllib.parse import quote
from PIL import Image

ROOT = Path(__file__).parent
args = [a for a in sys.argv[1:] if not a.startswith("--")]
OUT = Path(args[0]) if args else ROOT / "web"
BOOK_PDF = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--book-pdf=")), "../Schwarzbuch_2026_komplett_v15.pdf")
BOOK_INFO = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--book-info=")), "PDF · 131 Seiten · 2,2 MB")
PDF_BASE = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--pdf-base=")), "../../../Artikelsammlung PDF/")

BOOK_SET = any(a.startswith("--book-pdf=") for a in sys.argv)
NOPDF = "--no-pdf" in sys.argv     # schlanke Online-Version: keine PDFs, kein Buch-Download
FLAT = "--flat-pdf" in sys.argv   # Online: PDFs als pdf/<artikel-id>.pdf
sys.argv = [sys.argv[0], "schwarz"]
import build as B                                    # parse, sequence, svg, norm … aus dem Buch-Build
E = html.escape
import os
VERSION = (ROOT / "VERSION").read_text().strip() if (ROOT / "VERSION").exists() else "–"
STAND = os.environ.get("SITE_DATE") or dt.date.today().strftime("%d.%m.%Y")
MONATE, LEITMOTIV = B.MONATE, B.LEITMOTIV

# ---------- Inhalte ----------
arts = [B.parse(p, web=True) for p in sorted(ROOT.glob("content/2026-*/*.md"))]
for a, p in zip(arts, sorted(ROOT.glob("content/2026-*/*.md"))): a["slug"] = p.stem
seq = B.sequence(arts)

# Original-PDFs zuordnen (Datum im Dateinamen + Titelähnlichkeit)
PDFS = [l.strip()[2:] for l in (ROOT / "pdfliste.txt").read_text().splitlines() if l.strip()]
def toks(s): return set(w for w in re.findall(r"[a-zäöüß0-9]{4,}", s.lower()))
pairs = []
for k, a in enumerate(seq):
    tt = toks(a["title"] + " " + a["medium"])
    for p in PDFS:
        if not p.startswith(f'{a["d"].month:02d}_'): continue
        name = p.split("/", 1)[1]
        s = len(tt & toks(name)) + difflib.SequenceMatcher(None, a["title"].lower(), name.lower()).ratio()
        if f'{a["d"]:%d.%m}' in name[:8]: s += 3
        if B.norm(a["medium"])[:6] in B.norm(name): s += 1
        pairs.append((s, k, p))
used, done = set(), set()
for s, k, p in sorted(pairs, reverse=True):          # global: beste Paare zuerst
    if s < 2.2 or k in done or p in used: continue
    seq[k]["pdf"] = p; used.add(p); done.add(k)
for m in range(1, 13):                               # Rest: je Monat genau 1 Artikel + 1 PDF übrig → zuordnen
    ra = [a for a in seq if a["d"].month == m and not a.get("pdf")]
    rp = [p for p in PDFS if p.startswith(f"{m:02d}_") and p not in used]
    if len(ra) == 1 and len(rp) == 1: ra[0]["pdf"] = rp[0]; used.add(rp[0])

if NOPDF:
    for a in seq: a.pop("pdf", None)

# ---------- Assets ----------
if OUT.exists(): shutil.rmtree(OUT)
(OUT / "assets/img").mkdir(parents=True); (OUT / "assets/medien").mkdir(); (OUT / "assets/fonts").mkdir(); (OUT / "assets/logos").mkdir()
for w in (200, 300, 400, 500, 600):
    shutil.copy(ROOT / f"node_modules/@fontsource/outfit/files/outfit-latin-{w}-normal.woff2", OUT / f"assets/fonts/outfit-{w}.woff2")
shutil.copy(ROOT / "assets/fonts/Sentient-Italic.otf", OUT / "assets/fonts/sentient-italic.otf")
shutil.copy(ROOT / "assets/outfit-600-clean.woff2", OUT / "assets/fonts/outfit-600-clean.woff2")
for f in ("web.css", "web.js"): shutil.copy(ROOT / "websrc" / f, OUT / f)

def img(name, w=1600, sub="img"):
    """Webfassung: max. w px breit, JPG q82."""
    src = ROOT / "assets" / name if (ROOT / "assets" / name).exists() else ROOT / "assets/bilder" / name
    dst = OUT / "assets" / sub / (Path(name).stem + ".jpg")
    if not dst.exists():
        im = Image.open(src).convert("RGB"); im.thumbnail((w, w * 2)); im.save(dst, quality=82, optimize=True, progressive=True)
    return f"assets/{sub}/{dst.name}"

def medlogo(a):
    n = B.norm(a["medium"]); n = B.MEDIEN_ALIAS.get(n, n)
    f = ROOT / "assets/medien" / f"{n}.png"
    if f.exists():
        dst = OUT / "assets/medien" / f.name
        if not dst.exists():
            im = Image.open(f); im.thumbnail((480, 140)); im.save(dst, optimize=True)
        own = Image.open(f).mode != "RGBA"
        return f'<img class="ml{" own" if own else ""}" src="assets/medien/{f.name}" alt="{E(a["medium"])}" loading="lazy" decoding="async">'
    return f'<span class="ml txt">{E(a["medium"])}</span>'

def sparten():
    out = []
    for n in B.LOGOS:
        f = next((p for p in (ROOT / "assets/logos").glob(n.lower().replace(" ", "-") + ".*")), None)
        if f:
            im = Image.open(f).convert("RGB"); im.thumbnail((160, 160)); im.save(OUT / "assets/logos" / (f.stem + ".png"))
            out.append(f'<img src="assets/logos/{f.stem}.png" alt="{n}">')
    return "".join(out)

def datum(a, lang=False):
    return a.get("date_label") or (f'{a["d"].day}. {MONATE[a["d"].month-1]}' if lang else f'{a["d"]:%d.%m.}')

def aid(a): return a["aid"]

# FLAT (oben gesetzt): Online: PDFs als pdf/<artikel-id>.pdf (ohne Umlaute/Sonderzeichen)
def pdf_href(a):
    if not a.get("pdf"): return ""
    return f'{PDF_BASE}{a["aid"]}.pdf' if FLAT else quote(PDF_BASE + a["pdf"])

# ---------- Artikel-Volltext (für den Reader) ----------
def body(a):
    out, n = [], 0
    for p in a["paras"]:
        if p.startswith("## "): out.append(f"<h3>{E(p[3:])}</h3>"); continue
        if p.startswith("?? "): out.append(f'<p class="q">{E(p[3:])}</p>'); continue
        if p.startswith("• "): out.append('<p class="li">' + re.sub(r"\*\*(.+?)\*\*", r'<b class="hl">\1</b>', E(p[2:])) + '</p>'); continue
        out.append("<p>" + re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", E(p)) + "</p>"); n += 1
        if n == 1 and a.get("image"):
            out.append(figure(a, a["image"]))
        if n == 3 and a.get("quote"):
            out.append(f'<blockquote><q>{E(a["quote"])}</q><cite>{E(a.get("quote_by",""))}</cite></blockquote>')
    return "".join(out)

def figure(a, name, cls=""):
    cap = E(a.get("image_caption", "")); cr = E(a.get("image_credit", ""))
    return (f'<figure class="{cls}"><img src="{img(name)}" alt="{cap}" loading="lazy" decoding="async">'
            f'<figcaption>{cap}{" · Foto: " + cr if cr else ""}</figcaption></figure>')

def reader(a):
    feat = a["layout"] == "feature"
    head = (f'<header class="rh{" dark" if feat else ""}">'
            f'<div class="rml">{medlogo(a)}</div>' +
            (f'<div class="lbl">{E(a["kicker"])}</div>' if a.get("kicker") else "") +
            f'<h1>{E(a["title"])}</h1><p class="intro">{E(a.get("teaser",""))}</p>'
            f'<dl class="meta"><div><dt>Medium</dt><dd>{E(a["medium"])}</dd></div>'
            f'<div><dt>Datum</dt><dd>{a["d"]:%d.%m.%Y}</dd></div>'
            f'<div><dt>Autor</dt><dd>{E(a.get("author","–"))}</dd></div></dl></header>').replace('<div><dt>Autor</dt><dd>–</dd></div>', '')
    if a["layout"] == "platzhalter":
        return (f'<template id="t-{aid(a)}">{head.replace("<p class=\"intro\"></p>", "")}'
                f'<div class="rb pht"><p>Dieser Artikel wird für die Online-Ausgabe noch aufbereitet. '
                f'Das Original steht bereits zur Verfügung – über „Original ansehen“ unten.</p></div></template>')
    hero = figure(a, a["hero"], "rhero") if a.get("hero") else ""
    return f'<template id="t-{aid(a)}">{head}{hero}<div class="rb">{body(a)}</div></template>'

# ---------- Karten & Monate ----------
def card(a):
    built = a["layout"] != "platzhalter"
    pic = a.get("hero") or a.get("image")
    vis = (f'<div class="vis photo"><img src="{img(pic, 900)}" alt="" loading="lazy"></div>' if pic
           else f'<div class="vis logo">{medlogo(a)}</div>')
    btns = [f'<button class="btn read" data-read="{aid(a)}">Artikel lesen</button>'] if built else []
    dm = f'<span>{datum(a)}</span><i></i><span>{E(a["medium"])}</span>'
    url = a.get("url", "") if str(a.get("url", "")).startswith("http") else ""
    if a.get("pdf"):
        dm = f'<button class="dml" data-pdf="{pdf_href(a)}" data-url="{E(url)}" data-title="{E(a["title"])}" title="Originalartikel ansehen">{dm}</button>'
    elif url:
        dm = f'<a class="dml" href="{E(url)}" target="_blank" rel="noopener" title="Originalartikel öffnen">{dm}</a>'
    cls = "card" + (" feat" if a["layout"] == "feature" else "") + ("" if built else " ph")
    return (f'<article class="{cls}" id="{aid(a)}">{vis}<div class="cb">'
            f'<div class="dm">{dm}</div>'
            f'<h3>{E(a["title"])}</h3>' + (f'<p>{E(a["teaser"])}</p>' if a.get("teaser") else "") +
            (f'<div class="bt">{"".join(btns)}</div>' if btns else "") + '</div></article>')

_seen = {}
for a in seq:
    base = f'a-{a["d"]:%m-%d}-{B.norm(a["medium"])[:12]}'
    _seen[base] = _seen.get(base, 0) + 1
    a["aid"] = base if _seen[base] == 1 else f"{base}-{_seen[base]}"
by = {}
for a in seq: by.setdefault(a["d"].month, []).append(a)

def month(m, lst):
    medien = sorted({a["medium"] for a in lst})
    preview = " · ".join(medien[:5]) + (f" · +{len(medien)-5}" if len(medien) > 5 else "")
    return f'''<section class="month shut" id="m{m:02d}" data-m="{m}">
<button class="mh" aria-expanded="false" aria-controls="p{m:02d}">
  <span class="no">{m:02d}</span><span class="nm">{MONATE[m-1]}</span>
  <span class="inf"><b>{len(lst)} {"Artikel"}</b><small>{E(preview)}</small></span><span class="pm" aria-hidden="true"></span>
</button>
<div class="mp" id="p{m:02d}" role="region"><div class="mpi">
  <div class="track" tabindex="0">{"".join(card(a) for a in lst)}<div class="endpad"></div></div>
  <div class="tc"><div class="prog"><i></i></div><button class="ar prev" aria-label="zurück">←</button><button class="ar next" aria-label="weiter">→</button></div>
</div></div></section>'''

def vorwort():
    p = ROOT / "content/vorwort/schwarz.md"
    _, fm, body_ = p.read_text().split("---", 2)
    m = dict((l.split(":", 1)[0].strip(), l.split(":", 1)[1].strip()) for l in fm.strip().splitlines())
    paras = [x.strip() for x in body_.strip().split("\n\n")]
    return (f'<section class="vw" id="vorwort"><div class="wrap"><div class="lbl">Vorwort</div>'
            f'<div class="vt"><p class="an">{E(m["anrede"])}</p>{"".join(f"<p>{E(x)}</p>" for x in paras)}'
            f'<p class="gr">{E(m["gruss"])}<br><span class="sig">{E(m["unterschrift"])}</span></p></div>'
            f'<button class="more">Weiterlesen</button></div></section>')

ICON = B.svg("christ-und-company_icon_blue.svg")
LOGO = B.svg("christ-und-company_logo_blue.svg", "currentColor")
nav = "".join(f'<a href="#m{m:02d}" data-m="{m}"><span>{MONATE[m-1][:3]}</span><sup>{len(by.get(m, []))}</sup></a>' for m in range(1, 13))
n_medien = len({B.MEDIEN_ALIAS.get(B.norm(a["medium"]), B.norm(a["medium"])) for a in seq})
templates = "".join(reader(a) for a in seq)
order = json.dumps([aid(a) for a in seq])
for m_, lst_ in by.items():
    for k_, a_ in enumerate(lst_): a_["pos"], a_["n"] = k_ + 1, len(lst_)
meta = json.dumps({aid(a): {"m": a["d"].month, "mon": MONATE[a["d"].month-1], "pos": a["pos"], "n": a["n"], "y": a["i"] + 1, "yn": len(seq),
                            "dm": f'{datum(a, True)} · {a["medium"]}', "pdf": pdf_href(a), "url": a.get("url", "") if str(a.get("url", "")).startswith("http") else "", "title": a["title"]} for a in seq})

DOWNLOAD = "" if NOPDF and not BOOK_SET else f'''<section class="dl" id="download"><div class="wrap dlw">
<a class="book" href="{quote(BOOK_PDF)}" download aria-label="Schwarzbuch 2026 als PDF herunterladen">
  <span class="bk"><span class="bghost">{ICON}</span><span class="blogo">{LOGO}</span>
  <span class="bt1">Die Schwarz Gruppe<br>im Medienjahr 2026</span><span class="bt2">{E(LEITMOTIV)}</span></span></a>
<div class="dtx"><div class="lbl">Download</div><h2>Das Schwarzbuch 2026<br>zum Mitnehmen</h2>
<p>Alle {len(seq)} Artikel des Jahres im Layout der Druckausgabe – mit Inhaltsverzeichnis, Kapiteln nach Monaten und QR-Codes zu den Originalen.</p>
<a class="dbtn" href="{quote(BOOK_PDF)}" download><span>PDF herunterladen</span><i aria-hidden="true">↓</i></a><small>{E(BOOK_INFO)}</small></div>
</div></section>'''

page = f'''<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Die Schwarz Gruppe im Medienjahr 2026 · Christ &amp; Company</title>
<meta name="robots" content="noindex,nofollow"><meta name="theme-color" content="#3B45F2"><meta name="format-detection" content="telephone=no"><link rel="stylesheet" href="web.css">
<noscript><style>.mp{{grid-template-rows:1fr!important}}.month.shut .mpi{{display:block!important}}.card{{opacity:1!important;transform:none!important}}.btn.read,.tc{{display:none!important}}</style></noscript></head>
<body>
<header class="top"><a class="brand" href="#start" aria-label="Christ &amp; Company">{LOGO}</a>
<nav class="mnav" aria-label="Monate">{nav}</nav></header>

<section class="hero" id="start"><div class="ghost">{ICON}</div><div class="wrap">
<div class="lbl">Pressechronik · Ausgabe 2026</div>
<h1>Die Schwarz Gruppe<br>im Medienjahr 2026</h1>
<p class="accent">{E(LEITMOTIV)}</p>
<div class="stats"><div><b>{len(seq)}</b><span>Artikel</span></div><div><b>{n_medien}</b><span>Medien</span></div><div><b>12</b><span>Monate</span></div></div>
<div class="sparten">{sparten()}</div></div>
<a class="cue" href="#vorwort" aria-label="weiter">↓</a></section>

{vorwort()}

<main class="months" id="chronik"><div class="wrap mhd"><div class="lbl">Chronik</div><h2>Das Jahr in <span class="cnt" data-to="{len(seq)}">{len(seq)}</span> Artikeln</h2></div>
{"".join(month(m, by[m]) for m in sorted(by))}
</main>

{DOWNLOAD}

<footer class="danke"><div class="wrap">
<h2>Danke.</h2>
<p>Ein Jahr voller Bewegung – und voller Geschichten, die erzählt werden wollten. Wir danken der Schwarz Gruppe und allen, die daran mitgewirkt haben, für das Vertrauen, den offenen Austausch und die Möglichkeit, diesen Weg kommunikativ zu begleiten. Wir freuen uns auf alles, was 2027 bringt.</p>
<a class="fl" href="https://christ-company.com/" target="_blank" rel="noopener" aria-label="Christ &amp; Company Website">{LOGO}</a>
<address>Christ &amp; Company GmbH &amp; Co. KG · Kurfürstendamm 212 · 10719 Berlin · <a href="https://christ-company.com/" target="_blank" rel="noopener">christ-company.com</a></address>
<p class="ver">Version {VERSION} · Stand {STAND.replace(" Uhr", "&nbsp;Uhr")}</p>
</div></footer>

<div class="reader" id="reader" aria-hidden="true"><div class="rbar"><button class="rx" aria-label="schließen">✕</button>
<button class="rloc" title="Zur Monatsübersicht"><span class="rmo">Januar</span></button>
<div class="rnav"><button class="rp" aria-label="vorheriger Artikel">←</button><span class="rc"></span><button class="rn" aria-label="nächster Artikel">→</button></div></div>
<div class="rscroll"></div><button class="rtop" aria-label="zum Anfang">↑</button></div>

<div class="lb" id="lb" aria-hidden="true"><div class="lbbar"><span class="lbt"></span><a class="lbu" target="_blank" rel="noopener">Online-Quelle ↗</a><a class="lbd" target="_blank" rel="noopener">PDF in neuem Tab</a><button class="lbx" aria-label="schließen">✕</button></div>
<div class="lbf"><iframe title="Originalartikel"></iframe></div></div>

{templates}
<script>window.SB={{order:{order},meta:{meta}}};</script>
<script src="web.js"></script>
</body></html>'''
(OUT / "index.html").write_text(page)

if FLAT: (OUT / "pdf_mapping.tsv").write_text("".join(f'{a["aid"]}.pdf\t{a["pdf"]}\n' for a in seq if a.get("pdf")))
miss = [f'{a["d"]:%d.%m.} {a["medium"]}' for a in seq if not a.get("pdf")]
print(f"OK → {OUT}/index.html · {len(seq)} Artikel, davon {len(arts)} ausgebaut · PDF zugeordnet: {len(seq)-len(miss)}/{len(seq)}")
if miss and not NOPDF: print("Ohne PDF:", ", ".join(miss))
