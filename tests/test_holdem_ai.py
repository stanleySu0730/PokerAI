import tempfile
import json
from itertools import combinations
from pathlib import Path
import unittest
import numpy as np
import torch
from pokerai.holdem.engine import HoldemState, N_ACTIONS
from pokerai.holdem.neural import HoldemActorCritic, NeuralPolicy, encode, load_holdem_ppo, train_holdem_ppo
from pokerai.holdem.opponent import HoldemOpponentModel
from pokerai.holdem.policies import PROFILE_NAMES, HeuristicPolicy, info_key
from pokerai.holdem.search import ChanceSampledSearch, train_blueprint, load_blueprint
from pokerai.holdem.agent import HoldemAdaptiveAgent
from pokerai.holdem.training import preflop_class


class HoldemAITests(unittest.TestCase):
    def test_preflop_coverage_distinguishes_all_169_starting_hand_classes(self):
        classes = {preflop_class(hole) for hole in combinations(range(52), 2)}
        self.assertEqual(len(classes), 169)
        self.assertEqual(sum(len(name) == 2 for name in classes), 13)
        self.assertEqual(sum(name.endswith("s") for name in classes), 78)
        self.assertEqual(sum(name.endswith("o") for name in classes), 78)

    def test_all_policies_mask_illegal_actions(self):
        rng = np.random.default_rng(22)
        net = HoldemActorCritic()
        policies = [HeuristicPolicy(n) for n in PROFILE_NAMES] + [NeuralPolicy(net)]
        for hand in range(25):
            state = HoldemState(seed=hand, stacks=40)
            while not state.terminal:
                obs = state.observation()
                for policy in policies:
                    probs = policy.probabilities(obs)
                    self.assertAlmostEqual(float(probs.sum()), 1, places=6)
                    self.assertTrue(np.all(probs[~obs.legal_mask] == 0))
                    self.assertTrue(np.all(probs >= 0))
                state.step(int(rng.choice(np.flatnonzero(obs.legal_mask))))

    def test_encoder_has_only_private_and_public_cards(self):
        state = HoldemState(seed=9)
        obs = state.observation()
        features = encode(obs)
        self.assertEqual(features.shape, (197,))
        self.assertEqual(set(np.flatnonzero(features[:52])), set(obs.hole))
        self.assertEqual(float(features[52:104].sum()), 0)
        self.assertTrue(np.all(features[list(state.holes[1 - obs.player])] == 0))

    def test_search_reproducible_and_independent_of_real_hidden_deal(self):
        state = HoldemState(seed=9, stacks=20)
        obs = state.observation()
        a = ChanceSampledSearch(17).solve(obs, samples=3, depth=2)
        changed = state.clone()
        other = [c for c in range(52) if c not in obs.hole]
        changed.holes[1 - obs.player] = tuple(other[-2:])
        changed.deck.reverse()
        self.assertEqual(obs, changed.observation())
        b = ChanceSampledSearch(17).solve(changed.observation(), samples=3, depth=2)
        np.testing.assert_allclose(a, b)
        self.assertTrue(np.all(a[~obs.legal_mask] == 0))
        self.assertAlmostEqual(float(a.sum()), 1)
        self.assertEqual(info_key(obs), info_key(changed.observation()))

    def test_sampled_ranges_respect_card_blockers(self):
        state = HoldemState(seed=14)
        state.step(1); state.step(1)
        obs = state.observation()
        model = HoldemOpponentModel(particles=16)
        for hole in model.sample_holes(obs, np.random.default_rng(1), 30):
            self.assertEqual(len(set(hole)), 2)
            self.assertFalse(set(hole) & set((*obs.hole, *obs.board)))

    def test_model_marginalizes_folded_card(self):
        state = HoldemState(seed=2)
        state.step(0)
        obs = state.observation(1)
        self.assertIsNone(obs.opponent_hole)
        a, b = HoldemOpponentModel(particles=32), HoldemOpponentModel(particles=32)
        a.update_hand(obs, np.random.default_rng(23))
        changed = state.clone()
        changed.holes[0] = (48, 49)
        b.update_hand(changed.observation(1), np.random.default_rng(23))
        np.testing.assert_allclose(a.weights, b.weights)
        self.assertEqual(a.hands, 1)
        self.assertEqual(a.observed_actions, 1)

    def test_adaptive_agent_plays_full_hand_and_observes_showdown(self):
        state = HoldemState(seed=18, stacks=12)
        ai = HoldemAdaptiveAgent(samples=2, seed=19)
        while not state.terminal:
            obs = state.observation()
            probs = ai.probabilities(obs) if obs.player == 0 else HeuristicPolicy("calling_station").probabilities(obs)
            state.step(int(np.argmax(probs)))
        ai.update_hand(state.observation(0))
        self.assertGreater(ai.decisions, 0)
        self.assertEqual(sum(state.rewards), 0)

    def test_blueprint_and_neural_checkpoint_roundtrips(self):
        root = Path(__file__).resolve().parent / ".tmp"
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as directory:
            path = Path(directory)
            blueprint = train_blueprint(hands=2, samples=1, output=path / "cfr.json")
            blueprint_metadata = json.loads((path / "cfr.json").read_text(encoding="utf-8"))
            self.assertEqual(blueprint_metadata["stack_bb"], 100)
            self.assertGreater(blueprint_metadata["training_coverage"]["decisions_by_street"]["preflop"], 0)
            self.assertEqual(sum(blueprint_metadata["node_support"].values()),
                             sum(blueprint_metadata["training_coverage"]["decisions_by_street"].values()))
            self.assertEqual(blueprint_metadata["node_support_schema"], 1)
            restored = load_blueprint(path / "cfr.json")
            self.assertEqual(blueprint.table, restored.table)
            self.assertEqual(blueprint.node_support, restored.node_support)
            self.assertEqual(blueprint.prior_decisions, restored.prior_decisions)
            torch.manual_seed(5)
            original = HoldemActorCritic().actor.weight.detach().clone()
            net, log = train_holdem_ppo(updates=2, hands_per_update=8, seed=5,
                                        teacher=blueprint, distill_hands=4, output=path / "ppo.pt")
            self.assertTrue(all(np.isfinite(row["loss"]) for row in log))
            self.assertFalse(torch.equal(original, net.actor.weight))
            loaded = load_holdem_ppo(path / "ppo.pt")
            metadata = loaded.checkpoint_metadata
            self.assertEqual(metadata["stack_bb"], 100)
            self.assertTrue(metadata["starts_preflop"])
            coverage = metadata["training_coverage"]
            self.assertEqual(sum(row["decisions_by_street"]["preflop"] for row in log),
                             coverage["decisions_by_street"]["preflop"])
            self.assertGreater(coverage["preflop_decisions_by_position"]["small_blind"], 0)
            self.assertGreater(coverage["preflop_decisions_by_position"]["big_blind"], 0)
            self.assertGreater(metadata["distillation_coverage"]["decisions_by_street"]["preflop"], 0)
            obs = HoldemState(seed=7).observation()
            np.testing.assert_allclose(NeuralPolicy(net).probabilities(obs), NeuralPolicy(loaded).probabilities(obs))


if __name__ == "__main__":
    unittest.main()
