"""Saytni internetda ushlab turadi: server, Cloudflare tunnel va bot kuzatuvchisini yoqadi,
qaysi biri to'xtasa yoki javob bermasa, qayta yoqadi. internetga_chiqarish.bat ishga tushiradi.
Jurnal: tools/xizmat.log, hozirgi havola: tools/havola.txt."""
import ctypes
import http.client
import json
import logging
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "tools"
LINK, TUNNEL_LOG = TOOLS / "havola.txt", TOOLS / "tunnel_bot.log"
PORT = int(os.getenv("PORT", "8766"))
LOCAL = f"http://127.0.0.1:{PORT}"
PYTHON = ROOT / "venv" / "Scripts" / "python.exe"
SERVER_SILENT, LINK_SILENT = 120, 180  # shuncha soniya javob bo'lmasa, qayta yoqiladi
log = logging.getLogger("xizmat")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None


def tie_children():
    """Bu dastur qanday yopilsa ham, u yoqqan dasturlar ham yopiladi (yarim ishlab qolmaydi)."""
    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", wintypes.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD),
                    ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("mem", ctypes.c_size_t * 4)]

    kernel32.CreateJobObjectW.restype = kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job, info = kernel32.CreateJobObjectW(None, None), Extended()
    info.basic.flags = 0x2000  # KILL_ON_JOB_CLOSE
    if not (kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())):
        log.warning("Dasturlarni bog'lab bo'lmadi: %s", ctypes.get_last_error())


def plugged_in():
    status = (ctypes.c_ubyte * 12)()
    return bool(kernel32.GetSystemPowerStatus(status)) and status[0] == 1


def keep_awake(on):
    """Zaryad ulangan paytda kompyuter bo'sh turgani uchun uxlamaydi. Windows sozlamasi o'zgarmaydi."""
    kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


def answers(url, timeout=10):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except Exception:
        return False


def link_answers(link):
    """Havolani tashqaridan tekshiradi. Kompyuterning DNS xotirasi yangi havolani topmasligi mumkin,
    shuning uchun manzil Cloudflare DNS'dan so'raladi."""
    host = link.removeprefix("https://")
    try:
        request = urllib.request.Request(f"https://1.1.1.1/dns-query?name={host}&type=A",
                                         headers={"Accept": "application/dns-json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            address = next(a["data"] for a in json.load(response)["Answer"] if a["type"] == 1)
        connection = http.client.HTTPSConnection(host, timeout=10)
        connection.sock = ssl.create_default_context().wrap_socket(
            socket.create_connection((address, 443), 10), server_hostname=host)
        connection.request("GET", "/accounts/login/")
        status = connection.getresponse().status
        connection.close()
        return status < 500
    except Exception:
        return answers(link + "/accounts/login/")


class Program:
    def __init__(self, name, *command):
        self.name, self.command, self.process, self.started, self.fails = name, command, None, None, 0

    @property
    def running(self):
        return self.process is not None and self.process.poll() is None

    def start(self):
        self.stop()
        self.process = subprocess.Popen([str(c) for c in self.command], cwd=ROOT)
        self.started = time.monotonic()
        log.info("%s yoqildi (%s)", self.name, self.process.pid)

    def stop(self):
        if self.running:
            subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], capture_output=True)
            self.process.wait(10)

    def due(self):
        """Ketma-ket yiqilsa, urinishlar orasi 5 daqiqagacha uzayadi."""
        lived = time.monotonic() - self.started if self.started else None
        if lived is None or lived > 600:
            self.fails = 0
        elif lived < min(300, 2 ** self.fails):
            return False
        self.fails += 1
        return True


def new_link(tunnel):
    """Yangi tunnel ochadi va uning manzilini qaytaradi."""
    tunnel.stop()
    TUNNEL_LOG.unlink(missing_ok=True)
    tunnel.start()
    for _ in range(60):
        time.sleep(1)
        text = TUNNEL_LOG.read_text(encoding="utf-8", errors="ignore") if TUNNEL_LOG.exists() else ""
        found = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", text)
        if found:
            return found[0]
        if not tunnel.running:
            break
    return None


