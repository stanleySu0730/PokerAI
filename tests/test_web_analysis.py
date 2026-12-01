import copy
import json
import unittest
from unittest.mock import patch
import numpy as np
from pokerai.web.analysis import build_observation, AnalysisService, AssumedOpponent, CHIPS_PER_BB, event_action, evaluate_actions
from pokerai.holdem.cards import card
from pokerai.holdem.neural import encode
from pokerai.holdem.policies import HeuristicPolicy


def spot(**changes):
    payload = {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "position": "IP",
               "pot_bb": 6, "hero_stack_bb": 17, "opponent_stack_bb": 17,
               "to_call_bb": 0, "hero_commit_bb": 0, "opponent": "unknown", "samples": 4,
               "depth": 1, "seed": 7, "mode": "adaptive"}
    payload.update(changes)
    return payload


class SpotTests(unittest.TestCase):
    def test_explicit_postflop_opponent_actions_are_replayed_by_the_engine(self):
        cases = [("check", dict()),
                 ("none", dict(position="OOP")),
                 ("bet", dict(to_call_bb=2, pot_bb=8, opponent_stack_bb=15)),
                 ("raise", dict(hero_commit_bb=2, to_call_bb=3, pot_bb=13,
                                hero_stack_bb=15, opponent_stack_bb=12)),
                 ("all_in", dict(to_call_bb=17, pot_bb=23, opponent_stack_bb=0))]
        for action, changes in cases:
            with self.subTest(action=action):
                obs = build_observation(spot(opponent_action=action, **changes))
                self.assertEqual(obs.actor, 0)
                self.assertFalse(obs.terminal)
                self.assertIsNone(obs.opponent_hole)
                opponent_events = [e for e in obs.history if e.player == 1]
                if action == "none":
                    self.assertEqual(opponent_events, [])
                else:
                    self.assertEqual(event_action(opponent_events[-1]), action)

    def test_explicit_preflop_opponent_actions_in_both_positions(self):
        cases = [("none", dict(position="IP", pot_bb=1.5, hero_commit_bb=0.5, to_call_bb=0.5,
                               hero_stack_bb=99.5, opponent_stack_bb=99)),
                 ("call", dict(position="OOP", pot_bb=2, hero_commit_bb=1, to_call_bb=0,
                               hero_stack_bb=99, opponent_stack_bb=99)),
                 ("raise", dict(position="OOP", pot_bb=4, hero_commit_bb=1, to_call_bb=2,
                                hero_stack_bb=99, opponent_stack_bb=97)),
                 ("raise", dict(position="IP", pot_bb=10, hero_commit_bb=2.5, to_call_bb=5,
                                hero_stack_bb=97.5, opponent_stack_bb=92.5)),
                 ("all_in", dict(position="OOP", pot_bb=101, hero_commit_bb=1, to_call_bb=99,
                                 hero_stack_bb=99, opponent_stack_bb=0))]
        for action, changes in cases:
            with self.subTest(action=action, position=changes["position"]):
                obs = build_observation(spot(board=[], opponent_action=action, **changes))
                self.assertEqual(obs.starting_stacks, (100 * CHIPS_PER_BB,) * 2)
                self.assertEqual(obs.street, 0)

    def test_action_selection_rejects_contradictions_and_finished_nodes(self):
        invalid = [spot(opponent_action="check", to_call_bb=2, pot_bb=8),
                   spot(opponent_action="bet"), spot(opponent_action="raise", to_call_bb=2, pot_bb=8),
                   spot(opponent_action="all_in", to_call_bb=2, pot_bb=8),
                   spot(opponent_action="none"), spot(opponent_action="call"),
                   spot(opponent_action="fold"), spot(opponent_action=["bet"]),
                   spot(opponent_action="call", hero_commit_bb=2, to_call_bb=0)]
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                build_observation(payload)

    def test_omitted_action_still_infers_the_same_node(self):
        for changes in ({}, {"to_call_bb": 2, "pot_bb": 8}, {"position": "OOP"}):
            self.assertEqual(build_observation(spot(**changes)),
                             build_observation(spot(opponent_action="auto", **changes)))

    def test_default_flop_uses_100bb_starting_stacks(self):
        obs = build_observation({"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"]})
        self.assertEqual(obs.starting_stacks, (100 * CHIPS_PER_BB,) * 2)
        self.assertEqual(obs.stacks, (97 * CHIPS_PER_BB,) * 2)

    def test_ip_check_and_board_are_legal_and_private(self):
        obs = build_observation(spot())
        self.assertEqual(obs.hole, (card("As"), card("Kh")))
        self.assertEqual(obs.board, tuple(card(c) for c in ("Qs", "Jh", "2d")))
        self.assertEqual(obs.actor, 0)
        self.assertEqual(obs.starting_stacks, (20 * CHIPS_PER_BB,) * 2)
        self.assertEqual(len(obs.history), 1)
        self.assertEqual(obs.history[0].player, 1)
        self.assertIsNone(obs.opponent_hole)
        self.assertFalse(obs.legal_mask[0])

    def test_oop_check_bet_line_and_raise_context(self):
        obs = build_observation(spot(position="OOP", to_call_bb=2, pot_bb=8))
        self.assertEqual([(e.player, e.kind) for e in obs.history], [(0, "call"), (1, "raise")])
        self.assertEqual(obs.to_call, 2 * CHIPS_PER_BB)
        raised = build_observation(spot(hero_commit_bb=2, to_call_bb=3, pot_bb=10))
        self.assertEqual(raised.last_full_raise, 3 * CHIPS_PER_BB)
        self.assertEqual(raised.current_bet, 5 * CHIPS_PER_BB)

    def test_unopened_preflop_and_big_blind_option(self):
        ip = build_observation(spot(board=[], pot_bb=1.5, hero_commit_bb=0.5, to_call_bb=0.5,
                                    hero_stack_bb=19.5, opponent_stack_bb=19))
        self.assertEqual(ip.street, 0)
        self.assertEqual(ip.to_call, CHIPS_PER_BB // 2)
        oop = build_observation(spot(board=[], position="OOP", pot_bb=2, hero_commit_bb=1,
                                     to_call_bb=0, hero_stack_bb=19, opponent_stack_bb=19))
        self.assertEqual(oop.to_call, 0)
        self.assertFalse(oop.legal_mask[0])
        self.assertEqual(oop.actor, 0)

    def test_turn_river_and_decimal_bb(self):
        for board in (["Qs", "Jh", "2d", "9c"], ["Qs", "Jh", "2d", "9c", "4h"]):
            obs = build_observation(spot(board=board, pot_bb=6.55, hero_stack_bb=16.73))
            self.assertEqual(obs.pot, 6550)
            self.assertEqual(obs.stacks[0], 16730)

    def test_invalid_cards_values_and_completed_rounds(self):
        invalid = [spot(hole=["As", "As"]), spot(board=["Qs", "As", "2d"]), spot(board=["Qs", "Jh"]),
                   spot(hero_stack_bb=-1), spot(pot_bb=float("nan")), spot(to_call_bb=7),
                   spot(hero_commit_bb=1, to_call_bb=0), spot(to_call_bb=0.5),
                   spot(board=[], pot_bb=6, hero_commit_bb=0.5, to_call_bb=0.5)]
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                build_observation(payload)

    def test_assumed_profile_does_not_fabricate_observed_hands(self):
        model = AssumedOpponent("calling_station")
        self.assertEqual(model.hands, 0)
        self.assertEqual(model.observed_actions, 0)
        self.assertEqual(model.confidence, 1)
        self.assertEqual(model.weights.tolist(), [0, 1, 0, 0, 0, 0])


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = AnalysisService()

    def test_real_neural_analysis_normalizes_and_caches(self):
        payload = spot()
        result = self.service.analyze(payload)
        self.assertAlmostEqual(sum(a["frequency"] for a in result["actions"]), 1)
        self.assertTrue(all(np.isfinite(a["ev_bb"]) and np.isfinite(a["se_bb"]) for a in result["actions"]))
        self.assertNotIn(0, [a["id"] for a in result["actions"]])
        self.assertTrue(self.service.analyze(copy.deepcopy(payload))["cached"])
        json.dumps(result, allow_nan=False)

    def test_rollout_values_reuse_across_tabs_and_depth_but_respect_inputs(self):
        service = AnalysisService()
        payload = spot(mode="neural", seed=123555)
        with patch("pokerai.web.analysis.evaluate_actions", wraps=evaluate_actions) as evaluate_mock:
            first = service.analyze(payload)
            self.assertFalse(first["values_cached"])
            baseline = service.analyze({**payload, "mode": "blueprint"})
            deeper = service.analyze({**payload, "depth": 2})
            self.assertTrue(baseline["values_cached"])
            self.assertTrue(deeper["values_cached"])
            self.assertEqual(evaluate_mock.call_count, 1)
            self.assertEqual(first["equity"], baseline["equity"])
            values = lambda result: {a["id"]: (a["ev_bb"], a["se_bb"]) for a in result["actions"] + result["other_actions"]}
            self.assertEqual(values(first), values(baseline))
            for change in ({"seed": 123556}, {"samples": 8}, {"opponent": "calling_station"},
                           {"hole": ["Ac", "Kh"]}):
                result = service.analyze({**payload, **change})
                self.assertFalse(result["values_cached"])
            self.assertEqual(evaluate_mock.call_count, 5)

    def test_all_modes_keep_two_bet_sizes_and_report_unused_legal_candidates(self):
        payload = spot(pot_bb=8, to_call_bb=2, hero_stack_bb=97, opponent_stack_bb=95)
        legal = set(np.flatnonzero(build_observation(payload).legal_mask))
        for mode in ("adaptive", "neural", "blueprint"):
            with self.subTest(mode=mode):
                result = self.service.analyze({**payload, "mode": mode})
                selected = result["actions"]
                self.assertIn(0, [a["id"] for a in selected])
                self.assertIn(1, [a["id"] for a in selected])
                self.assertLessEqual(sum(a["id"] >= 2 for a in selected), 2)
                self.assertAlmostEqual(sum(a["frequency"] for a in selected), 1)
                self.assertTrue(all(a["frequency"] == 0 and a["id"] >= 2 for a in result["other_actions"]))
                self.assertEqual({a["id"] for a in selected + result["other_actions"]}, legal)
                self.assertEqual(result["bet_sizing"]["ranking"], "policy_probability")

    def test_analysis_returns_selected_action_and_precise_history(self):
        result = self.service.analyze(spot(opponent_action="bet", pot_bb=8, to_call_bb=2, opponent_stack_bb=15))
        self.assertEqual(result["opponent_action"], "bet")
        self.assertEqual(result["selected_opponent_action"], "bet")
        self.assertEqual(result["history"][-1]["action"], "bet")
        self.assertEqual(result["history"][-1]["amount_bb"], 2)
        self.assertEqual(result["history"][-1]["raise_to_bb"], 2)
        self.assertAlmostEqual(sum(a["frequency"] for a in result["actions"]), 1)
        self.assertTrue(self.service.analyze(spot(opponent_action="bet", pot_bb=8, to_call_bb=2,
                                                opponent_stack_bb=15))["cached"])

    def test_100bb_preflop_analysis_in_both_positions(self):
        setups = [dict(position="IP", pot_bb=1.5, hero_commit_bb=0.5, to_call_bb=0.5,
                       hero_stack_bb=99.5, opponent_stack_bb=99),
                  dict(position="OOP", pot_bb=4, hero_commit_bb=1, to_call_bb=2,
                       hero_stack_bb=99, opponent_stack_bb=97)]
        for setup in setups:
            with self.subTest(position=setup["position"]):
                result = self.service.analyze(spot(board=[], **setup))
                self.assertEqual(result["street"], "Preflop")
                self.assertEqual(result["trained_stack_bb"], 100)
                self.assertAlmostEqual(sum(a["frequency"] for a in result["actions"]), 1)
                self.assertTrue(all(np.isfinite(a["ev_bb"]) for a in result["actions"]))
                self.assertAlmostEqual(next(a["ev_bb"] for a in result["actions"] if a["id"] == 0), 0)

    def test_fold_ev_is_zero_and_overbet_pot_odds_are_capped(self):
        for position in ("IP", "OOP"):
            with self.subTest(position=position):
                payload = spot(position=position, to_call_bb=40, pot_bb=46, opponent_stack_bb=0, hero_stack_bb=10)
                result = self.service.analyze(payload)
                self.assertEqual([a["id"] for a in result["actions"]], [0, 1])
                self.assertAlmostEqual(result["actions"][0]["ev_bb"], 0)
                self.assertAlmostEqual(result["pot_odds"], 10 / 26)
                overbet = build_observation(payload)
                matched = build_observation({**payload, "to_call_bb": 10, "pot_bb": 16})
                self.assertAlmostEqual(encode(overbet)[124], result["pot_odds"])
                np.testing.assert_array_equal(HeuristicPolicy().probabilities(overbet),
                                              HeuristicPolicy().probabilities(matched))

    def test_unbeatable_river_has_full_equity(self):
        result = self.service.analyze(spot(hole=["As", "Ks"], board=["Qs", "Js", "Ts", "2h", "3c"],
                                            mode="neural", seed=14))
        self.assertEqual(result["equity"], 1)
        self.assertEqual(result["made_hand"], "straight flush")

    def test_bounded_search_inputs(self):
        for change in ({"samples": 10000}, {"depth": 3}, {"seed": True}, {"mode": "gto"}, {"opponent": "fictional"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.service.analyze(spot(**change))


if __name__ == "__main__":
    unittest.main()
