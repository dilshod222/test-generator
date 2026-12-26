import os
import sys
import time
import json
import socket
import tempfile
import threading
import traceback
from pathlib import Path
from http.server import SimpleHTTPRequestHandler
from socketserver import TCPServer

import webview


DJANGO_HOST = "127.0.0.1"
DJANGO_PORT = 18000

FRONTEND_HOST = "127.0.0.1"
FRONTEND_PORT_CANDIDATES = [18753, 18754, 18755, 18756, 19000]

# Test uchun 30 minut.
# 1 kunlik qilish kerak bo'lsa: TRIAL_DURATION_SECONDS = 24 * 60 * 60
TRIAL_DURATION_SECONDS = 60 * 24 * 60 * 60


def get_resource_dir():
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def get_runtime_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


RESOURCE_DIR = get_resource_dir()
RUNTIME_DIR = get_runtime_dir()

FRONTEND_DIST_DIR = RESOURCE_DIR / "frontend" / "dist"

DATA_DIR = RUNTIME_DIR / "data"
MEDIA_DIR = RUNTIME_DIR / "media"
LOG_FILE = DATA_DIR / "desktop_app_log.txt"
TRIAL_FILE = DATA_DIR / "trial_info.json"


def write_log(message):
    try:
        DATA_DIR.mkdir(exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as file:
            file.write(f"{message}\n")
    except Exception:
        pass


def log_exception(title, error):
    write_log("=" * 60)
    write_log(title)
    write_log(str(error))
    write_log(traceback.format_exc())
    write_log("=" * 60)


def prepare_runtime_files():
    DATA_DIR.mkdir(exist_ok=True)
    MEDIA_DIR.mkdir(exist_ok=True)


def load_or_create_trial_info():
    DATA_DIR.mkdir(exist_ok=True)

    if TRIAL_FILE.exists():
        try:
            with open(TRIAL_FILE, "r", encoding="utf-8") as file:
                data = json.load(file)

            started_at = float(data.get("started_at", 0))

            if started_at > 0:
                return {
                    "started_at": started_at,
                }
        except Exception:
            pass

    started_at = time.time()

    data = {
        "started_at": started_at,
    }

    with open(TRIAL_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)

    return data


def get_trial_status():
    trial_info = load_or_create_trial_info()

    started_at = float(trial_info.get("started_at", time.time()))
    now = time.time()
    elapsed_seconds = now - started_at
    remaining_seconds = TRIAL_DURATION_SECONDS - elapsed_seconds

    return {
        "expired": remaining_seconds <= 0,
        "started_at": started_at,
        "elapsed_seconds": elapsed_seconds,
        "remaining_seconds": max(0, remaining_seconds),
    }


def format_remaining_time(seconds):
    seconds = int(max(0, seconds))

    hours = seconds // 3600
    minutes = (seconds % 3600) // 60

    if hours > 0:
        return f"{hours} soat {minutes} daqiqa"

    if minutes > 0:
        return f"{minutes} daqiqa"

    return "1 daqiqadan kam"


def get_trial_expired_html():
    return """
    <!doctype html>
    <html lang="uz">
    <head>
      <meta charset="utf-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1" />
      <title>Test muddati tugagan</title>
      <style>
        * {
          box-sizing: border-box;
        }

        body {
          margin: 0;
          min-height: 100vh;
          display: flex;
          align-items: center;
          justify-content: center;
          background:
            radial-gradient(circle at top left, rgba(59, 130, 246, 0.18), transparent 28rem),
            radial-gradient(circle at bottom right, rgba(168, 85, 247, 0.16), transparent 28rem),
            #0f172a;
          font-family: Arial, sans-serif;
          color: #e5e7eb;
        }

        .card {
          width: min(520px, calc(100vw - 32px));
          padding: 34px;
          border-radius: 24px;
          background: rgba(15, 23, 42, 0.88);
          border: 1px solid rgba(148, 163, 184, 0.24);
          box-shadow: 0 24px 80px rgba(0, 0, 0, 0.35);
          text-align: center;
        }

        .icon {
          width: 74px;
          height: 74px;
          margin: 0 auto 18px;
          display: flex;
          align-items: center;
          justify-content: center;
          border-radius: 24px;
          background: linear-gradient(135deg, #ef4444, #f97316);
          font-size: 36px;
          font-weight: 800;
        }

        h1 {
          margin: 0 0 12px;
          font-size: 28px;
          line-height: 1.2;
        }

        p {
          margin: 0;
          color: #cbd5e1;
          font-size: 16px;
          line-height: 1.65;
        }

        .hint {
          margin-top: 20px;
          padding: 14px 16px;
          border-radius: 16px;
          background: rgba(30, 41, 59, 0.9);
          color: #bfdbfe;
          font-size: 14px;
        }
      </style>
    </head>
    <body>
      <div class="card">
        <div class="icon">!</div>
        <h1>Test versiya muddati tugagan</h1>
        <p>
          Ushbu desktop ilova tekshiruv rejimida ishlaydi.
          Belgilangan muddat tugagani uchun ilova ishga tushirilmadi.
        </p>
        <div class="hint">
          Davom ettirish uchun yangi versiyani o‘rnating yoki dasturchiga murojaat qiling.
        </div>
      </div>
    </body>
    </html>
    """


def show_trial_expired_window():
    html = get_trial_expired_html()

    try:
        webview.create_window(
            title="Test Generator",
            html=html,
            width=620,
            height=460,
            resizable=False,
        )
        webview.start(gui="edgechromium", debug=False)
    except Exception as error:
        log_exception("Trial expired oynasi ochilmadi", error)


def is_port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def find_free_port(host, candidates):
    for port in candidates:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind((host, port))
                return port
        except OSError:
            continue

    raise RuntimeError("Frontend uchun bo‘sh port topilmadi.")


class SpaStaticHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIST_DIR), **kwargs)

    def log_message(self, format, *args):
        return

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        requested_path = self.translate_path(self.path)

        if os.path.exists(requested_path) and not os.path.isdir(requested_path):
            return super().do_GET()

        index_file = FRONTEND_DIST_DIR / "index.html"

        if index_file.exists():
            self.path = "/index.html"
            return super().do_GET()

        self.send_error(
            404,
            "React build topilmadi. Avval frontend papkasida npm run build qiling.",
        )


