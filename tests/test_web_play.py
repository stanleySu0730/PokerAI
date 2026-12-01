import unittest
from unittest.mock import Mock

import numpy as np

from pokerai.holdem.cards import card
from pokerai.holdem.engine import HoldemState
from pokerai.web.analysis import AnalysisService
from pokerai.web.play import HandConflict, PlayService, PracticeHand, TableOpponent, TABLE_CHIPS_PER_BB


class ScriptedChoices:
    def __init__(self, *actions):
        self.actions = iter(actions)

    def choice(self, count, p):
        return next(self.actions)


def deal(button=0, choices=(), deck=None):
    bb = TABLE_CHIPS_PER_BB
    state = HoldemState(seed=41, button=button, stacks=100 * bb, small_blind=bb // 2,
                        big_blind=bb, deck=deck, pot_sizing_seat=0)
    return PracticeHand(state, TableOpponent("balanced"), ScriptedChoices(*choices))


def rigged_deck(prefix):
    cards = list(map(card, prefix.split()))
    return cards + [c for c in range(52) if c not in cards]


class PlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analysis = AnalysisService()

    def test_fresh_hand_private_cards_blinds_and_public_menu(self):
        hand = deal()
        view = hand.view()
        self.assertEqual(view["stacks_bb"], [99.5, 99])
        self.assertEqual(view["pot_bb"], 1.5)
        self.assertEqual(len(view["hole"]), 2)
        self.assertNotEqual(view["hole"][0], view["hole"][1])
        self.assertIsNone(view["opponent_hole"])
        self.assertIsNone(view["result"])
        self.assertEqual(view["board"], [])
        self.assertEqual([a["label"] for a in view["actions"]], ["Fold", "Call 0.5 BB", "Raise to 2 BB", "Raise to 3 BB"])
        self.assertNotIn("recommended", str(view))
        with self.assertRaises(HandConflict):
            hand.coaching(self.analysis)
        for action in (-1, True, 4, 17, "1"):
            with self.assertRaises(ValueError):
                hand.act(0, action)
        self.assertEqual(hand.view(), view)

    def test_fold_keeps_cards_mucked_and_only_actual_decisions_reviewed(self):
        hand = deal(button=1, choices=[0])
        self.assertEqual(hand.view()["result"], {"ending": "fold", "net_bb": 0.5, "folded": 1, "uncalled_bb": 0.5})
        self.assertEqual(hand.view()["pot_bb"], 1)
        self.assertIsNone(hand.view()["opponent_hole"])
        self.assertEqual(hand.coaching(self.analysis)["decisions"], [])
        hand = deal()
        hand.act(0, 0)
        self.assertEqual(hand.view()["result"]["net_bb"], -0.5)
        self.assertIsNone(hand.view()["opponent_hole"])
        self.assertEqual([r["played"] for r in hand.coaching(self.analysis)["decisions"]], ["Fold"])
        with self.assertRaises(HandConflict):
            hand.act(0, 1)

    def test_custom_open_reraise_bounds_and_review(self):
        hand = deal(choices=[2, 0])
        hand.act(0, {"raise_to_bb": "2.25"})
        view = hand.view()
        self.assertEqual([e["action"] for e in view["history"]], ["Raise to 2.25 BB", "Raise to 4.5 BB"])
        self.assertEqual(view["stacks_bb"], [97.75, 95.5])
        self.assertEqual(view["pot_bb"], 6.75)
        self.assertEqual(view["custom_raise"], {"min_bb": 6.75, "max_bb": 100, "step_bb": 0.01, "verb": "Raise"})
        with self.assertRaises(HandConflict):
            hand.act(0, {"raise_to_bb": 9})
        for invalid in (6.74, 100.01, "6.751", False, "NaN", None, []):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                hand.act(1, {"raise_to_bb": invalid})
        self.assertEqual(hand.view(), view)
        hand.act(1, {"raise_to_bb": 6.75})
        self.assertIsNone(hand.view()["custom_raise"])
        self.assertEqual(hand.view()["result"]["net_bb"], 4.5)
        rows = hand.coaching(self.analysis)["decisions"]
        self.assertEqual([row["played"] for row in rows], ["Raise to 2.25 BB", "Raise to 6.75 BB"])
        self.assertTrue(all(row["played_frequency"] is None for row in rows))
        self.assertAlmostEqual(rows[1]["to_call_bb"], 2.25)

    def test_custom_postflop_bet_from_big_blind(self):
        hand = deal(button=1, choices=[1, 0])
        hand.act(0, 1)
        self.assertEqual(hand.view()["street"], "flop")
        self.assertEqual(hand.view()["custom_raise"], {"min_bb": 1, "max_bb": 99, "step_bb": 0.01, "verb": "Bet"})
        with self.assertRaises(ValueError):
            hand.act(1, {"raise_to_bb": 0.99})
        hand.act(1, {"raise_to_bb": 1.37})
        row = hand.coaching(self.analysis)["decisions"][1]
        self.assertEqual(row["played"], "Bet 1.37 BB")
        self.assertIsNone(row["played_frequency"])

    def test_exact_preset_size_has_same_review_and_history(self):
        shortcut, typed = deal(choices=[0]), deal(choices=[0])
        shortcut.act(0, 3)
        typed.act(0, {"raise_to_bb": 3})
        self.assertEqual(shortcut.state.history, typed.state.history)
        review = typed.coaching(self.analysis)
        self.assertIsNotNone(review["decisions"][0]["played_frequency"])
        self.assertEqual(review, shortcut.coaching(self.analysis))

    def test_custom_shove_and_short_all_in(self):
        hand = deal(choices=[1])
        hand.act(0, {"raise_to_bb": 100})
        self.assertEqual(hand.view()["result"]["ending"], "showdown")
        self.assertEqual(hand.view()["pot_bb"], 200)
        self.assertEqual(hand.coaching(self.analysis)["decisions"][0]["played"], "All-in to 100 BB")
        state = HoldemState(button=1)
        state.act("raise", 120)  # Bot opens to 60 BB, so a full raise would exceed 100 BB.
        hand = PracticeHand(state, TableOpponent("tight"), ScriptedChoices(1))
        self.assertEqual(hand.view()["custom_raise"]["min_bb"], hand.view()["custom_raise"]["max_bb"])
        with self.assertRaises(ValueError):
            hand.act(0, {"raise_to_bb": 99.5})
        hand.act(0, {"raise_to_bb": 100})
        self.assertEqual(hand.view()["result"]["ending"], "showdown")

    def test_cannot_raise_an_opponent_already_all_in(self):
        hand = deal(button=1, choices=[4])
        view = hand.view()
        self.assertIsNone(view["custom_raise"])
        with self.assertRaises(ValueError):
            hand.act(0, {"raise_to_bb": 100})
        self.assertEqual(hand.view(), view)

    def test_real_review_cannot_distinguish_swapped_unseen_deals(self):
        # Same hero AA and public decisions. Opponent cards and future deck differ.
        rows = []
        for prefix in ("2d As 3d Ah", "Ks As Kh Ah 6d 7d 8d"):
            hand = deal(deck=rigged_deck(prefix))
            hand.act(0, 0)
            row, = hand.coaching(self.analysis)["decisions"]
            self.assertEqual(row["played_frequency"], 0)
            self.assertIn("preflop_aa_no_fold", row["rules"])
            self.assertNotEqual(row["recommended"], "Fold")
            rows.append(row)
        self.assertEqual(*rows)

    def test_big_blind_all_in_call_runs_to_river_and_can_split(self):
        # Board plays: Broadway, no flush. Burn cards are at indices 4, 8, 10.
        deck = rigged_deck("2c 3c 4d 5d 6s As Kd Qh 7s Jc 8s Ts")
        hand = deal(button=1, choices=[4], deck=deck)
        self.assertEqual({a["label"] for a in hand.view()["actions"]}, {"Fold", "Call 99 BB"})
        hand.act(0, 1)
        view = hand.view()
        self.assertEqual(view["actions"], [])
        self.assertEqual(len(set(view["board"] + view["hole"] + view["opponent_hole"])), 9)
        self.assertEqual(view["pot_bb"], 200)
        self.assertEqual(view["stacks_bb"], [100, 100])
        self.assertEqual(view["result"], {"ending": "showdown", "hand_ranks": ["straight", "straight"],
                                           "net_bb": 0, "folded": None, "uncalled_bb": 0})
        self.assertEqual(hand.coaching(self.analysis)["decisions"][0]["board"], [])

    def test_four_streets_both_positions_snapshot_history_and_review(self):
        for button in (0, 1):
            hand = deal(button=button, choices=[1] * 4)
            for revision in range(4):
                self.assertIsNone(hand.view()["result"])
                self.assertIsNone(hand.view()["opponent_hole"])
                self.assertEqual(hand.view()["revision"], revision)
                hand.act(revision, 1)
            self.assertEqual(hand.view()["result"]["ending"], "showdown")
            self.assertEqual(sum(hand.view()["stacks_bb"]), 200)
            self.assertEqual(len(hand.view()["history"]), 8)
            self.assertEqual([len(obs.board) for obs, _ in hand.decisions], [0, 3, 4, 5])
            self.assertEqual([len(obs.history) for obs, _ in hand.decisions],
                             [0, 3, 5, 7] if button == 0 else [1, 2, 4, 6])
            self.assertTrue(all(obs.opponent_hole is None and obs.rewards is None for obs, _ in hand.decisions))
            review = hand.coaching(self.analysis)
            self.assertEqual([r["street"] for r in review["decisions"]], ["preflop", "flop", "turn", "river"])
            for row, (obs, _) in zip(review["decisions"], hand.decisions):
                self.assertGreaterEqual(row["frequency"], row["played_frequency"])
                sim = HoldemState.from_observation(obs, np.random.default_rng(7), hand.state.holes[1])
                self.assertEqual(sim.legal_targets(), obs.legal_targets)
            self.assertIs(hand.coaching(Mock()), review)

    def test_public_snapshots_precede_each_bot_action_even_across_streets(self):
        hand = deal(choices=[1, 2])
        turns = hand.act(0, 1)
        self.assertEqual([turn["street"] for turn in turns], ["preflop", "flop"])
        self.assertEqual([len(turn["history"]) for turn in turns], [1, 2])
        self.assertEqual(turns[0]["history"][0]["action"], "Call 0.5 BB")
        self.assertEqual(turns[0]["board"], [])
        self.assertEqual(len(turns[1]["board"]), 3)
        for turn in turns:
            self.assertEqual(turn["actor"], 1)
            self.assertEqual(turn["actions"], [])
            self.assertIsNone(turn["custom_raise"])
            self.assertIsNone(turn["opponent_hole"])
        self.assertEqual(hand.view()["actor"], 0)
        self.assertEqual(hand.view()["history"][-1]["action"], "Bet 1 BB")
        self.assertEqual(deal().act(0, 0), [])
        opening, = deal(button=1, choices=[0]).opening_turns
        self.assertEqual(opening["actor"], 1)
        self.assertIsNone(opening["result"])
        self.assertEqual(opening["history"], [])

    def test_bot_profile_and_safeguards_act_on_its_own_view(self):
        obs = HoldemState(button=1, deck=rigged_deck("2s Ac 4h Ad")).observation(1)
        maniac = TableOpponent("maniac").probabilities(obs)
        station = TableOpponent("calling_station").probabilities(obs)
        self.assertGreater(maniac[2:].sum(), station[2:].sum())
        for mix in (station, maniac):
            self.assertEqual(mix[0], 0)
            self.assertAlmostEqual(mix.sum(), 1)
            self.assertLessEqual(np.count_nonzero(mix[2:]), 2)

    def test_duplicate_submission_and_foreign_state_cannot_change_hand(self):
        service = PlayService(self.analysis)
        start = service.deal({"seat": "button", "opponent": "calling_station"})
        key = {"hand_id": start["hand_id"]}
        args = {**key, "revision": 0, "action": 1}
        latest = service.handle("act", args)
        with self.assertRaises(HandConflict):
            service.handle("act", args)
        self.assertEqual(service.handle("state", key),
                         {field: value for field, value in latest.items() if field != "opponent_turns"})
        with self.assertRaises(ValueError):
            service.handle("act", {**args, "hole": ["As", "Ah"]})
        with self.assertRaises(ValueError):
            service.deal({"seat": "button", "opponent": "invented"})
