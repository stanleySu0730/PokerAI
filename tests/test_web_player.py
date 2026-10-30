import copy
import json
import unittest
from unittest.mock import patch
import numpy as np
from pokerai.holdem.cards import card
from pokerai.holdem.engine import HoldemState
from pokerai.holdem.policies import PROFILE_NAMES
from pokerai.web.analysis import AnalysisService, AssumedOpponent, build_observation, evaluate_actions
from pokerai.web.player_model import parse_player_model


def player(style="calling_station", confidence=0.65, name="Table regular"):
    return {"name": name, "weights": {key: 100 if key == style else 0 for key in PROFILE_NAMES},
            "confidence": confidence}


def spot(**changes):
    payload = {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "position": "IP",
               "pot_bb": 8, "hero_stack_bb": 97, "opponent_stack_bb": 95,
               "to_call_bb": 2, "hero_commit_bb": 0, "opponent_action": "bet",
               "opponent": "custom", "player_model": player(), "samples": 4,
               "depth": 1, "seed": 8831, "mode": "neural"}
    payload.update(changes)
    return payload


class PlayerSchemaTests(unittest.TestCase):
    def test_normalizes_relative_weights_without_mutating_input(self):
        spec = player(name="  Table regular  ")
        spec["weights"].update(calling_station=70, overfolder=30)
        original = copy.deepcopy(spec)
        parsed = parse_player_model(spec)
        self.assertEqual(parsed["name"], "Table regular")
        self.assertEqual(parsed["weights"]["calling_station"], 0.7)
        self.assertEqual(parsed["weights"]["overfolder"], 0.3)
        self.assertEqual(spec, original)

    def test_rejects_invalid_or_ambiguous_parameters(self):
        invalid = [None, {}, {**player(), "extra": 1}, {**player(), "name": " "},
                   {**player(), "name": "a\n"}, {**player(), "name": "x" * 61}]
        invalid.extend({**player(), "confidence": v} for v in (True, -0.1, 1.1, "0.5", float("nan"), float("inf"), 10**1000))
        invalid.extend({**player(), "weights": {**player()["weights"], "balanced": v}}
                       for v in (True, -1, 101, "5", float("nan"), float("inf"), 10**1000))
        invalid.extend([{**player(), "weights": {key: 0 for key in PROFILE_NAMES}},
                        {**player(), "weights": {"calling_station": 100}}])
        for spec in invalid:
            with self.subTest(spec=str(spec)[:100]), self.assertRaises(ValueError):
                parse_player_model(spec)
        with self.assertRaises(ValueError):
            AssumedOpponent("custom")
        with self.assertRaises(ValueError):
            AssumedOpponent("tight", player())


class PlayerBehaviorTests(unittest.TestCase):
    def test_weights_change_opponent_continuation_actions(self):
        state = HoldemState(seed=7)
        state.step(3)
        obs = state.observation(state.actor)
        caller = AssumedOpponent("custom", player("calling_station"))
        folder = AssumedOpponent("custom", player("overfolder"))
        p_call, p_fold = caller.probabilities(obs), folder.probabilities(obs)
        self.assertGreater(p_fold[0], p_call[0])
        for probs in (p_call, p_fold):
            self.assertAlmostEqual(probs.sum(), 1)
            self.assertTrue(np.all(probs[~obs.legal_mask] == 0))

    def test_weights_change_card_range_and_respect_blockers(self):
        obs = build_observation(spot())
        candidates = [(card("Ac"), card("Ad")), (card("7s"), card("3c"))]
        class CapturingRNG:
            def choice(self, length, size, p):
                self.mass = p.copy()
                return np.zeros(size, dtype=int)
        distributions = []
        for style in ("calling_station", "overfolder"):
            model, rng = AssumedOpponent("custom", player(style)), CapturingRNG()
            with patch.object(model, "candidate_hands", return_value=candidates):
                model.sample_holes(obs, rng, 4)
            distributions.append(rng.mass)
            hands = model.sample_holes(obs, np.random.default_rng(7), 64)
            self.assertTrue(all(len(set(hole)) == 2 and not set(hole).intersection((*obs.hole, *obs.board)) for hole in hands))
        self.assertGreater(float(np.max(np.abs(distributions[0] - distributions[1]))), 1e-4)
        self.assertIsNone(obs.opponent_hole)


class PlayerAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = AnalysisService()

    def test_custom_profile_matches_equivalent_preset_and_labels_evidence(self):
        custom = self.service.analyze(spot(player_model=player(confidence=1)))
        preset = self.service.analyze({key: value for key, value in spot(opponent="calling_station").items() if key != "player_model"})
        for key in ("actions", "other_actions", "equity"):
            self.assertEqual(custom[key], preset[key])
        self.assertTrue(preset["values_cached"])
        self.assertEqual(custom["player_model"]["evidence_source"], "manual_assumption")
        self.assertEqual(custom["player_model"]["observed_hands"], 0)
        self.assertEqual(custom["player_model"]["name"], "Table regular")
        json.dumps(custom, allow_nan=False)

    def test_cache_uses_behavior_parameters_but_allows_renaming(self):
        service = AnalysisService()
        with patch("pokerai.web.analysis.evaluate_actions", wraps=evaluate_actions) as calculate:
            first = service.analyze(spot())
            renamed = service.analyze(spot(player_model=player(name="New name")))
            self.assertFalse(first["values_cached"])
            self.assertTrue(renamed["values_cached"])
            self.assertEqual(renamed["player_model"]["name"], "New name")
            service.analyze(spot(player_model=player("overfolder")))
            service.analyze(spot(player_model=player(confidence=0.1)))
            self.assertEqual(calculate.call_count, 3)
            self.assertTrue(service.analyze(spot())["cached"])


if __name__ == "__main__":
    unittest.main()
