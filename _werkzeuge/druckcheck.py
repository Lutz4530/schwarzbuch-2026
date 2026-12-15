#!/usr/bin/env python3
"""Prüft ein Druck-PDF gegen die Sprintout-Vorgaben und die PDF/X-3:2002-Regeln.

  python3 _werkzeuge/druckcheck.py Schwarzbuch_2026_Druck_PDFX3_<v>.pdf [--ref=transparente_referenz.pdf]

Geprüft: PDF-Version, PDF/X-Kennung + OutputIntent (eingebettetes CMYK-Profil), keine Transparenz (Deckkraft, weiche Masken,
Füllmethoden, Transparenzgruppen, Alpha-Bilder), keine Objekt-/XRef-Streams, keine Verschlüsselung/JavaScript/Annotationen,
keine RGB-Farbräume, Boxen (Trim ⊂ Bleed ⊂ Media, 3 mm Beschnitt), Schriften eingebettet, Bildauflösung, Farbauftrag (TAC),
5-mm-Sicherheitsabstand (Text), gerade Seitenzahl, qpdf-Strukturprüfung.
"""
import sys, re, subprocess, tempfile, glob, collections
from pathlib import Path
import numpy as np
import pikepdf, pymupdf as fitz
from PIL import Image

f = [a for a in sys.argv[1:] if not a.startswith("--")][0]
ICC = str(Path(__file__).parent / "ISOcoated_v2_300_eci.icc")
ok = True
def bad(msg):
    global ok; ok = False; print("  ✗", msg)
def good(msg): print("  ✓", msg)

raw = Path(f).read_bytes()
pdf = pikepdf.Pdf.open(f)
n = len(pdf.pages)
print(f"{Path(f).name}: {n} Seiten, {len(raw)/1e6:.1f} MB")
(good if raw.startswith(b"%PDF-1.3") else bad)(f"Header {raw[:8].decode()}")
xv = str(pdf.docinfo.get("/GTS_PDFXVersion", ""))
(good if xv == "PDF/X-3:2002" else bad)(f"GTS_PDFXVersion: {xv or '–'}")
for k in ("/Title", "/CreationDate", "/ModDate", "/Trapped"):
    if k not in pdf.docinfo: bad(f"Info {k} fehlt")
if str(pdf.docinfo.get("/Trapped")) not in ("/False", "/True"): bad("Trapped muss True/False sein")
oi = pdf.Root.get("/OutputIntents")
if oi and oi[0].get("/S") == "/GTS_PDFX" and "/DestOutputProfile" in oi[0] and int(oi[0].DestOutputProfile.N) == 4:
    good(f"OutputIntent {oi[0].OutputConditionIdentifier} · {oi[0].get('/OutputCondition', '')} · Profil eingebettet ({len(oi[0].DestOutputProfile.read_bytes())//1024} KB)")
else: bad("OutputIntent/Profil fehlt")
if b"/ObjStm" in raw or re.search(rb"/Type\s*/XRef", raw): bad("Objekt- oder XRef-Streams (nicht PDF 1.3)")
if pdf.is_encrypted: bad("verschlüsselt")
if b"/JavaScript" in raw or b"/JS " in raw: bad("JavaScript")
# Transparenz + Farbräume + Bildfilter
tr = collections.Counter(); rgb = collections.Counter(); filt = collections.Counter()
for o in pdf.objects:
    if not isinstance(o, (pikepdf.Dictionary, pikepdf.Stream)): continue
    if float(o.get("/ca", 1)) < 1 or float(o.get("/CA", 1)) < 1: tr["Deckkraft"] += 1
    if "/SMask" in o and o.SMask != "/None": tr["Maske"] += 1
    if "/BM" in o and o.BM not in ("/Normal", "/Compatible"): tr["Füllmethode"] += 1
    if "/Group" in o and o.Group.get("/S") == "/Transparency": tr["Transparenzgruppe"] += 1
    if o.get("/SMaskInData", 0): tr["SMaskInData"] += 1
    cs = o.get("/ColorSpace")
    if cs is not None:
        s = str(cs)
        if "RGB" in s or "/Lab" in s: rgb[str(o.get("/Subtype") or "Farbraum")] += 1
        if isinstance(cs, pikepdf.Array) and cs[0] == "/ICCBased" and int(cs[1].N) == 3: rgb["ICC-RGB"] += 1
    if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == "/Image":
        fl = o.get("/Filter"); fl = str(fl[0] if isinstance(fl, pikepdf.Array) else fl)
        filt[fl] += 1
        if fl in ("/JPXDecode", "/JBIG2Decode"): bad(f"Filter {fl} nicht in PDF 1.3")
        if int(o.get("/BitsPerComponent", 8)) > 8: bad("16-Bit-Bild")
    if isinstance(o, pikepdf.Stream) and o.get("/Subtype") != "/Image":
        try: d = o.read_bytes()
        except Exception: continue
        if re.search(rb"\d\s+(rg|RG)\b", d): rgb["rg-Operator"] += 1
