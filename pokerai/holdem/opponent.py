"""Bayesian type inference and importance-resampled opponent-card ranges.

Likelihoods use public opponent actions and possible private hands. At a
showdown the revealed hand may be used; a fold always marginalizes cards.
Finite particles and a synthetic type library make this approximate.
"""
import numpy as np
from functools import lru_cache
from .policies import PROFILE_NAMES, masked_normalize, style_probabilities, strength


@lru_cache(maxsize=65536)
def event_logs(hole, event):
    value = strength(hole, event.board)
    result = []
    for name in PROFILE_NAMES:
        probs = style_probabilities(name, hole, event.board, event.to_call, event.pot,
                                    event.stacks[event.player], event.legal_mask, value)
        probability = probs[event.abstract_action] if event.abstract_action is not None else (
            probs[0] if event.kind == "fold" else probs[1] if event.kind == "call" else probs[2:].sum())
        result.append(float(np.log(max(probability, 1e-12))))
    return tuple(result)


def event_probability(name, hole, event):
    return float(np.exp(event_logs(tuple(hole), event)[PROFILE_NAMES.index(name)]))


def likelihoods(hole, events):
    logs = np.zeros(len(PROFILE_NAMES))
    for event in events:
        logs += event_logs(tuple(hole), event)
    return logs


class HoldemOpponentModel:
    def __init__(self, forgetting=0.97, particles=64):
        if not 0 < forgetting <= 1 or particles < 2:
            raise ValueError("Invalid forgetting/particle count")
        self.weights = np.ones(len(PROFILE_NAMES)) / len(PROFILE_NAMES)
        self.forgetting, self.particles = forgetting, particles
        self.hands = 0
        self.observed_actions = 0

    @property
    def confidence(self):
        entropy = -np.sum(self.weights * np.log(np.maximum(self.weights, 1e-12)))
        return float((1 - entropy / np.log(len(self.weights))) * self.observed_actions / (self.observed_actions + 25))

    @staticmethod
    def candidate_hands(obs, rng, count):
        available = [c for c in range(52) if c not in (*obs.hole, *obs.board)]
        return [tuple(int(c) for c in rng.choice(available, 2, replace=False)) for _ in range(count)]

    def sample_holes(self, obs, rng, count):
        candidates = self.candidate_hands(obs, rng, max(self.particles, count * 4))
        events = [e for e in obs.history if e.player != obs.player]
        logs = np.array([likelihoods(hole, events) for hole in candidates])
        maximum = float(logs.max())
        mass = (np.exp(logs - maximum) * self.weights).sum(axis=1)
        mass /= mass.sum()
        indices = rng.choice(len(candidates), size=count, p=mass)
        return [candidates[int(i)] for i in indices]

    def update_hand(self, obs, rng):
        if not obs.terminal:
            raise ValueError("Opponent inference requires a completed hand")
        events = [e for e in obs.history if e.player != obs.player]
        if not events:
            return
        candidates = [obs.opponent_hole] if obs.opponent_hole is not None else self.candidate_hands(obs, rng, self.particles)
        logs = np.array([likelihoods(hole, events) for hole in candidates])
        evidence = np.exp(logs - logs.max()).mean(axis=0)
        posterior = self.weights ** self.forgetting * np.maximum(evidence, 1e-12)
        posterior /= posterior.sum()
        self.weights = 0.998 * posterior + 0.002 / len(posterior)
        self.hands += 1
        self.observed_actions += len(events)

    def probabilities(self, obs):
        # Conditional type weights for this simulated opponent's own hand.
        events = [e for e in obs.history if e.player == obs.player]
        logs = likelihoods(obs.hole, events)
        weights = self.weights * np.exp(logs - logs.max())
        weights /= weights.sum()
        value = strength(obs.hole, obs.board)
        mask = obs.legal_mask
        to_call, pot, stack = obs.to_call, obs.pot, obs.stacks[obs.player]
        probs = sum(w * style_probabilities(name, obs.hole, obs.board, to_call, pot, stack, mask, value)
                    for w, name in zip(weights, PROFILE_NAMES) if w != 0)
        return masked_normalize(probs, mask)

    def summary(self):
        return {"hands": self.hands, "observed_actions": self.observed_actions,
                "confidence": self.confidence, "posterior": dict(zip(PROFILE_NAMES, self.weights.tolist()))}
