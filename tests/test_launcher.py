import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from dungeon.campaigns import Manager
from dungeon.store import Store
import launch


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def test_companion_update_reuses_model(self):
        bundled=self.directory / "bundled.py";bundled.write_bytes(b"new")
        installed=self.directory / "intel_image_server.py";installed.write_bytes(b"old")
        marker=self.directory / "model-ready.txt";marker.write_text("OpenVINO/LCM_Dreamshaper_v7-fp16-ov")
        model=self.directory / "model.bin";model.write_bytes(b"weights")
        self.assertTrue(launch.update_intel_script(bundled,installed,marker))
        self.assertEqual(installed.read_bytes(),b"new")
        self.assertEqual(model.read_bytes(),b"weights")
        self.assertFalse(launch.update_intel_script(bundled,installed,marker))
        marker.write_text("another model");bundled.write_bytes(b"different")
        self.assertFalse(launch.update_intel_script(bundled,installed,marker))

    def test_lock(self):
        path = self.directory / "lock"
        first = launch.acquire_lock(path)
        self.assertIsNotNone(first)
        self.assertIsNone(launch.acquire_lock(path))
        first.close()
        second = launch.acquire_lock(path)
        self.assertIsNotNone(second)
        second.close()

    def test_port_fallback_and_health(self):
        reserved = socket.socket()
        reserved.bind(("127.0.0.1", 0))
        reserved.listen()
        self.addCleanup(reserved.close)
        requested = reserved.getsockname()[1]
        token = "a" * 32
        server = launch.bind_server(Manager(Store(self.directory / "db.sqlite3")), requested, token)
        self.addCleanup(server.server_close)
        self.assertNotEqual(server.server_address[1], requested)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        metadata = self.directory / "launcher.json"
        info = {"port": server.server_address[1], "token": token}
        metadata.write_text(json.dumps(info))
        self.assertEqual(launch.active_url(metadata), f"http://127.0.0.1:{info['port']}")
        metadata.write_text(json.dumps({**info, "token": "b" * 32}))
        self.assertIsNone(launch.active_url(metadata))
        metadata.write_text(json.dumps({"port": "malicious.example", "token": token}))
        self.assertIsNone(launch.active_url(metadata))

    @patch("launch.subprocess.Popen")
    @patch("launch.ollama.request", return_value={"version": "fixture"})
    def test_skip_ollama_if_running(self, request, popen):
        launch.maybe_start_ollama()
        popen.assert_not_called()

    @patch("launch.subprocess.Popen")
    @patch("launch.shutil.which", return_value="/fixture/ollama")
    @patch("launch.ollama.request", side_effect=OSError("unavailable"))
    def test_start_local_service(self, request, which, popen):
        launch.maybe_start_ollama()
        self.assertEqual(popen.call_args.args[0], ["/fixture/ollama", "serve"])
        self.assertNotIn("shell", popen.call_args.kwargs)

    @patch("launch.webbrowser.open_new_tab")
    def test_no_browser(self, browser):
        launch.open_browser("http://127.0.0.1:8766", True)
        browser.assert_not_called()


if __name__ == "__main__":
    unittest.main()
