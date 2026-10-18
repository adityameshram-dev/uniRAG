
import os
import sys
import time
import socket
import urllib.request
import urllib.error
from pathlib import Path
from threading import Thread

import webview
from waitress import serve


HOST = "127.0.0.1"
STARTUP_TIMEOUT = 60


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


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


def start_server():
    os.environ["UNIRAG_DESKTOP"] = "1"
    os.environ.setdefault(
        "DJANGO_SETTINGS_MODULE",
        "uniRAG.settings",
    )

    import django
    django.setup()

    from uniRAG.wsgi import application

    port = find_free_port()
    app_url = f"http://{HOST}:{port}/"

    server_thread = Thread(
        target=lambda: serve(
            application,
            host=HOST,
            port=port,
            threads=4,
        ),
        daemon=True,
    )
    server_thread.start()

    deadline = time.monotonic() + STARTUP_TIMEOUT

    while time.monotonic() < deadline:
        if server_is_ready(app_url):
            return app_url

        time.sleep(0.5)

    raise TimeoutError("UniRAG server startup timed out.")


def main():
    app_url = start_server()

    webview.create_window(
        title="UniRAG",
        url=app_url,
        width=1280,
        height=820,
        min_size=(900, 600),
        text_select=True,
    )

    webview.start(private_mode=False)


if __name__ == "__main__":
    main()
