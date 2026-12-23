"""GitHub Releases client. Use Setup for installed copies and the standalone binary for portable ones."""
import hashlib
import json
import os
import re
import sys
import subprocess
import tempfile
import threading
from http.client import HTTPException
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

VERSION = Path(__file__).with_name("VERSION").read_text().strip()
BASE = "https://api.github.com/repos/dotbzk/car_scanner/releases"
ASSET = "Insignia.exe"
LIMIT = 750 * 1024 * 1024


def version(text: str) -> tuple[int, ...]:
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}", text):
        raise ValueError("Некорректная версия")
    return tuple(map(int, text.split(".")))


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("Небезопасный адрес")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(endpoint: str):
    binary = endpoint != "latest"
    req = Request(f"{BASE}/{endpoint}", headers={
        "User-Agent": "Insignia-Updater",
        "Accept": "application/octet-stream" if binary else "application/vnd.github+json",
    })
    token = os.environ.get("INSIGNIA_GITHUB_TOKEN")
    if token:
        req.add_unredirected_header("Authorization", "Bearer " + token)
    return build_opener(SecureRedirect()).open(req, timeout=30 if binary else 6)


def latest(installed=False):
    with request("latest") as response:
        release = json.loads(response.read(1024 * 1024))
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not tag.startswith("v"):
        raise ValueError("Нет стабильного выпуска")
    if version(tag[1:]) <= version(VERSION):
        return None
    name = f"Insignia-Diagnostics-Setup-{tag[1:]}.exe" if installed else ASSET
    asset = next(a for a in release["assets"] if a["name"] == name)
    if (asset["state"] != "uploaded" or not isinstance(asset["id"], int)
            or not 0 < asset["size"] <= LIMIT
            or not re.fullmatch("sha256:[0-9a-f]{64}", asset["digest"])):
        raise ValueError("Неполный выпуск")
    return tag[1:], asset


def stage(folder: Path, asset: dict, filename="next.exe"):
    folder.mkdir(exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
        path = Path(out.name)
    try:
        with request(f"assets/{asset['id']}") as response, path.open("wb") as stream:
            while chunk := response.read(1024 * 256):
                size += len(chunk)
                if size > asset["size"]:
                    raise ValueError("Превышен размер файла")
                stream.write(chunk)
                digest.update(chunk)
        if size != asset["size"] or "sha256:" + digest.hexdigest() != asset["digest"]:
            raise ValueError("Проверка SHA-256 не пройдена")
        path.replace(folder / filename)
    finally:
        path.unlink(missing_ok=True)


class Updates:
    def __init__(self):
        self.installed = bool(getattr(sys, "frozen", False) and
                              (Path(sys.executable).parent / "installed.ini").is_file())
        self.pending = None
        self.lock = threading.Lock()
        self.folder = Path.cwd() / "updates"
        self.enabled = sys.platform == "win32" and os.getenv("INSIGNIA_OFFLINE") != "1"
        self.state = dict(current=VERSION, status="idle" if self.enabled else "disabled")

    def start(self, install=False):
        with self.lock:
            if not self.enabled or self.state["status"] in ("checking", "loading", "ready"):
                return self.state
            self.state = dict(current=VERSION, status="checking")
            threading.Thread(target=self.worker, args=(install,), daemon=True).start()
            return self.state

    def worker(self, install):
        try:
            result = latest(self.installed)
            if result is None:
                self.state = dict(current=VERSION, status="current")
                return
            new, asset = result
            if install:
                self.state = dict(current=VERSION, status="loading", latest=new)
                filename = "setup.exe" if self.installed else "next.exe"
                stage(self.folder, asset, filename)
                if self.installed:
                    self.pending = asset["digest"]
            self.state = dict(current=VERSION, status="ready" if install else "available", latest=new)
        except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError, StopIteration):
            self.state = dict(current=VERSION, status="failed" if install else "offline")


    def apply_on_exit(self):
        if not self.installed or not self.pending or self.state["status"] != "ready":
            return
        installer = self.folder / "setup.exe"
        with installer.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if "sha256:" + actual != self.pending:
            raise ValueError("Не удалось подтвердить целостность установщика")
        subprocess.Popen([str(installer), "/SILENT", "/NORESTART", "/SP-",
                          "/UPDATE", "/LOG=" + str(self.folder / "setup.log")],
                         cwd=self.folder)


updates = Updates()
