
import os
import sys
import time
import socket
import logging
import subprocess
import threading
import urllib.request
import urllib.error
from pathlib import Path

import webview


# --------------------------------------------------
# UniRAG Desktop Launcher
# --------------------------------------------------

import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent.parent.parent
else:
    import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent.parent.parent
else:
    BASE_DIR = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8000
APP_URL = f"http://{HOST}:{PORT}/"

STARTUP_TIMEOUT = 60
SHUTDOWN_TIMEOUT = 10

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "desktop-launcher.log"
SERVER_LOG_FILE = LOG_DIR / "django-server.log"

logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding="utf-8",
)

server_process = None
server_log_handle = None
shutdown_lock = threading.Lock()
shutdown_started = False


def log(message):
    print(message)
    logging.info(message)


def port_is_in_use():
    """Check whether another process is already using our port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex((HOST, PORT)) == 0


def server_is_ready():
    """Treat any HTTP response as proof that a server is responding."""
    try:
        request = urllib.request.Request(
            APP_URL,
            headers={"User-Agent": "UniRAG-Desktop"},
        )
        with urllib.request.urlopen(request, timeout=2):
            return True
    except urllib.error.HTTPError:
        # HTTP 400/403/404/500 still proves an HTTP server responded.
        return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def start_django():
    global server_process, server_log_handle

    manage_py = BASE_DIR / "manage.py"

    if not manage_py.is_file():
        raise FileNotFoundError(
            f"manage.py not found in project folder: {BASE_DIR}"
        )

    if port_is_in_use():
        raise RuntimeError(
            f"Port {PORT} is already in use.\n"
            "Close the existing UniRAG server, then try again."
        )

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"

    # Keep Django's output in a file instead of an unread pipe.
    server_log_handle = open(
        SERVER_LOG_FILE,
        "a",
        encoding="utf-8",
    )

    command = [
        sys.executable,
        str(manage_py),
        "runserver",
        "--noreload",
        f"{HOST}:{PORT}",
    ]

    log("Starting Django server...")

    creation_flags = 0
    if os.name == "nt":
        creation_flags = subprocess.CREATE_NO_WINDOW

    try:
        server_process = subprocess.Popen(
            command,
            cwd=str(BASE_DIR),
            env=env,
            stdout=server_log_handle,
            stderr=subprocess.STDOUT,
            creationflags=creation_flags,
        )
    except Exception:
        server_log_handle.close()
        server_log_handle = None
        raise

    deadline = time.monotonic() + STARTUP_TIMEOUT

    while time.monotonic() < deadline:
        if server_process.poll() is not None:
            raise RuntimeError(
                "Django exited during startup. "
                f"Check {SERVER_LOG_FILE}"
            )

        if server_is_ready():
            log(f"Django is ready at {APP_URL}")
            return

        time.sleep(0.5)

    raise TimeoutError(
        "Django did not become ready in time. "
        f"Check {SERVER_LOG_FILE}"
    )


def stop_django():
    """Stop only the process started by this launcher."""
    global server_process, server_log_handle

    with shutdown_lock:
        process = server_process
        server_process = None

        if process is not None and process.poll() is None:
            log("Stopping Django server...")

            try:
                process.terminate()
                process.wait(timeout=SHUTDOWN_TIMEOUT)
            except subprocess.TimeoutExpired:
                log("Django did not stop in time; forcing shutdown.")
                process.kill()
                process.wait(timeout=5)
            except OSError:
                logging.exception("Error while stopping Django")

        if server_log_handle is not None:
            try:
                server_log_handle.close()
            except OSError:
                logging.exception("Error closing Django log")
            server_log_handle = None

        log("Launcher cleanup finished.")


def main():
    try:
        start_django()

        window = webview.create_window(
            title="UniRAG",
            url=APP_URL,
            width=1280,
            height=820,
            min_size=(900, 600),
            text_select=True,
        )

        window.events.closed += lambda *args: stop_django()

        log("Opening UniRAG desktop window...")
        webview.start(private_mode=False)

    except Exception:
        logging.exception("UniRAG startup failed")
        print("\nUniRAG could not start.")
        print(f"Read the logs here:\n{LOG_FILE}")
        print(f"Django logs:\n{SERVER_LOG_FILE}")

        if sys.stdin and sys.stdin.isatty():
            input("\nPress Enter to exit...")

    finally:
        stop_django()


if __name__ == "__main__":
    main()