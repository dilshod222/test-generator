#!/bin/bash
# Kunlik zaxira: baza va fayllar, oxirgi 7 kun. O'zgarmagan fayllar joy egallamaydi (hard link).
set -euo pipefail
cd "$(dirname "$0")"
umask 077
day=$(date +%F); new="zaxira/$day"; last=$(ls -d zaxira/20*/ 2>/dev/null | grep -v "$day" | tail -1 || true)
mkdir -p "$new"
sqlite3 data/data/db.sqlite3 ".timeout 60000" ".backup '$new/db.sqlite3'"
[ "$(sqlite3 "$new/db.sqlite3" 'pragma quick_check')" = ok ] || { echo "$day BAZA NUSXASI BUZUQ"; rm -rf "$new"; exit 1; }
gzip -f "$new/db.sqlite3"
rsync -a --delete --exclude 'word_native/cache' ${last:+--link-dest="$PWD/${last}media"} data/media/ "$new/media/"
ls -d zaxira/20*/ | head -n -7 | xargs -r rm -rf
echo "$(date '+%F %T') tayyor: $(du -sh "$new" | cut -f1)"
