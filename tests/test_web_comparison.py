import copy
import json
import unittest
from unittest.mock import patch
import numpy as np
from pokerai.holdem.policies import PROFILE_NAMES
from pokerai.web.analysis import AnalysisService, build_observation, evaluate_actions
from pokerai.web.comparison import comparison_rows


def spot(**changes):
    payload = {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "position": "IP",
               "pot_bb": 8, "hero_stack_bb": 97, "opponent_stack_bb": 95,
               "to_call_bb": 2, "hero_commit_bb": 0, "opponent_action": "bet",
               "opponent": "custom", "player_model": {"name": "Table regular", "confidence": 0.65,
               "weights": {key: 70 if key == "calling_station" else 30 if key == "maniac" else 0 for key in PROFILE_NAMES}},
               "samples": 4, "depth": 1, "seed": 3321, "mode": "adaptive"}
    return {**payload, **changes}


def signature(result):
    return {key: result[key] for key in ("actions", "other_actions", "equity", "opponent_range", "history", "player_model", "mode")}


class ComparisonRowTests(unittest.TestCase):
    def test_rows_align_legal_actions_and_zero_weight_sizes(self):
        def action(i, freq, ev):
            return {"id": i, "label": str(i), "frequency": freq, "ev_bb": ev, "se_bb": 0.1}
        reference = {"actions": [action(0, .1, 0), action(1, .5, 1), action(2, .2, 2), action(3, .2, 3)],
                     "other_actions": [action(4, 0, 4)]}
        selected = {"actions": [action(0, .2, 0), action(1, .5, 2), action(3, .1, 4), action(4, .2, 5)],
                    "other_actions": [action(2, 0, 3)]}
        saved = copy.deepcopy((reference, selected))
        rows, other = comparison_rows(reference, selected)
        self.assertEqual([row["id"] for row in rows], [0, 1, 2, 3, 4])
        self.assertEqual(other, [])
        self.assertAlmostEqual(rows[0]["frequency_delta_pp"], 10)
        self.assertEqual(rows[1]["ev_shift_bb"], 1)
        self.assertEqual((reference, selected), saved)
        rows, other = comparison_rows(reference, reference)
        self.assertEqual([row["id"] for row in other], [4])
        self.assertTrue(all(row["frequency_delta_pp"] == row["ev_shift_bb"] == 0 for row in rows + other))


class ComparisonServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = AnalysisService()

    def test_columns_match_independent_analysis_and_preserve_request(self):
        payload = spot()
        saved = copy.deepcopy(payload)
        result = self.service.compare(payload)
        reference = {key: value for key, value in payload.items() if key != "player_model"}
        reference["opponent"] = "unknown"
        self.assertEqual(signature(result["selected"]), signature(self.service.analyze(payload)))
        self.assertEqual(signature(result["reference"]), signature(self.service.analyze(reference)))
        self.assertEqual(payload, saved)
        self.assertEqual(result["reference"]["opponent"], "unknown")
        self.assertEqual(result["reference"]["player_model"]["confidence"], 0)
        self.assertTrue(np.allclose(list(result["reference"]["player_model"]["weights"].values()), 1 / 6))
        self.assertEqual(result["selected_label"], "Table regular")
        self.assertEqual(result["comparison_type"], "opponent_assumptions")
        self.assertEqual(result["seed"], payload["seed"])
        for column in (result["reference"], result["selected"]):
            self.assertEqual(column["history"], result["selected"]["history"])
            self.assertEqual(column["samples"], payload["samples"])
            self.assertEqual(column["depth"], payload["depth"])
            self.assertLessEqual(sum(a["id"] >= 2 and a["frequency"] > 0 for a in column["actions"]), 2)
            self.assertEqual(column["player_model"]["observed_hands"], 0)
        for row in result["rows"] + result["other_rows"]:
            self.assertAlmostEqual(row["frequency_delta_pp"], 100 * (row["selected"]["frequency"] - row["reference"]["frequency"]))
            self.assertAlmostEqual(row["ev_shift_bb"], row["selected"]["ev_bb"] - row["reference"]["ev_bb"])
        self.assertTrue(any(abs(row["frequency_delta_pp"]) > 1e-6 for row in result["rows"]))
        self.assertTrue(any(abs(row["ev_shift_bb"]) > 1e-6 for row in result["rows"]))
        json.dumps(result, allow_nan=False)

    def test_unknown_reference_identity_and_blueprint_frequency_invariance(self):
        unknown = {key: value for key, value in spot(opponent="unknown").items() if key != "player_model"}
        result = self.service.compare(unknown)
        self.assertEqual(signature(result["reference"]), signature(result["selected"]))
        self.assertTrue(all(row["frequency_delta_pp"] == row["ev_shift_bb"] == 0 for row in result["rows"] + result["other_rows"]))
        result = self.service.compare(spot(mode="blueprint"))
        self.assertEqual(result["policy_mode"], "blueprint")
        self.assertTrue(all(row["frequency_delta_pp"] == 0 for row in result["rows"] + result["other_rows"]))

    def test_compare_reuses_existing_caches_and_invalidates_changed_assumptions(self):
        service = AnalysisService()
        payload = spot(mode="neural", seed=17767)
        with patch("pokerai.web.analysis.evaluate_actions", wraps=evaluate_actions) as calculate:
            first = service.compare(payload)
            second = service.compare(payload)
            self.assertEqual(calculate.call_count, 2)
            self.assertTrue(second["reference"]["cached"])
            self.assertTrue(second["selected"]["cached"])
            self.assertEqual(signature(first["selected"]), signature(second["selected"]))
            changed = service.compare({**payload, "mode": "blueprint"})
            self.assertEqual(calculate.call_count, 2)
            self.assertTrue(changed["reference"]["values_cached"])
            self.assertTrue(changed["selected"]["values_cached"])
            service.compare({**payload, "player_model": {**payload["player_model"], "confidence": 0.1}})
            self.assertEqual(calculate.call_count, 3)

    def test_100bb_preflop_and_invalid_nodes(self):
        payload = spot(board=[], pot_bb=1.5, hero_commit_bb=0.5, to_call_bb=0.5,
                       hero_stack_bb=99.5, opponent_stack_bb=99, opponent_action="none")
        self.assertEqual(build_observation(payload).starting_stacks, (100000, 100000))
        result = self.service.compare(payload)
        self.assertEqual(result["reference"]["street"], "Preflop")
        self.assertEqual(result["selected"]["trained_stack_bb"], 100)
        for invalid in (None, [], spot(hole=["As", "As"]), spot(depth=3), spot(opponent_action="check"),
                        spot(player_model={}), spot(extra=True)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.service.compare(invalid)


if __name__ == "__main__":
    unittest.main()
