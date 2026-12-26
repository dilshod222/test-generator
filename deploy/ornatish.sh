#!/bin/bash
# Yangi Ubuntu serverni tayyorlaydi (bir marta, sudo bilan): Docker, portlar, kunlik zaxira.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || { echo "Avval deploy/.env faylini to'ldiring (namuna: env.namuna)"; exit 1; }
chmod 600 .env
apt-get update -q
apt-get install -yq rsync sqlite3 unattended-upgrades
docker compose version >/dev/null 2>&1 || apt-get install -yq docker.io docker-compose-v2 docker-buildx
systemctl enable --now docker
# Oracle Ubuntu'sida 22-portdan boshqasi server ichida ham yopiq turadi.
for port in 80 443; do
  iptables -C INPUT -p tcp --dport $port -j ACCEPT 2>/dev/null || iptables -I INPUT -p tcp --dport $port -j ACCEPT
done
iptables -C INPUT -p udp --dport 443 -j ACCEPT 2>/dev/null || iptables -I INPUT -p udp --dport 443 -j ACCEPT
command -v netfilter-persistent >/dev/null && netfilter-persistent save
mkdir -p data/data data/media zaxira caddy
chmod 700 data zaxira; chmod +x zaxira.sh kuzatuvchi.sh yangilash.sh
echo "30 22 * * * root $PWD/zaxira.sh >> $PWD/zaxira/jurnal.txt 2>&1" > /etc/cron.d/test-generator-zaxira  # 03:30 Toshkent
echo "* * * * * root $PWD/kuzatuvchi.sh >> $PWD/zaxira/kuzatuvchi.txt 2>&1" > /etc/cron.d/test-generator-kuzatuvchi
echo "*/2 * * * * root $PWD/yangilash.sh >> $PWD/zaxira/yangilash.txt 2>&1" > /etc/cron.d/test-generator-yangilash
docker compose up -d --build --wait || { ss -lntup | grep -E ":(80|443) "; exit 1; }
docker compose ps
