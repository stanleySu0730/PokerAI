"""Chance-sampled MCCFR: sample deals, enumerate decision branches.

Sampling chance from its true uniform distribution cancels the chance
importance weight. Regrets use opponent reach; the average uses own reach.
Online refinement solves from the game root against a frozen modeled
opponent, avoiding a hidden-card oracle or unsafe perfect-information search.
This is not a safe subgame-solving algorithm.
"""
from dataclasses import dataclass, field
import numpy as np
from .game import DEALS, TERMINALS, TablePolicy, actor, info_key, normalize, payoff


@dataclass
class Node:
    regrets: np.ndarray = field(default_factory=lambda: np.zeros(2))
    strategy_sum: np.ndarray = field(default_factory=lambda: np.zeros(2))

    def strategy(self):
        return normalize(np.maximum(self.regrets, 0))

    def average(self):
        return normalize(self.strategy_sum)


class MCCFR:
    def __init__(self, seed=7, fixed_opponent=None, hero_seat=None, initial=None):
        if (fixed_opponent is None) != (hero_seat is None):
            raise ValueError("A fixed opponent requires a hero seat")
        self.rng = np.random.default_rng(seed)
        self.nodes: dict[str, Node] = {}
        self.fixed_opponent = fixed_opponent
        self.hero_seat = hero_seat
        self.initial = initial
        self.iterations = 0

    def _walk(self, cards, history, reach, updating):
        if history in TERMINALS:
            return payoff(cards, history, updating)
        seat = actor(history)
        key = info_key(cards[seat], history)
        if self.fixed_opponent is not None and seat != self.hero_seat:
            strategy = self.fixed_opponent.probabilities(cards[seat], history, seat)
            node = None
        else:
            node = self.nodes.setdefault(key, Node())
            if self.initial is not None and not np.any(node.regrets):
                strategy = self.initial.probabilities(cards[seat], history, seat)
            else:
                strategy = node.strategy()
        values = np.empty(2)
        for a in range(2):
            next_reach = list(reach)
            next_reach[seat] *= strategy[a]
            values[a] = self._walk(cards, history + "cb"[a], next_reach, updating)
        value = float(strategy @ values)
        if seat == updating and node is not None:
            node.regrets += reach[1 - seat] * (values - value)
            node.strategy_sum += reach[seat] * strategy
        return value

    def train(self, iterations: int):
        if iterations < 1:
            raise ValueError("iterations must be positive")
        for _ in range(iterations):
            cards = DEALS[int(self.rng.integers(len(DEALS)))]
            players = (0, 1) if self.fixed_opponent is None else (self.hero_seat,)
            for seat in players:
                self._walk(cards, "", [1.0, 1.0], seat)
            self.iterations += 1
        return self.policy()

    def policy(self) -> TablePolicy:
        return TablePolicy({k: n.average().tolist() for k, n in self.nodes.items()})
