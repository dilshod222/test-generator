"""Ma'lumotni kompyuterdan doimiy serverga ko'chiradi. Kompyuterdagi hech narsa o'chirilmaydi.

    python deploy/kochirish.py nusxa   ubuntu@SERVER    # fayllarni oldindan yuboradi, sayt ishlab turadi
    python deploy/kochirish.py yakun   ubuntu@SERVER    # saytni qisqa to'xtatib, bazani va qolgan fayllarni o'tkazadi
    python deploy/kochirish.py qaytish ubuntu@SERVER    # serverdagi botni to'xtatib, kompyuterga qaytaradi

Bir serverdan boshqasiga (masalan, vaqtinchalik serverdan doimiysiga). Eski serverda ham hech narsa o'chirilmaydi:

    python deploy/kochirish.py nusxa   ubuntu@ESKI ubuntu@YANGI
    python deploy/kochirish.py yakun   ubuntu@ESKI ubuntu@YANGI
    python deploy/kochirish.py qaytish ubuntu@ESKI ubuntu@YANGI   # yangisini to'xtatib, eskisini yoqadi

Papka boshqacha bo'lsa: ubuntu@SERVER:/yo'l/deploy
"""
import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "media"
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


def files():
    """Fayllar ro'yxati. PDF va ZIP keshi yuborilmaydi: server uni o'zi qayta tayyorlaydi."""
    return {p.relative_to(MEDIA).as_posix(): p.stat().st_size for p in MEDIA.rglob("*")
            if p.is_file() and "cache" not in p.relative_to(MEDIA).parts[:2]}


def remote_files(server):
    out = ssh(server, f"sudo find {folder_of(server)}/data/media -type f -printf '%s %P\\n'", capture_output=True).stdout
    return {name: int(size) for size, name in (line.split(" ", 1) for line in out.decode().splitlines())}


def send_files(server):
    here, there = files(), remote_files(server)
    todo = [name for name, size in here.items() if there.get(name) != size]
    print(f"Fayllar: {len(here)} ta, yuboriladi: {len(todo)} ta, {sum(here[n] for n in todo) >> 20} MB", flush=True)
    if todo:
        process = subprocess.Popen(ssh_command(server, f"sudo tar -C {folder_of(server)}/data/media -xf -"),
                                   stdin=subprocess.PIPE)
        with tarfile.open(fileobj=process.stdin, mode="w|") as tar:
            for name in todo:
                tar.add(MEDIA / name, arcname=name)
        process.stdin.close()
        if process.wait():
            sys.exit("Fayllar to'liq o'tmadi, buyruqni qayta bering: qolganidan davom etadi.")
    there = remote_files(server)
    missing = [name for name, size in here.items() if there.get(name) != size]
    if missing:
        sys.exit(f"{len(missing)} ta fayl o'tmadi: {missing[:3]}")


def counts(connection):
    tables = [r[0] for r in connection.execute("select name from sqlite_master where type='table' order by name")]
    return "\n".join(f"{t} {connection.execute('select count(*) from ' + t).fetchone()[0]}" for t in tables)


def send_database(server):
    with tempfile.TemporaryDirectory() as folder:
        copy, packed = Path(folder) / "db.sqlite3", Path(folder) / "db.sqlite3.gz"
        source, target = sqlite3.connect(ROOT / "db.sqlite3"), sqlite3.connect(copy)
        source.backup(target)
        source.close()
        target.execute("pragma journal_mode=delete")
        assert target.execute("pragma quick_check").fetchone()[0] == "ok"
        expected = counts(target)
        target.close()
        with open(copy, "rb") as plain, gzip.open(packed, "wb", 5) as out:
            shutil.copyfileobj(plain, out, 1 << 20)
        print(f"Baza: {packed.stat().st_size >> 20} MB yuborilyapti", flush=True)
        with open(packed, "rb") as data:
            ssh(server, f"sudo sh -c 'umask 077; gunzip -c > {folder_of(server)}/data/data/yangi.sqlite3'", stdin=data)
    if remote_counts(server, "yangi.sqlite3") != expected:
        sys.exit("Serverdagi baza kompyuterdagidan farq qilyapti, ko'chirish to'xtatildi.")
    print("Baza butun, qatorlar soni bir xil", flush=True)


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
    ssh(old, f"cd {folder_of(old)}/data && sudo sqlite3 data/db.sqlite3 '.backup data/kochish.sqlite3'")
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


def main():
    if len(sys.argv) not in (3, 4) or sys.argv[1] not in ("nusxa", "yakun", "qaytish"):
        sys.exit(__doc__)
    step, server, *new = sys.argv[1:]
    started = time.time()
    if new:
        between_servers(step, server, new[0])
    elif step == "nusxa":
        send_files(server)
    elif step == "yakun":
        import socket
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", PORT)) == 0:
                sys.exit("Avval kompyuterdagi sayt oynasini yoping: baza ko'chayotganda o'zgarmasligi kerak.")
        GUARD.write_text(f"{server} {time.strftime('%Y-%m-%d %H:%M')}\n", encoding="utf-8")
        try:
            send_files(server)
            stop(server)
            send_database(server)
            activate(server)
        except BaseException:
            stop(server, must=False)
            GUARD.unlink(missing_ok=True)
            print("KO'CHMADI. Kompyuterdagi saytni internetga_chiqarish.bat bilan qayta yoqsangiz, avvalgidek ishlaydi.")
            raise
    else:
        stop(server)
        GUARD.unlink(missing_ok=True)
        print("Serverdagi bot to'xtadi. Endi internetga_chiqarish.bat ni oching. "
              "Serverda ko'chgandan keyin yaratilgan testlar serverda qoladi, ularni .testgen fayli bilan olib o'tiladi.")
    print(f"Tayyor, {round(time.time() - started)} soniya")


main()
