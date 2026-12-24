# -*- coding: utf-8 -*-
import http.client
import json
import threading
import unittest
import urllib.parse
from unittest import mock

from web import api_server


class ArcadeApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = api_server.LensHTTPServer(("127.0.0.1", 0), api_server.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(3)

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, headers={"Accept": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        conn.close()
        return response.status, payload

    def get_text(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path)
        response = conn.getresponse()
        text = response.read().decode("utf-8")
        conn.close()
        return response.status, text

    def test_meta_list_map_detail_routes(self):
        status, meta = self.get("/api/arcades/meta")
        self.assertEqual(status, 200)
        self.assertEqual(meta["counts"]["stores"], 4152)
        self.assertEqual(meta["counts"]["maimai"], 3531)
        status, listing = self.get("/api/arcades?machine=maimai&page_size=2")
        self.assertEqual(status, 200)
        self.assertEqual(listing["total"], 3531)
        self.assertEqual(len(listing["items"]), 2)
        self.assertTrue(listing["items"][0]["maimai"])
        query = urllib.parse.urlencode({
            "machine": "maimai", "province": "广东省", "maimai_qty": "2",
            "sort": "maimai_desc", "page_size": "2",
        })
        status, filtered = self.get("/api/arcades?" + query)
        self.assertEqual(status, 200)
        self.assertEqual(filtered["total"], 155)
        self.assertEqual(filtered["base_total"], 3531)
        self.assertEqual(filtered["counts"]["base_total"], 3531)
        status, clusters = self.get("/api/arcades/map?machine=maimai")
        self.assertEqual(status, 200)
        self.assertEqual(clusters["map_eligible"], 3410)
        status, list_map = self.get("/api/arcades/map?machine=maimai&map_filter=list")
        self.assertEqual(status, 200)
        self.assertEqual(list_map["map_eligible"], 0)
        self.assertEqual(list_map["items"], [])
        self.assertIn("仅列表", list_map["note"])
        store_id = listing["items"][0]["id"]
        status, detail = self.get("/api/arcades/%s" % store_id)
        self.assertEqual(status, 200)
        self.assertEqual(detail["store"]["id"], store_id)
        self.assertEqual(detail["license"], "MPL-2.0")
        status, manifest = self.get("/api/arcades/manifest")
        self.assertEqual(status, 200)
        self.assertEqual(manifest["counts"]["maimai"], 3531)
        status, upstream = self.get("/api/arcades/source-manifest")
        self.assertEqual(status, 200)
        self.assertEqual(upstream["files"]["arcades.jsonl"]["rows"], 7543)

    def test_status_route_uses_proxy_payload(self):
        fake = {"ok": True, "available": True, "source": {"name": "isMaiDown by Chongxi"},
                "fetched_at": "now", "data": {"verdict_text": "一切正常"}, "cached": False}
        with mock.patch.object(api_server.arcades, "status", return_value=fake):
            status, payload = self.get("/api/arcades/status")
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["verdict_text"], "一切正常")

    def test_license_and_source_routes(self):
        status, text = self.get_text("/api/arcades/license")
        self.assertEqual(status, 200)
        self.assertIn("Mozilla Public License Version 2.0", text)
        status, text = self.get_text("/api/arcades/source")
        self.assertEqual(status, 200)
        self.assertIn("Arcadegent", text)


if __name__ == "__main__":
    unittest.main()
