"""Confidence-weighted adaptation, search, and a measured frozen-policy guard."""
import numpy as np
from .game import CARDS, HISTORIES, TablePolicy, actor, info_key
from .mccfr import MCCFR
from .metrics import exploitability
from .opponents import OpponentModel


def blend(a, b, weight):
    return TablePolicy({info_key(c, h): ((1 - weight) * a.probabilities(c, h, actor(h)) +
                                        weight * b.probabilities(c, h, actor(h))).tolist()
                        for h in HISTORIES for c in CARDS})


class AdaptiveAgent:
    def __init__(self, baseline, network=None, search_iterations=400, refresh_hands=25,
                 max_exploitation=0.8, risk_budget=0.15, seed=7):
        if search_iterations < 1 or refresh_hands < 1:
            raise ValueError("Search iterations and refresh interval must be positive")
        if not 0 <= max_exploitation <= 1 or risk_budget < 0:
            raise ValueError("Invalid exploitation weight or risk budget")
        self.baseline = baseline
        self.network = network
        self.model = OpponentModel(baseline)
        self.search_iterations = search_iterations
        self.refresh_hands = refresh_hands
        self.max_exploitation = max_exploitation
        self.risk_budget = risk_budget
        self.seed = seed
        self.cached_policy = baseline
        self.base_exploitability = exploitability(baseline)
        self.frozen_exploitability = self.base_exploitability
        self.last_refresh = -refresh_hands
        self.last_weight = 0.0
        self.refresh_count = 0

    def refresh(self):
        if self.model.hands - self.last_refresh < self.refresh_hands:
            return
        self.last_refresh = self.model.hands
        self.refresh_count += 1
        confidence = self.model.confidence
        if confidence < 0.02:
            self.cached_policy = self.baseline
            self.last_weight = 0
            self.frozen_exploitability = self.base_exploitability
            return
        modeled_opponent = self.model.snapshot()
        ppo = self.network.table(self.model) if self.network is not None else self.baseline
        table = {}
        for seat in (0, 1):
            solver = MCCFR(seed=self.seed + 1009 * self.refresh_count + seat,
                           fixed_opponent=modeled_opponent, hero_seat=seat, initial=ppo)
            table.update(solver.train(self.search_iterations).table)
        refined = TablePolicy(table)
        # PPO proposal influences both initial regret matching and the final proposal.
        proposal = blend(ppo, refined, 0.85)
        weight = self.max_exploitation * confidence
        candidate = blend(self.baseline, proposal, weight)
        limit = self.base_exploitability + self.risk_budget
        if exploitability(candidate) > limit:
            low, high = 0.0, weight
            for _ in range(10):
                mid = (low + high) / 2
                if exploitability(blend(self.baseline, proposal, mid)) <= limit:
                    low = mid
                else:
                    high = mid
            weight = low
            candidate = blend(self.baseline, proposal, weight)
        self.cached_policy = candidate
        self.last_weight = weight
        self.frozen_exploitability = exploitability(candidate)

    def probabilities(self, card, history, player):
        self.refresh()
        return self.cached_policy.probabilities(card, history, player)

    def update(self, observation):
        self.model.update(observation)

    def diagnostics(self):
        return {**self.model.summary(), "exploitation_weight": self.last_weight,
                "frozen_exploitability_chips": self.frozen_exploitability,
                "baseline_exploitability_chips": self.base_exploitability,
                "frozen_policy_risk_budget_chips": self.risk_budget,
                "refresh_count": self.refresh_count}
