#!/usr/bin/env python3
"""Druck-PDF mit Beschnitt (RGB, aus build.py --druck + beschnitt.py) → PDF/X-3:2002, CMYK ISO Coated v2 300 % (ECI).

  python3 _werkzeuge/x3.py Schwarzbuch_2026_Druck_3mm_<v>.pdf Schwarzbuch_2026_Druck_PDFX3_<v>.pdf --farben=druck_a4_<v>.pdf.farben.json [--ref=ref.pdf]

Ablauf
 1. Vektorfarben → DeviceCMYK: CI-Farben exakt laut Styleguide, deckende Mischfarben aus build.py (Registry .farben.json)
    exakt, übrige per Profil. Verläufe (Shadings) ebenso.
 2. Bilder → DeviceCMYK mit lcms (Quellprofil = eingebettetes ICC bzw. sRGB; Fotos perzeptiv, Grafiken relativ farbmetrisch
    mit Tiefenkompensierung). Damit sind alle Farben schon vor Ghostscript endgültig.
 3. Transparenz verrechnen – ohne Text zu rastern:
    · Deckkraft 0 (unsichtbare Seitenmarker): Text bleibt als unsichtbarer Text (Tr 3), Flächen entfallen.
    · Bild mit Alpha/Deckkraft < 1 (Logos): die Seite wird bis einschließlich dieses Bildes gerendert – im Pixelraster des
      Bildes selbst (Seitenausschnitt = Bildfläche, Auflösung = Bildauflösung) – und das Bild durch dieses deckende
      CMYK-Bild ersetzt. Ergebnis pixelgenau identisch mit der transparenten Darstellung.
    · Weiche Maske über einem Foto (Schatten hinter Bildunterschrift): wird genauso ins darunterliegende Foto eingerechnet.
 4. Ghostscript -dPDFX schreibt PDF/X-3:2002 (PDF 1.3, OutputIntent mit eingebettetem Profil). Fotos JPEG ~Q95 ohne
    Farb-Unterabtastung, Grafiken verlustfrei.
 5. Optional --ref: legt eine transparente CMYK-Referenz (Schritte 1–2 ohne 3) ab – für den Pixelvergleich in druckcheck.py.
"""
import sys, re, io, zlib, subprocess, tempfile, shutil
from pathlib import Path
import pikepdf
from pikepdf import Pdf, Name, Dictionary, Array, Operator, Matrix
from PIL import Image, ImageCms
sys.path.insert(0, str(Path(__file__).parent))
import druckfarben as DF

args = [a for a in sys.argv[1:] if not a.startswith("--")]
src, dst = args[0], args[1]
opt = {a.split("=", 1)[0][2:]: (a.split("=", 1)[1] if "=" in a else True) for a in sys.argv[1:] if a.startswith("--")}
DF.load(opt.get("farben"))
ICC = DF.ICC
TMP = Path(tempfile.mkdtemp())
log = print

# ---------------------------------------------------------------- 1. Vektorfarben
NUM = rb"(-?(?:\d+\.?\d*|\.\d+))"
RX = re.compile(rb"(?<![\w.\-])" + NUM + rb"\s+" + NUM + rb"\s+" + NUM + rb"\s+(rg|RG)\b")
def fmt(v): return (b"%.4f" % v).rstrip(b"0").rstrip(b".") or b"0"
def k01(rgb01): return [round(v / 100, 4) for v in DF.cmyk_of([x * 255 for x in rgb01])]
def conv_stream(data, gray=False):
    def rep(m):
        r, g, b = (float(m.group(i)) for i in (1, 2, 3)); op = m.group(4)
        if gray:
            return fmt(.299 * r + .587 * g + .114 * b) + (b" g" if op == b"rg" else b" G")
        return b" ".join(fmt(x) for x in k01((r, g, b))) + (b" k" if op == b"rg" else b" K")
    return RX.sub(rep, data)

