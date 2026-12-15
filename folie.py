#!/usr/bin/env python3
"""Vorlage für den Folienaufdruck (Hardcovermappe Europa schwarz, Silberfolie) laut Sprintout:
A4, schwarze Schrift auf weißem Hintergrund – Schwarz = Fläche, die geprägt wird.

  python3 folie.py [--out=Schwarzbuch_2026_Folie.pdf]

Seite 1: Deckel (Logo oben links, Titel unten links – Lage wie im Umschlag-Entwurf, bezogen auf das A4-Buchformat)
Seite 2: Buchrücken (Titel von oben nach unten lesbar, CC-Symbol unten; auf der Mittelachse der Seite – Position am Rücken setzt
         die Druckerei nach ihrer Rückenbreite)
Danach mit _werkzeuge/x3.py zu PDF/X-3 (Schwarz wird 0/0/0/100, Weiß 0/0/0/0).
"""
import sys, re
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
OUT = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--out=")), "Schwarzbuch_2026_Folie.pdf")

def svg(name):
    s = (ROOT / "assets" / name).read_text()
    s = re.sub(r'<\?xml.*?\?>|<!DOCTYPE.*?>', '', s, flags=re.S)
    return s.replace("fill:rgb(59,69,242)", "fill:#000").replace('width="100%" height="100%"', '')

html = f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><style>
@font-face{{font-family:Outfit;font-weight:600;src:url(node_modules/@fontsource/outfit/files/outfit-latin-600-normal.woff2)}}
*{{margin:0;padding:0;box-sizing:border-box}}
@page{{size:210mm 297mm;margin:0}}
body{{font-family:Outfit;color:#000;background:#fff}}
section{{position:relative;width:210mm;height:297mm;overflow:hidden;break-after:page;background:#fff}}
.logo{{position:absolute;left:20mm;top:22mm;width:64mm}}
.logo svg,.icon svg{{display:block;width:100%;height:auto}}
h1{{position:absolute;left:20mm;bottom:26mm;font-weight:600;font-size:27pt;line-height:1.1;letter-spacing:.015em;text-transform:uppercase}}
.t{{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) rotate(90deg);white-space:nowrap;
   font-weight:600;font-size:8.5pt;letter-spacing:.14em;text-transform:uppercase}}
.icon{{position:absolute;left:50%;bottom:16mm;width:6mm;transform:translateX(-50%)}}
</style></head><body>
<section><div class="logo">{svg("christ-und-company_logo_blue.svg")}</div><h1>Die Schwarz Gruppe<br>im Medienjahr 2026</h1></section>
<section><div class="t">Die Schwarz Gruppe im Medienjahr 2026</div><div class="icon">{svg("christ-und-company_icon_blue.svg")}</div></section>
</body></html>"""
(ROOT / "folie.html").write_text(html)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    pg = b.new_page(); pg.emulate_media(media="print")
    pg.goto((ROOT / "folie.html").as_uri()); pg.evaluate("document.fonts.ready")
    pg.pdf(path=OUT, prefer_css_page_size=True, print_background=True)
    b.close()
import pikepdf
pdf = pikepdf.open(OUT, allow_overwriting_input=True)
assert len(pdf.pages) == 2, len(pdf.pages)
for p in pdf.pages: p.obj.TrimBox = pikepdf.Array([float(v) for v in p.mediabox])
pdf.save(OUT)
print("OK", OUT)
