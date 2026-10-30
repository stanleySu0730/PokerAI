"""Small PyTorch PPO actor-critic with self-play and an opponent population.

Features: private card, public action history, seat, opponent posterior and
confidence. Monte Carlo hand returns are advantages (gamma=1); these short
episodes need no GAE/bootstrap. Both legal actions are available at every
decision. Updates use clipped likelihood ratios, value loss and entropy.
"""
from pathlib import Path
import json
import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical
from .game import CARDS, DEALS, HISTORIES, TERMINALS, TablePolicy, actor, info_key, observe, payoff
from .opponents import OpponentModel, profiles

INPUT_DIM = 16

def encode(card, history, player, model=None):
    x = np.zeros(INPUT_DIM, dtype=np.float32)
    x[card] = 1
    x[3 + HISTORIES.index(history)] = 1
    x[7 + player] = 1
    x[9:15] = model.weights if model is not None else np.ones(6) / 6
    x[15] = model.confidence if model is not None else 0
    return x


class ActorCritic(nn.Module):
    def __init__(self, hidden=64):
        super().__init__()
        self.hidden = hidden
        self.body = nn.Sequential(nn.Linear(INPUT_DIM, hidden), nn.Tanh(), nn.Linear(hidden, hidden), nn.Tanh())
        self.actor = nn.Linear(hidden, 2)
        self.critic = nn.Linear(hidden, 1)

    def forward(self, x):
        h = self.body(x)
        return self.actor(h), self.critic(h).squeeze(-1)

    @torch.no_grad()
    def table(self, model=None):
        keys = [(c, h, actor(h)) for h in HISTORIES for c in CARDS]
        xs = torch.from_numpy(np.stack([encode(c, h, s, model) for c, h, s in keys]))
        logits, _ = self(xs)
        probs = logits.softmax(-1).cpu().numpy()
        return TablePolicy({info_key(c, h): p.tolist() for (c, h, _), p in zip(keys, probs)})


def train_ppo(baseline, updates=40, hands_per_update=512, seed=7, lr=3e-4,
              clip=0.2, epochs=4, output="checkpoints/ppo.pt", report_every=10):
    if updates < 1 or hands_per_update < 2 or epochs < 1:
        raise ValueError("Positive updates/epochs and at least two hands are required")
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    rng = np.random.default_rng(seed)
    net = ActorCritic()
    optimizer = torch.optim.Adam(net.parameters(), lr=lr)
    candidates = profiles(baseline)
    log = []
    model = OpponentModel(baseline)
    for update in range(1, updates + 1):
        # Frozen opponent snapshot throughout a rollout; no updates while collecting.
        selfplay = net.table()
        opponent = selfplay if rng.random() < 0.3 else candidates[int(rng.integers(len(candidates)))]
        model = OpponentModel(baseline)  # explicit new opponent session
        samples = []
        returns = []
        for hand in range(hands_per_update):
            hero = hand % 2
            cards = DEALS[int(rng.integers(len(DEALS)))]
            history = ""
            trajectory = []
            while history not in TERMINALS:
                seat = actor(history)
                if seat == hero:
                    x = encode(cards[hero], history, hero, model)
                    with torch.no_grad():
                        logits, value = net(torch.from_numpy(x).unsqueeze(0))
                        probs = logits.softmax(-1)[0].numpy()
                    action = int(rng.choice(2, p=probs))
                    trajectory.append((x, action, float(np.log(probs[action])), value.item()))
                else:
                    action = int(rng.choice(2, p=opponent.probabilities(cards[seat], history, seat)))
                history += "cb"[action]
            reward = payoff(cards, history, hero)
            returns.append(reward)
            samples.extend((x, a, lp, v, reward) for x, a, lp, v in trajectory)
            model.update(observe(cards, history, hero))
        xs = torch.from_numpy(np.stack([s[0] for s in samples]))
        actions = torch.tensor([s[1] for s in samples])
        old_log_probs = torch.tensor([s[2] for s in samples], dtype=torch.float32)
        old_values = torch.tensor([s[3] for s in samples], dtype=torch.float32)
        targets = torch.tensor([s[4] for s in samples], dtype=torch.float32)
        advantages = targets - old_values
        advantages = (advantages - advantages.mean()) / (advantages.std(unbiased=False) + 1e-8)
        losses, kls = [], []
        for _ in range(epochs):
            order = torch.randperm(len(samples))
            for indices in order.split(128):
                logits, values = net(xs[indices])
                dist = Categorical(logits=logits)
                new_log_probs = dist.log_prob(actions[indices])
                ratio = (new_log_probs - old_log_probs[indices]).exp()
                objective = torch.minimum(ratio * advantages[indices],
                                          ratio.clamp(1 - clip, 1 + clip) * advantages[indices])
                loss = -objective.mean() + 0.5 * (values - targets[indices]).square().mean() - 0.01 * dist.entropy().mean()
                optimizer.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                optimizer.step()
                losses.append(loss.item())
                kls.append((old_log_probs[indices] - new_log_probs).mean().item())
        row = {"update": update, "hands": update * hands_per_update,
               "mean_return_chips": float(np.mean(returns)), "loss": float(np.mean(losses)),
               "sample_kl": float(np.mean(kls))}
        log.append(row)
        if update == 1 or update % report_every == 0 or update == updates:
            print(f"PPO {update}/{updates}: return={row['mean_return_chips']:.3f}, loss={row['loss']:.3f}", flush=True)
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": net.state_dict(), "hidden": net.hidden, "input_dim": INPUT_DIM,
                "seed": seed, "updates": updates, "hands_per_update": hands_per_update}, path)
    path.with_suffix(".training.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    return net, log


def load_ppo(path):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if checkpoint["input_dim"] != INPUT_DIM:
        raise ValueError("Checkpoint feature schema mismatch")
    net = ActorCritic(checkpoint["hidden"])
    net.load_state_dict(checkpoint["state_dict"])
    net.eval()
    torch.set_num_threads(1)
    return net
