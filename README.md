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
