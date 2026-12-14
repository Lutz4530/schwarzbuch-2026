"""Druckfassung ohne Transparenz (für PDF/X-3): ersetzt im gerenderten HTML jede halbtransparente Farbe
durch eine deckende Mischfarbe, die in CMYK exakt aus Vorder- und tatsächlichem Hintergrund berechnet ist.

- Hintergrund: nächster Vorfahr mit deckender Hintergrundfarbe, sonst der Seitenverlauf (g-dark / g-light) an der
  Stelle des Elements, sonst der Seitenton Hell.
- Große Flächen auf einem Verlauf (Cover-„C“) bekommen statt einer Volltonfarbe einen eigenen, vorgemischten
  Verlauf in Seitenkoordinaten – so bleibt das Ergebnis exakt und vektoriell.
- Bilder mit Deckkraft < 1 und Schatten (text-shadow) bleiben hier stehen; die verrechnet x3.py im PDF.
- Unsichtbare Marker (.mk, Deckkraft 0) bleiben fürs Seitenzählen; x3.py entfernt sie.
Aufruf in build.py: deckend.anwenden(page) direkt vor page.pdf(); danach druckfarben.save(...).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import druckfarben as DF

COLLECT_JS = r"""() => {
  const rgba = s => { const m = s && s.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const effOp = el => { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; };
  const backdrop = el => {
    for (let e = el.parentElement; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage.includes('radial-gradient')) {
        const kind = e.classList.contains('g-dark') ? 'g-dark' : e.classList.contains('g-light') ? 'g-light' : null;
        if (kind) { const r = e.getBoundingClientRect(); return {grad: kind, L: r.left, T: r.top, W: r.width, H: r.height}; }
      }
      const c = rgba(cs.backgroundColor); if (c && c[3] >= 0.999) return {rgb: c.slice(0, 3)};
    }
    return {rgb: [237, 247, 255]};
  };
  const out = []; let id = 0;
  const hasText = el => [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('.mk')) continue;
    const isSvgShape = el instanceof SVGGeometryElement || el.tagName === 'text';
    const op = effOp(el);
    const props = [];
    const push = (pseudo, prop, val, width) => {
      const c = rgba(val); if (!c || c[3] === 0) return;
      const a = c[3] * (pseudo ? op : op);
      if (a < 0.999 && (width === undefined || width > 0)) props.push({pseudo, prop, c: c.slice(0, 3), a});
    };
    for (const pseudo of [null, '::before', '::after']) {
      const cs = getComputedStyle(el, pseudo);
      if (pseudo && (cs.content === 'none' || cs.content === 'normal')) continue;
      if (el.tagName === 'IMG') break;
      if (!pseudo && hasText(el)) push(null, 'color', cs.color);
      for (const side of ['Top', 'Right', 'Bottom', 'Left'])
        if (cs['border' + side + 'Style'] !== 'none') push(pseudo, 'border-' + side.toLowerCase() + '-color', cs['border' + side + 'Color'], parseFloat(cs['border' + side + 'Width']));
      if (parseFloat(cs.webkitTextStrokeWidth) > 0) push(pseudo, '-webkit-text-stroke-color', cs.webkitTextStrokeColor);
      push(pseudo, 'background-color', cs.backgroundColor);
      if (!pseudo && isSvgShape) { if (cs.fill !== 'none') push(null, 'fill', cs.fill); if (cs.stroke !== 'none') push(null, 'stroke', cs.stroke, parseFloat(cs.strokeWidth)); }
      if (pseudo) continue;
    }
    if (!props.length) continue;
    el.dataset.tp = ++id;
    const r = el.getBoundingClientRect();
    out.push({id, tag: el.tagName, cls: String(el.className.baseVal ?? el.className), props, bd: backdrop(el),
              rect: [r.left, r.top, r.width, r.height]});
  }
  return out;
}"""

APPLY_JS = r"""([css, grads]) => {
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  // Deckkraft auf 1 (Bilder behalten ihre wirksame Deckkraft – die verrechnet x3.py)
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('.mk')) continue;
    const cs = getComputedStyle(el);
    if (parseFloat(cs.opacity) < 1 && el.tagName !== 'IMG') {
      for (const img of el.querySelectorAll('img')) {
        let o = 1; for (let e = img; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity);
        img.dataset.op = o;
      }
      el.style.setProperty('opacity', '1', 'important');
    }
  }
  for (const img of document.querySelectorAll('img[data-op]')) img.style.setProperty('opacity', img.dataset.op, 'important');
  // Vorgemischte Verläufe für große Flächen auf Verlaufsseiten
  for (const g of grads) {
    const el = document.querySelector(`[data-tp="${g.id}"]`); const svg = el.ownerSVGElement;
    let defs = svg.querySelector('defs'); if (!defs) { defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs'); svg.prepend(defs); }
    const rg = document.createElementNS('http://www.w3.org/2000/svg', 'radialGradient');
    rg.id = 'tpg' + g.id; rg.setAttribute('gradientUnits', 'userSpaceOnUse');
    rg.setAttribute('cx', g.W); rg.setAttribute('cy', g.H); rg.setAttribute('r', 1.3 * g.W); rg.setAttribute('fx', g.W); rg.setAttribute('fy', g.H);
    const P = DOMMatrix.fromMatrix(el.getScreenCTM());
    const E = new DOMMatrix().translate(g.W, g.H).scale(1, (1.1 * g.H) / (1.3 * g.W)).translate(-g.W, -g.H);
    const M = P.inverse().multiply(new DOMMatrix().translate(g.L, g.T)).multiply(E);
    rg.setAttribute('gradientTransform', `matrix(${M.a} ${M.b} ${M.c} ${M.d} ${M.e} ${M.f})`);
    for (const [o, c] of g.stops) { const s = document.createElementNS('http://www.w3.org/2000/svg', 'stop'); s.setAttribute('offset', o); s.setAttribute('stop-color', `rgb(${c.join(',')})`); rg.appendChild(s); }
    defs.appendChild(rg);
    el.style.setProperty('fill', `url(#tpg${g.id})`, 'important');
  }
  return [css.length, grads.length];
}"""

GRAD_TOL = 1.0   # max. Abweichung (CMYK-%) einer Volltonfarbe vom exakten Ergebnis, sonst Misch-Verlauf

def _bg(bd, x, y):
    if "grad" in bd: return DF.grad_cmyk(bd["grad"], x - bd["L"], y - bd["T"], bd["W"], bd["H"])
    return DF.cmyk_of(bd["rgb"])

def _hint(bd, x, y):
    c = _bg(bd, x, y); return tuple(255 * (1 - c[i] / 100) * (1 - c[3] / 100) for i in range(3))

def anwenden(pg, log=print):
    items = pg.evaluate(COLLECT_JS)
    rules, grads, stat = [], [], {}
    for it in items:
        x, y, w, h = it["rect"]; cx, cy = x + w / 2, y + h / 2; bd = it["bd"]
        for p in it["props"]:
            fg, a = p["c"], p["a"]
            if "grad" in bd and p["prop"] in ("fill",):
                # Abweichung einer Volltonfarbe über die Fläche prüfen
                pts = [(x, y), (x + w, y), (x, y + h), (x + w, y + h), (cx, cy)]
                bgs = [_bg(bd, px, py) for px, py in pts]
                dev = max(abs(b[i] - bgs[-1][i]) * (1 - a) for b in bgs for i in range(4))
                if dev > GRAD_TOL:
                    stops = [(o, list(DF.mix(fg, a, DF.cmyk_of(c), c))) for o, c in DF.GRAD[bd["grad"]]]
                    grads.append({"id": it["id"], "stops": stops, **{k: bd[k] for k in ("L", "T", "W", "H")}})
                    stat["Misch-Verlauf " + it["cls"][:20]] = stat.get("Misch-Verlauf " + it["cls"][:20], 0) + 1
                    continue
            key = DF.mix(fg, a, _bg(bd, cx, cy), _hint(bd, cx, cy))
            sel = f'[data-tp="{it["id"]}"]' + (p["pseudo"] or "")
            rules.append(f'{sel}{{{p["prop"]}:rgb({key[0]},{key[1]},{key[2]})!important}}')
            k = f'{p["prop"]} a={a:.2f} {"Verlauf" if "grad" in bd else "Fläche"}'
            stat[k] = stat.get(k, 0) + 1
    res = pg.evaluate(APPLY_JS, ["\n".join(rules), grads])
    log("Deckend (Druck): " + ", ".join(f"{k}: {v}" for k, v in sorted(stat.items())) + f" · {len(DF.REG)} Mischfarben")
    return res