def conv_function(fn):
    t = int(fn.FunctionType)
    if t == 2:
        fn.C0 = Array(k01([float(v) for v in fn.get("/C0", Array([0, 0, 0]))]))
        fn.C1 = Array(k01([float(v) for v in fn.get("/C1", Array([1, 1, 1]))]))
    elif t == 3:
        for sub in fn.Functions: conv_function(sub)
    else: raise SystemExit(f"Funktionstyp {t} im Verlauf nicht unterstützt")
    if "/Range" in fn: fn.Range = Array([0, 1] * 4)

pdf = Pdf.open(src)
for pg in pdf.pages: pg.contents_coalesce()
smask_g = set()
for o in pdf.objects:
    if isinstance(o, pikepdf.Dictionary) and isinstance(o.get("/SMask"), pikepdf.Dictionary) and "/G" in o.SMask:
        smask_g.add(o.SMask.G.objgen)
        if "/BC" in o.SMask: o.SMask.BC = Array([0])
n_str = n_sh = 0
for o in list(pdf.objects):
    if isinstance(o, pikepdf.Stream) and o.get("/Subtype") != "/Image" and o.get("/Type") != "/Metadata" and "/Alternate" not in o:
        try: data = o.read_bytes()
        except Exception: data = b""
        if RX.search(data):
            m = o.objgen in smask_g
            o.write(conv_stream(data, gray=m)); n_str += 1
            if m and "/Group" in o: o.Group.CS = Name.DeviceGray
    if isinstance(o, (pikepdf.Dictionary, pikepdf.Stream)):
        shs = ([o] if "/ShadingType" in o else []) + ([o.Shading] if o.get("/PatternType") == 2 and "/Shading" in o else [])
        for sh in shs:
            if sh.get("/ColorSpace") != "/DeviceRGB": continue
            conv_function(sh.Function); sh.ColorSpace = Name.DeviceCMYK
            if "/Background" in sh: sh.Background = Array(k01([float(v) for v in sh.Background]))
            n_sh += 1
for pg in pdf.pages:
    if "/Annots" in pg.obj: del pg.obj["/Annots"]
    if "/Group" in pg.obj: del pg.obj["/Group"]
log(f"1) Vektorfarben: {n_str} Streams, {n_sh} Verläufe → CMYK ({len(DF.REG)} Mischfarben aus Registry)")

# ---------------------------------------------------------------- 2. Bilder → CMYK
OUT = ImageCms.getOpenProfile(ICC); SRGB = ImageCms.createProfile("sRGB")
_tfs = {}
def tf(src_prof, key, intent):
    k = (key, intent)
    if k not in _tfs:
        _tfs[k] = ImageCms.buildTransform(src_prof, OUT, "RGB", "CMYK", renderingIntent=intent,
                                          flags=ImageCms.Flags.BLACKPOINTCOMPENSATION if intent == 1 else 0)
    return _tfs[k]
def jpeg_cmyk(img):
    """CMYK-JPEG wie aus Photoshop/InDesign: Adobe-Marker (invertiert) + /Decode [1 0 …], Q95, 4:4:4."""
    b = io.BytesIO(); img.save(b, "JPEG", quality=95, subsampling=0, optimize=True); return b.getvalue()
def write_image(o, img, photo):
    if photo:
        o.write(jpeg_cmyk(img), filter=Name.DCTDecode); o.Decode = Array([1, 0] * 4)
    else:
        o.write(zlib.compress(img.tobytes(), 6), filter=Name.FlateDecode)
        if "/Decode" in o: del o["/Decode"]
    if "/DecodeParms" in o: del o["/DecodeParms"]
    o.ColorSpace = Name.DeviceCMYK; o.BitsPerComponent = 8; o.Width, o.Height = img.width, img.height
