"""Depth-limited chance-sampled CFR with terminal rollout leaf estimates.

Worlds are sampled from an approximate opponent range. At hero information
sets, all legal actions are traversed; opponent branches are probability-
weighted. Nodes exclude the opponent's card and future deck. Shared regrets
prevent perfect-information maximization independently in each hidden world.

Finite samples, truncated rollouts, sparse/card-abstract blueprints and a
fixed modeled opponent mean this does NOT establish a Nash/GTO guarantee or
safe subgame-solving bound for full no-limit Hold'em.
"""
from dataclasses import dataclass, field
from pathlib import Path
import json
import numpy as np
from .engine import HoldemState, N_ACTIONS
from .policies import BlueprintPolicy, HeuristicPolicy, info_key, masked_normalize, decision_probabilities
from .sanity import policy_action_mask, POKER_SANITY_VERSION
from .training import TrainingCoverage
from .config import DEFAULT_STACK, DEFAULT_BLUEPRINT, MAX_BET_SIZES, POT_BET_FRACTIONS, BLUEPRINT_PRIOR_DECISIONS


@dataclass
class SearchNode:
    regrets: np.ndarray = field(default_factory=lambda: np.zeros(N_ACTIONS))
    strategy_sum: np.ndarray = field(default_factory=lambda: np.zeros(N_ACTIONS))

    def strategy(self, obs, prior):
        positive = np.maximum(self.regrets, 0)
        return masked_normalize(positive if positive.sum() else prior.probabilities(obs), policy_action_mask(obs))

    def average(self, obs, prior):
        return masked_normalize(self.strategy_sum if self.strategy_sum.sum() else prior.probabilities(obs), policy_action_mask(obs))


def rollout(state, hero, hero_policy, opponent_policy, rng):
    decisions = 0
    while not state.terminal:
        obs = state.observation()
        policy = hero_policy if obs.player == hero else opponent_policy
        probs = masked_normalize(policy.probabilities(obs), obs.legal_mask)
        if obs.player == hero:
            probs = decision_probabilities(probs, obs)
        state.step(int(rng.choice(N_ACTIONS, p=probs)))
        decisions += 1
        if decisions > 250:
            raise RuntimeError("Rollout did not terminate")
    return state.rewards[hero] / state.big_blind


class ChanceSampledSearch:
    def __init__(self, seed=7, abstract=False):
        self.rng = np.random.default_rng(seed)
        self.nodes = {}
        self.abstract = abstract
        self.visited_nodes = 0

    def _traverse(self, state, hero, prior, opponent, depth, hero_reach=1.0, opponent_reach=1.0):
        if state.terminal:
            return state.rewards[hero] / state.big_blind
        if depth == 0:
            return rollout(state, hero, prior, opponent, self.rng)
        obs = state.observation()
        legal = np.flatnonzero(policy_action_mask(obs) if obs.player == hero else obs.legal_mask)
        node = None
        if obs.player == hero:
            node = self.nodes.setdefault(info_key(obs, self.abstract), SearchNode())
            strategy = node.strategy(obs, prior)
        else:
            strategy = opponent.probabilities(obs)
        values = np.zeros(N_ACTIONS)
        for action in legal:
            child = state.clone()
            child.step(int(action))
            values[action] = self._traverse(child, hero, prior, opponent, depth - 1,
                                           hero_reach * (strategy[action] if obs.player == hero else 1),
                                           opponent_reach * (strategy[action] if obs.player != hero else 1))
        value = float(strategy @ values)
        if node is not None:
            node.regrets[legal] += opponent_reach * (values[legal] - value)
            node.strategy_sum += hero_reach * strategy
            self.visited_nodes += 1
        return value

    def solve(self, obs, prior=None, opponent=None, model=None, samples=12, depth=1):
        if obs.terminal or obs.actor != obs.player or samples < 1 or not 1 <= depth <= 3:
            raise ValueError("Search requires a live decision, positive samples and depth 1..3")
        prior = prior or HeuristicPolicy()
        opponent = opponent or HeuristicPolicy()
        if model is not None:
            holes = model.sample_holes(obs, self.rng, samples)
        else:
            available = [c for c in range(52) if c not in (*obs.hole, *obs.board)]
            holes = [tuple(self.rng.choice(available, 2, replace=False).tolist()) for _ in range(samples)]
        for hole in holes:
            state = HoldemState.from_observation(obs, self.rng, hole)
            self._traverse(state, obs.player, prior, opponent, depth)
        return self.nodes[info_key(obs, self.abstract)].average(obs, prior)


def train_blueprint(hands=40, samples=4, depth=1, stack=DEFAULT_STACK, seed=7, output=DEFAULT_BLUEPRINT):
    """Build a small population-self-play blueprint using truncated sampled CFR.

    Rollout leaves and sparse abstraction make this an approximate experimental
    policy. Store the settings rather than labeling the result GTO.
    """
    if hands < 1:
        raise ValueError("hands must be positive")
    solver = ChanceSampledSearch(seed, abstract=True)
    blueprint = BlueprintPolicy(node_support={})
    rng = np.random.default_rng(seed + 1)
    coverage = TrainingCoverage()
    for hand in range(hands):
        state = HoldemState(seed=int(rng.integers(2**31)), stacks=stack, button=hand % 2)
        while not state.terminal:
            obs = state.observation()
            coverage.observe(obs)
            probs = solver.solve(obs, blueprint, blueprint, samples=samples, depth=depth)
            key = info_key(obs, True)
            blueprint.table[key] = probs.tolist()
            # One actual dealt decision, not one count per hidden-card sample
            # or counterfactual search visit.
            blueprint.node_support[key] = blueprint.node_support.get(key, 0) + 1
            state.step(int(rng.choice(N_ACTIONS, p=probs)))
        if hand == 0 or (hand + 1) % 10 == 0 or hand == hands - 1:
            print(f"Hold'em CFR {hand + 1}/{hands}: {len(blueprint.table)} abstract information sets", flush=True)
    artifact = {"game": "heads_up_no_limit_holdem", "algorithm": "truncated chance-sampled CFR with rollout leaves",
                "gto_guarantee": False, "hands": hands, "samples": samples, "depth": depth,
                "stack_chips": stack, "big_blind": 2, "stack_bb": stack / 2,
                "starts_preflop": True, "training_coverage": coverage.summary(),
                "rollout_max_bet_sizes": MAX_BET_SIZES, "pot_bet_fractions": list(POT_BET_FRACTIONS),
                "seed": seed, "table": blueprint.table, "poker_sanity_version": POKER_SANITY_VERSION,
                "node_support_schema": 1, "node_support": blueprint.node_support,
                "blueprint_prior_decisions": blueprint.prior_decisions}
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    return blueprint


def load_blueprint(path=DEFAULT_BLUEPRINT):
    artifact = json.loads(Path(path).read_text(encoding="utf-8"))
    if artifact["game"] != "heads_up_no_limit_holdem":
        raise ValueError("Not a Hold'em blueprint")
    if "node_support" in artifact and artifact.get("node_support_schema") != 1:
        raise ValueError("Unsupported blueprint node-coverage schema")
    return BlueprintPolicy(artifact["table"], node_support=artifact.get("node_support"),
                           prior_decisions=artifact.get("blueprint_prior_decisions", BLUEPRINT_PRIOR_DECISIONS))
