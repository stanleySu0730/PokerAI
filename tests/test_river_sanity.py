from dataclasses import replace
from itertools import combinations
import unittest
from unittest.mock import patch
import numpy as np
import torch
from pokerai.holdem.agent import HoldemAdaptiveAgent
from pokerai.holdem.cards import card, evaluate, reference_rank7
from pokerai.holdem.engine import HoldemState
from pokerai.holdem.neural import HoldemActorCritic, NeuralPolicy
from pokerai.holdem.policies import HeuristicPolicy, decision_probabilities
from pokerai.holdem.sanity import has_unbeatable_river, poker_sanity_rules, policy_action_mask
from pokerai.holdem.search import SearchNode
from pokerai.web.analysis import AnalysisService, AssumedOpponent, build_observation, evaluate_actions


NUTS = [(["As", "Ah"], ["Ac", "Ad", "Ks", "7h", "2c"]),
        (["As", "6s"], ["Ks", "8s", "3s", "5h", "2d"]),
        (["As", "Kh"], ["Qs", "Jd", "Tc", "7h", "2s"]),
        (["As", "Ah"], ["Ad", "Kh", "9d", "6c", "2s"]),
        (["7h", "2d"], ["As", "Kd", "Qh", "Jc", "Ts"])]


def river(hole, board, **changes):
    return {"hole": hole, "board": board, "position": "IP", "pot_bb": 8,
            "hero_commit_bb": 0, "to_call_bb": 2, "hero_stack_bb": 97,
            "opponent_stack_bb": 95, "opponent_action": "bet", "samples": 4,
            "depth": 1, "seed": 7, **changes}


def swap_seats(obs):
    events = tuple(replace(e, player=1-e.player, button=1-e.button, stacks=e.stacks[::-1],
                           street_contributions=e.street_contributions[::-1]) for e in obs.history)
    return replace(obs, player=1-obs.player, button=1-obs.button, actor=1-obs.actor,
                   stacks=obs.stacks[::-1], starting_stacks=obs.starting_stacks[::-1],
                   contributions=obs.contributions[::-1], street_contributions=obs.street_contributions[::-1],
                   pending=tuple(1-p for p in obs.pending), history=events)


class RiverSanityTests(unittest.TestCase):
    def test_unbeatable_rivers_both_positions_and_seat_numbers(self):
        for hole, board in NUTS:
            for position in ("IP", "OOP"):
                obs = build_observation(river(hole, board, position=position))
                for view in (obs, swap_seats(obs)):
                    with self.subTest(hole=hole, board=board, position=position, seat=view.player):
                        self.assertEqual(poker_sanity_rules(view), ("river_unbeatable_no_fold",))
                        self.assertTrue(view.legal_mask[0], "Human folds remain engine-legal")
                        self.assertFalse(policy_action_mask(view)[0])
                        probs = decision_probabilities([.8, .05, .05, .05, .05], view)
                        self.assertEqual(probs[0], 0)
                        self.assertAlmostEqual(probs.sum(), 1)
                        self.assertLessEqual(np.count_nonzero(probs[2:]), 2)
                        hidden = replace(view, opponent_hole=(card("7c"), card("2h")))
                        np.testing.assert_array_equal(policy_action_mask(view), policy_action_mask(hidden))

    def test_independent_five_card_oracle_proves_dry_top_set_is_the_nuts(self):
        hole, board = (tuple(map(card, cards)) for cards in NUTS[3])
        hero = reference_rank7((*hole, *board))
        remaining = [c for c in range(52) if c not in (*hole, *board)]
        self.assertEqual(hero[0], 3)
        self.assertTrue(all(reference_rank7((*other, *board)) <= hero for other in combinations(remaining, 2)))
        self.assertTrue(has_unbeatable_river(hole, board))

    def test_vulnerable_made_hands_and_earlier_streets_keep_fold_available(self):
        counterexamples = [(["Qs", "6s"], ["Ks", "8s", "3s", "5h", "2d"], ["As", "Js"]),
                           (["7h", "7d"], ["7c", "7s", "As", "Ks", "Qs"], ["Js", "Ts"]),
                           (["As", "6s"], ["Ks", "Qs", "9s", "5h", "2d"], ["Js", "Ts"])]
        for hole, board, better in counterexamples:
            obs = build_observation(river(hole, board))
            self.assertGreater(evaluate((*map(card, better), *obs.board)), evaluate((*obs.hole, *obs.board)))
            self.assertTrue(policy_action_mask(obs)[0], "An impressive hand can still lose")
        for board in (["Qs", "Jd", "Tc"], ["Ks", "8s", "3s", "5h"]):
            hole = ["As", "Kh"] if len(board) == 3 else ["As", "6s"]
            self.assertTrue(policy_action_mask(build_observation(river(hole, board)))[0])

    def test_shared_nuts_call_has_exact_positive_future_return(self):
        obs = build_observation(river(*NUTS[4]))
        for other in ((card("9c"), card("8h")), (card("Ac"), card("Ad"))):
            world = HoldemState.from_observation(obs, np.random.default_rng(7), other)
            world.step(1)
            self.assertTrue(world.terminal)
            self.assertEqual((world.rewards[obs.player] + obs.contributions[obs.player]) / obs.big_blind, 3)

    def test_neural_search_and_agent_share_the_exact_river_constraint(self):
        obs = build_observation(river(*NUTS[4]))
        net = HoldemActorCritic()
        with torch.no_grad():
            net.actor.weight.zero_(); net.actor.bias.copy_(torch.tensor([20., 0., 0., 0., 0.]))
        self.assertEqual(NeuralPolicy(net).probabilities(obs)[0], 0)
        node = SearchNode(regrets=np.array([100., 0, 0, 0, 0]), strategy_sum=np.array([100., 0, 0, 0, 0]))
        self.assertEqual(node.strategy(obs, HeuristicPolicy())[0], 0)
        self.assertEqual(node.average(obs, HeuristicPolicy())[0], 0)
        with patch("pokerai.holdem.agent.ChanceSampledSearch.solve", return_value=np.array([1., 0, 0, 0, 0])):
            self.assertEqual(HoldemAdaptiveAgent().probabilities(obs)[0], 0)

    def test_api_discloses_guard_and_keeps_shared_nuts_equity_and_fold_value(self):
        service = AnalysisService()
        for mode in ("adaptive", "neural", "blueprint"):
            result = service.analyze(river(*NUTS[4], mode=mode))
            fold = next(a for a in result["actions"] if a["id"] == 0)
            call = next(a for a in result["actions"] if a["id"] == 1)
            self.assertEqual((fold["frequency"], fold["ev_bb"]), (0, 0))
            self.assertEqual((result["equity"], call["ev_bb"]), (.5, 3))
            self.assertEqual(result["poker_sanity"]["rules"], ["river_unbeatable_no_fold"])

    def test_evaluator_equity_is_for_observing_seat_not_always_seat_zero(self):
        obs = build_observation(river(["As", "Ks"], ["Qs", "Js", "Ts", "2h", "3c"]))
        model = AssumedOpponent("unknown")
        for view in (obs, swap_seats(obs)):
            values, equity = evaluate_actions(view, HeuristicPolicy(), model, samples=4, seed=26)
            self.assertEqual(equity, 1, "A royal flush has 100% equity in either absolute seat")
            self.assertEqual(values[0]["ev_bb"], 0)
            self.assertEqual(values[1]["ev_bb"], 8)


if __name__ == "__main__":
    unittest.main()
