"""Serverni boshlash va bir serverdan boshqasiga ko'chirish. Kompyuterdagi hech narsa o'chirilmaydi.

Kompyuterdan faqat hisoblar va bitta monitoring o'tadi (egasining qarori, 26.12.2026):

    python manage.py start_data export tools/start.zip --monitoring RAQAM
    python deploy/kochirish.py boshlash ubuntu@SERVER tools/start.zip   # bo'sh serverga yuklaydi, bot tegilmaydi
    python deploy/kochirish.py bot      ubuntu@SERVER                   # botni serverga o'tkazadi
    python deploy/kochirish.py qaytish  ubuntu@SERVER                   # botni kompyuterga qaytaradi

Bir serverdan boshqasiga (masalan, vaqtinchalik serverdan doimiysiga) hammasi o'tadi, eskisida ham saqlanadi:

    python deploy/kochirish.py nusxa   ubuntu@ESKI ubuntu@YANGI
    python deploy/kochirish.py yakun   ubuntu@ESKI ubuntu@YANGI
    python deploy/kochirish.py qaytish ubuntu@ESKI ubuntu@YANGI   # yangisini to'xtatib, eskisini yoqadi

Papka boshqacha bo'lsa: ubuntu@SERVER:/yo'l/deploy
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "tools" / "bot_serverda.txt"
KEY = Path(os.getenv("SSH_KEY", Path.home() / ".ssh" / "test_generator"))
REMOTE = "/opt/test-generator/deploy"
PORT = 8766


def ssh_command(server, command):
    return ["ssh", "-i", str(KEY), "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=15",
            server.split(":")[0], command]


def ssh(server, command, **kwargs):
    return subprocess.run(ssh_command(server, command), check=True, **kwargs)


def folder_of(server):
    return server.split(":", 1)[1] if ":" in server else REMOTE


def compose(server, command):
    ssh(server, f"cd {folder_of(server)} && sudo docker compose {command}")


def remote_files(server):
    out = ssh(server, f"sudo find {folder_of(server)}/data/media -type f -printf '%s %P\\n'", capture_output=True).stdout
    return {name: int(size) for size, name in (line.split(" ", 1) for line in out.decode().splitlines())}


def remote_counts(server, name):
    """Serverdagi baza butunligini tekshirib, har bir jadvaldagi qatorlar sonini qaytaradi."""
    check = (f"import sqlite3; c = sqlite3.connect('/data/data/{name}'); "
             "assert c.execute('pragma quick_check').fetchone()[0] == 'ok'; "
             "print('\\n'.join(t + ' ' + str(c.execute('select count(*) from ' + t).fetchone()[0]) for (t,) in "
             "c.execute(\\\"select name from sqlite_master where type='table' order by name\\\").fetchall()))")
    command = f'cd {folder_of(server)} && sudo docker compose run --rm -T --no-deps sayt python -c "{check}"'
    return ssh(server, command, capture_output=True).stdout.decode().replace("\r", "").strip()


def start(server):
    compose(server, "up -d --wait")
    compose(server, "--profile bot up -d bot")


def stop(server, must=True):
    """must=False: xatodan keyin tozalash, server javob bermasa ham davom etiladi."""
    try:
        compose(server, "--profile bot stop bot sayt")
    except subprocess.CalledProcessError:
        if must:
            raise
        print(f"DIQQAT: {server} to'xtatilmadi. Ikki bot birga ishlamasin, uni qo'lda to'xtating.", flush=True)


def activate(server):
    """Kelgan bazani o'rniga qo'yib, sayt va botni yoqadi. Serverdagi avvalgi baza ham saqlab qo'yiladi."""
    ssh(server, f"sudo sh -c 'cd {folder_of(server)}/data/data && {{ [ ! -f db.sqlite3 ] || mv db.sqlite3 "
                f"oldingi_$(date +%s).sqlite3; }} && mv yangi.sqlite3 db.sqlite3'")
    start(server)
    time.sleep(20)
    compose(server, "logs --tail 5 bot")


def relay(old, read, new, write, names=None):
    """Eski serverdan o'qib, shu kompyuter orqali yangisiga uzatadi: serverlar bir-birining kalitini bilmaydi."""
    with tempfile.TemporaryFile() as listing:
        listing.write("\0".join(names or []).encode())
        listing.seek(0)
        reader = subprocess.Popen(ssh_command(old, read), stdin=listing, stdout=subprocess.PIPE)
        writer = subprocess.Popen(ssh_command(new, write), stdin=reader.stdout)
        reader.stdout.close()
        if writer.wait() | reader.wait():
            sys.exit("Uzatish uzilib qoldi, buyruqni qayta bering.")


