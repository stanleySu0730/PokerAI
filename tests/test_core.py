import unittest
from itertools import product
import numpy as np
from pokerai.agent import AdaptiveAgent
from pokerai.game import CARDS, DEALS, HISTORIES, TERMINALS, HandObservation, TablePolicy, actor, equilibrium, info_key, observe, payoff, play_hand
from pokerai.mccfr import MCCFR
from pokerai.metrics import best_response, expected_value, exploitability
from pokerai.opponents import Archetype, OpponentModel


class GameTests(unittest.TestCase):
    def test_payoffs(self):
        expected = {"cc": 1, "bc": 1, "bb": 2, "cbc": -1, "cbb": 2}
        for history, value in expected.items():
            self.assertEqual(payoff((2, 0), history), value)
            self.assertEqual(payoff((2, 0), history, 1), -value)
        self.assertEqual(payoff((0, 2), "bb"), -2)
        self.assertEqual(payoff((0, 2), "cc"), -1)

    def test_no_hidden_card_on_fold(self):
        self.assertIsNone(observe((2, 1), "bc", 0).revealed_opponent_card)
        self.assertEqual(observe((2, 1), "bb", 0).revealed_opponent_card, 1)
        with self.assertRaises(ValueError):
            HandObservation(2, 0, "bc", 1)

    def test_all_game_paths(self):
        seen = set()
        rng = np.random.default_rng(7)
        for _ in range(300):
            cards, h = play_hand((TablePolicy({}), TablePolicy({})), rng)
            seen.add(h)
            self.assertEqual(payoff(cards, h, 0) + payoff(cards, h, 1), 0)
        self.assertEqual(seen, set(TERMINALS))


class SolverTests(unittest.TestCase):
    def test_known_equilibrium(self):
        for alpha in (0, 1 / 6, 1 / 3):
            policy = equilibrium(alpha)
            self.assertAlmostEqual(expected_value(policy, policy), -1 / 18, places=10)
            self.assertAlmostEqual(exploitability(policy), 0, places=10)

    def test_best_response_matches_exhaustive_infoset_search(self):
        for opponent in (equilibrium(), Archetype("maniac"), Archetype("calling_station")):
            for seat in (0, 1):
                keys = [info_key(c, h) for h in HISTORIES if actor(h) == seat for c in CARDS]
                values = []
                for actions in product((0, 1), repeat=len(keys)):
                    policy = TablePolicy({k: [float(a == 0), float(a == 1)] for k, a in zip(keys, actions)})
                    values.append(expected_value(policy, opponent) if seat == 0 else -expected_value(opponent, policy))
                self.assertAlmostEqual(best_response(opponent, seat)[0], max(values), places=10)

    def test_mccfr_converges_and_reproduces(self):
        a = MCCFR(7).train(20000)
        b = MCCFR(7).train(20000)
        self.assertEqual(a.table, b.table)
        self.assertLess(exploitability(a), 0.025)
        self.assertAlmostEqual(expected_value(a, a), -1 / 18, delta=0.01)

    def test_fixed_opponent_refinement(self):
        opponent = Archetype("calling_station")
        policy = MCCFR(7, opponent, 0).train(15000)
        self.assertGreater(expected_value(policy, opponent), expected_value(equilibrium(), opponent) + 0.1)
        self.assertAlmostEqual(expected_value(policy, opponent), best_response(opponent, 0)[0], delta=0.025)


class ModelTests(unittest.TestCase):
    def test_learns_observed_opponent(self):
        model = OpponentModel()
        opponent = Archetype("calling_station")
        rng = np.random.default_rng(10)
        for i in range(600):
            hero = i % 2
            policies = (equilibrium(), opponent) if hero == 0 else (opponent, equilibrium())
            cards, history = play_hand(policies, rng)
            model.update(observe(cards, history, hero))
        self.assertGreater(model.weights[1], 0.8)
        self.assertGreater(model.confidence, 0.5)

    def test_hidden_range_marginalization(self):
        model = OpponentModel(forgetting=1)
        candidates = model.candidates
        obs = HandObservation(2, 0, "bc")
        likelihood = np.array([sum(p.probabilities(c, "b", 1)[0] for c in (0, 1)) / 2 for p in candidates])
        expected = 0.999 * likelihood / likelihood.sum() + 0.001 / 6
        model.update(obs)
        np.testing.assert_allclose(model.weights, expected)

    def test_frozen_guard_and_distribution(self):
        ai = AdaptiveAgent(equilibrium(), search_iterations=100, risk_budget=0.05)
        ai.model.weights = np.array([0.001, 0.995, 0.001, 0.001, 0.001, 0.001])
        ai.model.hands = 200
        ai.refresh()
        self.assertLessEqual(exploitability(ai.cached_policy), 0.050001)
        self.assertGreater(ai.last_weight, 0)
        for h in HISTORIES:
            for c in CARDS:
                probs = ai.probabilities(c, h, actor(h))
                self.assertAlmostEqual(float(probs.sum()), 1)
                self.assertTrue(np.all(probs >= 0))

    def test_prior_requires_evidence(self):
        ai = AdaptiveAgent(equilibrium())
        ai.refresh()
        self.assertEqual(ai.last_weight, 0)
        self.assertEqual(ai.cached_policy.table, equilibrium().table)

    def test_snapshot_is_frozen_and_preserves_conditioning(self):
        model = OpponentModel()
        model.weights = np.array([0.05, 0.15, 0.15, 0.35, 0.15, 0.15])
        frozen = model.snapshot()
        for h in HISTORIES:
            for c in CARDS:
                np.testing.assert_allclose(frozen.probabilities(c, h, actor(h)), model.probabilities(c, h, actor(h)))
        before = frozen.table.copy()
        model.update(HandObservation(2, 0, "bc"))
        self.assertEqual(frozen.table, before)


if __name__ == "__main__":
    unittest.main()
