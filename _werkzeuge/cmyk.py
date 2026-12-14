#!/usr/bin/env python3
"""Druck-PDF (RGB, mit Beschnitt) → CMYK-Druck-PDF nach PDF/X-4 für ISO Coated v2 300 % (ECI).

  python3 _werkzeuge/cmyk.py Schwarzbuch_2026_Druck_3mm_<v>.pdf Schwarzbuch_2026_Druck_CMYK_<v>.pdf --icc=ISOcoated_v2_300_eci.icc

Warum X-4 statt X-3: Das Buch nutzt Transparenzen (Deckkraft, weiche Masken) auf ca. 130 Seiten. PDF/X-3 verbietet
Transparenz; Ghostscript würde diese Seiten komplett als 720-dpi-Bild rastern (Text als Pixel). X-4 behält Vektoren und Text.

1) Vektorfarben: CI-Farben exakt auf die CMYK-Werte aus dem Styleguide (Dunkel auf 300 % Farbauftrag begrenzt),
   übrige Farben per Profil; Verlaufs-Stützpunkte ebenso (nahe an einer CI-Farbe → CI-Wert + Profil-Differenz).
2) Links entfernen (im Druck ohne Funktion, in PDF/X unerwünscht).
3) Ghostscript wandelt die Bilder (RGB/ICC → CMYK, perzeptiv, JPEG Q95, keine Neuberechnung der Auflösung);
   DeviceCMYK-Vektoren bleiben unverändert.
4) PDF/X-4-Kennzeichnung: OutputIntent mit eingebettetem Profil (FOGRA39-Basis), Info + XMP, TrimBox/BleedBox.
"""
import sys, re, subprocess, tempfile, uuid, datetime as dt
from pathlib import Path
import pikepdf
from pikepdf import Pdf, Name, Dictionary, Array, String
from PIL import Image, ImageCms

src, dst = sys.argv[1], sys.argv[2]
ICC = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--icc=")), str(Path(__file__).parent / "ISOcoated_v2_300_eci.icc"))
TAC = 300

# --- Farbtabelle (Styleguide Christ & Company, Druck) ---------------------------------------------
CI = {  # RGB 0..255 → CMYK %
    "indigo":   ((59, 69, 242),   (80, 73, 0, 0)),
    "hellblau": ((199, 229, 253), (19, 3, 0, 0)),
    "akzent":   ((51, 255, 255),  (49, 0, 13, 0)),
    "hell":     ((237, 247, 255), (5, 1, 0, 0)),
    "dunkel":   ((9, 15, 29),     (81, 85, 88, 77)),   # Styleguide = 331 % → unten auf 300 % begrenzt
    "weiss":    ((255, 255, 255), (0, 0, 0, 0)),
    "schwarz":  ((0, 0, 0),       (0, 0, 0, 100)),
}
_t = ImageCms.buildTransform(ImageCms.createProfile("sRGB"), ImageCms.getOpenProfile(ICC), "RGB", "CMYK", renderingIntent=1)
def prof(rgb):
    v = ImageCms.applyTransform(Image.new("RGB", (1, 1), tuple(int(round(c)) for c in rgb)), _t).getpixel((0, 0))
    return [x / 2.55 for x in v]

def tac_limit(c):
    c = [min(100.0, max(0.0, x)) for x in c]
    s = sum(c)
    if s > TAC:                                    # CMY proportional reduzieren, K behalten
        cmy = sum(c[:3]); f = (TAC - c[3]) / cmy
        c = [c[0] * f, c[1] * f, c[2] * f, c[3]]
    return c

_cache = {}
def to_cmyk(rgb):
    """rgb 0..1 → cmyk 0..1"""
    key = tuple(round(x * 255) for x in rgb)
    if key in _cache: return _cache[key]
    best, d = None, 1e9
    for n, (r, c) in CI.items():
        dd = sum((a - b) ** 2 for a, b in zip(key, r)) ** .5
        if dd < d: best, d = n, dd
    r, c = CI[best]
    if d <= 1.5: out = list(c)
    elif d <= 40 and best not in ("weiss", "schwarz"):
        p, pc = prof(key), prof(r)
        out = [c[i] + p[i] - pc[i] for i in range(4)]
    else: out = prof(key)
    out = tac_limit(out)
    res = tuple(round(x / 100, 4) for x in out)
    _cache[key] = res
    return res

NUM = rb"(-?(?:\d+\.?\d*|\.\d+))"
RX = re.compile(rb"(?<![\w.\-])" + NUM + rb"\s+" + NUM + rb"\s+" + NUM + rb"\s+(rg|RG)\b")
def fmt(v): return (b"%.4f" % v).rstrip(b"0").rstrip(b".") or b"0"
def conv_stream(data, gray=False):
    def rep(m):
        r, g, b = (float(m.group(i)) for i in (1, 2, 3)); op = m.group(4)
        if gray:
            y = .299 * r + .587 * g + .114 * b
            return fmt(y) + (b" g" if op == b"rg" else b" G")
        c = to_cmyk((r, g, b))
        return b" ".join(fmt(x) for x in c) + (b" k" if op == b"rg" else b" K")
    return RX.sub(rep, data)

def conv_func(f):
    if "/C0" in f: f.C0 = Array([float(x) for x in to_cmyk([float(v) for v in f.C0])])
    else: f.C0 = Array(list(to_cmyk((0, 0, 0))))
    if "/C1" in f: f.C1 = Array([float(x) for x in to_cmyk([float(v) for v in f.C1])])
    else: f.C1 = Array(list(to_cmyk((1, 1, 1))))

