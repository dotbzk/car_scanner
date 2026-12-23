"""Windows desktop host. The server lives only as long as the native window."""
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path


def data_path(program: Path, local: Path) -> Path:
    return local / "Insignia Diagnostics" if (program / "installed.ini").is_file() else program


def serve(data: Path, smoke: bool):
    import uvicorn
    import webview
    from main import app
    from updater import VERSION, updates

    config = uvicorn.Config(app, loop="asyncio", http="h11", ws="none",
                            log_config=None, access_log=False, timeout_graceful_shutdown=5)
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        # Keep a stable origin for saved widget settings. Never navigate to an existing listener.
        sock.bind(("127.0.0.1", 8765))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Не удалось запустить локальный сервер")
                time.sleep(.05)
            webview.settings["ALLOW_DOWNLOADS"] = True
            window = webview.create_window(
                f"Insignia Diagnostics   ·   {VERSION}", "http://127.0.0.1:8765/",
                width=1320, height=860, min_size=(820, 560), background_color="#0B1017",
                text_select=True,
            )
            passed = threading.Event()

            def verify_window():
                try:
                    for _ in range(120):
                        if window.evaluate_js("document.querySelectorAll('nav button').length") == 15:
                            passed.set()
                            return
                        time.sleep(.25)
                finally:
                    window.destroy()

            webview.start(verify_window if smoke else None, gui="edgechromium",
                          private_mode=False, storage_path=str(data / "WebView2"))
            if smoke and not passed.is_set():
                raise RuntimeError("Интерфейс не загрузился")
        finally:
            server.should_exit = True
            thread.join(10)
    if not smoke:
        updates.apply_on_exit()


def main() -> int:
    import ctypes
    program = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent.resolve()
    data = data_path(program, Path(os.environ["LOCALAPPDATA"]))
    smoke = "--smoke-test" in sys.argv
    try:
        # In a windowed PyInstaller build stdout/stderr normally do not exist.
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w")
        data.mkdir(parents=True, exist_ok=True)
        os.chdir(data)
        logging.basicConfig(filename=data / "desktop.log", encoding="utf-8", level=logging.WARNING)
        if smoke:
            os.environ["INSIGNIA_OFFLINE"] = "1"
        if "--version" in sys.argv:
            from updater import VERSION
            print(VERSION)
            return 0
        serve(data, smoke)
        return 0
    except Exception as exc:
        logging.exception("Desktop startup or update failed")
        if not smoke and "--version" not in sys.argv:
            ctypes.windll.user32.MessageBoxW(
                None, f"Ошибка приложения. Проверьте WebView2 и закройте другие экземпляры.\n"
                      f"{exc}\nЖурнал: {data / 'desktop.log'}", "Insignia Diagnostics", 0x10)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