class QuietTCPServer(TCPServer):
    allow_reuse_address = True


def start_frontend_server(port):
    try:
        if not FRONTEND_DIST_DIR.exists():
            write_log(f"frontend/dist topilmadi: {FRONTEND_DIST_DIR}")
            return

        with QuietTCPServer((FRONTEND_HOST, port), SpaStaticHandler) as httpd:
            write_log(f"Frontend server started: http://{FRONTEND_HOST}:{port}")
            httpd.serve_forever()

    except Exception as error:
        log_exception("Frontend server ishga tushmadi", error)


def start_django_server():
    try:
        os.chdir(RESOURCE_DIR)

        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        os.environ["TEST_GENERATOR_RUNTIME_DIR"] = str(RUNTIME_DIR)

        import django
        from django.core.management import call_command

        django.setup()

        try:
            call_command(
                "migrate",
                interactive=False,
                verbosity=0,
            )
            write_log("Database migrations applied")
        except Exception as migrate_error:
            log_exception("Database migration xatosi", migrate_error)
            raise

        write_log(f"Django backend started: http://{DJANGO_HOST}:{DJANGO_PORT}")

        call_command(
            "runserver",
            f"{DJANGO_HOST}:{DJANGO_PORT}",
            use_reloader=False,
            verbosity=0,
        )

    except Exception as error:
        log_exception("Django server ishga tushmadi", error)


def wait_for_server(host, port, timeout=40):
    started_at = time.time()

    while time.time() - started_at < timeout:
        if is_port_open(host, port):
            return True

        time.sleep(0.4)

    return False


def open_app_window(window_url):
    try:
        webview.create_window(
            title="Test Generator",
            url=window_url,
            width=1280,
            height=820,
            min_size=(1100, 700),
            resizable=True,
        )

        webview.start(gui="edgechromium", debug=False)
        return True

    except Exception as error:
        log_exception("Desktop app oynasi ochilmadi", error)
        return False


def main():
    try:
        prepare_runtime_files()

        if LOG_FILE.exists():
            LOG_FILE.unlink()

        write_log("Test Generator desktop app started")
        write_log(f"RESOURCE_DIR: {RESOURCE_DIR}")
        write_log(f"RUNTIME_DIR: {RUNTIME_DIR}")
        write_log(f"FRONTEND_DIST_DIR: {FRONTEND_DIST_DIR}")

        trial_status = get_trial_status()

        write_log(f"Trial expired: {trial_status['expired']}")
        write_log(
            f"Trial remaining: {format_remaining_time(trial_status['remaining_seconds'])}"
        )

        if trial_status["expired"]:
            write_log("Trial expired. App stopped before backend/frontend startup.")
            show_trial_expired_window()
            return

        frontend_port = find_free_port(FRONTEND_HOST, FRONTEND_PORT_CANDIDATES)

        django_thread = threading.Thread(target=start_django_server, daemon=True)
        django_thread.start()

        frontend_thread = threading.Thread(
            target=start_frontend_server,
            args=(frontend_port,),
            daemon=True,
        )
        frontend_thread.start()

        django_ready = wait_for_server(DJANGO_HOST, DJANGO_PORT)
        frontend_ready = wait_for_server(FRONTEND_HOST, frontend_port)

        write_log(f"Django ready: {django_ready}")
        write_log(f"Frontend ready: {frontend_ready}")

        if not django_ready:
            raise RuntimeError("Django backend ishga tushmadi.")

        if not frontend_ready:
            raise RuntimeError("Frontend server ishga tushmadi.")

        window_url = f"http://{FRONTEND_HOST}:{frontend_port}/dashboard"

        opened = open_app_window(window_url)

        if not opened:
            write_log(
                "Desktop oyna ochilmadi. Microsoft Edge WebView2 Runtime o‘rnatilganini tekshiring."
            )

    except Exception as error:
        log_exception("Desktop app umumiy xatosi", error)


if __name__ == "__main__":
    main()