#!/usr/bin/env python3
"""Druckfassung mit Beschnitt aus dem A4-Buch-PDF.

  python3 _werkzeuge/beschnitt.py Schwarzbuch_2026_druck_a4.pdf Schwarzbuch_2026_Druck.pdf [--mm=3]

- Jede Seite wird als Vektor-Form unverändert übernommen und um den Beschnitt (Standard 3 mm) nach außen erweitert
  → Endformat 216 × 303 mm, TrimBox = A4 (210 × 297 mm), BleedBox = MediaBox.
- Einfarbige Ränder (heller Seitenhintergrund, flächige Kapitelseiten) werden vektoriell in exakt der Randfarbe verlängert.
- Ränder mit Bild/Verlauf/Grafik werden mit gespiegeltem Randstreifen (300 dpi) verlängert.
- Links bleiben klickbar (Rechtecke werden mitverschoben). Bilder werden nicht neu komprimiert.
"""
import sys, io, subprocess, tempfile
from pathlib import Path
import numpy as np
from PIL import Image
import pikepdf
from pikepdf import Pdf, Name, Dictionary, Array

src, dst = sys.argv[1], sys.argv[2]

# 0) Vollflächen-Seiten entzerren: Chrome verkleinert Seiten mit "page:bleed" (Shrink-to-fit, ca. 98,8 %),
#    dadurch bleibt unten/rechts ein heller Streifen stehen. Skalierung aus dem Seiteninhalt lesen
#    ("X 0 0 X 0 0 cm", Normalwert 3.125) und die Seite verlustfrei als Vektor um die linke obere Ecke zurückskalieren.
import re as _re
def _entzerren(path):
    pdf0 = Pdf.open(path); fixed = []
    for i, pg in enumerate(pdf0.pages):
        s = b"".join(c.read_bytes() for c in (pg.obj.Contents if isinstance(pg.obj.Contents, Array) else [pg.obj.Contents])).decode("latin1")
        sc = [float(x) for x in _re.findall(r"^([\d.]+) 0 0 \1 0 0 cm", s, _re.M)]
        sc = [x for x in sc if abs(x - 3.125) > 1e-3]
        if not sc: continue
        k = 3.125 / min(sc)
        mb = [float(x) for x in pg.mediabox]; H = mb[3]
        raw = s.encode("latin1")                                   # Inhalt kopieren (as_form_xobject teilt den Stream, der gleich ersetzt wird)
        form = pdf0.make_stream(raw); form.Type = Name.XObject; form.Subtype = Name.Form
        form.BBox = Array(mb); form.Resources = pg.obj.Resources
        pg.obj.Resources = Dictionary(XObject=Dictionary(E0=form))
        pg.obj.Contents = pdf0.make_stream(f"q {k:.6f} 0 0 {k:.6f} 0 {H - k*H:.4f} cm /E0 Do Q".encode())
        fixed.append((i + 1, round(k, 4)))
    t = Path(tempfile.mkdtemp()) / "entzerrt.pdf"; pdf0.save(t)
    print(f"Entzerrt: {len(fixed)} Seiten {fixed[:3]}…" if fixed else "Entzerrt: keine Seiten")
    return str(t)
src = _entzerren(src)
MM = next((float(a.split("=")[1]) for a in sys.argv if a.startswith("--mm=")), 3.0)
B = MM * 72 / 25.4                       # Beschnitt in pt
DPI = 300
tmp = Path(tempfile.mkdtemp())

# 1) Randanalyse auf grober Rasterung
subprocess.run(["pdftoppm", "-r", "50", "-png", src, str(tmp / "lo")], check=True)
lo = sorted(tmp.glob("lo-*.png"))

def edge_info(path):
    a = np.asarray(Image.open(path).convert("RGB")).astype(int)
    strips = {"T": a[:2], "B": a[-2:], "L": a[:, :2], "R": a[:, -2:]}
    uni = {k: v.reshape(-1, 3).std(0).max() <= 1.5 for k, v in strips.items()}
    cols = {k: tuple(np.median(v.reshape(-1, 3), 0).astype(int)) for k, v in strips.items()}
    return uni, cols

