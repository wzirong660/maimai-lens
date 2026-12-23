# -*- coding: utf-8 -*-
import unittest
from unittest import mock

from maimai_lens import arcades


class ArcadeDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        arcades.clear_caches()
        cls.meta = arcades.meta()

    def test_snapshot_counts_and_license(self):
        m = self.meta
        self.assertEqual(m["license"], "MPL-2.0")
        self.assertEqual(m["counts"]["stores"], 4152)
        self.assertEqual(m["counts"]["maimai"], 3531)
        self.assertEqual(m["counts"]["gcj02"], 4004)
        self.assertEqual(m["counts"]["maimai_gcj02"], 3410)
        self.assertEqual(m["source"]["upstream_snapshot"], "2026-11-29T08:13:27Z")
        self.assertTrue(m["map_note"])
        self.assertTrue(any(x["key"] == "maimai" and x["count"] == 3531 for x in m["machines"]))
        self.assertGreaterEqual(len(m["provinces"]), 31)
        self.assertGreaterEqual(len(m["cities"]), 300)
        data_dir = arcades.DEFAULT_DIR
        self.assertTrue((data_dir / "LICENSE").is_file())
        self.assertTrue((data_dir / "manifest.json").is_file())
        self.assertTrue((data_dir / "arcadegent-manifest.json").is_file())
        self.assertTrue((data_dir / "SOURCE_README.md").is_file())
        self.assertLess((data_dir / "arcades-cn.jsonl.gz").stat().st_size, 900_000)
        self.assertIn("Mozilla Public License Version 2.0", arcades.license_text())
        self.assertEqual(arcades.source_manifest().get("files", {}).get("arcades.jsonl", {}).get("rows"), 7543)
        self.assertIn("Arcadegent", arcades.manifest_text())

    def test_list_filter_search_pagination_and_privacy(self):
        page = arcades.list_stores(machine="maimai", page_size=10)
        self.assertEqual(page["total"], 3531)
        self.assertEqual(len(page["items"]), 10)
        self.assertTrue(all(item["maimai"] for item in page["items"]))
        gd = arcades.list_stores(machine="maimai", province="广东省", page_size=100)
        self.assertEqual(gd["total"], 489)
        self.assertTrue(all(item["province"] == "广东省" for item in gd["items"]))
        city = arcades.list_stores(machine="maimai", city="上海市", q="南京西路")
        self.assertGreaterEqual(city["total"], 1)
        self.assertTrue(any("南京西路" in (item["address"] or "") for item in city["items"]))
        taiko = arcades.list_stores(machine="taiko", page_size=1)
        self.assertEqual(taiko["total"], 1461)
        all_machines = arcades.list_stores(machine="all", page_size=1)
        self.assertEqual(all_machines["total"], 4152)
        detail = arcades.detail(page["items"][0]["id"])
        self.assertTrue(detail["arcades"])
        for machine in detail["arcades"]:
            self.assertNotIn("comment", machine)
        self.assertNotIn("comment", detail)

    def test_map_only_overlays_gcj02(self):
        clusters = arcades.map_payload(machine="maimai")
        self.assertEqual(clusters["scope"], "cities")
        self.assertEqual(clusters["map_eligible"], 3410)
        self.assertTrue(clusters["items"])
        self.assertTrue(all(c["city"] for c in clusters["items"]))
        self.assertGreaterEqual(len(clusters["items"]), 250)
        taiwan = arcades.map_payload(machine="maimai", province="台湾省")
        self.assertNotIn("台北市", {c["city"] for c in taiwan["items"]})
        stores = arcades.map_payload(machine="maimai", city="上海市")
        self.assertEqual(stores["scope"], "stores")
        self.assertEqual(stores["total"], 108)
        self.assertEqual(stores["map_eligible"], 106)
        self.assertTrue(all(p["id"] for p in stores["items"]))

    def test_status_proxy_cache_and_failure(self):
        arcades.clear_caches()
        fake = {"version": "test", "timestamp": "2026-12-24T05:00:00+08:00",
                "verdict": "normal", "verdict_text": "一切正常", "summary": "ok",
                "services": [{"key": "net", "name": "NET", "state": "normal", "state_text": "正常", "latency": 10}],
                "reports": {"anomaly_count": 0, "normal_count": 2}}
        with mock.patch.object(arcades, "_fetch_status", return_value=fake):
            first = arcades.status()
            second = arcades.status()
        self.assertTrue(first["ok"])
        self.assertEqual(first["data"]["verdict_text"], "一切正常")
        self.assertEqual(first["source"]["name"], "isMaiDown by Chongxi")
        self.assertTrue(second["cached"])
        with mock.patch.object(arcades, "_fetch_status", side_effect=TimeoutError("offline")):
            arcades.clear_caches()
            failed = arcades.status()
        self.assertFalse(failed["ok"])
        self.assertFalse(failed["available"])
        self.assertIn("暂不可用", failed["error"])


if __name__ == "__main__":
    unittest.main()
