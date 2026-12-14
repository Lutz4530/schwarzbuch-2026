"""Druckfarben Schwarzbuch: CI-Farben → CMYK (Styleguide), Profil-Wandlung, deckende Mischfarben statt Transparenz.

Wird von build.py (Druckfassung: Transparenzen durch deckende Mischfarben ersetzen) und cmyk.py/x3.py
(RGB-Vektorfarben → DeviceCMYK) gemeinsam benutzt, damit jede Mischfarbe exakt ihren CMYK-Wert bekommt.
Mischen passiert in CMYK: Ergebnis = a · Vordergrund + (1 − a) · Hintergrund (so wie die Druckmaschine es sähe).
"""
import json, math
from pathlib import Path
from PIL import Image, ImageCms

ICC = str(Path(__file__).parent / "ISOcoated_v2_300_eci.icc")
TAC = 300

CI = {  # RGB 0..255 → CMYK % (Styleguide Christ & Company, Druck)
    "indigo":   ((59, 69, 242),   (80, 73, 0, 0)),
    "hellblau": ((199, 229, 253), (19, 3, 0, 0)),
    "akzent":   ((51, 255, 255),  (49, 0, 13, 0)),
    "hell":     ((237, 247, 255), (5, 1, 0, 0)),
    "dunkel":   ((9, 15, 29),     (81, 85, 88, 77)),   # 331 % → per tac_limit auf 300 %
    "weiss":    ((255, 255, 255), (0, 0, 0, 0)),
    "schwarz":  ((0, 0, 0),       (0, 0, 0, 100)),
}
# Seitenverläufe wie im CSS: radial, Ellipse 130 % × 110 % um die rechte untere Ecke
GRAD = {
    "g-dark":  [(0.0, (19, 32, 255)), (0.55, (59, 69, 242)), (1.0, (58, 67, 230))],
    "g-light": [(0.0, (199, 229, 253)), (0.70, (237, 247, 255))],
}

_tf = None
def prof(rgb255):
    global _tf
    if _tf is None:
        _tf = ImageCms.buildTransform(ImageCms.createProfile("sRGB"), ImageCms.getOpenProfile(ICC), "RGB", "CMYK",
                                      renderingIntent=1, flags=ImageCms.Flags.BLACKPOINTCOMPENSATION)
    v = ImageCms.applyTransform(Image.new("RGB", (1, 1), tuple(int(round(c)) for c in rgb255)), _tf).getpixel((0, 0))
    return [x / 2.55 for x in v]

def tac_limit(c):
    c = [min(100.0, max(0.0, x)) for x in c]
    if sum(c) > TAC:
        cmy = sum(c[:3]); f = (TAC - c[3]) / cmy
        c = [c[0] * f, c[1] * f, c[2] * f, c[3]]
    return c

REG = {}          # (r,g,b) → cmyk % (Mischfarben aus build.py)
_cache = {}
def cmyk_of(rgb255):
    """RGB 0..255 → CMYK in %. Reihenfolge: registrierte Mischfarbe, CI exakt, nahe CI (CI + Profil-Differenz), Profil."""
    key = tuple(int(round(v)) for v in rgb255)
    if key in REG: return list(REG[key])
    if key in _cache: return list(_cache[key])
    best, d = None, 1e9
    for n, (r, c) in CI.items():
        dd = math.dist(key, r)
        if dd < d: best, d = n, dd
    r, c = CI[best]
    if d <= 1.5: out = list(c)
    elif d <= 40 and best not in ("weiss", "schwarz"):
        p, pc = prof(key), prof(r)
        out = [c[i] + p[i] - pc[i] for i in range(4)]
    else: out = prof(key)
    out = tac_limit(out)
    _cache[key] = out
    return list(out)

def grad_cmyk(kind, x, y, W, H):
    """CMYK % des Seitenverlaufs an Punkt (x, y) (CSS-Koordinaten, y nach unten) einer W × H-Seite."""
    t = math.hypot((x - W) / (1.3 * W), (y - H) / (1.1 * H))
    st = GRAD[kind]
    if t <= st[0][0]: return cmyk_of(st[0][1])
    for (o0, c0), (o1, c1) in zip(st, st[1:]):
        if t <= o1:
            f = (t - o0) / (o1 - o0); a, b = cmyk_of(c0), cmyk_of(c1)
            return [a[i] + (b[i] - a[i]) * f for i in range(4)]
    return cmyk_of(st[-1][1])

def _cmyk_to_rgb_preview(c):
    """Bildschirmnahe RGB-Vorschau einer CMYK-Farbe (nur fürs HTML; maßgeblich ist der registrierte CMYK-Wert)."""
    return tuple(int(round(255 * (1 - c[i] / 100) * (1 - c[3] / 100))) for i in range(3))

def register(cmyk, hint_rgb):
    """Liefert einen eindeutigen RGB-Schlüssel für die CMYK-Farbe und merkt ihn sich."""
    cmyk = [round(v, 2) for v in tac_limit(cmyk)]
    base = tuple(int(round(v)) for v in hint_rgb)
    taken = {tuple(r) for _, (r, _c) in CI.items()}
    for dr in range(0, 40):
        for cand in ((base[0], base[1], min(255, base[2] + dr)), (base[0], base[1], max(0, base[2] - dr))):
            if cand in REG and [round(v, 2) for v in REG[cand]] == cmyk: return cand
            if cand not in REG and cand not in taken and cand not in _cache:
                REG[cand] = cmyk; return cand
    raise RuntimeError("kein freier RGB-Schlüssel")

def mix(fg_rgb, alpha, bg_cmyk, bg_rgb_hint):
    """Deckende Ersatzfarbe: fg mit Deckkraft alpha über Hintergrund (CMYK %). → RGB-Schlüssel"""
    f = cmyk_of(fg_rgb)
    c = [alpha * f[i] + (1 - alpha) * bg_cmyk[i] for i in range(4)]
    hint = tuple(alpha * fg_rgb[i] + (1 - alpha) * bg_rgb_hint[i] for i in range(3))
    return register(c, hint)

def save(path): Path(path).write_text(json.dumps({",".join(map(str, k)): v for k, v in REG.items()}, indent=0))
def load(path):
    if path and Path(path).exists():
        for k, v in json.loads(Path(path).read_text()).items(): REG[tuple(int(x) for x in k.split(","))] = v
