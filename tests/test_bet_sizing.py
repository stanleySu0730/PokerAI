import unittest
from unittest.mock import patch
import numpy as np
from pokerai.holdem.agent import HoldemAdaptiveAgent
from pokerai.holdem.engine import HoldemState
from pokerai.holdem.policies import limit_bet_sizes, masked_normalize
from pokerai.holdem.search import rollout


class FixedPolicy:
    def __init__(self, probabilities):
        self.values = probabilities

    def probabilities(self, obs):
        return masked_normalize(self.values, obs.legal_mask)


class BetSizingTests(unittest.TestCase):
    def test_top_two_sizes_preserve_fold_call_and_total_aggression(self):
        original = np.array([0.1, 0.4, 0.3, 0.15, 0.05])
        result = limit_bet_sizes(original, [True] * 5)
        np.testing.assert_allclose(result, [0.1, 0.4, 1 / 3, 1 / 6, 0])
        np.testing.assert_allclose(result[:2], original[:2])
        self.assertAlmostEqual(result[2:].sum(), original[2:].sum())
        np.testing.assert_allclose(limit_bet_sizes(result, [True] * 5), result)

    def test_all_in_can_be_one_of_the_two_sizes_and_ties_are_stable(self):
        result = limit_bet_sizes([0.1, 0.2, 0.1, 0.25, 0.35], [True] * 5)
        self.assertEqual(set(np.flatnonzero(result[2:]) + 2), {3, 4})
        self.assertEqual(set(np.flatnonzero(limit_bet_sizes([1] * 5, [True] * 5)[2:]) + 2), {2, 3})

    def test_illegal_sizes_and_short_stacks_do_not_create_extra_choices(self):
        result = limit_bet_sizes([100, 0.6, 0.3, 100, 0.1], [False, True, True, False, True])
        np.testing.assert_allclose(result, [0, 0.6, 0.3, 0, 0.1])
        result = limit_bet_sizes([0.1, 0.2, 0.3, 0.2, 0.2], [True, True, False, False, True])
        self.assertEqual(np.count_nonzero(result[2:]), 1)

    def test_every_mask_remains_normalized_and_keeps_passive_probabilities(self):
        rng = np.random.default_rng(9)
        for bits in range(1, 32):
            mask = np.array([bool(bits & (1 << i)) for i in range(5)])
            for values in (np.zeros(5), rng.random(5)):
                before = masked_normalize(values, mask)
                after = limit_bet_sizes(values, mask)
                self.assertAlmostEqual(after.sum(), 1)
                self.assertLessEqual(np.count_nonzero(after[2:]), 2)
                self.assertTrue(np.all(after[~mask] == 0))
                np.testing.assert_allclose(after[:2], before[:2])

    def test_invalid_limit_is_rejected(self):
        for maximum in (0, 4, True, 1.5):
            with self.subTest(maximum=maximum), self.assertRaises(ValueError):
                limit_bet_sizes([1] * 5, [True] * 5, maximum)

    def test_adaptive_agent_applies_limit_after_blending_in_both_paths(self):
        baseline = FixedPolicy([0.1, 0.2, 0.3, 0.25, 0.15])
        agent = HoldemAdaptiveAgent(baseline=baseline)
        state = HoldemState(stacks=200)
        result = agent.probabilities(state.observation())
        self.assertLessEqual(np.count_nonzero(result[2:]), 2)
        self.assertAlmostEqual(result[0], 0.1)
        self.assertAlmostEqual(result[1], 0.2)
        state.act("raise", 6)
        with patch("pokerai.holdem.agent.ChanceSampledSearch.solve", return_value=np.array([0.1, 0.2, 0.1, 0.25, 0.35])):
            result = agent.probabilities(state.observation())
        self.assertEqual(agent.searches, 1)
        self.assertLessEqual(np.count_nonzero(result[2:]), 2)
        self.assertAlmostEqual(result[0], 0.1)
        self.assertAlmostEqual(result[1], 0.2)

    def test_rollouts_restrict_hero_bets_and_preserve_opponent_predictions(self):
        state = HoldemState(stacks=200)
        test = self
        checked = {"hero": False, "opponent": False}

        class CheckThrough:
            def choice(self, count, p):
                if state.actor == 0:
                    test.assertLessEqual(np.count_nonzero(p[2:]), 2)
                    checked["hero"] = True
                else:
                    test.assertEqual(np.count_nonzero(p[2:]), 3)
                    checked["opponent"] = True
                return 1

        rollout(state, 0, FixedPolicy([1] * 5), FixedPolicy([1] * 5), CheckThrough())
        self.assertTrue(all(checked.values()))


if __name__ == "__main__":
    unittest.main()