def tunnel_lost():
    """Kompyuter uxlab tursa, Cloudflare havolani butunlay o'chiradi, kutish foydasiz."""
    try:
        return "Tunnel not found" in TUNNEL_LOG.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def main():
    TOOLS.mkdir(exist_ok=True)
    if (TOOLS / "bot_serverda.txt").exists():
        sys.exit("Bot doimiy serverga ko'chgan, bu yerda yoqilsa ikkalasi to'qnashadi. "
                 "Orqaga qaytarish uchun: python deploy/kochirish.py qaytish")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%d.%m %H:%M:%S", handlers=[
        logging.StreamHandler(), RotatingFileHandler(TOOLS / "xizmat.log", maxBytes=500_000, backupCount=1,
                                                     encoding="utf-8")])
    only_one = socket.socket()
    try:
        only_one.bind(("127.0.0.1", PORT + 2))
    except OSError:
        sys.exit("Sayt xizmati allaqachon ishlab turibdi.")
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit(f"{PORT}-portda boshqa server ishlab turibdi, avval o'shani yoping.")
    tie_children()

    server = Program("Server", ROOT / "venv/Scripts/waitress-serve.exe", f"--listen=127.0.0.1:{PORT}",
                     "--trusted-proxy=127.0.0.1", "--trusted-proxy-headers=x-forwarded-proto", "--threads=8",
                     "config.wsgi:application")
    tunnel = Program("Tunnel", TOOLS / "cloudflared.exe", "tunnel", "--no-autoupdate", "--url", LOCAL,
                     "--logfile", TUNNEL_LOG)
    bot = Program("Bot kuzatuvchisi")
    link, bot_ready, checked, awake = None, False, 0, None
    server_ok = link_ok = time.monotonic()

    while True:
        if not server.running and server.due():
            server.start()
            server_ok = time.monotonic()
        if (not tunnel.running or link is None or tunnel_lost()) and tunnel.due():
            link, bot_ready = new_link(tunnel), False
            bot.stop()
            if link:
                LINK.write_text(link + "\n", encoding="ascii")
                log.info("SAYT HAVOLASI: %s", link)
            link_ok = time.monotonic()
        if link and os.getenv("TELEGRAM_BOT_TOKEN") and not bot.running and bot.due():
            bot.command = PYTHON, "manage.py", "telegram_menu", link
            if not bot_ready:
                bot_ready = subprocess.run([str(c) for c in bot.command], cwd=ROOT).returncode == 0
            bot.command += ("--watch",)
            if bot_ready:
                bot.start()
            else:
                bot.started = time.monotonic()
                log.warning("Botga ulanib bo'lmadi, qayta urinaman")

        now = time.monotonic()
        if now - checked >= 20:
            # Uyqudan keyin vaqt sakraydi: eski hisob bilan darrov qayta yoqib yubormaslik uchun.
            if now - checked > 90:
                server_ok = link_ok = now
            power = plugged_in()
            if power != awake:
                awake = power
                keep_awake(power)
                log.info("Zaryad ulangan, kompyuter uxlamaydi" if power else
                         "Zaryad uzilgan, kompyuter uxlab qolishi mumkin")
            if answers(LOCAL + "/accounts/login/"):
                server_ok = time.monotonic()
                if link and (link_answers(link) or not answers("https://api.telegram.org/")):
                    link_ok = time.monotonic()  # internet yo'q bo'lsa, havola aybdor emas
            else:
                link_ok = time.monotonic()
            checked = time.monotonic()
            if checked - server_ok > SERVER_SILENT:
                log.warning("Server javob bermayapti")
                server.stop()
            if link and checked - link_ok > LINK_SILENT:
                log.warning("Havola javob bermayapti")
                tunnel.stop()
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