n_img = 0
for o in list(pdf.objects):
    if not (isinstance(o, pikepdf.Stream) and o.get("/Subtype") == "/Image"): continue
    if o.objgen in {s.objgen for s in []}: continue
    cs = o.get("/ColorSpace")
    if cs == "/DeviceGray" or cs == "/DeviceCMYK" or o.get("/ImageMask"): continue
    pi = pikepdf.PdfImage(o)
    im = pi.as_pil_image()
    if im.mode != "RGB": im = im.convert("RGB")
    sp, key = SRGB, "srgb"
    if isinstance(cs, Array) and cs[0] == "/ICCBased":
        raw = cs[1].read_bytes(); sp = ImageCms.ImageCmsProfile(io.BytesIO(raw)); key = hash(raw)
    photo = o.get("/Filter") == "/DCTDecode"
    cm = ImageCms.applyTransform(im, tf(sp, key, 0 if photo else 1))
    smask = o.get("/SMask")
    write_image(o, cm, photo)
    if photo: o.Foto = True                                   # Merker für Schritt 3 (wird vor dem Speichern entfernt)
    if smask is not None: o.SMask = smask
    n_img += 1
log(f"2) Bilder → CMYK: {n_img}")
pdf.save(TMP / "cmyk_transparent.pdf")   # (/Foto-Merker stört Renderer nicht)
if opt.get("ref"): shutil.copy(TMP / "cmyk_transparent.pdf", opt["ref"])
if opt.get("nur-ref"): sys.exit(0)

# ---------------------------------------------------------------- 3. Transparenz verrechnen
PAINT = {"f", "F", "f*", "B", "B*", "b", "b*", "S", "s", "sh"}
TEXT = {"Tj", "TJ", "'", '"'}

def ext_state(res, name):
    gs = (res.get("/ExtGState") or {}).get(name)
    if gs is None: return {}
    d = {}
    if "/ca" in gs: d["ca"] = float(gs.ca)
    if "/CA" in gs: d["CA"] = float(gs.CA)
    if "/SMask" in gs: d["smask"] = isinstance(gs.SMask, pikepdf.Dictionary)
    return d

def walk(stream_obj, res, ctm, path, events, inherited):
    """Geht einen Inhaltsstrom durch; sammelt Ereignisse: Bilder (mit Transparenz-Zustand), Mal-Operationen unter Transparenz."""
    ops = pikepdf.parse_content_stream(stream_obj)
    st = dict(inherited); stack = []
    cur = Matrix(ctm)
    pts = []; pend_clip = False
    def dev(x, y): return (cur.a * x + cur.c * y + cur.e, cur.b * x + cur.d * y + cur.f)
    for i, (operands, op) in enumerate(ops):
        o = str(op)
        # Pfad-Geometrie (für Restflächen-Erkennung) und Rechteck-Clips mitführen
        if o == "re":
            x, y, w, h = [float(v) for v in operands]
            pts += [dev(x, y), dev(x + w, y), dev(x, y + h), dev(x + w, y + h)]
        elif o in ("m", "l"): pts.append(dev(*[float(v) for v in operands]))
        elif o == "c": pts += [dev(float(operands[k]), float(operands[k + 1])) for k in (0, 2, 4)]
        elif o in ("v", "y"): pts += [dev(float(operands[k]), float(operands[k + 1])) for k in (0, 2)]
        elif o in ("W", "W*"): pend_clip = True
        if o in ("n",) or o in PAINT - {"sh"}:
            if pts:
                xs = [p_[0] for p_ in pts]; ys = [p_[1] for p_ in pts]; bb = (min(xs), min(ys), max(xs), max(ys))
                if o in PAINT and "clip" in st and o in ("f", "F", "f*"):
                    c_ = st["clip"]; ix = min(bb[2], c_[2]) - max(bb[0], c_[0]); iy = min(bb[3], c_[3]) - max(bb[1], c_[1])
                    if (ix < 0.3 and bb[2] - bb[0] > 10) or (iy < 0.3 and bb[3] - bb[1] > 10):
                        events.append(dict(kind="rest", path=path, stream=stream_obj, idx=i, op=o, st=dict(st), res=res, bb=bb))
                if pend_clip:
                    c_ = st.get("clip", (-1e9, -1e9, 1e9, 1e9))
                    st["clip"] = (max(c_[0], bb[0]), max(c_[1], bb[1]), min(c_[2], bb[2]), min(c_[3], bb[3]))
            pts = []; pend_clip = False
        if o == "q": stack.append((cur, dict(st)))
        elif o == "Q": cur, st = stack.pop() if stack else (cur, st)
        elif o == "cm": cur = Matrix(*[float(x) for x in operands]) @ cur
        elif o == "gs": st.update(ext_state(res, operands[0]))
        elif o == "Tr": st["Tr"] = int(operands[0])
        elif o == "Do":
            x = res.XObject[operands[0]]
            if x.Subtype == "/Form":
                m = Matrix(*[float(v) for v in x.get("/Matrix", [1, 0, 0, 1, 0, 0])]) @ cur
                walk(x, x.get("/Resources", res), m, path + [(stream_obj, i, str(operands[0]))], events, st)
            elif x.Subtype == "/Image":
                events.append(dict(kind="img", path=path, stream=stream_obj, idx=i, name=str(operands[0]), ctm=cur, st=dict(st), obj=x, res=res))
        elif o in PAINT or o in TEXT:
            if st.get("ca", 1) < 1 or st.get("CA", 1) < 1 or st.get("smask"):
                events.append(dict(kind="text" if o in TEXT else "paint", path=path, stream=stream_obj, idx=i, op=o, ctm=cur, st=dict(st), res=res))
    return events