def conv_function(fn):
    t = int(fn.FunctionType)
    if t == 2: conv_func(fn)
    elif t == 3:
        for sub in fn.Functions: conv_function(sub)
    else: raise SystemExit(f"Funktionstyp {t} im Verlauf nicht unterstützt")
    if "/Range" in fn: fn.Range = Array([0, 1] * 4)

pdf = Pdf.open(src)
smask_g = set()
for o in pdf.objects:
    if isinstance(o, pikepdf.Dictionary) and isinstance(o.get("/SMask"), pikepdf.Dictionary) and "/G" in o.SMask:
        smask_g.add(o.SMask.G.objgen)
        if "/BC" in o.SMask: o.SMask.BC = Array([0])
n_str = n_sh = 0
for o in list(pdf.objects):
    if isinstance(o, pikepdf.Stream):
        st = o.get("/Subtype");
        if st == "/Image": continue
        if o.get("/Type") == "/Metadata" or "/N" in o and "/Alternate" in o: continue   # ICC-Profile, XMP
        try: data = o.read_bytes()
        except Exception: continue
        if not RX.search(data): continue
        is_mask = o.objgen in smask_g
        o.write(conv_stream(data, gray=is_mask)); n_str += 1
        if is_mask and "/Group" in o: o.Group.CS = Name.DeviceGray
    shs = []
    if isinstance(o, (pikepdf.Dictionary, pikepdf.Stream)):
        if "/ShadingType" in o: shs.append(o)
        if o.get("/PatternType") == 2 and "/Shading" in o: shs.append(o.Shading)   # Verlauf oft als direktes Objekt im Pattern
    for sh in shs:
        if sh.get("/ColorSpace") != "/DeviceRGB": continue
        conv_function(sh.Function); sh.ColorSpace = Name.DeviceCMYK
        if "/Background" in sh: sh.Background = Array(list(to_cmyk([float(v) for v in sh.Background])))
        n_sh += 1
for pg in pdf.pages:
    if "/Annots" in pg.obj: del pg.obj["/Annots"]
    if "/Group" in pg.obj and pg.obj.Group.get("/CS") == "/DeviceRGB": pg.obj.Group.CS = Name.DeviceCMYK

tmp = Path(tempfile.mkdtemp())
pdf.save(tmp / "vek.pdf")
print(f"Vektorfarben: {n_str} Streams, {n_sh} Verläufe → CMYK")
for n, (r, c) in CI.items(): print(f"  {n:9s} {r} → {[round(x*100) for x in to_cmyk([v/255 for v in r])]}")

# --- Ghostscript: Bilder wandeln -------------------------------------------------------------------
gs = ["gs", "-q", "-dBATCH", "-dNOPAUSE", "-dSAFER", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.6",
      "-sColorConversionStrategy=CMYK", "-sProcessColorModel=DeviceCMYK", f"-sOutputICCProfile={ICC}",
      "-dRenderIntent=0", "-dOverrideICC=false",
      "-dAutoFilterColorImages=false", "-dColorImageFilter=/DCTEncode", "-dAutoFilterGrayImages=false", "-dGrayImageFilter=/DCTEncode",
      "-dJPEGQ=95", "-dDownsampleColorImages=false", "-dDownsampleGrayImages=false", "-dDownsampleMonoImages=false",
      "-dEmbedAllFonts=true", "-dSubsetFonts=true", "-dDetectDuplicateImages=true", "-dPreserveAnnots=false",
      f"-sOutputFile={tmp/'gs.pdf'}", str(tmp / "vek.pdf")]
subprocess.run(gs, check=True)

# --- PDF/X-4 kennzeichnen ---------------------------------------------------------------------------
out = Pdf.open(tmp / "gs.pdf")
srcb = Pdf.open(src)
for p_out, p_src in zip(out.pages, srcb.pages):                 # Boxen sicher übernehmen
    for b in ("/MediaBox", "/TrimBox", "/BleedBox"):
        if b in p_src.obj: p_out.obj[b] = Array([float(x) for x in p_src.obj[b]])
    if "/CropBox" in p_out.obj: del p_out.obj["/CropBox"]
icc = out.make_stream(Path(ICC).read_bytes()); icc.N = 4
out.Root.OutputIntents = Array([Dictionary(Type=Name.OutputIntent, S=Name.GTS_PDFX,
    OutputConditionIdentifier=String("FOGRA39"), OutputCondition=String("ISO Coated v2 300% (ECI)"),
    RegistryName=String("http://www.color.org"), Info=String("ISO Coated v2 300% (ECI), FOGRA39, TAC 300%"),
    DestOutputProfile=icc)])
title = "Die Schwarz Gruppe im Medienjahr 2026 – Druckfassung"
now = dt.datetime.now(dt.timezone.utc).astimezone()
out.docinfo[Name.Title] = title
out.docinfo[Name.GTS_PDFXVersion] = "PDF/X-4"
out.docinfo[Name.Trapped] = Name("/False")
out.docinfo[Name.Creator] = "Buero Lindemann – Schwarzbuch-Build"
with out.open_metadata(set_pikepdf_as_editor=False) as m:
    m["dc:title"] = title
    m["pdfxid:GTS_PDFXVersion"] = "PDF/X-4"
    m["pdf:Trapped"] = "False"
    m["xmpMM:DocumentID"] = f"uuid:{uuid.uuid4()}"
    m["xmpMM:InstanceID"] = f"uuid:{uuid.uuid4()}"
    m["xmpMM:VersionID"] = "1"
    m["xmpMM:RenditionClass"] = "default"
    m["xmp:CreateDate"] = m["xmp:ModifyDate"] = m["xmp:MetadataDate"] = now.isoformat(timespec="seconds")
    m["xmp:CreatorTool"] = "Buero Lindemann – Schwarzbuch-Build"
out.save(dst, min_version="1.6")
print("OK →", dst)