pdf = Pdf.open(src)
out = Pdf.new()
n_mirror = 0
for idx, page in enumerate(pdf.pages):
    mb = [float(x) for x in page.mediabox]
    w0, h0 = mb[2] - mb[0], mb[3] - mb[1]
    W, H = (595.2756, 841.8898) if abs(w0 - 595.28) < 1.5 and abs(h0 - 841.89) < 1.5 else (w0, h0)   # Chrome liefert A4 auf 1/100 pt gerundet → exakt A4
    dx, dy = (W - w0) / 2, (H - h0) / 2
    NW, NH = W + 2 * B, H + 2 * B
    uni, cols = edge_info(lo[idx])
    np_ = out.add_blank_page(page_size=(NW, NH))
    form = out.copy_foreign(page.as_form_xobject())
    res = Dictionary(XObject=Dictionary(P0=form))
    ops, post = [], []
    all_uni = all(uni.values()) and len(set(cols.values())) == 1
    if all_uni:
        r, g, b_ = [c / 255 for c in cols["T"]]
        ops.append(f"q {r:.4f} {g:.4f} {b_:.4f} rg 0 0 {NW:.3f} {NH:.3f} re f Q")
    else:
        # Seite hochauflösend rastern, Rand gespiegelt verlängern
        n_mirror += 1
        subprocess.run(["pdftoppm", "-r", str(DPI), "-f", str(idx + 1), "-l", str(idx + 1), "-png", src, str(tmp / "hi")], check=True)
        hp = sorted(tmp.glob("hi-*.png"))[-1]
        a = np.asarray(Image.open(hp).convert("RGB")); hp.unlink()
        px = int(round((B + dx) / 72 * DPI))                  # Pixel bis zur Beschnittkante
        pad = np.pad(a, ((px, px), (px, px), (0, 0)), mode="symmetric")
        ph, pw = pad.shape[:2]
        sx, sy = NW / pw, NH / ph                             # pt pro Pixel
        q = px + 3                                            # 3 px (≈0,25 mm) Überlappung nach innen deckt die Seitenkante
        parts = {"T": pad[:q], "Bo": pad[-q:], "L": pad[:, :q], "R": pad[:, -q:]}
        geo = {"T": (0, NH - q * sy, NW, q * sy), "Bo": (0, 0, NW, q * sy),
               "L": (0, 0, q * sx, NH), "R": (NW - q * sx, 0, q * sx, NH)}
        for k, arr in parts.items():
            buf = io.BytesIO(); Image.fromarray(arr).save(buf, "JPEG", quality=94, subsampling=0)
            im = pikepdf.Stream(out, buf.getvalue()); im.Type = Name.XObject; im.Subtype = Name.Image
            im.Width, im.Height = arr.shape[1], arr.shape[0]; im.ColorSpace = Name.DeviceRGB
            im.BitsPerComponent = 8; im.Filter = Name.DCTDecode
            res.XObject[Name("/I" + k)] = im
            x, y, w, h = geo[k]
            post.append(f"q {w:.3f} 0 0 {h:.3f} {x:.3f} {y:.3f} cm /I{k} Do Q")
    ops.append(f"q 1 0 0 1 {B + dx - mb[0]:.4f} {B + dy - mb[1]:.4f} cm /P0 Do Q")
    ops += post
    np_.obj.Contents = out.make_stream("\n".join(ops).encode())
    np_.obj.Resources = res
    np_.obj.TrimBox = Array([B, B, B + W, B + H])
    np_.obj.BleedBox = Array([0, 0, NW, NH])
    # Links übernehmen
    if "/Annots" in page.obj:
        annots = Array()
        for an in page.obj.Annots:
            if not ("/A" in an and an.A.get("/S") == Name.URI): continue   # nur Web-Links, interne Sprünge entfallen im Druck
            na = out.copy_foreign(an)
            if "/Rect" in na:
                r_ = [float(v) for v in na.Rect]
                ox, oy = B + dx - mb[0], B + dy - mb[1]
                na.Rect = Array([r_[0] + ox, r_[1] + oy, r_[2] + ox, r_[3] + oy])
            if "/P" in na: del na["/P"]
            annots.append(na)
        np_.obj.Annots = annots

out.docinfo = out.copy_foreign(pdf.docinfo) if pdf.docinfo else out.docinfo
out.docinfo[Name.Title] = "Die Schwarz Gruppe im Medienjahr 2026 – Druckfassung"
out.save(dst)
print(f"OK {len(out.pages)} Seiten · {NW*25.4/72:.2f} × {NH*25.4/72:.2f} mm (Endformat {W*25.4/72:.1f} × {H*25.4/72:.1f}) · {n_mirror} Seiten mit gespiegeltem Rand → {dst}")