def rect_of(ctm):
    pts = [ctm.transform(pikepdf.Matrix(1, 0, 0, 1, x, y)).e for x, y in ()]  # unbenutzt
    xs, ys = [], []
    for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)):
        xs.append(ctm.a * x + ctm.c * y + ctm.e); ys.append(ctm.b * x + ctm.d * y + ctm.f)
    return min(xs), min(ys), max(xs), max(ys)

def truncated_page_pdf(page_index, ev_path, stream, idx, media):
    """Einseitiges PDF: Seite bis einschließlich Operation idx in stream (alles danach entfällt), MediaBox = media."""
    one = Pdf.new()
    one.pages.append(pdf.pages[page_index])
    p1 = one.pages[0]
    # Kette der Streams im neuen Dokument auflösen
    chain = [p1.obj]; res = p1.obj.Resources
    for (s, i, name) in ev_path[1:] if False else []: pass
    levels = []   # (stream_in_one, cut_index)
    cur_stream, cur_res = p1.obj, p1.Resources
    full = ev_path + [(stream, idx, None)]
    for (s, i, name) in full:
        levels.append((cur_stream, i))
        if name is not None:
            x = cur_res.XObject[name]; cur_stream, cur_res = x, x.get("/Resources", cur_res)
    for s_obj, cut in levels:
        ops = pikepdf.parse_content_stream(s_obj)[:cut + 1]
        depth = 0; bt = False
        for _, op in ops:
            o = str(op)
            if o == "q": depth += 1
            elif o == "Q": depth = max(0, depth - 1)
            elif o == "BT": bt = True
            elif o == "ET": bt = False
        tail = ([([], Operator("ET"))] if bt else []) + [([], Operator("Q"))] * depth
        data = pikepdf.unparse_content_stream(ops + tail)
        if isinstance(s_obj, pikepdf.Stream): s_obj.write(data)
        else: s_obj.Contents = one.make_stream(data)
    for k in ("/TrimBox", "/BleedBox", "/CropBox", "/ArtBox"):
        if k in p1.obj: del p1.obj[k]
    p1.obj.MediaBox = Array([float(v) for v in media])
    f = TMP / f"cut_{page_index}_{idx}_{id(stream)}.pdf"; one.save(f)
    return f

