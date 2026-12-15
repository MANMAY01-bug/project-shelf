import os
import sys
import threading
import time
import webbrowser

import uvicorn

from shelf import tray
from shelf.api import app

HOST = "127.0.0.1"
PORT = 8765


def open_browser() -> None:
    time.sleep(1.0)
    webbrowser.open(f"http://{HOST}:{PORT}")


def main() -> None:
    url = f"http://{HOST}:{PORT}"
    threading.Thread(target=open_browser, daemon=True).start()
    if "--tray" in sys.argv:
        if tray.start(url, on_quit=lambda: os._exit(0)):
            print(f"Tray icon is running. Open: {url}")
        else:
            print("Tray icon needs: pip install -r requirements-tray.txt")
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
