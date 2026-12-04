#!/usr/bin/env bash
# Baut die schlanke Online-Version (ohne PDFs) nach site/ – diese wird per GitHub Action auf den Server geladen.
set -e
cd "$(dirname "$0")"
[ -d node_modules/@fontsource/outfit ] || npm i --silent
python3 web.py site --no-pdf
printf 'User-agent: *\nDisallow: /\n' > site/robots.txt
echo "site/ fertig – committen und pushen, der Upload läuft automatisch."