(good if not tr else bad)(f"Transparenz: {dict(tr) or 'keine'}")
(good if not rgb else bad)(f"RGB/Lab: {dict(rgb) or 'keine'} · Bildfilter: {dict(filt)}")
# Boxen, Annotationen
bx = collections.Counter()
for i, p in enumerate(pdf.pages, 1):
    mb = [float(x) for x in p.mediabox]
    tb = [float(x) for x in p.obj.get("/TrimBox", [0, 0, 0, 0])]; bb = [float(x) for x in p.obj.get("/BleedBox", p.mediabox)]
    if "/TrimBox" not in p.obj: bad(f"S. {i}: TrimBox fehlt")
    inside = lambda a, b: a[0] >= b[0] - .01 and a[1] >= b[1] - .01 and a[2] <= b[2] + .01 and a[3] <= b[3] + .01
    if not (inside(tb, bb) and inside(bb, mb)): bad(f"S. {i}: Boxen verschachtelt falsch")
    if "/Annots" in p.obj: bad(f"S. {i}: Annotationen")
    if int(p.obj.get("/Rotate", 0)) % 360: bad(f"S. {i}: /Rotate {p.obj.Rotate}")
    mm = lambda v: round(v * 25.4 / 72, 1)
    bx[(mm(mb[2] - mb[0]), mm(mb[3] - mb[1]), mm(tb[2] - tb[0]), mm(tb[3] - tb[1]), mm(tb[0] - bb[0]))] += 1
good(f"Formate (Media B×H | Trim B×H | Beschnitt mm): {dict(bx)}")
(good if n % 2 == 0 or n == 1 else bad)(f"Seitenzahl {n} {'gerade' if n % 2 == 0 else 'ungerade'}")
# Schriften
fo = subprocess.run(["pdffonts", f], capture_output=True, text=True).stdout.splitlines()[2:]
notemb = [l for l in fo if l.split()[-5] != "yes"]
(good if not notemb else bad)(f"Schriften: {len(fo)} eingebettet{'' if not notemb else ', NICHT: ' + str(notemb)}")
# Bilder
il = subprocess.run(["pdfimages", "-list", f], capture_output=True, text=True).stdout.splitlines()[2:]
low = sorted({int(l.split()[0]) for l in il if l.split()[2] == "image" and int(l.split()[3]) > 40 and min(int(l.split()[12]), int(l.split()[13])) < 150})
(good if not low else bad)(f"Bildauflösung ≥ 150 ppi{'' if not low else ' – darunter auf S. ' + str(low)}")
# Sicherheitsabstand (Text)
d = fitz.open(f); B = 3 / 25.4 * 72; S = 5 / 25.4 * 72; near = []
for i, p in enumerate(d, 1):
    r = p.rect; T = fitz.Rect(B, B, r.width - B, r.height - B); safe = fitz.Rect(T.x0 + S, T.y0 + S, T.x1 - S, T.y1 - S)
    for b in p.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for sp in l["spans"]:
                if sp["text"].strip() and 2 < sp["size"] < 100 and not safe.contains(fitz.Rect(sp["bbox"])): near.append((i, sp["text"][:20]))
(good if not near else bad)(f"5 mm Sicherheitsabstand (Text){'' if not near else ': ' + str(near[:5])}")
# Farbauftrag
tmp = Path(tempfile.mkdtemp())
subprocess.run(["gs", "-q", "-dBATCH", "-dNOPAUSE", "-sDEVICE=tiff32nc", "-r40", "-dOverrideICC", f"-sDefaultCMYKProfile={ICC}",
                f"-sOutputICCProfile={ICC}", f"-sOutputFile={tmp}/t-%03d.tif", f], check=True)
mx = sorted(((round(float(np.percentile(np.asarray(Image.open(t)).astype(np.uint16).sum(2) / 2.55, 99.9))), int(t[-7:-4]))
             for t in glob.glob(str(tmp / "t-*.tif"))), reverse=True)
(good if mx[0][0] <= 302 else bad)(f"Farbauftrag max {mx[0][0]} % (S. {mx[0][1]})")
# qpdf
q = subprocess.run(["qpdf", "--check", f], capture_output=True, text=True)
(good if q.returncode == 0 else bad)("qpdf --check: " + ("ohne Fehler" if q.returncode == 0 else q.stdout[-300:]))
print("ERGEBNIS:", "OK" if ok else "FEHLER")
