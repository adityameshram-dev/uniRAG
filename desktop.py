import os
import time
import socket
import logging
from threading import Thread

import webview
from waitress import serve


HOST = "127.0.0.1"
STARTUP_TIMEOUT = 60

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("UniRAG-Desktop")


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def server_is_ready(port):
    try:
        with socket.create_connection((HOST, port), timeout=1):
            return True
    except OSError:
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

    server_errors = []

    def run_server():
        try:
            serve(
                application,
                host=HOST,
                port=port,
                threads=4,
            )
        except Exception:
            logger.exception("Waitress server failed")
            server_errors.append(True)

    server_thread = Thread(target=run_server, daemon=True)
    server_thread.start()

    deadline = time.monotonic() + STARTUP_TIMEOUT

    while time.monotonic() < deadline:
        if server_errors:
            raise RuntimeError(
                "Waitress server stopped. Check the error above."
            )

        if server_is_ready(port):
            logger.info("UniRAG server is listening at %s", app_url)
            return app_url

        time.sleep(0.5)

    raise TimeoutError(
        "UniRAG server did not start listening within "
        f"{STARTUP_TIMEOUT} seconds."
    )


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
