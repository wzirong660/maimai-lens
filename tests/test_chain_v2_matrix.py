# -*- coding: utf-8 -*-
"""Generic V2 matrix: targets 8/11/13/14.9 x abilities 7/9/12/14 x modes x stamina."""
import unittest

from web import api_server
from maimai_lens import chain_v2, player


class ChainV2MatrixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = api_server._rows()
        cls.stats = api_server._chart_stats()
        cls.index = api_server._segment_index()
        cls.base = chain_v2.build_player_profile(
            "13991443", player.load_raw("13991443"), cls.rows, cls.stats, "standard")
        cls.targets = {
            8.0: "11323-4",
            11.0: "311-5",
            13.0: "11557-5",
            14.9: "11662-5",
        }
        cls.scopes = {
            level: api_server._api_scope({"chart_id": [cid], "region": ["cn"]})
            for level, cid in cls.targets.items()
        }

    def test_target_ability_mode_stamina_matrix(self):
        distributions = set()
        cases = 0
        for ability in (7.0, 9.0, 12.0, 14.0):
            profile = dict(self.base)
            profile.update({
                "b50_min": ability, "b50_max": ability,
                "stable_level": ability, "stable_level_any": ability,
                "stable_count": 10, "stable_basis": ">=3",
            })
            for target_level, (target, scoped, _) in self.scopes.items():
                band = chain_v2.ability_band(profile, target_level)
                suggestion = round(float(band["comfort_high"]), 1)
                for mode in ("auto", "suggest", "lock"):
                    for today in ("light", "standard", "heavy"):
                        cases += 1
                        with self.subTest(ability=ability, target=target_level,
                                          mode=mode, stamina=today):
                            out = chain_v2.build_multichain_v2(
                                scoped, target, self.index, profile, steps=10,
                                min_level=0.0 if mode == "auto" else suggestion,
                                min_level_explicit=mode != "auto",
                                lock_min_level=mode == "lock",
                                today=today, stats=self.stats,
                            )
                            self.assertGreaterEqual(out["chain_count"], 1)
                            self.assertEqual(out["min_level_mode"],
                                             {"auto": "ability", "suggest": "suggested",
                                              "lock": "locked"}[mode])
                            top = out["chains"][0]
                            distributions.add((top["comfort_count"], top["challenge_count"]))
                            for chain in out["chains"]:
                                self.assertEqual(chain["path"][-1]["level_num"], target_level)
                                self.assertEqual(chain["comfort_count"] + chain["challenge_count"],
                                                 chain["steps"])
                                self.assertGreaterEqual(chain["challenge_count"], 1)
                                for step in chain["path"]:
                                    self.assertGreaterEqual(step["level_num"], band["comfort_low"] - 1e-9)
                                    if mode == "lock":
                                        self.assertGreaterEqual(step["level_num"], suggestion - 1e-9)
                                    if not step.get("is_target"):
                                        current = step.get("current_achievement")
                                        self.assertFalse(current is not None and current >= 100.5)
                            if mode == "lock":
                                self.assertFalse(any(c.get("suggestion_fallback") for c in out["chains"]))
        self.assertGreater(cases, 100)
        self.assertGreater(len(distributions), 1)
        self.assertTrue(any(dist != (6, 4) for dist in distributions))


if __name__ == "__main__":
    unittest.main()
