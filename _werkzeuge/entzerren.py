"""Vollflächen-Seiten entzerren.

Chrome verkleinert Seiten mit "page:bleed" (Shrink-to-fit, ca. 98,8 %), weil ein Hilfselement über die Satzbreite ragt;
dadurch bleibt unten/rechts ein heller Streifen stehen. Die Skalierung wird aus dem Seiteninhalt gelesen ("X 0 0 X 0 0 cm",
Normalwert 3.125) und die Seite verlustfrei als Vektor um die linke obere Ecke auf 100 % zurückskaliert (Links mit).

  from entzerren import entzerren; entzerren(src, dst)      # oder: python3 _werkzeuge/entzerren.py in.pdf out.pdf
"""
import re, sys
from pikepdf import Pdf, Name, Dictionary, Array

def entzerren(path, dst, log=print):
    pdf0 = Pdf.open(path); fixed = []
    for i, pg in enumerate(pdf0.pages):
        s = b"".join(c.read_bytes() for c in (pg.obj.Contents if isinstance(pg.obj.Contents, Array) else [pg.obj.Contents])).decode("latin1")
        sc = [float(x) for x in re.findall(r"^([\d.]+) 0 0 \1 0 0 cm", s, re.M)]
        sc = [x for x in sc if abs(x - 3.125) > 1e-3]
        if not sc: continue
        k = 3.125 / min(sc)
        mb = [float(x) for x in pg.mediabox]; H = mb[3]
        form = pdf0.make_stream(s.encode("latin1")); form.Type = Name.XObject; form.Subtype = Name.Form
        form.BBox = Array(mb); form.Resources = pg.obj.Resources
        pg.obj.Resources = Dictionary(XObject=Dictionary(E0=form))
        pg.obj.Contents = pdf0.make_stream(f"q {k:.6f} 0 0 {k:.6f} 0 {H - k*H:.4f} cm /E0 Do Q".encode())
        for an in pg.obj.get("/Annots", []):                 # Linkflächen mitskalieren
            if "/Rect" in an:
                r = [float(v) for v in an.Rect]
                an.Rect = Array([r[0] * k, H - (H - r[1]) * k, r[2] * k, H - (H - r[3]) * k])
        fixed.append((i + 1, round(k, 4)))
    pdf0.save(dst)
    log(f"Entzerrt: {len(fixed)} Seiten {fixed[:3]}…" if fixed else "Entzerrt: keine Seiten")
    return fixed

if __name__ == "__main__":
    entzerren(sys.argv[1], sys.argv[2])
