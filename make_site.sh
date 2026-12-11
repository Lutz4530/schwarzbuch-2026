#!/usr/bin/env bash
# Baut die schlanke Online-Version (ohne Original-PDFs) nach site/ – diese wird per GitHub Action auf den Server geladen.
# Buch-Download: buch/Schwarzbuch_2026_Webversion.pdf (Bildschirm-PDF, mit _werkzeuge/webpdf.py erzeugt) → site/Schwarzbuch_2026.pdf
set -e
cd "$(dirname "$0")"
[ -d node_modules/@fontsource/outfit ] || npm i --silent
BOOK=buch/Schwarzbuch_2026_Webversion.pdf
INFO=$(python3 -c "
import os; from pypdf import PdfReader
p='$BOOK'; print(f'PDF · {len(PdfReader(p).pages)} Seiten · {os.path.getsize(p)/1e6:.1f} MB'.replace('.', ','))")
SITE_DATE="$(TZ=Europe/Berlin date "+%d.%m.%Y, %H:%M Uhr")" python3 web.py site --no-pdf --book-pdf=Schwarzbuch_2026.pdf "--book-info=$INFO"
cp "$BOOK" site/Schwarzbuch_2026.pdf
printf 'User-agent: *\nDisallow: /\n' > site/robots.txt
echo "site/ fertig ($INFO) – committen und pushen, der Upload läuft automatisch."
