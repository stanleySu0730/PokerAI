import tempfile
from pathlib import Path
import unittest
import numpy as np
import torch
from pokerai.game import HISTORIES, CARDS, actor, equilibrium
from pokerai.ppo import ActorCritic, encode, load_ppo, train_ppo


class PPOTests(unittest.TestCase):
    def test_encoder_has_only_hero_card(self):
        x = encode(2, "cb", 0)
        self.assertEqual(len(x), 16)
        self.assertEqual(float(x[:3].sum()), 1)
        self.assertEqual(x[2], 1)

    def test_training_changes_weights_and_roundtrips(self):
        torch.manual_seed(9)
        initial = ActorCritic().actor.weight.detach().clone()
        temp_root = Path(__file__).resolve().parent / ".tmp"
        temp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp_root) as directory:
            path = Path(directory) / "ppo.pt"
            net, rows = train_ppo(equilibrium(), updates=2, hands_per_update=64, seed=9, output=path)
            self.assertFalse(torch.equal(initial, net.actor.weight))
            self.assertTrue(all(np.isfinite(r["loss"]) for r in rows))
            loaded = load_ppo(path)
            for h in HISTORIES:
                for c in CARDS:
                    a = net.table().probabilities(c, h, actor(h))
                    b = loaded.table().probabilities(c, h, actor(h))
                    np.testing.assert_allclose(a, b)


if __name__ == "__main__":
    unittest.main()
