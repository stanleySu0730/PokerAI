"""Hold'em actor-critic: raw private/public cards, action history, and opponent posterior."""
from pathlib import Path
import copy
import json
import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical
from .engine import HoldemState, N_ACTIONS, call_pot_odds
from .opponent import HoldemOpponentModel
from .policies import HeuristicPolicy, PROFILE_NAMES, draws, strength, masked_normalize
from .sanity import policy_action_mask, POKER_SANITY_VERSION
from .training import TrainingCoverage
from .config import DEFAULT_STACK, DEFAULT_CHECKPOINT

INPUT_DIM = 197


def encode(obs, model=None):
    if len(obs.hole) != 2:
        raise ValueError("Only the acting player's two hole cards are encoded")
    features = np.zeros(INPUT_DIM, dtype=np.float32)
    features[list(obs.hole)] = 1
    for c in obs.board:
        features[52 + c] = 1
    features[104 + obs.street] = 1
    p, q = obs.player, 1 - obs.player
    total = sum(obs.starting_stacks)
    fd, sd = draws(obs.hole, obs.board)
    board_ranks = [c // 4 for c in obs.board]
    features[108:126] = [obs.stacks[p] / obs.starting_stacks[p], obs.stacks[q] / obs.starting_stacks[q],
                         obs.pot / total, obs.to_call / total, obs.contributions[p] / total,
                         obs.contributions[q] / total, obs.street_contributions[p] / total,
                         obs.last_full_raise / total, float(p == obs.button),
                         min(5, min(obs.stacks) / max(obs.pot, obs.big_blind)) / 5,
                         strength(obs.hole, obs.board), fd, sd,
                         float(len(set(board_ranks)) < len(board_ranks)),
                         max((sum(c % 4 == s for c in obs.board) for s in range(4)), default=0) / 5,
                         float(obs.to_call > 0), call_pot_odds(obs.to_call, obs.pot, obs.stacks[p]),
                         min(obs.stacks) / max(obs.starting_stacks)]
    recent = obs.history[-8:]
    offset = 126 + (8 - len(recent)) * 8
    for event in recent:
        features[offset:offset + 8] = [float(event.player == p), event.street / 3,
                                       float(event.kind == "fold"), float(event.kind == "call"),
                                       float(event.kind == "raise"), (event.raise_to or 0) / total,
                                       event.pot / total, float(event.to_call > 0)]
        offset += 8
    features[190:196] = model.weights if model is not None else np.ones(6) / 6
    features[196] = model.confidence if model is not None else 0
    return features


class HoldemActorCritic(nn.Module):
    def __init__(self, hidden=128):
        super().__init__()
        self.hidden = hidden
        self.body = nn.Sequential(nn.Linear(INPUT_DIM, hidden), nn.Tanh(), nn.Linear(hidden, hidden), nn.Tanh())
        self.actor = nn.Linear(hidden, N_ACTIONS)
        self.critic = nn.Linear(hidden, 1)

    def forward(self, xs, masks):
        representation = self.body(xs)
        logits = self.actor(representation).masked_fill(~masks.bool(), -1e9)
        return logits, self.critic(representation).squeeze(-1)


class NeuralPolicy:
    def __init__(self, network, model=None):
        self.network, self.model = network, model

    @torch.no_grad()
    def probabilities(self, obs):
        xs = torch.from_numpy(encode(obs, self.model)).unsqueeze(0)
        mask = torch.from_numpy(policy_action_mask(obs)).unsqueeze(0)
        logits, _ = self.network(xs, mask)
        return logits.softmax(-1)[0].numpy().astype(np.float64)


def distill(network, teacher, rng, stack, hands=100, epochs=4):
    """Behavior-clone an initial policy before PPO; not an equilibrium claim."""
    xs, masks, targets = [], [], []
    coverage = TrainingCoverage()
    for hand in range(hands):
        state = HoldemState(seed=int(rng.integers(2**31)), stacks=stack, button=hand % 2)
        while not state.terminal:
            obs = state.observation()
            coverage.observe(obs)
            mask = policy_action_mask(obs)
            probs = masked_normalize(teacher.probabilities(obs), mask)
            xs.append(encode(obs)); masks.append(mask); targets.append(probs)
            state.step(int(rng.choice(N_ACTIONS, p=probs)))
    if not xs:
        return coverage.summary()
    xs, masks, targets = torch.from_numpy(np.stack(xs)), torch.from_numpy(np.stack(masks)), torch.tensor(np.stack(targets), dtype=torch.float32)
    optimizer = torch.optim.Adam(network.parameters(), lr=1e-3)
    for _ in range(epochs):
        for indices in torch.randperm(len(xs)).split(128):
            logits, _ = network(xs[indices], masks[indices])
            loss = -(targets[indices] * logits.log_softmax(-1)).sum(-1).mean()
            optimizer.zero_grad(); loss.backward(); optimizer.step()
    return coverage.summary()


def train_holdem_ppo(updates=40, hands_per_update=64, stack=DEFAULT_STACK, seed=7,
                     teacher=None, distill_hands=100, output=DEFAULT_CHECKPOINT):
    if updates < 1 or hands_per_update < 2 or stack < 4:
        raise ValueError("Positive updates, >=2 hands/update and stack >=4 required")
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    rng = np.random.default_rng(seed)
    net = HoldemActorCritic()
    teacher = teacher or HeuristicPolicy()
    distillation_coverage = distill(net, teacher, rng, stack, hands=distill_hands)
    optimizer = torch.optim.Adam(net.parameters(), lr=3e-4)
    opponents = [HeuristicPolicy(n) for n in PROFILE_NAMES]
    rows = []
    coverage = TrainingCoverage()
    for update in range(1, updates + 1):
        frozen = NeuralPolicy(copy.deepcopy(net).eval())
        opponent = frozen if rng.random() < 0.35 else opponents[int(rng.integers(len(opponents)))]
        model = HoldemOpponentModel(particles=16)
        trajectory, rewards = [], []
        update_coverage = TrainingCoverage()
        for hand in range(hands_per_update):
            hero = hand % 2
            state = HoldemState(seed=int(rng.integers(2**31)), stacks=stack, button=(hand // 2) % 2)
            samples = []
            while not state.terminal:
                obs = state.observation()
                if obs.player == hero:
                    coverage.observe(obs)
                    update_coverage.observe(obs)
                    x, mask = encode(obs, model), policy_action_mask(obs)
                    with torch.no_grad():
                        logits, value = net(torch.from_numpy(x).unsqueeze(0), torch.from_numpy(mask).unsqueeze(0))
                        probs = logits.softmax(-1)[0].numpy().astype(float)
                        probs /= probs.sum()
                    action = int(rng.choice(N_ACTIONS, p=probs))
                    samples.append((x, mask, action, float(np.log(max(probs[action], 1e-12))), value.item()))
                else:
                    probs = opponent.probabilities(obs)
                    action = int(rng.choice(N_ACTIONS, p=probs / probs.sum()))
                state.step(action)
            reward = state.rewards[hero] / stack
            rewards.append(state.rewards[hero] / state.big_blind)
            trajectory.extend((*sample, reward) for sample in samples)
            model.update_hand(state.observation(hero), rng)
        xs = torch.from_numpy(np.stack([s[0] for s in trajectory]))
        masks = torch.from_numpy(np.stack([s[1] for s in trajectory]))
        actions = torch.tensor([s[2] for s in trajectory])
        old_lp = torch.tensor([s[3] for s in trajectory], dtype=torch.float32)
        values = torch.tensor([s[4] for s in trajectory], dtype=torch.float32)
        targets = torch.tensor([s[5] for s in trajectory], dtype=torch.float32)
        advantage = targets - values
        advantage = (advantage - advantage.mean()) / (advantage.std(unbiased=False) + 1e-8)
        losses = []
        for _ in range(4):
            for indices in torch.randperm(len(trajectory)).split(128):
                logits, prediction = net(xs[indices], masks[indices])
                dist = Categorical(logits=logits)
                ratio = (dist.log_prob(actions[indices]) - old_lp[indices]).exp()
                objective = torch.minimum(ratio * advantage[indices], ratio.clamp(0.8, 1.2) * advantage[indices])
                loss = -objective.mean() + 0.5 * (prediction - targets[indices]).square().mean() - 0.01 * dist.entropy().mean()
                optimizer.zero_grad(); loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                optimizer.step()
                losses.append(loss.item())
        row = {"update": update, "hands": update * hands_per_update, "mean_bb_per_hand": float(np.mean(rewards)),
               "loss": float(np.mean(losses)), "opponent": "frozen_selfplay" if opponent is frozen else opponent.name,
               "decisions_by_street": dict(update_coverage.decisions),
               "preflop_decisions_by_position": dict(update_coverage.preflop_positions),
               "preflop_classes_seen_cumulative": len(coverage.preflop_classes)}
        rows.append(row)
        if update == 1 or update % 5 == 0 or update == updates:
            print(f"Hold'em PPO {update}/{updates}: return={row['mean_bb_per_hand']:+.3f} bb/hand, "
                  f"loss={row['loss']:.3f}, preflop decisions={update_coverage.decisions['preflop']}, "
                  f"classes={len(coverage.preflop_classes)}/169", flush=True)
    path = Path(output); path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"game": "heads_up_no_limit_holdem", "schema": 1, "input_dim": INPUT_DIM,
                "hidden": net.hidden, "state_dict": net.state_dict(), "seed": seed,
                "updates": updates, "hands_per_update": hands_per_update, "stack_chips": stack,
                "big_blind": 2, "stack_bb": stack / 2, "starts_preflop": True,
                "training_coverage": coverage.summary(), "distillation_coverage": distillation_coverage,
                "distill_hands": distill_hands, "teacher": type(teacher).__name__,
                "poker_sanity_version": POKER_SANITY_VERSION}, path)
    path.with_suffix(".training.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return net.eval(), rows


def load_holdem_ppo(path=DEFAULT_CHECKPOINT):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if checkpoint.get("game") != "heads_up_no_limit_holdem" or checkpoint["input_dim"] != INPUT_DIM:
        raise ValueError("Not a compatible Hold'em neural checkpoint")
    net = HoldemActorCritic(checkpoint["hidden"])
    net.load_state_dict(checkpoint["state_dict"])
    net.checkpoint_metadata = {key: value for key, value in checkpoint.items() if key != "state_dict"}
    torch.set_num_threads(1)
    return net.eval()
