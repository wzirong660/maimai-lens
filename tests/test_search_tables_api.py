# -*- coding: utf-8 -*-
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from web import api_server


class SearchTablesApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.sessions_path = Path(cls.tmp.name) / "sessions.json"
        cls.patch_sessions = mock.patch.object(api_server, "SESSIONS_PATH", cls.sessions_path)
        cls.patch_sessions.start()
        cls.sid = api_server._new_session("11753521")
        cls.server = api_server.LensHTTPServer(("127.0.0.1", 0), api_server.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(3)
        cls.patch_sessions.stop()
        cls.tmp.cleanup()

    def get(self, path, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        headers = {"Accept": "application/json"}
        if cookie:
            headers["Cookie"] = "ml_sid=" + cookie
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        conn.close()
        return response.status, payload

    def test_search_filters_and_missing_features(self):
        status, data = self.get("/api/charts?q=%E9%AD%94%E6%B3%95%E4%BB%95%E6%8E%9B%E3%81%91")
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["missing"], 1)
        self.assertTrue(data["items"][0]["missing_features"])
        self.assertIsNone(data["items"][0]["bpm"])
        status, data = self.get("/api/charts?artist=igel")
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 1)
        status, data = self.get("/api/charts?version=maimai%20DX%20PLUS&page_size=2")
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 205)
        self.assertEqual(len(data["items"]), 2)
        status, data = self.get("/api/charts?bpm_min=180&bpm_max=200")
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 1693)

    def test_tables_progress_and_unbound(self):
        status, data = self.get("/api/tables")
        self.assertEqual(status, 404)
        self.assertIn("未绑定", data["error"])
        status, data = self.get("/api/tables?status=complete&page_size=2", cookie=self.sid)
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 1552)
        self.assertEqual(data["summary"]["coverage"]["complete"], 1552)
        self.assertEqual(data["summary"]["coverage"]["raw_scores"], 1613)
        self.assertTrue(all(row["status"] == "complete" for row in data["items"]))
        self.assertIn("meta", data)
        status, data = self.get("/api/tables?status=unplayed&page_size=1", cookie=self.sid)
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 4070)
        status, data = self.get("/api/tables?status=complete&combo=1&page_size=1", cookie=self.sid)
        self.assertEqual(status, 200)
        # The only accepted AT-LEAST combo values are fc/ap; any other value is empty.
        self.assertEqual(data["total"], 0)
        status, data = self.get("/api/tables?status=complete&combo=AP&page_size=2", cookie=self.sid)
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 50)
        status, data = self.get("/api/progress", cookie=self.sid)
        self.assertEqual(status, 200)
        self.assertEqual(data["progress"]["fc"]["all"], {"FC": 257, "FC+": 123, "AP": 50, "AP+": 11})
        self.assertEqual(data["progress"]["coverage"]["cn_library"], 5645)
        self.assertEqual(data["progress"]["fc"]["all"], data["progress"]["fc"]["all"])
        status, data = self.get("/api/charts?artist=igel&region=jp")
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 0)


if __name__ == "__main__":
    unittest.main()
