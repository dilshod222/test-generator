#!/bin/bash
# GitHub'ga yuklangan yangi kodni o'zi o'rnatadi (cron, har 2 daqiqada). Avval alohida nusxada tekshiradi:
# yig'iladi, testlar o'tadi, bazaning nusxasi bilan ochiladi. Xato bo'lsa sayt eski versiyada qolaveradi.
# Bitta kod ikki marta sinalmaydi: tuzatib, yana yuklash kerak. O'chirish: rm /etc/cron.d/test-generator-yangilash
set -uo pipefail

main() {
  cd "$(dirname "$(readlink -f "$0")")" || exit 1
  exec 8>data/yangilash.lock; flock -n 8 || exit 0
  . ./umumiy.sh
  TARMOQ=$(value TARMOQ); TARMOQ=${TARMOQ:-desktop-offline-test}
  KOD=$(cd .. && pwd); ESKI=$(git -C "$KOD" rev-parse HEAD) || exit 1
  export GIT_TERMINAL_PROMPT=0
  timeout 60 git -C "$KOD" fetch -q origin "$TARMOQ" 2>/dev/null || exit 0  # internet yoki GitHub vaqtincha yo'q
  YANGI=$(git -C "$KOD" rev-parse FETCH_HEAD)
  [ "$YANGI" != "$ESKI" ] || exit 0
  read -r rad urinish 2>/dev/null < data/yangilash.txt || { rad=""; urinish=0; }
  [ "$rad" = "$YANGI" ] || urinish=0
  [ "$urinish" -lt 3 ] || exit 0
  NOMI=$(git -C "$KOD" log -1 --format=%s "$YANGI" | cut -c1-120)
  echo "$(date '+%F %T') yangi kod: ${YANGI:0:7} $NOMI"
  ISH=$(mktemp -d /var/tmp/yangilash.XXXXXX); chmod 700 "$ISH"; trap 'rm -rf "$ISH"' EXIT
  JURNAL=zaxira/yangilash_xato.txt

  mkdir "$ISH/kod" "$ISH/baza" "$ISH/baza/data"
  git -C "$KOD" archive "$YANGI" | tar -x -C "$ISH/kod" || exit 1
  if ! timeout 1500 docker build -q -f "$ISH/kod/deploy/Dockerfile" -t test-generator:yangi "$ISH/kod" > "$JURNAL" 2>&1; then
    # Yig'ish internet uzilgani uchun ham to'xtashi mumkin, shuning uchun 3 marta uriniladi
    echo "$YANGI $((urinish + 1))" > data/yangilash.txt
    [ "$urinish" -lt 2 ] || refuse "dastur yig'ilmadi"
    exit 1
  fi

  sqlite3 data/data/db.sqlite3 ".timeout 60000" ".backup '$ISH/baza/data/db.sqlite3'" || exit 1
  sinov() { docker run --rm --network none --cpus 1 --memory 4g -e SECRET_KEY="$(openssl rand -hex 30)" -e DEBUG=False "$@" >> "$JURNAL" 2>&1; }
  sinov -e TEST_GENERATOR_RUNTIME_DIR=/tmp test-generator:yangi python manage.py makemigrations --check --dry-run || refuse "baza o'zgarishi uchun migratsiya fayli yo'q"
  sinov -e TEST_GENERATOR_RUNTIME_DIR=/tmp -e DEBUG=True test-generator:yangi timeout 1200 python manage.py test accounts exams.tests telegram_app ||
    refuse "avtomatik testlar o'tmadi"
  sinov -v "$ISH/baza:/data" -e SITE_USERNAME="$(value SITE_USERNAME)" -e REQUIRE_ACCOUNTS=1 -e ALLOWED_HOSTS=localhost test-generator:yangi sh -c 'python manage.py migrate --noinput &&
    python manage.py ensure_owner && python manage.py shell -c "
from django.test import Client
r = Client(HTTP_HOST=\"localhost\", HTTP_X_FORWARDED_PROTO=\"https\").get(\"/accounts/login/\")
raise SystemExit(0 if r.status_code == 200 else str(r.status_code))"' || refuse "sayt hozirgi baza nusxasi bilan ochilmadi"

  switch
}

refuse() {
  echo "$YANGI 3" > data/yangilash.txt
  tell "Yangi kod saytga o'rnatilmadi: $1. ${2:-Sayt va bot eski versiyada ishlayapti.} O'zgarish: \"$NOMI\". Tuzatish uchun Claude'ga yozing."
  tail -25 "$JURNAL"
  docker image rm test-generator:yangi >/dev/null 2>&1
  exit 1
}

migrations() { sqlite3 -readonly data/data/db.sqlite3 "select count(*) from django_migrations"; }

start_all() {
  timeout 300 docker compose up -d --wait || return 1
  [ -z "$bot" ] || docker compose --profile bot up -d bot || return 1
  for _ in 1 2 3 4 5 6; do site_ok && return 0; sleep 5; done
  return 1
}

switch() {
  exec 9>data/kuzatuvchi.lock; flock -w 120 9 || exit 1  # kuzatuvchi almashtirish paytida aralashmasin
  bot=$([ "$(state bot)" = running ] && echo ha)
  [ "$(state sayt)" = running ] || { echo "sayt ataylab to'xtatilgan, yangilanmaydi"; exit 0; }
  local oldin; oldin=$(migrations)
  sqlite3 data/data/db.sqlite3 ".timeout 60000" ".backup '$PWD/data/data/yangilashdan_oldin.sqlite3'" || exit 1
  chmod 600 data/data/yangilashdan_oldin.sqlite3
  docker tag test-generator:latest test-generator:oldingi && docker tag test-generator:yangi test-generator:latest &&
    git -C "$KOD" reset -q --hard "$YANGI" || exit 1
  if start_all >> "$JURNAL" 2>&1; then
    echo "$YANGI 0" > data/yangilash.txt
    tell "Sayt yangilandi: \"$NOMI\"."
    docker image rm test-generator:yangi >/dev/null 2>&1
    docker image prune -f >/dev/null; docker builder prune -f --keep-storage 6GB >/dev/null 2>&1
    exit 0
  fi
  docker compose --profile bot stop bot sayt >> "$JURNAL" 2>&1
  docker tag test-generator:oldingi test-generator:latest; git -C "$KOD" reset -q --hard "$ESKI"
  if [ "$(migrations)" != "$oldin" ]; then  # eski kod yangi bazani tushunmasligi mumkin
    mv data/data/db.sqlite3 data/data/yangilash_xato.sqlite3; rm -f data/data/db.sqlite3-wal data/data/db.sqlite3-shm
    cp -p data/data/yangilashdan_oldin.sqlite3 data/data/db.sqlite3
  fi
  if start_all >> "$JURNAL" 2>&1; then refuse "yangi versiya ishga tushmadi, eskisi qaytarildi"; fi
  refuse "yangi versiya ishga tushmadi" "DIQQAT: eskisini qaytarishda ham xato bo'ldi, sayt ishlamayotgan bo'lishi mumkin."
}

main "$@"; exit
