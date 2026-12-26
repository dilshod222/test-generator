"""Ma'lumotni kompyuterdan doimiy serverga ko'chiradi. Kompyuterdagi hech narsa o'chirilmaydi.

    python deploy/kochirish.py nusxa   ubuntu@SERVER    # fayllarni oldindan yuboradi, sayt ishlab turadi
    python deploy/kochirish.py yakun   ubuntu@SERVER    # saytni qisqa to'xtatib, bazani va qolgan fayllarni o'tkazadi
    python deploy/kochirish.py qaytish ubuntu@SERVER    # serverdagi botni to'xtatib, kompyuterga qaytaradi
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


def ssh(server, command, **kwargs):
    return subprocess.run(["ssh", "-i", str(KEY), "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=15", server,
                           command], check=True, **kwargs)


def files():
    """Fayllar ro'yxati. PDF va ZIP keshi yuborilmaydi: server uni o'zi qayta tayyorlaydi."""
    return {p.relative_to(MEDIA).as_posix(): p.stat().st_size for p in MEDIA.rglob("*")
            if p.is_file() and "cache" not in p.relative_to(MEDIA).parts[:2]}


def remote_files(server):
    out = ssh(server, f"sudo find {REMOTE}/data/media -type f -printf '%s %P\\n'", capture_output=True).stdout
    return {name: int(size) for size, name in (line.split(" ", 1) for line in out.decode().splitlines())}


def send_files(server):
    here, there = files(), remote_files(server)
    todo = [name for name, size in here.items() if there.get(name) != size]
    print(f"Fayllar: {len(here)} ta, yuboriladi: {len(todo)} ta, {sum(here[n] for n in todo) >> 20} MB", flush=True)
    if todo:
        process = subprocess.Popen(["ssh", "-i", str(KEY), server, f"sudo tar -C {REMOTE}/data/media -xf -"],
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
            ssh(server, f"sudo sh -c 'umask 077; gunzip -c > {REMOTE}/data/data/yangi.sqlite3'", stdin=data)
    check = ("import sqlite3; c = sqlite3.connect('/data/data/yangi.sqlite3'); "
             "assert c.execute('pragma quick_check').fetchone()[0] == 'ok'; "
             "print('\\n'.join(t + ' ' + str(c.execute('select count(*) from ' + t).fetchone()[0]) for (t,) in "
             "c.execute(\\\"select name from sqlite_master where type='table' order by name\\\").fetchall()))")
    got = ssh(server, f'cd {REMOTE} && sudo docker compose run --rm -T --no-deps sayt python -c "{check}"',
              capture_output=True).stdout.decode().replace("\r", "").strip()
    if got != expected:
        sys.exit("Serverdagi baza kompyuterdagidan farq qilyapti, ko'chirish to'xtatildi.")
    print("Baza butun, qatorlar soni bir xil")


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("nusxa", "yakun", "qaytish"):
        sys.exit(__doc__)
    step, server = sys.argv[1:]
    started = time.time()
    if step == "nusxa":
        send_files(server)
    elif step == "yakun":
        import socket
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", PORT)) == 0:
                sys.exit("Avval kompyuterdagi sayt oynasini yoping: baza ko'chayotganda o'zgarmasligi kerak.")
        GUARD.write_text(f"{server} {time.strftime('%Y-%m-%d %H:%M')}\n", encoding="utf-8")
        try:
            send_files(server)
            ssh(server, f"cd {REMOTE} && sudo docker compose --profile bot stop sayt bot")
            send_database(server)
            # Serverdagi avvalgi baza ham saqlab qo'yiladi.
            ssh(server, f"sudo sh -c 'cd {REMOTE}/data/data && {{ [ ! -f db.sqlite3 ] || mv db.sqlite3 oldingi_$(date +%s).sqlite3; }} && "
                        f"mv yangi.sqlite3 db.sqlite3' && cd {REMOTE} && sudo docker compose up -d --wait "
                        f"&& sudo docker compose --profile bot up -d bot && sleep 20 && sudo docker compose logs --tail 5 bot")
        except BaseException:
            GUARD.unlink(missing_ok=True)
            print("KO'CHMADI. Kompyuterdagi saytni internetga_chiqarish.bat bilan qayta yoqsangiz, avvalgidek ishlaydi.")
            raise
    else:
        ssh(server, f"cd {REMOTE} && sudo docker compose --profile bot stop bot sayt")
        GUARD.unlink(missing_ok=True)
        print("Serverdagi bot to'xtadi. Endi internetga_chiqarish.bat ni oching. "
              "Serverda ko'chgandan keyin yaratilgan testlar serverda qoladi, ularni .testgen fayli bilan olib o'tiladi.")
    print(f"Tayyor, {round(time.time() - started)} soniya")


main()