def render_cmyk(pdf_path, wpx, hpx, w_pt, h_pt):
    rx, ry = wpx / w_pt * 72, hpx / h_pt * 72
    out = TMP / "r.tif"
    subprocess.run(["gs", "-q", "-dBATCH", "-dNOPAUSE", "-dSAFER", "-sDEVICE=tiff32nc", f"-r{rx:.6f}x{ry:.6f}",
                    "-dNOINTERPOLATE", "-dGraphicsAlphaBits=1", "-dTextAlphaBits=1", "-dOverrideICC",
                    f"-sDefaultCMYKProfile={ICC}", f"-sOutputICCProfile={ICC}", f"-sOutputFile={out}", str(pdf_path)], check=True)
    im = Image.open(out); im.load()
    if im.size != (wpx, hpx): im = im.crop((0, 0, wpx, hpx)) if im.width >= wpx and im.height >= hpx else im.resize((wpx, hpx), Image.NEAREST)
    return im

def flatten_image(page_index, ev, cut_ev):
    """Ersetzt das Bild aus ev durch die gerenderte, deckende Fassung seiner Fläche (Stand nach cut_ev)."""
    x = ev["obj"]; c = ev["ctm"]
    assert abs(c.b) < 1e-6 and abs(c.c) < 1e-6, "gedrehtes Bild"
    x0, y0, x1, y1 = rect_of(c)
    w, h = int(x.Width), int(x.Height)
    f = truncated_page_pdf(page_index, cut_ev["path"], cut_ev["stream"], cut_ev["idx"], [x0, y0, x1, y1])
    im = render_cmyk(f, w, h, x1 - x0, y1 - y0)
    if c.d < 0: im = im.transpose(Image.FLIP_TOP_BOTTOM)     # Bildzeile 0 liegt unten
    if c.a < 0: im = im.transpose(Image.FLIP_LEFT_RIGHT)
    new = pdf.make_stream(b"", Type=Name.XObject, Subtype=Name.Image)
    write_image(new, im, bool(x.get("/Foto")))
    nm = Name(f"/Xd{page_index}_{ev['idx']}")
    ev["res"].XObject[nm] = new
    return nm

stat = {"marker": 0, "fläche0": 0, "logo": 0, "schatten": 0}
for pi_, pg in enumerate(pdf.pages):
    evs = walk(pg.obj, pg.Resources, Matrix(), [], [], {})
    edits = {}   # id(stream) -> {idx: replacement ops list}
    streams = {}
    def edit(ev, repl):
        streams[id(ev["stream"])] = ev["stream"]; edits.setdefault(id(ev["stream"]), {})[ev["idx"]] = repl
    images = [e for e in evs if e["kind"] == "img"]
    for ev in [e for e in evs if e["kind"] == "rest"]:
        edit(ev, [([], Operator("n"))]); stat["restfläche"] = stat.get("restfläche", 0) + 1
    evs = [e for e in evs if e["kind"] != "rest"]
    images = [e for e in evs if e["kind"] == "img"]
    for k, ev in enumerate(evs):
        stt = ev["st"]; alpha0 = stt.get("ca", 1) == 0 and stt.get("CA", 1) == 0 or (ev["kind"] == "text" and stt.get("ca", 1) == 0 and stt.get("Tr", 0) == 0)
        if ev["kind"] == "img":
            if "/SMask" in ev["obj"] or stt.get("ca", 1) < 1 or stt.get("smask"):
                nm = flatten_image(pi_, ev, ev)
                edit(ev, [([nm], Operator("Do"))]); stat["logo"] += 1
        elif alpha0:
            if ev["kind"] == "text":
                edit(ev, [([3], Operator("Tr")), (None, None), ([stt.get("Tr", 0)], Operator("Tr"))]); stat["marker"] += 1
            else:
                edit(ev, [([], Operator("n"))]); stat["fläche0"] += 1
        else:
            # Mal-Operation unter Deckkraft/Maske → in das darunterliegende Foto einrechnen
            under = [im for im in images if evs.index(im) < k]
            assert under, f"S. {pi_+1}: transparente Operation ohne Bild darunter"
            ph = under[-1]
            nm = flatten_image(pi_, ph, ev)
            edit(ph, [([nm], Operator("Do"))]); edit(ev, [([], Operator("n"))]); stat["schatten"] += 1
    for sid, ch in edits.items():
        s = streams[sid]; ops = pikepdf.parse_content_stream(s); new = []
        for i, (operands, op) in enumerate(ops):
            if i in ch:
                for o2, op2 in ch[i]:
                    new.append((operands, op) if o2 is None else (o2, op2))
                if ch[i] and str(ch[i][0][1]) == "n" and str(op) in PAINT:
                    pass
            else: new.append((operands, op))
        data = pikepdf.unparse_content_stream(new)
        if isinstance(s, pikepdf.Stream): s.write(data)
        else: s.Contents = pdf.make_stream(data)
