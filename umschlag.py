#!/usr/bin/env python3
"""Umschlag (Softcover) als ein Druckbogen: U4 (Rückseite) | Rücken | U1 (Titel), 3 mm Beschnitt umlaufend.

  python3 umschlag.py <dunkel|indigo> [--ruecken=13.6] [--out=Schwarzbuch_2026_Umschlag_<v>.pdf]

Ergebnis: RGB-PDF mit TrimBox/BleedBox → danach wie das Buch mit _werkzeuge/x3.py zu PDF/X-3 wandeln.
Rückenbreite: 236 Seiten, 80 g/m² ≈ 13,6 mm (Sprintout: 232 S. = 13,41 mm) – endgültigen Wert von der Druckerei übernehmen.
"""
import sys, re, json
from pathlib import Path
from playwright.sync_api import sync_playwright
import pikepdf

ROOT = Path(__file__).parent
V = next((a for a in sys.argv[1:] if not a.startswith("--")), "dunkel")
R = next((float(a.split("=")[1]) for a in sys.argv if a.startswith("--ruecken=")), 13.6)
OUT = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--out=")), f"Schwarzbuch_2026_Umschlag_{V}.pdf")
B, W, H = 3.0, 210.0, 297.0
PW, PH = 2 * W + R + 2 * B, H + 2 * B

# Hintergrund: Dunkel = tiefes, kühles Schwarz (CMYK aus dem Profil, s. druckfarben.REG unten); Indigo = CI-Indigo 80/73/0/0
BG = {"dunkel": (9, 15, 29), "indigo": (59, 69, 242)}[V]

def svg(name):
    s = (ROOT / "assets" / name).read_text()
    s = re.sub(r'<\?xml.*?\?>|<!DOCTYPE.*?>', '', s, flags=re.S)
    return s.replace("fill:rgb(59,69,242)", "fill:currentColor").replace('width="100%" height="100%"', '')

TITEL = "Die Schwarz Gruppe<br>im Medienjahr 2026"
html = f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><style>
@font-face{{font-family:Outfit;font-weight:600;src:url(node_modules/@fontsource/outfit/files/outfit-latin-600-normal.woff2)}}
@font-face{{font-family:Outfit;font-weight:500;src:url(node_modules/@fontsource/outfit/files/outfit-latin-500-normal.woff2)}}
*{{margin:0;padding:0;box-sizing:border-box}}
@page{{size:{PW}mm {PH}mm;margin:0}}
html,body{{width:{PW}mm;height:{PH}mm}}
body{{background:rgb{BG};color:#EDF7FF;font-family:Outfit;position:relative;overflow:hidden}}
.u1{{position:absolute;left:{B + W + R}mm;top:{B}mm;width:{W}mm;height:{H}mm}}
.u1 .logo{{position:absolute;left:20mm;top:22mm;width:64mm}}
.u1 .logo svg,.ruecken .icon svg{{display:block;width:100%;height:auto}}
.u1 h1{{position:absolute;left:20mm;bottom:26mm;font-weight:600;font-size:27pt;line-height:1.1;letter-spacing:.015em;text-transform:uppercase}}
.ruecken{{position:absolute;left:{B + W}mm;top:{B}mm;width:{R}mm;height:{H}mm}}
.ruecken .t{{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) rotate(90deg);white-space:nowrap;
  font-weight:600;font-size:8.5pt;letter-spacing:.14em;text-transform:uppercase}}
.ruecken .icon{{position:absolute;left:50%;bottom:16mm;width:{min(6.0, R - 5):.2f}mm;transform:translateX(-50%)}}
</style></head><body>
<div class="ruecken"><div class="t">Die Schwarz Gruppe im Medienjahr 2026</div><div class="icon">{svg("christ-und-company_icon_blue.svg")}</div></div>
<div class="u1"><div class="logo">{svg("christ-und-company_logo_blue.svg")}</div><h1>{TITEL}</h1></div>
</body></html>"""
(ROOT / "umschlag.html").write_text(html)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    pg = b.new_page(); pg.emulate_media(media="print")
    pg.goto((ROOT / "umschlag.html").as_uri()); pg.evaluate("document.fonts.ready")
    pg.pdf(path=OUT, prefer_css_page_size=True, print_background=True)
    b.close()

mm = 72 / 25.4
pdf = pikepdf.open(OUT, allow_overwriting_input=True)
assert len(pdf.pages) == 1, f"{len(pdf.pages)} Seiten"
p0 = pdf.pages[0]
mb = [float(v) for v in p0.mediabox]
p0.obj.TrimBox = pikepdf.Array([B * mm, B * mm, mb[2] - B * mm, mb[3] - B * mm])
p0.obj.BleedBox = pikepdf.Array(mb)
pdf.save(OUT)
# Farbregistry für x3.py: Hintergrund Dunkel auf dem Umschlag als kühles Tiefschwarz (Profilwert, 279 %) statt Styleguide 81/85/88/77
sys.path.insert(0, str(ROOT / "_werkzeuge")); import druckfarben as DF
if V == "dunkel": DF.REG[BG] = [round(v, 2) for v in DF.prof(BG)]
DF.save(OUT + ".farben.json")
print(f"OK {OUT} · {mb[2]/mm:.1f} × {mb[3]/mm:.1f} mm · Rücken {R} mm")
