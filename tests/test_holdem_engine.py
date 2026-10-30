import unittest
import copy
import numpy as np
from pokerai.holdem.cards import card, evaluate, reference_rank7
from pokerai.holdem.engine import HoldemState


def cards(text):
    return tuple(card(c) for c in text.split())


def custom_deck(h0, h1, board):
    # Button=0; deal BB, SB, BB, SB. Include burns before each street.
    used = set((*h0, *h1, *board))
    rest = [c for c in range(52) if c not in used]
    burns = rest[:3]
    prefix = [h1[0], h0[0], h1[1], h0[1], burns[0], *board[:3], burns[1], board[3], burns[2], board[4]]
    return prefix + [c for c in range(52) if c not in prefix]


class RankingTests(unittest.TestCase):
    def test_categories_and_wheel(self):
        hands = ["As Kd 9c 7s 5d 3h 2c", "As Ad Kc Qs 9d 5h 2c", "As Ad Kc Ks 9d 5h 2c",
                 "As Ad Ac Ks 9d 5h 2c", "As 2d 3c 4s 5d Kh Qc", "As Js 9s 7s 3s Kd Qc",
                 "As Ad Ac Ks Kd 5h 2c", "As Ad Ac Ah Kd 5h 2c", "As 2s 3s 4s 5s Kh Qc"]
        self.assertEqual([evaluate(cards(h))[0] for h in hands], list(range(9)))
        self.assertEqual(evaluate(cards(hands[4])), (4, 5))
        self.assertEqual(evaluate(cards(hands[8])), (8, 5))

    def test_two_trips_full_house_and_three_pairs(self):
        self.assertEqual(evaluate(cards("As Ad Ac Ks Kd Kh 2c")), (6, 14, 13))
        self.assertEqual(evaluate(cards("As Ad Ks Kd Qs Qd 2c")), (2, 14, 13, 12))

    def test_direct_evaluator_matches_independent_best_five(self):
        rng = np.random.default_rng(8)
        for _ in range(500):
            hand = rng.choice(52, 7, replace=False).tolist()
            self.assertEqual(evaluate(hand), reference_rank7(hand))


