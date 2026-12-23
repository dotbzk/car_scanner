from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import updater
from run import dispatch


class TestUpdate(unittest.TestCase):
    def setUp(self):
        self.binary = b"fixture"
        self.asset = dict(name="Insignia.exe", size=len(self.binary), id=123,
                          state="uploaded", digest="sha256:" + sha256(self.binary).hexdigest())
        self.release = dict(tag_name="v1.10.0", draft=False, prerelease=False, assets=[self.asset])
        self.client = updater.Updates()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.client.folder = Path(temp.name)
        self.next = self.client.folder / "next.exe"
        self.enterContext(patch.object(updater, "VERSION", "1.9.9"))
        self.mock = self.enterContext(patch.object(updater, "request", side_effect=self.request))

    def request(self, endpoint):
        return BytesIO(json.dumps(self.release).encode() if endpoint == "latest" else self.binary)

    def test_check_then_download(self):
        self.client.worker(False)
        self.assertEqual(self.client.state["status"], "available")
        self.assertFalse(self.next.exists())
        self.client.worker(True)
        self.assertEqual(self.client.state["status"], "ready")
        self.assertEqual(self.next.read_bytes(), self.binary)
        self.mock.assert_called_with("assets/123")

    def test_integrity(self):
        self.asset["digest"] = "sha256:" + "0"*64
        self.client.worker(True)
        self.assertEqual(self.client.state["status"], "failed")
        self.assertEqual(list(self.client.folder.iterdir()), [])

    def test_no_downgrade(self):
        for tag in ("v1.8.0", "v1.9.9"):
            self.release["tag_name"] = tag
            self.client.worker(True)
            self.assertEqual(self.client.state["status"], "current")
            self.assertFalse(self.next.exists())

    def test_reject_invalid(self):
        self.release["prerelease"] = True
        self.client.worker(True)
        self.assertFalse(self.next.exists())
        self.release["prerelease"] = False
        self.asset["digest"] = None
        self.client.worker(True)
        self.assertFalse(self.next.exists())

    def test_offline(self):
        self.mock.side_effect = TimeoutError()
        self.client.worker(False)
        self.assertEqual(self.client.state["status"], "offline")

    def test_api(self):
        self.assertEqual(dispatch("/api/update")[0],200)
        self.assertEqual(dispatch("/api/update",{"action":"other"})[0],422)

    def test_installed_downloads_setup_and_runs_only_on_close(self):
        self.client.installed = True
        self.asset["name"] = "Insignia-Diagnostics-Setup-1.10.0.exe"
        with patch("updater.subprocess.Popen") as launch:
            self.client.worker(True)
            self.assertEqual(self.client.state["status"], "ready")
            launch.assert_not_called()
            self.assertFalse(self.next.exists())
            self.client.apply_on_exit()
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][0], str(self.client.folder / "setup.exe"))

    def test_changed_setup_is_not_started(self):
        self.client.installed = True
        self.asset["name"] = "Insignia-Diagnostics-Setup-1.10.0.exe"
        self.client.worker(True)
        (self.client.folder / "setup.exe").write_bytes(b"bad")
        with patch("updater.subprocess.Popen") as launch:
            with self.assertRaises(ValueError):
                self.client.apply_on_exit()
            launch.assert_not_called()

    def test_installed_does_not_apply_portable_patch(self):
        self.client.installed = True
        self.client.worker(True)
        self.assertEqual(self.client.state["status"], "failed")
        self.assertFalse(self.next.exists())

    def test_data_directory(self):
        from desktop import data_path
        program = self.client.folder / "program"
        program.mkdir()
        local = self.client.folder / "local"
        self.assertEqual(data_path(program, local), program)
        (program / "installed.ini").touch()
        self.assertEqual(data_path(program, local), local / "Insignia Diagnostics")
