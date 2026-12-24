# -*- coding: utf-8 -*-
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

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

    def test_new_filters_base_total_and_combinations(self):
        now = datetime(2026, 12, 24, 13, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        base = arcades.list_stores(machine="maimai", page_size=1, now=now)
        self.assertEqual(base["total"], 3531)
        self.assertEqual(base["base_total"], 3531)
        self.assertEqual(base["counts"]["base_total"], 3531)
        gd2 = arcades.list_stores(machine="maimai", province="广东省", maimai_qty="2",
                                  page_size=100, now=now)
        self.assertEqual(gd2["total"], 155)
        self.assertEqual(gd2["base_total"], 3531)
        self.assertTrue(all(item["maimai_quantity"] >= 2 for item in gd2["items"]))
        gzmap = arcades.list_stores(machine="maimai", city="广州市", map_filter="map",
                                    page_size=100, now=now)
        self.assertEqual(gzmap["total"], 121)
        self.assertTrue(all(item["map_eligible"] for item in gzmap["items"]))
        gdopen = arcades.list_stores(machine="maimai", province="广东省", open_filter="open",
                                     page_size=100, now=now)
        self.assertEqual(gdopen["total"], 459)
        self.assertTrue(all(item["open_status"] == "open" for item in gdopen["items"]))
        gdclosed = arcades.list_stores(machine="maimai", province="广东省", open_filter="closed",
                                       page_size=100, now=now)
        self.assertEqual(gdclosed["total"], 17)
        self.assertTrue(all(item["open_status"] == "closed" for item in gdclosed["items"]))
        unknown = arcades.list_stores(machine="maimai", maimai_qty="unknown", now=now)
        self.assertEqual(unknown["total"], 0)
        list_only = arcades.list_stores(machine="maimai", map_filter="list", page_size=100, now=now)
        self.assertEqual(list_only["total"], 121)
        self.assertTrue(all(not item["map_eligible"] for item in list_only["items"]))
        all_base = arcades.list_stores(machine="all", page_size=1, now=now)
        self.assertEqual(all_base["base_total"], 4152)

    def test_unknown_quantity_is_not_zero_or_guessed(self):
        def store(quantity):
            return {
                "id": 1, "name": "A", "province": "广东省", "city": "广州市",
                "arcades": [{"title_name": "舞萌 DX", "machine_group": "maimai",
                             "quantity": quantity}],
            }
        known2 = store(2)
        unknown = store(None)
        known4 = store(4)
        no_maimai = {"id": 3, "name": "B", "province": "广东省", "city": "广州市",
                     "arcades": [{"title_name": "太鼓", "machine_group": "taiko", "quantity": 1}]}
        self.assertEqual(arcades.maimai_quantity(known2), 2)
        self.assertIsNone(arcades.maimai_quantity(unknown))
        self.assertTrue(arcades.maimai_quantity_info(known2)["known"])
        self.assertFalse(arcades.maimai_quantity_info(unknown)["known"])
        self.assertFalse(arcades.maimai_quantity_info(no_maimai)["has_maimai"])
        stores = [known2, unknown, known4, no_maimai]
        two = arcades.filter_stores(stores, machine="all", maimai_qty="2")
        self.assertEqual([s["id"] for s in two], [1, 1])
        self.assertEqual(arcades.filter_stores(stores, maimai_qty="unknown"),
                         [unknown])
        self.assertEqual(arcades.filter_stores(stores, maimai_qty="1"),
                         [known2, known4])
        self.assertEqual(arcades.filter_stores(stores, machine="maimai"), [known2, unknown, known4])
        multi = {"id": 9, "name": "multi", "arcades": [
            {"machine_group": "maimai", "quantity": 1},
            {"machine_group": "maimai", "quantity": 2},
        ]}
        partial = {"id": 10, "name": "partial", "arcades": [
            {"machine_group": "maimai", "quantity": 1},
            {"machine_group": "maimai", "quantity": None},
        ]}
        self.assertEqual(arcades.maimai_quantity(multi), 3)
        self.assertIsNone(arcades.maimai_quantity(partial))
        self.assertEqual(arcades.filter_stores([multi, partial], maimai_qty="2"), [multi])
        self.assertEqual(arcades.filter_stores([multi, partial], maimai_qty="unknown"), [partial])

    def test_opening_status_cross_midnight_and_unknown(self):
        days = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
        store = {"opening_hours": [
            {"day": day, "open": "10:00", "close": "+1 02:00"}
            for day in days
        ]}
        tz = ZoneInfo("Asia/Shanghai")
        self.assertEqual(arcades.opening_status(store, datetime(2026, 12, 24, 1, 0, tzinfo=tz))["status"], "open")
        self.assertEqual(arcades.opening_status(store, datetime(2026, 12, 24, 3, 0, tzinfo=tz))["status"], "closed")
        self.assertEqual(arcades.opening_status(store, datetime(2026, 12, 24, 9, 0, tzinfo=tz))["status"], "closed")
        self.assertEqual(arcades.opening_status(store, datetime(2026, 12, 24, 10, 0, tzinfo=tz))["status"], "open")
        self.assertEqual(arcades.opening_status(store, datetime(2026, 12, 24, 1, 59, tzinfo=tz))["status"], "open")
        self.assertEqual(arcades.opening_status(store, datetime(2026, 12, 24, 2, 0, tzinfo=tz))["status"], "closed")
        # Same instant written in UTC is converted to Beijing time.
        self.assertEqual(arcades.opening_status(store, datetime(2026, 12, 23, 17, 0, tzinfo=ZoneInfo("UTC")))["status"], "open")
        self.assertEqual(arcades.opening_status({"opening_hours": []}, datetime(2026, 12, 24, 13, 0, tzinfo=tz))["status"], "unknown")
        bad = {"opening_hours": [
            {"day": day, "open": "10:00", "close": "bad" if day == "thu" else "22:00"}
            for day in days
        ]}
        self.assertEqual(arcades.opening_status(bad, datetime(2026, 12, 24, 13, 0, tzinfo=tz))["status"], "unknown")
        self.assertEqual(arcades.opening_status(bad, datetime(2026, 12, 23, 23, 0, tzinfo=tz))["status"], "closed")

    def test_sort_and_map_city_filters(self):
        now = datetime(2026, 12, 24, 13, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        top = arcades.list_stores(machine="maimai", sort="maimai_desc", page_size=10, now=now)["items"]
        quantities = [item["maimai_quantity"] for item in top if item["maimai_quantity_known"]]
        self.assertEqual(quantities, sorted(quantities, reverse=True))
        city_map = arcades.map_payload(machine="maimai", city="广州市", map_filter="map", now=now)
        self.assertEqual(city_map["scope"], "stores")
        self.assertEqual(city_map["map_filter"], "map")
        self.assertEqual(city_map["total"], city_map["map_eligible"])
        list_map = arcades.map_payload(machine="maimai", map_filter="list", now=now)
        self.assertEqual(list_map["items"], [])
        self.assertEqual(list_map["map_eligible"], 0)
        self.assertEqual(list_map["total"], 121)
        self.assertIn("仅列表", list_map["note"])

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
