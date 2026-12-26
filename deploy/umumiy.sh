# kuzatuvchi.sh va yangilash.sh uchun umumiy: sozlamani o'qish va egasiga Telegramda yozish.
value() { sed -n "s/^$1=//p" .env | tail -1 | tr -d '\r'; }
state() { docker compose --profile bot ps -a --format '{{.State}}' "$1" 2>/dev/null | head -1; }
SAYT=$(value SAYT); TOKEN=$(value TELEGRAM_BOT_TOKEN)
telegram() { printf 'url = "https://api.telegram.org/bot%s/%s"\n' "$TOKEN" "$1" | curl -s -m 15 -K - "${@:2}"; }
tell() {
  echo "$(date '+%F %T') $1"
  [ -n "$TOKEN" ] || return 0
  sqlite3 -readonly data/data/db.sqlite3 "select a.user_id from telegram_app_alloweduser a join auth_user_groups ug on ug.user_id = a.account_id
    join auth_group g on g.id = ug.group_id where g.name = 'asosiy-hisob'" |
    while read -r chat; do telegram sendMessage --data-urlencode "chat_id=$chat" --data-urlencode "text=$1" >/dev/null; done
}
site_ok() { curl -sf -m 20 -o /dev/null --resolve "$SAYT:443:127.0.0.1" ${KUZATUV_CURL:-} "https://$SAYT/accounts/login/"; }
