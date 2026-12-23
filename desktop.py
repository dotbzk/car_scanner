"""Entry point for the Windows release."""
import os
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

if getattr(sys, "frozen", False):
    os.chdir(Path(sys.executable).parent)

from main import app
from updater import VERSION

if __name__ == "__main__":
    if "--version" in sys.argv:
        print(VERSION)
    else:
        threading.Timer(2, webbrowser.open, args=("http://127.0.0.1:8765",)).start()
        uvicorn.run(app, host="127.0.0.1", port=8765, loop="asyncio", http="h11", ws="none")