class EngineTests(unittest.TestCase):
    def test_branch_copy_matches_deepcopy_through_complete_legal_hands(self):
        rng = np.random.default_rng(31)
        for hand in range(40):
            state = HoldemState(seed=hand, stacks=(200, 153), button=hand % 2)
            while not state.terminal:
                for action in np.flatnonzero(state.observation().legal_mask):
                    branch, reference = state.clone(), copy.deepcopy(state)
                    branch.step(int(action))
                    reference.step(int(action))
                    self.assertEqual(branch.__dict__, reference.__dict__)
                state.step(int(rng.choice(np.flatnonzero(state.observation().legal_mask))))

    def test_branch_copy_does_not_share_mutable_containers(self):
        state = HoldemState()
        state.step(1)
        original = copy.deepcopy(state.__dict__)
        branch = state.clone()
        for name in ("stacks", "holes", "deck", "board", "contributions", "street_contributions", "history"):
            self.assertIsNot(getattr(branch, name), getattr(state, name))
            getattr(branch, name).clear()
        branch.pending.clear()
        self.assertEqual(state.__dict__, original)

    def test_button_and_big_blind_option(self):
        state = HoldemState(seed=7)
        self.assertEqual(state.actor, 0)
        self.assertEqual(state.stacks, [199, 198])
        state.step(1)
        self.assertEqual(state.actor, 1)
        self.assertEqual(state.street, 0)
        self.assertEqual(state.observation().to_call, 0)
        state.step(1)
        self.assertEqual(state.street, 1)
        self.assertEqual(state.actor, 1)
        self.assertEqual(len(state.board), 3)

    def test_check_through_all_streets(self):
        state = HoldemState(seed=5)
        while not state.terminal:
            state.step(1)
        self.assertEqual([e.street for e in state.history], [0, 0, 1, 1, 2, 2, 3, 3])
        self.assertEqual(len(state.board), 5)
        self.assertEqual(sum(state.rewards), 0)

    def test_fold_blinds_net_payoff(self):
        state = HoldemState()
        state.step(0)
        self.assertEqual(state.rewards, (-1.0, 1.0))
        self.assertIsNone(state.observation(1).opponent_hole)

    def test_arbitrary_raise_and_minimum_reraise(self):
        state = HoldemState()
        state.act("raise", 7)
        self.assertEqual(state.last_full_raise, 5)
        with self.assertRaises(ValueError):
            state.act("raise", 11)
        state.act("raise", 12)
        self.assertEqual(state.current_bet, 12)
        state.act("call")
        self.assertEqual(state.street, 1)
        self.assertEqual(state.pot, 24)

    def test_short_allin_raise_and_no_reopening(self):
        state = HoldemState(stacks=(200, 9))
        state.act("raise", 7)
        state.act("raise", 9)
        self.assertEqual(state.last_full_raise, 5)
        mask = state.observation().legal_mask
        self.assertEqual(mask.tolist(), [True, True, False, False, False])
        state.act("call")
        self.assertTrue(state.terminal)
        self.assertEqual(len(state.board), 5)

    def test_unequal_allin_refunds_unmatched_chips(self):
        h0, h1 = cards("As Ad"), cards("Ks Kd")
        deck = custom_deck(h0, h1, cards("2c 4d 7h 9s Jc"))
        state = HoldemState(stacks=(200, 30), deck=deck)
        state.step(4)
        state.step(1)
        self.assertTrue(state.terminal)
        self.assertEqual(state.rewards, (30.0, -30.0))
        self.assertEqual(state.stacks, [230, 0])

    def test_tie_plays_the_board(self):
        h0, h1 = cards("2c 3d"), cards("4c 5d")
        state = HoldemState(deck=custom_deck(h0, h1, cards("As Ks Qs Js Ts")))
        state.step(4); state.step(1)
        self.assertEqual(state.rewards, (0.0, 0.0))
        self.assertEqual(state.observation(0).opponent_hole, h1)

    def test_allin_blinds(self):
        for starting in ((1, 1), (1, 200), (200, 1), (2, 2)):
            state = HoldemState(stacks=starting)
            while not state.terminal:
                state.step(1)
            self.assertEqual(sum(state.rewards), 0)
            self.assertEqual(sum(state.stacks), sum(starting))

    def test_simulation_only_uses_observed_cards(self):
        state = HoldemState()
        obs = state.observation()
        available = [c for c in range(52) if c not in (*obs.hole, *obs.board)]
        simulated = HoldemState.from_observation(obs, np.random.default_rng(3), available[:2])
        self.assertEqual(simulated.holes[obs.player], obs.hole)
        self.assertEqual(simulated.holes[1 - obs.player], tuple(available[:2]))
        self.assertEqual(simulated.observation().stacks, obs.stacks)
        self.assertNotEqual(simulated.deck, state.deck)
        self.assertFalse(hasattr(obs, "deck"))
        self.assertIsNone(obs.opponent_hole)

    def test_random_legal_hands_conserve_chips(self):
        rng = np.random.default_rng(19)
        for hand in range(600):
            starting = (int(rng.integers(1, 400)), int(rng.integers(1, 400)))
            state = HoldemState(seed=hand, stacks=starting, button=hand % 2)
            steps = 0
            while not state.terminal:
                obs = state.observation()
                self.assertEqual(sum(state.stacks) + state.pot, sum(starting))
                self.assertEqual(len(set((*state.holes[0], *state.holes[1], *state.board))), 4 + len(state.board))
                state.step(int(rng.choice(np.flatnonzero(obs.legal_mask))))
                steps += 1
                self.assertLess(steps, 250)
            self.assertEqual(sum(state.stacks), sum(starting))
            self.assertEqual(sum(state.rewards), 0)


if __name__ == "__main__":
    unittest.main()
