from dataclasses import replace
from itertools import combinations
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import torch
from pokerai.holdem.agent import HoldemAdaptiveAgent
from pokerai.holdem.cards import card
from pokerai.holdem.engine import HoldemState
from pokerai.holdem.neural import HoldemActorCritic, NeuralPolicy, train_holdem_ppo
from pokerai.holdem.policies import decision_probabilities, masked_normalize
from pokerai.holdem.sanity import poker_sanity_rules, policy_action_mask, POKER_SANITY_VERSION
from pokerai.holdem.search import SearchNode, rollout
from pokerai.web.analysis import AnalysisService, build_observation


def opening(hole=("As", "Ah"), **changes):
    return {"hole": list(hole), "board": [], "position": "IP", "pot_bb": 1.5,
            "hero_commit_bb": 0.5, "to_call_bb": 0.5, "hero_stack_bb": 99.5, "opponent_stack_bb": 99,
            "opponent_action": "none", "samples": 4, "depth": 1, "seed": 7, **changes}


class FixedPolicy:
    def __init__(self, values):
        self.values = values

    def probabilities(self, obs):
        return masked_normalize(self.values, obs.legal_mask)


class PokerSanityTests(unittest.TestCase):
    def test_aa_all_suit_combinations_and_seats_cannot_fold_preflop(self):
        for hole in combinations(("Ac", "Ad", "Ah", "As"), 2):
            for setup in ({}, {"position": "OOP", "pot_bb": 4, "hero_commit_bb": 1, "to_call_bb": 2,
                              "hero_stack_bb": 99, "opponent_stack_bb": 97, "opponent_action": "raise"},
                          {"position": "OOP", "pot_bb": 101, "hero_commit_bb": 1, "to_call_bb": 99,
                           "hero_stack_bb": 99, "opponent_stack_bb": 0, "opponent_action": "all_in"}):
                obs = build_observation(opening(hole, **setup))
                self.assertTrue(obs.legal_mask[0], "The engine must still permit a human fold")
                self.assertFalse(policy_action_mask(obs)[0])
                for values in ([1, 0, 0, 0, 0], [.9, .04, .03, .02, .01]):
                    probs = decision_probabilities(values, obs)
                    self.assertEqual(probs[0], 0)
                    self.assertAlmostEqual(probs.sum(), 1)
                    self.assertLessEqual(np.count_nonzero(probs[2:]), 2)
                hidden = replace(obs, opponent_hole=(card("7c"), card("2c")))
                np.testing.assert_array_equal(policy_action_mask(obs), policy_action_mask(hidden))

    def test_opening_premiums_and_royal_are_narrowly_scoped(self):
        for hole in (("Ks", "Kh"), ("Qs", "Qh"), ("As", "Ks"), ("As", "Kh")):
            self.assertEqual(poker_sanity_rules(build_observation(opening(hole))), ("unopened_premium_no_fold",))
        weak = build_observation(opening(("7s", "2h")))
        self.assertTrue(policy_action_mask(weak)[0])
        raised = build_observation(opening(("Ks", "Kh"), position="OOP", pot_bb=4, hero_commit_bb=1,
                                          to_call_bb=2, hero_stack_bb=99, opponent_stack_bb=97, opponent_action="raise"))
        self.assertTrue(policy_action_mask(raised)[0], "Do not turn KK into a never-fold rule after raises")
        postflop = {"board": ["Ks", "Qh", "Jh"], "pot_bb": 8, "hero_commit_bb": 0, "to_call_bb": 2,
                    "hero_stack_bb": 97, "opponent_stack_bb": 95, "opponent_action": "bet"}
        aa = build_observation(opening(**postflop))
        self.assertTrue(policy_action_mask(aa)[0], "Preflop AA rule must not protect one pair on later streets")
        for board in (["Qs", "Js", "Ts"], ["Qs", "Js", "Ts", "2h"], ["Qs", "Js", "Ts", "2h", "3c"]):
            royal = build_observation(opening(("As", "Ks"), **{**postflop, "board": board}))
            self.assertEqual(poker_sanity_rules(royal), ("made_royal_flush_no_fold",))
            self.assertFalse(policy_action_mask(royal)[0])

    def test_neural_and_search_cannot_reintroduce_fold(self):
        net = HoldemActorCritic()
        with torch.no_grad():
            net.actor.weight.zero_(); net.actor.bias.copy_(torch.tensor([20., 0., 0., 0., 0.]))
        obs = build_observation(opening())
        self.assertEqual(NeuralPolicy(net).probabilities(obs)[0], 0)
        node = SearchNode(regrets=np.array([100., 0, 0, 0, 0]), strategy_sum=np.array([100., 0, 0, 0, 0]))
        prior = FixedPolicy([1, 0, 0, 0, 0])
        self.assertEqual(node.strategy(obs, prior)[0], 0)
        self.assertEqual(node.average(obs, prior)[0], 0)
        agent = HoldemAdaptiveAgent(baseline=prior)
        self.assertEqual(agent.probabilities(obs)[0], 0)
        raised = build_observation(opening(position="OOP", pot_bb=4, hero_commit_bb=1,
            to_call_bb=2, hero_stack_bb=99, opponent_stack_bb=97, opponent_action="raise"))
        with patch("pokerai.holdem.agent.ChanceSampledSearch.solve", return_value=np.array([1., 0, 0, 0, 0])):
            self.assertEqual(agent.probabilities(raised)[0], 0)
        self.assertIn("preflop_aa_no_fold", agent.last_diagnostics["poker_sanity_rules"])

    def test_rollout_applies_sanity_only_to_hero(self):
        obs = build_observation(opening())
        world = HoldemState.from_observation(obs, np.random.default_rng(7), (card("7c"), card("2c")))
        checked = []
        class CheckRNG:
            def choice(self, count, p):
                if world.actor == obs.player and world.street == 0:
                    checked.append(True)
                    self_test.assertEqual(p[0], 0)
                return int(np.flatnonzero(p)[0])
        self_test = self
        rollout(world, obs.player, FixedPolicy([1, 0, 0, 0, 0]), FixedPolicy([0, 1, 0, 0, 0]), CheckRNG())
        self.assertTrue(checked)

    def test_future_ppo_collects_and_trains_with_the_constrained_mask(self):
        original_state, original_forward = HoldemState, HoldemActorCritic.forward
        calls, seen = [], []
        aa = (card("As"), card("Ah"))
        def fixed_aa_state(*args, **kwargs):
            hand = len(calls); calls.append(hand)
            hero, button = hand % 2, kwargs.get("button", 0)
            other = [c for c in range(52) if c not in aa]
            first = [None] * 4
            indexes = (1, 3) if hero == button else (0, 2)
            first[indexes[0]], first[indexes[1]] = aa
            remaining = iter(other)
            for i in range(4):
                if first[i] is None:
                    first[i] = next(remaining)
            return original_state(*args, **{**kwargs, "deck": first + list(remaining)})
        def record_forward(model, xs, masks):
            for features, mask in zip(xs, masks):
                if features[aa[0]] == features[aa[1]] == 1 and features[104] == 1:
                    self.assertFalse(bool(mask[0])); seen.append(True)
            return original_forward(model, xs, masks)
        root = Path(__file__).resolve().parent / ".tmp"
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as directory:
            path = Path(directory) / "sanity_test.pt"
            with patch("pokerai.holdem.neural.HoldemState", side_effect=fixed_aa_state), patch.object(HoldemActorCritic, "forward", record_forward):
                _, rows = train_holdem_ppo(updates=1, hands_per_update=2, distill_hands=0, output=path)
            self.assertTrue(seen)
            self.assertTrue(np.isfinite(rows[0]["loss"]))
            self.assertEqual(torch.load(path, weights_only=True)["poker_sanity_version"], POKER_SANITY_VERSION)


class PokerSanityWebTests(unittest.TestCase):
    def test_all_tabs_obey_rules_but_leave_fold_legal_and_evaluated(self):
        service = AnalysisService()
        for mode in ("adaptive", "neural", "blueprint"):
            result = service.analyze(opening(mode=mode))
            self.assertEqual(next(a["frequency"] for a in result["actions"] if a["id"] == 0), 0)
            self.assertEqual(next(a["ev_bb"] for a in result["actions"] if a["id"] == 0), 0)
            self.assertIn("preflop_aa_no_fold", result["poker_sanity"]["rules"])
            self.assertEqual(result["poker_sanity"]["checkpoint_training_version"],
                             service.network.checkpoint_metadata.get("poker_sanity_version", 0))


if __name__ == "__main__":
    unittest.main()
