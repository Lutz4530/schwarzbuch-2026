# Schwarzbuch 2026 – Pressechronik Schwarz Gruppe (Christ & Company)

Buch (A4-PDF) und Website aus denselben Inhalten.

## Struktur
- `content/2026-MM/*.md` – ein Artikel pro Datei (Frontmatter siehe Projektnotizen)
- `artikelliste.json` – alle 104 Artikel aus der Excel-Artikelsammlung
- `build.py` – Buch (A4-PDF), `praesentation.py` – Kurzauszug
- `_werkzeuge/` – Artikel-Extraktion und -Aufbereitung (extract2.sh, prep.py, asm.py, fit.py …)
- `web.py` + `websrc/` – Website-Generator
- `site/` – **gebaute Online-Version** (schlank, ohne PDFs) → wird automatisch deployt
- `.github/workflows/deploy.yml` – FTP-Upload von `site/` bei jedem Push auf `main`

## Website ändern
```
./make_site.sh      # baut site/ neu
git add -A && git commit -m "…" && git push
```
Der Upload läuft danach automatisch (Actions-Tab). Nur geänderte Dateien werden übertragen.
`.htaccess`/`.htpasswd` auf dem Server werden nie überschrieben (Passwortschutz bleibt).

## Lokal einrichten
```
npm i
pip install pillow qrcode pypdf playwright fonttools skia-pathops
```

## Finale Dateien (seit 11.12.)
```
python3 build.py schwarz                                   # Bildschirmfassung (Anrede gesetzt)
python3 build.py <schwarz|chrzanowski|vorstand> --druck --out=druck_a4_<v>.pdf   # Druckfassung, Anrede/Unterschrift frei für Handschrift
python3 _werkzeuge/beschnitt.py druck_a4_<v>.pdf Schwarzbuch_2026_Druck_3mm_<v>.pdf   # 216 × 303 mm, TrimBox A4
python3 _werkzeuge/x3.py Schwarzbuch_2026_Druck_3mm_<v>.pdf Schwarzbuch_2026_Druck_PDFX3_<v>.pdf --farben=druck_a4_<v>.pdf.farben.json   # PDF/X-3, ISO Coated v2 300 % (Sprintout)
python3 _werkzeuge/druckcheck.py Schwarzbuch_2026_Druck_PDFX3_<v>.pdf      # X-3-Regeln, Transparenz, Boxen, Schriften, TAC, 5 mm
python3 _werkzeuge/webpdf.py Schwarzbuch_2026.pdf buch/Schwarzbuch_2026_Webversion.pdf  # ~5 MB, Links bleiben
./make_site.sh                                              # Website inkl. Buch-Download
```