def relay_files(old, new):
    here = {n: s for n, s in remote_files(old).items() if "cache" not in n.split("/")[:2]}
    there = remote_files(new)
    todo = [n for n, s in here.items() if there.get(n) != s]
    print(f"Fayllar: {len(here)} ta, uzatiladi: {len(todo)} ta, {sum(here[n] for n in todo) >> 20} MB", flush=True)
    if todo:
        relay(old, f"sudo tar -C {folder_of(old)}/data/media --null -T - -cf -",
              new, f"sudo tar -C {folder_of(new)}/data/media -xf -", todo)
    there = remote_files(new)
    if any(there.get(n) != s for n, s in here.items()):
        sys.exit("Fayllar to'liq o'tmadi, buyruqni qayta bering.")


def relay_database(old, new):
    ssh(old, f"sudo sh -c 'cd {folder_of(old)}/data/data && sqlite3 db.sqlite3 \".backup kochish.sqlite3\"'")
    relay(old, f"sudo gzip -5 -c {folder_of(old)}/data/data/kochish.sqlite3",
          new, f"sudo sh -c 'umask 077; gunzip -c > {folder_of(new)}/data/data/yangi.sqlite3'")
    if remote_counts(old, "kochish.sqlite3") != remote_counts(new, "yangi.sqlite3"):
        sys.exit("Ikki serverdagi baza farq qilyapti, ko'chirish to'xtatildi.")
    ssh(old, f"sudo rm {folder_of(old)}/data/data/kochish.sqlite3")
    print("Baza butun, qatorlar soni bir xil", flush=True)


def between_servers(step, old, new):
    if step == "nusxa":
        relay_files(old, new)
    elif step == "yakun":
        try:
            stop(old)
            relay_files(old, new)
            stop(new)
            relay_database(old, new)
            activate(new)
        except BaseException:
            print("KO'CHMADI, eski server qayta yoqilyapti.", flush=True)
            stop(new, must=False)
            start(old)
            raise
    else:
        stop(new)
        start(old)


def load_start(server, file):
    """Bo'sh serverga boshlang'ich faylni yuklaydi. Server bo'sh bo'lmasa, start_data o'zi rad etadi."""
    target = f"{folder_of(server)}/data/start.zip"
    try:
        with open(file, "rb") as data:
            ssh(server, f"sudo sh -c 'umask 077; cat > {target}'", stdin=data)
        compose(server, "exec -T sayt python manage.py start_data import /data/start.zip")
    finally:
        ssh(server, f"sudo rm -f {target}")  # ichida parol hashlari bor


def take_bot(server):
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit("Avval kompyuterdagi sayt oynasini yoping: botni ikki joy boshqarmasin.")
    GUARD.write_text(f"{server} {time.strftime('%Y-%m-%d %H:%M')}\n", encoding="utf-8")
    try:
        start(server)
        time.sleep(20)
        compose(server, "logs --tail 5 bot")
    except BaseException:
        stop_bot(server)
        GUARD.unlink(missing_ok=True)
        print("BOT O'TMADI. internetga_chiqarish.bat ni ochsangiz, avvalgidek ishlaydi.")
        raise


def stop_bot(server):
    try:
        compose(server, "--profile bot stop bot")
    except subprocess.CalledProcessError:
        print(f"DIQQAT: {server} dagi bot to'xtatilmadi, uni qo'lda to'xtating.", flush=True)


def main():
    step, *rest = sys.argv[1:] or [""]
    started = time.time()
    if step == "boshlash" and len(rest) == 2:
        load_start(*rest)
    elif step == "bot" and len(rest) == 1:
        take_bot(*rest)
    elif step == "qaytish" and len(rest) == 1:
        compose(rest[0], "--profile bot stop bot")
        GUARD.unlink(missing_ok=True)
        print("Serverdagi bot to'xtadi. Endi internetga_chiqarish.bat ni oching. Serverdagi sayt va testlar joyida qoladi.")
    elif step in ("nusxa", "yakun", "qaytish") and len(rest) == 2:
        between_servers(step, *rest)
    else:
        sys.exit(__doc__)
    print(f"Tayyor, {round(time.time() - started)} soniya")


main()