# Transparenz-Schalter global neutralisieren (alles Sichtbare ist verrechnet)
for o in pdf.objects:
    if isinstance(o, pikepdf.Dictionary):
        if o.get("/Type") == "/ExtGState" or "/ca" in o or "/CA" in o:
            for k in ("/ca", "/CA"):
                if k in o: o[k] = 1
            if "/SMask" in o: o.SMask = Name("/None")
            if "/BM" in o: o.BM = Name.Normal
    if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == "/Image":
        for k in ("/SMask", "/Foto"):
            if k in o: del o[k]
    if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == "/Form" and "/Group" in o: del o["/Group"]
pdf.remove_unreferenced_resources()
pdf.save(TMP / "flach.pdf")
log(f"3) Transparenz verrechnet: {stat}")

# ---------------------------------------------------------------- 4. PDF/X-3 mit Ghostscript
ps = (Path("/usr/share/ghostscript") / sorted(p.name for p in Path("/usr/share/ghostscript").iterdir() if p.name[0].isdigit())[-1] / "lib/PDFX_def.ps").read_text()
ps = ps.replace("/Title (Title)", "/Title (Die Schwarz Gruppe im Medienjahr 2026 - Druckfassung)")
ps = ps.replace("/ICCProfile (ISO Coated sb.icc) def", f"/ICCProfile ({ICC}) def")
ps = ps.replace("/OutputCondition (Commercial and specialty printing)", "/OutputCondition (ISO Coated v2 300% \\(ECI\\))")
ps = ps.replace("/Info (none)", "/Info (ISO Coated v2 300% \\(ECI\\), FOGRA39, TAC 300%)")
ps = ps.replace("/OutputConditionIdentifier (CGATS TR001)", "/OutputConditionIdentifier (FOGRA39)")
assert "FOGRA39" in ps and ICC in ps
pdfx = TMP / "PDFX_def_sb.ps"; pdfx.write_text(ps)
subprocess.run(["gs", "-q", "-dPDFX", "-dBATCH", "-dNOPAUSE", "-dNOSAFER", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.3",
    "-sColorConversionStrategy=CMYK", "-sProcessColorModel=DeviceCMYK", f"-sOutputICCProfile={ICC}", f"-sDefaultCMYKProfile={ICC}",
    "-dOverrideICC", "-dRenderIntent=1",
    "-dPassThroughJPEGImages=true", "-dAutoFilterColorImages=false", "-dColorImageFilter=/FlateEncode",
    "-dAutoFilterGrayImages=false", "-dGrayImageFilter=/FlateEncode",
    "-dDownsampleColorImages=false", "-dDownsampleGrayImages=false", "-dDownsampleMonoImages=false",
    "-dEmbedAllFonts=true", "-dSubsetFonts=true", "-dDetectDuplicateImages=true", "-dAutoRotatePages=/None", f"-sOutputFile={dst}",
    "-f", str(pdfx), str(TMP / "flach.pdf")], check=True)
log("4) PDF/X-3 →", dst)
