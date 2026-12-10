"""The Update button's parts: checking, downloading safely and swapping the exe (no Windows needed)."""
import hashlib
import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error

from helpers import ROOT  # noqa: F401
from clearterm import update

NEW_EXE = b"MZ" + b"new clearterm " * 50000
OLD_EXE = b"MZ" + b"old clearterm " * 40000


def info_for(data, **extra):
    d = {"version": "2.3.0", "build": "abcdef1234", "date": "10 Dec 2026", "size": len(data),
         "sha256": hashlib.sha256(data).hexdigest()}
    d.update(extra)
    return d


class Server:
    """Serves FILES (path -> bytes) on localhost."""

    def __init__(self, files):
        files_ = files

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = files_.get(self.path)
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_port
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.exe = os.path.join(self.dir, "ClearTerm.exe")
        with open(self.exe, "wb") as f:
            f.write(OLD_EXE)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def serve(self, files):
        s = Server(files)
        self.addCleanup(s.close)
        return s.url

    def test_check_says_newer_only_when_the_fingerprint_differs(self):
        url = self.serve({"/v.json": json.dumps(info_for(NEW_EXE)).encode(),
                          "/same.json": json.dumps(info_for(OLD_EXE)).encode()})
        newer, info = update.check(self.exe, url + "/v.json")
        self.assertTrue(newer)
        self.assertEqual(update.describe(info), "2.3.0 (build abcdef1, 10 Dec 2026)")
        self.assertFalse(update.check(self.exe, url + "/same.json")[0])
        # running from the source: never offers an update
        self.assertFalse(update.check(None, url + "/v.json")[0])

    def test_download_checks_and_keeps_the_old_exe(self):
        url = self.serve({"/ClearTerm.exe": NEW_EXE})
        seen = []
        new = update.download(info_for(NEW_EXE), self.exe, url + "/ClearTerm.exe", progress=seen.append)
        self.assertEqual(os.path.basename(new), update.NEW_NAME)
        with open(new, "rb") as f:
            self.assertEqual(f.read(), NEW_EXE)
        with open(self.exe, "rb") as f:
            self.assertEqual(f.read(), OLD_EXE)
        self.assertAlmostEqual(seen[-1], 1.0)

    def test_bad_downloads_leave_nothing_behind(self):
        url = self.serve({"/ClearTerm.exe": NEW_EXE, "/page": b"<html>blocked by the proxy</html>"})
        cases = [(info_for(NEW_EXE, sha256="0" * 64), "/ClearTerm.exe", "didn't match"),
                 (info_for(NEW_EXE, size=len(NEW_EXE) + 1), "/ClearTerm.exe", "didn't match"),
                 (info_for(NEW_EXE), "/page", "wasn't a Windows program")]
        for info, path, words in cases:
            with self.assertRaises(update.UpdateError) as cm:
                update.download(info, self.exe, url + path)
            self.assertIn(words, str(cm.exception))
            self.assertEqual(sorted(os.listdir(self.dir)), ["ClearTerm.exe"])
            with open(self.exe, "rb") as f:
                self.assertEqual(f.read(), OLD_EXE)

    def test_offline_gives_a_friendly_message(self):
        with self.assertRaises(Exception) as cm:
            update.check(self.exe, "http://127.0.0.1:9/v.json", timeout=2)
        self.assertIn("Couldn't reach GitHub", update.friendly(cm.exception))
        url = self.serve({})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            update.check(self.exe, url + "/missing.json")
        self.assertIn("doesn't have version details", update.friendly(cm.exception))
        self.assertIn("own folder", update.friendly(PermissionError("denied")))
        with self.assertRaises(update.UpdateError):
            update.fetch_info(self.serve({"/v.json": b'{"version": "2.3.0"}'}) + "/v.json")

    def test_finish_update_replaces_and_restarts(self):
        new = os.path.join(self.dir, update.NEW_NAME)
        with open(new, "wb") as f:
            f.write(NEW_EXE)
        started = []
        ok = update.finish_update(self.exe, ["--attach", "Trade"], me=new, popen=lambda a, **k: started.append(a))
        self.assertTrue(ok)
        with open(self.exe, "rb") as f:
            self.assertEqual(f.read(), NEW_EXE)
        self.assertEqual(started, [[self.exe, "--updated", "--attach", "Trade"]])
        self.assertTrue(update.cleanup(self.exe, tries=1))
        self.assertEqual(os.listdir(self.dir), ["ClearTerm.exe"])

    def test_finish_update_waits_for_the_old_one_then_gives_up_safely(self):
        new = os.path.join(self.dir, update.NEW_NAME)
        with open(new, "wb") as f:
            f.write(NEW_EXE)
        real = os.replace
        calls = []

        def busy_replace(a, b):
            calls.append(b)
            if len(calls) < 3:
                raise PermissionError("in use")
            return real(a, b)

        started = []
        update.os.replace = busy_replace
        try:
            self.assertTrue(update.finish_update(self.exe, me=new, popen=lambda a, **k: started.append(a),
                                                 sleep=lambda s: None))
            self.assertEqual(len(calls), 3)

            # still in use after the wait: the old exe is started untouched and the temporary copy removed
            with open(self.exe, "wb") as f:
                f.write(OLD_EXE)
            update.os.replace = lambda a, b: (_ for _ in ()).throw(PermissionError("in use"))
            started.clear()
            self.assertFalse(update.finish_update(self.exe, me=new, wait=0, popen=lambda a, **k: started.append(a),
                                                  sleep=lambda s: None))
        finally:
            update.os.replace = real
        with open(self.exe, "rb") as f:
            self.assertEqual(f.read(), OLD_EXE)
        self.assertEqual(started, [[self.exe, "--update-failed"]])
        self.assertFalse(os.path.exists(self.exe + ".swap"))

    def test_start_swap_runs_the_new_copy(self):
        got = []
        update.start_swap("C:\\x\\ClearTerm-update.exe", "C:\\x\\ClearTerm.exe", ["--attach", "Trade"],
                          popen=lambda a, **k: got.append(a))
        self.assertEqual(got, [["C:\\x\\ClearTerm-update.exe", "--finish-update", "C:\\x\\ClearTerm.exe",
                                "--attach", "Trade"]])


if __name__ == "__main__":
    unittest.main()
