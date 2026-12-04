#!/usr/bin/env python3
"""Kurz-PDF für Präsentationen: Cover, Vorwort, 1. Inhaltsseite, Kapitel Januar, je ein Beispiel pro Artikel-Stil, Abschluss."""
from pypdf import PdfReader, PdfWriter
import re, sys
r = PdfReader("Schwarzbuch_2026.pdf"); txt = [(p.extract_text() or "") for p in r.pages]
def first(pred, after=0): return next(i for i, t in enumerate(txt) if i > after and pred(t))
kap = lambda n: first(lambda t: re.search(r"K\s*A\s*P\s*I\s*T\s*E\s*L\s*" + r"\s*".join(f"{n:02d}"), t), -1)
chap = kap(1)
bild = first(lambda t: "@@A" in t and "LIDL-CHEF" in t.upper(), chap)
hb   = first(lambda t: "@@A" in t and "ALEPH" in t.upper() and "eingebaut" not in t, chap)
pwc  = first(lambda t: "@@A" in t and "SOUVERÄNE CLOUD" in t.upper(), chap)
sel = [0, 1, 2, chap, bild, bild + 1, hb, hb + 1, kap(2), kap(3), pwc, pwc + 1, pwc + 2, len(r.pages) - 1]
w = PdfWriter(); [w.add_page(r.pages[s]) for s in sel]
w.write(sys.argv[1] if len(sys.argv) > 1 else "Schwarzbuch_2026_Praesentation.pdf"); print([s + 1 for s in sel])
