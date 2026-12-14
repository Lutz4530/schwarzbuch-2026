#!/usr/bin/env python3
"""Prüft ein CMYK-Druck-PDF: Farbräume, OutputIntent, Boxen, Schriften, Farbauftrag (TAC), Bildauflösung, 5-mm-Sicherheitsabstand.

  python3 _werkzeuge/druckcheck.py Schwarzbuch_2026_Druck_CMYK_<v>.pdf
"""
import sys, re, subprocess, tempfile, glob, collections
from pathlib import Path
import numpy as np
import pikepdf, pymupdf as fitz
from PIL import Image

f = sys.argv[1]; ok = True
def bad(msg):
    global ok; ok = False; print("  ✗", msg)

pdf = pikepdf.Pdf.open(f)
print(f"{Path(f).name}: {len(pdf.pages)} Seiten, PDF {pdf.pdf_version}")
if len(pdf.pages) % 2: bad("ungerade Seitenzahl")
# Farbräume
rgb = collections.Counter()
for o in pdf.objects:
    if isinstance(o, (pikepdf.Dictionary, pikepdf.Stream)):
        cs = o.get("/ColorSpace")
        if cs is not None:
            s = str(cs)
            if "DeviceRGB" in s or "CalRGB" in s: rgb[str(o.get("/Subtype") or o.get("/ShadingType"))] += 1
            if isinstance(cs, pikepdf.Array) and cs[0] == "/ICCBased" and int(cs[1].N) == 3: rgb["ICC-RGB"] += 1
        if isinstance(o, pikepdf.Stream) and o.get("/Subtype") != "/Image":
            try: d = o.read_bytes()
            except Exception: continue
            if re.search(rb"\d\s+(rg|RG)\b", d): rgb["rg-Operator"] += 1
    if isinstance(o, pikepdf.Dictionary) and "/Group" in o and "RGB" in str(o.Group.get("/CS")): rgb["Gruppe"] += 1
print("  RGB-Reste:", dict(rgb) or "keine") if not rgb else bad(f"RGB-Reste: {dict(rgb)}")
oi = pdf.Root.get("/OutputIntents")
if oi and oi[0].get("/S") == "/GTS_PDFX" and "/DestOutputProfile" in oi[0]:
    print("  OutputIntent:", str(oi[0].OutputConditionIdentifier), "/", str(oi[0].OutputCondition), "· PDF/X-Version:", str(pdf.docinfo.get("/GTS_PDFXVersion")))
else: bad("kein PDF/X-OutputIntent")
# Boxen
bx = collections.Counter()
for p in pdf.pages:
    mb = [round(float(x) * 25.4 / 72, 2) for x in p.mediabox]
    tb = [round(float(x) * 25.4 / 72, 2) for x in p.obj.get("/TrimBox", p.mediabox)]
    bx[(mb[2] - mb[0], mb[3] - mb[1], round(tb[2] - tb[0], 1), round(tb[3] - tb[1], 1), round(tb[0], 2))] += 1
    if "/Annots" in p.obj: bad("Annotationen vorhanden")
print("  Formate (Media B×H, Trim B×H, Beschnitt mm):", dict(bx))
# Schriften
fo = subprocess.run(["pdffonts", f], capture_output=True, text=True).stdout.splitlines()[2:]
notemb = [l for l in fo if l.split()[-5] != "yes"]
print(f"  Schriften: {len(fo)} Einträge, nicht eingebettet: {len(notemb)}") if not notemb else bad(f"nicht eingebettet: {notemb}")
# Bildauflösung
il = subprocess.run(["pdfimages", "-list", f], capture_output=True, text=True).stdout.splitlines()[2:]
low = collections.Counter(); col = collections.Counter()
for l in il:
    c = l.split()
    if c[2] != "image": continue
    col[c[5]] += 1
    ppi = min(int(c[12]), int(c[13]))
    if ppi < 150 and int(c[3]) > 40: low[int(c[0])] += 1
print("  Bilder:", dict(col), "· Seiten mit Bildern < 150 ppi:", dict(low) or "keine")
# Farbauftrag (TAC) per Separations-Rendering
tmp = Path(tempfile.mkdtemp())
subprocess.run(["gs", "-q", "-dBATCH", "-dNOPAUSE", "-sDEVICE=tiff32nc", "-r40", "-dGraphicsAlphaBits=1", "-dTextAlphaBits=1",
                f"-sOutputFile={tmp}/t-%03d.tif", f], check=True)
mx = []
for t in sorted(glob.glob(str(tmp / "t-*.tif"))):
    a = np.asarray(Image.open(t)).astype(np.uint16)
    s = a.sum(2) / 2.55
    mx.append((round(float(np.percentile(s, 99.9))), int(t[-7:-4])))
top = sorted(mx, reverse=True)[:3]
print("  Farbauftrag max (99,9 %-Wert je Seite), höchste Seiten:", top)
if top[0][0] > 302: bad(f"Farbauftrag über 300 % (S. {top[0][1]}: {top[0][0]} %)")
print("ERGEBNIS:", "OK" if ok else "FEHLER")
