#!/bin/bash
# Har daqiqada (cron) sayt va botni tekshiradi. Javob bermasa qayta ishga tushiradi, tuzalmasa egasiga Telegramda yozadi.
# Ataylab to'xtatilgan (exited) xizmatga tegmaydi: ko'chirish paytida ikki bot birga yonib qolmasin.
set -uo pipefail
cd "$(dirname "$0")"
exec 9>data/kuzatuvchi.lock; flock -n 9 || exit 0
value() { sed -n "s/^$1=//p" .env | tail -1 | tr -d '\r'; }
state() { docker compose --profile bot ps -a --format '{{.State}}' "$1" 2>/dev/null | head -1; }
SAYT=$(value SAYT); TOKEN=$(value TELEGRAM_BOT_TOKEN); HOLAT=data/kuzatuvchi.txt
[[ "$(state sayt)" =~ ^(|exited|created)$ ]] && exit 0

telegram() { printf 'url = "https://api.telegram.org/bot%s/%s"\n' "$TOKEN" "$1" | curl -s -m 15 -K - "${@:2}"; }
tell() {
  echo "$(date '+%F %T') $1"
  [ -n "$TOKEN" ] || return 0
  sqlite3 -readonly data/data/db.sqlite3 "select a.user_id from telegram_app_alloweduser a join auth_user_groups ug on ug.user_id = a.account_id
    join auth_group g on g.id = ug.group_id where g.name = 'asosiy-hisob'" |
    while read -r chat; do telegram sendMessage --data-urlencode "chat_id=$chat" --data-urlencode "text=$1" >/dev/null; done
}

muammo=""
curl -sf -m 20 -o /dev/null --resolve "$SAYT:443:127.0.0.1" ${KUZATUV_CURL:-} "https://$SAYT/accounts/login/" || muammo="sayt"
bot=$(state bot)
if [ -z "$muammo" ] && [[ ! "$bot" =~ ^(|exited|created)$ ]]; then
  if [ "$bot" != running ]; then muammo="bot"
  else telegram getWebhookInfo | python3 -c '
import json, sys, time
try: info = json.load(sys.stdin)["result"]
except Exception: sys.exit(0)  # Telegramning ozi javob bermadi, bu bizning xato emas
bad = info.get("pending_update_count", 0) and time.time() - info.get("last_error_date", 0) < 180
sys.exit(1 if bad or "//" + sys.argv[1] + "/" not in info.get("url", "") else 0)' "$SAYT" || muammo="bot"
  fi
fi

read -r soni xabar 2>/dev/null < "$HOLAT" || { soni=0; xabar=0; }
if [ -z "$muammo" ]; then
  [ "$xabar" = 1 ] && tell "Test Generator yana ishlayapti."
  echo "0 0" > "$HOLAT"; exit 0
fi
soni=$((soni + 1))
echo "$(date '+%F %T') $muammo javob bermadi ($soni)"
# 2-daqiqada va keyin har 10 daqiqada qayta ishga tushiriladi.
if [ $((soni % 10)) = 2 ]; then docker compose --profile bot restart -t 10 $([ "$muammo" = bot ] && echo bot || echo sayt https); fi
if [ "$soni" -ge 4 ] && [ "$xabar" = 0 ]; then
  tell "Test Generator ($muammo) bir necha daqiqadan beri ishlamayapti. O'zi qayta ishga tushirib ko'rdi, yordam bermadi. Claude'ga yozing."
  xabar=1
fi
echo "$soni $xabar" > "$HOLAT"
