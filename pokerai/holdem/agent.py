"""PPO + range-aware chance-sampled CFR refinement for offline Hold'em play."""
import numpy as np
from .neural import NeuralPolicy
from .opponent import HoldemOpponentModel
from .policies import HeuristicPolicy, masked_normalize, decision_probabilities
from .sanity import poker_sanity_rules
from .search import ChanceSampledSearch


class HoldemAdaptiveAgent:
    def __init__(self, network=None, baseline=None, samples=12, depth=1, max_deviation=0.6, seed=7):
        if samples < 1 or not 1 <= depth <= 3 or not 0 <= max_deviation <= 1:
            raise ValueError("Invalid search/deviation settings")
        self.model = HoldemOpponentModel(particles=32)
        self.baseline = baseline or HeuristicPolicy()
        self.policy = NeuralPolicy(network, self.model) if network is not None else self.baseline
        self.samples, self.depth, self.max_deviation = samples, depth, max_deviation
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.decisions = 0
        self.searches = 0
        self.last_diagnostics = {}

    def probabilities(self, obs):
        self.decisions += 1
        base = self.baseline.probabilities(obs)
        proposal = self.policy.probabilities(obs)
        # A fixed baseline anchor controls deviation; it is not an exploitability bound.
        foundation = masked_normalize(0.45 * base + 0.55 * proposal, obs.legal_mask)
        critical = obs.to_call >= obs.big_blind or (obs.street > 0 and obs.pot >= 6 * obs.big_blind)
        if not critical:
            final = decision_probabilities(foundation, obs)
            self.last_diagnostics = {"search_weight": 0.0, "candidate_probabilities": foundation.tolist(),
                                     "legal_probabilities": final.tolist(), "poker_sanity_rules": list(poker_sanity_rules(obs)),
                                     "gto_or_safety_guarantee": False}
            return final
        search = ChanceSampledSearch(seed=int(self.rng.integers(2**31)))
        refined = search.solve(obs, self.policy, self.model, self.model, self.samples, self.depth)
        self.searches += 1
        weight = self.max_deviation * (0.20 + 0.80 * self.model.confidence)
        candidate = masked_normalize((1 - weight) * foundation + weight * refined, obs.legal_mask)
        final = decision_probabilities(candidate, obs)
        self.last_diagnostics = {"search_weight": weight, "samples": self.samples, "depth": self.depth,
                                 "visited_information_sets": len(search.nodes), "legal_probabilities": final.tolist(),
                                 "candidate_probabilities": candidate.tolist(), "poker_sanity_rules": list(poker_sanity_rules(obs)),
                                 "gto_or_safety_guarantee": False}
        return final

    def update_hand(self, observation):
        self.model.update_hand(observation, self.rng)

    def diagnostics(self):
        return {**self.model.summary(), "decisions": self.decisions, "searches": self.searches,
                "last_search": self.last_diagnostics}
