#!/usr/bin/env python3
"""Leichte Bildschirm-/Mailversion des Buchs: Bilder auf max. 150 ppi, JPEG q78; Text, Vektoren und Links bleiben.

  python3 _werkzeuge/webpdf.py Schwarzbuch_2026.pdf Schwarzbuch_2026_web.pdf [--ppi=150] [--q=78]
"""
import sys, io, subprocess
import pikepdf
from pikepdf import Name, PdfImage
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
PPI = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--ppi=")), 150)
Q = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--q=")), 78)

# Vollflächen-Seiten auf 100 % (sonst heller Rand unten/rechts – siehe entzerren.py)
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from entzerren import entzerren
_t = Path(tempfile.mkdtemp()) / "entzerrt.pdf"; entzerren(src, str(_t)); src = str(_t)

# effektive Auflösung je Bildobjekt (höchster Wert, falls mehrfach verwendet)
ppi = {}
for l in subprocess.run(["pdfimages", "-list", src], capture_output=True, text=True).stdout.splitlines()[2:]:
    c = l.split()
    if len(c) > 13 and c[2] == "image":
        ppi[int(c[10])] = max(ppi.get(int(c[10]), 0), int(c[12]), int(c[13]))

pdf = pikepdf.open(src)
done, saved = 0, 0
for obj in pdf.objects:
    if not isinstance(obj, pikepdf.Stream) or obj.get("/Subtype") != Name.Image: continue
    if "/SMask" in obj or obj.get("/ImageMask"): continue
    eff = ppi.get(obj.objgen[0], 0)
    if eff <= PPI * 1.15 and obj.get("/Filter") == Name.DCTDecode: continue
    try:
        im = PdfImage(obj).as_pil_image()
    except Exception:
        continue
    if im.mode not in ("RGB", "L"): im = im.convert("RGB")
    if eff > PPI * 1.15:
        f = PPI / eff
        im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=Q, optimize=True, progressive=True)
    old = len(obj.read_raw_bytes())
    if len(buf.getvalue()) >= old: continue
    obj.write(buf.getvalue(), filter=Name.DCTDecode)
    obj.Width, obj.Height = im.width, im.height
    obj.ColorSpace = Name.DeviceGray if im.mode == "L" else Name.DeviceRGB
    obj.BitsPerComponent = 8
    for k in ("/DecodeParms", "/Decode"):
        if k in obj: del obj[k]
    done += 1; saved += old - len(buf.getvalue())
pdf.docinfo[Name.Title] = "Die Schwarz Gruppe im Medienjahr 2026"
pdf.save(dst, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
print(f"OK {done} Bilder neu komprimiert, {saved/1e6:.1f} MB gespart → {dst}")
