from collections import Counter
from dataclasses import replace
from itertools import combinations
import json
import math
import unittest
from unittest.mock import patch
import numpy as np
from pokerai.holdem.cards import card, show
from pokerai.holdem.neural import NeuralPolicy
from pokerai.web.analysis import AnalysisService, AssumedOpponent, build_observation, evaluate_actions
from pokerai.web.ranges import hand_class, sampled_range


def spot(**changes):
    payload = {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "position": "IP",
               "pot_bb": 8, "hero_stack_bb": 97, "opponent_stack_bb": 95,
               "to_call_bb": 2, "hero_commit_bb": 0, "opponent": "unknown", "samples": 8,
               "depth": 1, "seed": 7, "mode": "neural"}
    return {**payload, **changes}


class RangeDescriptionTests(unittest.TestCase):
    def test_classification_and_matrix_orientation(self):
        for cards, expected in ((["Ac", "Ad"], "AA"), (["Kc", "Ac"], "AKs"), (["Kh", "Ac"], "AKo")):
            self.assertEqual(hand_class(tuple(map(card, cards))), expected)
        obs = build_observation(spot())
        view = sampled_range(obs, [(card("Ac"), card("Kc"))], 26)
        self.assertEqual(len(view["cells"]), 169)
        self.assertEqual(len({cell["hand"] for cell in view["cells"]}), 169)
        for index, expected in ((0, "AA"), (1, "AKs"), (13, "AKo"), (168, "22")):
            self.assertEqual(view["cells"][index]["hand"], expected)

    def test_available_combinations_and_mass_accounting_for_every_street(self):
        for board in ([], ["Qs", "Jh", "2d"], ["Qs", "Jh", "2d", "9c"], ["Qs", "Jh", "2d", "9c", "4h"]):
            setup = dict(board=board)
            if not board:
                setup.update(pot_bb=1.5, hero_commit_bb=0.5, to_call_bb=0.5,
                             hero_stack_bb=99.5, opponent_stack_bb=99)
            obs = build_observation(spot(**setup))
            known = set((*obs.hole, *obs.board))
            holes = list(combinations([c for c in range(52) if c not in known], 2))
            view = sampled_range(obs, holes, 26)
            expected = math.comb(52 - len(known), 2)
            self.assertEqual(view["available_combos"], expected)
            self.assertEqual(sum(c["total_combos"] for c in view["cells"]), 1326)
            self.assertEqual(sum(c["available_combos"] for c in view["cells"]), expected)
            self.assertEqual(sum(c["sample_count"] for c in view["cells"]), len(holes))
            self.assertAlmostEqual(sum(c["sample_weight"] for c in view["cells"]), 1)
            self.assertEqual(view["unique_combos"], expected)
            for cell in view["cells"]:
                self.assertEqual(cell["blocked_combos"] + cell["available_combos"], cell["total_combos"])
                self.assertEqual(len(cell["sampled_combos"]), cell["available_combos"])
                self.assertEqual(sum(combo["count"] for combo in cell["sampled_combos"]), cell["sample_count"])

    def test_duplicates_blocked_cells_and_hidden_deal_independence(self):
        obs = build_observation(spot(board=["Ah", "Ad", "2d"]))
        holes = [(card("Ac"), card("Kc")), (card("Kc"), card("Ac")), (card("7s"), card("3c"))]
        view = sampled_range(obs, holes, 26)
        cells = {c["hand"]: c for c in view["cells"]}
        self.assertEqual(cells["AA"]["available_combos"], 0)
        self.assertEqual(cells["AKs"]["available_combos"], 1)
        self.assertEqual(cells["AKs"]["sample_count"], 2)
        self.assertEqual(len(cells["AKs"]["sampled_combos"]), 1)
        self.assertAlmostEqual(cells["AKs"]["sample_weight"], 2 / 3)
        self.assertEqual(view, sampled_range(replace(obs, opponent_hole=(card("8c"), card("8d"))), holes, 26))
        self.assertEqual(cells["QQ"]["sample_weight"], 0)
        self.assertGreater(cells["QQ"]["available_combos"], 0)

    def test_invalid_samples_are_rejected(self):
        obs = build_observation(spot())
        for holes in ([], [(card("As"), card("Ac"))], [(1, 1)], [(1, 52)], [(1,) ]):
            with self.subTest(holes=holes), self.assertRaises(ValueError):
                sampled_range(obs, holes, 26)


class RangeAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = AnalysisService()

    def test_histogram_matches_actual_rollout_samples_and_preserves_values(self):
        obs = build_observation(spot())
        model = AssumedOpponent("overfolder")
        prior = NeuralPolicy(self.service.network, model)
        captured = []
        original = model.sample_holes
        def record(*args):
            holes = original(*args)
            captured.extend(holes)
            return holes
        with patch.object(model, "sample_holes", side_effect=record):
            estimates, equity, view = evaluate_actions(obs, prior, model, 8, 26, include_range=True)
        self.assertEqual((estimates, equity), evaluate_actions(obs, prior, model, 8, 26))
        expected = Counter(tuple(sorted(map(show, hole))) for hole in captured)
        actual = {tuple(sorted(combo["cards"])): combo["count"]
                  for cell in view["cells"] for combo in cell["sampled_combos"]}
        self.assertEqual(actual, expected)
        self.assertEqual(view["source"], "analysis_samples")
        self.assertEqual(view["sample_count"], 8)
        self.assertEqual(view["sampling_seed"], 26)
        json.dumps(view, allow_nan=False)

    def test_cache_tabs_and_seed_keep_range_with_corresponding_values(self):
        service = AnalysisService()
        payload = spot(seed=1903)
        with patch("pokerai.web.analysis.evaluate_actions", wraps=evaluate_actions) as calculate:
            first = service.analyze(payload)
            for change in ({"mode": "blueprint"}, {"depth": 2}, {}):
                result = service.analyze({**payload, **change})
                self.assertEqual(result["opponent_range"], first["opponent_range"])
                self.assertTrue(result["values_cached"])
            self.assertEqual(calculate.call_count, 1)
            different = service.analyze({**payload, "seed": 1904})
            self.assertFalse(different["values_cached"])
            self.assertNotEqual(first["opponent_range"], different["opponent_range"])
            self.assertEqual(calculate.call_count, 2)


if __name__ == "__main__":
    unittest.main()
