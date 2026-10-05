import os
import sys
import time
import socket
import logging
import threading
import urllib.request
import urllib.error
from pathlib import Path

import webview
from waitress import serve
from threading import Thread

# --------------------------------------------------
# UniRAG Desktop Launcher
# --------------------------------------------------

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

HOST = "127.0.0.1"

STARTUP_TIMEOUT = 60
SHUTDOWN_TIMEOUT = 10

# --------------------------------------------------
# User-writable logs
# --------------------------------------------------

LOCAL_APP_DATA = Path(
    os.getenv("LOCALAPPDATA", Path.home())
)

LOG_DIR = LOCAL_APP_DATA / "UniRAG" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

LOG_FILE = LOG_DIR / "desktop-launcher.log"

logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding="utf-8",
)

server_thread = None
server_started = threading.Event()
shutdown_lock = threading.Lock()
shutdown_started = False

# --------------------------------------------------
# Logging
# --------------------------------------------------


def log(message):
    print(message)
    logging.info(message)


# --------------------------------------------------
# Find a free localhost port
# --------------------------------------------------


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


# --------------------------------------------------
# Server health check
# --------------------------------------------------


def server_is_ready(app_url):
    try:
        request = urllib.request.Request(
            app_url,
            headers={"User-Agent": "UniRAG-Desktop"},
        )

        with urllib.request.urlopen(request, timeout=2):
            return True

    except urllib.error.HTTPError:
        return True

    except (urllib.error.URLError, TimeoutError, OSError):
        return False


# --------------------------------------------------
# Start Waitress
# --------------------------------------------------


def start_server():
    global server_thread

    # Django must run in desktop mode.
    os.environ["UNIRAG_DESKTOP"] = "1"

    # Django settings module
    os.environ.setdefault(
        "DJANGO_SETTINGS_MODULE",
        "uniRAG.settings",
    )

    import django

    django.setup()

    from uniRAG.wsgi import application

    port = find_free_port()

    app_url = f"http://{HOST}:{port}/"

    log("Starting UniRAG server...")
    log(f"Server URL: {app_url}")
    log("Server: Waitress")

    def run_waitress():
        try:
            server_started.set()

            serve(
                application,
                host=HOST,
                port=port,
                threads=4,
            )

        except Exception:
            logging.exception("Waitress server failed.")

    server_thread = Thread(
        target=run_waitress,
        daemon=True,
    )

    server_thread.start()

    deadline = time.monotonic() + STARTUP_TIMEOUT

    while time.monotonic() < deadline:

        if server_is_ready(app_url):
            log(f"UniRAG is ready at {app_url}")
            return app_url

        time.sleep(0.5)

    raise TimeoutError(
        "UniRAG server did not become ready in time."
    )


# --------------------------------------------------
# Shutdown
# --------------------------------------------------


def stop_server():
    global shutdown_started

    with shutdown_lock:

        if shutdown_started:
            return

        shutdown_started = True

        log("Launcher cleanup finished.")


# --------------------------------------------------
# Main
# --------------------------------------------------


def main():

    try:

        app_url = start_server()

        window = webview.create_window(
            title="UniRAG",
            url=app_url,
            width=1280,
            height=820,
            min_size=(900, 600),
            text_select=True,
        )

        window.events.closed += lambda *args: stop_server()

        log("Opening UniRAG desktop window...")

        webview.start(
            private_mode=False
        )

    except Exception:

        logging.exception(
            "UniRAG startup failed"
        )

        print("\nUniRAG could not start.")
        print(
            f"Read the log here:\n{LOG_FILE}"
        )

        if sys.stdin and sys.stdin.isatty():
            input("\nPress Enter to exit...")

    finally:
        stop_server()


if __name__ == "__main__":
    main()