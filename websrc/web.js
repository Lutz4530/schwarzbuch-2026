/* Schwarzbuch 2026 – Website: Akkordeon, Schnellnavigation, Karten-Slider, Reader, Lightbox */
(() => {
  const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const top = $(".top"), months = $$(".month"), navLinks = $$(".mnav a");
  const hh = () => top.offsetHeight;

  /* ---------- Akkordeon ---------- */
  // Zugeklappte Monate komplett ausblenden (.shut), damit Mobilgeräte die Kartenbilder erst beim Aufklappen laden
  function shut(m) { m.classList.remove("open"); $(".mh", m).setAttribute("aria-expanded", "false");
    clearTimeout(m._t); m._t = setTimeout(() => { if (!m.classList.contains("open")) m.classList.add("shut"); }, 650); }
  function unshut(m) { clearTimeout(m._t); if (m.classList.contains("shut")) { m.classList.remove("shut"); void m.offsetHeight; } }
  months.forEach(m => { if (!m.classList.contains("open")) m.classList.add("shut"); });
  function openMonth(sec, scroll = true) {
    const wasOpen = sec.classList.contains("open");
    // Höhe der oberhalb zuklappenden Monate abziehen, sonst landet der Scroll zu weit unten
    let shift = 0;
    months.forEach(m => { if (m !== sec && m.classList.contains("open") && m.compareDocumentPosition(sec) & 4) shift += $(".mp", m).offsetHeight; });
    months.forEach(m => { if (m !== sec && m.classList.contains("open")) shut(m); });
    unshut(sec); sec.classList.add("open"); $(".mh", sec).setAttribute("aria-expanded", "true");
    updateTrack($(".track", sec));
    if (scroll) window.scrollTo({ top: sec.getBoundingClientRect().top + scrollY - shift - hh() + 1, behavior: "smooth" });
  }
  months.forEach(sec => $(".mh", sec).addEventListener("click", () => {
    if (sec.classList.contains("open")) shut(sec);
    else openMonth(sec);
  }));
  navLinks.forEach(a => a.addEventListener("click", e => {
    e.preventDefault(); const sec = $(a.getAttribute("href"));
    if (sec) { openMonth(sec); history.replaceState(null, "", a.getAttribute("href")); }
  }));

  /* ---------- Scrollspy + Kopf hell/dunkel ---------- */
  const hero = $(".hero"), foot = $(".danke");
  let ticking = false;
  function spy() {
    ticking = false;
    const y = hh() + 40; let cur = null;
    months.forEach(m => { if (m.getBoundingClientRect().top <= y) cur = m; });
    const heroB = hero.getBoundingClientRect().bottom, footT = foot.getBoundingClientRect().top;
    if (footT <= y) cur = null;
    top.classList.toggle("dark", heroB > hh() || footT < hh());
    navLinks.forEach(a => {
      const on = cur && a.dataset.m === cur.dataset.m;
      if (on && !a.classList.contains("on")) a.scrollIntoView({ inline: "nearest", block: "nearest" });
      a.classList.toggle("on", !!on);
    });
  }
  addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(spy); } }, { passive: true });
  spy();

  /* ---------- Karten-Slider ---------- */
  function updateTrack(t) {
    const max = t.scrollWidth - t.clientWidth, sec = t.closest(".month");
    const bar = $(".prog i", sec), w = max > 0 ? t.clientWidth / t.scrollWidth : 1;
    bar.style.width = (w * 100) + "%";
    bar.style.transform = `translateX(${max > 0 ? (t.scrollLeft / max) * (1 / w - 1) * 100 : 0}%)`;
    $(".prev", sec).disabled = t.scrollLeft < 4;
    $(".next", sec).disabled = t.scrollLeft > max - 4;
    $(".tc", sec).style.visibility = max > 4 ? "visible" : "hidden";
  }
  $$(".track").forEach(t => {
    const sec = t.closest(".month"), step = () => Math.max(t.clientWidth * .8, 360);
    t.addEventListener("scroll", () => updateTrack(t), { passive: true });
    $(".prev", sec).addEventListener("click", () => t.scrollBy({ left: -step(), behavior: "smooth" }));
    $(".next", sec).addEventListener("click", () => t.scrollBy({ left: step(), behavior: "smooth" }));
    t.addEventListener("keydown", e => {
      if (e.key === "ArrowRight") { e.preventDefault(); t.scrollBy({ left: step(), behavior: "smooth" }); }
      if (e.key === "ArrowLeft") { e.preventDefault(); t.scrollBy({ left: -step(), behavior: "smooth" }); }
    });
    // Ziehen mit der Maus
    let down = false, sx = 0, sl = 0, moved = false;
    t.addEventListener("pointerdown", e => { if (e.pointerType !== "mouse" || e.button) return; down = true; moved = false; sx = e.clientX; sl = t.scrollLeft; });
    addEventListener("pointermove", e => {
      if (!down) return; const dx = e.clientX - sx;
      if (!moved && Math.abs(dx) > 6) { moved = true; t.classList.add("drag"); }
      if (moved) t.scrollLeft = sl - dx;
    });
    addEventListener("pointerup", () => {
      if (!down) return; down = false;
      if (moved) { t.classList.remove("drag"); const w = $(".card", t).offsetWidth + 24; t.scrollTo({ left: Math.round(t.scrollLeft / w) * w, behavior: "smooth" }); }
    });
    updateTrack(t);
  });
  addEventListener("resize", () => $$(".month.open .track").forEach(updateTrack));

  /* ---------- Reader ---------- */
  const R = $("#reader"), rs = $(".rscroll", R), loc = $(".rloc", R), order = SB.order, meta = SB.meta;
  let cur = -1;
  const pad2 = n => String(n).padStart(2, "0");
  function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
  const origBtns = id => {
    const m = meta[id] || {}; let h = "";
    if (m.pdf) h += `<button class="btn" data-pdf="${m.pdf}" data-url="${m.url || ""}" data-title="${esc(m.title)}">Original ansehen</button>`;
    if (m.url) h += `<a class="btn" href="${m.url}" target="_blank" rel="noopener">Online ↗</a>`;
    return h;
  };
  function section(id) {
    const m = meta[id], nx = order[order.indexOf(id) + 1], s = document.createElement("section");
    s.className = "rsec"; s.dataset.id = id;
    s.innerHTML = `<div class="rin">` +
      `<article class="rart"></article><div class="rend"><div class="box"><div><b>Originalartikel</b><span>${esc(m.title)}</span></div><div>${origBtns(id)}</div></div>` +
      (nx && meta[nx].m === m.m
        ? `<button class="nx" data-next="${nx}"><span class="nxa" aria-hidden="true">↓</span><span class="lbl">Nächster Artikel · ${meta[nx].mon}</span>` +
          `<strong>${esc(meta[nx].title)}</strong><span class="nxm">${esc(meta[nx].dm)}</span></button>`
        : nextMonth(m.m)) + `</div></div>`;
    $(".rart", s).append($("#t-" + id).content.cloneNode(true));
    return s;
  }
  // Am Monatsende: nächsten Monat anbieten
  function nextMonth(mm) {
    const sec = months.find(x => +x.dataset.m > mm); if (!sec) return "";
    const n = $$(".card", sec).length;
    const first = $(".card", sec)?.id;
    return `<button class="nm" data-next="${first}"><span><span class="lbl">Weiter mit</span><strong>${$(".nm", sec).textContent}</strong>` +
      `<small>${n} Artikel</small></span><span class="nma" aria-hidden="true">→</span></button>`;
  }
  function setLoc(id, anim) {
    cur = order.indexOf(id); const m = meta[id];
    const ch = $(".rmo", loc).textContent !== m.mon; $(".rmo", loc).textContent = m.mon; anim = anim && ch;
    if (anim) { loc.classList.remove("swap"); void loc.offsetWidth; loc.classList.add("swap"); }
    $(".rc", R).textContent = `${m.pos} / ${m.n}`;          // Position im Monat
    $(".rp", R).disabled = cur <= 0; $(".rn", R).disabled = cur >= order.length - 1;
    history.replaceState(null, "", "#" + id);
  }
  // Zurück-Taste/-Geste auf dem Handy schließt den Reader statt die Seite zu verlassen
  let pushed = false;
  function openReader(id, fromLoad) {
    if (!$("#t-" + id)) return;
    if (!R.classList.contains("on") && !fromLoad) { history.pushState({ reader: 1 }, "", "#" + id); pushed = true; }
    rs.replaceChildren(section(id)); rs.scrollTop = 0; setLoc(id, R.classList.contains("on"));
    R.classList.add("on"); R.setAttribute("aria-hidden", "false"); document.documentElement.classList.add("lock");
    $(".rx", R).focus({ preventScroll: true });
  }
  // „Nächster Artikel“: klappt unterhalb auf, dann weich nach oben scrollen
  function appendNext(btn) {
    const id = btn.dataset.next, s = section(id);
    btn.remove(); $$(".nm", rs).forEach(x => x.remove());
    // Vorherige (gebaute) Artikel des Startmonats oberhalb einfügen – außerhalb des Viewports, Position bleibt stehen
    const first = $(".rsec", rs), fm = meta[first.dataset.id].m, before = [];
    for (let k = order.indexOf(first.dataset.id) - 1; k >= 0 && meta[order[k]].m === fm; k--) before.unshift(order[k]);
    if (before.length) {
      const h0 = rs.scrollHeight, frag = document.createDocumentFragment();
      before.forEach(b => { const p = section(b); $(".nx", p)?.remove(); frag.append(p); });
      rs.prepend(frag);
      rs.scrollTop += rs.scrollHeight - h0;
    }
    s.classList.add("grow"); rs.append(s); void s.offsetHeight; s.classList.add("in");
    setTimeout(() => rs.scrollTo({ top: s.offsetTop - parseFloat(getComputedStyle(rs).paddingTop), behavior: "smooth" }), 120);
    setTimeout(() => { s.classList.remove("grow", "in"); }, 1000);
  }
  // Pfeil nach oben, sobald gescrollt
  const rtop = $(".rtop", R);
  rtop.addEventListener("click", () => rs.scrollTo({ top: 0, behavior: "smooth" }));
  // Ortsangabe folgt dem Artikel, der gerade oben im Reader steht
  rs.addEventListener("scroll", () => {
    rtop.classList.toggle("on", rs.scrollTop > innerHeight * .8);
    const y = rs.getBoundingClientRect().top + hh() + 80; let vis = null;
    $$(".rsec", rs).forEach(s => { if (s.getBoundingClientRect().top <= y) vis = s; });
    if (vis && vis.dataset.id !== order[cur]) setLoc(vis.dataset.id, true);
  }, { passive: true });
  function closeReader() {
    if (!R.classList.contains("on")) return;
    if (pushed) { pushed = false; history.back(); return; }   // popstate schließt
    doClose();
  }
  addEventListener("popstate", () => { if (R.classList.contains("on")) { pushed = false; if (L.classList.contains("on")) closeLB(); doClose(); } });
  function doClose() {
    R.classList.remove("on"); R.setAttribute("aria-hidden", "true"); document.documentElement.classList.remove("lock");
    const id = order[cur], card = id && $("#" + id);
    if (card) { const sec = card.closest(".month"); history.replaceState(null, "", "#" + sec.id);
      if (!sec.classList.contains("open")) openMonth(sec);
      else window.scrollTo({ top: sec.getBoundingClientRect().top + scrollY - hh() + 1 });
      const t = card.parentElement; t.scrollTo({ left: card.offsetLeft - parseFloat(getComputedStyle(t).scrollPaddingLeft || 0), behavior: "smooth" }); }
  }
  $(".rx", R).addEventListener("click", closeReader);
  loc.addEventListener("click", closeReader);
  $(".rp", R).addEventListener("click", () => cur > 0 && openReader(order[cur - 1]));
  $(".rn", R).addEventListener("click", () => cur < order.length - 1 && openReader(order[cur + 1]));

  /* ---------- Lightbox ---------- */
  const L = $("#lb"), fr = $("iframe", L);
  function openLB(pdf, url, title) {
    fr.src = pdf + "#view=FitH";
    $(".lbt", L).textContent = title || "Originalartikel";
    $(".lbd", L).href = pdf;
    const u = $(".lbu", L); u.hidden = !url; if (url) u.href = url;
    L.classList.add("on"); L.setAttribute("aria-hidden", "false"); document.documentElement.classList.add("lock");
    $(".lbx", L).focus({ preventScroll: true });
  }
  function closeLB() {
    L.classList.remove("on"); L.setAttribute("aria-hidden", "true");
    if (!R.classList.contains("on")) document.documentElement.classList.remove("lock");
    setTimeout(() => { if (!L.classList.contains("on")) fr.src = "about:blank"; }, 400);
  }
  $(".lbx", L).addEventListener("click", closeLB);
  L.addEventListener("click", e => { if (e.target === L || e.target.classList.contains("lbf")) closeLB(); });

  /* ---------- Delegation ---------- */
  document.addEventListener("click", e => {
    const n = e.target.closest("[data-next]"); if (n) { e.preventDefault(); appendNext(n); return; }
    const r = e.target.closest("[data-read]"); if (r) { e.preventDefault(); openReader(r.dataset.read); return; }
    const p = e.target.closest("[data-pdf]"); if (p) { e.preventDefault(); openLB(p.dataset.pdf, p.dataset.url, p.dataset.title); }
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") { if (L.classList.contains("on")) closeLB(); else closeReader(); }
    if (R.classList.contains("on") && !L.classList.contains("on")) {
      if (e.key === "ArrowRight" && cur < order.length - 1) openReader(order[cur + 1]);
      if (e.key === "ArrowLeft" && cur > 0) openReader(order[cur - 1]);
    }
  });

  /* ---------- Vorwort ---------- */
  const vw = $(".vw"), more = $(".more", vw);
  more.addEventListener("click", () => { vw.classList.toggle("open"); more.textContent = vw.classList.contains("open") ? "Weniger" : "Weiterlesen"; });

  addEventListener("hashchange", () => { const h = location.hash.slice(1); if (order.includes(h) && order[cur] !== h && !R.classList.contains("on")) openReader(h, true); });

  /* ---------- Start: Deeplink oder Januar offen ---------- */
  const h = location.hash.slice(1);
  if (h.startsWith("a-") && $("#" + h)) { openMonth($("#" + h).closest(".month"), false); if (order.includes(h)) openReader(h, true); }
  else if (h.startsWith("m") && $("#" + h)) openMonth($("#" + h));


  /* ---------- Zähler „Das Jahr in 104 Artikeln“ ---------- */
  $$(".cnt").forEach(el => {
    const to = +el.dataset.to; el.textContent = "0";
    new IntersectionObserver((es, ob) => es.forEach(e => {
      if (!e.isIntersecting) return; ob.disconnect();
      const t0 = performance.now(), d = 1800;
      const step = t => { const p = Math.min(1, (t - t0) / d); el.textContent = Math.round(to * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    }), { threshold: .6 }).observe(el);
  });
})();
